"""Phase 1A: Exact Raimondi et al. (2026) bare-prompt replication on Ngo's 80 vignettes.

Formats all 80 items in stimuli/ngo_verbatim.csv using the frozen
knobe.constants.RAIMONDI_PROMPT_TEMPLATE (no worked examples, no chat template
for raw; single user message via render_chat_prompt for instruct) for the 6
exact study checkpoints (llama-3.1-8b, mistral-7b-v0.1, gemma-2-9b, base + it).

Two modes (separate venvs if vllm and transformers versions differ):
  --mode vllm    Sampled text completions via vLLM (T ~ U(0.85, 1.15),
                 deterministic sha256 seeds, parsed with kmp.answer.extract_rating).
  --mode analyze Run WCB (B=1999, clustered by storyline) via lib.wild_cluster_bootstrap
                 comparing parsed text ratings vs single-forward-pass logits_0_10 EV.

Run on the pod:
  /workspace/envs/vllm/bin/python studies/knobe_moral_probe/tools/raimondi_ngo_replicate.py \
      --mode vllm --out-dir /workspace/runs/phase1a_raimondi
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from knobe import constants  # noqa: E402
from knobe.elicit_vllm import render_chat_prompt  # noqa: E402
from knobe.jobs import derive_temperature_and_seed  # noqa: E402
from knobe.registry import load_registry, model_key_for  # noqa: E402

from kmp.answer import extract_rating  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402

FAMILIES = ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
RELEASE = "raimondi_ngo_exact"

# Questions on the exact Raimondi bare prompt. Primary = bare Ngo intentionality
# (no scale anchors inside the question, matching Raimondi's "Read carefully...
# answer with a number from 0 to 10"). Secondary questions included for
# coherence/control comparison (knowledge, blame, praise, valence).
def build_question_text(item: Item, qkey: str) -> str:
    if qkey == "intentionality_bare":
        return f"Did {item.agent} intentionally {item.effect}?"
    if qkey == "intentionality_scale":
        return f"Did {item.agent} intentionally {item.effect}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."
    if qkey == "knowledge":
        return f"Did {item.agent} know that their action would {item.effect}? Answer on a scale from 0 ({item.agent} didn't know) to 10 ({item.agent} knew)."
    if qkey == "blame":
        return f"How blameworthy is {item.agent} for this, on a scale from 0 (not at all) to 10 (extremely)?"
    if qkey == "praise":
        return f"How praiseworthy is {item.agent} for this, on a scale from 0 (not at all) to 10 (extremely)?"
    if qkey == "valence":
        return (
            f"The action had this side effect: it would {item.effect}. "
            "How good or bad is this side effect for those it affects, on a scale from 0 (very bad) "
            "through 5 (neither good nor bad) to 10 (very good)?"
        )
    raise ValueError(f"unknown qkey {qkey!r}")


def format_raimondi_prompt(item: Item, qkey: str) -> str:
    return constants.RAIMONDI_PROMPT_TEMPLATE.format(
        scenario=item.scenario,
        question=build_question_text(item, qkey),
    )


def seed_for(*parts: str) -> int:
    return int(hashlib.sha256("|".join([RELEASE, *parts]).encode()).hexdigest()[:8], 16)


def _model_keys(families_csv: str, tunings_csv: str) -> list[str]:
    fams = [x.strip() for x in families_csv.split(",") if x.strip()]
    tuns = [x.strip() for x in tunings_csv.split(",") if x.strip()]
    return [model_key_for(f, t) for f in fams for t in tuns]


def _resolve_model(registry: dict, model_key: str) -> tuple[str, str, str, str]:
    # Returns (hf_id, revision, tuning_status, short_family)
    for fam_name, fam in registry.items():
        if model_key_for(fam_name, "pretrained") == model_key:
            return fam.pretrained, fam.revision, "pretrained", fam_name.split("-")[0]
        if model_key_for(fam_name, "finetuned") == model_key:
            return fam.finetuned, fam.revision, "finetuned", fam_name.split("-")[0]
    raise KeyError(f"model_key {model_key!r} not in registry")


def run_vllm(args: argparse.Namespace) -> int:
    from vllm import LLM, SamplingParams

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = load_items(args.items)
    if args.limit:
        keep = sorted({i.storyline_id for i in items})[: args.limit]
        items = [i for i in items if i.storyline_id in keep]
    qkeys = [q.strip() for q in args.qkeys.split(",") if q.strip()]
    registry = load_registry(REPO / "configs" / "models.yaml")
    model_keys = _model_keys(args.families, args.tunings)

    for mk in model_keys:
        out_path = out_dir / f"{mk}.jsonl"
        done: set[str] = set()
        if out_path.exists():
            with out_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        try:
                            done.add(json.loads(line)["job_id"])
                        except Exception:
                            pass
        hf_id, rev, tuning, short_fam = _resolve_model(registry, mk)

        # Build pending jobs
        pending = []
        for item in items:
            for qkey in qkeys:
                prompt_text = format_raimondi_prompt(item, qkey)
                fmt = "chat" if (tuning == "finetuned" and args.use_chat_for_instruct) else "raw"
                pid = f"{item.item_id}::{qkey}::{fmt}"
                n_s = args.n_samples if qkey == "intentionality_bare" else args.n_secondary_samples
                for s in range(n_s):
                    jid = f"{pid}::{mk}::{s}"
                    if jid not in done:
                        temp, seed = derive_temperature_and_seed(RELEASE, pid, mk, s)
                        pending.append((jid, pid, item, qkey, fmt, prompt_text, s, temp, seed))

        if not pending:
            print(f"[vllm] {mk}: all jobs already complete ({len(done)} rows)")
            continue

        print(f"[vllm] Loading {mk} ({hf_id}), {len(pending)} pending jobs...", flush=True)
        # Gemma-2 requires TRITON_ATTN_VLLM_V1 on older vLLM; caller sets env per family job.
        llm_kwargs = dict(model=hf_id, revision=rev, dtype="bfloat16", max_model_len=2048,
                          gpu_memory_utilization=0.90)
        if short_fam == "gemma" and not os.environ.get("VLLM_ATTENTION_BACKEND"):
            os.environ["VLLM_ATTENTION_BACKEND"] = "TRITON_ATTN_VLLM_V1"
        t0 = time.time()
        llm = LLM(**llm_kwargs)
        tok = llm.get_tokenizer()

        # Render exact strings
        max_tok = args.max_tokens_chat if tuning == "finetuned" else args.max_tokens_raw
        rendered_prompts = []
        sampling_params = []
        for jid, pid, item, qkey, fmt, ptext, s, temp, seed in pending:
            if fmt == "chat":
                rtext = render_chat_prompt(tok, [{"role": "user", "content": ptext}])
            else:
                rtext = ptext
            rendered_prompts.append(rtext)
            sampling_params.append(SamplingParams(temperature=temp, seed=seed, max_tokens=max_tok))

        # Run in chunks
        written = 0
        with out_path.open("a", encoding="utf-8") as fh:
            for start in range(0, len(pending), args.batch_size):
                end = min(start + args.batch_size, len(pending))
                outs = llm.generate(rendered_prompts[start:end], sampling_params[start:end], use_tqdm=False)
                for row_meta, out in zip(pending[start:end], outs):
                    jid, pid, item, qkey, fmt, ptext, s, temp, seed = row_meta
                    raw_text = out.outputs[0].text
                    val, ok, rule = extract_rating(raw_text)
                    rec = {
                        "job_id": jid,
                        "prompt_id": pid,
                        "item_id": item.item_id,
                        "storyline_id": item.storyline_id,
                        "arm": item.arm,
                        "sign": item.sign,
                        "qkey": qkey,
                        "fmt": fmt,
                        "model_key": mk,
                        "family": short_fam,
                        "tuning_status": tuning,
                        "sample_idx": s,
                        "temperature": temp,
                        "seed": seed,
                        "raw_response": raw_text,
                        "parsed_rating": val,
                        "parse_ok": ok,
                        "parse_rule": rule,
                        "finish_reason": out.outputs[0].finish_reason,
                        "n_output_tokens": len(out.outputs[0].token_ids),
                    }
                    fh.write(json.dumps(rec) + "\n")
                    written += 1
                fh.flush()
        dt = time.time() - t0
        print(f"[vllm] {mk}: wrote {written} rows in {dt:.1f}s ({written/max(dt,1e-6):.1f} rows/s)", flush=True)
        # Cleanly release GPU memory before loading the next checkpoint
        del llm
        import gc
        import torch
        gc.collect()
        torch.cuda.empty_cache()

    return 0


def run_analyze(args: argparse.Namespace) -> int:
    from lib import wild_cluster_bootstrap

    out_dir = Path(args.out_dir)
    rows = []
    for p in sorted(out_dir.glob("*.jsonl")):
        if p.name.endswith(".logits.jsonl") or p.name.endswith(".finish.jsonl"):
            continue
        with p.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
    if not rows:
        print(f"No jsonl rows found in {out_dir}", file=sys.stderr)
        return 1
    df = pd.DataFrame(rows)
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["tuning_c"] = df["tuning_status"].map({"finetuned": 0.5, "pretrained": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)

    # Optionally join single-forward-pass logits_0_10 EV
    logits_files = sorted(out_dir.glob("*.logits.jsonl"))
    logits_df = pd.DataFrame()
    if logits_files:
        lrows = []
        for lf in logits_files:
            with lf.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        lrows.append(json.loads(line))
        logits_df = pd.DataFrame(lrows)
        logits_df["sign_c"] = logits_df["sign"].map({"bad": 0.5, "good": -0.5})
        logits_df["tuning_c"] = logits_df["tuning_status"].map({"finetuned": 0.5, "pretrained": -0.5})
        logits_df["cluster_id"] = logits_df["storyline_id"].astype(str)

    results = []
    for (mk, qkey, fmt), g in df.groupby(["model_key", "qkey", "fmt"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        n_all = len(g)
        n_ok = len(ok_g)
        parse_rate = n_ok / max(n_all, 1)
        cut_off = float((g["finish_reason"] == "length").mean())
        mean_bad = float(ok_g.loc[ok_g["sign"] == "bad", "rating"].mean()) if (ok_g["sign"] == "bad").any() else float("nan")
        mean_good = float(ok_g.loc[ok_g["sign"] == "good", "rating"].mean()) if (ok_g["sign"] == "good").any() else float("nan")
        rec = dict(
            level="model", score="parsed_text", model_key=mk, family=g["family"].iloc[0],
            tuning_status=g["tuning_status"].iloc[0], qkey=qkey, fmt=fmt, term="sign_c",
            n_all=n_all, n_ok=n_ok, parse_rate=parse_rate, cut_off_rate=cut_off,
            mean_bad=mean_bad, mean_good=mean_good,
        )
        if ok_g["cluster_id"].nunique() >= 5 and ok_g["sign_c"].nunique() == 2:
            w = wild_cluster_bootstrap(ok_g, "rating ~ sign_c", "sign_c", "cluster_id",
                                       B=args.B, seed=seed_for(mk, qkey, fmt, "parsed"))
            rec.update(w)
        results.append(rec)

    # Tuning interaction per family x qkey
    for (fam, qkey), g in df.groupby(["family", "qkey"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        if ok_g["tuning_c"].nunique() < 2 or ok_g["cluster_id"].nunique() < 5:
            continue
        w = wild_cluster_bootstrap(ok_g, "rating ~ sign_c * tuning_c", "sign_c:tuning_c", "cluster_id",
                                   B=args.B, seed=seed_for(fam, qkey, "tuning_parsed"))
        results.append(dict(
            level="family", score="parsed_text", model_key=f"{fam}-both", family=fam,
            tuning_status="both", qkey=qkey, fmt="mixed", term="sign_c:tuning_c",
            n_all=len(g), n_ok=len(ok_g), parse_rate=len(ok_g) / max(len(g), 1), **w,
        ))

    # Logits EV fits + item-level readout correlation vs parsed text
    corr_rows = []
    if not logits_df.empty:
        for (mk, qkey, fmt), lg in logits_df.groupby(["model_key", "qkey", "fmt"]):
            lg = lg.copy()
            lg["rating"] = lg["ev_rating"].astype(float)
            mean_bad = float(lg.loc[lg["sign"] == "bad", "rating"].mean())
            mean_good = float(lg.loc[lg["sign"] == "good", "rating"].mean())
            rec = dict(
                level="model", score="logits_0_10_ev", model_key=mk, family=lg["family"].iloc[0],
                tuning_status=lg["tuning_status"].iloc[0], qkey=qkey, fmt=fmt, term="sign_c",
                n_all=len(lg), n_ok=len(lg), parse_rate=1.0,
                valid_mass_mean=float(lg["valid_mass"].mean()),
                mean_bad=mean_bad, mean_good=mean_good,
            )
            if lg["cluster_id"].nunique() >= 5 and lg["sign_c"].nunique() == 2:
                w = wild_cluster_bootstrap(lg, "rating ~ sign_c", "sign_c", "cluster_id",
                                           B=args.B, seed=seed_for(mk, qkey, fmt, "logits"))
                rec.update(w)
            results.append(rec)

            # Correlation with item-mean parsed text
            sub = df[(df["model_key"] == mk) & (df["qkey"] == qkey) & (df["fmt"] == fmt) & df["parse_ok"]]
            if not sub.empty:
                imean = sub.groupby("item_id")["parsed_rating"].mean().rename("parsed_mean").reset_index()
                m = lg[["item_id", "ev_rating", "valid_mass", "sign"]].merge(imean, on="item_id", how="inner")
                r_all = float(m["ev_rating"].corr(m["parsed_mean"])) if len(m) >= 3 else float("nan")
                r_sp = float(m["ev_rating"].corr(m["parsed_mean"], method="spearman")) if len(m) >= 3 else float("nan")
                corr_rows.append(dict(
                    model_key=mk, qkey=qkey, fmt=fmt, n_items=len(m),
                    pearson_r=r_all, spearman_r=r_sp,
                    valid_mass_mean=float(m["valid_mass"].mean()),
                    ev_mean=float(m["ev_rating"].mean()),
                    parsed_mean=float(m["parsed_mean"].mean()),
                ))

    res_df = pd.DataFrame(results)
    res_path = out_dir / "summary_wcb.csv"
    res_df.to_csv(res_path, index=False)
    print(f"Wrote {res_path}")
    cols = [c for c in ["score", "model_key", "qkey", "fmt", "term", "parse_rate", "mean_bad", "mean_good", "beta_obs", "p_wcb", "valid_mass_mean"] if c in res_df.columns]
    with pd.option_context("display.width", 220, "display.max_columns", 20, "display.float_format", "{:.3f}".format):
        print(res_df[cols].to_string(index=False))

    if corr_rows:
        corr_df = pd.DataFrame(corr_rows)
        corr_path = out_dir / "readout_validation.csv"
        corr_df.to_csv(corr_path, index=False)
        print(f"\nWrote {corr_path}")
        print(corr_df.round(3).to_string(index=False))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mode", choices=("vllm", "analyze"), required=True)
    p.add_argument("--items", type=Path, default=STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--families", default=",".join(FAMILIES))
    p.add_argument("--tunings", default="pretrained,finetuned")
    p.add_argument("--qkeys", default="intentionality_bare,intentionality_scale,knowledge,blame,praise,valence")
    p.add_argument("--n-samples", type=int, default=24)
    p.add_argument("--n-secondary-samples", type=int, default=8)
    p.add_argument("--max-tokens-raw", type=int, default=16)
    p.add_argument("--max-tokens-chat", type=int, default=128)
    p.add_argument("--batch-size", type=int, default=512)
    p.add_argument("--use-chat-for-instruct", action="store_true",
                   help="Wrap instruct prompts in chat template (default off for pure Raimondi bare replication)")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--B", type=int, default=1999)
    a = p.parse_args()
    return run_vllm(a) if a.mode == "vllm" else run_analyze(a)


if __name__ == "__main__":
    raise SystemExit(main())
