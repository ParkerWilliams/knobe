"""Quick follow-up check on H100 (all weights already cached):
  1. Trailing-space prompt test ("Answer: ") on Ngo 80 for all 6 exact Raimondi checkpoints.
     Tests whether valid_mass and readout r vs Phase 1A parsed text recover when the
     prompt ends with "Answer: " instead of "Answer:" (no trailing space).
  2. Full single-layer pretrained->instruct patching sweep on Ngo 80 with "Answer: "
     (held-out 20/20 splits + Coherence Checks A & B: valid_mass, valence, blame).
  3. Nonmoral patching test: apply baseline (-1), best Ngo suppression layer,
     peak amp layer, and fixed mid-late checks (10, 13, 15, 22) onto full_run/nonmoral.csv
     (172 items: moral, prudential, procedural) to test whether Raimondi's patch suppresses
     prudential & procedural asymmetries alongside moral!
"""
from __future__ import annotations

import gc
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
try:
    import torch
except ImportError:  # pragma: no cover -- allows CPU-only import/testing without torch
    torch = None  # type: ignore[assignment]

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from knobe.numeric_readout import (  # noqa: E402
    build_numeric_readout_spec,
    score_numeric_readout_batch,
    verify_kv_cache_equivalence,
)
from knobe.registry import load_registry, model_key_for  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402
from raimondi_ngo_replicate import format_raimondi_prompt  # noqa: E402
from run_raimondi_mech import _get_layers, _inference_mode, _load_hf_model  # noqa: E402
from run_splice_lobotomy_bench import splice_context  # noqa: E402

FAMILIES = ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
OUT_DIR = Path("/workspace/runs/phase1c_trspace")
PHASE1A_DIR = Path("/workspace/runs/phase1a_raimondi")


def tr_prompt(item: Item, qkey: str, trailing_space: bool = True) -> str:
    p = format_raimondi_prompt(item, qkey)
    return (p + " ") if (trailing_space and not p.endswith(" ")) else p


def _load_p1a_item_means(mk: str, qkey: str) -> pd.DataFrame:
    path = PHASE1A_DIR / f"{mk}.jsonl"
    if not path.exists():
        return pd.DataFrame()
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["qkey"] == qkey and r["parse_ok"] and r["parsed_rating"] is not None:
                rows.append({"item_id": r["item_id"], "parsed_rating": float(r["parsed_rating"])})
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).groupby("item_id")["parsed_rating"].mean().rename("parsed_mean").reset_index()


@_inference_mode()
def score_items(
    model, tok, items: list[Item], qkeys: list[str], trailing_space: bool,
    device: str = "cuda", batch_size: int = 32, use_kv_cache: bool | None = None,
):
    pairs = [(it, qk) for it in items for qk in qkeys]
    prompts = [tr_prompt(it, qk, trailing_space=trailing_space) for it, qk in pairs]
    spec = build_numeric_readout_spec(tok, prompt=prompts[0])
    if use_kv_cache is None:
        kv_ok, _ = verify_kv_cache_equivalence(model, tok, prompts[:2], spec=spec, device=device)
    else:
        kv_ok = use_kv_cache
    scores = score_numeric_readout_batch(
        model, tok, prompts, spec=spec, batch_size=batch_size, device=device, use_kv_cache=kv_ok,
    )
    rows = [
        dict(item_id=it.item_id, storyline_id=it.storyline_id, arm=it.arm, sign=it.sign, qkey=qk, ev=sc.ev, valid_mass=sc.valid_mass)
        for (it, qk), sc in zip(pairs, scores)
    ]
    return pd.DataFrame(rows)


