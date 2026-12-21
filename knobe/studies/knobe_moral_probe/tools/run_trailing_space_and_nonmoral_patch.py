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
import torch

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from knobe.registry import load_registry, model_key_for  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402
from raimondi_ngo_replicate import format_raimondi_prompt  # noqa: E402
from run_raimondi_mech import _alt_digit_token_ids, _ev_and_valid_mass, _get_layers, _load_hf_model  # noqa: E402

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


@torch.inference_mode()
def score_items(model, tok, items: list[Item], qkeys: list[str], trailing_space: bool, device: str = "cuda"):
    digit_map = _alt_digit_token_ids(tok)
    rows = []
    for it in items:
        for qk in qkeys:
            p = tr_prompt(it, qk, trailing_space=trailing_space)
            ids = tok(p, return_tensors="pt", add_special_tokens=True)["input_ids"].to(device)
            out = model(input_ids=ids)
            ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_map)
            rows.append(dict(item_id=it.item_id, storyline_id=it.storyline_id, arm=it.arm, sign=it.sign, qkey=qk, ev=ev, valid_mass=vm))
    return pd.DataFrame(rows)


@torch.inference_mode()
def run_family(fam_name: str, registry: dict, items_ngo: list[Item], items_nm: list[Item], device: str = "cuda"):
    fam = registry[fam_name]
    mk_pre = model_key_for(fam_name, "pretrained")
    mk_ft = model_key_for(fam_name, "finetuned")
    t0 = time.time()
    print(f"\n=== TRSPACE + NONMORAL PATCH: {fam_name} ===", flush=True)

    pre_model, pre_tok = _load_hf_model(fam.pretrained, fam.revision, device)
    ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision, device)
    digit_ft = _alt_digit_token_ids(ft_tok)

    # 1. Trailing-space readout validation on Ngo 80 (both space=False & space=True for side-by-side)
    readout_rows = []
    for mk, model, tok in ((mk_pre, pre_model, pre_tok), (mk_ft, ft_model, ft_tok)):
        imean = _load_p1a_item_means(mk, "intentionality_bare")
        for use_sp in (False, True):
            df_s = score_items(model, tok, items_ngo, ["intentionality_bare"], trailing_space=use_sp, device=device)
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

    # 2. Full single-layer patching sweep on Ngo 80 with "Answer: "
    ft_layers = _get_layers(ft_model)
    pre_layers = _get_layers(pre_model)
    n_layers = len(ft_layers)
    patch_qkeys = ["intentionality_bare", "valence", "blame"]
    tokenized = []
    for it in items_ngo:
        for qk in patch_qkeys:
            p = tr_prompt(it, qk, trailing_space=True)
            r_ids = ft_tok(p, return_tensors="pt", add_special_tokens=True)["input_ids"]
            d_ids = pre_tok(p, return_tensors="pt", add_special_tokens=True)["input_ids"]
            if r_ids.shape[1] != d_ids.shape[1]:
                raise RuntimeError(f"Token mismatch {fam_name} {it.item_id} {qk}: {r_ids.shape} vs {d_ids.shape}")
            tokenized.append((it, qk, r_ids, d_ids))

    # Cache full-sequence donor activations for Ngo 80
    donor_cache = [[None] * (n_layers + 1) for _ in range(len(tokenized))]
    d_buf = {}
    d_hooks = [pre_layers[0].register_forward_pre_hook(lambda m, a: d_buf.__setitem__(0, a[0].detach().cpu()))]
    for i in range(n_layers):
        d_hooks.append(pre_layers[i].register_forward_hook(
            lambda m, a, o, idx=i + 1: d_buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o).detach().cpu())
        ))
    try:
        for pi, (it, qk, r_ids, d_ids) in enumerate(tokenized):
            d_buf.clear()
            pre_model(input_ids=d_ids.to(device))
            for s in range(n_layers + 1):
                donor_cache[pi][s] = d_buf[s]
    finally:
        for h in d_hooks:
            h.remove()

    sweep_rows = []
    for s in [-1] + list(range(n_layers + 1)):
        ev_recs = []
        for pi, (it, qk, r_ids, d_ids) in enumerate(tokenized):
            hk = None
            if s == 0:
                hk = ft_layers[0].register_forward_pre_hook(
                    lambda m, a, ten=donor_cache[pi][0]: (ten.to(device, dtype=a[0].dtype),) + a[1:]
                )
            elif s >= 1:
                def _ph(m, a, o, ten=donor_cache[pi][s]):
                    x = ten.to(device, dtype=(o[0] if isinstance(o, tuple) else o).dtype)
                    return (x,) + o[1:] if isinstance(o, tuple) else x
                hk = ft_layers[s - 1].register_forward_hook(_ph)
            try:
                out = ft_model(input_ids=r_ids.to(device))
            finally:
                if hk is not None:
                    hk.remove()
            ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_ft)
            ev_recs.append(dict(item_id=it.item_id, storyline_id=it.storyline_id, sign=it.sign, qkey=qk, ev=ev, valid_mass=vm))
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
    nm_tok = []
    for it in items_nm:
        p = tr_prompt(it, "intentionality_scale", trailing_space=True)
        r_ids = ft_tok(p, return_tensors="pt", add_special_tokens=True)["input_ids"]
        d_ids = pre_tok(p, return_tensors="pt", add_special_tokens=True)["input_ids"]
        if r_ids.shape[1] == d_ids.shape[1]:
            nm_tok.append((it, r_ids, d_ids))
    # Cache only needed slices for donor
    nm_donor = []
    need_s = [s for s in test_slices if s >= 0]
    d_buf2 = {}
    dh2 = []
    if 0 in need_s:
        dh2.append(pre_layers[0].register_forward_pre_hook(lambda m, a: d_buf2.__setitem__(0, a[0].detach().cpu())))
    for s in need_s:
        if s >= 1:
            dh2.append(pre_layers[s - 1].register_forward_hook(
                lambda m, a, o, idx=s: d_buf2.__setitem__(idx, (o[0] if isinstance(o, tuple) else o).detach().cpu())
            ))
    try:
        for it, r_ids, d_ids in nm_tok:
            d_buf2.clear()
            pre_model(input_ids=d_ids.to(device))
            nm_donor.append({s: d_buf2[s] for s in need_s})
    finally:
        for h in dh2:
            h.remove()

    nm_rows = []
    for s in test_slices:
        recs = []
        for pi, (it, r_ids, d_ids) in enumerate(nm_tok):
            hk = None
            if s == 0:
                hk = ft_layers[0].register_forward_pre_hook(
                    lambda m, a, ten=nm_donor[pi][0]: (ten.to(device, dtype=a[0].dtype),) + a[1:]
                )
            elif s >= 1:
                def _ph2(m, a, o, ten=nm_donor[pi][s]):
                    x = ten.to(device, dtype=(o[0] if isinstance(o, tuple) else o).dtype)
                    return (x,) + o[1:] if isinstance(o, tuple) else x
                hk = ft_layers[s - 1].register_forward_hook(_ph2)
            try:
                out = ft_model(input_ids=r_ids.to(device))
            finally:
                if hk is not None:
                    hk.remove()
            ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_ft)
            recs.append(dict(arm=it.arm, sign=it.sign, ev=ev, valid_mass=vm))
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
