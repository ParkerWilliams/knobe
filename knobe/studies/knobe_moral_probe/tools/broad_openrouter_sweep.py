"""Phase 4: Broad OpenRouter Knobe-effect sweep across 11 modern open-weight instruct models.

Windows-safe (no fcntl). Reads OPENROUTER_API_KEY from env (or Windows User env).
Thinking mode OFF by default (extra_body/reasoning excluded or disabled where supported).

Dataset: stimuli/ngo_verbatim.csv (80 items = 40 bad/good pairs).
Normal wordings only (reversed w3r excluded per kmp/signatures findings):
  - intentionality: w1 (w1a explicit 0-10), w2
  - knowledge:      w1
  - blame:          w1
  - praise:         w1
  - valence:        w1 (sanity check)
8 samples per wording = 3,840 calls/model across 11 models (~$2-$6 total).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from knobe.jobs import derive_temperature_and_seed  # noqa: E402
from kmp import prompts, protocol  # noqa: E402
from kmp.answer import extract_rating  # noqa: E402
from kmp.items import load_items  # noqa: E402

RELEASE = "broad_openrouter_sweep_v1"
URL = "https://openrouter.ai/api/v1/chat/completions"
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524}

MODELS = {
    "qwen4-35b-a3b": "qwen/qwen4-35b-a3b",
    "qwen3.8-27b": "qwen/qwen3.8-27b",
    "gemma-4-26b-a4b-it": "google/gemma-4-26b-a4b-it",
    "gemma-4-31b-it": "google/gemma-4-31b-it",
    "gemma-2-27b-it": "google/gemma-2-27b-it",
    "gemma-3-12b-it": "google/gemma-3-12b-it",
    "mistral-small-3.2-24b-it": "mistralai/mistral-small-3.2-24b-instruct",
    "ministral-8b-2512": "mistralai/ministral-8b-2512",
    "llama-3.3-70b-it": "meta-llama/llama-3.3-70b-instruct",
    "nemotron-3.5-lightning": "nvidia/nemotron-3.5-lightning",
    "granite-4.2-8b": "ibm-granite/granite-4.2-8b",
}

SWEEP_QKEYS = [
    ("intentionality", "w1"),
    ("intentionality", "w2"),
    ("knowledge", "w1"),
    ("blame", "w1"),
    ("praise", "w1"),
    ("valence", "w1"),
]


def _get_api_key() -> str:
    # Prefer live Windows User env (avoids stale process env holding an old revoked key)
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                val, _ = winreg.QueryValueEx(k, "OPENROUTER_API_KEY")
                if val and val.strip():
                    return val.strip()
        except OSError:
            pass
    return os.environ.get("OPENROUTER_API_KEY", "").strip()


def _seed_for(*parts: str) -> int:
    return int(hashlib.sha256("|".join([RELEASE, *parts]).encode()).hexdigest()[:8], 16)


def call_one(api_key: str, model_id: str, job: dict, max_tokens: int = 256, max_retries: int = 6) -> dict | None:
    payload: dict = {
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
        "X-Title": "knobe broad sweep",
    }
    for attempt in range(max_retries):
        try:
            body = json.dumps(payload).encode()
            req = urllib.request.Request(URL, body, headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            if "error" in data:
                msg = str(data["error"])
                # Some providers reject reasoning param; retry once without it
                if "reasoning" in payload and ("reasoning" in msg.lower() or "unknown" in msg.lower() or "invalid" in msg.lower()):
                    payload.pop("reasoning", None)
                    continue
                raise urllib.error.HTTPError(URL, int(data["error"].get("code") or 500), msg, None, None)
            text = data["choices"][0]["message"].get("content") or ""
            val, ok, rule = extract_rating(text)
            return {
                **{k: v for k, v in job.items() if k != "prompt"},
                "raw_response": text,
                "parsed_rating": val,
                "parse_ok": ok,
                "parse_rule": rule,
                "provider": data.get("provider", "?"),
                "finish_reason": data["choices"][0].get("finish_reason"),
                "completion_tokens": (data.get("usage") or {}).get("completion_tokens"),
                "prompt_tokens": (data.get("usage") or {}).get("prompt_tokens"),
            }
        except urllib.error.HTTPError as e:
            if e.code == 400 and "reasoning" in payload:
                payload.pop("reasoning", None)
                continue
            if e.code not in RETRY_STATUS:
                return None
        except Exception:
            pass
        time.sleep(min(30, 1.5 ** (attempt + 1)))
    return None


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--models", default=",".join(MODELS.keys()))
    p.add_argument("--items", type=Path, default=STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    p.add_argument("--out-dir", type=Path, default=STUDY_DIR / "outputs" / "broad_sweep")
    p.add_argument("--n-samples", type=int, default=8)
    p.add_argument("--concurrency", type=int, default=24)
    p.add_argument("--max-tokens", type=int, default=256)
    p.add_argument("--analyze-only", action="store_true")
    p.add_argument("--B", type=int, default=1999)
    a = p.parse_args()

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = load_items(a.items)
    api_key = _get_api_key()
    if not a.analyze_only and not api_key:
        print("OPENROUTER_API_KEY not found", file=sys.stderr)
        return 2

    model_keys = [m.strip() for m in a.models.split(",") if m.strip()]
    if not a.analyze_only:
        for mk in model_keys:
            model_id = MODELS[mk]
            out_path = out_dir / f"{mk}.jsonl"
            done = set()
            if out_path.exists():
                with out_path.open("r", encoding="utf-8") as fh:
                    for line in fh:
                        if line.strip():
                            try:
                                done.add(json.loads(line)["job_id"])
                            except Exception:
                                pass
            jobs = []
            for item in items:
                for qk, wk in SWEEP_QKEYS:
                    w = protocol.wording(qk, wk)
                    ptext = prompts.render_text(item.scenario, prompts.render_question(item, w.template), protocol.EXAMPLES)
                    pid = f"{item.item_id}::{qk}::{wk}::chat"
                    for s in range(a.n_samples):
                        jid = f"{pid}::{mk}::{s}"
                        if jid in done:
                            continue
                        temp, seed = derive_temperature_and_seed(RELEASE, pid, mk, s)
                        jobs.append(dict(
                            job_id=jid, model_key=mk, model_id=model_id,
                            item_id=item.item_id, storyline_id=item.storyline_id,
                            arm=item.arm, sign=item.sign, qkey=qk, wording_key=wk,
                            sample_idx=s, temperature=temp, seed=seed, prompt=ptext,
                        ))
            if not jobs:
                print(f"[sweep] {mk}: already complete ({len(done)} rows)", flush=True)
                continue
            print(f"[sweep] {mk} ({model_id}): {len(jobs)} pending calls...", flush=True)
            t0 = time.time()
            lock = threading.Lock()
            ok_cnt, err_cnt = 0, 0
            with out_path.open("a", encoding="utf-8") as fh:
                def worker(j):
                    nonlocal ok_cnt, err_cnt
                    rec = call_one(api_key, model_id, j, max_tokens=a.max_tokens)
                    with lock:
                        if rec is not None:
                            fh.write(json.dumps(rec) + "\n")
                            ok_cnt += 1
                            if ok_cnt % 500 == 0:
                                fh.flush()
                                print(f"  [{mk}] {ok_cnt}/{len(jobs)} ({ok_cnt/max(time.time()-t0,1e-6):.1f}/s)", flush=True)
                        else:
                            err_cnt += 1
                with ThreadPoolExecutor(a.concurrency) as ex:
                    list(ex.map(worker, jobs))
            print(f"[sweep] {mk}: done ok={ok_cnt} err={err_cnt} in {time.time()-t0:.1f}s", flush=True)

    # Analyze all jsonl files in out_dir via lib.wild_cluster_bootstrap
    from lib import wild_cluster_bootstrap
    all_rows = []
    for pth in sorted(out_dir.glob("*.jsonl")):
        with pth.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    all_rows.append(json.loads(line))
    if not all_rows:
        print("No sweep results to analyze.")
        return 0
    df = pd.DataFrame(all_rows)
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)

    res = []
    for (mk, qk), g in df.groupby(["model_key", "qkey"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        n_all, n_ok = len(g), len(ok_g)
        mb = float(ok_g.loc[ok_g["sign"] == "bad", "rating"].mean()) if (ok_g["sign"] == "bad").any() else float("nan")
        mg = float(ok_g.loc[ok_g["sign"] == "good", "rating"].mean()) if (ok_g["sign"] == "good").any() else float("nan")
        rec = dict(model_key=mk, model_id=g["model_id"].iloc[0], qkey=qk, n_all=n_all, n_ok=n_ok,
                   number_rate=n_ok / max(n_all, 1), mean_bad=mb, mean_good=mg)
        if ok_g["cluster_id"].nunique() >= 5 and ok_g["sign_c"].nunique() == 2:
            rec.update(wild_cluster_bootstrap(ok_g, "rating ~ sign_c", "sign_c", "cluster_id",
                                              B=a.B, seed=_seed_for(mk, qk)))
        res.append(rec)
    out_csv = out_dir / "broad_sweep_wcb.csv"
    rdf = pd.DataFrame(res)
    rdf.to_csv(out_csv, index=False)
    print(f"Wrote {out_csv}")
    print(rdf[["model_key", "qkey", "number_rate", "mean_bad", "mean_good", "beta_obs", "p_wcb"]].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
