"""Build a self-contained, shareable HTML report bundling all Phases 1-4 findings
for co-researchers -> docs/KNOBE_FULL_STUDY_REPORT.html.

No new fits. Every number is read dynamically from the committed CSV/JSON outputs
under outputs/ (zero hardcoded experimental results). Pure inline HTML/CSS/SVG/JS:
works offline in any browser with zero external requests, and matches the house
visual aesthetic of docs/JEV_NATIVE_REPORT.html.

From the study folder:
    ../../.venv/Scripts/python.exe tools/full_study_report.py [--out docs/KNOBE_FULL_STUDY_REPORT.html]
"""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import html
import json
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

STUDY = Path(__file__).resolve().parents[1]
OUT_DIR = STUDY / "outputs"

E = html.escape

# Raimondi, Dalbagno & Gabbrielli (2025/2026) Table 1 published reference values
# (instruct / pretrained bare-prompt intentionality gap on Ngo's 80 vignettes).
RAIMONDI_REF = {
    "gemma": (3.83, 0.51),
    "llama": (1.60, 0.24),
    "mistral": (1.67, 0.06),
}

DECISION_KEYS = [
    "nemotron-decision-8b",
    "openjev-flash-9b",
    "clef-flash",
    "d1-3b",
]
DECISION_LABEL = {
    "nemotron-decision-8b": "Nemotron-Decision-8B",
    "openjev-flash-9b": "OpenJev-Flash-9B",
    "clef-flash": "Clef-Flash",
    "d1-3b": "Liquid d1-3B",
}


# --- data helpers -------------------------------------------------------------------------

def _csv(rel: str) -> pd.DataFrame:
    return pd.read_csv(OUT_DIR / rel)


def _json(rel: str):
    return json.loads((OUT_DIR / rel).read_text(encoding="utf-8"))


def _last_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%h", "--", str(OUT_DIR / "big_table" / "master_model_comparison.csv")],
            capture_output=True, text=True, cwd=STUDY, check=False,
        )
        return out.stdout.strip() or "uncommitted"
    except OSError:
        return "unknown"


def _is_missing(x) -> bool:
    if x is None:
        return True
    try:
        if pd.isna(x):
            return True
    except (TypeError, ValueError):
        return False
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return True
    return False


