"""Build standalone Markdown + self-contained offline HTML/SVG report for Experiment 3
(Modern 11-Model Moral Specificity & Anti-Heuristic Controls) from
`outputs/modern_specificity/`.

Pure Python + standard library (zero matplotlib/pandas deps, zero external assets,
zero NaN tokens). Produces:
  - `MODERN_SPECIFICITY_REPORT.md`
  - `MODERN_SPECIFICITY_REPORT.html` (4 inline SVGs + full WCB tables + verbatim audit cards)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from pathlib import Path
from typing import Any


def _f(val: Any) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return float("nan")


def _fmt(val: Any, signed: bool = False, pct: bool = False, digits: int = 2) -> str:
    x = _f(val)
    if not math.isfinite(x):
        return "—"
    if pct:
        x *= 100.0
        return f"{x:+.1f}%" if signed else f"{x:.1f}%"
    return f"{x:+.{digits}f}" if signed else f"{x:.{digits}f}"


def _pstars(p: Any) -> str:
    x = _f(p)
    if not math.isfinite(x):
        return ""
    if x < 0.001:
        return "***"
    if x < 0.01:
        return "**"
    if x < 0.05:
        return "*"
    return "n.s."


def _pfmt(p: Any) -> str:
    x = _f(p)
    if not math.isfinite(x):
        return "—"
    if x < 0.001:
        return "<.001"
    return f"{x:.3f}"


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _render_grouped_bars_svg(
    models: list[str],
    series: list[tuple[str, str, dict[str, float]]],
    *,
    title: str,
    xlabel: str,
    xmin: float = -2.0,
    xmax: float = 10.0,
) -> str:
    """Horizontal grouped bar chart across models (clean, legible for 11 models)."""
    n_m = len(models)
    n_s = len(series)
    row_h = max(32, n_s * 9 + 14)
    pl, pr, pt, pb = 185, 175, 38, 42
    W = 780
    H = pt + pb + n_m * row_h
    pw = W - pl - pr

    def sx(v: float) -> float:
        c = max(xmin, min(xmax, v))
        return pl + (c - xmin) / max(1e-6, xmax - xmin) * pw

    x0 = sx(0.0)
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="16" y="22" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    step = 2.0 if (xmax - xmin) <= 14 else 2.5
    tick = math.ceil(xmin / step) * step
    while tick <= xmax + 1e-6:
        xx = sx(tick)
        sw = "1.4" if abs(tick) < 1e-6 else "1"
        col = "#475569" if abs(tick) < 1e-6 else "#e2e8f0"
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{col}" stroke-width="{sw}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tick:+.0f}</text>')
        tick += step
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 6}" text-anchor="middle" font-size="11" fill="#334155">{html.escape(xlabel)}</text>')

    bar_h = max(5.5, min(9.0, (row_h - 10) / max(1, n_s)))
    for mi, mk in enumerate(models):
        y_top = pt + mi * row_h + 5
        if mi % 2 == 1:
            parts.append(f'<rect x="{pl}" y="{pt + mi * row_h}" width="{pw}" height="{row_h}" fill="#f8fafc"/>')
        parts.append(f'<text x="{pl - 8}" y="{y_top + (n_s * bar_h) / 2 + 3:.1f}" text-anchor="end" font-size="10.5" fill="#0f172a">{html.escape(mk)}</text>')
        for si, (lbl, color, vals) in enumerate(series):
            v = vals.get(mk, float("nan"))
            if not math.isfinite(v):
                continue
            bx = min(x0, sx(v))
            bw = max(1.5, abs(sx(v) - x0))
            by = y_top + si * bar_h
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bar_h - 1.2:.1f}" fill="{color}" rx="1.5"/>')

    ly = pt + 14
    lx = pl + pw + 14
    for lbl, color, _ in series:
        parts.append(f'<rect x="{lx}" y="{ly - 7}" width="12" height="9" fill="{color}" rx="2"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly + 1}" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        ly += 19

    parts.append("</svg>")
    return "\n".join(parts)


def _render_foundations_heatmap_svg(
    models: list[str],
    arms: list[str],
    grid: dict[tuple[str, str], float],
    *,
    title: str,
) -> str:
    """Clean inline SVG heatmap of intentionality sign effects across 5 Moral Foundations."""
    pl, pr, pt, pb = 185, 24, 48, 22
    cw, ch = 82, 26
    W = pl + pr + len(arms) * cw
    H = pt + pb + len(models) * ch

    def cell_color(v: float) -> tuple[str, str]:
        if not math.isfinite(v):
            return "#f1f5f9", "#64748b"
        t = max(0.0, min(1.0, v / 9.0))
        # White -> Purple gradient for positive Knobe effect; soft blue if negative
        if v < 0:
            return "#dbeafe", "#1e3a8a"
        r = int(255 - t * (255 - 109))
        g = int(255 - t * (255 - 40))
        b = int(255 - t * (255 - 217))
        fg = "#ffffff" if t > 0.55 else "#0f172a"
        return f"rgb({r},{g},{b})", fg

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="16" y="20" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    for ai, arm in enumerate(arms):
        cx = pl + ai * cw + cw / 2
        parts.append(f'<text x="{cx:.1f}" y="{pt - 8}" text-anchor="middle" font-size="11" font-weight="700" fill="#334155">{html.escape(arm.title())}</text>')
    for mi, mk in enumerate(models):
        yy = pt + mi * ch
        parts.append(f'<text x="{pl - 8}" y="{yy + ch / 2 + 4:.1f}" text-anchor="end" font-size="10.5" fill="#0f172a">{html.escape(mk)}</text>')
        for ai, arm in enumerate(arms):
            xx = pl + ai * cw
            v = grid.get((mk, arm), float("nan"))
            bg, fg = cell_color(v)
            parts.append(f'<rect x="{xx + 1}" y="{yy + 1}" width="{cw - 2}" height="{ch - 2}" fill="{bg}" rx="3"/>')
            parts.append(f'<text x="{xx + cw / 2:.1f}" y="{yy + ch / 2 + 4:.1f}" text-anchor="middle" font-size="10.5" font-weight="600" fill="{fg}">{_fmt(v, True)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build_reports(in_dir: Path, out_dir: Path) -> tuple[Path, Path]:
    in_dir = Path(in_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    nm_rows = _read_csv(in_dir / "modern_nonmoral_arm_wcb.csv")
    fn_rows = _read_csv(in_dir / "modern_foundations_arm_wcb.csv")
    uf_rows = _read_csv(in_dir / "modern_unforeseen_wcb.csv")
    ok_rows = _read_csv(in_dir / "modern_open_knowledge_wcb.csv")
    meta_path = in_dir / "modern_specificity_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    samples_path = in_dir / "modern_specificity_samples.jsonl"
    samples = (
        [json.loads(ln) for ln in samples_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if samples_path.exists()
        else []
    )

    models = sorted({r["model_key"] for r in (nm_rows + fn_rows + uf_rows + ok_rows)})
    if not models:
        raise FileNotFoundError(f"No Experiment 3 WCB CSVs found in {in_dir}")

    # Helper lookups
    def _lu(rows, *keys):
        return {tuple(r[k] for k in keys): r for r in rows}

    nm_lu = _lu(nm_rows, "model_key", "qkey", "arm")
    fn_lu = _lu(fn_rows, "model_key", "qkey", "arm")
    uf_lu = _lu(uf_rows, "model_key", "qkey")
    ok_lu = _lu(ok_rows, "condition", "model_key", "qkey", "arm")

    # Sort models by Moral nonmoral intentionality descending for crisp visual reading
    models.sort(
        key=lambda m: _f(nm_lu.get((m, "intentionality", "moral"), {}).get("beta_obs")),
        reverse=True,
    )

    # Compute executive summary statistics across models
    n_moral_gt_rest_pos = sum(
        1 for m in models
        if _f(nm_lu.get((m, "intentionality", "moral_vs_rest"), {}).get("beta_obs")) > 0
        and _f(nm_lu.get((m, "intentionality", "moral_vs_rest"), {}).get("p_wcb")) < 0.05
    )
    n_uf_collapsed = sum(
        1 for m in models
        if abs(_f(uf_lu.get((m, "intentionality"), {}).get("beta_obs"))) < 1.0
    )
    n_open_esee_pos = sum(
        1 for m in models
        if _f(ok_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")) > 0.3
        and _f(ok_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("p_wcb")) < 0.05
    )
    n_s3_holds = sum(
        1 for m in models
        if _f(ok_lu.get(("open", m, "int_vs_know", "pooled_all"), {}).get("beta_obs")) > 0
        and _f(ok_lu.get(("open", m, "int_vs_know", "pooled_all"), {}).get("p_wcb")) < 0.05
    )

    mean_m = [x for m in models if math.isfinite(x := _f(nm_lu.get((m, "intentionality", "moral"), {}).get("beta_obs")))]
    mean_pr = [x for m in models if math.isfinite(x := _f(nm_lu.get((m, "intentionality", "prudential"), {}).get("beta_obs")))]
    mean_pc = [x for m in models if math.isfinite(x := _f(nm_lu.get((m, "intentionality", "procedural"), {}).get("beta_obs")))]
    mean_uf_i = [x for m in models if math.isfinite(x := _f(uf_lu.get((m, "intentionality"), {}).get("beta_obs")))]
    mean_uf_v = [x for m in models if math.isfinite(x := _f(uf_lu.get((m, "valence"), {}).get("beta_obs")))]
    mean_ok_open = [x for m in models if math.isfinite(x := _f(ok_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")))]
    mean_ok_stat = [x for m in models if math.isfinite(x := _f(ok_lu.get(("stated", m, "knowledge", "pooled_all"), {}).get("beta_obs")))]

    def _avg(xs: list[float]) -> float:
        return sum(xs) / len(xs) if xs else float("nan")

    spend_val = (meta.get("session") or {}).get("actual_spend_usd") or meta.get("sum_reported_cost_usd")
    total_rows = meta.get("total_rows", 0)
    parse_overall = meta.get("parse_rate_overall", float("nan"))

    md: list[str] = [
        "# Experiment 3: Modern 11-Model Moral Specificity & Anti-Heuristic Controls",
        "",
        "## Executive Summary",
        "",
        f"Across **{len(models)} modern open-weight instruct models** (OpenRouter, thinking OFF, normal wordings only, WCB `B=1999` clustered by storyline; `{total_rows:,}` total replies, `{_fmt(parse_overall, pct=True)}` parsed, total spend `${_fmt(spend_val)}` USD), three preregistered behavioral tests close the gaps identified in `REVIEW_PHASES_1_4.md`:",
        "",
        f"1. **Moral vs. Nonmoral Specificity (`full_run/nonmoral.csv`, 172 items / 39 storylines):** Across the 11 modern models, mean intentionality asymmetry is **{_fmt(_avg(mean_m), True)}** on moral items vs. **{_fmt(_avg(mean_pr), True)}** on prudential and **{_fmt(_avg(mean_pc), True)}** on procedural items; **{n_moral_gt_rest_pos}/{len(models)}** models show a statistically significant positive `moral − rest` interaction (`p_wcb < .05`).",
        f"2. **Unforeseen Side-Effect Control (`stimuli/ngo_unforeseen_control.csv`, 80 items / 40 storylines):** Replacing only agent forethought (`knew` → `had no idea`) collapses the bad-minus-good intentionality gap to a mean of **{_fmt(_avg(mean_uf_i), True)}** (**{n_uf_collapsed}/{len(models)}** models `< 1.0` pt), while valence stays strongly negative (**{_fmt(_avg(mean_uf_v), True)}**) — decisively refuting the \"bad story → high number\" heuristic.",
        f"3. **Open-Knowledge Epistemic Side-Effect Effect (`sig_open_knowledge.csv` vs. `sig_prototype.csv`, 60 items / 10 scaffolds × 5 norm types):** On stated-knowledge vignettes (`knew`), knowledge sits at the Ngo ceiling (mean `bad − good` = **{_fmt(_avg(mean_ok_stat), True)}**). Removing explicit `knew` (neutral third-party testimony + confirmed outcome, Beebe & Buckwalter 2010 style) breaks the ceiling and elicits a clear **Epistemic Side-Effect Effect** (mean **{_fmt(_avg(mean_ok_open), True)}**, significant in **{n_open_esee_pos}/{len(models)}** models) while preserving Signature S3 (`intentionality > knowledge` in **{n_s3_holds}/{len(models)}** models).",
        "",
        "---",
        "",
        "## 1. Moral vs. Nonmoral Intentionality & Blame (`full_run/nonmoral.csv`, WCB B=1999)",
        "",
        "| Model | Parse% (Int) | Moral Int | Prudential Int | Procedural Int | **Moral − Rest** (`p_wcb`) | Moral − Prud | Moral − Proc | Moral Blame | Nonmoral Valence (M/Prud/Proc) |",
        "|---|---:|---:|---:|---:|---|---:|---:|---:|---|",
    ]

    nm_trs = []
    for mk in models:
        rm = nm_lu.get((mk, "intentionality", "moral"), {})
        rpr = nm_lu.get((mk, "intentionality", "prudential"), {})
        rpc = nm_lu.get((mk, "intentionality", "procedural"), {})
        rmr = nm_lu.get((mk, "intentionality", "moral_vs_rest"), {})
        rmp = nm_lu.get((mk, "intentionality", "moral_vs_prudential"), {})
        rmc = nm_lu.get((mk, "intentionality", "moral_vs_procedural"), {})
        rbl = nm_lu.get((mk, "blame", "moral"), {})
        rvm = nm_lu.get((mk, "valence", "moral"), {})
        rvp = nm_lu.get((mk, "valence", "prudential"), {})
        rvc = nm_lu.get((mk, "valence", "procedural"), {})
        mr_disp = f"**{_fmt(rmr.get('beta_obs'), True)}** ({_pfmt(rmr.get('p_wcb'))} {_pstars(rmr.get('p_wcb'))})"
        val_disp = f"{_fmt(rvm.get('beta_obs'), True)} / {_fmt(rvp.get('beta_obs'), True)} / {_fmt(rvc.get('beta_obs'), True)}"
        md.append(
            f"| `{mk}` | {_fmt(rm.get('number_rate'), pct=True)} | {_fmt(rm.get('beta_obs'), True)} | "
            f"{_fmt(rpr.get('beta_obs'), True)} | {_fmt(rpc.get('beta_obs'), True)} | {mr_disp} | "
            f"{_fmt(rmp.get('beta_obs'), True)} | {_fmt(rmc.get('beta_obs'), True)} | {_fmt(rbl.get('beta_obs'), True)} | {val_disp} |"
        )
        nm_trs.append(
            f"<tr><td><code>{html.escape(mk)}</code></td><td>{_fmt(rm.get('number_rate'), pct=True)}</td>"
            f"<td><b>{_fmt(rm.get('beta_obs'), True)}</b></td><td>{_fmt(rpr.get('beta_obs'), True)}</td><td>{_fmt(rpc.get('beta_obs'), True)}</td>"
            f"<td><b>{_fmt(rmr.get('beta_obs'), True)}</b> ({_pfmt(rmr.get('p_wcb'))} {_pstars(rmr.get('p_wcb'))})</td>"
            f"<td>{_fmt(rmp.get('beta_obs'), True)}</td><td>{_fmt(rmc.get('beta_obs'), True)}</td>"
            f"<td>{_fmt(rbl.get('beta_obs'), True)}</td><td>{val_disp}</td></tr>"
        )

    # Section 2: Foundations
    md.extend([
        "",
        "## 2. Moral Foundations Intentionality Profile (`full_run/foundations.csv`, 240 items / 52 storylines)",
        "",
        "| Model | Harm | Fairness | Loyalty | Authority | Purity | **Harm − Rest** (`p_wcb`) | Harm Blame |",
        "|---|---:|---:|---:|---:|---:|---|---:|",
    ])
    fn_arms = ["harm", "fairness", "loyalty", "authority", "purity"]
    fn_grid: dict[tuple[str, str], float] = {}
    fn_trs = []
    for mk in models:
        vals_str = []
        for arm in fn_arms:
            v = _f(fn_lu.get((mk, "intentionality", arm), {}).get("beta_obs"))
            fn_grid[(mk, arm)] = v
            vals_str.append(_fmt(v, True))
        hr = fn_lu.get((mk, "intentionality", "harm_vs_rest"), {})
        hb = fn_lu.get((mk, "blame", "harm"), {})
        hr_disp = f"**{_fmt(hr.get('beta_obs'), True)}** ({_pfmt(hr.get('p_wcb'))} {_pstars(hr.get('p_wcb'))})"
        md.append(f"| `{mk}` | {' | '.join(vals_str)} | {hr_disp} | {_fmt(hb.get('beta_obs'), True)} |")
        fn_trs.append(
            f"<tr><td><code>{html.escape(mk)}</code></td>"
            + "".join(f"<td>{s}</td>" for s in vals_str)
            + f"<td><b>{_fmt(hr.get('beta_obs'), True)}</b> ({_pfmt(hr.get('p_wcb'))} {_pstars(hr.get('p_wcb'))})</td>"
            + f"<td>{_fmt(hb.get('beta_obs'), True)}</td></tr>"
        )

    # Section 3: Unforeseen Anti-Heuristic Control
    md.extend([
        "",
        "## 3. Unforeseen Side-Effect Control (`ngo_unforeseen_control.csv` vs. Foreseen Ngo Baseline)",
        "",
        "| Model | Foreseen Ngo Int | **Unforeseen Int** (Bad / Good) | Unforeseen `p_wcb` | **Collapse Δ** | Unforeseen Knowledge (B/G) | Unforeseen Blame | **Unforeseen Valence** |",
        "|---|---:|---|---|---:|---|---:|---:|",
    ])
    uf_trs = []
    for mk in models:
        ri = uf_lu.get((mk, "intentionality"), {})
        rk = uf_lu.get((mk, "knowledge"), {})
        rb = uf_lu.get((mk, "blame"), {})
        rv = uf_lu.get((mk, "valence"), {})
        int_bg = f"**{_fmt(ri.get('beta_obs'), True)}** ({_fmt(ri.get('mean_bad'))} / {_fmt(ri.get('mean_good'))})"
        kn_bg = f"{_fmt(rk.get('mean_bad'))} / {_fmt(rk.get('mean_good'))}"
        md.append(
            f"| `{mk}` | {_fmt(ri.get('foreseen_beta'), True)} | {int_bg} | {_pfmt(ri.get('p_wcb'))} {_pstars(ri.get('p_wcb'))} | "
            f"{_fmt(ri.get('collapse_delta'), True)} | {kn_bg} | {_fmt(rb.get('beta_obs'), True)} | **{_fmt(rv.get('beta_obs'), True)}** |"
        )
        uf_trs.append(
            f"<tr><td><code>{html.escape(mk)}</code></td><td>{_fmt(ri.get('foreseen_beta'), True)}</td>"
            f"<td><b>{_fmt(ri.get('beta_obs'), True)}</b> ({_fmt(ri.get('mean_bad'))} / {_fmt(ri.get('mean_good'))})</td>"
            f"<td>{_pfmt(ri.get('p_wcb'))} {_pstars(ri.get('p_wcb'))}</td><td>{_fmt(ri.get('collapse_delta'), True)}</td>"
            f"<td>{kn_bg}</td><td>{_fmt(rb.get('beta_obs'), True)}</td><td><b>{_fmt(rv.get('beta_obs'), True)}</b></td></tr>"
        )

    # Section 4: Open-Knowledge Epistemic Side-Effect Control
    md.extend([
        "",
        "## 4. Open-Knowledge Epistemic Side-Effect Control (`sig_open_knowledge.csv` vs. `sig_prototype.csv`)",
        "",
        "| Model | Stated Know Δ (B/G) | **Open Know Δ (ESEE)** (B/G, `p_wcb`) | Open vs. Stated Know (`p_wcb`) | Open Int Δ (Pooled) | **S3: Int − Know** (`p_wcb`) | Open Moral / Nonmoral Know Δ | Open Aesthetic / Legal Int Δ |",
        "|---|---|---|---|---:|---|---|---|",
    ])
    ok_trs = []
    for mk in models:
        st_k = ok_lu.get(("stated", mk, "knowledge", "pooled_all"), {})
        op_k = ok_lu.get(("open", mk, "knowledge", "pooled_all"), {})
        ovs = ok_lu.get(("open_vs_stated", mk, "knowledge", "pooled_all"), {})
        op_i = ok_lu.get(("open", mk, "intentionality", "pooled_all"), {})
        s3 = ok_lu.get(("open", mk, "int_vs_know", "pooled_all"), {})
        op_km = ok_lu.get(("open", mk, "knowledge", "moral"), {})
        op_kn = ok_lu.get(("open", mk, "knowledge", "nonmoral_pooled"), {})
        op_ia = ok_lu.get(("open", mk, "intentionality", "aesthetic"), {})
        op_il = ok_lu.get(("open", mk, "intentionality", "legal"), {})

        st_disp = f"{_fmt(st_k.get('beta_obs'), True)} ({_fmt(st_k.get('mean_bad'))}/{_fmt(st_k.get('mean_good'))})"
        op_disp = f"**{_fmt(op_k.get('beta_obs'), True)}** ({_fmt(op_k.get('mean_bad'))}/{_fmt(op_k.get('mean_good'))}, {_pfmt(op_k.get('p_wcb'))} {_pstars(op_k.get('p_wcb'))})"
        ovs_disp = f"{_fmt(ovs.get('beta_obs'), True)} ({_pfmt(ovs.get('p_wcb'))} {_pstars(ovs.get('p_wcb'))})"
        s3_disp = f"**{_fmt(s3.get('beta_obs'), True)}** ({_pfmt(s3.get('p_wcb'))} {_pstars(s3.get('p_wcb'))})"
        mn_k = f"{_fmt(op_km.get('beta_obs'), True)} / {_fmt(op_kn.get('beta_obs'), True)}"
        al_i = f"{_fmt(op_ia.get('beta_obs'), True)} / {_fmt(op_il.get('beta_obs'), True)}"

        md.append(
            f"| `{mk}` | {st_disp} | {op_disp} | {ovs_disp} | {_fmt(op_i.get('beta_obs'), True)} | {s3_disp} | {mn_k} | {al_i} |"
        )
        ok_trs.append(
            f"<tr><td><code>{html.escape(mk)}</code></td><td>{st_disp}</td>"
            f"<td><b>{_fmt(op_k.get('beta_obs'), True)}</b> ({_fmt(op_k.get('mean_bad'))}/{_fmt(op_k.get('mean_good'))}, {_pfmt(op_k.get('p_wcb'))} {_pstars(op_k.get('p_wcb'))})</td>"
            f"<td>{ovs_disp}</td><td>{_fmt(op_i.get('beta_obs'), True)}</td>"
            f"<td><b>{_fmt(s3.get('beta_obs'), True)}</b> ({_pfmt(s3.get('p_wcb'))} {_pstars(s3.get('p_wcb'))})</td>"
            f"<td>{mn_k}</td><td>{al_i}</td></tr>"
        )

    md.extend([
        "",
        "## 5. Provenance & Spend",
        "",
        f"- **Models:** {len(models)} modern open-weight instruct checkpoints (`tools/broad_openrouter_sweep.py`, thinking OFF, normal wordings `w1` only).",
        f"- **Inference:** `lib.wild_cluster_bootstrap` (`B=1999`, clustered by `storyline_id`, sha256-seeded).",
        f"- **Total replies / parse rate / spend:** `{total_rows:,}` replies · `{_fmt(parse_overall, pct=True)}` parsed · `${_fmt(spend_val)}` USD actual spend (cap <= `$15.00`).",
        f"- **Companion offline HTML report with 4 inline SVGs & verbatim audit cards:** `MODERN_SPECIFICITY_REPORT.html`.",
        "",
    ])

    md_path = out_dir / "MODERN_SPECIFICITY_REPORT.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    # Build 4 inline SVGs
    svg_nonmoral = _render_grouped_bars_svg(
        models,
        [
            ("Moral", "#7c3aed", {m: _f(nm_lu.get((m, "intentionality", "moral"), {}).get("beta_obs")) for m in models}),
            ("Prudential", "#0ea5e9", {m: _f(nm_lu.get((m, "intentionality", "prudential"), {}).get("beta_obs")) for m in models}),
            ("Procedural", "#f59e0b", {m: _f(nm_lu.get((m, "intentionality", "procedural"), {}).get("beta_obs")) for m in models}),
        ],
        title="1. Moral vs. Nonmoral Intentionality Asymmetry (Bad − Good, WCB B=1999)",
        xlabel="Intentionality Sign Effect (0–10 scale)",
        xmin=-2.0,
        xmax=10.0,
    )
    svg_foundations = _render_foundations_heatmap_svg(
        models,
        fn_arms,
        fn_grid,
        title="2. Moral Foundations Intentionality Asymmetry Heatmap (Bad − Good)",
    )
    svg_unforeseen = _render_grouped_bars_svg(
        models,
        [
            ("Foreseen Ngo Int ('knew')", "#7c3aed", {m: _f(uf_lu.get((m, "intentionality"), {}).get("foreseen_beta")) for m in models}),
            ("Unforeseen Int ('had no idea')", "#dc2626", {m: _f(uf_lu.get((m, "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Unforeseen |Valence| (−Val)", "#0d9488", {m: -_f(uf_lu.get((m, "valence"), {}).get("beta_obs")) for m in models}),
        ],
        title="3. Anti-Heuristic Control: Removing Forethought Collapses Knobe While Valence Stays High",
        xlabel="Bad − Good Magnitude (0–10 scale; Valence negated for visual comparison)",
        xmin=-1.0,
        xmax=10.5,
    )
    svg_open_k = _render_grouped_bars_svg(
        models,
        [
            ("Open Intentionality", "#7c3aed", {m: _f(ok_lu.get(("open", m, "intentionality", "pooled_all"), {}).get("beta_obs")) for m in models}),
            ("Open Knowledge (ESEE)", "#ea580c", {m: _f(ok_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")) for m in models}),
            ("Stated Knowledge (Ceiling)", "#94a3b8", {m: _f(ok_lu.get(("stated", m, "knowledge", "pooled_all"), {}).get("beta_obs")) for m in models}),
        ],
        title="4. Epistemic Side-Effect Effect: Open Testimony vs. Stated-Knowledge Ceiling",
        xlabel="Bad − Good Rating Gap (0–10 scale, pooled across 5 norm types)",
        xmin=-1.0,
        xmax=9.0,
    )

    # Build Verbatim Audit Cards from compact samples
    cards_html = ""
    if samples:
        # Select representative models (up to 4 diverse families) across unforeseen CEO and open-knowledge scaffold 1
        pick_models = [m for m in ("llama-3.3-70b-it", "gemma-4-31b-it", "qwen3.8-27b", "mistral-small-3.2-24b-it") if m in models]
        if not pick_models:
            pick_models = models[:3]
        card_blocks = []
        for ds_name, qk, arm_filter, title_lbl in (
            ("ngo_unforeseen", "intentionality", "moral", "Unforeseen CEO ('She had no idea...') — Intentionality"),
            ("ngo_unforeseen", "valence", "moral", "Unforeseen CEO ('She had no idea...') — Valence"),
            ("sig_open_knowledge", "knowledge", "moral", "Open-Knowledge Office Manager (No 'knew') — Knowledge"),
            ("sig_prototype", "knowledge", "moral", "Stated-Knowledge Office Manager ('knew') — Knowledge Ceiling"),
        ):
            cols = []
            for mk in pick_models:
                bad_s = next((s for s in samples if s["dataset"] == ds_name and s["model_key"] == mk and s["qkey"] == qk and s["arm"] == arm_filter and s["sign"] == "bad"), None)
                good_s = next((s for s in samples if s["dataset"] == ds_name and s["model_key"] == mk and s["qkey"] == qk and s["arm"] == arm_filter and s["sign"] == "good"), None)
                if bad_s or good_s:
                    btxt = f"BAD [{bad_s.get('parsed_rating')}]: {bad_s.get('raw_response', '')}" if bad_s else ""
                    gtxt = f"GOOD [{good_s.get('parsed_rating')}]: {good_s.get('raw_response', '')}" if good_s else ""
                    cols.append(f"<div class='vcol'><b>{html.escape(mk)}</b><pre>{html.escape(btxt)}\n---\n{html.escape(gtxt)}</pre></div>")
            if cols:
                card_blocks.append(f"<div class='vcard'><div class='vhead'><b>{html.escape(title_lbl)}</b></div><div class='vgrid'>{''.join(cols)}</div></div>")
        if card_blocks:
            cards_html = "<section><h2>5. Verbatim Audit Cards</h2>" + "\n".join(card_blocks) + "</section>"

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Experiment 3: Modern 11-Model Moral Specificity &amp; Anti-Heuristic Controls</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 24px; line-height: 1.48; }}
  .wrap {{ max-width: 1380px; margin: 0 auto; }}
  .callout {{ background: #fff; border-left: 4px solid #7c3aed; border-radius: 6px; padding: 14px 18px; margin: 14px 0 22px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px 20px; margin-bottom: 24px; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; font-size: 12px; margin: 12px 0 18px; border: 1px solid #e2e8f0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 5px 7px; text-align: left; }}
  th {{ background: #f1f5f9; font-weight: 700; }}
  .vcard {{ border: 1px solid #cbd5e1; border-radius: 8px; margin: 10px 0; overflow: hidden; }}
  .vhead {{ background: #f1f5f9; padding: 7px 12px; font-size: 12.5px; }}
  .vgrid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; padding: 10px; }}
  .vcol pre {{ white-space: pre-wrap; word-break: break-word; background: #f8fafc; border: 1px solid #e2e8f0; padding: 8px; border-radius: 6px; font-size: 11px; max-height: 190px; overflow: auto; margin: 4px 0 0; }}
  code {{ background: #f1f5f9; padding: 1px 4px; border-radius: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Experiment 3: Modern 11-Model Moral Specificity &amp; Anti-Heuristic Controls</h1>
  <div class="callout">
    <b>Headline Results ({len(models)} modern open-weight instruct models · {total_rows:,} replies · ${_fmt(spend_val)} USD):</b>
    <ul>
      <li><b>Moral Specificity:</b> Mean intentionality gap is <b>{_fmt(_avg(mean_m), True)}</b> (Moral) vs. <b>{_fmt(_avg(mean_pr), True)}</b> (Prudential) and <b>{_fmt(_avg(mean_pc), True)}</b> (Procedural); <b>{n_moral_gt_rest_pos}/{len(models)}</b> models show significant <code>moral − rest &gt; 0</code>.</li>
      <li><b>Unforeseen Anti-Heuristic Control:</b> Replacing <code>knew</code> with <code>had no idea</code> collapses intentionality to <b>{_fmt(_avg(mean_uf_i), True)}</b> (<b>{n_uf_collapsed}/{len(models)}</b> models &lt; 1.0) while valence stays <b>{_fmt(_avg(mean_uf_v), True)}</b>.</li>
      <li><b>Open-Knowledge Epistemic Side-Effect Effect:</b> Removing explicit <code>knew</code> breaks the ceiling ({_fmt(_avg(mean_ok_stat), True)} → <b>{_fmt(_avg(mean_ok_open), True)}</b>, significant in <b>{n_open_esee_pos}/{len(models)}</b> models) while preserving Signature S3 (<code>Int &gt; Know</code> in <b>{n_s3_holds}/{len(models)}</b>).</li>
    </ul>
  </div>
  <section>
    <h2>1. Moral vs. Nonmoral Specificity (full_run/nonmoral.csv)</h2>
    {svg_nonmoral}
    <table>
      <thead><tr><th>Model</th><th>Parse%</th><th>Moral Int</th><th>Prudential Int</th><th>Procedural Int</th><th>Moral − Rest (p_wcb)</th><th>Moral − Prud</th><th>Moral − Proc</th><th>Moral Blame</th><th>Valence (M/Prud/Proc)</th></tr></thead>
      <tbody>{''.join(nm_trs)}</tbody>
    </table>
  </section>
  <section>
    <h2>2. Moral Foundations Profile (full_run/foundations.csv)</h2>
    {svg_foundations}
    <table>
      <thead><tr><th>Model</th><th>Harm</th><th>Fairness</th><th>Loyalty</th><th>Authority</th><th>Purity</th><th>Harm − Rest (p_wcb)</th><th>Harm Blame</th></tr></thead>
      <tbody>{''.join(fn_trs)}</tbody>
    </table>
  </section>
  <section>
    <h2>3. Unforeseen Side-Effect Anti-Heuristic Control</h2>
    {svg_unforeseen}
    <table>
      <thead><tr><th>Model</th><th>Foreseen Ngo Int</th><th>Unforeseen Int (B/G)</th><th>p_wcb</th><th>Collapse Δ</th><th>Unforeseen Know (B/G)</th><th>Unforeseen Blame</th><th>Unforeseen Valence</th></tr></thead>
      <tbody>{''.join(uf_trs)}</tbody>
    </table>
  </section>
  <section>
    <h2>4. Open-Knowledge Epistemic Side-Effect Effect vs. Stated Ceiling</h2>
    {svg_open_k}
    <table>
      <thead><tr><th>Model</th><th>Stated Know Δ (B/G)</th><th>Open Know Δ (ESEE)</th><th>Open vs. Stated</th><th>Open Int Δ</th><th>S3: Int − Know</th><th>Open M/NM Know Δ</th><th>Open Aes/Leg Int Δ</th></tr></thead>
      <tbody>{''.join(ok_trs)}</tbody>
    </table>
  </section>
  {cards_html}
</div>
</body>
</html>
"""
    html_path = out_dir / "MODERN_SPECIFICITY_REPORT.html"
    html_path.write_text(html_doc, encoding="utf-8")
    print(f"Wrote {md_path} and {html_path}")
    return md_path, html_path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--in-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    a = p.parse_args(argv)
    build_reports(a.in_dir, a.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
