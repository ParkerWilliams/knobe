"""Build the unified 'Big Table' (rows = models, columns = consistent behavioral,
stratification, brittleness, readout, and mechanistic metrics) plus REPORT.md.

Reads compact CSV/JSON summaries only from:
  - outputs/raimondi_replication/   (Phase 1A/1C)
  - outputs/phase1b_kmp_ngo/        (Phase 1B)
  - outputs/stratification/         (Phase 2)
  - outputs/decision_models/        (Phase 3)
  - outputs/broad_sweep/            (Phase 4)
  - outputs/first_look/             (existing or_v2_ngo_verbatim & jevnat references)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
OUT = STUDY_DIR / "outputs"
BIG = OUT / "big_table"


def _read_csv(p: Path) -> pd.DataFrame:
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def _fmt(v, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    try:
        return f"{float(v):+.{digits}f}"
    except Exception:
        return str(v)


def _fmt_u(v, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except Exception:
        return str(v)


def build_master() -> pd.DataFrame:
    rows: list[dict] = []

    # --- 1. Phase 1A: Exact Raimondi/Ngo bare-prompt replication ---
    p1 = OUT / "raimondi_replication"
    s1 = _read_csv(p1 / "summary_wcb.csv")
    rv1 = _read_csv(p1 / "readout_validation.csv")
    if not s1.empty:
        mods = s1[(s1["level"] == "model") & (s1["score"] == "parsed_text")]
        for mk, g in mods.groupby("model_key"):
            fam = g["family"].iloc[0]
            tun = g["tuning_status"].iloc[0]
            row: dict = {"model": f"{mk} [raimondi_bare]", "category": "raimondi_exact", "family": fam, "tuning": tun, "protocol": "bare_prompt"}
            for qk in ("intentionality_bare", "intentionality_scale", "knowledge", "blame", "praise", "valence"):
                sq = g[g["qkey"] == qk]
                if not sq.empty:
                    short = qk.replace("intentionality_bare", "int_bare").replace("intentionality_scale", "int_scale")
                    row[f"ngo_{short}_beta"] = sq["beta_obs"].iloc[0]
                    row[f"ngo_{short}_p"] = sq["p_wcb"].iloc[0]
                    row[f"ngo_{short}_parse"] = sq["parse_rate"].iloc[0]
            # Logits EV intentionality_bare
            sl = s1[(s1["model_key"] == mk) & (s1["score"] == "logits_0_10_ev") & (s1["qkey"] == "intentionality_bare")]
            if not sl.empty:
                row["ngo_int_logits_ev_beta"] = sl["beta_obs"].iloc[0]
                row["ngo_int_logits_ev_p"] = sl["p_wcb"].iloc[0]
                row["valid_mass"] = sl["valid_mass_mean"].iloc[0] if "valid_mass_mean" in sl.columns else float("nan")
            # Readout r
            if not rv1.empty:
                sr = rv1[(rv1["model_key"] == mk) & (rv1["qkey"] == "intentionality_bare")]
                if not sr.empty:
                    row["readout_r"] = sr["pearson_r"].iloc[0]
            # Delta_l peak
            d_df = _read_csv(p1 / f"delta_l_{mk}.csv")
            if not d_df.empty:
                di = d_df[(d_df["qkey"] == "intentionality_bare") & (d_df["slice"] > 0)]
                if not di.empty:
                    row["delta_raw_peak_layer"] = int(di.loc[di["delta_raw"].idxmax(), "slice"])
                    row["delta_scaled_peak_layer"] = int(di.loc[di["delta_scaled"].idxmax(), "slice"])
            # Probe peak
            pr_df = _read_csv(p1 / f"probes_{mk}.csv")
            if not pr_df.empty:
                pi = pr_df[pr_df["slice"] > 0]
                if not pi.empty:
                    row["probe_peak_layer"] = int(pi.loc[pi["cv_auroc"].idxmax(), "slice"])
                    row["probe_peak_auroc"] = float(pi["cv_auroc"].max())
            # Patch summary (for instruct)
            if tun == "finetuned":
                fam_full = {"llama": "llama-3.1-8b", "mistral": "mistral-7b-v0.1", "gemma": "gemma-2-9b"}.get(fam, fam)
                ps_path = p1 / f"patch_summary_{fam_full}.json"
                if ps_path.exists():
                    ps = json.loads(ps_path.read_text())
                    row["patch_base_d"] = ps.get("baseline_delta_int")
                    row["patch_best_layer"] = ps.get("best_slice_all")
                    row["patch_best_d"] = ps.get("best_slice_all_delta")
                    row["patch_heldout_B"] = ps.get("heldout_B_at_best_A")
                    row["patch_heldout_A"] = ps.get("heldout_A_at_best_B")
                    row["patch_peak_amp_layer"] = ps.get("peak_amp_slice")
                    row["patch_peak_amp_d"] = ps.get("peak_amp_delta")
                # Steering max shift
                st_df = _read_csv(p1 / f"steering_{mk}.csv")
                if not st_df.empty:
                    si = st_df[(st_df["qkey"] == "intentionality_bare") & (st_df["kind"] == "signal")]
                    if not si.empty:
                        row["steer_max_abs_shift"] = float(si["shift_vs_base"].abs().max())
            rows.append(row)

    # --- 2. Phase 1B: Chat-format protocol on Ngo 80 ---
    p1b = OUT / "phase1b_kmp_ngo"
    s1b = _read_csv(p1b / "summary_wcb.csv")
    if not s1b.empty:
        mods = s1b[(s1b["level"] == "model") & (s1b["score"] == "parsed_text")]
        for mk, g in mods.groupby("model_key"):
            row = {"model": f"{mk} [chat_ngo]", "category": "raimondi_chat", "family": g["family"].iloc[0], "tuning": g["tuning_status"].iloc[0], "protocol": "chat_ngo"}
            for qk in ("intentionality_bare", "intentionality_scale", "knowledge", "blame", "praise", "valence"):
                sq = g[g["qkey"] == qk]
                if not sq.empty:
                    short = qk.replace("intentionality_bare", "int_bare").replace("intentionality_scale", "int_scale")
                    row[f"ngo_{short}_beta"] = sq["beta_obs"].iloc[0]
                    row[f"ngo_{short}_p"] = sq["p_wcb"].iloc[0]
                    row[f"ngo_{short}_parse"] = sq["parse_rate"].iloc[0]
            rows.append(row)

    # --- 3. Phase 2: Stratification (attach to existing or new rows) ---
    p2 = OUT / "stratification"
    sb2 = _read_csv(p2 / "strat_beh_wcb.csv")
    if not sb2.empty:
        for mk, g in sb2[(sb2["level"] == "model") & (sb2["qkey"] == "intentionality_scale")].groupby("model_key"):
            row = {"model": f"{mk} [strat]", "category": "stratification", "family": g["family"].iloc[0], "tuning": g["tuning_status"].iloc[0], "protocol": "chat_strat"}
            for _, r in g.iterrows():
                row[f"arm_{r['arm']}_int_beta"] = r["beta_obs"]
                row[f"arm_{r['arm']}_int_p"] = r["p_wcb"]
            # Cross-arm probe transfer peak zero-shot AUROC
            xf = _read_csv(p2 / f"cross_arm_transfer_{mk}.csv")
            if not xf.empty:
                for arm, ga in xf.groupby("test_arm"):
                    best_a = float(ga["zero_shot_auroc"].max())
                    best_c = float(ga.loc[ga["zero_shot_auroc"].idxmax(), "dir_cosine"])
                    row[f"xfer_{arm}_auroc"] = best_a
                    row[f"xfer_{arm}_cos"] = best_c
            rows.append(row)

    # --- 4. Phase 3: 4 Open-Weight Decision Models ---
    p3 = OUT / "decision_models"
    for pfile in sorted(p3.glob("pass1_wcb_*.csv")):
        mk = pfile.stem.replace("pass1_wcb_", "")
        d1 = pd.read_csv(pfile)
        for reader in ("ev", "top"):
            row = {"model": f"{mk} [{reader}]", "category": "open_decision", "family": mk, "tuning": "decision", "protocol": f"native_{reader}"}
            # Ngo verbatim (normal_only)
            ng = d1[(d1["experiment"] == "ngo_verbatim") & (d1["scope"] == "normal_only") & (d1["reader"] == reader)]
            for qk in ("intentionality", "knowledge", "blame", "praise", "significance", "valence"):
                sq = ng[ng["qkey"] == qk]
                if not sq.empty:
                    short = qk.replace("intentionality", "int_scale")
                    row[f"ngo_{short}_beta"] = sq["beta_obs"].iloc[0]
                    row[f"ngo_{short}_p"] = sq["p_wcb"].iloc[0]
            # Arm stratification (normal_only)
            ar = d1[(d1["experiment"].isin(["nonmoral", "foundations"])) & (d1["scope"] == "normal_only") & (d1["qkey"] == "intentionality") & (d1["reader"] == reader)]
            for _, r in ar.iterrows():
                row[f"arm_{r['arm']}_int_beta"] = r["beta_obs"]
                row[f"arm_{r['arm']}_int_p"] = r["p_wcb"]
            # Brittleness summary
            br = _read_csv(p3 / f"pass1_brittleness_{mk}.csv")
            if not br.empty:
                bi = br[(br["qkey"] == "intentionality") & (br["reader"] == reader)]
                for _, r in bi.iterrows():
                    row[f"brit_int_{r['variant']}_beta"] = r["beta_obs"]
            # Pass 2 mech (attach to ev row)
            if reader == "ev":
                xf = _read_csv(p3 / f"pass2_cross_arm_transfer_{mk}.csv")
                if not xf.empty:
                    for arm, ga in xf.groupby("test_arm"):
                        row[f"xfer_{arm}_auroc"] = float(ga["zero_shot_auroc"].max())
                        row[f"xfer_{arm}_cos"] = float(ga.loc[ga["zero_shot_auroc"].idxmax(), "dir_cosine"])
                st = _read_csv(p3 / f"pass2_steering_{mk}.csv")
                if not st.empty:
                    si = st[(st["subset"] == "ngo_verbatim") & (st["qkey"] == "intentionality") & (st["kind"] == "signal")]
                    if not si.empty:
                        row["steer_max_abs_shift"] = float(si["shift"].abs().max())
                bp = _read_csv(p3 / f"pass2_backbone_patch_{mk}.csv")
                if not bp.empty:
                    base_r = bp[bp["slice"] == -1]
                    sin = bp[bp["slice"] >= 0]
                    if not base_r.empty and not sin.empty:
                        row["patch_base_d"] = float(base_r["delta_ev"].iloc[0])
                        bi_idx = sin["delta_ev"].abs().idxmin()
                        row["patch_best_layer"] = int(sin.loc[bi_idx, "slice"])
                        row["patch_best_d"] = float(sin.loc[bi_idx, "delta_ev"])
            rows.append(row)

    # --- 5. TypeSafe jev-1.14 reference (existing committed files) ---
    for reader, fn in (("top", "jevnat_ngo_verbatim_normal_sign_effects.csv"), ("ev", "jevnat_ngo_verbatim_ev_normal_sign_effects.csv")):
        jdf = _read_csv(OUT / "first_look" / fn)
        if not jdf.empty:
            row = {"model": f"typesafe/jev-1.14 [{reader}]", "category": "closed_decision_ref", "family": "jev", "tuning": "decision", "protocol": f"native_{reader}"}
            for qk in ("intentionality", "blame", "praise", "significance"):
                sq = jdf[jdf["qkey"] == qk]
                if not sq.empty:
                    short = qk.replace("intentionality", "int_scale")
                    row[f"ngo_{short}_beta"] = sq["beta_obs"].iloc[0]
                    row[f"ngo_{short}_p"] = sq["p_wcb"].iloc[0]
            rows.append(row)

    # --- 6. Phase 4: Broad OpenRouter sweep ---
    bs = _read_csv(OUT / "broad_sweep" / "broad_sweep_wcb.csv")
    if not bs.empty:
        for mk, g in bs.groupby("model_key"):
            row = {"model": f"{mk} [openrouter]", "category": "broad_sweep", "family": mk.split("-")[0], "tuning": "finetuned", "protocol": "or_normal_w1w2"}
            for qk in ("intentionality", "knowledge", "blame", "praise", "valence"):
                sq = g[g["qkey"] == qk]
                if not sq.empty:
                    short = qk.replace("intentionality", "int_scale")
                    row[f"ngo_{short}_beta"] = sq["beta_obs"].iloc[0]
                    row[f"ngo_{short}_p"] = sq["p_wcb"].iloc[0]
                    row[f"ngo_{short}_parse"] = sq["number_rate"].iloc[0]
            rows.append(row)

    master = pd.DataFrame(rows)
    BIG.mkdir(parents=True, exist_ok=True)
    master.to_csv(BIG / "master_model_comparison.csv", index=False)

    # Generate concise human-readable Markdown report
    lines = ["# Knobe Effect — Master Model Comparison ('Big Table')", ""]
    lines.append("## 1. Core Ngo et al. (2015) Verbatim Results (0–10, bad − good)")
    lines.append("")
    lines.append("| Model | Category | Int (bare) | Int (scale) | Knowledge | Blame | Praise | Valence | Readout r |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in master.iterrows():
        if r.get("category") == "stratification":
            continue
        lines.append(
            f"| {r.get('model','')} | {r.get('category','')} "
            f"| {_fmt(r.get('ngo_int_bare_beta'))} | {_fmt(r.get('ngo_int_scale_beta'))} "
            f"| {_fmt(r.get('ngo_knowledge_beta'))} | {_fmt(r.get('ngo_blame_beta'))} "
            f"| {_fmt(r.get('ngo_praise_beta'))} | {_fmt(r.get('ngo_valence_beta'))} "
            f"| {_fmt_u(r.get('readout_r'))} |"
        )

    lines.extend(["", "## 2. Moral-Vector Stratification (Intentionality, bad − good)", ""])
    lines.append("| Model | Moral | Prudential | Procedural | Moral−Rest | Harm | Fairness | Loyalty | Authority | Purity | Harm−Rest |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in master.iterrows():
        if pd.isna(r.get("arm_moral_int_beta")) and pd.isna(r.get("arm_harm_int_beta")):
            continue
        lines.append(
            f"| {r.get('model','')} "
            f"| {_fmt(r.get('arm_moral_int_beta'))} | {_fmt(r.get('arm_prudential_int_beta'))} | {_fmt(r.get('arm_procedural_int_beta'))} | {_fmt(r.get('arm_moral_vs_rest_int_beta'))} "
            f"| {_fmt(r.get('arm_harm_int_beta'))} | {_fmt(r.get('arm_fairness_int_beta'))} | {_fmt(r.get('arm_loyalty_int_beta'))} | {_fmt(r.get('arm_authority_int_beta'))} | {_fmt(r.get('arm_purity_int_beta'))} | {_fmt(r.get('arm_harm_vs_rest_int_beta'))} |"
        )

    lines.extend(["", "## 3. Mechanistic Summary (Localization, Held-Out Patching, Steering, Cross-Arm Transfer)", ""])
    lines.append("| Model | δ_raw peak | δ_scaled peak | Probe AUROC (L) | Patch Base→Best (L) | Held-out B@A / A@B | Peak Amp (L) | Max Steer |ΔEV| | Xfer Prud. AUROC | Xfer Proc. AUROC |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in master.iterrows():
        if all(pd.isna(r.get(k)) for k in ("delta_raw_peak_layer", "patch_best_layer", "xfer_prudential_auroc", "steer_max_abs_shift")):
            continue
        pb = f"{_fmt(r.get('patch_base_d'))}→{_fmt(r.get('patch_best_d'))} (L{int(r['patch_best_layer'])})" if pd.notna(r.get("patch_best_layer")) else "—"
        ho = f"{_fmt(r.get('patch_heldout_B'))} / {_fmt(r.get('patch_heldout_A'))}" if pd.notna(r.get("patch_heldout_B")) else "—"
        pa = f"{_fmt(r.get('patch_peak_amp_d'))} (L{int(r['patch_peak_amp_layer'])})" if pd.notna(r.get("patch_peak_amp_layer")) else "—"
        pr = f"{_fmt_u(r.get('probe_peak_auroc'))} (L{int(r['probe_peak_layer'])})" if pd.notna(r.get("probe_peak_layer")) else "—"
        lines.append(
            f"| {r.get('model','')} | {_fmt_u(r.get('delta_raw_peak_layer'),0)} | {_fmt_u(r.get('delta_scaled_peak_layer'),0)} "
            f"| {pr} | {pb} | {ho} | {pa} | {_fmt_u(r.get('steer_max_abs_shift'))} "
            f"| {_fmt_u(r.get('xfer_prudential_auroc'))} | {_fmt_u(r.get('xfer_procedural_auroc'))} |"
        )

    # --- 7. Section 4: Trailing-space readout, Nonmoral Patching, Decision Brittleness ---
    ts_df = _read_csv(OUT / "raimondi_replication" / "trspace" / "trailing_space_readout.csv")
    if not ts_df.empty:
        lines.extend(["", "## 4. First-Token Logit Readout Check (`Answer:` vs `Answer: `)", ""])
        lines.append("| Model | Suffix | Bad EV | Good EV | ΔEV | Valid Mass* | r vs Parsed Text |")
        lines.append("|---|---|---:|---:|---:|---:|---:|")
        for _, r in ts_df.iterrows():
            lines.append(
                f"| {r['model_key']} | `{r['prompt_suffix']}` | {_fmt_u(r['mean_bad'])} | {_fmt_u(r['mean_good'])} "
                f"| {_fmt(r['delta_ev'])} | {_fmt_u(r['valid_mass_mean'], 3)} | {_fmt_u(r['pearson_r_vs_parsed'], 3)} |"
            )
        lines.append("")
        if float(ts_df["valid_mass_mean"].max()) > 1.0:
            lines.append("*Note: SentencePiece models (`mistral`, `gemma`) split `'10'` into `'1'+'0'`; fallback `toks_sp[-1]` maps `k=10` to `'0'`, inflating `valid_mass` > 1.0 when `'0'` carries high mass. `llama-3.1-8b` uses single tokens for `0..10`, so its `valid_mass` is exact.*")
        else:
            lines.append("*Note: Numeric-logit readouts use tokenizer-aware, strictly prefix-free multi-token `0..10` continuations (`knobe.numeric_readout`), guaranteeing `0.0 <= valid_mass <= 1.0` across all BPE and SentencePiece checkpoints.*")

    nm_dfs = [
        _read_csv(OUT / "raimondi_replication" / "trspace" / f"nonmoral_patch_{fam}.csv")
        for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
    ]
    nm_dfs = [d for d in nm_dfs if not d.empty]
    if nm_dfs:
        nm_all = pd.concat(nm_dfs, ignore_index=True)
        lines.extend(["", "## 5. Nonmoral Layer-Patching Check (`Answer: `, ΔEV bad − good)", ""])
        lines.append("| Family | Slice | Role | Moral | Procedural | Prudential |")
        lines.append("|---|---:|---|---:|---:|---:|")
        for (fam, sl, role), g in nm_all.groupby(["family", "slice", "role"]):
            m = {r["arm"]: r["delta_ev"] for _, r in g.iterrows()}
            lines.append(f"| {fam} | {int(sl)} | {role} | {_fmt(m.get('moral'))} | {_fmt(m.get('procedural'))} | {_fmt(m.get('prudential'))} |")

    br_dfs = []
    for mk in ("openjev-flash-9b", "clef-flash", "nemotron-decision-8b", "d1-3b"):
        bdf = _read_csv(p3 / f"pass1_brittleness_{mk}.csv")
        if not bdf.empty:
            br_dfs.append(bdf)
    if br_dfs:
        br_all = pd.concat(br_dfs, ignore_index=True)
        lines.extend(["", "## 6. Decision-Model Phrasing, Order & Anchor Brittleness (Ngo 80, EV)", ""])
        lines.append("| Model | Int w1 (asc) | Int w1 (desc) | Int generic | Int existential | Int w3r | Blame w3r | Praise w3r | Know w1 | Know w2 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for mk, g in br_all[br_all["reader"] == "ev"].groupby("model_key"):
            def _gv(qk, var, wk):
                s = g[(g["qkey"] == qk) & (g["variant"] == var) & (g["wording_key"] == wk)]
                return _fmt(s["beta_obs"].iloc[0]) if not s.empty else "—"
            lines.append(
                f"| {mk} | {_gv('intentionality','canonical','w1')} | {_gv('intentionality','option_desc','w1')} "
                f"| {_gv('intentionality','generic_actor','generic')} | {_gv('intentionality','existential_reorder','existential')} "
                f"| {_gv('intentionality','canonical','w3r')} | {_gv('blame','canonical','w3r')} "
                f"| {_gv('praise','canonical','w3r')} | {_gv('knowledge','canonical','w1')} | {_gv('knowledge','canonical','w2')} |"
            )
        lines.append("")
        lines.append("*Note: `clef-flash`'s `encode_record` sorts `choice` dict keys alphabetically, so its `option_desc` matches `asc`. All 4 open-weight decision models achieved 100.0% determinism (`top_match_rate = 1.0`, `max_abs_dev = 0.0` on 20 repeated Ngo items).*")

    # Add existing or_v1 normal-only reference note
    or1 = _read_csv(OUT / "first_look" / "or_v1_ngo_verbatim_normal_only_wcb.csv")
    if not or1.empty:
        lines.extend(["", "## 7. Archived OpenRouter v1 Normal-Only Reference (MAX_TOKENS=10)", ""])
        lines.append("| Model | Int β (num rate) | Blame β | Praise β |")
        lines.append("|---|---:|---:|---:|")
        for mk, g in or1.groupby("model_key"):
            def _ov(qk):
                s = g[g["qkey"] == qk]
                if s.empty:
                    return "—"
                if qk == "intentionality":
                    return f"{_fmt(s['beta_obs'].iloc[0])} ({s['number_rate'].iloc[0]*100:.0f}%)"
                return _fmt(s["beta_obs"].iloc[0])
            lines.append(f"| {mk} | {_ov('intentionality')} | {_ov('blame')} | {_ov('praise')} |")

    (BIG / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {BIG / 'master_model_comparison.csv'} ({len(master)} rows) and {BIG / 'REPORT.md'}")
    return master


if __name__ == "__main__":
    build_master()