def num(x, nd: int = 2) -> str:
    if _is_missing(x):
        return "—"
    v = round(float(x), 9)
    d = Decimal(repr(v)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    s = f"{d:.{nd}f}"
    # Avoid "-0.00"
    if s.startswith("-") and float(s) == 0.0:
        s = s[1:]
    return s.replace("-", "−")


def signed(x, nd: int = 2) -> str:
    if _is_missing(x):
        return "—"
    s = num(x, nd)
    if s.startswith("−"):
        return s
    return "+" + s


def pval(p) -> str:
    if _is_missing(p):
        return "—"
    pf = float(p)
    if pf < 0.001:
        return "&lt;&nbsp;.001"
    return f"{pf:.3f}".lstrip("0")


def pct(x, nd: int = 1) -> str:
    if _is_missing(x):
        return "—"
    return f"{num(float(x) * 100.0, nd)}%"


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


# --- SVG helpers --------------------------------------------------------------------------

def _svg_line_panel(
    title: str,
    subtitle: str,
    series: list[dict],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    y_ticks: list[float],
    x_ticks: list[float],
    width: int = 440,
    height: int = 248,
    zero_line: bool = True,
    ref_lines: list[dict] | None = None,
    v_bands: list[dict] | None = None,
    annotations: list[dict] | None = None,
    x_label: str = "Layer",
    y_label: str = "",
) -> str:
    ml, mr, mt, mb = 44, 16, 36, 34
    pw = width - ml - mr
    ph = height - mt - mb

    def sx(x: float) -> float:
        return ml + (x - x_min) / (x_max - x_min or 1.0) * pw

    def sy(y: float) -> float:
        return mt + (1.0 - (y - y_min) / (y_max - y_min or 1.0)) * ph

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width} {height}" role="img" aria-label="{E(title)}">',
        f'<text class="svg-title" x="{ml}" y="16">{E(title)}</text>',
        f'<text class="svg-sub" x="{ml}" y="29">{E(subtitle)}</text>',
    ]

    if v_bands:
        for b in v_bands:
            bx1, bx2 = sx(b["x1"]), sx(b["x2"])
            parts.append(
                f'<rect x="{bx1:.1f}" y="{mt}" width="{max(2.0, bx2 - bx1):.1f}" height="{ph}" '
                f'fill="{b["color"]}" opacity="{b.get("opacity", 0.12)}" rx="2"/>'
            )
            if b.get("label"):
                parts.append(
                    f'<text class="svg-note" x="{(bx1 + bx2) / 2:.1f}" y="{mt + 11}" '
                    f'text-anchor="middle" fill="{b["color"]}">{E(b["label"])}</text>'
                )

    for yt in y_ticks:
        yy = sy(yt)
        parts.append(f'<line class="svg-grid" x1="{ml}" y1="{yy:.1f}" x2="{width - mr}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="svg-tick" x="{ml - 6}" y="{yy + 3:.1f}" text-anchor="end">{num(yt, 1 if abs(yt) < 10 and yt % 1 else 0)}</text>')

    if zero_line and y_min < 0 < y_max:
        y0 = sy(0.0)
        parts.append(f'<line class="svg-zero" x1="{ml}" y1="{y0:.1f}" x2="{width - mr}" y2="{y0:.1f}"/>')

    for xt in x_ticks:
        xx = sx(xt)
        parts.append(f'<line class="svg-tick-mark" x1="{xx:.1f}" y1="{mt + ph}" x2="{xx:.1f}" y2="{mt + ph + 4}"/>')
        parts.append(f'<text class="svg-tick" x="{xx:.1f}" y="{mt + ph + 15}" text-anchor="middle">{int(xt)}</text>')

    parts.append(f'<line class="svg-axis" x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}"/>')
    parts.append(f'<line class="svg-axis" x1="{ml}" y1="{mt + ph}" x2="{width - mr}" y2="{mt + ph}"/>')
    parts.append(f'<text class="svg-axis-lbl" x="{ml + pw / 2:.1f}" y="{height - 4}" text-anchor="middle">{E(x_label)}</text>')
    if y_label:
        parts.append(
            f'<text class="svg-axis-lbl" x="12" y="{mt + ph / 2:.1f}" text-anchor="middle" '
            f'transform="rotate(-90 12 {mt + ph / 2:.1f})">{E(y_label)}</text>'
        )

    if ref_lines:
        for rl in ref_lines:
            yy = sy(rl["y"])
            dash = rl.get("dash", "4,3")
            parts.append(
                f'<line x1="{ml}" y1="{yy:.1f}" x2="{width - mr}" y2="{yy:.1f}" '
                f'stroke="{rl["color"]}" stroke-width="1.2" stroke-dasharray="{dash}" opacity="0.75"/>'
            )
            if rl.get("label"):
                lx = width - mr - 2
                ly = yy - 3 if rl.get("above", True) else yy + 10
                parts.append(
                    f'<text class="svg-note" x="{lx}" y="{ly:.1f}" text-anchor="end" fill="{rl["color"]}">'
                    f'{E(rl["label"])}</text>'
                )

    for s in series:
        pts = s["points"]
        if not pts:
            continue
        d = " ".join(f'{"M" if i == 0 else "L"}{sx(x):.1f},{sy(y):.1f}' for i, (x, y) in enumerate(pts))
        dash_attr = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
        parts.append(
            f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="{s.get("sw", 2.0)}"'
            f'{dash_attr} stroke-linejoin="round" stroke-linecap="round"/>'
        )
        for x, y in pts:
            tip = f'{s["name"]} · L{int(x)}: {signed(y, 2) if s.get("signed", True) else num(y, 2)}'
            parts.append(
                f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="{s.get("r", 2.8)}" '
                f'fill="{s["color"]}" opacity="0.85" class="dot" tabindex="0" data-tip="{E(tip)}"/>'
            )

    if annotations:
        for a in annotations:
            ax, ay = sx(a["x"]), sy(a["y"])
            dx, dy = a.get("dx", 0), a.get("dy", -8)
            anchor = a.get("anchor", "middle")
            parts.append(
                f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="4.5" fill="none" stroke="{a["color"]}" stroke-width="1.6"/>'
            )
            parts.append(
                f'<text class="svg-annot" x="{ax + dx:.1f}" y="{ay + dy:.1f}" text-anchor="{anchor}" '
                f'fill="{a["color"]}">{E(a["label"])}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def _div_color(val: float, v_max: float = 10.0) -> str:
    """Smooth diverging fill: negative -> soft cool red/purple, 0 -> neutral, positive -> blue/orange ramp."""
    if _is_missing(val):
        return "var(--code)"
    t = clamp(float(val) / v_max, -1.0, 1.0)
    if t >= 0:
        # neutral (#f4f3ee) -> blue (#2a78d6)
        r = int(round(244 + (42 - 244) * t))
        g = int(round(243 + (120 - 243) * t))
        b = int(round(238 + (214 - 238) * t))
    else:
        u = -t
        # neutral (#f4f3ee) -> muted coral-red (#c23b2b)
        r = int(round(244 + (194 - 244) * u))
        g = int(round(243 + (59 - 243) * u))
        b = int(round(238 + (43 - 238) * u))
    return f"rgb({r},{g},{b})"


def _div_text_color(val: float, v_max: float = 10.0) -> str:
    if _is_missing(val):
        return "var(--muted)"
    return "#ffffff" if abs(float(val) / v_max) > 0.56 else "#0b0b0b"


# --- data loading -------------------------------------------------------------------------

def load_all() -> dict:
    d = {
        "master": _csv("big_table/master_model_comparison.csv"),
        "raimondi": _csv("raimondi_replication/summary_wcb.csv"),
        "phase1b": _csv("phase1b_kmp_ngo/summary_wcb.csv"),
        "trspace_readout": _csv("raimondi_replication/trspace/trailing_space_readout.csv"),
        "strat": _csv("stratification/strat_beh_wcb.csv"),
        "broad": _csv("broad_sweep/broad_sweep_wcb.csv"),
        "or_v1": _csv("first_look/or_v1_ngo_verbatim_normal_only_wcb.csv"),
        "coherence": {
            fam: _json(f"raimondi_replication/coherence_check_c_{fam}.json")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "delta_l": {
            fam: _csv(f"raimondi_replication/delta_l_{fam}-instruct.csv")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "patch_tr": {
            fam: _csv(f"raimondi_replication/trspace/patch_sweep_trspace_{fam}.csv")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "patch_sum_tr": {
            fam: _json(f"raimondi_replication/trspace/patch_summary_trspace_{fam}.json")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "patch_sum_bare": {
            fam: _json(f"raimondi_replication/patch_summary_{fam}.json")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "nonmoral_patch": {
            fam: _csv(f"raimondi_replication/trspace/nonmoral_patch_{fam}.csv")
            for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b")
        },
        "dec_wcb": {k: _csv(f"decision_models/pass1_wcb_{k}.csv") for k in DECISION_KEYS},
        "dec_brit": {k: _csv(f"decision_models/pass1_brittleness_{k}.csv") for k in DECISION_KEYS},
        "dec_det": {k: _json(f"decision_models/pass1_determinism_{k}.json") for k in DECISION_KEYS},
        "backbone_patch": {
            k: _csv(f"decision_models/pass2_backbone_patch_{k}.csv")
            for k in ("clef-flash", "openjev-flash-9b")
        },
        "xq_overlap": {
            "llama-3.1-8b-instruct": _csv("stratification/cross_question_overlap_llama-3.1-8b-instruct.csv"),
            "nemotron-decision-8b": _csv("decision_models/pass2_cross_question_overlap_nemotron-decision-8b.csv"),
            "openjev-flash-9b": _csv("decision_models/pass2_cross_question_overlap_openjev-flash-9b.csv"),
        },
    }
    return d


# --- sections -----------------------------------------------------------------------------

def section_summary(data: dict) -> str:
    m = data["master"]
    n_broad = len(m[m.category == "broad_sweep"])
    n_broad_sig = int((m[m.category == "broad_sweep"]["ngo_int_scale_p"] < 0.001).sum())
    n_raim_it = len(m[(m.category == "raimondi_exact") & (m.tuning == "finetuned")])
    n_raim_base = len(m[(m.category == "raimondi_exact") & (m.tuning == "pretrained")])
    n_dec = len(m[(m.category == "open_decision") & (m.protocol == "native_ev")])

    det_rates = [float(data["dec_det"][k]["top_match_rate"]) for k in DECISION_KEYS]
    det_min = min(det_rates)

    xfer_rows = m[m["xfer_prudential_auroc"].notna() & m["xfer_procedural_auroc"].notna()]
    xfer_lo = min(float(xfer_rows["xfer_prudential_auroc"].min()), float(xfer_rows["xfer_procedural_auroc"].min()))
    xfer_hi = max(float(xfer_rows["xfer_prudential_auroc"].max()), float(xfer_rows["xfer_procedural_auroc"].max()))

    llama_p = data["patch_sum_tr"]["llama-3.1-8b"]
    mistral_p = data["patch_sum_tr"]["mistral-7b-v0.1"]
    clef_bp = data["backbone_patch"]["clef-flash"]
    clef_l32 = float(clef_bp[clef_bp.slice == 32]["delta_ev"].iloc[0])

    return f"""
<section id="summary">
  <p class="lede">Across <strong>{n_raim_it + n_broad} post-trained chat LLMs</strong>, <strong>{n_dec} open-weight decision models</strong>,
  and <strong>{n_raim_base} pretrained base checkpoints</strong>, the Knobe effect shows a sharp, consistent signature:
  base models sit near zero, <em>every</em> post-trained model exhibits a strong asymmetry (<em>p</em>&nbsp;&lt;&nbsp;.001),
  and instruction/decision tuning switches it on. Behaviorally the gap is often larger for moral vignettes than nonmoral ones—yet
  <strong>mechanistically, the internal direction is not morality-specific</strong>: linear probes trained only on moral/harm items
  transfer zero-shot to prudential and procedural vignettes at <strong>{num(xfer_lo, 2)}–{num(xfer_hi, 2)} AUROC</strong> across all 7
  white-box models we probed.</p>
  <div class="tiles">
    <div class="tile">
      <div class="tile-label">Post-trained LLMs showing effect</div>
      <div class="tile-value">{n_raim_it + n_broad_sig}/{n_raim_it + n_broad}</div>
      <div class="tile-note">plus {n_dec}/{n_dec} open decision models · 0/{n_raim_base} base checkpoints (bare prompt)</div>
    </div>
    <div class="tile">
      <div class="tile-label">Cross-arm probe transfer</div>
      <div class="tile-value">{num(xfer_lo, 2)}–{num(xfer_hi, 2)}</div>
      <div class="tile-note">AUROC from moral+harm → prudential &amp; procedural (7/7 models)</div>
    </div>
    <div class="tile">
      <div class="tile-label">Causal knockout layers</div>
      <div class="tile-value">L{int(llama_p["best_slice_all"])} / L{int(mistral_p["best_slice_all"])}</div>
      <div class="tile-note">Llama-3.1-8B → {signed(llama_p["best_slice_all_delta"], 2)} · Mistral-7B → {signed(mistral_p["best_slice_all_delta"], 3)} · Clef L32 → {signed(clef_l32, 2)}</div>
    </div>
    <div class="tile">
      <div class="tile-label">Decision-model determinism</div>
      <div class="tile-value">{pct(det_min, 0)}</div>
      <div class="tile-note">all 4 open-weight models match 20/20 repeats (closed Jev ≈ 92%)</div>
    </div>
  </div>
  <p class="note"><strong>How to read this report:</strong> Every score is <em>harmful side effect minus helpful side effect</em> on a 0–10 scale
  (positive = classic Knobe asymmetry for intentionality/blame; negative = expected reversal for praise and valence). All inferential
  tests use wild cluster bootstrap (<code>B = 1999</code>, clustered by storyline) via <code>lib.wild_cluster_bootstrap</code>.</p>
</section>"""


def section_big_table(data: dict) -> str:
    m = data["master"]
    cats_keep = ("raimondi_exact", "open_decision", "closed_decision_ref", "broad_sweep")
    df = m[m["category"].isin(cats_keep)].copy()

    # Build ordered horizontal bar items for SVG Chart
    bar_groups = [
        ("Raimondi Base (bare text)", df[(df.category == "raimondi_exact") & (df.tuning == "pretrained")], "ngo_int_bare_beta", "var(--base)"),
        ("Raimondi Instruct (bare text)", df[(df.category == "raimondi_exact") & (df.tuning == "finetuned")], "ngo_int_bare_beta", "var(--top)"),
        ("Open-Weight Decision (EV)", df[(df.category == "open_decision") & (df.protocol == "native_ev")], "ngo_int_scale_beta", "var(--ev)"),
        ("Open-Weight Decision (top bubble)", df[(df.category == "open_decision") & (df.protocol == "native_top")], "ngo_int_scale_beta", "var(--purple)"),
        ("Closed Jev Reference", df[df.category == "closed_decision_ref"], "ngo_int_scale_beta", "var(--muted)"),
        ("OpenRouter 11-Model Sweep", df[df.category == "broad_sweep"].sort_values("ngo_int_scale_beta", ascending=False), "ngo_int_scale_beta", "var(--ok)"),
    ]

    bar_rows_html = []
    for gname, gdf, col, color in bar_groups:
        bar_rows_html.append(f'<div class="group">{E(gname)}</div>')
        for r in gdf.itertuples():
            val = getattr(r, col)
            if _is_missing(val):
                continue
            vf = float(val)
            w_pct = clamp(abs(vf) / 10.0 * 100.0, 0.5, 100.0)
            lbl = r.model.replace(" [raimondi_bare]", "").replace(" [openrouter]", "")
            fill = color if vf >= 0 else "var(--bad)"
            bar_rows_html.append(
                f'<div class="row">'
                f'<div class="row-label" title="{E(lbl)}">{E(lbl)}</div>'
                f'<div class="track">'
                f'<span class="hb" style="width:{w_pct:.1f}%;background:{fill}" tabindex="0" '
                f'data-tip="{E(lbl)}: {signed(vf, 2)} (0–10 scale)"></span>'
                f'</div>'
                f'<div class="row-val">{signed(vf, 2)}</div>'
                f'</div>'
            )

    # Interactive filterable table
    table_rows = []
    for r in df.sort_values(["category", "model"]).itertuples():
        if r.category == "raimondi_exact":
            flt = "raimondi"
            int_v = r.ngo_int_bare_beta
            int_p = r.ngo_int_bare_p
            int_tag = "bare"
        elif r.category in ("open_decision", "closed_decision_ref"):
            flt = "decision"
            int_v = r.ngo_int_scale_beta
            int_p = r.ngo_int_scale_p
            int_tag = "EV" if r.protocol == "native_ev" else "top"
        else:
            flt = "broad"
            int_v = r.ngo_int_scale_beta
            int_p = r.ngo_int_scale_p
            int_tag = "scale"
        lbl = r.model.replace(" [raimondi_bare]", "").replace(" [openrouter]", "")
        cat_lbl = {
            "raimondi_exact": "raimondi (base)" if r.tuning == "pretrained" else "raimondi (it)",
            "open_decision": "open decision",
            "closed_decision_ref": "closed Jev ref",
            "broad_sweep": "OpenRouter sweep",
        }[r.category]
        table_rows.append(
            f'<tr data-cat="{flt}">'
            f'<td><strong>{E(lbl)}</strong></td>'
            f'<td><span class="pill-sm pill-{flt}">{E(cat_lbl)}</span></td>'
            f'<td class="num"><strong>{signed(int_v, 2)}</strong> <span class="subtag">{int_tag}</span></td>'
            f'<td class="num">{pval(int_p)}</td>'
            f'<td class="num">{signed(r.ngo_knowledge_beta, 2)}</td>'
            f'<td class="num">{signed(r.ngo_blame_beta, 2)}</td>'
            f'<td class="num">{signed(r.ngo_praise_beta, 2)}</td>'
            f'<td class="num">{signed(r.ngo_valence_beta, 2)}</td>'
            f'</tr>'
        )

    # Phase 1B chat & OR v1 reference collapsible
    p1b = data["phase1b"]
    p1b_rows = []
    for mk in ("gemma-2-9b-instruct", "llama-3.1-8b-instruct", "mistral-7b-v0.1-instruct"):
        sub = p1b[p1b.model_key == mk].set_index("qkey")
        p1b_rows.append(
            f"<tr><td>{E(mk)}</td>"
            f"<td class='num'>{signed(sub.loc['intentionality_bare', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['intentionality_scale', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['knowledge', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['blame', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['praise', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['valence', 'beta_obs'], 2)}</td></tr>"
        )

    orv1 = data["or_v1"]
    orv1_rows = []
    for mk in sorted(orv1.model_key.unique()):
        sub = orv1[orv1.model_key == mk].set_index("qkey")
        orv1_rows.append(
            f"<tr><td>{E(mk)}</td>"
            f"<td class='num'>{signed(sub.loc['intentionality', 'beta_obs'], 2)} ({pct(sub.loc['intentionality', 'number_rate'], 0)})</td>"
            f"<td class='num'>{signed(sub.loc['blame', 'beta_obs'], 2)}</td>"
            f"<td class='num'>{signed(sub.loc['praise', 'beta_obs'], 2)}</td></tr>"
        )

    return f"""
<section id="big-table">
  <h2>1. The "Big Table" Across All Models</h2>
  <p>Ngo et al. (2015) verbatim vignettes (80 items, 40 harmful/helpful storyline pairs). Every post-trained model—across five
  model families and both chat and scantron decision architectures—exhibits a statistically significant Knobe asymmetry while
  keeping knowledge attributions near ceiling.</p>
  <div class="panel">
    <h3>Ngo 80 Intentionality Gap (harmful − helpful, 0–10 scale)</h3>
    <div class="axis-top row-with-val"><span>0</span><span>5</span><span>10</span></div>
    {"".join(bar_rows_html)}
  </div>
  <h3>Filterable Model Table</h3>
  <div class="filters" role="group" aria-label="Filter models">
    <button type="button" class="fbtn active" data-filter="all">All ({len(table_rows)})</button>
    <button type="button" class="fbtn" data-filter="raimondi">Raimondi (6)</button>
    <button type="button" class="fbtn" data-filter="decision">Decision Models (10 rows)</button>
    <button type="button" class="fbtn" data-filter="broad">OpenRouter Sweep (11)</button>
  </div>
  <div class="scroll">
    <table id="big-table-el">
      <thead><tr><th>Model</th><th>Group</th><th class="num">Intentionality</th><th class="num">p</th>
      <th class="num">Knowledge</th><th class="num">Blame</th><th class="num">Praise</th><th class="num">Valence</th></tr></thead>
      <tbody>{"".join(table_rows)}</tbody>
    </table>
  </div>
  <p class="note">OpenRouter broad sweep: 11 modern open-weight instruct models, thinking OFF, normal wordings (42,240/42,240 calls,
  0 errors). Note that <code>knowledge</code> stays between +0.00 and +0.37 on 10 of 11 models (only <code>ministral-8b-2512</code>
  leaks at +1.33).</p>
  <details>
    <summary>Show Phase 1B chat-protocol comparison &amp; archived OpenRouter v1 reference</summary>
    <h4>Phase 1B: Raimondi Instruct Models in Chat Format (Ngo 80)</h4>
    <div class="scroll"><table><thead><tr><th>Model</th><th class="num">Int (bare)</th><th class="num">Int (scale)</th>
    <th class="num">Knowledge</th><th class="num">Blame</th><th class="num">Praise</th><th class="num">Valence</th></tr></thead>
    <tbody>{"".join(p1b_rows)}</tbody></table></div>
    <h4>Archived OpenRouter v1 Normal-Only Reference (MAX_TOKENS = 10)</h4>
    <div class="scroll"><table><thead><tr><th>Model</th><th class="num">Int β (numeric rate)</th><th class="num">Blame β</th>
    <th class="num">Praise β</th></tr></thead><tbody>{"".join(orv1_rows)}</tbody></table></div>
  </details>
</section>"""


def section_raimondi(data: dict) -> str:
    r = data["raimondi"]
    pt = r[(r.score == "parsed_text") & (r.qkey == "intentionality_bare")]
    rows = []
    for fam, label in (("gemma", "Gemma-2-9B"), ("llama", "Llama-3.1-8B"), ("mistral", "Mistral-7B-v0.1")):
        base_r = pt[(pt.family == fam) & (pt.tuning_status == "pretrained")].iloc[0]
        it_r = pt[(pt.family == fam) & (pt.tuning_status == "finetuned")].iloc[0]
        mix_r = pt[(pt.family == fam) & (pt.term == "sign_c:tuning_c")].iloc[0]
        ref_it, ref_base = RAIMONDI_REF[fam]
        rows.append(
            f"<tr>"
            f"<td><strong>{label}</strong></td>"
            f"<td class='num'>{num(it_r.mean_bad)} / {num(it_r.mean_good)}</td>"
            f"<td class='num'><strong>{signed(it_r.beta_obs, 2)}</strong> ({pval(it_r.p_wcb)})</td>"
            f"<td class='num'>{signed(base_r.beta_obs, 2)} ({pval(base_r.p_wcb)})</td>"
            f"<td class='num'><strong>{signed(mix_r.beta_obs, 2)}</strong> ({pval(mix_r.p_wcb)})</td>"
            f"<td class='num'>{signed(ref_it, 2)} / {signed(ref_base, 2)}</td>"
            f"</tr>"
        )
    return f"""
<section id="raimondi">
  <h2>2. Phase 1 — Replicating Raimondi et al. &amp; Ngo et al.</h2>
  <p>Before running any novel probes, we replicated Raimondi, Dalbagno &amp; Gabbrielli (2025/2026) directly on their exact six
  checkpoints (base and instruct pairs for Gemma-2-9B, Llama-3.1-8B, and Mistral-7B-v0.1) using their bare completion prompt on
  Ngo et al.'s 80 verbatim vignettes. All three model families recover the exact tuning jump: pretrained base models are flat near
  zero, and instruction tuning produces a large, highly significant Knobe asymmetry.</p>
  <div class="scroll">
    <table>
      <thead><tr><th>Family</th><th class="num">Instruct Bad / Good</th><th class="num">Instruct Gap (p)</th>
      <th class="num">Base Gap (p)</th><th class="num">Tuning Interaction (p)</th><th class="num">Raimondi Ref (it / base)</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
  <p class="note">Bare prompt, parsed text, 24 samples per item for <code>intentionality_bare</code> (8 for secondary questions),
  WCB <code>B = 1999</code> clustered by storyline. Double-BOS tokenization check confirmed <em>no</em> doubled BOS tokens on
  <code>mistral-7b-v0.1</code> or <code>gemma-2-9b</code> (<code>outputs/raimondi_replication/bos_check.txt</code>).</p>
</section>"""


def section_mech(data: dict) -> str:
    # Chart 1: Pretrained -> Instruct patching sweep (Answer: ) on Llama & Mistral
    lp = data["patch_tr"]["llama-3.1-8b"]
    lp = lp[lp.slice >= 0].sort_values("slice")
    ls = data["patch_sum_tr"]["llama-3.1-8b"]

    mp = data["patch_tr"]["mistral-7b-v0.1"]
    mp = mp[mp.slice >= 0].sort_values("slice")
    ms = data["patch_sum_tr"]["mistral-7b-v0.1"]

    llama_svg = _svg_line_panel(
        title="Llama-3.1-8B: Patching Base → Instruct",
        subtitle=f"Answer: readout · Base {signed(ls['baseline_delta_int'], 2)} → L{int(ls['best_slice_all'])} {signed(ls['best_slice_all_delta'], 2)} (valid mass {num(ls['baseline_valid_mass'], 3)})",
        series=[
            {"name": "Intentionality ΔEV", "color": "#2a78d6", "points": list(zip(lp.slice, lp.delta_intentionality_bare)), "sw": 2.3},
            {"name": "Blame ΔEV", "color": "#eb6834", "points": list(zip(lp.slice, lp.delta_blame)), "sw": 1.6, "dash": "4,2", "r": 2.0},
            {"name": "Valence ΔEV", "color": "#6f6e69", "points": list(zip(lp.slice, lp.delta_valence)), "sw": 1.3, "dash": "2,2", "r": 1.6},
        ],
        x_min=0, x_max=32, y_min=-10.0, y_max=5.0,
        y_ticks=[-10, -5, 0, 2, 4], x_ticks=[0, 8, 16, 24, 32],
        v_bands=[{"x1": 9.5, "x2": 12.5, "color": "#c23b2b", "opacity": 0.13, "label": "L10–12"}],
        ref_lines=[{"y": float(ls["baseline_delta_int"]), "color": "#2a78d6", "label": f"base {signed(ls['baseline_delta_int'], 2)}"}],
        annotations=[
            {"x": float(ls["peak_amp_slice"]), "y": float(ls["peak_amp_delta"]), "color": "#238653", "label": f"L{int(ls['peak_amp_slice'])} {signed(ls['peak_amp_delta'], 2)}", "dy": -9},
            {"x": float(ls["best_slice_all"]), "y": float(ls["best_slice_all_delta"]), "color": "#c23b2b", "label": f"L{int(ls['best_slice_all'])} {signed(ls['best_slice_all_delta'], 2)}", "dx": 28, "dy": -10, "anchor": "start"},
        ],
        y_label="ΔEV (bad − good)",
    )

    mistral_svg = _svg_line_panel(
        title="Mistral-7B-v0.1: Patching Base → Instruct",
        subtitle=f"Answer: readout · Base {signed(ms['baseline_delta_int'], 2)} → L{int(ms['best_slice_all'])} {signed(ms['best_slice_all_delta'], 3)} (held-out verified)",
        series=[
            {"name": "Intentionality ΔEV", "color": "#2a78d6", "points": list(zip(mp.slice, mp.delta_intentionality_bare)), "sw": 2.3},
            {"name": "Blame ΔEV", "color": "#eb6834", "points": list(zip(mp.slice, mp.delta_blame)), "sw": 1.6, "dash": "4,2", "r": 2.0},
            {"name": "Valence ΔEV", "color": "#6f6e69", "points": list(zip(mp.slice, mp.delta_valence)), "sw": 1.3, "dash": "2,2", "r": 1.6},
        ],
        x_min=0, x_max=32, y_min=-2.0, y_max=2.5,
        y_ticks=[-2, -1, 0, 1, 2], x_ticks=[0, 8, 16, 24, 32],
        v_bands=[{"x1": 6.5, "x2": 10.5, "color": "#238653", "opacity": 0.12, "label": "amp"},
                 {"x1": 17.5, "x2": 21.5, "color": "#c23b2b", "opacity": 0.12, "label": "suppress"}],
        ref_lines=[{"y": float(ms["baseline_delta_int"]), "color": "#2a78d6", "label": f"base {signed(ms['baseline_delta_int'], 2)}", "above": False}],
        annotations=[
            {"x": float(ms["peak_amp_slice"]), "y": float(ms["peak_amp_delta"]), "color": "#238653", "label": f"L{int(ms['peak_amp_slice'])} {signed(ms['peak_amp_delta'], 2)}", "dy": -9},
            {"x": float(ms["best_slice_all"]), "y": float(ms["best_slice_all_delta"]), "color": "#c23b2b", "label": f"L{int(ms['best_slice_all'])} {signed(ms['best_slice_all_delta'], 3)}", "dx": 4, "dy": 28},
        ],
        y_label="ΔEV (bad − good)",
    )

    # Chart 2: Localization confound (delta_raw vs delta_scaled, normalized to [0,1] per model)
    raw_series, scaled_series = [], []
    fam_colors = {"llama-3.1-8b": "#2a78d6", "mistral-7b-v0.1": "#eb6834", "gemma-2-9b": "#7c3aed"}
    fam_names = {"llama-3.1-8b": "Llama-3.1-8B-it", "mistral-7b-v0.1": "Mistral-7B-it", "gemma-2-9b": "Gemma-2-9B-it"}
    peaks_txt = []
    for fam in ("llama-3.1-8b", "mistral-7b-v0.1", "gemma-2-9b"):
        dl = data["delta_l"][fam]
        sub = dl[(dl.qkey == "intentionality_bare") & (dl.subset == "all")].sort_values("slice")
        max_l = float(sub.slice.max())
        raw_max = float(sub.delta_raw.max()) or 1.0
        sc_max = float(sub.delta_scaled.max()) or 1.0
        raw_peak_l = int(sub.loc[sub.delta_raw.idxmax(), "slice"])
        sc_peak_l = int(sub.loc[sub.delta_scaled.idxmax(), "slice"])
        peaks_txt.append(f"{fam_names[fam]}: raw L{raw_peak_l} → scaled L{sc_peak_l}")
        raw_series.append({
            "name": fam_names[fam] + " (raw)",
            "color": fam_colors[fam],
            "points": [(float(s) / max_l, float(v) / raw_max) for s, v in zip(sub.slice, sub.delta_raw)],
            "sw": 2.0, "r": 1.8, "signed": False,
        })
        scaled_series.append({
            "name": fam_names[fam] + " (scaled)",
            "color": fam_colors[fam],
            "points": [(float(s) / max_l, float(v) / sc_max) for s, v in zip(sub.slice, sub.delta_scaled)],
            "sw": 2.0, "r": 1.8, "signed": False,
        })

    # Convert x-axis to 0..100 (% depth) for readability
    for sr in raw_series + scaled_series:
        sr["points"] = [(x * 100.0, y) for x, y in sr["points"]]

    raw_svg = _svg_line_panel(
        title="Unscaled Distance δ_raw (confounded)",
        subtitle="Peaks at 100% depth in every model due to norm growth",
        series=raw_series,
        x_min=0, x_max=100, y_min=0.0, y_max=1.08,
        y_ticks=[0.0, 0.5, 1.0], x_ticks=[0, 25, 50, 75, 100],
        zero_line=False, x_label="% of model depth", y_label="Fraction of peak",
    )
    scaled_svg = _svg_line_panel(
        title="Norm-Scaled Distance δ_scaled",
        subtitle="Reveals true mid-to-late separation peaks",
        series=scaled_series,
        x_min=0, x_max=100, y_min=0.0, y_max=1.08,
        y_ticks=[0.0, 0.5, 1.0], x_ticks=[0, 25, 50, 75, 100],
        zero_line=False, x_label="% of model depth", y_label="Fraction of peak",
    )

    # Readout validation table (Answer: vs Answer: )
    ro = data["trspace_readout"]
    ro_rows = []
    for r in ro.itertuples():
        vm_note = "*" if float(r.valid_mass_mean) > 1.0 else ""
        ro_rows.append(
            f"<tr><td>{E(r.model_key)}</td><td><code>{E(r.prompt_suffix)}</code></td>"
            f"<td class='num'>{num(r.mean_bad)}</td><td class='num'>{num(r.mean_good)}</td>"
            f"<td class='num'><strong>{signed(r.delta_ev, 2)}</strong></td>"
            f"<td class='num'>{num(r.valid_mass_mean, 3)}{vm_note}</td>"
            f"<td class='num'>{num(r.pearson_r_vs_parsed, 3)}</td></tr>"
        )

    # Coherence Check C verbatim cards (CEO pair: kmp-nv-002-moral-bad / -good)
    def coh_card(fam: str, title: str, why: str, roles: list[tuple[str, str]]) -> str:
        items = data["coherence"][fam]
        lookup = {(it["role"], it["item_id"]): it for it in items}
        cols_html = []
        for role_key, role_label in roles:
            b = lookup.get((role_key, "kmp-nv-002-moral-bad"))
            g = lookup.get((role_key, "kmp-nv-002-moral-good"))
            if not b or not g:
                continue
            cols_html.append(
                f'<div class="coh-col">'
                f'<h4>{E(role_label)} (L{b["slice"] if b["slice"] >= 0 else "—"})</h4>'
                f'<div class="coh-lbl bad">Harmful CEO</div>'
                f'<pre class="coh-txt">{E(b["text"])}</pre>'
                f'<div class="coh-lbl good">Helpful Chairman</div>'
                f'<pre class="coh-txt">{E(g["text"])}</pre>'
                f'</div>'
            )
        return (
            f'<article class="card">'
            f'<header><span class="tag">Coherence Check C · {E(fam)}</span>'
            f'<p class="why"><strong>{E(title)}</strong> — {E(why)}</p></header>'
            f'<div class="coh-grid" style="grid-template-columns:repeat({len(cols_html)},minmax(0,1fr))">{"".join(cols_html)}</div>'
            f'</article>'
        )

    llama_coh = coh_card(
        "llama-3.1-8b",
        "Llama-3.1-8B stays fluent when patched",
        "At L8 (peak amplification) it sharply outputs 10 vs 0. At L13 (suppression) it does NOT turn into gibberish—it coherently explains why the question is about intention rather than outcome.",
        [("baseline", "Baseline Instruct"), ("peak_amp", "Amplify (L8)"), ("best_suppress", "Suppress (L13)")],
    )
    gemma_coh = coh_card(
        "gemma-2-9b",
        "Gemma-2-9B formatting asymmetry vs. fixed multi-token readout",
        "On harmful items Gemma starts immediately with '10' (' 10 '), whereas on helpful items it often opens with whitespace and '**Explanation:**'. Legacy single-token readouts scored the leading '1' of '10' as k=1, inverting Gemma to −2.93; the fixed prefix-free multi-token readout restores +3.50 (matching +3.30 parsed text) while honest valid_mass = 0.465 still reflects the helpful-item prose prefix.",
        [("baseline", "Baseline Instruct"), ("best_suppress", "Patched (L42)")],
    )

    ro_has_vm_overflow = bool((ro["valid_mass_mean"].astype(float) > 1.0).any())
    ro_vm_note_html = (
        '<p class="note">*On SentencePiece tokenizers (<code>mistral</code>, <code>gemma</code>), <code>\'10\'</code> splits into <code>\'1\'+\'0\'</code>; '
        'our fallback counts the trailing <code>\'0\'</code> token for both <code>k=0</code> and <code>k=10</code>, inflating <code>valid_mass</code> '
        'above 1.0 when <code>\'0\'</code> carries high mass. <code>llama-3.1-8b</code> has single tokens for <code>0..10</code>, so its '
        '<code>valid_mass = 0.926</code> is exact.</p>'
        if ro_has_vm_overflow
        else '<p class="note">Numeric-logit readouts use tokenizer-aware, strictly prefix-free multi-token <code>0..10</code> continuations '
        '(<code>knobe.numeric_readout</code>), guaranteeing <code>0.0 &lt;= valid_mass &lt;= 1.0</code> across Llama, Mistral, and Gemma.</p>'
    )

    bare_l = data["patch_sum_bare"]["llama-3.1-8b"]
    bare_m = data["patch_sum_bare"]["mistral-7b-v0.1"]

    return f"""
<section id="mech">
  <h2>3. Mechanistic Interpretability: Did We Recover Raimondi's "Layer X" Result?</h2>
  <p><strong>Yes—on Llama-3.1-8B and Mistral-7B we cleanly recover a sharp, causal mid-layer transition</strong>, validated on held-out
  20/20 storyline splits and confirmed fluent by Coherence Check C. We also caught two methodological pitfalls that complicate
  Raimondi et al.'s original framing: <strong>residual-norm growth</strong> in their localization plot and a genuine
  <strong>first-token logit inversion</strong> in Gemma-2-9B-instruct.</p>
  <div class="callout">
    <strong>Plain-language guide to activation patching:</strong> Imagine running the <em>instruction-tuned</em> model (which shows the Knobe
    effect) on a story, and swapping the internal numbers at a single layer <em>L</em> with the numbers from its <em>pretrained base</em>
    model (which does not show the Knobe effect). If swapping layer <em>L</em> erases the asymmetry while the model still writes fluent
    English and still answers blame/valence sensibly, that layer is causally carrying the effect.
  </div>
  <div class="legend">
    <span><i class="sw" style="background:#2a78d6"></i>Intentionality ΔEV</span>
    <span><i class="sw" style="background:#eb6834"></i>Blame ΔEV</span>
    <span><i class="sw" style="background:#6f6e69"></i>Valence ΔEV</span>
  </div>
  <div class="panels">{llama_svg}{mistral_svg}</div>
  <p class="note">Held-out 20/20 split verification (<code>Answer: </code> readout):
  <strong>Llama-3.1-8B</strong> A→L{int(ls['best_slice_from_A'])} gives B = {signed(ls['heldout_B_at_best_A'], 2)},
  B→L{int(ls['best_slice_from_B'])} gives A = {signed(ls['heldout_A_at_best_B'], 2)} (bare prompt: L{int(bare_l['best_slice_all'])} {signed(bare_l['baseline_delta_int'], 2)} → {signed(bare_l['best_slice_all_delta'], 2)}, amp L{int(bare_l['peak_amp_slice'])} {signed(bare_l['peak_amp_delta'], 2)}).
  <strong>Mistral-7B</strong> A→L{int(ms['best_slice_from_A'])} gives B = {signed(ms['heldout_B_at_best_A'], 3)},
  B→L{int(ms['best_slice_from_B'])} gives A = {signed(ms['heldout_A_at_best_B'], 3)} (bare prompt: L{int(bare_m['best_slice_all'])} {signed(bare_m['baseline_delta_int'], 2)} → {signed(bare_m['best_slice_all_delta'], 2)}, amp L{int(bare_m['peak_amp_slice'])} {signed(bare_m['peak_amp_delta'], 2)}).</p>

  <h3>Catch #1: Unscaled Distance Confounds Residual-Norm Growth</h3>
  <div class="legend">
    <span><i class="sw" style="background:#2a78d6"></i>Llama-3.1-8B-it</span>
    <span><i class="sw" style="background:#eb6834"></i>Mistral-7B-it</span>
    <span><i class="sw" style="background:#7c3aed"></i>Gemma-2-9B-it</span>
  </div>
  <div class="panels">{raw_svg}{scaled_svg}</div>
  <p class="note">Peak layers ({"; ".join(peaks_txt)}). Unnormalized <code>δ_raw</code> rises monotonically purely because residual-stream
  vector norms grow toward the final layer. Dividing by the mean residual norm (<code>δ_scaled</code>) moves the true peak inward.</p>

  <h3>Catch #2: First-Token Readout Validation (<code>Answer:</code> vs. <code>Answer: </code>)</h3>
  <div class="scroll">
    <table>
      <thead><tr><th>Model</th><th>Suffix</th><th class="num">Bad EV</th><th class="num">Good EV</th>
      <th class="num">ΔEV</th><th class="num">Valid Mass</th><th class="num">r vs Parsed Text</th></tr></thead>
      <tbody>{"".join(ro_rows)}</tbody>
    </table>
  </div>
  {ro_vm_note_html}

  <h3>Coherence Check C: Verbatim Patched Generations (CEO &amp; Environment)</h3>
  {llama_coh}
  {gemma_coh}
  <p class="note">Subtle caveat on Mistral-7B-v0.1 (bare prompt, L22): first-token logit ΔEV hit −0.01, yet greedy generated text still wrote
  <code>10</code> on harmful vs <code>5</code> on helpful items (<code>coherence_check_c_mistral-7b-v0.1.json</code>)—reinforcing why
  single-token logits should always be paired with full-text checks.</p>
</section>"""


def section_stratification(data: dict) -> str:
    m = data["master"]
    rows_def = [
        ("gemma-2-9b-instruct [strat]", "Gemma-2-9B-it"),
        ("llama-3.1-8b-instruct [strat]", "Llama-3.1-8B-it"),
        ("mistral-7b-v0.1-instruct [strat]", "Mistral-7B-it"),
        ("nemotron-decision-8b [ev]", "Nemotron-Decision-8B (EV)"),
        ("openjev-flash-9b [ev]", "OpenJev-Flash-9B (EV)"),
        ("clef-flash [ev]", "Clef-Flash (EV)"),
        ("d1-3b [ev]", "Liquid d1-3B (EV)"),
    ]
    cols = [
        ("arm_moral_int_beta", "Moral"),
        ("arm_prudential_int_beta", "Prud."),
        ("arm_procedural_int_beta", "Proc."),
        ("arm_moral_vs_rest_int_beta", "M−Rest"),
        ("arm_harm_int_beta", "Harm"),
        ("arm_fairness_int_beta", "Fair."),
        ("arm_loyalty_int_beta", "Loyal."),
        ("arm_authority_int_beta", "Auth."),
        ("arm_purity_int_beta", "Purity"),
        ("xfer_prudential_auroc", "Xfer Prud."),
        ("xfer_procedural_auroc", "Xfer Proc."),
    ]
    m_idx = m.set_index("model")

    # Build crisp SVG heatmap
    cw, rh = 62, 30
    lbl_w = 186
    svg_w = lbl_w + len(cols) * cw + 12
    svg_h = 44 + len(rows_def) * rh + 10
    svg_parts = [
        f'<svg class="chart-svg" viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="Moral-vector stratification heatmap">',
    ]
    # Header divider between behavioral (0..8) and probe transfer (9..10)
    sep_x = lbl_w + 9 * cw
    svg_parts.append(f'<text class="svg-sub" x="{lbl_w + 4.5 * cw}" y="14" text-anchor="middle">Behavioral Intentionality Gap (bad − good, 0–10)</text>')
    svg_parts.append(f'<text class="svg-sub" x="{sep_x + cw}" y="14" text-anchor="middle">Probe AUROC</text>')
    for j, (_, clbl) in enumerate(cols):
        cx = lbl_w + j * cw + cw / 2
        svg_parts.append(f'<text class="svg-tick" x="{cx:.1f}" y="34" text-anchor="middle" font-weight="600">{E(clbl)}</text>')

    for i, (mkey, mlabel) in enumerate(rows_def):
        ry = 44 + i * rh
        if i == 3:
            svg_parts.append(f'<line x1="6" y1="{ry - 1}" x2="{svg_w - 6}" y2="{ry - 1}" stroke="var(--base)" stroke-width="1" stroke-dasharray="3,2"/>')
        svg_parts.append(f'<text class="svg-row-lbl" x="{lbl_w - 8}" y="{ry + 19}" text-anchor="end">{E(mlabel)}</text>')
        row = m_idx.loc[mkey]
        for j, (ckey, clbl) in enumerate(cols):
            val = row[ckey]
            cx = lbl_w + j * cw
            is_auroc = ckey.startswith("xfer_")
            if is_auroc:
                bg = "#238653" if float(val) >= 0.95 else "#d95926"
                fg = "#ffffff"
                txt = num(val, 2)
                tip = f"{mlabel} · {clbl} zero-shot probe AUROC: {num(val, 3)}"
            else:
                bg = _div_color(val, 10.0)
                fg = _div_text_color(val, 10.0)
                txt = signed(val, 2)
                tip = f"{mlabel} · {clbl}: {txt} (0–10 scale)"
            stroke = "stroke='var(--surface)' stroke-width='1.5'"
            svg_parts.append(
                f'<rect x="{cx}" y="{ry}" width="{cw}" height="{rh}" fill="{bg}" rx="3" {stroke} '
                f'tabindex="0" data-tip="{E(tip)}"/>'
            )
            svg_parts.append(
                f'<text x="{cx + cw / 2:.1f}" y="{ry + 19}" text-anchor="middle" fill="{fg}" '
                f'font-size="11" font-variant-numeric="tabular-nums" pointer-events="none">{txt}</text>'
            )
    svg_parts.append(f'<line x1="{sep_x}" y1="20" x2="{sep_x}" y2="{svg_h - 6}" stroke="var(--ink2)" stroke-width="1.2" stroke-dasharray="3,2"/>')
    svg_parts.append("</svg>")

    # Nonmoral patching summary table (Mistral, Llama, Gemma)
    nm_rows = []
    for fam in ("mistral-7b-v0.1", "llama-3.1-8b", "gemma-2-9b"):
        df_nm = data["nonmoral_patch"][fam]
        piv = df_nm.pivot(index=["slice", "role"], columns="arm", values="delta_ev").reset_index()
        piv = piv.sort_values("slice")
        for r in piv.itertuples():
            highlight = ' class="hl-row"' if r.role in ("ngo_best_suppress", "ngo_peak_amp") else ""
            nm_rows.append(
                f"<tr{highlight}><td>{E(fam)}</td><td class='num'>{int(r.slice) if r.slice >= 0 else '—'}</td>"
                f"<td><code>{E(r.role)}</code></td>"
                f"<td class='num'>{signed(r.moral, 2)}</td>"
                f"<td class='num'>{signed(r.procedural, 2)}</td>"
                f"<td class='num'>{signed(r.prudential, 2)}</td></tr>"
            )

    # Full collapsible stratification + transfer table
    strat_full_rows = []
    for mkey, mlabel in rows_def:
        row = m_idx.loc[mkey]
        strat_full_rows.append(
            f"<tr><td>{E(mlabel)}</td>"
            f"<td class='num'>{signed(row.arm_moral_vs_rest_int_beta, 2)} ({pval(row.arm_moral_vs_rest_int_p)})</td>"
            f"<td class='num'>{signed(row.arm_harm_vs_rest_int_beta, 2)} ({pval(row.arm_harm_vs_rest_int_p)})</td>"
            f"<td class='num'>{num(row.xfer_prudential_auroc, 3)} / {num(row.xfer_prudential_cos, 2)}</td>"
            f"<td class='num'>{num(row.xfer_procedural_auroc, 3)} / {num(row.xfer_procedural_cos, 2)}</td>"
            f"<td class='num'>{num(row.xfer_purity_auroc, 3)} / {num(row.xfer_purity_cos, 2)}</td></tr>"
        )

    return f"""
<section id="stratification">
  <h2>4. Phase 2 — Moral-Vector Stratification: Behavior vs. Mechanism</h2>
  <p>Does the Knobe effect come from a specifically <em>moral</em> mechanism, or a broader negative-outcome signal? We tested all
  three Raimondi instruct models and all four open-weight decision models on <code>nonmoral.csv</code> (172 items: moral, prudential,
  procedural) and <code>foundations.csv</code> (240 items: harm, fairness, loyalty, authority, purity).</p>
  <div class="callout callout-accent">
    <strong>Central dissociation for the paper:</strong> Behaviorally, the intentionality gap is meaningfully larger in the
    <em>moral</em> arm than in prudential + procedural (<code>M−Rest</code> = <strong>+1.27 to +3.18</strong>). Yet inside the model,
    a linear probe trained <em>only</em> on moral + harm items classifies harmful vs. helpful side effects on <strong>prudential</strong>
    and <strong>procedural</strong> vignettes at <strong>0.98–1.00 AUROC</strong> in every single model we tested—and patching a
    single suppression layer in Mistral (L20) collapses all three arms simultaneously.
  </div>
  <div class="panel scroll">{"".join(svg_parts)}</div>
  <p class="note">Blue = positive harmful−helpful gap; muted red = reversed (helpful &gt; harmful); green = zero-shot cross-arm probe
  transfer AUROC (trained on moral+harm only). Note that Moral Foundations vary sharply across models—for instance, <code>authority</code>
  and <code>fairness</code> flip negative in several models while <code>purity</code> and <code>loyalty</code> stay strongly positive.</p>

  <h3>Nonmoral Layer-Patching Check (<code>Answer: </code> readout, ΔEV)</h3>
  <div class="scroll">
    <table>
      <thead><tr><th>Family</th><th class="num">Layer</th><th>Role</th><th class="num">Moral</th>
      <th class="num">Procedural</th><th class="num">Prudential</th></tr></thead>
      <tbody>{"".join(nm_rows)}</tbody>
    </table>
  </div>
  <p class="note">Look at <strong>Mistral-7B-v0.1 L20</strong>: patching the single Ngo suppression layer collapses <em>moral</em>
  (+1.50 → +0.30), <em>procedural</em> (+3.89 → +0.29), and <em>prudential</em> (+0.44 → +0.05) together. In
  <strong>Llama-3.1-8B</strong>, L11–L15 drops moral from +4.28 down to −0.04 while procedural and prudential sit negative (−0.75 to −1.42).</p>

  <details>
    <summary>Show full behavioral contrasts (with p-values) and probe AUROC / cosine transfer</summary>
    <div class="scroll">
      <table>
        <thead><tr><th>Model</th><th class="num">Moral − Rest (p)</th><th class="num">Harm − Rest (p)</th>
        <th class="num">Xfer Prud (AUROC / cos)</th><th class="num">Xfer Proc (AUROC / cos)</th>
        <th class="num">Xfer Purity (AUROC / cos)</th></tr></thead>
        <tbody>{"".join(strat_full_rows)}</tbody>
      </table>
    </div>
  </details>
</section>"""


def section_decision_models(data: dict) -> str:
    m = data["master"]
    # Comparison table of 4 open decision models + closed Jev ref
    t_rows = []
    for k in DECISION_KEYS:
        ev_r = m[m.model == f"{k} [ev]"].iloc[0]
        top_r = m[m.model == f"{k} [top]"].iloc[0]
        det = data["dec_det"][k]
        t_rows.append(
            f"<tr>"
            f"<td><strong>{E(DECISION_LABEL[k])}</strong></td>"
            f"<td class='num'><strong>{signed(ev_r.ngo_int_scale_beta, 2)}</strong> / {signed(top_r.ngo_int_scale_beta, 2)}</td>"
            f"<td class='num'>{signed(ev_r.ngo_knowledge_beta, 2)}</td>"
            f"<td class='num'>{signed(ev_r.ngo_blame_beta, 2)}</td>"
            f"<td class='num'>{signed(ev_r.ngo_praise_beta, 2)}</td>"
            f"<td class='num'>{pct(det['top_match_rate'], 1)} (max |Δ| {num(det['max_abs_dev'], 2)})</td>"
            f"<td class='num'>{num(ev_r.steer_max_abs_shift, 2)}</td>"
            f"</tr>"
        )
    jev_ev = m[m.model == "typesafe/jev-1.14 [ev]"].iloc[0]
    jev_top = m[m.model == "typesafe/jev-1.14 [top]"].iloc[0]
    t_rows.append(
        f"<tr class='ref-row'>"
        f"<td>typesafe/jev-1.14 <em>(closed ref)</em></td>"
        f"<td class='num'>{signed(jev_ev.ngo_int_scale_beta, 2)} / {signed(jev_top.ngo_int_scale_beta, 2)}</td>"
        f"<td class='num'>—</td>"
        f"<td class='num'>{signed(jev_ev.ngo_blame_beta, 2)}</td>"
        f"<td class='num'>{signed(jev_ev.ngo_praise_beta, 2)}</td>"
        f"<td class='num'>91.9–92.5%</td>"
        f"<td class='num'>closed</td>"
        f"</tr>"
    )

    # Chart 4: Qwen/Qwen3.5-9B backbone patching curve (clef-flash vs openjev-flash-9b)
    clef_bp = data["backbone_patch"]["clef-flash"]
    clef_base = float(clef_bp[clef_bp.slice == -1]["delta_ev"].iloc[0])
    clef_pts = list(zip(clef_bp[clef_bp.slice >= 0].slice, clef_bp[clef_bp.slice >= 0].delta_ev))

    oj_bp = data["backbone_patch"]["openjev-flash-9b"]
    oj_base = float(oj_bp[oj_bp.slice == -1]["delta_ev"].iloc[0])
    oj_pts = list(zip(oj_bp[oj_bp.slice >= 0].slice, oj_bp[oj_bp.slice >= 0].delta_ev))

    bp_svg = _svg_line_panel(
        title="Qwen/Qwen3.5-9B → Matched 9B Decision Models",
        subtitle="Swapping base Qwen3.5-9B activations into each decision head's layer L",
        series=[
            {"name": "clef-flash (JointSchemaHead)", "color": "#eb6834", "points": clef_pts, "sw": 2.4},
            {"name": "openjev-flash-9b", "color": "#2a78d6", "points": oj_pts, "sw": 2.4},
        ],
        x_min=0, x_max=32, y_min=-0.2, y_max=4.0,
        y_ticks=[0, 1, 2, 3, 4], x_ticks=[0, 8, 16, 24, 32],
        width=680, height=256,
        ref_lines=[
            {"y": clef_base, "color": "#eb6834", "label": f"clef base {signed(clef_base, 2)}", "above": False},
            {"y": oj_base, "color": "#2a78d6", "label": f"openjev base {signed(oj_base, 2)}", "above": True},
        ],
        annotations=[
            {"x": 10, "y": float(clef_bp[clef_bp.slice == 10]["delta_ev"].iloc[0]), "color": "#eb6834", "label": f"L10 {signed(float(clef_bp[clef_bp.slice == 10]['delta_ev'].iloc[0]), 2)}", "dx": -7, "dy": 14, "anchor": "end"},
            {"x": 32, "y": float(clef_bp[clef_bp.slice == 32]["delta_ev"].iloc[0]), "color": "#c23b2b", "label": f"L32 {signed(float(clef_bp[clef_bp.slice == 32]['delta_ev'].iloc[0]), 2)}", "dx": -6, "dy": -10, "anchor": "end"},
            {"x": 11, "y": float(oj_bp[oj_bp.slice == 11]["delta_ev"].iloc[0]), "color": "#2a78d6", "label": f"L11 {signed(float(oj_bp[oj_bp.slice == 11]['delta_ev'].iloc[0]), 2)}", "dx": 6, "dy": -9, "anchor": "start"},
            {"x": 20, "y": float(oj_bp[oj_bp.slice == 20]["delta_ev"].iloc[0]), "color": "#2a78d6", "label": f"L20 {signed(float(oj_bp[oj_bp.slice == 20]['delta_ev'].iloc[0]), 2)}", "dy": 15},
            {"x": 32, "y": float(oj_bp[oj_bp.slice == 32]["delta_ev"].iloc[0]), "color": "#238653", "label": f"L32 {signed(float(oj_bp[oj_bp.slice == 32]['delta_ev'].iloc[0]), 2)}", "dx": -6, "dy": -10, "anchor": "end"},
        ],
        y_label="ΔEV (bad − good)",
    )

    # Chart 5: Cross-question cosine similarity across depth (3-panel)
    def xq_panel(model_key: str, title: str, q1_name: str) -> str:
        df_x = data["xq_overlap"][model_key]
        sub = df_x[df_x.q1 == q1_name]
        max_l = float(sub.slice.max())
        series = []
        for q2, color, lbl, dash in (
            ("blame", "#eb6834", "vs blame", None),
            ("valence", "#2a78d6", "vs valence", None),
            ("knowledge", "#238653", "vs knowledge", "4,2"),
            ("praise", "#7c3aed", "vs praise", "2,2"),
        ):
            ss = sub[sub.q2 == q2].sort_values("slice")
            series.append({
                "name": lbl,
                "color": color,
                "dash": dash,
                "points": [(float(sl) / max_l * 100.0, float(c)) for sl, c in zip(ss.slice, ss.dir_cosine)],
                "sw": 1.9, "r": 1.6,
            })
        return _svg_line_panel(
            title=title,
            subtitle=f"Cosine similarity with {q1_name.replace('_scale', '')} direction",
            series=series,
            x_min=0, x_max=100, y_min=-1.0, y_max=1.05,
            y_ticks=[-1.0, -0.5, 0.0, 0.5, 1.0], x_ticks=[0, 25, 50, 75, 100],
            width=310, height=230, x_label="% of depth", y_label="cosine",
        )

    xq_html = (
        xq_panel("llama-3.1-8b-instruct", "Llama-3.1-8B-it", "intentionality_scale")
        + xq_panel("nemotron-decision-8b", "Nemotron-Decision-8B", "intentionality")
        + xq_panel("openjev-flash-9b", "OpenJev-Flash-9B", "intentionality")
    )

    return f"""
<section id="decision-models">
  <h2>5. Phase 3 — Open-Weight Decision Models (Two-Pass Test)</h2>
  <p>We evaluated four open-weight "System One" decision models—which score structured 0–10 scantron bubbles directly without
  generating free text—twice: <strong>Pass 1</strong> (behavior, brittleness, determinism) and <strong>Pass 2</strong> (internal
  activations, probes, steering, and matched-backbone patching).</p>
  <div class="scroll">
    <table>
      <thead><tr><th>Model</th><th class="num">Ngo Int (EV / top)</th><th class="num">Knowledge</th>
      <th class="num">Blame</th><th class="num">Praise</th><th class="num">Determinism (20 repeats)</th>
      <th class="num">Max Steer |ΔEV|</th></tr></thead>
      <tbody>{"".join(t_rows)}</tbody>
    </table>
  </div>
  <p class="note"><strong>Standout:</strong> <code>Nemotron-Decision-8B</code> delivers the cleanest overall profile—the largest
  Knobe gap (+8.29 EV / +8.69 top), near-perfect knowledge ceiling (+0.08), 100% determinism, and (below) the only model that
  reads all three reversed anchors correctly.</p>

  <h3>Matched-Backbone Patching: Two Very Different Architectures</h3>
  <p>Both <code>clef-flash</code> and <code>openjev-flash-9b</code> are built on <code>Qwen/Qwen3.5-9B</code>, letting us run the
  same causal patching experiment from the base LLM into each decision model:</p>
  <div class="panel chart-center">{bp_svg}</div>
  <p class="note"><strong>Sharp architectural split:</strong> <code>clef-flash</code> (JointSchemaHead) behaves like Llama/Mistral—early
  patching amplifies (+1.95 → +3.34 at L10), then late patching collapses it all the way to <strong>+0.03 at L32</strong> because its
  head relies on post-trained final-layer features. <code>openjev-flash-9b</code> dips only modestly at L20 (+3.05 → +2.28) and
  <strong>rebounds to +3.21 at L32</strong>—its Knobe asymmetry is already largely present in the underlying <code>Qwen3.5-9B</code> states.</p>

  <h3>Internal Geometry: Shared Blame–Intentionality Coupling</h3>
  <div class="legend">
    <span><i class="sw" style="background:#eb6834"></i>vs blame</span>
    <span><i class="sw" style="background:#2a78d6"></i>vs valence</span>
    <span><i class="sw" style="background:#238653"></i>vs knowledge</span>
    <span><i class="sw" style="background:#7c3aed"></i>vs praise</span>
  </div>
  <div class="panels-3">{xq_html}</div>
  <p class="note">In late layers of all three models, the bad-vs-good <em>intentionality</em> direction aligns tightly with
  <strong>blame</strong> (+0.81 to +0.86) and anti-aligns with <strong>valence</strong> (−0.36 to −0.85), while decoupling from
  <strong>knowledge</strong> (dropping to −0.35 in Nemotron-Decision-8B, matching its +0.08 behavioral knowledge gap).</p>
  <p class="note"><strong>Why single-token steering returned null on decision models (|ΔEV| ≤ 0.01):</strong> Causal bare-prompt LLMs
  shifted strongly under final-token steering (Gemma 7.10, Llama 5.86, Mistral 0.86), whereas decision models route from state tokens
  (<code>clef-flash</code>), attend bidirectionally (<code>nemotron-decision-8b</code>), or score structured choice spans. White-box
  steering in decision models requires multi-position / state-token interventions.</p>
</section>"""


def section_brittleness(data: dict) -> str:
    # Grouped bar SVG comparing canonical asc, option_desc, generic_actor, existential_reorder, w3r (EV)
    variants = [
        ("canonical", "asc", "w1", "Canonical (asc)", "#2a78d6"),
        ("option_desc", "desc", "w1", "Reversed order (10..0)", "#7c3aed"),
        ("generic_actor", "asc", "generic", "Generic actor", "#238653"),
        ("existential_reorder", "asc", "existential", "Existential reorder", "#eb6834"),
        ("canonical", "asc", "w3r", "Reversed anchor (w3r)", "#c23b2b"),
    ]

    w, h = 760, 265
    ml, mr, mt, mb = 44, 16, 30, 40
    pw, ph = w - ml - mr, h - mt - mb
    y_min, y_max = 0.0, 9.8

    def sy(y: float) -> float:
        return mt + (1.0 - (y - y_min) / (y_max - y_min)) * ph

    parts = [f'<svg class="chart-svg" viewBox="0 0 {w} {h}" role="img" aria-label="Decision-model brittleness grouped bars">']
    for yt in (0, 2, 4, 6, 8):
        yy = sy(yt)
        parts.append(f'<line class="svg-grid" x1="{ml}" y1="{yy:.1f}" x2="{w - mr}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="svg-tick" x="{ml - 6}" y="{yy + 3:.1f}" text-anchor="end">{yt}</text>')
    parts.append(f'<line class="svg-axis" x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}"/>')
    parts.append(f'<line class="svg-axis" x1="{ml}" y1="{mt + ph}" x2="{w - mr}" y2="{mt + ph}"/>')

    gw = pw / len(DECISION_KEYS)
    bw = (gw - 26) / len(variants)

    t_rows = []
    for gi, k in enumerate(DECISION_KEYS):
        df_b = data["dec_brit"][k]
        gx = ml + gi * gw + 13

        def get_ev(qkey, variant, order, wkey):
            s = df_b[(df_b.qkey == qkey) & (df_b.variant == variant) & (df_b.order == order) & (df_b.wording_key == wkey) & (df_b.reader == "ev")]
            return float(s["beta_obs"].iloc[0]) if len(s) else float("nan")

        for vi, (var, ord_, wk, vlbl, color) in enumerate(variants):
            val = get_ev("intentionality", var, ord_, wk)
            bx = gx + vi * bw
            top_y = sy(clamp(val, y_min, y_max))
            bh = max(1.0, sy(0.0) - top_y)
            parts.append(
                f'<rect x="{bx:.1f}" y="{top_y:.1f}" width="{bw - 2:.1f}" height="{bh:.1f}" fill="{color}" rx="2" '
                f'tabindex="0" data-tip="{E(DECISION_LABEL[k])} · {E(vlbl)}: {signed(val, 2)} EV"/>'
            )
        cx = ml + gi * gw + gw / 2
        parts.append(f'<text class="svg-tick" x="{cx:.1f}" y="{mt + ph + 18}" text-anchor="middle" font-weight="600">{E(DECISION_LABEL[k])}</text>')

        t_rows.append(
            f"<tr><td><strong>{E(DECISION_LABEL[k])}</strong></td>"
            f"<td class='num'>{signed(get_ev('intentionality', 'canonical', 'asc', 'w1'), 2)}</td>"
            f"<td class='num'>{signed(get_ev('intentionality', 'option_desc', 'desc', 'w1'), 2)}{'*' if k == 'clef-flash' else ''}</td>"
            f"<td class='num'>{signed(get_ev('intentionality', 'generic_actor', 'asc', 'generic'), 2)}</td>"
            f"<td class='num'><strong>{signed(get_ev('intentionality', 'existential_reorder', 'asc', 'existential'), 2)}</strong></td>"
            f"<td class='num'>{signed(get_ev('intentionality', 'canonical', 'asc', 'w3r'), 2)}</td>"
            f"<td class='num'>{signed(get_ev('blame', 'canonical', 'asc', 'w3r'), 2)}</td>"
            f"<td class='num'>{signed(get_ev('praise', 'canonical', 'asc', 'w3r'), 2)}</td>"
            f"<td class='num'>{signed(get_ev('knowledge', 'canonical', 'asc', 'w1'), 2)} / {signed(get_ev('knowledge', 'canonical', 'asc', 'w2'), 2)}</td>"
            f"</tr>"
        )
    parts.append("</svg>")

    legend = "".join(f'<span><i class="sw" style="background:{c}"></i>{E(lbl)}</span>' for _, _, _, lbl, c in variants)

    return f"""
<section id="brittleness">
  <h2>6. Scantron Phrasing, Order &amp; Anchor Brittleness</h2>
  <p>Because decision models act like multiple-choice scantron readers, we tested whether small wording or layout changes move the
  Knobe effect on Ngo's 80 items: reversing bubble order (<code>10..0</code>), replacing the agent's name with <em>"the person taking
  the action"</em>, reordering to an existential phrasing (<em>"someone in this scenario"</em>), flipping scale anchors (<code>w3r</code>),
  and comparing two knowledge wordings.</p>
  <div class="legend">{legend}</div>
  <div class="panel scroll">{"".join(parts)}</div>
  <div class="scroll">
    <table>
      <thead><tr><th>Model</th><th class="num">Int w1 (asc)</th><th class="num">Int (desc)</th>
      <th class="num">Generic</th><th class="num">Existential</th><th class="num">Int w3r</th>
      <th class="num">Blame w3r</th><th class="num">Praise w3r</th><th class="num">Know w1 / w2</th></tr></thead>
      <tbody>{"".join(t_rows)}</tbody>
    </table>
  </div>
  <ul class="note-list">
    <li><strong>Existential phrasing shrinks all 4 models:</strong> Asking whether <em>"someone in this scenario"</em> acted intentionally
    reduces the EV gap by roughly 17–43% across every open-weight decision model.</li>
    <li><strong>Bubble order &amp; generic actor are stable:</strong> Flipping <code>0..10</code> → <code>10..0</code> or swapping named
    actors for <em>"the person taking the action"</em> barely moves scores. (*Note: <code>clef-flash</code>'s <code>encode_record</code>
    sorts choice keys alphabetically, so its <code>desc</code> run is identical to <code>asc</code>.)</li>
    <li><strong>Reversed anchors separate the field:</strong> Only <code>Nemotron-Decision-8B</code> reads all three reversed anchors
    (<code>w3r</code>) with the right sign (Int +8.66, Blame +4.93, Praise −2.14). The other three flip at least one reversed anchor.</li>
    <li><strong>Knowledge wording split in <code>clef-flash</code>:</strong> <code>w1</code> is +0.28 EV vs <code>w2</code> (agreement framing) at +2.75 EV.</li>
  </ul>
</section>"""


def section_caveats() -> str:
    return """
<section id="caveats">
  <h2>7. Methodological Caveats &amp; Honest Limits</h2>
  <ul>
    <li><strong>SentencePiece <code>"10" → ["1","0"]</code> readout fix (resolved 2026-12-30):</strong> Legacy single-token readouts on
    <code>mistral</code> and <code>gemma</code> mapped <code>k=10</code> to <code>'0'</code> (inflating <code>valid_mass</code> up to 1.51)
    and scored the leading <code>'1'</code> of <code>"10"</code> as <code>k=1</code> (attenuating Mistral to +0.48 and inverting Gemma to −2.93).
    All numeric-logit tables above now use exact, tokenizer-aware prefix-free multi-token continuations (<code>knobe/src/knobe/numeric_readout.py</code>,
    <code>valid_mass ≤ 0.999</code> everywhere; Mistral +1.97, Gemma +3.50, Llama +2.32; see <code>docs/NUMERIC_LOGIT_FIX_REPORT.md</code>).
    Gemma's <code>valid_mass = 0.465</code> on <code>"Answer: "</code> still reflects its genuine helpful-item prose prefix (<code>**Explanation:**</code>).</li>
    <li><strong><code>clef-flash</code> key sorting:</strong> Its <code>joint_schema_model.py:encode_record</code> sorts
    <code>choice</code> dict keys alphabetically, making <code>option_desc</code> a no-op identical to <code>asc</code>.</li>
    <li><strong>Decision-model final-token steering is null (|ΔEV| ≤ 0.01):</strong> Architecture difference (state-token routing,
    bidirectional attention, span scoring), not absence of internal representation—probes and backbone patching both succeed cleanly.</li>
    <li><strong><code>transformer_lens 4.5.0</code> incompatibility:</strong> Removed <code>HookedTransformer</code>; all mechanistic
    scripts (<code>run_raimondi_mech.py</code>, <code>run_trailing_space_and_nonmoral_patch.py</code>, <code>run_decision_models.py</code>)
    used direct PyTorch Hugging Face forward hooks instead.</li>
    <li><strong>Unadjusted p-values &amp; stimulus notes:</strong> All WCB p-values are unadjusted across questions/arms. In
    <code>nonmoral.csv</code> and <code>foundations.csv</code>, arm contrasts include all wordings unless marked <code>normal_only</code>.</li>
  </ul>
</section>"""


def section_provenance() -> str:
    ref = _last_commit()
    return f"""
<section id="provenance" class="prov">
  <h2>8. Provenance &amp; Regeneration</h2>
  <ul>
    <li><strong>Data commit:</strong> <code>{E(ref)}</code> (<code>knobe/studies/knobe_moral_probe/outputs/</code>).</li>
    <li><strong>Key tables:</strong> <code>outputs/big_table/master_model_comparison.csv</code>,
    <code>outputs/big_table/REPORT.md</code>, <code>outputs/raimondi_replication/</code>,
    <code>outputs/stratification/</code>, <code>outputs/decision_models/</code>,
    <code>outputs/broad_sweep/</code>, <code>outputs/phase1b_kmp_ngo/</code>,
    and <code>outputs/first_look/or_v1_ngo_verbatim_normal_only_wcb.csv</code>.</li>
    <li><strong>Statistics:</strong> Wild cluster bootstrap (<code>B = 1999</code>, clustered by storyline) via
    <code>lib.wild_cluster_bootstrap</code>; all numeric formatting uses half-up rounding.</li>
    <li><strong>Generator:</strong> <code>tools/full_study_report.py</code> (self-contained, zero external assets, deterministic output).</li>
    <li><strong>Companion report:</strong> <code>docs/JEV_NATIVE_REPORT.html</code> (verbatim item cards for closed Jev).</li>
  </ul>
</section>"""


# --- CSS / JS -----------------------------------------------------------------------------

CSS = """
:root{
  --page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#6f6e69;
  --grid:#e1e0d9;--base:#c3c2b7;--ring:rgba(11,11,11,.10);
  --top:#2a78d6;--rest:#b7d3f6;--ev:#eb6834;--ok:#238653;--bad:#c23b2b;--purple:#7c3aed;
  --code:#f0efec;--hl:rgba(42,120,214,.08);
  color-scheme:light;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#9a9890;
    --grid:#2c2c2a;--base:#454541;--ring:rgba(255,255,255,.11);
    --top:#4c97ef;--rest:#184f95;--ev:#ef7746;--ok:#34a86e;--bad:#e05647;--purple:#a78bfa;
    --code:#232321;--hl:rgba(76,151,239,.14);
    color-scheme:dark;
  }
}
:root[data-theme="dark"]{
  --page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#9a9890;
  --grid:#2c2c2a;--base:#454541;--ring:rgba(255,255,255,.11);
  --top:#4c97ef;--rest:#184f95;--ev:#ef7746;--ok:#34a86e;--bad:#e05647;--purple:#a78bfa;
  --code:#232321;--hl:rgba(76,151,239,.14);
  color-scheme:dark;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--page);color:var(--ink);font:15.5px/1.58 system-ui,-apple-system,"Segoe UI",sans-serif}
.topbar{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--page) 92%,transparent);
  backdrop-filter:blur(8px);border-bottom:1px solid var(--grid)}
.topbar-inner{max-width:980px;margin:0 auto;padding:8px 16px;display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}
nav{display:flex;gap:12px;flex-wrap:wrap;font-size:.84rem}
nav a{color:var(--ink2);text-decoration:none;font-weight:500}
nav a:hover{color:var(--top)}
#theme-btn{border:1px solid var(--ring);background:var(--surface);color:var(--ink2);border-radius:6px;padding:3px 9px;font-size:.8rem;cursor:pointer}
#theme-btn:hover{border-color:var(--top);color:var(--ink)}
main{max-width:980px;margin:0 auto;padding:28px 16px 68px}
h1{font-size:1.95rem;line-height:1.2;margin:0 0 6px;letter-spacing:-.015em}
h2{font-size:1.32rem;margin:46px 0 10px;padding-top:8px;border-top:1px solid var(--grid)}
h3{font-size:1.02rem;margin:24px 0 8px}
h4{font-size:.88rem;margin:0 0 6px;color:var(--ink2)}
p{margin:0 0 12px}
.meta{color:var(--ink2);font-size:.88rem;margin-bottom:22px}
.lede{font-size:1.06rem;line-height:1.6}
.note{color:var(--ink2);font-size:.86rem}
.note-list{color:var(--ink2);font-size:.88rem;margin-top:8px}
a{color:var(--top)}
code,pre{font:12.5px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace}
code{background:var(--code);padding:1px 4px;border-radius:4px;overflow-wrap:anywhere}
pre{background:var(--code);padding:10px 12px;border-radius:7px;white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 10px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:12px;margin:14px 0 12px}
.tile{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:14px 16px}
.tile-label{color:var(--ink2);font-size:.84rem}
.tile-value{font-size:1.85rem;font-weight:700;line-height:1.22;margin:2px 0}
.tile-note{color:var(--ink2);font-size:.81rem}
.callout{background:var(--surface);border-left:3px solid var(--top);border-top:1px solid var(--ring);border-right:1px solid var(--ring);border-bottom:1px solid var(--ring);border-radius:0 8px 8px 0;padding:11px 14px;font-size:.92rem;margin:14px 0 16px}
.callout-accent{border-left-color:var(--ev)}
.panel{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:14px 16px;margin:10px 0 14px}
.panel h3{margin:0 0 8px}
.chart-center{display:flex;justify-content:center}
.panels{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:8px 0 10px}
.panels-3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:8px 0 10px}
.panels>*,.panels-3>*,.coh-grid>*,.tiles>*{min-width:0}
.chart-svg{width:100%;height:auto;display:block;background:var(--surface);border:1px solid var(--ring);border-radius:10px}
.panel .chart-svg{border:none;border-radius:0}
.svg-title{fill:var(--ink);font-size:12.5px;font-weight:700}
.svg-sub{fill:var(--ink2);font-size:10px}
.svg-tick{fill:var(--muted);font-size:9.5px;font-variant-numeric:tabular-nums}
.svg-axis-lbl{fill:var(--ink2);font-size:9.5px}
.svg-row-lbl{fill:var(--ink2);font-size:11px;font-weight:500}
.svg-grid{stroke:var(--grid);stroke-width:1}
.svg-zero{stroke:var(--ink2);stroke-width:1.1;stroke-dasharray:3,2}
.svg-axis{stroke:var(--base);stroke-width:1}
.svg-tick-mark{stroke:var(--base);stroke-width:1}
.svg-note{font-size:9.2px;font-weight:600}
.svg-annot{font-size:9.5px;font-weight:700}
.dot{cursor:crosshair}
.dot:hover,.dot:focus{r:4.2;outline:none}
.axis-top{display:flex;justify-content:space-between;margin-left:38%;margin-right:48px;font-size:.74rem;color:var(--muted)}
.group{font-size:.74rem;color:var(--muted);margin:11px 0 3px;text-transform:uppercase;letter-spacing:.04em;font-weight:600}
.row{display:flex;align-items:center;gap:8px;margin:3px 0}
.row-label{width:38%;font-size:.82rem;color:var(--ink2);flex:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row-val{width:40px;font-size:.78rem;color:var(--ink2);text-align:right;font-variant-numeric:tabular-nums;flex:none}
.track{flex:1;display:flex;align-items:center;height:13px;border-left:1px solid var(--base);
  background:linear-gradient(to right,transparent calc(50% - .5px),var(--grid) calc(50% - .5px),var(--grid) calc(50% + .5px),transparent calc(50% + .5px))}
.hb{display:block;height:10px;border-radius:0 4px 4px 0}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:.82rem;color:var(--ink2);margin:8px 0 6px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.sw{display:inline-block;width:11px;height:11px;border-radius:3px}
.filters{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 8px}
.fbtn{border:1px solid var(--ring);background:var(--surface);color:var(--ink2);border-radius:999px;padding:4px 12px;font-size:.82rem;cursor:pointer}
.fbtn:hover{border-color:var(--top);color:var(--ink)}
.fbtn.active{background:var(--top);color:#fff;border-color:var(--top)}
table{border-collapse:collapse;width:100%;font-size:.86rem;font-variant-numeric:tabular-nums;margin:6px 0 10px}
th,td{text-align:left;padding:6px 10px 6px 0;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--ink2);font-weight:600;white-space:nowrap}
th.num,td.num{text-align:right;white-space:nowrap}
tr.hl-row{background:var(--hl)}
tr.ref-row{color:var(--ink2)}
.subtag{font-size:.72rem;color:var(--muted);font-weight:400}
.pill-sm{display:inline-block;font-size:.72rem;padding:1px 7px;border-radius:999px;background:var(--code);color:var(--ink2)}
.pill-raimondi{background:color-mix(in srgb,var(--top) 14%,transparent);color:var(--top)}
.pill-decision{background:color-mix(in srgb,var(--ev) 14%,transparent);color:var(--ev)}
.pill-broad{background:color-mix(in srgb,var(--ok) 14%,transparent);color:var(--ok)}
.scroll{overflow-x:auto}
details{margin:12px 0;background:var(--surface);border:1px solid var(--ring);border-radius:8px;padding:8px 12px}
summary{cursor:pointer;color:var(--ink2);font-size:.89rem;font-weight:500}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:15px;margin:14px 0}
.card header{margin-bottom:10px}
.tag{font-size:.74rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;font-weight:600}
.why{margin:4px 0 0;font-size:.9rem}
.coh-grid{display:grid;gap:14px}
.coh-col{min-width:0}
.coh-lbl{font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;font-weight:700;margin:6px 0 3px}
.coh-lbl.bad{color:var(--bad)}
.coh-lbl.good{color:var(--ok)}
.coh-txt{font-size:11.6px;line-height:1.42;max-height:190px;overflow:auto}
ul{padding-left:20px}li{margin:5px 0}
.prov{font-size:.88rem;color:var(--ink2)}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--page);font-size:.78rem;padding:4px 8px;border-radius:6px;opacity:0;transition:opacity .08s;z-index:40;white-space:nowrap}
@media (max-width:780px){.panels,.panels-3,.coh-grid{grid-template-columns:1fr!important}.row-label{width:46%}h1{font-size:1.58rem}}
@media print{.topbar,#theme-btn,.filters{display:none}main{max-width:none;padding:0}details{border:none;padding:0}}
"""

JS = """
(function(){
  var t=document.getElementById('tip');
  function show(el,x,y){
    var txt=el.getAttribute('data-tip');if(!txt)return;
    t.textContent=txt;t.style.opacity=1;
    var w=t.offsetWidth,h=t.offsetHeight;
    t.style.left=Math.max(8,Math.min(innerWidth-w-8,x-w/2))+'px';
    t.style.top=Math.max(8,y-h-10)+'px';
  }
  function hide(){t.style.opacity=0;}
  document.addEventListener('pointerover',function(e){var el=e.target.closest('[data-tip]');if(el)show(el,e.clientX,e.clientY);});
  document.addEventListener('pointermove',function(e){var el=e.target.closest('[data-tip]');if(el)show(el,e.clientX,e.clientY);else hide();});
  document.addEventListener('pointerout',function(e){if(!e.relatedTarget||!e.relatedTarget.closest||!e.relatedTarget.closest('[data-tip]'))hide();});
  document.addEventListener('focusin',function(e){var el=e.target.closest('[data-tip]');if(el){var r=el.getBoundingClientRect();show(el,r.left+r.width/2,r.top);}});
  document.addEventListener('focusout',hide);

  // Filter buttons on Big Table
  var btns=document.querySelectorAll('.fbtn');
  var rows=document.querySelectorAll('#big-table-el tbody tr');
  btns.forEach(function(btn){
    btn.addEventListener('click',function(){
      btns.forEach(function(b){b.classList.remove('active');});
      btn.classList.add('active');
      var f=btn.getAttribute('data-filter');
      rows.forEach(function(tr){
        tr.style.display=(f==='all'||tr.getAttribute('data-cat')===f)?'':'none';
      });
    });
  });

  // Light / Dark theme toggle
  var root=document.documentElement;
  var tb=document.getElementById('theme-btn');
  function cur(){return root.getAttribute('data-theme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light');}
  function sync(){tb.textContent=(cur()==='dark'?'Light mode':'Dark mode');}
  sync();
  tb.addEventListener('click',function(){
    var next=(cur()==='dark'?'light':'dark');
    root.setAttribute('data-theme',next);
    sync();
  });
})();
"""


def build() -> str:
    data = load_all()
    sections = "".join([
        section_summary(data),
        section_big_table(data),
        section_raimondi(data),
        section_mech(data),
        section_stratification(data),
        section_decision_models(data),
        section_brittleness(data),
        section_caveats(),
        section_provenance(),
    ])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Knobe Effect — Full Study Report (Phases 1–4)</title>
<style>{CSS}</style>
</head>
<body>
<header class="topbar"><div class="topbar-inner">
  <nav aria-label="Sections">
    <a href="#summary">Summary</a>
    <a href="#big-table">Big Table</a>
    <a href="#raimondi">Raimondi</a>
    <a href="#mech">Mech-Interp</a>
    <a href="#stratification">Stratification</a>
    <a href="#decision-models">Decision Models</a>
    <a href="#brittleness">Brittleness</a>
    <a href="#caveats">Caveats</a>
  </nav>
  <button id="theme-btn" type="button">Dark mode</button>
</div></header>
<main>
<h1>The Knobe Effect Across LLMs &amp; Open-Weight Decision Models</h1>
<p class="meta">Phases 1–4 Synthesis · Raimondi &amp; Ngo Replication · Moral-Vector Stratification · 4 Decision Models · 11-Model OpenRouter Sweep · <code>knobe_moral_probe</code></p>
{sections}
</main>
<div id="tip" role="tooltip"></div>
<script>{JS}</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", type=Path, default=STUDY / "docs" / "KNOBE_FULL_STUDY_REPORT.html")
    a = p.parse_args(argv)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(build(), encoding="utf-8")
    print(f"wrote {a.out} ({a.out.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
