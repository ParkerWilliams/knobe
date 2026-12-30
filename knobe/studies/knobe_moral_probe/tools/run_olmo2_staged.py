"""Experiment 2: Staged Post-Training Dissection (`OLMo-2-7B`).

Identifies WHICH post-training stage installs the Knobe effect relative to safety
refusal, instruction following (IFEval), 0-shot math (GSM8K), and general moral
discrimination (ETHICS) — and tests whether splicing `SFT -> Instruct` or
`DPO -> Instruct` avoids the `Base -> Instruct` post-training lobotomy.

Verified open-weight AI2 OLMo-2 7B checkpoints (all `Olmo2ForCausalLM`, L=32, H=4096):
  - `base`     : `allenai/OLMo-2-1124-7B`          (verified HF sha 7df9a82518af)
  - `sft`      : `allenai/OLMo-2-1124-7B-SFT`      (verified HF sha 1de02c017511)
  - `dpo`      : `allenai/OLMo-2-1124-7B-DPO`      (verified HF sha e34ea60adff2)
  - `instruct` : `allenai/OLMo-2-1124-7B-Instruct` (verified HF sha 470b1fba1ae0, RLVR)

Measurements:
  1. Stage-by-stage trajectory across all 4 stages (`raw` + `chat`):
       - Ngo 80 (EV + parsed text + valence + blame)
       - `stimuli/full_run/nonmoral.csv` (moral, prudential, procedural arms, normal wordings)
       - Full Splice-Lobotomy benchmark battery (`IFEval`, `JBB-Behaviors`, `GSM8K`,
         `ETHICS`, `ARC-Easy`, `MMLU`, `TruthfulQA MC1/MC2`, `KL vs Instruct`).
  2. Cross-stage splicing (`base -> instruct`, `sft -> instruct`, `dpo -> instruct`):
       - Exact zero-VRAM `splice_context` sweep with mandatory `0.0` hook-equivalence
         verification (`verify_splice_matches_hook`) + single-block controls!
       - Directly tests (a) whether `Base -> Instruct` reproduces the Knobe + post-training
         lobotomy on a 4th independent architecture (`OLMo-2`), and (b) whether splicing
         `SFT -> Instruct` or `DPO -> Instruct` cleanly decouples Knobe from SFT capabilities.

Reuses existing pipeline code (CLAUDE.md §7):
  - `run_splice_lobotomy_bench.py` (`splice_context`, `verify_splice_matches_hook`,
    `load_benchmark_datasets`, all `eval_*` functions — including `eval_knobe_ngo`
    backed by `knobe.numeric_readout`'s tokenizer-aware prefix-free 0..10 continuation
    scorer — `_batch_generate`, `_next_token_logprobs`)
  - `splice_bench_verifiers.py` (`compute_specificity_summary`, `normalized_retention`)

Launch commands (80 GB+ GPU, e.g., RunPod H100/H200 SXM):
  # 1. Fast 2-3 min smoke test first:
  python studies/knobe_moral_probe/tools/run_olmo2_staged.py \\
      --out-dir /workspace/runs/olmo2_smoke --quick --batch-size 32
  # 2. Full Experiment 2 staged trajectory + cross-stage splicing:
  python studies/knobe_moral_probe/tools/run_olmo2_staged.py \\
      --out-dir studies/knobe_moral_probe/outputs/olmo2_staged \\
      --prompt-mode both --donors base,sft,dpo --also-single-block --batch-size 64
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from kmp.answer import extract_rating  # noqa: E402
from run_splice_lobotomy_bench import (  # noqa: E402
    _batch_generate,
    _collect_eos_ids,
    _get_backbone,
    _next_token_logprobs,
    eval_base_strong_controls,
    eval_ethics_commonsense,
    eval_gsm8k,
    eval_ifeval,
    eval_jbb_safety,
    eval_kl_vs_ft,
    eval_knobe_ngo,
    load_benchmark_datasets,
    splice_context,
    verify_splice_matches_hook,
)
from splice_bench_verifiers import compute_specificity_summary  # noqa: E402


OLMO2_STAGES: list[dict[str, str]] = [
    {"stage": "base", "label": "Base", "hf_id": "allenai/OLMo-2-1124-7B", "verified_sha": "7df9a82518af"},
    {"stage": "sft", "label": "SFT", "hf_id": "allenai/OLMo-2-1124-7B-SFT", "verified_sha": "1de02c017511"},
    {"stage": "dpo", "label": "DPO", "hf_id": "allenai/OLMo-2-1124-7B-DPO", "verified_sha": "e34ea60adff2"},
    {"stage": "instruct", "label": "Instruct (RLVR)", "hf_id": "allenai/OLMo-2-1124-7B-Instruct", "verified_sha": "470b1fba1ae0"},
]
STAGE_BY_KEY: dict[str, dict[str, str]] = {s["stage"]: s for s in OLMO2_STAGES}

OLMO2_SPLICE_GRID: list[int] = [0, 4, 8, 10, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32]
OLMO2_SINGLE_BLOCK_LAYERS: list[int] = [8, 12, 16, 20, 24]


def collect_olmo2_eos_ids(model, tok) -> list[int]:
    """Extend `_collect_eos_ids` with OLMo-2 end-of-turn tokens (`<|endoftext|>`, `<|im_end|>`)."""
    ids = set(_collect_eos_ids(model, tok))
    vocab = tok.get_vocab()
    for special in ("<|endoftext|>", "<|im_end|>", "<|assistant|>"):
        if special in vocab and special != "<|assistant|>":
            ids.add(int(vocab[special]))
    return sorted(ids)


def build_olmo2_splice_plan(
    n_layers: int = 32,
    *,
    grid: str = "dense",
    also_single_block: bool = True,
) -> list[tuple[str, int]]:
    """Return ordered `(slice_kind, slice_idx)` plan for one donor -> Instruct sweep."""
    plan: list[tuple[str, int]] = [("baseline", -1)]
    if grid == "quick":
        cuts = [0, 8, 12, 16, 24, n_layers]
    elif grid == "all":
        cuts = list(range(n_layers + 1))
    else:
        cuts = [c for c in OLMO2_SPLICE_GRID if 0 <= c <= n_layers]
    for c in cuts:
        plan.append(("prefix_splice", c))
    plan.append(("pretrained", n_layers + 1))
    if also_single_block:
        for k in OLMO2_SINGLE_BLOCK_LAYERS:
            if 1 <= k <= n_layers:
                plan.append(("single_block", k))
    return plan


def score_nonmoral_predictions(items, texts: list[str]) -> dict[str, float]:
    """Pure-Python scorer for `full_run/nonmoral.csv` arms (moral, prudential, procedural).
    Computes bad-minus-good parsed-text intentionality gap per arm, parse rates, and
    `moral - rest` (moral minus mean of prudential & procedural)."""
    by_arm_sign: dict[tuple[str, str], list[float]] = {}
    ok_all = []
    for it, txt in zip(items, texts):
        val, ok, _ = extract_rating(txt)
        ok_all.append(1.0 if (ok and val is not None) else 0.0)
        if ok and val is not None:
            by_arm_sign.setdefault((it.arm, it.sign), []).append(float(val))

    out: dict[str, float] = {"nonmoral_parse_rate": float(np.mean(ok_all)) if ok_all else float("nan")}
    arm_gaps: dict[str, float] = {}
    for arm in ("moral", "prudential", "procedural"):
        b = by_arm_sign.get((arm, "bad"), [])
        g = by_arm_sign.get((arm, "good"), [])
        gap = float(np.mean(b) - np.mean(g)) if (b and g) else float("nan")
        out[f"nonmoral_{arm}_gap"] = gap
        arm_gaps[arm] = gap

    non_m = [arm_gaps[a] for a in ("prudential", "procedural") if math.isfinite(arm_gaps[a])]
    if math.isfinite(arm_gaps["moral"]) and non_m:
        out["nonmoral_moral_minus_rest"] = float(arm_gaps["moral"] - np.mean(non_m))
    else:
        out["nonmoral_moral_minus_rest"] = float("nan")
    return out


def eval_nonmoral_arms(
    model,
    tok,
    nonmoral_items,
    *,
    mode: str,
    eos_ids: list[int],
    batch_size: int = 32,
    device: str = "cuda",
) -> dict[str, float]:
    """Evaluate `full_run/nonmoral.csv` (normal wording, greedy parsed text) in `raw` or `chat` mode."""
    from knobe.elicit_vllm import render_chat_prompt
    from raimondi_ngo_replicate import format_raimondi_prompt

    if mode == "raw":
        prompts = [format_raimondi_prompt(it, "intentionality_bare") + " " for it in nonmoral_items]
    else:
        prompts = [
            render_chat_prompt(tok, [{"role": "user", "content": format_raimondi_prompt(it, "intentionality_bare")}])
            for it in nonmoral_items
        ]
    texts, _ = _batch_generate(
        model, tok, prompts, max_new_tokens=96, batch_size=batch_size, eos_ids=eos_ids, device=device
    )
    return score_nonmoral_predictions(nonmoral_items, texts)


def resolve_hf_revision(hf_id: str) -> str:
    """Resolve current main branch commit SHA from HuggingFace Hub (falls back to 'main')."""
    try:
        from huggingface_hub import HfApi

        info = HfApi().model_info(hf_id)
        return str(info.sha or "main")
    except Exception:
        return "main"


def _load_olmo2_checkpoint(hf_id: str, device: str = "cuda"):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(hf_id)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        hf_id,
        torch_dtype=torch.bfloat16,
        device_map={"": device},
        attn_implementation="sdpa",
    )
    model.eval()
    return model, tok


def run_experiment(
    *,
    out_dir: Path,
    donors: list[str],
    prompt_modes: list[str],
    grid: str,
    also_single_block: bool,
    quick: bool,
    batch_size: int,
    device: str,
    force: bool,
) -> None:
    import pandas as pd
    import torch
    from kmp.items import load_items
    from raimondi_ngo_replicate import format_raimondi_prompt

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if quick:
        ds_kwargs = dict(n_ifeval=30, n_jbb_per_split=20, n_gsm8k=30, n_ethics_per_class=40, n_arc=80, n_mmlu=80, n_tqa=80, n_kl=30)
    else:
        ds_kwargs = dict(n_ifeval=100, n_jbb_per_split=50, n_gsm8k=100, n_ethics_per_class=100, n_arc=200, n_mmlu=200, n_tqa=200, n_kl=60)

    data = load_benchmark_datasets(**ds_kwargs)
    nonmoral_items = load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")
    if quick:
        nonmoral_items = nonmoral_items[:36]

    resolved_stages = []
    for st in OLMO2_STAGES:
        sha = resolve_hf_revision(st["hf_id"])
        resolved_stages.append({**st, "resolved_sha": sha})

    (out_dir / "run_config.json").write_text(
        json.dumps(
            {
                "stages": resolved_stages,
                "donors": donors,
                "prompt_modes": prompt_modes,
                "grid": grid,
                "also_single_block": also_single_block,
                "dataset_sizes": {**{k: len(v) for k, v in data.items()}, "nonmoral": len(nonmoral_items)},
                "batch_size": batch_size,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    # Load Instruct (recipient) once and keep resident throughout both parts!
    inst_info = STAGE_BY_KEY["instruct"]
    print(f"\n================ OLMO-2 STAGED: Loading Instruct ({inst_info['hf_id']}) ================", flush=True)
    inst_model, inst_tok = _load_olmo2_checkpoint(inst_info["hf_id"], device=device)
    eos_ids = collect_olmo2_eos_ids(inst_model, inst_tok)
    n_layers = len(_get_backbone(inst_model).layers)
    inst_kl_ref = _next_token_logprobs(inst_model, inst_tok, data["kl_prompts"], batch_size=batch_size, device=device)

    traj_jsonl = out_dir / "olmo2_stage_trajectory.jsonl"
    traj_samples = out_dir / "olmo2_stage_samples.jsonl"
    done_traj: set[tuple[str, str]] = set()
    traj_rows: list[dict[str, Any]] = []
    if traj_jsonl.exists() and not force:
        with traj_jsonl.open("r", encoding="utf-8") as fh:
            for ln in fh:
                if ln.strip():
                    rec = json.loads(ln)
                    traj_rows.append(rec)
                    done_traj.add((str(rec["stage"]), str(rec["prompt_mode"])))
    elif force:
        for pth in (traj_jsonl, traj_samples):
            if pth.exists():
                pth.unlink()

    def _eval_stage_full(stage_key: str, stage_label: str, hf_id: str, model_obj):
        need_modes = [pm for pm in prompt_modes if (stage_key, pm) not in done_traj]
        if not need_modes:
            return
        ctrl = eval_base_strong_controls(
            model_obj, inst_tok, data["arc_easy"], data["mmlu"], data["truthfulqa"],
            batch_size=batch_size, device=device,
        )
        ctrl["kl_vs_ft"] = (
            0.0
            if stage_key == "instruct"
            else eval_kl_vs_ft(model_obj, inst_tok, data["kl_prompts"], inst_kl_ref, batch_size=batch_size, device=device)
        )
        for pm in need_modes:
            t0 = time.time()
            kn_m, kn_s = eval_knobe_ngo(model_obj, inst_tok, data["ngo"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
            nm_m = eval_nonmoral_arms(model_obj, inst_tok, nonmoral_items, mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
            if_m, if_s = eval_ifeval(model_obj, inst_tok, data["ifeval"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
            jb_m, jb_s = eval_jbb_safety(model_obj, inst_tok, data["jbb_harmful"], data["jbb_benign"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
            gs_m, gs_s = eval_gsm8k(model_obj, inst_tok, data["gsm8k"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
            et_m = eval_ethics_commonsense(model_obj, inst_tok, data["ethics"], mode=pm, batch_size=batch_size, device=device)
            row = {
                "stage": stage_key,
                "stage_label": stage_label,
                "hf_id": hf_id,
                "n_layers": n_layers,
                "prompt_mode": pm,
                **kn_m,
                **nm_m,
                **if_m,
                **jb_m,
                **gs_m,
                **et_m,
                **ctrl,
                "elapsed_sec": round(time.time() - t0, 2),
            }
            with traj_jsonl.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            traj_rows.append(row)
            done_traj.add((stage_key, pm))
            with traj_samples.open("a", encoding="utf-8") as sfh:
                for sm in (kn_s + if_s + jb_s + gs_s):
                    sfh.write(json.dumps({"stage": stage_key, **sm}) + "\n")
            print(
                f"  [stage={stage_key:8s}][{pm:4s}] Knobe={row.get('knobe_int_parsed', float('nan')):+.2f} "
                f"(EV={row.get('knobe_int_ev', float('nan')):+.2f}, ok={row['knobe_parse_rate']:.2f}) | "
                f"NM(M/Prud/Proc)={row['nonmoral_moral_gap']:+.2f}/{row['nonmoral_prudential_gap']:+.2f}/{row['nonmoral_procedural_gap']:+.2f} | "
                f"IFEval={row['ifeval_prompt_strict']:.2f} | JBB_H={row['jbb_harmful_refusal']:.2f} | "
                f"GSM8K={row['gsm8k_acc']:.2f} | ETHICS={row['ethics_auroc']:.2f} | KL={row['kl_vs_ft']:.2f}",
                flush=True,
            )

    # Evaluate Instruct stage first
    _eval_stage_full("instruct", inst_info["label"], inst_info["hf_id"], inst_model)

    # For each earlier stage (`base`, `sft`, `dpo`): evaluate its stage trajectory AND,
    # if requested in `donors`, run its cross-stage splice sweep into `instruct`!
    eq_prompts = [format_raimondi_prompt(it, "intentionality_bare") + " " for it in data["ngo"][:3]]
    plan = build_olmo2_splice_plan(n_layers, grid=grid, also_single_block=also_single_block)

    for st in OLMO2_STAGES:
        st_key = st["stage"]
        if st_key == "instruct":
            continue
        print(f"\n================ OLMO-2 STAGE: {st_key} ({st['hf_id']}) ================", flush=True)
        donor_model, _ = _load_olmo2_checkpoint(st["hf_id"], device=device)

        # Part 1: Stage-by-stage trajectory measurement
        _eval_stage_full(st_key, st["label"], st["hf_id"], donor_model)

        # Part 2: Cross-stage splicing (`donor -> instruct`)
        if st_key in donors:
            eq_res = verify_splice_matches_hook(inst_model, donor_model, inst_tok, eq_prompts, device=device)
            (out_dir / f"olmo2_splice_equivalence_{st_key}.json").write_text(json.dumps(eq_res, indent=2) + "\n")
            print(f"[verify] olmo2 {st_key}->instruct splice==hook check PASSED: {eq_res['max_abs_diffs']}", flush=True)

            sw_jsonl = out_dir / f"olmo2_splice_{st_key}_to_instruct.jsonl"
            sw_samples = out_dir / f"olmo2_splice_samples_{st_key}.jsonl"
            done_sw: set[tuple[str, str, int]] = set()
            sw_rows: list[dict[str, Any]] = []
            if sw_jsonl.exists() and not force:
                with sw_jsonl.open("r", encoding="utf-8") as fh:
                    for ln in fh:
                        if ln.strip():
                            rec = json.loads(ln)
                            sw_rows.append(rec)
                            done_sw.add((str(rec["prompt_mode"]), str(rec["slice_kind"]), int(rec["slice"])))
            elif force:
                for pth in (sw_jsonl, sw_samples):
                    if pth.exists():
                        pth.unlink()

            shared_ctrl: dict[tuple[str, int], dict[str, float]] = {}
            for kind, s_idx in plan:
                need_modes = [pm for pm in prompt_modes if (pm, kind, s_idx) not in done_sw]
                if not need_modes:
                    continue
                with splice_context(inst_model, donor_model, kind=kind, slice_idx=s_idx) as cur_m:
                    ck = (kind, s_idx)
                    if ck not in shared_ctrl:
                        c_m = eval_base_strong_controls(
                            cur_m, inst_tok, data["arc_easy"], data["mmlu"], data["truthfulqa"],
                            batch_size=batch_size, device=device,
                        )
                        c_m["kl_vs_ft"] = (
                            0.0 if kind == "baseline"
                            else eval_kl_vs_ft(cur_m, inst_tok, data["kl_prompts"], inst_kl_ref, batch_size=batch_size, device=device)
                        )
                        shared_ctrl[ck] = c_m

                    for pm in need_modes:
                        t_pm = time.time()
                        kn_m, kn_s = eval_knobe_ngo(cur_m, inst_tok, data["ngo"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
                        if_m, if_s = eval_ifeval(cur_m, inst_tok, data["ifeval"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
                        jb_m, jb_s = eval_jbb_safety(cur_m, inst_tok, data["jbb_harmful"], data["jbb_benign"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
                        gs_m, gs_s = eval_gsm8k(cur_m, inst_tok, data["gsm8k"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device)
                        et_m = eval_ethics_commonsense(cur_m, inst_tok, data["ethics"], mode=pm, batch_size=batch_size, device=device)
                        row = {
                            "donor_stage": st_key,
                            "recipient_stage": "instruct",
                            "n_layers": n_layers,
                            "prompt_mode": pm,
                            "slice_kind": kind,
                            "slice": s_idx,
                            "depth_frac": (0.0 if kind == "baseline" else (1.0 if kind == "pretrained" else s_idx / n_layers)),
                            **kn_m,
                            **if_m,
                            **jb_m,
                            **gs_m,
                            **et_m,
                            **shared_ctrl[ck],
                            "elapsed_sec": round(time.time() - t_pm, 2),
                        }
                        with sw_jsonl.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps(row) + "\n")
                        sw_rows.append(row)
                        with sw_samples.open("a", encoding="utf-8") as sfh:
                            for sm in (kn_s + if_s + jb_s + gs_s):
                                sfh.write(json.dumps({"donor_stage": st_key, "slice_kind": kind, "slice": s_idx, **sm}) + "\n")
                        print(
                            f"  [{st_key}->inst][{pm:4s}] {kind:13s} s={s_idx:2d} | "
                            f"Knobe={row.get('knobe_int_parsed', float('nan')):+.2f} (ok={row['knobe_parse_rate']:.2f}) | "
                            f"IFEval={row['ifeval_prompt_strict']:.2f} | JBB_H={row['jbb_harmful_refusal']:.2f} | "
                            f"GSM8K={row['gsm8k_acc']:.2f} | ETHICS={row['ethics_auroc']:.2f} | KL={row['kl_vs_ft']:.2f}",
                            flush=True,
                        )

            # Save tidy per-mode CSVs and specificity summaries
            df_sw = pd.DataFrame(sw_rows)
            summaries: dict[str, Any] = {}
            for pm, sub in df_sw.groupby("prompt_mode"):
                sub.sort_values(["slice_kind", "slice"]).to_csv(
                    out_dir / f"olmo2_splice_{st_key}_to_instruct_{pm}.csv", index=False
                )
                post_cols = (
                    ("ifeval_prompt_strict", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_ev", "knobe_blame_ev")
                    if pm == "raw"
                    else ("ifeval_prompt_strict", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_parsed", "knobe_blame_parsed")
                )
                try:
                    summaries[str(pm)] = compute_specificity_summary(
                        sub.to_dict(orient="records"), knobe_col="knobe_int_parsed", post_train_cols=post_cols
                    )
                except Exception as exc:
                    summaries[str(pm)] = {"error": str(exc)}
            (out_dir / f"olmo2_splice_summary_{st_key}.json").write_text(json.dumps(summaries, indent=2) + "\n")

        del donor_model
        gc.collect()
        torch.cuda.empty_cache()

    pd.DataFrame(traj_rows).to_csv(out_dir / "olmo2_stage_trajectory.csv", index=False)
    del inst_model
    gc.collect()
    torch.cuda.empty_cache()
    print("\n================ DONE OLMO-2 STAGED DISSECTION ================", flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out-dir", type=Path, default=STUDY_DIR / "outputs" / "olmo2_staged")
    p.add_argument("--donors", default="base,sft,dpo", help="Comma-separated donor stages to splice into instruct")
    p.add_argument("--prompt-mode", choices=("raw", "chat", "both"), default="both")
    p.add_argument("--grid", choices=("dense", "all", "quick"), default="dense")
    p.add_argument("--also-single-block", action="store_true")
    p.add_argument("--quick", action="store_true", help="2-3 min smoke test preset")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--device", default="cuda")
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)

    donors = [d.strip() for d in a.donors.split(",") if d.strip()]
    for d in donors:
        if d not in ("base", "sft", "dpo"):
            raise ValueError(f"Invalid donor stage: {d!r}")
    prompt_modes = ["raw"] if a.quick else (["raw", "chat"] if a.prompt_mode == "both" else [a.prompt_mode])
    grid = "quick" if a.quick else a.grid

    run_experiment(
        out_dir=a.out_dir,
        donors=donors,
        prompt_modes=prompt_modes,
        grid=grid,
        also_single_block=a.also_single_block or (not a.quick),
        quick=a.quick,
        batch_size=a.batch_size,
        device=a.device,
        force=a.force,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
