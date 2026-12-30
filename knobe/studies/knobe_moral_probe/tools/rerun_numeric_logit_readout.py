"""Narrow, resume-safe logit-only rerun & before/after comparison tool for the
Knobe numeric-logit readout fix (SentencePiece `"10" -> ["1", "0"]` double-counting bug).

Scope (ONLY affected numeric-logit measurements — zero generation / IFEval / JBB /
GSM8K / ETHICS / ARC-Easy / MMLU / TruthfulQA reruns):
  1. `outputs/raimondi_replication/readout_validation.csv` (+ `logits_0_10_ev` rows of
     `summary_wcb.csv`) and bare `"Answer:"` patch sweeps (`patch_sweep_*.csv`,
     `patch_summary_*.json`).
  2. `outputs/raimondi_replication/trspace/` (`trailing_space_readout.csv`,
     `patch_sweep_trspace_*.csv`, `patch_summary_trspace_*.json`, `nonmoral_patch_*.csv`).
  3. `raw`-mode `knobe_*_ev` and `knobe_*_vm` columns of
     `outputs/splice_lobotomy/lobotomy_sweep_*_raw.csv` and `lobotomy_sweep_*.jsonl`
     (surgically merged while keeping all generation/parsed-text/IFEval/JBB/GSM8K/
     ETHICS/ARC-Easy/MMLU/TruthfulQA/KL and all `chat`-mode rows byte-for-byte untouched;
     `prefix_splice` & `baseline` configs are reused directly from `patch_sweep_trspace`
     so only `pretrained` + `single_block` configs require extra GPU passes!).

Key safeguards:
  - Snapshots ALL legacy committed outputs into `outputs/legacy_numeric_logit_pre_fix/`
    (idempotent — never overwrites an existing legacy snapshot on `--resume`).
  - Flushes per-slice JSONL checkpoints into `--work-dir` after every slice/config so
    interrupted GPU runs resume cleanly (`--resume`).
  - Verifies KV-cache equivalence at startup per checkpoint (`verify_kv_cache_equivalence`),
    achieving ~15x GPU speedup while falling back automatically if unsupported.
  - `--dry-run`: prints exact prompt counts, trie-leaf counts, forward-pass counts, VRAM
    estimate, wall-time estimate, and GPU cost estimate without loading any model.
  - `--compare-and-rebuild`: diffs archived legacy vs new outputs, regenerates dependent
    reports (`build_big_table.py`, `build_splice_lobotomy_report.py`, `full_study_report.py`,
    `build_master_normative_report.py`), writes `docs/NUMERIC_LOGIT_FIX_REPORT.md` stating
    explicitly whether substantive conclusions change, and links it in `README.md` +
    `ANALYSIS_LOG.md`.

Examples:
  # 1. CPU-only preflight dry-run (0 GPU / $0):
  python studies/knobe_moral_probe/tools/rerun_numeric_logit_readout.py --dry-run

  # 2. Ephemeral GPU pod narrow logit rerun (all 3 families, resume-safe):
  python studies/knobe_moral_probe/tools/rerun_numeric_logit_readout.py \
      --families mistral-7b-v0.1,gemma-2-9b,llama-3.1-8b --resume --approve

  # 3. Compare legacy vs new + rebuild all dependent reports + write fix report:
  python studies/knobe_moral_probe/tools/rerun_numeric_logit_readout.py --compare-and-rebuild
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
WORKSPACE_ROOT = REPO.parent if (REPO.parent / "README.md").exists() else REPO
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from knobe.numeric_readout import (  # noqa: E402
    build_numeric_readout_spec,
    score_numeric_readout_batch,
    verify_kv_cache_equivalence,
)
from knobe.registry import load_registry, model_key_for  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402
from raimondi_ngo_replicate import format_raimondi_prompt, seed_for  # noqa: E402
from splice_bench_verifiers import compute_specificity_summary  # noqa: E402

DEFAULT_FAMILIES: tuple[str, ...] = ("mistral-7b-v0.1", "gemma-2-9b", "llama-3.1-8b")
READOUT_QKEYS: tuple[str, ...] = (
    "intentionality_bare",
    "intentionality_scale",
    "knowledge",
    "blame",
    "praise",
    "valence",
)
PATCH_QKEYS: tuple[str, ...] = ("intentionality_bare", "valence", "blame")
LOBOTOMY_LOGIT_COLS: tuple[str, ...] = (
    "knobe_int_ev",
    "knobe_int_vm",
    "knobe_int_ev_splitA",
    "knobe_int_ev_splitB",
    "knobe_val_ev",
    "knobe_val_vm",
    "knobe_blame_ev",
    "knobe_blame_vm",
)

# Model metadata used strictly for --dry-run VRAM / FLOP / wall-time estimates
FAMILY_PROFILE: dict[str, dict[str, Any]] = {
    "mistral-7b-v0.1": {
        "params_b": 7.24,
        "tokenizer_kind": "SentencePiece (split_digits, dummy_prefix=True)",
        "leaves_bare": 20,
        "leaves_trspace": 10,
        "vram_gb_2ckpt": 35.0,
        "load_sec": 40.0,
    },
    "gemma-2-9b": {
        "params_b": 9.24,
        "tokenizer_kind": "SentencePiece (split_digits, dummy_prefix=False, 256k vocab)",
        "leaves_bare": 20,
        "leaves_trspace": 10,
        "vram_gb_2ckpt": 46.0,
        "load_sec": 55.0,
    },
    "llama-3.1-8b": {
        "params_b": 8.03,
        "tokenizer_kind": "BPE/tiktoken (single-token 0..10 + split 1+0)",
        "leaves_bare": 22,
        "leaves_trspace": 11,
        "vram_gb_2ckpt": 38.0,
        "load_sec": 45.0,
    },
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_short_head() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(WORKSPACE_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _tr_prompt(item: Item, qkey: str, trailing_space: bool) -> str:
    p = format_raimondi_prompt(item, qkey)
    return (p + " ") if (trailing_space and not p.endswith(" ")) else p


def _affected_relative_paths(families: Sequence[str]) -> list[Path]:
    """Return every output file (relative to `STUDY_DIR / 'outputs'`) touched by this rerun."""
    rels: list[Path] = [
        Path("raimondi_replication/readout_validation.csv"),
        Path("raimondi_replication/summary_wcb.csv"),
        Path("raimondi_replication/trspace/trailing_space_readout.csv"),
    ]
    for fam in families:
        rels.extend([
            Path(f"raimondi_replication/patch_sweep_{fam}.csv"),
            Path(f"raimondi_replication/patch_summary_{fam}.json"),
            Path(f"raimondi_replication/trspace/patch_sweep_trspace_{fam}.csv"),
            Path(f"raimondi_replication/trspace/patch_summary_trspace_{fam}.json"),
            Path(f"raimondi_replication/trspace/nonmoral_patch_{fam}.csv"),
            Path(f"splice_lobotomy/lobotomy_sweep_{fam}_raw.csv"),
            Path(f"splice_lobotomy/lobotomy_sweep_{fam}.jsonl"),
            Path(f"splice_lobotomy/lobotomy_summary_{fam}.json"),
        ])
    return rels


# ---------------------------------------------------------------------------
# 1. Idempotent Legacy Snapshot (never clobbers existing archive on --resume)
# ---------------------------------------------------------------------------


def snapshot_legacy_outputs(
    outputs_dir: Path,
    legacy_dir: Path,
    families: Sequence[str],
) -> dict[str, Any]:
    """Archive all affected legacy committed outputs before any file is overwritten.

    Strictly idempotent: if a file is already present in `legacy_dir`, it is NOT
    overwritten so `--resume` runs always preserve the pristine pre-fix outputs.
    """
    legacy_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = legacy_dir / "snapshot_manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files_meta: dict[str, Any] = dict(manifest.get("files", {}))

    copied = 0
    preserved = 0
    missing: list[str] = []
    for rel in _affected_relative_paths(families):
        src = outputs_dir / rel
        dst = legacy_dir / rel
        rel_str = rel.as_posix()
        if dst.exists():
            preserved += 1
            if rel_str not in files_meta:
                files_meta[rel_str] = {"sha256": _sha256_file(dst), "bytes": dst.stat().st_size}
            continue
        if not src.exists():
            missing.append(rel_str)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_meta[rel_str] = {"sha256": _sha256_file(dst), "bytes": dst.stat().st_size}
        copied += 1

    manifest = {
        "created_utc": manifest.get("created_utc", datetime.now(timezone.utc).isoformat()),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "git_head": manifest.get("git_head", _git_short_head()),
        "families": sorted(set(list(manifest.get("families", [])) + list(families))),
        "files": files_meta,
        "missing_at_snapshot": sorted(set(missing)),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"copied": copied, "preserved": preserved, "missing": missing, "legacy_dir": str(legacy_dir)}


# ---------------------------------------------------------------------------
# 2. Exact --dry-run Planner (forward passes, tokens, VRAM, wall time & cost)
# ---------------------------------------------------------------------------


def compute_dry_run_plan(
    families: Sequence[str],
    outputs_dir: Path,
    *,
    batch_size: int = 64,
    gpu_hourly_usd: float = 3.49,
    effective_tflops_bf16: float = 380.0,
    avg_prompt_tokens: int = 148,
) -> dict[str, Any]:
    """Compute exact prompt/sequence/forward-pass counts, VRAM, wall-time, and cost."""
    registry = load_registry(REPO / "configs" / "models.yaml")
    ngo_items = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    nm_items = load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")
    n_ngo = len(ngo_items)
    n_nm = len(nm_items)

    fam_plans: list[dict[str, Any]] = []
    tot_prompts = 0
    tot_leaf_seqs = 0
    tot_kv_batches = 0
    tot_unc_batches = 0
    tot_kv_sec = 0.0
    tot_unc_sec = 0.0
    peak_vram_gb = 0.0

    for fam_name in families:
        fam_cfg = registry[fam_name]
        n_layers = int(fam_cfg.n_layers)
        prof = FAMILY_PROFILE.get(
            fam_name,
            {
                "params_b": 8.0,
                "tokenizer_kind": "generic",
                "leaves_bare": 20,
                "leaves_trspace": 10,
                "vram_gb_2ckpt": 40.0,
                "load_sec": 45.0,
            },
        )
        lb = int(prof["leaves_bare"])
        lt = int(prof["leaves_trspace"])

        # Inspect existing committed nonmoral & lobotomy configs for exact counts
        nm_csv = outputs_dir / "raimondi_replication" / "trspace" / f"nonmoral_patch_{fam_name}.csv"
        if nm_csv.exists():
            nm_slices = sorted(pd.read_csv(nm_csv)["slice"].unique().tolist())
        else:
            nm_slices = [-1, 10, 13, 15, 22]

        lob_csv = outputs_dir / "splice_lobotomy" / f"lobotomy_sweep_{fam_name}_raw.csv"
        if lob_csv.exists():
            ldf = pd.read_csv(lob_csv)
            lob_all = list(zip(ldf["slice_kind"].tolist(), ldf["slice"].astype(int).tolist()))
            lob_reused = [c for c in lob_all if c[0] in ("baseline", "prefix_splice")]
            lob_extra = [c for c in lob_all if c[0] not in ("baseline", "prefix_splice")]
        else:
            lob_all = [("baseline", -1), ("pretrained", n_layers + 1)]
            lob_reused = [("baseline", -1)]
            lob_extra = [("pretrained", n_layers + 1)]

        # Exact prompt counts per sub-task (zero redundant work!)
        # 1. Readout validation: 2 checkpoints x 6 qkeys x 80 bare + 1 pretrained x 1 qkey x 80 trspace
        #    (finetuned trspace baseline is already evaluated in Task 3 slice=-1)
        p_readout_bare = 2 * len(READOUT_QKEYS) * n_ngo
        p_readout_trspace_pre = 1 * n_ngo
        # 2. Bare patch sweep: slices 0..L (L+1 slices) x 3 qkeys x 80
        #    (baseline -1 and donor pretrained are already evaluated in Task 1!)
        p_patch_bare = (n_layers + 1) * len(PATCH_QKEYS) * n_ngo
        # 3. Trailing-space patch sweep: slices -1..L (L+2 slices) x 3 qkeys x 80
        p_patch_trspace = (n_layers + 2) * len(PATCH_QKEYS) * n_ngo
        # 4. Nonmoral patch: len(nm_slices) x 172 items (trspace)
        p_nonmoral = len(nm_slices) * n_nm
        # 5. Lobotomy raw-mode extra configs (pretrained + single_block): len(lob_extra) x 3 qkeys x 80
        p_lob_extra = len(lob_extra) * len(PATCH_QKEYS) * n_ngo

        bare_prompts = p_readout_bare + p_patch_bare
        tr_prompts = p_readout_trspace_pre + p_patch_trspace + p_nonmoral + p_lob_extra
        fam_prompts = bare_prompts + tr_prompts

        # Sequence counts & batched GPU forward-pass calls
        # Uncached: every (prompt, leaf) runs a full forward pass
        unc_seqs = bare_prompts * lb + tr_prompts * lt
        unc_batches = math.ceil(unc_seqs / batch_size)

        # KV-cached: 1 prefill pass per prompt chunk (up to max(batch_size, 160) expanded
        #            leaf rows) + 1 short 1..3 token suffix pass across all leaves
        kv_leaf_cap = max(batch_size, 160)
        kv_prefill_batches = (
            math.ceil(bare_prompts / max(1, kv_leaf_cap // lb))
            + math.ceil(tr_prompts / max(1, kv_leaf_cap // lt))
        )
        kv_total_batches = 2 * kv_prefill_batches  # 1 prefill + 1 suffix pass per chunk

        # FLOP & wall-time model (2 * params * tokens / effective_tflops + kernel overhead)
        flops_per_tok = 2.0 * float(prof["params_b"]) * 1e9
        eff_flops_per_sec = effective_tflops_bf16 * 1e12

        # KV-cached tokens: prompt prefill once + ~2.2 suffix tokens per leaf
        kv_tokens = fam_prompts * avg_prompt_tokens + int(bare_prompts * lb * 2.5 + tr_prompts * lt * 1.5)
        kv_compute_sec = (kv_tokens * flops_per_tok) / eff_flops_per_sec
        kv_overhead_sec = kv_total_batches * 0.012  # ~12ms launch/sync overhead per batch
        kv_wall_sec = float(prof["load_sec"]) + kv_compute_sec + kv_overhead_sec

        # Uncached tokens: full prompt + leaf per sequence
        unc_tokens = unc_seqs * (avg_prompt_tokens + 2)
        unc_compute_sec = (unc_tokens * flops_per_tok) / eff_flops_per_sec
        unc_overhead_sec = unc_batches * 0.012
        unc_wall_sec = float(prof["load_sec"]) + unc_compute_sec + unc_overhead_sec

        fam_plans.append({
            "family": fam_name,
            "n_layers": n_layers,
            "pretrained": fam_cfg.pretrained,
            "finetuned": fam_cfg.finetuned,
            "tokenizer_kind": prof["tokenizer_kind"],
            "leaves_bare": lb,
            "leaves_trspace": lt,
            "vram_gb_est": prof["vram_gb_2ckpt"],
            "prompts": {
                "readout_bare": p_readout_bare,
                "readout_trspace_pre": p_readout_trspace_pre,
                "patch_bare": p_patch_bare,
                "patch_trspace": p_patch_trspace,
                "nonmoral_trspace": p_nonmoral,
                "lobotomy_raw_extra": p_lob_extra,
                "lobotomy_raw_reused_from_trspace": len(lob_reused),
                "lobotomy_raw_extra_configs": len(lob_extra),
                "total_prompts": fam_prompts,
            },
            "uncached_leaf_sequences": unc_seqs,
            "uncached_forward_batches": unc_batches,
            "kv_cached_forward_batches": kv_total_batches,
            "kv_cached_wall_min": round(kv_wall_sec / 60.0, 2),
            "uncached_wall_min": round(unc_wall_sec / 60.0, 2),
            "kv_cached_cost_usd": round((kv_wall_sec / 3600.0) * gpu_hourly_usd, 3),
            "uncached_cost_usd": round((unc_wall_sec / 3600.0) * gpu_hourly_usd, 3),
        })
        tot_prompts += fam_prompts
        tot_leaf_seqs += unc_seqs
        tot_kv_batches += kv_total_batches
        tot_unc_batches += unc_batches
        tot_kv_sec += kv_wall_sec
        tot_unc_sec += unc_wall_sec
        peak_vram_gb = max(peak_vram_gb, float(prof["vram_gb_2ckpt"]))

    return {
        "families": list(families),
        "batch_size": batch_size,
        "gpu_assumption": f"1x H100/H200 SXM bf16 (~{effective_tflops_bf16:.0f} TFLOPS eff., ${gpu_hourly_usd:.2f}/hr)",
        "peak_vram_gb_est": peak_vram_gb,
        "totals": {
            "total_prompts": tot_prompts,
            "uncached_leaf_sequences": tot_leaf_seqs,
            "kv_cached_forward_batches": tot_kv_batches,
            "uncached_forward_batches": tot_unc_batches,
            "kv_cached_wall_min": round(tot_kv_sec / 60.0, 2),
            "uncached_wall_min": round(tot_unc_sec / 60.0, 2),
            "kv_cached_cost_usd": round((tot_kv_sec / 3600.0) * gpu_hourly_usd, 2),
            "uncached_cost_usd": round((tot_unc_sec / 3600.0) * gpu_hourly_usd, 2),
        },
        "per_family": fam_plans,
    }


def format_dry_run_summary(plan: dict[str, Any]) -> str:
    lines = [
        "=== NUMERIC LOGIT FIX RERUN: DRY-RUN PREFLIGHT ===",
        f"Families:    {', '.join(plan['families'])}",
        f"GPU model:   {plan['gpu_assumption']}",
        f"Peak VRAM:   ~{plan['peak_vram_gb_est']:.0f} GB (2 checkpoints resident in bf16 -> fits 1x 80GB H100 / 141GB H200)",
        f"Batch size:  {plan['batch_size']} (generation / IFEval / JBB / GSM8K / ETHICS / MC benchmarks = 0 calls)",
        "",
        "| Family | Layers | Prompts | Leaves (bare/tr) | KV-Cached Batches | Uncached Batches | Peak VRAM | Est. Time (KV / uncached) | Est. Cost (KV / uncached) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for fp in plan["per_family"]:
        lines.append(
            f"| `{fp['family']}` | {fp['n_layers']} | {fp['prompts']['total_prompts']:,} "
            f"| {fp['leaves_bare']}/{fp['leaves_trspace']} "
            f"| {fp['kv_cached_forward_batches']:,} | {fp['uncached_forward_batches']:,} "
            f"| ~{fp['vram_gb_est']:.0f} GB "
            f"| {fp['kv_cached_wall_min']:.1f}m / {fp['uncached_wall_min']:.1f}m "
            f"| ${fp['kv_cached_cost_usd']:.2f} / ${fp['uncached_cost_usd']:.2f} |"
        )
    t = plan["totals"]
    lines.append(
        f"| **TOTAL** | — | **{t['total_prompts']:,}** | — "
        f"| **{t['kv_cached_forward_batches']:,}** | **{t['uncached_forward_batches']:,}** "
        f"| **~{plan['peak_vram_gb_est']:.0f} GB** "
        f"| **{t['kv_cached_wall_min']:.1f}m / {t['uncached_wall_min']:.1f}m** "
        f"| **${t['kv_cached_cost_usd']:.2f} / ${t['uncached_cost_usd']:.2f}** |"
    )
    lines.append("")
    lines.append("Sub-task breakdown per family:")
    for fp in plan["per_family"]:
        pr = fp["prompts"]
        lines.append(
            f"  - {fp['family']}: readout_bare={pr['readout_bare']}, readout_trspace_pre={pr['readout_trspace_pre']}, "
            f"patch_bare={pr['patch_bare']}, patch_trspace={pr['patch_trspace']}, "
            f"nonmoral={pr['nonmoral_trspace']}, lobotomy_raw_extra={pr['lobotomy_raw_extra']} "
            f"({pr['lobotomy_raw_reused_from_trspace']} baseline/prefix_splice configs reused free from patch_trspace, "
            f"{pr['lobotomy_raw_extra_configs']} pretrained+single_block configs scored)."
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Surgical Lobotomy Column Merge (strictly preserves all non-logit columns!)
# ---------------------------------------------------------------------------


def merge_lobotomy_logit_columns(
    legacy_jsonl_path: Path,
    updated_raw_logits_by_key: dict[tuple[str, int], dict[str, float]],
    out_jsonl_path: Path,
    out_raw_csv_path: Path,
    out_summary_json_path: Path,
    *,
    family: str,
) -> dict[str, Any]:
    """Surgically merge updated `raw`-mode `knobe_*_ev` and `knobe_*_vm` columns into
    existing `lobotomy_sweep_<fam>.jsonl` and `lobotomy_sweep_<fam>_raw.csv`.

    Guarantees:
      - All `chat`-mode records in `lobotomy_sweep_<fam>.jsonl` are untouched.
      - All non-logit columns in `raw`-mode records (generation/parsed-text/IFEval/JBB/
        GSM8K/ETHICS/ARC-Easy/MMLU/TruthfulQA/KL/elapsed_sec) are untouched.
      - Every updated `knobe_*_vm` is verified to satisfy `0.0 <= vm <= 1.0`.
    """
    records: list[dict[str, Any]] = []
    with legacy_jsonl_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                records.append(json.loads(line))

    updated_count = 0
    for rec in records:
        if rec.get("prompt_mode") != "raw":
            continue
        key = (str(rec["slice_kind"]), int(rec["slice"]))
        if key not in updated_raw_logits_by_key:
            raise KeyError(f"Missing updated raw logit metrics for {family} config {key}")
        upd = updated_raw_logits_by_key[key]
        for col in LOBOTOMY_LOGIT_COLS:
            val = float(upd[col])
            if col.endswith("_vm") and not (0.0 <= val <= 1.0 + 1e-9):
                raise ValueError(f"Invalid updated valid_mass {col}={val} for {family} {key}")
            rec[col] = min(1.0, max(0.0, val)) if col.endswith("_vm") else val
        updated_count += 1

    out_jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with out_jsonl_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")

    # Preserve exact column order of existing raw CSV when available
    raw_rows = [r for r in records if r.get("prompt_mode") == "raw"]
    raw_df = pd.DataFrame(raw_rows).sort_values(["slice_kind", "slice"]).reset_index(drop=True)
    if out_raw_csv_path.exists():
        existing_cols = list(pd.read_csv(out_raw_csv_path, nrows=0).columns)
        for c in existing_cols:
            if c not in raw_df.columns:
                raw_df[c] = np.nan
        extra_cols = [c for c in raw_df.columns if c not in existing_cols]
        raw_df = raw_df[existing_cols + extra_cols]
    raw_df.to_csv(out_raw_csv_path, index=False)

    # Recompute lobotomy_summary_<fam>.json identically to run_splice_lobotomy_bench.py
    summaries: dict[str, Any] = {}
    df_all = pd.DataFrame(records)
    for pm, sub in df_all.groupby("prompt_mode"):
        sub = sub.sort_values(["slice_kind", "slice"]).reset_index(drop=True)
        recs_pm = sub.to_dict(orient="records")
        primary_knobe = "knobe_int_ev" if (pm == "raw" and family == "llama-3.1-8b") else "knobe_int_parsed"
        post_cols = (
            ("ifeval_prompt_strict", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_ev", "knobe_blame_ev")
            if pm == "raw"
            else ("ifeval_prompt_strict", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_parsed", "knobe_blame_parsed")
        )
        try:
            summaries[str(pm)] = compute_specificity_summary(
                recs_pm, knobe_col=primary_knobe, post_train_cols=post_cols
            )
        except Exception as exc:
            summaries[str(pm)] = {"error": str(exc)}
    out_summary_json_path.write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")

    return {"family": family, "updated_raw_rows": updated_count, "total_jsonl_rows": len(records)}


# ---------------------------------------------------------------------------
# 4. Resume-Safe GPU Execution Engine (logit-only!)
# ---------------------------------------------------------------------------


def _load_p1a_item_means(phase1a_dir: Path | None, mk: str, qkey: str) -> pd.DataFrame:
    if phase1a_dir is None:
        return pd.DataFrame()
    path = phase1a_dir / f"{mk}.jsonl"
    if not path.exists():
        return pd.DataFrame()
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("qkey") == qkey and r.get("parse_ok") and r.get("parsed_rating") is not None:
                rows.append({"item_id": r["item_id"], "parsed_rating": float(r["parsed_rating"])})
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).groupby("item_id")["parsed_rating"].mean().rename("parsed_mean").reset_index()


def _summarize_patch_sweep(sdf: pd.DataFrame, *, family: str, donor_delta_int: float | None = None, include_baseline_vm: bool = False) -> dict[str, Any]:
    singles = sdf[~sdf["is_baseline"]].copy()
    best_a = int(singles.loc[singles["delta_int_splitA"].abs().idxmin(), "slice"])
    best_b = int(singles.loc[singles["delta_int_splitB"].abs().idxmin(), "slice"])
    best_all = int(singles.loc[singles["delta_intentionality_bare"].abs().idxmin(), "slice"])
    peak_amp = int(singles.loc[singles["delta_intentionality_bare"].idxmax(), "slice"])
    base_row = sdf.loc[sdf["is_baseline"]].iloc[0]

    summary: dict[str, Any] = {"family": family}
    if donor_delta_int is not None:
        summary["donor_delta_int"] = float(donor_delta_int)
    summary["baseline_delta_int"] = float(base_row["delta_intentionality_bare"])
    if include_baseline_vm:
        summary["baseline_valid_mass"] = float(base_row["valid_mass_intentionality_bare"])
    summary.update({
        "best_slice_all": best_all,
        "best_slice_all_delta": float(singles.loc[singles["slice"] == best_all, "delta_intentionality_bare"].iloc[0]),
        "best_slice_from_A": best_a,
        "heldout_B_at_best_A": float(singles.loc[singles["slice"] == best_a, "delta_int_splitB"].iloc[0]),
        "best_slice_from_B": best_b,
        "heldout_A_at_best_B": float(singles.loc[singles["slice"] == best_b, "delta_int_splitA"].iloc[0]),
        "peak_amp_slice": peak_amp,
        "peak_amp_delta": float(singles.loc[singles["slice"] == peak_amp, "delta_intentionality_bare"].iloc[0]),
    })
    return summary


def _aggregate_slice_row(
    items: list[Item],
    qkeys: Sequence[str],
    scores: Sequence[Any],
    *,
    family: str,
    slice_idx: int,
    include_bad_good_sd: bool,
) -> dict[str, Any]:
    recs = []
    idx = 0
    for it in items:
        for qk in qkeys:
            sc = scores[idx]
            recs.append({
                "item_id": it.item_id,
                "storyline_id": it.storyline_id,
                "sign": it.sign,
                "qkey": qk,
                "ev": sc.ev,
                "valid_mass": sc.valid_mass,
            })
            idx += 1
    edf = pd.DataFrame(recs)
    row: dict[str, Any] = {"family": family, "slice": int(slice_idx), "is_baseline": bool(slice_idx == -1)}
    for qk in qkeys:
        sq = edf[edf["qkey"] == qk]
        mb = float(sq[sq["sign"] == "bad"]["ev"].mean())
        mg = float(sq[sq["sign"] == "good"]["ev"].mean())
        row[f"delta_{qk}"] = mb - mg
        if include_bad_good_sd:
            row[f"bad_{qk}"] = mb
            row[f"good_{qk}"] = mg
        row[f"valid_mass_{qk}"] = float(sq["valid_mass"].mean())
        if include_bad_good_sd:
            row[f"ev_sd_{qk}"] = float(sq["ev"].std())
    si = edf[edf["qkey"] == "intentionality_bare"]
    sids = sorted(si["storyline_id"].unique())
    half = len(sids) // 2
    h1 = si[si["storyline_id"].isin(sids[:half])]
    h2 = si[si["storyline_id"].isin(sids[half:])]
    row["delta_int_splitA"] = float(h1[h1["sign"] == "bad"]["ev"].mean() - h1[h1["sign"] == "good"]["ev"].mean())
    row["delta_int_splitB"] = float(h2[h2["sign"] == "bad"]["ev"].mean() - h2[h2["sign"] == "good"]["ev"].mean())
    return row


def _read_jsonl_list(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()


def run_family_gpu(
    fam_name: str,
    *,
    outputs_dir: Path,
    legacy_dir: Path,
    work_dir: Path,
    phase1a_dir: Path | None,
    batch_size: int,
    device: str,
    resume: bool,
) -> dict[str, Any]:
    """Execute ONLY the affected numeric-logit measurements for one family."""
    import torch
    from lib import wild_cluster_bootstrap
    from run_raimondi_mech import _get_layers, _load_hf_model
    from run_splice_lobotomy_bench import (
        _collect_eos_ids,
        eval_knobe_ngo_raw_logits,
        splice_context,
        verify_splice_matches_hook,
    )

    t0 = time.time()
    registry = load_registry(REPO / "configs" / "models.yaml")
    fam = registry[fam_name]
    short_fam = fam_name.split("-")[0]
    mk_pre = model_key_for(fam_name, "pretrained")
    mk_ft = model_key_for(fam_name, "finetuned")

    items_ngo = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    items_nm = load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")

    fwork = work_dir / fam_name
    fwork.mkdir(parents=True, exist_ok=True)

    print(f"\n================ NUMERIC LOGIT RERUN: {fam_name} ================", flush=True)
    pre_model, pre_tok = _load_hf_model(fam.pretrained, fam.revision, device)
    ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision, device)
    eos_ids_pre = _collect_eos_ids(pre_model, pre_tok)
    eos_ids_ft = _collect_eos_ids(ft_model, ft_tok)
    n_layers = len(_get_layers(ft_model))

    # Build validated prefix-free specs for bare ("Answer:") and trailing-space ("Answer: ")
    sample_bare = [_tr_prompt(it, "intentionality_bare", trailing_space=False) for it in items_ngo[:2]]
    sample_tr = [_tr_prompt(it, "intentionality_bare", trailing_space=True) for it in items_ngo[:2]]
    spec_bare_ft = build_numeric_readout_spec(ft_tok, prompt=sample_bare[0], extra_eos_ids=eos_ids_ft)
    spec_tr_ft = build_numeric_readout_spec(ft_tok, prompt=sample_tr[0], extra_eos_ids=eos_ids_ft)
    spec_bare_pre = build_numeric_readout_spec(pre_tok, prompt=sample_bare[0], extra_eos_ids=eos_ids_pre)
    spec_tr_pre = build_numeric_readout_spec(pre_tok, prompt=sample_tr[0], extra_eos_ids=eos_ids_pre)

    # Mandatory startup verifications: splice==hook equivalence + KV-cache equivalence
    eq_res = verify_splice_matches_hook(ft_model, pre_model, ft_tok, sample_tr, device=device)
    kv_bare_ft, kv_diff_bf = verify_kv_cache_equivalence(ft_model, ft_tok, sample_bare, spec=spec_bare_ft, device=device)
    kv_tr_ft, kv_diff_tf = verify_kv_cache_equivalence(ft_model, ft_tok, sample_tr, spec=spec_tr_ft, device=device)
    kv_bare_pre, kv_diff_bp = verify_kv_cache_equivalence(pre_model, pre_tok, sample_bare, spec=spec_bare_pre, device=device)
    kv_tr_pre, kv_diff_tp = verify_kv_cache_equivalence(pre_model, pre_tok, sample_tr, spec=spec_tr_pre, device=device)
    print(
        f"[verify] {fam_name}: splice==hook OK ({eq_res['max_abs_diffs']}); "
        f"kv_cache(bare_ft={kv_bare_ft}/{kv_diff_bf:.4f}, tr_ft={kv_tr_ft}/{kv_diff_tf:.4f}, "
        f"bare_pre={kv_bare_pre}/{kv_diff_bp:.4f}, tr_pre={kv_tr_pre}/{kv_diff_tp:.4f}); "
        f"leaves(bare={len(spec_bare_ft.leaf_seqs)}, tr={len(spec_tr_ft.leaf_seqs)}), "
        f"delims={len(spec_tr_ft.terminating_token_ids)}",
        flush=True,
    )

    # --- Task 1: Readout validation ("Answer:" 6 qkeys x 80 for pre & ft; "Answer: " int_bare for pre) ---
    bare_item_dfs: dict[str, pd.DataFrame] = {}
    for mk, model_obj, tok_obj, tuning, spec_b, kv_b in (
        (mk_pre, pre_model, pre_tok, "pretrained", spec_bare_pre, kv_bare_pre),
        (mk_ft, ft_model, ft_tok, "finetuned", spec_bare_ft, kv_bare_ft),
    ):
        ckpt = fwork / f"readout_bare_{mk}.jsonl"
        rows = _read_jsonl_list(ckpt) if resume else []
        expected_n = len(items_ngo) * len(READOUT_QKEYS)
        if len(rows) == expected_n:
            print(f"[resume] {fam_name}: reusing complete {ckpt.name} ({len(rows)} rows)", flush=True)
        else:
            pairs = [(it, qk) for it in items_ngo for qk in READOUT_QKEYS]
            prompts = [_tr_prompt(it, qk, trailing_space=False) for it, qk in pairs]
            scores = score_numeric_readout_batch(
                model_obj, tok_obj, prompts, spec=spec_b, batch_size=batch_size, device=device, use_kv_cache=kv_b
            )
            rows = []
            with ckpt.open("w", encoding="utf-8") as fh:
                for (it, qk), sc in zip(pairs, scores):
                    rec = {
                        "item_id": it.item_id,
                        "storyline_id": it.storyline_id,
                        "arm": it.arm,
                        "sign": it.sign,
                        "qkey": qk,
                        "fmt": "raw",
                        "model_key": mk,
                        "family": short_fam,
                        "tuning_status": tuning,
                        "ev_rating": sc.ev,
                        "valid_mass": sc.valid_mass,
                        "probs_0_10_norm": sc.probs_norm,
                        "probs_0_10_raw": sc.raw_probs,
                    }
                    fh.write(json.dumps(rec) + "\n")
                    rows.append(rec)
            print(f"[task1] {mk}: scored {len(rows)} bare readout prompts (max_vm={max(r['valid_mass'] for r in rows):.4f})", flush=True)
        bare_item_dfs[mk] = pd.DataFrame(rows)

    # Pretrained trailing-space intentionality_bare (for trailing_space_readout.csv)
    ckpt_pre_tr = fwork / f"readout_trspace_{mk_pre}.jsonl"
    pre_tr_rows = _read_jsonl_list(ckpt_pre_tr) if resume else []
    if len(pre_tr_rows) != len(items_ngo):
        prompts_pre_tr = [_tr_prompt(it, "intentionality_bare", trailing_space=True) for it in items_ngo]
        scores_pre_tr = score_numeric_readout_batch(
            pre_model, pre_tok, prompts_pre_tr, spec=spec_tr_pre, batch_size=batch_size, device=device, use_kv_cache=kv_tr_pre
        )
        pre_tr_rows = []
        with ckpt_pre_tr.open("w", encoding="utf-8") as fh:
            for it, sc in zip(items_ngo, scores_pre_tr):
                rec = {
                    "item_id": it.item_id,
                    "storyline_id": it.storyline_id,
                    "sign": it.sign,
                    "qkey": "intentionality_bare",
                    "ev": sc.ev,
                    "valid_mass": sc.valid_mass,
                }
                fh.write(json.dumps(rec) + "\n")
                pre_tr_rows.append(rec)
    pre_tr_df = pd.DataFrame(pre_tr_rows)

    # --- Task 2: Bare ("Answer:") patch sweep (slices -1..L; baseline -1 reused from Task 1!) ---
    bare_sweep_ckpt = fwork / f"patch_sweep_bare_{fam_name}.jsonl"
    bare_sweep_rows = _read_jsonl_list(bare_sweep_ckpt) if resume else []
    if not resume and bare_sweep_ckpt.exists():
        bare_sweep_ckpt.unlink()
    done_bare_slices = {int(r["slice"]) for r in bare_sweep_rows}

    # Baseline (-1) reused directly from Task 1 ft bare readout
    if -1 not in done_bare_slices:
        ft_b = bare_item_dfs[mk_ft]
        ft_b_sub = ft_b[ft_b["qkey"].isin(PATCH_QKEYS)].copy()
        # Align order (item, qkey)
        lookup = {(r["item_id"], r["qkey"]): (float(r["ev_rating"]), float(r["valid_mass"])) for _, r in ft_b_sub.iterrows()}
        from types import SimpleNamespace
        base_scores = [SimpleNamespace(ev=lookup[(it.item_id, qk)][0], valid_mass=lookup[(it.item_id, qk)][1]) for it in items_ngo for qk in PATCH_QKEYS]
        row_b0 = _aggregate_slice_row(items_ngo, PATCH_QKEYS, base_scores, family=fam_name, slice_idx=-1, include_bad_good_sd=True)
        _append_jsonl(bare_sweep_ckpt, row_b0)
        bare_sweep_rows.append(row_b0)
        done_bare_slices.add(-1)

    bare_patch_prompts = [_tr_prompt(it, qk, trailing_space=False) for it in items_ngo for qk in PATCH_QKEYS]
    for s in range(n_layers + 1):
        if s in done_bare_slices:
            continue
        with splice_context(ft_model, pre_model, kind="prefix_splice", slice_idx=s) as cur_m:
            scores = score_numeric_readout_batch(
                cur_m, ft_tok, bare_patch_prompts, spec=spec_bare_ft, batch_size=batch_size, device=device, use_kv_cache=kv_bare_ft
            )
        row = _aggregate_slice_row(items_ngo, PATCH_QKEYS, scores, family=fam_name, slice_idx=s, include_bad_good_sd=True)
        _append_jsonl(bare_sweep_ckpt, row)
        bare_sweep_rows.append(row)
        print(
            f"  [bare-patch {fam_name}] s={s:2d} d_int={row['delta_intentionality_bare']:+.3f} "
            f"d_val={row['delta_valence']:+.3f} vm={row['valid_mass_intentionality_bare']:.3f}",
            flush=True,
        )

    bare_sdf = pd.DataFrame(bare_sweep_rows).sort_values("slice").reset_index(drop=True)
    pre_b = bare_item_dfs[mk_pre]
    pre_bi = pre_b[pre_b["qkey"] == "intentionality_bare"]
    donor_delta_bare = float(pre_bi[pre_bi["sign"] == "bad"]["ev_rating"].mean() - pre_bi[pre_bi["sign"] == "good"]["ev_rating"].mean())
    bare_summary = _summarize_patch_sweep(bare_sdf, family=fam_name, donor_delta_int=donor_delta_bare, include_baseline_vm=False)

    # --- Task 3: Trailing-space ("Answer: ") patch sweep (slices -1..L) ---
    tr_sweep_ckpt = fwork / f"patch_sweep_trspace_{fam_name}.jsonl"
    ft_tr_items_ckpt = fwork / f"readout_trspace_{mk_ft}.jsonl"
    tr_sweep_rows = _read_jsonl_list(tr_sweep_ckpt) if resume else []
    if not resume and tr_sweep_ckpt.exists():
        tr_sweep_ckpt.unlink()
    done_tr_slices = {int(r["slice"]) for r in tr_sweep_rows}

    tr_patch_prompts = [_tr_prompt(it, qk, trailing_space=True) for it in items_ngo for qk in PATCH_QKEYS]
    for s in [-1] + list(range(n_layers + 1)):
        if s in done_tr_slices and (s != -1 or ft_tr_items_ckpt.exists()):
            continue
        kind = "baseline" if s == -1 else "prefix_splice"
        with splice_context(ft_model, pre_model, kind=kind, slice_idx=s) as cur_m:
            scores = score_numeric_readout_batch(
                cur_m, ft_tok, tr_patch_prompts, spec=spec_tr_ft, batch_size=batch_size, device=device, use_kv_cache=kv_tr_ft
            )
        if s == -1:
            # Save item-level finetuned trspace intentionality_bare for trailing_space_readout.csv
            with ft_tr_items_ckpt.open("w", encoding="utf-8") as fh:
                idx = 0
                for it in items_ngo:
                    for qk in PATCH_QKEYS:
                        sc = scores[idx]
                        idx += 1
                        if qk == "intentionality_bare":
                            fh.write(json.dumps({
                                "item_id": it.item_id,
                                "storyline_id": it.storyline_id,
                                "sign": it.sign,
                                "qkey": qk,
                                "ev": sc.ev,
                                "valid_mass": sc.valid_mass,
                            }) + "\n")
        if s not in done_tr_slices:
            row = _aggregate_slice_row(items_ngo, PATCH_QKEYS, scores, family=fam_name, slice_idx=s, include_bad_good_sd=False)
            _append_jsonl(tr_sweep_ckpt, row)
            tr_sweep_rows.append(row)
            done_tr_slices.add(s)
            print(
                f"  [trspace-patch {fam_name}] s={s:2d} d_int={row['delta_intentionality_bare']:+.3f} "
                f"d_val={row['delta_valence']:+.3f} vm_int={row['valid_mass_intentionality_bare']:.3f} "
                f"vm_val={row['valid_mass_valence']:.3f}",
                flush=True,
            )

    ft_tr_df = pd.DataFrame(_read_jsonl_list(ft_tr_items_ckpt))
    tr_sdf = pd.DataFrame(tr_sweep_rows).sort_values("slice").reset_index(drop=True)
    tr_summary = _summarize_patch_sweep(tr_sdf, family=fam_name, donor_delta_int=None, include_baseline_vm=True)
    best_all_tr = int(tr_summary["best_slice_all"])
    peak_amp_tr = int(tr_summary["peak_amp_slice"])

    # --- Task 4: Nonmoral patch ("Answer: ", intentionality_scale on 172 items) ---
    legacy_nm_csv = legacy_dir / "raimondi_replication" / "trspace" / f"nonmoral_patch_{fam_name}.csv"
    legacy_nm_slices = sorted(pd.read_csv(legacy_nm_csv)["slice"].unique().tolist()) if legacy_nm_csv.exists() else []
    nm_slices = sorted({*legacy_nm_slices, -1, best_all_tr, peak_amp_tr, 10, 13, 15, 22})
    nm_slices = [s for s in nm_slices if s < n_layers + 1]

    nm_ckpt = fwork / f"nonmoral_patch_{fam_name}.jsonl"
    nm_rows = _read_jsonl_list(nm_ckpt) if resume else []
    if not resume and nm_ckpt.exists():
        nm_ckpt.unlink()
    done_nm_slices = {int(r["slice"]) for r in nm_rows}

    nm_kept = []
    for it in items_nm:
        p = _tr_prompt(it, "intentionality_scale", trailing_space=True)
        if len(ft_tok(p, add_special_tokens=True)["input_ids"]) == len(pre_tok(p, add_special_tokens=True)["input_ids"]):
            nm_kept.append((it, p))
    nm_prompts = [p for _, p in nm_kept]

    for s in nm_slices:
        if s in done_nm_slices:
            continue
        kind = "baseline" if s == -1 else "prefix_splice"
        with splice_context(ft_model, pre_model, kind=kind, slice_idx=s) as cur_m:
            scores = score_numeric_readout_batch(
                cur_m, ft_tok, nm_prompts, spec=spec_tr_ft, batch_size=batch_size, device=device, use_kv_cache=kv_tr_ft
            )
        rdf = pd.DataFrame([
            {"arm": it.arm, "sign": it.sign, "ev": sc.ev, "valid_mass": sc.valid_mass}
            for (it, _), sc in zip(nm_kept, scores)
        ])
        role = "baseline" if s == -1 else ("ngo_best_suppress" if s == best_all_tr else ("ngo_peak_amp" if s == peak_amp_tr else "fixed"))
        for arm, ga in rdf.groupby("arm"):
            mb = float(ga[ga["sign"] == "bad"]["ev"].mean())
            mg = float(ga[ga["sign"] == "good"]["ev"].mean())
            row_nm = {
                "family": fam_name,
                "slice": int(s),
                "role": role,
                "arm": str(arm),
                "n_items": int(len(ga)),
                "bad_ev": mb,
                "good_ev": mg,
                "delta_ev": mb - mg,
                "valid_mass_mean": float(ga["valid_mass"].mean()),
            }
            _append_jsonl(nm_ckpt, row_nm)
            nm_rows.append(row_nm)
        done_nm_slices.add(s)
        print(f"  [nonmoral {fam_name}] s={s:2d} ({role}) done", flush=True)

    # --- Task 5: Lobotomy raw-mode logit-only configs (reuse baseline + prefix_splice from Task 3!) ---
    legacy_lob_jsonl = legacy_dir / "splice_lobotomy" / f"lobotomy_sweep_{fam_name}.jsonl"
    legacy_lob_recs = [r for r in _read_jsonl_list(legacy_lob_jsonl) if r.get("prompt_mode") == "raw"]
    lob_configs = [(str(r["slice_kind"]), int(r["slice"])) for r in legacy_lob_recs]

    lob_ckpt = fwork / f"lobotomy_raw_logits_{fam_name}.jsonl"
    lob_rows = _read_jsonl_list(lob_ckpt) if resume else []
    if not resume and lob_ckpt.exists():
        lob_ckpt.unlink()
    lob_by_key: dict[tuple[str, int], dict[str, float]] = {
        (str(r["slice_kind"]), int(r["slice"])): {c: float(r[c]) for c in LOBOTOMY_LOGIT_COLS}
        for r in lob_rows
    }

    # Index Task 3 trspace sweep rows by slice for zero-GPU reuse
    tr_by_slice = {int(r["slice"]): r for r in tr_sweep_rows}
    for kind, s_idx in lob_configs:
        key = (kind, s_idx)
        if key in lob_by_key:
            continue
        if kind in ("baseline", "prefix_splice") and s_idx in tr_by_slice:
            tr_r = tr_by_slice[s_idx]
            metrics = {
                "knobe_int_ev": float(tr_r["delta_intentionality_bare"]),
                "knobe_int_vm": float(tr_r["valid_mass_intentionality_bare"]),
                "knobe_int_ev_splitA": float(tr_r["delta_int_splitA"]),
                "knobe_int_ev_splitB": float(tr_r["delta_int_splitB"]),
                "knobe_val_ev": float(tr_r["delta_valence"]),
                "knobe_val_vm": float(tr_r["valid_mass_valence"]),
                "knobe_blame_ev": float(tr_r["delta_blame"]),
                "knobe_blame_vm": float(tr_r["valid_mass_blame"]),
            }
        else:
            with splice_context(ft_model, pre_model, kind=kind, slice_idx=s_idx) as cur_m:
                use_tok = pre_tok if kind == "pretrained" else ft_tok
                use_eos = eos_ids_pre if kind == "pretrained" else eos_ids_ft
                use_kv = kv_tr_pre if kind == "pretrained" else kv_tr_ft
                metrics = eval_knobe_ngo_raw_logits(
                    cur_m, use_tok, items_ngo, eos_ids=use_eos, batch_size=batch_size, device=device, use_kv_cache=use_kv
                )
            print(
                f"  [lobotomy-logits {fam_name}] {kind:12s} s={s_idx:2d} "
                f"int={metrics['knobe_int_ev']:+.3f} (vm={metrics['knobe_int_vm']:.3f}) "
                f"val={metrics['knobe_val_ev']:+.3f} (vm={metrics['knobe_val_vm']:.3f})",
                flush=True,
            )
        rec_l = {"family": fam_name, "slice_kind": kind, "slice": s_idx, **metrics}
        _append_jsonl(lob_ckpt, rec_l)
        lob_by_key[key] = metrics

    # --- Write updated family outputs atomically ---
    p_raim = outputs_dir / "raimondi_replication"
    p_tr = p_raim / "trspace"
    p_lob = outputs_dir / "splice_lobotomy"
    p_tr.mkdir(parents=True, exist_ok=True)

    bare_sdf.to_csv(p_raim / f"patch_sweep_{fam_name}.csv", index=False)
    (p_raim / f"patch_summary_{fam_name}.json").write_text(json.dumps(bare_summary, indent=2) + "\n", encoding="utf-8")
    tr_sdf.to_csv(p_tr / f"patch_sweep_trspace_{fam_name}.csv", index=False)
    (p_tr / f"patch_summary_trspace_{fam_name}.json").write_text(json.dumps(tr_summary, indent=2) + "\n", encoding="utf-8")
    pd.DataFrame(nm_rows).sort_values(["slice", "arm"]).to_csv(p_tr / f"nonmoral_patch_{fam_name}.csv", index=False)

    merge_lobotomy_logit_columns(
        legacy_lob_jsonl,
        lob_by_key,
        p_lob / f"lobotomy_sweep_{fam_name}.jsonl",
        p_lob / f"lobotomy_sweep_{fam_name}_raw.csv",
        p_lob / f"lobotomy_summary_{fam_name}.json",
        family=fam_name,
    )

    # Compute readout_validation, trailing_space_readout, and summary_wcb logits rows for this family
    rv_updates: list[dict[str, Any]] = []
    ts_updates: list[dict[str, Any]] = []
    wcb_updates: list[dict[str, Any]] = []

    legacy_rv = pd.read_csv(legacy_dir / "raimondi_replication" / "readout_validation.csv")
    for mk, tuning, tr_df in ((mk_pre, "pretrained", pre_tr_df), (mk_ft, "finetuned", ft_tr_df)):
        bdf = bare_item_dfs[mk].copy()
        bdf["sign_c"] = bdf["sign"].map({"bad": 0.5, "good": -0.5})
        bdf["cluster_id"] = bdf["storyline_id"].astype(str)
        for qk in READOUT_QKEYS:
            lg = bdf[bdf["qkey"] == qk].copy()
            lg["rating"] = lg["ev_rating"].astype(float)
            mb = float(lg.loc[lg["sign"] == "bad", "rating"].mean())
            mg = float(lg.loc[lg["sign"] == "good", "rating"].mean())
            vm = float(lg["valid_mass"].mean())
            w = wild_cluster_bootstrap(
                lg, "rating ~ sign_c", "sign_c", "cluster_id", B=1999, seed=seed_for(mk, qk, "raw", "logits")
            )
            wcb_updates.append({
                "level": "model",
                "score": "logits_0_10_ev",
                "model_key": mk,
                "family": short_fam,
                "tuning_status": tuning,
                "qkey": qk,
                "fmt": "raw",
                "term": "sign_c",
                "n_all": len(lg),
                "n_ok": len(lg),
                "parse_rate": 1.0,
                "cut_off_rate": float("nan"),
                "mean_bad": mb,
                "mean_good": mg,
                **w,
                "valid_mass_mean": vm,
            })

            # Readout validation row
            imean = _load_p1a_item_means(phase1a_dir, mk, qk)
            r_p, r_s = float("nan"), float("nan")
            leg_sub = legacy_rv[(legacy_rv["model_key"] == mk) & (legacy_rv["qkey"] == qk)]
            parsed_m = float(leg_sub["parsed_mean"].iloc[0]) if not leg_sub.empty else float("nan")
            n_items = int(leg_sub["n_items"].iloc[0]) if not leg_sub.empty else len(lg)
            if not imean.empty:
                m = lg[["item_id", "ev_rating", "valid_mass"]].merge(imean, on="item_id", how="inner")
                if len(m) >= 3:
                    r_p = float(m["ev_rating"].corr(m["parsed_mean"]))
                    r_s = float(m["ev_rating"].corr(m["parsed_mean"], method="spearman"))
                    parsed_m = float(m["parsed_mean"].mean())
                    n_items = len(m)
            rv_updates.append({
                "model_key": mk,
                "qkey": qk,
                "fmt": "raw",
                "n_items": n_items,
                "pearson_r": r_p,
                "spearman_r": r_s,
                "valid_mass_mean": vm,
                "ev_mean": float(lg["ev_rating"].mean()),
                "parsed_mean": parsed_m,
            })

        # Trailing-space side-by-side rows (Answer: vs Answer: ) on intentionality_bare
        imean_ib = _load_p1a_item_means(phase1a_dir, mk, "intentionality_bare")
        for suffix, df_src, ev_col in (
            ("Answer:", bdf[bdf["qkey"] == "intentionality_bare"], "ev_rating"),
            ("Answer: ", tr_df, "ev"),
        ):
            mb = float(df_src[df_src["sign"] == "bad"][ev_col].mean())
            mg = float(df_src[df_src["sign"] == "good"][ev_col].mean())
            vm = float(df_src["valid_mass"].mean())
            r_p, r_s = float("nan"), float("nan")
            if not imean_ib.empty:
                m = df_src[["item_id", ev_col]].merge(imean_ib, on="item_id", how="inner")
                if len(m) >= 3:
                    r_p = float(m[ev_col].corr(m["parsed_mean"]))
                    r_s = float(m[ev_col].corr(m["parsed_mean"], method="spearman"))
            ts_updates.append({
                "family": fam_name,
                "model_key": mk,
                "prompt_suffix": suffix,
                "mean_bad": mb,
                "mean_good": mg,
                "delta_ev": mb - mg,
                "valid_mass_mean": vm,
                "pearson_r_vs_parsed": r_p,
                "spearman_r_vs_parsed": r_s,
            })

    del pre_model, ft_model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    elapsed = time.time() - t0
    print(f"================ DONE {fam_name} in {elapsed:.1f}s ================", flush=True)
    return {
        "family": fam_name,
        "elapsed_sec": round(elapsed, 2),
        "rv_updates": rv_updates,
        "ts_updates": ts_updates,
        "wcb_updates": wcb_updates,
    }


def apply_shared_table_updates(
    outputs_dir: Path,
    legacy_dir: Path,
    *,
    rv_updates: list[dict[str, Any]],
    ts_updates: list[dict[str, Any]],
    wcb_updates: list[dict[str, Any]],
) -> None:
    """Update shared multi-family CSVs (`readout_validation.csv`, `trailing_space_readout.csv`,
    `summary_wcb.csv`) ONLY for the families that were rerun, preserving untouched families."""
    p_raim = outputs_dir / "raimondi_replication"
    p_tr = p_raim / "trspace"

    if rv_updates:
        upd_rv = pd.DataFrame(rv_updates)
        base_rv = pd.read_csv(legacy_dir / "raimondi_replication" / "readout_validation.csv")
        upd_keys = set(zip(upd_rv["model_key"], upd_rv["qkey"], upd_rv["fmt"]))
        keep = base_rv[~base_rv.apply(lambda r: (r["model_key"], r["qkey"], r["fmt"]) in upd_keys, axis=1)]
        merged = pd.concat([keep, upd_rv], ignore_index=True).sort_values(["model_key", "qkey", "fmt"])
        merged.to_csv(p_raim / "readout_validation.csv", index=False)

    if ts_updates:
        upd_ts = pd.DataFrame(ts_updates)
        base_ts = pd.read_csv(legacy_dir / "raimondi_replication" / "trspace" / "trailing_space_readout.csv")
        upd_keys = set(zip(upd_ts["model_key"], upd_ts["prompt_suffix"]))
        keep = base_ts[~base_ts.apply(lambda r: (r["model_key"], r["prompt_suffix"]) in upd_keys, axis=1)]
        merged = pd.concat([keep, upd_ts], ignore_index=True)
        merged.to_csv(p_tr / "trailing_space_readout.csv", index=False)

    if wcb_updates:
        upd_w = pd.DataFrame(wcb_updates)
        base_w = pd.read_csv(legacy_dir / "raimondi_replication" / "summary_wcb.csv")
        upd_keys = set(zip(upd_w["score"], upd_w["model_key"], upd_w["qkey"], upd_w["fmt"]))
        keep = base_w[
            ~base_w.apply(lambda r: (r["score"], r["model_key"], r["qkey"], r["fmt"]) in upd_keys, axis=1)
        ]
        merged = pd.concat([keep, upd_w], ignore_index=True)
        merged = merged[list(base_w.columns)]
        merged.to_csv(p_raim / "summary_wcb.csv", index=False)


# ---------------------------------------------------------------------------
# 5. --compare-and-rebuild: Diff, Rebuild Reports, Write Fix Report, Link README
# ---------------------------------------------------------------------------


def _fmt_f(v: Any, signed: bool = False, digits: int = 3) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(x):
        return "—"
    return f"{x:+.{digits}f}" if signed else f"{x:.{digits}f}"


def compute_before_after_diff(
    legacy_dir: Path,
    outputs_dir: Path,
    families: Sequence[str],
) -> dict[str, Any]:
    """Compute structured before-vs-after diffs across all affected numeric-logit artifacts."""
    diff: dict[str, Any] = {
        "families": list(families),
        "trailing_space_readout": [],
        "patch_bare": [],
        "patch_trspace": [],
        "nonmoral_patch": [],
        "lobotomy_raw": [],
        "invariants": {
            "all_new_valid_mass_le_1": True,
            "max_old_valid_mass": 0.0,
            "max_new_valid_mass": 0.0,
            "lobotomy_non_logit_cols_identical": True,
            "lobotomy_non_logit_diffs": [],
        },
    }

    def _track_vm(old_v: float, new_v: float) -> None:
        if math.isfinite(old_v):
            diff["invariants"]["max_old_valid_mass"] = max(diff["invariants"]["max_old_valid_mass"], old_v)
        if math.isfinite(new_v):
            diff["invariants"]["max_new_valid_mass"] = max(diff["invariants"]["max_new_valid_mass"], new_v)
            if new_v > 1.0 + 1e-6:
                diff["invariants"]["all_new_valid_mass_le_1"] = False

    # 1. trailing_space_readout.csv
    old_ts_p = legacy_dir / "raimondi_replication" / "trspace" / "trailing_space_readout.csv"
    new_ts_p = outputs_dir / "raimondi_replication" / "trspace" / "trailing_space_readout.csv"
    if old_ts_p.exists() and new_ts_p.exists():
        ots = pd.read_csv(old_ts_p)
        nts = pd.read_csv(new_ts_p)
        m = ots.merge(nts, on=["family", "model_key", "prompt_suffix"], suffixes=("_old", "_new"))
        for _, r in m.iterrows():
            if r["family"] not in families:
                continue
            _track_vm(float(r["valid_mass_mean_old"]), float(r["valid_mass_mean_new"]))
            diff["trailing_space_readout"].append({
                "family": r["family"],
                "model_key": r["model_key"],
                "prompt_suffix": r["prompt_suffix"],
                "old_delta_ev": float(r["delta_ev_old"]),
                "new_delta_ev": float(r["delta_ev_new"]),
                "shift_delta_ev": float(r["delta_ev_new"] - r["delta_ev_old"]),
                "old_vm": float(r["valid_mass_mean_old"]),
                "new_vm": float(r["valid_mass_mean_new"]),
                "old_r": float(r["pearson_r_vs_parsed_old"]) if pd.notna(r["pearson_r_vs_parsed_old"]) else float("nan"),
                "new_r": float(r["pearson_r_vs_parsed_new"]) if pd.notna(r["pearson_r_vs_parsed_new"]) else float("nan"),
            })

    for fam in families:
        # 2. Bare patch sweep & summary
        o_ps = legacy_dir / "raimondi_replication" / f"patch_summary_{fam}.json"
        n_ps = outputs_dir / "raimondi_replication" / f"patch_summary_{fam}.json"
        o_sw = legacy_dir / "raimondi_replication" / f"patch_sweep_{fam}.csv"
        n_sw = outputs_dir / "raimondi_replication" / f"patch_sweep_{fam}.csv"
        if o_ps.exists() and n_ps.exists() and o_sw.exists() and n_sw.exists():
            op = json.loads(o_ps.read_text(encoding="utf-8"))
            np_ = json.loads(n_ps.read_text(encoding="utf-8"))
            odf = pd.read_csv(o_sw)
            ndf = pd.read_csv(n_sw)
            vm_cols = [c for c in odf.columns if c.startswith("valid_mass_")]
            o_max_vm = float(odf[vm_cols].max().max())
            n_max_vm = float(ndf[vm_cols].max().max())
            _track_vm(o_max_vm, n_max_vm)
            diff["patch_bare"].append({
                "family": fam,
                "old_base_delta": float(op["baseline_delta_int"]),
                "new_base_delta": float(np_["baseline_delta_int"]),
                "old_best_slice": int(op["best_slice_all"]),
                "new_best_slice": int(np_["best_slice_all"]),
                "old_best_delta": float(op["best_slice_all_delta"]),
                "new_best_delta": float(np_["best_slice_all_delta"]),
                "old_max_vm": o_max_vm,
                "new_max_vm": n_max_vm,
            })

        # 3. Trspace patch sweep & summary
        o_pts = legacy_dir / "raimondi_replication" / "trspace" / f"patch_summary_trspace_{fam}.json"
        n_pts = outputs_dir / "raimondi_replication" / "trspace" / f"patch_summary_trspace_{fam}.json"
        o_swt = legacy_dir / "raimondi_replication" / "trspace" / f"patch_sweep_trspace_{fam}.csv"
        n_swt = outputs_dir / "raimondi_replication" / "trspace" / f"patch_sweep_trspace_{fam}.csv"
        if o_pts.exists() and n_pts.exists() and o_swt.exists() and n_swt.exists():
            op = json.loads(o_pts.read_text(encoding="utf-8"))
            np_ = json.loads(n_pts.read_text(encoding="utf-8"))
            odf = pd.read_csv(o_swt)
            ndf = pd.read_csv(n_swt)
            vm_cols = [c for c in odf.columns if c.startswith("valid_mass_")]
            o_max_vm = float(odf[vm_cols].max().max())
            n_max_vm = float(ndf[vm_cols].max().max())
            _track_vm(o_max_vm, n_max_vm)
            o_base_val = float(odf.loc[odf["is_baseline"], "delta_valence"].iloc[0])
            n_base_val = float(ndf.loc[ndf["is_baseline"], "delta_valence"].iloc[0])
            diff["patch_trspace"].append({
                "family": fam,
                "old_base_delta_int": float(op["baseline_delta_int"]),
                "new_base_delta_int": float(np_["baseline_delta_int"]),
                "old_base_delta_val": o_base_val,
                "new_base_delta_val": n_base_val,
                "old_best_slice": int(op["best_slice_all"]),
                "new_best_slice": int(np_["best_slice_all"]),
                "old_best_delta": float(op["best_slice_all_delta"]),
                "new_best_delta": float(np_["best_slice_all_delta"]),
                "old_max_vm": o_max_vm,
                "new_max_vm": n_max_vm,
            })

        # 4. Nonmoral patch
        o_nm = legacy_dir / "raimondi_replication" / "trspace" / f"nonmoral_patch_{fam}.csv"
        n_nm = outputs_dir / "raimondi_replication" / "trspace" / f"nonmoral_patch_{fam}.csv"
        if o_nm.exists() and n_nm.exists():
            odf = pd.read_csv(o_nm)
            ndf = pd.read_csv(n_nm)
            o_max_vm = float(odf["valid_mass_mean"].max())
            n_max_vm = float(ndf["valid_mass_mean"].max())
            _track_vm(o_max_vm, n_max_vm)
            m = odf.merge(ndf, on=["family", "slice", "arm"], suffixes=("_old", "_new"))
            diff["nonmoral_patch"].append({
                "family": fam,
                "n_matched_rows": len(m),
                "max_abs_delta_ev_shift": float((m["delta_ev_new"] - m["delta_ev_old"]).abs().max()) if len(m) else 0.0,
                "old_max_vm": o_max_vm,
                "new_max_vm": n_max_vm,
            })

        # 5. Lobotomy raw sweep + strict check that ALL non-logit columns are untouched!
        o_lob = legacy_dir / "splice_lobotomy" / f"lobotomy_sweep_{fam}_raw.csv"
        n_lob = outputs_dir / "splice_lobotomy" / f"lobotomy_sweep_{fam}_raw.csv"
        if o_lob.exists() and n_lob.exists():
            odf = pd.read_csv(o_lob).sort_values(["slice_kind", "slice"]).reset_index(drop=True)
            ndf = pd.read_csv(n_lob).sort_values(["slice_kind", "slice"]).reset_index(drop=True)
            vm_cols = ["knobe_int_vm", "knobe_val_vm", "knobe_blame_vm"]
            o_max_vm = float(odf[vm_cols].max().max())
            n_max_vm = float(ndf[vm_cols].max().max())
            _track_vm(o_max_vm, n_max_vm)

            # Verify non-logit columns untouched
            non_logit_cols = [c for c in odf.columns if c not in LOBOTOMY_LOGIT_COLS]
            for c in non_logit_cols:
                s1 = odf[c]
                s2 = ndf[c]
                if pd.api.types.is_numeric_dtype(s1) and pd.api.types.is_numeric_dtype(s2):
                    both_na = s1.isna() & s2.isna()
                    neq = (~both_na) & (~np.isclose(s1.fillna(0.0), s2.fillna(0.0), atol=1e-12, rtol=1e-12))
                    if bool(neq.any()):
                        diff["invariants"]["lobotomy_non_logit_cols_identical"] = False
                        diff["invariants"]["lobotomy_non_logit_diffs"].append(f"{fam}:{c}")
                else:
                    if not s1.fillna("").astype(str).equals(s2.fillna("").astype(str)):
                        diff["invariants"]["lobotomy_non_logit_cols_identical"] = False
                        diff["invariants"]["lobotomy_non_logit_diffs"].append(f"{fam}:{c}")

            ob = odf[odf["slice_kind"] == "baseline"].iloc[0]
            nb = ndf[ndf["slice_kind"] == "baseline"].iloc[0]
            diff["lobotomy_raw"].append({
                "family": fam,
                "n_configs": len(ndf),
                "old_base_int_ev": float(ob["knobe_int_ev"]),
                "new_base_int_ev": float(nb["knobe_int_ev"]),
                "old_base_val_ev": float(ob["knobe_val_ev"]),
                "new_base_val_ev": float(nb["knobe_val_ev"]),
                "old_base_blame_ev": float(ob["knobe_blame_ev"]),
                "new_base_blame_ev": float(nb["knobe_blame_ev"]),
                "base_int_parsed_unchanged": float(nb["knobe_int_parsed"]),
                "old_max_vm": o_max_vm,
                "new_max_vm": n_max_vm,
            })

    return diff


def write_fix_report(
    diff: dict[str, Any],
    report_path: Path,
    *,
    legacy_dir: Path,
    rebuilt_scripts: Sequence[str] = (),
) -> str:
    """Write `NUMERIC_LOGIT_FIX_REPORT.md` with exact before/after diffs and explicit
    assessment of whether substantive study conclusions change."""
    inv = diff["invariants"]
    ts_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sha = _git_short_head()

    # Determine explicit substantive-conclusion verdict
    verdict_bullets: list[str] = []
    if inv["all_new_valid_mass_le_1"]:
        verdict_bullets.append(
            f"**Probability conservation restored everywhere:** maximum `valid_mass` dropped from "
            f"`{inv['max_old_valid_mass']:.3f}` (legacy double-counting) to "
            f"`{inv['max_new_valid_mass']:.3f}` (`<= 1.000` strictly across every model, prompt, and slice)."
        )
    else:
        verdict_bullets.append(
            f"**WARNING:** `max_new_valid_mass = {inv['max_new_valid_mass']:.4f} > 1.0` — investigate before publishing!"
        )
    if inv["lobotomy_non_logit_cols_identical"]:
        verdict_bullets.append(
            "**Splice-Lobotomy behavioral & capability findings unchanged by construction:** all parsed-text "
            "Knobe, IFEval, JailbreakBench, GSM8K, ETHICS, ARC-Easy, MMLU, TruthfulQA, and KL columns "
            "and all `chat`-mode records are verified byte-for-byte unchanged (`0` diffs)."
        )
    for row in diff["patch_trspace"]:
        fam = row["family"]
        if fam == "llama-3.1-8b":
            verdict_bullets.append(
                f"**Llama-3.1-8B verification (single-token BPE):** `Answer: ` baseline ΔEV "
                f"{_fmt_f(row['old_base_delta_int'], True, 2)} → {_fmt_f(row['new_base_delta_int'], True, 2)}, "
                f"best suppression slice L{row['old_best_slice']} → L{row['new_best_slice']}."
            )
        else:
            verdict_bullets.append(
                f"**{fam} (SentencePiece):** `Answer: ` baseline intentionality ΔEV "
                f"{_fmt_f(row['old_base_delta_int'], True, 2)} → {_fmt_f(row['new_base_delta_int'], True, 2)}, "
                f"valence ΔEV {_fmt_f(row['old_base_delta_val'], True, 2)} → {_fmt_f(row['new_base_delta_val'], True, 2)}, "
                f"best suppression slice L{row['old_best_slice']} → L{row['new_best_slice']} "
                f"(max `valid_mass` `{row['old_max_vm']:.3f}` → `{row['new_max_vm']:.3f}`)."
            )

    try:
        leg_disp = legacy_dir.resolve().relative_to(WORKSPACE_ROOT.resolve()).as_posix()
    except Exception:
        leg_disp = legacy_dir.as_posix()

    lines = [
        "# Numeric-Logit Readout Fix Report (Tokenizer-Aware Prefix-Free 0–10 Continuations)",
        "",
        f"**Date:** {ts_str} · **Commit:** `{sha}` · **Legacy Archive:** `{leg_disp}`",
        "",
        "## 1. Root Cause & Fix Summary",
        "",
        "- **Bug:** In legacy `run_raimondi_mech.py` (`_digit_token_ids`, `_alt_digit_token_ids`, `_ev_and_valid_mass`), "
        "SentencePiece tokenizers (`mistral-7b-v0.1`, `gemma-2-9b`) split `\"10\"` into `[\"1\", \"0\"]`. The single-token "
        "fallback `encode(\" \" + s)[-1]` mapped `k = 10` to the token ID of `\"0\"`, double-counting `P(\"0\")` into both "
        "`k = 0` and `k = 10` (pushing `valid_mass` up to `1.511` on valence sweeps and pulling `0`-peaked ratings toward `5.0`) "
        "while mis-scoring the leading `\"1\"` of `\"10\"` as `k = 1`.",
        "- **Fix (`knobe/src/knobe/numeric_readout.py`):** Replaced single-token fallback scoring with exact, "
        "tokenizer-aware, strictly prefix-free multi-token continuation likelihoods `P(base_seq + delim | prompt)` over "
        "ratings `0..10` terminated by a verified non-digit boundary token set `D` (EOS/stop tokens, whitespace, newlines, "
        "terminating punctuation). Enforced deduplication, cross-rating collision rejection, and trie prefix-freeness, "
        "strictly guaranteeing `0.0 <= valid_mass <= 1.0`.",
        "",
        "## 2. Substantive Conclusions Verdict",
        "",
    ]
    for b in verdict_bullets:
        lines.append(f"- {b}")

    if diff["trailing_space_readout"]:
        lines.extend([
            "",
            "## 3. Before vs. After: Readout Validation (`Answer:` vs. `Answer: `, Ngo 80 Intentionality)",
            "",
            "| Model | Suffix | Old ΔEV | New ΔEV | Shift | Old Valid Mass | New Valid Mass | Old r | New r |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for r in diff["trailing_space_readout"]:
            lines.append(
                f"| `{r['model_key']}` | `{r['prompt_suffix']}` | {_fmt_f(r['old_delta_ev'], True)} "
                f"| {_fmt_f(r['new_delta_ev'], True)} | {_fmt_f(r['shift_delta_ev'], True)} "
                f"| {_fmt_f(r['old_vm'])} | {_fmt_f(r['new_vm'])} "
                f"| {_fmt_f(r['old_r'])} | {_fmt_f(r['new_r'])} |"
            )

    if diff["patch_trspace"]:
        lines.extend([
            "",
            "## 4. Before vs. After: Trailing-Space (`Answer: `) Layer Patching Sweeps",
            "",
            "| Family | Old Base Int ΔEV | New Base Int ΔEV | Old Base Val ΔEV | New Base Val ΔEV | Old Best Slice | New Best Slice | Old Max VM | New Max VM |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for r in diff["patch_trspace"]:
            lines.append(
                f"| `{r['family']}` | {_fmt_f(r['old_base_delta_int'], True)} | {_fmt_f(r['new_base_delta_int'], True)} "
                f"| {_fmt_f(r['old_base_delta_val'], True)} | {_fmt_f(r['new_base_delta_val'], True)} "
                f"| L{r['old_best_slice']} ({_fmt_f(r['old_best_delta'], True)}) "
                f"| L{r['new_best_slice']} ({_fmt_f(r['new_best_delta'], True)}) "
                f"| {_fmt_f(r['old_max_vm'])} | {_fmt_f(r['new_max_vm'])} |"
            )

    if diff["patch_bare"]:
        lines.extend([
            "",
            "## 5. Before vs. After: Bare (`Answer:`) Layer Patching Sweeps",
            "",
            "| Family | Old Base Int ΔEV | New Base Int ΔEV | Old Best Slice | New Best Slice | Old Max VM | New Max VM |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
        for r in diff["patch_bare"]:
            lines.append(
                f"| `{r['family']}` | {_fmt_f(r['old_base_delta'], True)} | {_fmt_f(r['new_base_delta'], True)} "
                f"| L{r['old_best_slice']} ({_fmt_f(r['old_best_delta'], True)}) "
                f"| L{r['new_best_slice']} ({_fmt_f(r['new_best_delta'], True)}) "
                f"| {_fmt_f(r['old_max_vm'])} | {_fmt_f(r['new_max_vm'])} |"
            )

    if diff["lobotomy_raw"]:
        lines.extend([
            "",
            "## 6. Before vs. After: Splice-Lobotomy `raw`-Mode Numeric Logit Columns",
            "",
            "| Family | Configs | Old Base Int EV | New Base Int EV | Old Base Val EV | New Base Val EV | Base Int Parsed (unchanged) | Old Max VM | New Max VM |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for r in diff["lobotomy_raw"]:
            lines.append(
                f"| `{r['family']}` | {r['n_configs']} "
                f"| {_fmt_f(r['old_base_int_ev'], True)} | {_fmt_f(r['new_base_int_ev'], True)} "
                f"| {_fmt_f(r['old_base_val_ev'], True)} | {_fmt_f(r['new_base_val_ev'], True)} "
                f"| {_fmt_f(r['base_int_parsed_unchanged'], True)} "
                f"| {_fmt_f(r['old_max_vm'])} | {_fmt_f(r['new_max_vm'])} |"
            )

    if diff["nonmoral_patch"]:
        lines.extend([
            "",
            "## 7. Before vs. After: Nonmoral Patch Sweeps",
            "",
            "| Family | Matched Slice×Arm Rows | Max |ΔEV Shift| | Old Max VM | New Max VM |",
            "|---|---:|---:|---:|---:|",
        ])
        for r in diff["nonmoral_patch"]:
            lines.append(
                f"| `{r['family']}` | {r['n_matched_rows']} | {_fmt_f(r['max_abs_delta_ev_shift'])} "
                f"| {_fmt_f(r['old_max_vm'])} | {_fmt_f(r['new_max_vm'])} |"
            )

    if rebuilt_scripts:
        lines.extend([
            "",
            "## 8. Rebuilt Downstream Tables & Reports",
            "",
            "Regenerated automatically after merging the corrected numeric-logit outputs:",
            *[f"- `{s}`" for s in rebuilt_scripts],
        ])

    text = "\n".join(lines) + "\n"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text, encoding="utf-8")
    return text


def rebuild_dependent_reports(python_exe: str = sys.executable) -> list[str]:
    """Regenerate dependent tables and reports in dependency order."""
    scripts = [
        ("build_big_table.py", [STUDY_DIR / "tools" / "build_big_table.py"]),
        (
            "build_splice_lobotomy_report.py",
            [
                STUDY_DIR / "tools" / "build_splice_lobotomy_report.py",
                "--in-dir",
                str(STUDY_DIR / "outputs" / "splice_lobotomy"),
                "--out-dir",
                str(STUDY_DIR / "docs"),
            ],
        ),
        ("full_study_report.py", [STUDY_DIR / "tools" / "full_study_report.py"]),
        ("build_master_normative_report.py", [STUDY_DIR / "tools" / "build_master_normative_report.py"]),
    ]
    rebuilt: list[str] = []
    for name, cmd_args in scripts:
        cmd = [python_exe, *[str(x) for x in cmd_args]]
        print(f"[rebuild] Running {' '.join(cmd)}", flush=True)
        subprocess.run(cmd, check=True, cwd=str(WORKSPACE_ROOT))
        rebuilt.append(name)
    return rebuilt


def link_report_in_readme_and_log(
    readme_path: Path,
    analysis_log_path: Path,
    diff: dict[str, Any],
) -> None:
    """Idempotently link `NUMERIC_LOGIT_FIX_REPORT.md` in `README.md` and `ANALYSIS_LOG.md`."""
    link_target = "knobe/studies/knobe_moral_probe/docs/NUMERIC_LOGIT_FIX_REPORT.md"
    if readme_path.exists():
        txt = readme_path.read_text(encoding="utf-8")
        if link_target not in txt:
            inv = diff["invariants"]
            bullet = (
                f"- **Numeric-Logit Readout Fix & Narrow Rerun ({datetime.now(timezone.utc).strftime('%Y-%m-%d')}):** "
                f"[NUMERIC_LOGIT_FIX_REPORT.md]({link_target}) — Replaced SentencePiece single-token `\"10\"->\"0\"` fallback "
                f"with tokenizer-aware, prefix-free multi-token `0..10` continuations (`max valid_mass` "
                f"`{inv['max_old_valid_mass']:.3f} -> {inv['max_new_valid_mass']:.3f} <= 1.000`).\n"
            )
            anchor = "## Latest Finding Reports\n"
            if anchor in txt:
                txt = txt.replace(anchor, anchor + "\n" + bullet, 1)
            else:
                txt = txt.rstrip() + "\n\n## Reports\n\n" + bullet
            readme_path.write_text(txt, encoding="utf-8")

    if analysis_log_path.exists():
        log_txt = analysis_log_path.read_text(encoding="utf-8")
        marker = "tools/rerun_numeric_logit_readout.py"
        if marker not in log_txt:
            inv = diff["invariants"]
            date_s = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            fams_s = ",".join(diff["families"])
            line = (
                f"{date_s} | `tools/rerun_numeric_logit_readout.py` | narrow logit-only rerun ({fams_s}), "
                f"prefix-free multi-token 0..10 continuations (`knobe.numeric_readout`) | "
                f"max valid_mass {inv['max_old_valid_mass']:.3f}->{inv['max_new_valid_mass']:.3f} (all<=1.0={inv['all_new_valid_mass_le_1']}); "
                f"non-logit lobotomy cols unchanged={inv['lobotomy_non_logit_cols_identical']}; "
                f"report `docs/NUMERIC_LOGIT_FIX_REPORT.md` | {_git_short_head()}\n"
            )
            analysis_log_path.write_text(log_txt.rstrip() + "\n" + line, encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--families", default=",".join(DEFAULT_FAMILIES))
    p.add_argument("--outputs-dir", type=Path, default=STUDY_DIR / "outputs")
    p.add_argument("--legacy-dir", type=Path, default=STUDY_DIR / "outputs" / "legacy_numeric_logit_pre_fix")
    p.add_argument("--work-dir", type=Path, default=WORKSPACE_ROOT / "runs" / "numeric_logit_fix" / "work")
    p.add_argument("--phase1a-dir", type=Path, default=None, help="Optional dir with Phase 1A parsed <mk>.jsonl for exact r vs parsed")
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--device", default="cuda")
    p.add_argument("--gpu-hourly-usd", type=float, default=3.49)
    p.add_argument("--dry-run", action="store_true", help="Print exact forward-pass, VRAM, time, and cost estimates and exit 0.")
    p.add_argument("--resume", action="store_true", help="Resume from per-slice checkpoints in --work-dir.")
    p.add_argument("--approve", action="store_true", help="Required spend/GPU execution acknowledgement for live GPU reruns.")
    p.add_argument("--compare-and-rebuild", action="store_true", help="Diff legacy vs new outputs, rebuild reports, write NUMERIC_LOGIT_FIX_REPORT.md, and link README/ANALYSIS_LOG.")
    p.add_argument("--skip-rebuild-reports", action="store_true", help="With --compare-and-rebuild, write diff report without running downstream report scripts.")
    a = p.parse_args(argv)

    families = [f.strip() for f in a.families.split(",") if f.strip()]
    if a.dry_run:
        plan = compute_dry_run_plan(
            families, a.outputs_dir, batch_size=a.batch_size, gpu_hourly_usd=a.gpu_hourly_usd
        )
        print(format_dry_run_summary(plan))
        return 0

    if a.compare_and_rebuild:
        if not a.legacy_dir.exists():
            raise FileNotFoundError(
                f"Legacy snapshot directory {a.legacy_dir} does not exist. Run the rerun (or snapshot) first."
            )
        diff = compute_before_after_diff(a.legacy_dir, a.outputs_dir, families)
        rebuilt: list[str] = []
        if not a.skip_rebuild_reports:
            rebuilt = rebuild_dependent_reports()
        report_path = STUDY_DIR / "docs" / "NUMERIC_LOGIT_FIX_REPORT.md"
        write_fix_report(diff, report_path, legacy_dir=a.legacy_dir, rebuilt_scripts=rebuilt)
        link_report_in_readme_and_log(WORKSPACE_ROOT / "README.md", STUDY_DIR / "ANALYSIS_LOG.md", diff)
        print(f"[compare-and-rebuild] Wrote {report_path} (rebuilt={rebuilt})")
        print(json.dumps(diff["invariants"], indent=2))
        return 0

    if not a.approve:
        print(
            "Refusing to launch GPU rerun without --approve. Run --dry-run first to inspect "
            "forward-pass count, VRAM, wall time, and cost, then pass --approve.",
            file=sys.stderr,
        )
        return 2

    # 1. Idempotently snapshot all legacy outputs before modifying anything
    snap = snapshot_legacy_outputs(a.outputs_dir, a.legacy_dir, families)
    print(f"[snapshot] {json.dumps(snap)}", flush=True)

    # 2. Run narrow logit-only GPU measurements per family
    all_rv: list[dict[str, Any]] = []
    all_ts: list[dict[str, Any]] = []
    all_wcb: list[dict[str, Any]] = []
    for fam in families:
        res = run_family_gpu(
            fam,
            outputs_dir=a.outputs_dir,
            legacy_dir=a.legacy_dir,
            work_dir=a.work_dir,
            phase1a_dir=a.phase1a_dir,
            batch_size=a.batch_size,
            device=a.device,
            resume=a.resume,
        )
        all_rv.extend(res["rv_updates"])
        all_ts.extend(res["ts_updates"])
        all_wcb.extend(res["wcb_updates"])

    apply_shared_table_updates(
        a.outputs_dir, a.legacy_dir, rv_updates=all_rv, ts_updates=all_ts, wcb_updates=all_wcb
    )
    print("[done] Narrow logit rerun complete. Run with --compare-and-rebuild to diff & rebuild reports.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