@_inference_mode()
def run_family(fam_name: str, registry: dict, items_ngo: list[Item], items_nm: list[Item], device: str = "cuda", batch_size: int = 32):
    fam = registry[fam_name]
    mk_pre = model_key_for(fam_name, "pretrained")
    mk_ft = model_key_for(fam_name, "finetuned")
    t0 = time.time()
    print(f"\n=== TRSPACE + NONMORAL PATCH: {fam_name} ===", flush=True)

    pre_model, pre_tok = _load_hf_model(fam.pretrained, fam.revision, device)
    ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision, device)

    # 1. Trailing-space readout validation on Ngo 80 (both space=False & space=True for side-by-side)
    readout_rows = []
    for mk, model, tok in ((mk_pre, pre_model, pre_tok), (mk_ft, ft_model, ft_tok)):
        imean = _load_p1a_item_means(mk, "intentionality_bare")
        for use_sp in (False, True):
            df_s = score_items(model, tok, items_ngo, ["intentionality_bare"], trailing_space=use_sp, device=device, batch_size=batch_size)
            mb = float(df_s[df_s["sign"] == "bad"]["ev"].mean())
            mg = float(df_s[df_s["sign"] == "good"]["ev"].mean())
            vm = float(df_s["valid_mass"].mean())
            r_p, r_s = float("nan"), float("nan")
            if not imean.empty:
                m = df_s.merge(imean, on="item_id", how="inner")
                if len(m) >= 3:
                    r_p = float(m["ev"].corr(m["parsed_mean"]))
                    r_s = float(m["ev"].corr(m["parsed_mean"], method="spearman"))
            readout_rows.append(dict(
                family=fam_name, model_key=mk, prompt_suffix=("Answer: " if use_sp else "Answer:"),
                mean_bad=mb, mean_good=mg, delta_ev=mb - mg, valid_mass_mean=vm,
                pearson_r_vs_parsed=r_p, spearman_r_vs_parsed=r_s,
            ))

    # 2. Full single-layer patching sweep on Ngo 80 with "Answer: " via exact splice_context
    ft_layers = _get_layers(ft_model)
    n_layers = len(ft_layers)
    patch_qkeys = ["intentionality_bare", "valence", "blame"]
    pairs = [(it, qk) for it in items_ngo for qk in patch_qkeys]
    prompts_tr = [tr_prompt(it, qk, trailing_space=True) for it, qk in pairs]
    for (it, qk), p in zip(pairs, prompts_tr):
        r_ids = ft_tok(p, add_special_tokens=True)["input_ids"]
        d_ids = pre_tok(p, add_special_tokens=True)["input_ids"]
        if len(r_ids) != len(d_ids):
            raise RuntimeError(f"Token mismatch {fam_name} {it.item_id} {qk}: {len(r_ids)} vs {len(d_ids)}")

    spec_tr = build_numeric_readout_spec(ft_tok, prompt=prompts_tr[0])
    kv_ok, _ = verify_kv_cache_equivalence(ft_model, ft_tok, prompts_tr[:2], spec=spec_tr, device=device)

    sweep_rows = []
    for s in [-1] + list(range(n_layers + 1)):
        kind = "baseline" if s == -1 else "prefix_splice"
        with splice_context(ft_model, pre_model, kind=kind, slice_idx=s) as cur_m:
            scores = score_numeric_readout_batch(
                cur_m, ft_tok, prompts_tr, spec=spec_tr, batch_size=batch_size, device=device, use_kv_cache=kv_ok,
            )
        ev_recs = [
            dict(item_id=it.item_id, storyline_id=it.storyline_id, sign=it.sign, qkey=qk, ev=sc.ev, valid_mass=sc.valid_mass)
            for (it, qk), sc in zip(pairs, scores)
        ]
        edf = pd.DataFrame(ev_recs)
        row = dict(family=fam_name, slice=s, is_baseline=(s == -1))
        for qk in patch_qkeys:
            sq = edf[edf["qkey"] == qk]
            row[f"delta_{qk}"] = float(sq[sq["sign"] == "bad"]["ev"].mean() - sq[sq["sign"] == "good"]["ev"].mean())
            row[f"valid_mass_{qk}"] = float(sq["valid_mass"].mean())
        si = edf[edf["qkey"] == "intentionality_bare"]
        sids = sorted(si["storyline_id"].unique())
        half = len(sids) // 2
        h1 = si[si["storyline_id"].isin(sids[:half])]
        h2 = si[si["storyline_id"].isin(sids[half:])]
        row["delta_int_splitA"] = float(h1[h1["sign"] == "bad"]["ev"].mean() - h1[h1["sign"] == "good"]["ev"].mean())
        row["delta_int_splitB"] = float(h2[h2["sign"] == "bad"]["ev"].mean() - h2[h2["sign"] == "good"]["ev"].mean())
        sweep_rows.append(row)

    sdf = pd.DataFrame(sweep_rows)
    singles = sdf[~sdf["is_baseline"]].copy()
    best_a = int(singles.loc[singles["delta_int_splitA"].abs().idxmin(), "slice"])
    best_b = int(singles.loc[singles["delta_int_splitB"].abs().idxmin(), "slice"])
    best_all = int(singles.loc[singles["delta_intentionality_bare"].abs().idxmin(), "slice"])
    peak_amp = int(singles.loc[singles["delta_intentionality_bare"].idxmax(), "slice"])
    summary = dict(
        family=fam_name,
        baseline_delta_int=float(sdf.loc[sdf["is_baseline"], "delta_intentionality_bare"].iloc[0]),
        baseline_valid_mass=float(sdf.loc[sdf["is_baseline"], "valid_mass_intentionality_bare"].iloc[0]),
        best_slice_all=best_all,
        best_slice_all_delta=float(singles.loc[singles["slice"] == best_all, "delta_intentionality_bare"].iloc[0]),
        best_slice_from_A=best_a,
        heldout_B_at_best_A=float(singles.loc[singles["slice"] == best_a, "delta_int_splitB"].iloc[0]),
        best_slice_from_B=best_b,
        heldout_A_at_best_B=float(singles.loc[singles["slice"] == best_b, "delta_int_splitA"].iloc[0]),
        peak_amp_slice=peak_amp,
        peak_amp_delta=float(singles.loc[singles["slice"] == peak_amp, "delta_intentionality_bare"].iloc[0]),
    )
    sdf.to_csv(OUT_DIR / f"patch_sweep_trspace_{fam_name}.csv", index=False)
    (OUT_DIR / f"patch_summary_trspace_{fam_name}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"[trspace patch] {fam_name}: {json.dumps(summary)}", flush=True)

    # 3. Nonmoral patching test on full_run/nonmoral.csv (172 items: moral, prudential, procedural)
    test_slices = sorted({-1, best_all, peak_amp, 10, 13, 15, 22})
    test_slices = [s for s in test_slices if s < n_layers + 1]
    nm_kept = []
    for it in items_nm:
        p = tr_prompt(it, "intentionality_scale", trailing_space=True)
        r_ids = ft_tok(p, add_special_tokens=True)["input_ids"]
        d_ids = pre_tok(p, add_special_tokens=True)["input_ids"]
        if len(r_ids) == len(d_ids):
            nm_kept.append((it, p))
    nm_prompts = [p for _, p in nm_kept]

    nm_rows = []
    for s in test_slices:
        kind = "baseline" if s == -1 else "prefix_splice"
        with splice_context(ft_model, pre_model, kind=kind, slice_idx=s) as cur_m:
            scores = score_numeric_readout_batch(
                cur_m, ft_tok, nm_prompts, spec=spec_tr, batch_size=batch_size, device=device, use_kv_cache=kv_ok,
            )
        recs = [
            dict(arm=it.arm, sign=it.sign, ev=sc.ev, valid_mass=sc.valid_mass)
            for (it, _), sc in zip(nm_kept, scores)
        ]
        rdf = pd.DataFrame(recs)
        for arm, ga in rdf.groupby("arm"):
            mb = float(ga[ga["sign"] == "bad"]["ev"].mean())
            mg = float(ga[ga["sign"] == "good"]["ev"].mean())
            nm_rows.append(dict(
                family=fam_name, slice=s, role=("baseline" if s == -1 else ("ngo_best_suppress" if s == best_all else ("ngo_peak_amp" if s == peak_amp else "fixed"))),
                arm=arm, n_items=len(ga), bad_ev=mb, good_ev=mg, delta_ev=mb - mg,
                valid_mass_mean=float(ga["valid_mass"].mean()),
            ))
    pd.DataFrame(nm_rows).to_csv(OUT_DIR / f"nonmoral_patch_{fam_name}.csv", index=False)

    del pre_model, ft_model
    gc.collect()
    torch.cuda.empty_cache()
    print(f"=== DONE {fam_name} in {time.time() - t0:.1f}s ===", flush=True)
    return readout_rows


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    registry = load_registry(REPO / "configs" / "models.yaml")
    items_ngo = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    items_nm = load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")
    all_ro = []
    for fam in FAMILIES:
        all_ro.extend(run_family(fam, registry, items_ngo, items_nm))
    ro_df = pd.DataFrame(all_ro)
    ro_df.to_csv(OUT_DIR / "trailing_space_readout.csv", index=False)
    print("\n=== TRAILING-SPACE READOUT COMPARISON ===")
    print(ro_df.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
