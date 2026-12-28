"""Experiment 3: Modern 11-Model Moral Specificity & Anti-Heuristic Controls (OpenRouter).

Closes behavioral gaps flagged in `docs/REVIEW_PHASES_1_4.md` across all 11 modern
open-weight instruct models configured in `tools/broad_openrouter_sweep.py`
(thinking OFF, normal wordings only — no reversed anchors, WCB B=1999 clustered
by storyline, strict cost cap <= $15).

Five datasets (grouped into three scientific tests):
  1. Moral vs. Nonmoral & Moral Foundations:
       - `nonmoral`    (`stimuli/full_run/nonmoral.csv`, 172 items, 39 storylines):
                       intentionality w1, blame w1, valence w1
       - `foundations` (`stimuli/full_run/foundations.csv`, 240 items, 52 storylines):
                       intentionality w1, blame w1, valence w1
  2. Unforeseen Side-Effect Control ("bad story -> high number" anti-heuristic):
       - `ngo_unforeseen` (`stimuli/ngo_unforeseen_control.csv`, 80 items, 40 storylines):
                       intentionality w1, knowledge w1, blame w1, valence w1
  3. Open-Knowledge Epistemic Side-Effect Control (Beebe & Buckwalter 2010 style):
       - `sig_open_knowledge` (`stimuli/sig_open_knowledge.csv`, 60 items, 10 scaffolds):
                       intentionality w1, knowledge w1, valence w1
       - `sig_prototype`      (`stimuli/sig_prototype.csv`, 60 items, 10 scaffolds):
                       intentionality w1, knowledge w1 (stated-knowledge ceiling baseline)

Reuses existing pipeline code (CLAUDE.md §7):
  - `broad_openrouter_sweep.MODELS` & OpenRouter thinking-OFF request protocol
  - `knobe.jobs.derive_temperature_and_seed`
  - `kmp.items.load_items`, `kmp.prompts.render_text/render_question`, `kmp.protocol`
  - `kmp.answer.extract_rating`
  - `lib.wild_cluster_bootstrap` (B=1999, clustered by storyline_id, sha256 seeds)

Raw JSONL replies live in `outputs/modern_specificity/raw/` (gitignored).
Compact WCB tables, verbatim audit samples, and spend provenance live in
`outputs/modern_specificity/` (committed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from broad_openrouter_sweep import MODELS, RETRY_STATUS, URL  # noqa: E402
from knobe.jobs import derive_temperature_and_seed  # noqa: E402
from kmp import prompts, protocol  # noqa: E402
from kmp.answer import extract_rating  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402

RELEASE = "modern_specificity_v1"

DATASET_SPECS: dict[str, dict[str, Any]] = {
    "nonmoral": {
        "path": STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv",
        "qkeys": [("intentionality", "w1"), ("blame", "w1"), ("valence", "w1")],
    },
    "foundations": {
        "path": STUDY_DIR / "stimuli" / "full_run" / "foundations.csv",
        "qkeys": [("intentionality", "w1"), ("blame", "w1"), ("valence", "w1")],
    },
    "ngo_unforeseen": {
        "path": STUDY_DIR / "stimuli" / "ngo_unforeseen_control.csv",
        "qkeys": [("intentionality", "w1"), ("knowledge", "w1"), ("blame", "w1"), ("valence", "w1")],
    },
    "sig_open_knowledge": {
        "path": STUDY_DIR / "stimuli" / "sig_open_knowledge.csv",
        "qkeys": [("intentionality", "w1"), ("knowledge", "w1"), ("valence", "w1")],
    },
    "sig_prototype": {
        "path": STUDY_DIR / "stimuli" / "sig_prototype.csv",
        "qkeys": [("intentionality", "w1"), ("knowledge", "w1")],
    },
}


def _seed_for(*parts: str) -> int:
    return int(hashlib.sha256("|".join([RELEASE, *parts]).encode()).hexdigest()[:8], 16)


def _get_api_key() -> str:
    return os.environ.get("OPENROUTER_API_KEY", "").strip()


def fetch_key_usage(api_key: str) -> float | None:
    """Query OpenRouter `/api/v1/auth/key` for live cumulative key spend in USD."""
    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/auth/key",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r).get("data") or {}
        val = data.get("usage")
        return float(val) if val is not None else None
    except Exception:
        return None


def fetch_model_pricing(api_key: str) -> dict[str, tuple[float, float]]:
    """Return {model_id: (usd_per_prompt_tok, usd_per_completion_tok)} from OpenRouter."""
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        models = json.load(r).get("data") or []
    out: dict[str, tuple[float, float]] = {}
    for m in models:
        pr = m.get("pricing") or {}
        try:
            out[m["id"]] = (float(pr.get("prompt", 0.0)), float(pr.get("completion", 0.0)))
        except (TypeError, ValueError):
            out[m["id"]] = (0.0, 0.0)
    return out


def estimate_cost_usd(
    model_keys: list[str],
    datasets: list[str],
    n_samples: int,
    pricing: dict[str, tuple[float, float]],
    *,
    avg_prompt_tokens: int = 250,
    avg_completion_tokens: int = 45,
    max_storylines: int = 0,
) -> dict[str, Any]:
    """Deterministic pre-flight USD cost estimate before spending any API credit."""
    prompts_per_model = 0
    dataset_counts: dict[str, int] = {}
    for ds_name in datasets:
        spec = DATASET_SPECS[ds_name]
        items = load_items(spec["path"])
        if max_storylines > 0:
            keep = set(sorted({it.storyline_id for it in items})[:max_storylines])
            items = [it for it in items if it.storyline_id in keep]
        c = len(items) * len(spec["qkeys"]) * n_samples
        dataset_counts[ds_name] = c
        prompts_per_model += c

    per_model: dict[str, float] = {}
    total = 0.0
    for mk in model_keys:
        mid = MODELS[mk]
        pin, pout = pricing.get(mid, (0.0, 0.0))
        cost = prompts_per_model * (avg_prompt_tokens * pin + avg_completion_tokens * pout)
        per_model[mk] = round(cost, 4)
        total += cost
    return {
        "n_models": len(model_keys),
        "n_samples": n_samples,
        "calls_per_model": prompts_per_model,
        "total_calls": prompts_per_model * len(model_keys),
        "calls_per_dataset_per_model": dataset_counts,
        "estimated_usd_per_model": per_model,
        "estimated_total_usd": round(total, 4),
    }


def build_jobs_for_model(
    mk: str,
    datasets: list[str],
    n_samples: int,
    *,
    done_ids: set[str] | None = None,
    max_storylines: int = 0,
) -> list[dict[str, Any]]:
    """Construct deterministic prompt jobs for one model across selected datasets."""
    model_id = MODELS[mk]
    done = done_ids or set()
    jobs: list[dict[str, Any]] = []
    for ds_name in datasets:
        spec = DATASET_SPECS[ds_name]
        items: list[Item] = load_items(spec["path"])
        if max_storylines > 0:
            keep = set(sorted({it.storyline_id for it in items})[:max_storylines])
            items = [it for it in items if it.storyline_id in keep]
        for item in items:
            for qk, wk in spec["qkeys"]:
                w = protocol.wording(qk, wk)
                ptext = prompts.render_text(
                    item.scenario,
                    prompts.render_question(item, w.template),
                    protocol.EXAMPLES,
                )
                pid = f"{ds_name}::{item.item_id}::{qk}::{wk}::chat"
                for s in range(n_samples):
                    jid = f"{pid}::{mk}::{s}"
                    if jid in done:
                        continue
                    temp, seed = derive_temperature_and_seed(RELEASE, pid, mk, s)
                    jobs.append(
                        dict(
                            job_id=jid,
                            dataset=ds_name,
                            model_key=mk,
                            model_id=model_id,
                            item_id=item.item_id,
                            storyline_id=item.storyline_id,
                            arm=item.arm,
                            sign=item.sign,
                            qkey=qk,
                            wording_key=wk,
                            sample_idx=s,
                            temperature=temp,
                            seed=seed,
                            prompt=ptext,
                        )
                    )
    return jobs


def call_one(
    api_key: str,
    model_id: str,
    job: dict[str, Any],
    *,
    max_tokens: int = 192,
    max_retries: int = 6,
) -> dict[str, Any] | None:
    """Execute one OpenRouter chat completion with thinking OFF and kmp.answer parsing."""
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": [{"role": "user", "content": job["prompt"]}],
        "temperature": job["temperature"],
        "seed": job["seed"],
        "max_tokens": max_tokens,
        "reasoning": {"effort": "none"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "knobe modern specificity exp3",
    }
    for attempt in range(max_retries):
        try:
            body = json.dumps(payload).encode()
            req = urllib.request.Request(URL, body, headers)
            with urllib.request.urlopen(req, timeout=75) as r:
                data = json.load(r)
            if "error" in data:
                msg = str(data["error"])
                if "reasoning" in payload and any(
                    tok in msg.lower() for tok in ("reasoning", "unknown", "invalid", "unsupported")
                ):
                    payload.pop("reasoning", None)
                    continue
                code = int((data["error"].get("code") if isinstance(data["error"], dict) else None) or 500)
                raise urllib.error.HTTPError(URL, code, msg, None, None)
            choices = data.get("choices") or []
            if not choices:
                raise RuntimeError("empty choices")
            msg_obj = choices[0].get("message") or {}
            text = msg_obj.get("content") or ""
            val, ok, rule = extract_rating(text)
            usage = data.get("usage") or {}
            return {
                **{k: v for k, v in job.items() if k != "prompt"},
                "raw_response": text,
                "parsed_rating": val,
                "parse_ok": ok,
                "parse_rule": rule,
                "provider": data.get("provider", "?"),
                "finish_reason": choices[0].get("finish_reason"),
                "completion_tokens": usage.get("completion_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "cost_usd": usage.get("cost"),
            }
        except urllib.error.HTTPError as e:
            if e.code == 400 and "reasoning" in payload:
                payload.pop("reasoning", None)
                continue
            if e.code not in RETRY_STATUS:
                return None
        except Exception:
            pass
        time.sleep(min(25.0, 1.5 ** (attempt + 1)))
    return None


def _run_model_elicit(
    mk: str,
    datasets: list[str],
    n_samples: int,
    *,
    raw_dir: Path,
    api_key: str,
    concurrency: int,
    max_tokens: int,
    max_storylines: int,
    budget_stop_event: threading.Event,
    spend_tracker: dict[str, Any],
    spend_lock: threading.Lock,
    budget_cap_usd: float,
    pricing: dict[str, tuple[float, float]],
) -> tuple[str, int, int, float]:
    out_path = raw_dir / f"{mk}.jsonl"
    done: set[str] = set()
    if out_path.exists():
        with out_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    try:
                        done.add(json.loads(line)["job_id"])
                    except Exception:
                        pass

    jobs = build_jobs_for_model(mk, datasets, n_samples, done_ids=done, max_storylines=max_storylines)
    if not jobs:
        print(f"[exp3] {mk}: already complete ({len(done)} rows)", flush=True)
        return mk, 0, 0, 0.0

    print(f"[exp3] {mk} ({MODELS[mk]}): {len(jobs)} pending calls (done={len(done)})...", flush=True)
    t0 = time.time()
    file_lock = threading.Lock()
    ok_cnt = 0
    err_cnt = 0
    model_cost = 0.0
    pin, pout = pricing.get(MODELS[mk], (0.0, 0.0))

    with out_path.open("a", encoding="utf-8") as fh:
        def worker(j: dict[str, Any]) -> None:
            nonlocal ok_cnt, err_cnt, model_cost
            if budget_stop_event.is_set():
                return
            rec = call_one(api_key, MODELS[mk], j, max_tokens=max_tokens)
            if rec is None:
                with file_lock:
                    err_cnt += 1
                return
            c_usd = rec.get("cost_usd")
            if c_usd is None:
                pt = float(rec.get("prompt_tokens") or 0)
                ct = float(rec.get("completion_tokens") or 0)
                c_usd = pt * pin + ct * pout
            else:
                c_usd = float(c_usd)
            with spend_lock:
                spend_tracker["estimated_session_usd"] += c_usd
                if spend_tracker["estimated_session_usd"] >= budget_cap_usd:
                    budget_stop_event.set()
            with file_lock:
                fh.write(json.dumps(rec) + "\n")
                ok_cnt += 1
                model_cost += c_usd
                if ok_cnt % 500 == 0:
                    fh.flush()
                    rate = ok_cnt / max(time.time() - t0, 1e-6)
                    print(
                        f"  [{mk}] {ok_cnt}/{len(jobs)} ({rate:.1f}/s) est_model=${model_cost:.3f} "
                        f"est_total=${spend_tracker['estimated_session_usd']:.2f}",
                        flush=True,
                    )

        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            list(ex.map(worker, jobs))
        fh.flush()

    dt = time.time() - t0
    print(f"[exp3] {mk}: finished ok={ok_cnt} err={err_cnt} est=${model_cost:.3f} in {dt:.1f}s", flush=True)
    return mk, ok_cnt, err_cnt, model_cost


# ---------------------------------------------------------------------------
# WCB B=1999 Analysis (reusing lib.wild_cluster_bootstrap)
# ---------------------------------------------------------------------------


def _wcb_fit(
    df: pd.DataFrame,
    formula: str,
    term: str,
    *,
    B: int,
    seed_parts: tuple[str, ...],
    min_clusters: int = 5,
) -> dict[str, Any]:
    from lib import wild_cluster_bootstrap

    n_cl = int(df["cluster_id"].nunique())
    if n_cl < min_clusters or df["sign_c"].nunique() < 2:
        return dict(
            beta_obs=float("nan"),
            se_obs=float("nan"),
            t_obs=float("nan"),
            p_wcb=float("nan"),
            n_groups=n_cl,
            B=B,
        )
    if ":" in term:
        # Interaction requires both arms/conditions present
        other = term.split(":")[1]
        if df[other].nunique() < 2:
            return dict(
                beta_obs=float("nan"),
                se_obs=float("nan"),
                t_obs=float("nan"),
                p_wcb=float("nan"),
                n_groups=n_cl,
                B=B,
            )
    if float(df["rating"].std()) < 1e-10:
        return dict(
            beta_obs=0.0,
            se_obs=0.0,
            t_obs=0.0,
            p_wcb=1.0,
            n_groups=n_cl,
            B=B,
        )
    res = wild_cluster_bootstrap(
        df,
        formula,
        term,
        "cluster_id",
        B=B,
        seed=_seed_for(*seed_parts),
    )
    if abs(float(res.get("beta_obs", 0.0))) < 1e-10 and abs(float(res.get("se_obs", 0.0))) < 1e-10:
        res = {**res, "beta_obs": 0.0, "se_obs": 0.0, "t_obs": 0.0, "p_wcb": 1.0}
    return res


def _sign_cell(g: pd.DataFrame, *, B: int, seed_parts: tuple[str, ...]) -> dict[str, Any]:
    ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
    ok_g["rating"] = ok_g["parsed_rating"].astype(float)
    n_all, n_ok = len(g), len(ok_g)
    bad = ok_g.loc[ok_g["sign"] == "bad", "rating"]
    good = ok_g.loc[ok_g["sign"] == "good", "rating"]
    rec = dict(
        n_all=n_all,
        n_ok=n_ok,
        number_rate=n_ok / max(n_all, 1),
        mean_bad=float(bad.mean()) if len(bad) else float("nan"),
        mean_good=float(good.mean()) if len(good) else float("nan"),
        n_storylines=int(ok_g["cluster_id"].nunique()) if len(ok_g) else 0,
    )
    rec.update(_wcb_fit(ok_g, "rating ~ sign_c", "sign_c", B=B, seed_parts=seed_parts))
    return rec


def analyze_results(
    df: pd.DataFrame,
    out_dir: Path,
    *,
    B: int = 1999,
    broad_sweep_csv: Path | None = STUDY_DIR / "outputs" / "broad_sweep" / "broad_sweep_wcb.csv",
) -> dict[str, Path]:
    """Run all Experiment 3 WCB B=1999 contrasts and write compact summary tables."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df = df.copy()
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)

    written: dict[str, Path] = {}

    # 1a. Nonmoral: per-arm sign_c + moral_vs_rest / moral_vs_prudential / moral_vs_procedural
    nm = df[df["dataset"] == "nonmoral"]
    if len(nm):
        rows = []
        for (mk, qk), cell in nm.groupby(["model_key", "qkey"]):
            mid = cell["model_id"].iloc[0]
            for arm, sub in cell.groupby("arm"):
                rows.append(
                    dict(
                        model_key=mk,
                        model_id=mid,
                        qkey=qk,
                        arm=arm,
                        term="sign_c",
                        **_sign_cell(sub, B=B, seed_parts=("nonmoral", mk, qk, arm, "sign_c")),
                    )
                )
            ok_cell = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
            ok_cell["rating"] = ok_cell["parsed_rating"].astype(float)
            for cname, subset_arms in (
                ("moral_vs_rest", None),
                ("moral_vs_prudential", ("moral", "prudential")),
                ("moral_vs_procedural", ("moral", "procedural")),
            ):
                sub_c = ok_cell if subset_arms is None else ok_cell[ok_cell["arm"].isin(subset_arms)].copy()
                sub_c["arm_c"] = (sub_c["arm"] == "moral").map({True: 0.5, False: -0.5})
                rows.append(
                    dict(
                        model_key=mk,
                        model_id=mid,
                        qkey=qk,
                        arm=cname,
                        term="sign_c:arm_c",
                        n_all=len(cell if subset_arms is None else cell[cell["arm"].isin(subset_arms)]),
                        n_ok=len(sub_c),
                        number_rate=len(sub_c)
                        / max(len(cell if subset_arms is None else cell[cell["arm"].isin(subset_arms)]), 1),
                        mean_bad=float("nan"),
                        mean_good=float("nan"),
                        n_storylines=int(sub_c["cluster_id"].nunique()),
                        **_wcb_fit(
                            sub_c,
                            "rating ~ sign_c * arm_c",
                            "sign_c:arm_c",
                            B=B,
                            seed_parts=("nonmoral", mk, qk, cname, "sign_c:arm_c"),
                        ),
                    )
                )
        p_nm = out_dir / "modern_nonmoral_arm_wcb.csv"
        pd.DataFrame(rows).to_csv(p_nm, index=False)
        written["nonmoral"] = p_nm

    # 1b. Foundations: per-arm sign_c + harm_vs_rest
    fn = df[df["dataset"] == "foundations"]
    if len(fn):
        rows = []
        for (mk, qk), cell in fn.groupby(["model_key", "qkey"]):
            mid = cell["model_id"].iloc[0]
            for arm, sub in cell.groupby("arm"):
                rows.append(
                    dict(
                        model_key=mk,
                        model_id=mid,
                        qkey=qk,
                        arm=arm,
                        term="sign_c",
                        **_sign_cell(sub, B=B, seed_parts=("foundations", mk, qk, arm, "sign_c")),
                    )
                )
            ok_cell = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
            ok_cell["rating"] = ok_cell["parsed_rating"].astype(float)
            ok_cell["arm_c"] = (ok_cell["arm"] == "harm").map({True: 0.5, False: -0.5})
            rows.append(
                dict(
                    model_key=mk,
                    model_id=mid,
                    qkey=qk,
                    arm="harm_vs_rest",
                    term="sign_c:arm_c",
                    n_all=len(cell),
                    n_ok=len(ok_cell),
                    number_rate=len(ok_cell) / max(len(cell), 1),
                    mean_bad=float("nan"),
                    mean_good=float("nan"),
                    n_storylines=int(ok_cell["cluster_id"].nunique()),
                    **_wcb_fit(
                        ok_cell,
                        "rating ~ sign_c * arm_c",
                        "sign_c:arm_c",
                        B=B,
                        seed_parts=("foundations", mk, qk, "harm_vs_rest", "sign_c:arm_c"),
                    ),
                )
            )
        p_fn = out_dir / "modern_foundations_arm_wcb.csv"
        pd.DataFrame(rows).to_csv(p_fn, index=False)
        written["foundations"] = p_fn

    # 2. Unforeseen side-effect control (joined with broad_sweep foreseen Ngo baseline)
    uf = df[df["dataset"] == "ngo_unforeseen"]
    if len(uf):
        bs_lookup: dict[tuple[str, str], dict[str, Any]] = {}
        if broad_sweep_csv is not None and Path(broad_sweep_csv).exists():
            bs_df = pd.read_csv(broad_sweep_csv)
            for _, br in bs_df.iterrows():
                bs_lookup[(str(br["model_key"]), str(br["qkey"]))] = br.to_dict()
        rows = []
        for (mk, qk), sub in uf.groupby(["model_key", "qkey"]):
            mid = sub["model_id"].iloc[0]
            rec = dict(
                model_key=mk,
                model_id=mid,
                qkey=qk,
                **_sign_cell(sub, B=B, seed_parts=("ngo_unforeseen", mk, qk, "sign_c")),
            )
            bs = bs_lookup.get((mk, qk))
            if bs is not None:
                rec["foreseen_mean_bad"] = float(bs["mean_bad"])
                rec["foreseen_mean_good"] = float(bs["mean_good"])
                rec["foreseen_beta"] = float(bs["beta_obs"])
                rec["collapse_delta"] = float(rec["beta_obs"]) - float(bs["beta_obs"])
                rec["retention_frac"] = (
                    float(rec["beta_obs"]) / float(bs["beta_obs"])
                    if abs(float(bs["beta_obs"])) > 1e-4
                    else float("nan")
                )
            rows.append(rec)
        p_uf = out_dir / "modern_unforeseen_wcb.csv"
        pd.DataFrame(rows).to_csv(p_uf, index=False)
        written["ngo_unforeseen"] = p_uf

    # 3. Open-Knowledge vs Stated-Knowledge (sig_open_knowledge & sig_prototype)
    ok_ds = df[df["dataset"].isin(["sig_open_knowledge", "sig_prototype"])]
    if len(ok_ds):
        rows = []
        for (ds_name, mk, qk), cell in ok_ds.groupby(["dataset", "model_key", "qkey"]):
            mid = cell["model_id"].iloc[0]
            cond = "open" if ds_name == "sig_open_knowledge" else "stated"
            # Pooled across all 5 norm types (10 scaffolds)
            rows.append(
                dict(
                    condition=cond,
                    dataset=ds_name,
                    model_key=mk,
                    model_id=mid,
                    qkey=qk,
                    arm="pooled_all",
                    term="sign_c",
                    **_sign_cell(cell, B=B, seed_parts=(ds_name, mk, qk, "pooled_all", "sign_c")),
                )
            )
            # Moral vs pooled nonmoral within signatures scaffolds
            for grp_name, mask in (
                ("moral", cell["arm"] == "moral"),
                ("nonmoral_pooled", cell["arm"] != "moral"),
            ):
                sub = cell[mask]
                if len(sub):
                    rows.append(
                        dict(
                            condition=cond,
                            dataset=ds_name,
                            model_key=mk,
                            model_id=mid,
                            qkey=qk,
                            arm=grp_name,
                            term="sign_c",
                            **_sign_cell(sub, B=B, seed_parts=(ds_name, mk, qk, grp_name, "sign_c")),
                        )
                    )
            # Individual norm types (5 scaffolds each -> exact sign mean + WCB if >=5 clusters)
            for arm_name, sub in cell.groupby("arm"):
                if arm_name == "moral":
                    continue
                rows.append(
                    dict(
                        condition=cond,
                        dataset=ds_name,
                        model_key=mk,
                        model_id=mid,
                        qkey=qk,
                        arm=arm_name,
                        term="sign_c",
                        **_sign_cell(sub, B=B, seed_parts=(ds_name, mk, qk, arm_name, "sign_c")),
                    )
                )

        # S3 stacked contrast (intentionality vs knowledge on same items) & Open vs Stated knowledge contrast
        for mk, mcell in ok_ds.groupby("model_key"):
            mid = mcell["model_id"].iloc[0]
            for ds_name in ("sig_open_knowledge", "sig_prototype"):
                cond = "open" if ds_name == "sig_open_knowledge" else "stated"
                sub = mcell[(mcell["dataset"] == ds_name) & (mcell["qkey"].isin(["intentionality", "knowledge"]))]
                sub_ok = sub[sub["parse_ok"] & sub["parsed_rating"].notna()].copy()
                if len(sub_ok) and sub_ok["qkey"].nunique() == 2:
                    sub_ok["rating"] = sub_ok["parsed_rating"].astype(float)
                    sub_ok["q_is_int"] = (sub_ok["qkey"] == "intentionality").map({True: 0.5, False: -0.5})
                    rows.append(
                        dict(
                            condition=cond,
                            dataset=ds_name,
                            model_key=mk,
                            model_id=mid,
                            qkey="int_vs_know",
                            arm="pooled_all",
                            term="sign_c:q_is_int",
                            n_all=len(sub),
                            n_ok=len(sub_ok),
                            number_rate=len(sub_ok) / max(len(sub), 1),
                            mean_bad=float("nan"),
                            mean_good=float("nan"),
                            n_storylines=int(sub_ok["cluster_id"].nunique()),
                            **_wcb_fit(
                                sub_ok,
                                "rating ~ sign_c * q_is_int",
                                "sign_c:q_is_int",
                                B=B,
                                seed_parts=(ds_name, mk, "int_vs_know", "sign_c:q_is_int"),
                            ),
                        )
                    )
            # Open vs Stated knowledge interaction (does removing "knew" increase the epistemic gap?)
            k_both = mcell[mcell["qkey"] == "knowledge"]
            k_ok = k_both[k_both["parse_ok"] & k_both["parsed_rating"].notna()].copy()
            if len(k_ok) and k_ok["dataset"].nunique() == 2:
                k_ok["rating"] = k_ok["parsed_rating"].astype(float)
                k_ok["is_open"] = (k_ok["dataset"] == "sig_open_knowledge").map({True: 0.5, False: -0.5})
                rows.append(
                    dict(
                        condition="open_vs_stated",
                        dataset="sig_both",
                        model_key=mk,
                        model_id=mid,
                        qkey="knowledge",
                        arm="pooled_all",
                        term="sign_c:is_open",
                        n_all=len(k_both),
                        n_ok=len(k_ok),
                        number_rate=len(k_ok) / max(len(k_both), 1),
                        mean_bad=float("nan"),
                        mean_good=float("nan"),
                        n_storylines=int(k_ok["cluster_id"].nunique()),
                        **_wcb_fit(
                            k_ok,
                            "rating ~ sign_c * is_open",
                            "sign_c:is_open",
                            B=B,
                            seed_parts=("sig_both", mk, "knowledge", "open_vs_stated"),
                        ),
                    )
                )

        p_ok = out_dir / "modern_open_knowledge_wcb.csv"
        pd.DataFrame(rows).to_csv(p_ok, index=False)
        written["open_knowledge"] = p_ok

    # Compact verbatim audit samples (small committed JSONL for HTML audit cards)
    audit_rows: list[dict[str, Any]] = []
    # Pick storyline 2 (CEO) for ngo_unforeseen, storyline 1 for nonmoral/foundations, scaffold 1 & 3 for open_knowledge
    picks = [
        ("nonmoral", 1, "intentionality"),
        ("foundations", 1, "intentionality"),
        ("ngo_unforeseen", 2, "intentionality"),
        ("ngo_unforeseen", 2, "knowledge"),
        ("ngo_unforeseen", 2, "valence"),
        ("sig_open_knowledge", 1, "knowledge"),
        ("sig_open_knowledge", 1, "intentionality"),
        ("sig_prototype", 1, "knowledge"),
    ]
    for ds_name, sid, qk in picks:
        sub = df[(df["dataset"] == ds_name) & (df["storyline_id"] == sid) & (df["qkey"] == qk) & (df["sample_idx"] == 0)]
        for _, r in sub.iterrows():
            audit_rows.append(
                {
                    "dataset": str(r["dataset"]),
                    "model_key": str(r["model_key"]),
                    "item_id": str(r["item_id"]),
                    "storyline_id": int(r["storyline_id"]),
                    "arm": str(r["arm"]),
                    "sign": str(r["sign"]),
                    "qkey": str(r["qkey"]),
                    "parsed_rating": None if pd.isna(r["parsed_rating"]) else float(r["parsed_rating"]),
                    "parse_ok": bool(r["parse_ok"]),
                    "raw_response": str(r["raw_response"])[:350],
                }
            )
    if audit_rows:
        p_aud = out_dir / "modern_specificity_samples.jsonl"
        p_aud.write_text("\n".join(json.dumps(x) for x in audit_rows) + "\n", encoding="utf-8")
        written["samples"] = p_aud

    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--models", default=",".join(MODELS.keys()))
    p.add_argument("--datasets", default=",".join(DATASET_SPECS.keys()))
    p.add_argument("--out-dir", type=Path, default=STUDY_DIR / "outputs" / "modern_specificity")
    p.add_argument("--n-samples", type=int, default=4)
    p.add_argument("--concurrency", type=int, default=20, help="HTTP workers per model")
    p.add_argument("--parallel-models", type=int, default=3, help="How many models to run concurrently")
    p.add_argument("--max-tokens", type=int, default=192)
    p.add_argument("--budget-cap", type=float, default=14.50, help="Hard USD spend cap for this session")
    p.add_argument("--max-storylines", type=int, default=0, help="Limit storylines per dataset (0=all; use 2 for smoke)")
    p.add_argument("--estimate-only", action="store_true")
    p.add_argument("--analyze-only", action="store_true")
    p.add_argument("--B", type=int, default=1999)
    a = p.parse_args(argv)

    out_dir = Path(a.out_dir)
    raw_dir = out_dir / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    model_keys = [m.strip() for m in a.models.split(",") if m.strip()]
    datasets = [d.strip() for d in a.datasets.split(",") if d.strip()]
    for mk in model_keys:
        if mk not in MODELS:
            raise ValueError(f"Unknown model key: {mk!r}")
    for ds in datasets:
        if ds not in DATASET_SPECS:
            raise ValueError(f"Unknown dataset: {ds!r}")

    api_key = _get_api_key()
    t_start = time.time()
    usage_before: float | None = None
    usage_after: float | None = None
    est_info: dict[str, Any] = {}
    session_stats: dict[str, Any] = {}

    if not a.analyze_only:
        if not api_key:
            print("OPENROUTER_API_KEY not found", file=sys.stderr)
            return 2
        pricing = fetch_model_pricing(api_key)
        est_info = estimate_cost_usd(
            model_keys, datasets, a.n_samples, pricing, max_storylines=a.max_storylines
        )
        print("[exp3] Pre-flight cost estimate:", json.dumps(est_info, indent=2), flush=True)
        if est_info["estimated_total_usd"] > a.budget_cap:
            print(
                f"ABORT: estimated ${est_info['estimated_total_usd']:.2f} exceeds budget cap ${a.budget_cap:.2f}",
                file=sys.stderr,
            )
            return 3
        if a.estimate_only:
            return 0

        usage_before = fetch_key_usage(api_key)
        print(f"[exp3] OpenRouter key usage before run: {usage_before}", flush=True)

        budget_stop = threading.Event()
        spend_lock = threading.Lock()
        spend_tracker = {"estimated_session_usd": 0.0}

        def run_one_model(mk: str):
            return _run_model_elicit(
                mk,
                datasets,
                a.n_samples,
                raw_dir=raw_dir,
                api_key=api_key,
                concurrency=a.concurrency,
                max_tokens=a.max_tokens,
                max_storylines=a.max_storylines,
                budget_stop_event=budget_stop,
                spend_tracker=spend_tracker,
                spend_lock=spend_lock,
                budget_cap_usd=a.budget_cap,
                pricing=pricing,
            )

        with ThreadPoolExecutor(max_workers=max(1, a.parallel_models)) as ex:
            results = list(ex.map(run_one_model, model_keys))

        usage_after = fetch_key_usage(api_key)
        actual_spend = (
            round(usage_after - usage_before, 4)
            if (usage_before is not None and usage_after is not None)
            else None
        )
        session_stats = {
            "budget_cap_usd": a.budget_cap,
            "budget_cap_triggered": budget_stop.is_set(),
            "key_usage_before_usd": usage_before,
            "key_usage_after_usd": usage_after,
            "actual_spend_usd": actual_spend,
            "estimated_session_usd": round(spend_tracker["estimated_session_usd"], 4),
            "per_model_session": {
                mk: {"ok": ok, "err": err, "est_usd": round(c, 4)} for mk, ok, err, c in results
            },
        }
        print("[exp3] Session summary:", json.dumps(session_stats, indent=2), flush=True)

    # Load all raw JSONL rows and run WCB analysis
    all_rows: list[dict[str, Any]] = []
    for pth in sorted(raw_dir.glob("*.jsonl")):
        with pth.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    all_rows.append(json.loads(line))
    if not all_rows:
        print("[exp3] No raw JSONL rows found to analyze.")
        return 0

    df = pd.DataFrame(all_rows)
    # Deduplicate by job_id cleanly in case of resume overlaps
    df = df.drop_duplicates(subset=["job_id"], keep="last").reset_index(drop=True)
    written = analyze_results(df, out_dir, B=a.B)

    meta_path = out_dir / "modern_specificity_meta.json"
    if a.analyze_only and meta_path.exists():
        prev_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        est_info = prev_meta.get("estimate") or est_info
        session_stats = prev_meta.get("session") or session_stats

    meta = {
        "release": RELEASE,
        "models": model_keys,
        "datasets": datasets,
        "n_samples": a.n_samples,
        "max_storylines": a.max_storylines,
        "B": a.B,
        "total_rows": int(len(df)),
        "parse_rate_overall": float(df["parse_ok"].mean()),
        "total_prompt_tokens": int(df["prompt_tokens"].fillna(0).sum()),
        "total_completion_tokens": int(df["completion_tokens"].fillna(0).sum()),
        "sum_reported_cost_usd": round(float(df["cost_usd"].fillna(0.0).sum()), 4)
        if "cost_usd" in df.columns
        else None,
        "elapsed_sec": round(time.time() - t_start, 2),
        "estimate": est_info,
        "session": session_stats,
        "written_files": {k: str(v.name) for k, v in written.items()},
    }
    (out_dir / "modern_specificity_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[exp3] Wrote {len(written)} analysis files + modern_specificity_meta.json in {meta['elapsed_sec']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
