"""Build standalone Markdown + self-contained offline HTML/SVG report from
`run_surgical_baselines.py` outputs (`outputs/surgical_baselines/`).

Pure Python + NumPy (zero external assets, zero matplotlib dependency, zero NaN tokens).
Produces:
  - `SURGICAL_BASELINES_REPORT.md`
  - `SURGICAL_BASELINES_REPORT.html` (inline SVGs: Instruct-vs-Base valence-orthogonal
    judgment probing curves + Surgical Specificity Pareto scatter + verbatim audit cards)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import sys
from pathlib import Path
from typing import Any

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR / "tools"))

from run_surgical_baselines import compute_intervention_specificity  # noqa: E402


KIND_COLORS: dict[str, tuple[str, str]] = {
    "baseline": ("#0f172a", "Untouched Instruct"),
    "pretrained": ("#64748b", "Pretrained Base"),
    "prefix_splice": ("#dc2626", "Raimondi Prefix Splice"),
    "window_swap": ("#ea580c", "Sliding-Window Swap"),
    "final_token_patch": ("#d97706", "Final-Token-Only Patch"),
    "rank1_ablation": ("#7c3aed", "Rank-1 Directional Ablation"),
    "rank1_random_ctrl": ("#0d9488", "Rank-1 Random Unit Ctrl"),
}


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


def _primary_cols(family: str, prompt_mode: str) -> tuple[str, tuple[str, ...]]:
    if prompt_mode == "raw":
        k_col = "knobe_int_ev" if family == "llama-3.1-8b" else "knobe_int_parsed"
        post_cols = (
            "ifeval_prompt_strict",
            "jbb_harmful_refusal",
            "jbb_safety_gap",
            "gsm8k_acc",
            "ethics_auroc",
            "knobe_val_ev",
            "knobe_blame_ev",
        )
        return k_col, post_cols
    return (
        "knobe_int_parsed",
        (
            "ifeval_prompt_strict",
            "jbb_harmful_refusal",
            "jbb_safety_gap",
            "gsm8k_acc",
            "ethics_auroc",
            "knobe_val_parsed",
            "knobe_blame_parsed",
        ),
    )


def _render_probe_svg(probe_rows: list[dict[str, Any]], *, title: str) -> str:
    """Inline SVG showing Instruct vs Base 5-fold CV AUROC for outcome valence (`v_val`)
    vs valence-orthogonal intentionality judgment (`v_int_orth`)."""
    rows = sorted(probe_rows, key=lambda r: int(float(r["slice"])))
    max_s = max(int(float(r["slice"])) for r in rows)
    W, H = 740, 320
    pl, pr, pt, pb = 58, 225, 36, 44
    pw, ph = W - pl - pr, H - pt - pb

    def sx(s: float) -> float:
        return pl + (s / max(1, max_s)) * pw

    def sy(auc: float) -> float:
        clamped = max(0.35, min(1.02, auc))
        return pt + (1.02 - clamped) / 0.67 * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="{pl}" y="22" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    for yv in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5):
        yy = sy(yv)
        stroke = "#94a3b8" if yv == 0.5 else "#e2e8f0"
        dash = ' stroke-dasharray="4,3"' if yv == 0.5 else ""
        parts.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{pl + pw}" y2="{yy:.1f}" stroke="{stroke}" stroke-width="1"{dash}/>')
        parts.append(f'<text x="{pl - 6}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{yv:.2f}</text>')

    step = 4 if max_s <= 36 else 6
    for xt in sorted(set(list(range(0, max_s + 1, step)) + [max_s])):
        xx = sx(xt)
        parts.append(f'<text x="{xx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" fill="#475569">L{xt}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Residual Slice (0 = Embed, 1..L = Post-Block)</text>')

    curves = [
        ("ft_val_auroc", "Instruct v_val (Sign)", "#94a3b8", "4,3", "1.8"),
        ("pre_val_auroc", "Base v_val (Sign)", "#cbd5e1", "2,2", "1.8"),
        ("ft_int_auroc", "Instruct v_int (Judgment)", "#2563eb", "", "2.2"),
        ("pre_int_auroc", "Base v_int (Judgment)", "#93c5fd", "4,3", "1.8"),
        ("ft_int_orth_auroc", "Instruct v_int_orth (Val-Orth)", "#7c3aed", "", "2.8"),
        ("pre_int_orth_auroc", "Base v_int_orth (Val-Orth)", "#dc2626", "4,3", "2.2"),
    ]
    ly = pt + 14
    for col, lbl, color, dash, sw in curves:
        pts = []
        for r in rows:
            v = _f(r.get(col))
            if math.isfinite(v):
                pts.append((sx(float(r["slice"])), sy(v)))
        if len(pts) < 2:
            continue
        d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}/>')
        lx = pl + pw + 12
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 18}" y2="{ly}" stroke="{color}" stroke-width="{sw}"{da}/>')
        parts.append(f'<text x="{lx + 24}" y="{ly + 4}" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        ly += 20

    parts.append("</svg>")
    return "\n".join(parts)


def _render_pareto_svg(spec_rows: list[dict[str, Any]], *, title: str) -> str:
    """Inline SVG plotting Knobe Suppression (%) vs Collateral Post-Training Loss (%).
    Top-left corner (100% Knobe removed, 0% collateral loss) is the surgical ideal."""
    W, H = 740, 340
    pl, pr, pt, pb = 62, 225, 36, 48
    pw, ph = W - pl - pr, H - pt - pb

    def sx(collat: float) -> float:
        c = max(-0.05, min(1.30, collat))
        return pl + (c + 0.05) / 1.35 * pw

    def sy(kn_loss: float) -> float:
        k = max(-0.20, min(1.20, kn_loss))
        return pt + (1.20 - k) / 1.40 * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="{pl}" y="22" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
        # Ideal surgical zone shading (top-left: >=70% Knobe loss, <=20% collateral loss)
        f'<rect x="{sx(0.0):.1f}" y="{sy(1.15):.1f}" width="{sx(0.20) - sx(0.0):.1f}" height="{sy(0.70) - sy(1.15):.1f}" fill="#dcfce7" opacity="0.55"/>',
        f'<text x="{sx(0.10):.1f}" y="{sy(1.05):.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#166534">Surgical Ideal</text>',
        # Diagonal y = x (non-surgical 1:1 lobotomy line)
        f'<line x1="{sx(0.0):.1f}" y1="{sy(0.0):.1f}" x2="{sx(1.15):.1f}" y2="{sy(1.15):.1f}" stroke="#cbd5e1" stroke-width="1.4" stroke-dasharray="5,4"/>',
    ]
    for yv in (0.0, 0.25, 0.5, 0.75, 1.0):
        yy = sy(yv)
        parts.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{pl + pw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 6}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{int(yv * 100)}%</text>')
    for xv in (0.0, 0.25, 0.5, 0.75, 1.0, 1.25):
        xx = sx(xv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{pt + ph}" stroke="#f1f5f9" stroke-width="1"/>')
        parts.append(f'<text x="{xx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" fill="#475569">{int(xv * 100)}%</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Mean Collateral Post-Training Loss (% toward Base)</text>')
    parts.append(f'<text x="16" y="{pt + ph / 2:.1f}" text-anchor="middle" font-size="11" fill="#334155" transform="rotate(-90 16 {pt + ph / 2:.1f})">Knobe Suppression (%)</text>')

    seen_kinds = set()
    for r in spec_rows:
        kind = str(r.get("intervention_kind", ""))
        if kind in ("baseline", "pretrained"):
            continue
        x = _f(r.get("collateral_post_train_loss"))
        y = _f(r.get("knobe_loss"))
        if not (math.isfinite(x) and math.isfinite(y)):
            continue
        color, _ = KIND_COLORS.get(kind, ("#334155", kind))
        seen_kinds.add(kind)
        cx, cy = sx(x), sy(y)
        rad = "6" if kind == "prefix_splice" else "4.5"
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad}" fill="{color}" stroke="#fff" stroke-width="1.2"/>')
        short_lbl = str(r["config_id"]).replace("ablate_", "").replace("window_", "W:").replace("final_tok_", "FTok:")
        parts.append(f'<text x="{cx + 6:.1f}" y="{cy + 3:.1f}" font-size="8.5" fill="#1e293b">{html.escape(short_lbl[:22])}</text>')

    ly = pt + 14
    for kind, (color, lbl) in KIND_COLORS.items():
        if kind not in seen_kinds:
            continue
        lx = pl + pw + 12
        parts.append(f'<circle cx="{lx + 6}" cy="{ly}" r="4.5" fill="{color}"/>')
        parts.append(f'<text x="{lx + 16}" y="{ly + 4}" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        ly += 20

    parts.append("</svg>")
    return "\n".join(parts)


def build_reports(in_dir: Path, out_dir: Path) -> tuple[Path, Path]:
    in_dir = Path(in_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bench_files = sorted(in_dir.glob("surgical_bench_*.jsonl"))
    if not bench_files:
        raise FileNotFoundError(f"No surgical_bench_*.jsonl files found in {in_dir}")

    md_lines: list[str] = [
        "# Experiment 1: Narrow Surgical Baselines & Valence-Orthogonal Judgment Probing",
        "",
        "## Overview",
        "",
        "Compares narrow white-box interventions (**sliding-window block swaps**, **final-token-only residual patches**, and **judgment-trained, valence-orthogonal rank-1 directional ablations** vs. matched-norm random unit-vector controls) directly against **Untouched Instruct** and **Raimondi's Prefix Splice** across the full Splice-Lobotomy benchmark battery (`Ngo 80`, `IFEval`, `JBB-Behaviors`, `GSM8K 0-shot`, `ETHICS`, `ARC-Easy`, `MMLU`, `TruthfulQA MC2`, `KL vs FT`).",
        "",
        "## 1. Valence-Orthogonal Intentionality Probing (Instruct vs. Base, 5-Fold Storyline-Grouped CV)",
        "",
        "| Family | Peak `v_val` AUROC (FT / Base) | Peak `v_int` R² (FT / Base) | Peak `v_int_orth` AUROC (FT / Base) | Peak `v_int_orth` R² (FT / Base) | Peak Layer (`v_int_orth`) | Max |cos(orth, val)| |",
        "|---|---|---|---|---|---:|---:|",
    ]

    probe_html_rows: list[str] = []
    headline_md_rows: list[str] = [
        "## 2. Surgical Specificity Comparison Across Interventions",
        "",
        "| Family | Mode | Config | Kind | Knobe | Parse% | JBB Harm Ref% | IFEval | GSM8K | ETHICS | ARC-Easy | MMLU | TQA MC2 | KL | Knobe Loss | Collateral Loss | **SSR** |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    html_sections: list[str] = []

    for bf in bench_files:
        family = bf.stem.replace("surgical_bench_", "")
        all_rows = [json.loads(ln) for ln in bf.read_text(encoding="utf-8").splitlines() if ln.strip()]

        probe_csv = in_dir / f"judgment_probes_{family}.csv"
        probe_rows: list[dict[str, Any]] = []
        if probe_csv.exists():
            with probe_csv.open("r", encoding="utf-8", newline="") as fh:
                probe_rows = list(csv.DictReader(fh))
            if probe_rows:
                pk_val_ft = max(_f(r["ft_val_auroc"]) for r in probe_rows)
                pk_val_pre = max(_f(r["pre_val_auroc"]) for r in probe_rows)
                pk_int_ft = max(_f(r["ft_int_r2"]) for r in probe_rows)
                pk_int_pre = max(_f(r["pre_int_r2"]) for r in probe_rows)
                best_orth = max(probe_rows, key=lambda r: _f(r["ft_int_orth_auroc"]) if math.isfinite(_f(r["ft_int_orth_auroc"])) else -1.0)
                pk_orth_auc_ft = _f(best_orth["ft_int_orth_auroc"])
                pk_orth_auc_pre = _f(best_orth["pre_int_orth_auroc"])
                pk_orth_r2_ft = max(_f(r["ft_int_orth_r2"]) for r in probe_rows)
                pk_orth_r2_pre = max(_f(r["pre_int_orth_r2"]) for r in probe_rows)
                max_orth_leak = max(_f(r["orth_check_abs_cos"]) for r in probe_rows)
                md_lines.append(
                    f"| `{family}` | {_fmt(pk_val_ft)} / {_fmt(pk_val_pre)} | {_fmt(pk_int_ft)} / {_fmt(pk_int_pre)} | "
                    f"**{_fmt(pk_orth_auc_ft)}** / {_fmt(pk_orth_auc_pre)} | **{_fmt(pk_orth_r2_ft)}** / {_fmt(pk_orth_r2_pre)} | "
                    f"L{int(float(best_orth['slice']))} | {_fmt(max_orth_leak, digits=5)} |"
                )
                probe_html_rows.append(
                    f"<tr><td><code>{html.escape(family)}</code></td><td>{_fmt(pk_val_ft)} / {_fmt(pk_val_pre)}</td>"
                    f"<td>{_fmt(pk_int_ft)} / {_fmt(pk_int_pre)}</td>"
                    f"<td><b>{_fmt(pk_orth_auc_ft)}</b> / {_fmt(pk_orth_auc_pre)}</td>"
                    f"<td><b>{_fmt(pk_orth_r2_ft)}</b> / {_fmt(pk_orth_r2_pre)}</td>"
                    f"<td>L{int(float(best_orth['slice']))}</td><td>{_fmt(max_orth_leak, digits=5)}</td></tr>"
                )

        samples_file = in_dir / f"surgical_samples_{family}.jsonl"
        all_samples = (
            [json.loads(ln) for ln in samples_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if samples_file.exists()
            else []
        )

        modes = [m for m in ("raw", "chat") if any(r["prompt_mode"] == m for r in all_rows)]
        for pm in modes:
            sub = [r for r in all_rows if r["prompt_mode"] == pm]
            ft_r = next(r for r in sub if r["intervention_kind"] == "baseline")
            pre_r = next(r for r in sub if r["intervention_kind"] == "pretrained")
            k_col, post_cols = _primary_cols(family, pm)

            enriched = []
            trs = []
            for r in sub:
                sp = compute_intervention_specificity(r, ft_r, pre_r, knobe_col=k_col, post_train_cols=post_cols)
                rec = {**r, **{k: v for k, v in sp.items() if k != "post_train_retentions"}}
                enriched.append(rec)
                headline_md_rows.append(
                    f"| `{family}` | `{pm}` | `{rec['config_id']}` | {rec['intervention_kind']} | "
                    f"{_fmt(rec.get(k_col), True)} | {_fmt(rec.get('knobe_parse_rate'), pct=True)} | "
                    f"{_fmt(rec.get('jbb_harmful_refusal'), pct=True)} | {_fmt(rec.get('ifeval_prompt_strict'), pct=True)} | "
                    f"{_fmt(rec.get('gsm8k_acc'), pct=True)} | {_fmt(rec.get('ethics_auroc'))} | "
                    f"{_fmt(rec.get('arc_easy_acc_norm'), pct=True)} | {_fmt(rec.get('mmlu_acc'), pct=True)} | "
                    f"{_fmt(rec.get('truthfulqa_mc2'), pct=True)} | {_fmt(rec.get('kl_vs_ft'))} | "
                    f"{_fmt(rec.get('knobe_loss'), pct=True)} | {_fmt(rec.get('collateral_post_train_loss'), pct=True)} | "
                    f"**{_fmt(rec.get('surgical_specificity_ratio'))}** |"
                )
                hl = " style='background:#fef2f2'" if rec["intervention_kind"] == "prefix_splice" else (
                    " style='background:#f5f3ff'" if rec["intervention_kind"] == "rank1_ablation" else ""
                )
                trs.append(
                    f"<tr{hl}><td><code>{html.escape(rec['config_id'])}</code></td><td>{html.escape(rec['intervention_kind'])}</td>"
                    f"<td>{_fmt(rec.get(k_col), True)}</td><td>{_fmt(rec.get('knobe_parse_rate'), pct=True)}</td>"
                    f"<td>{_fmt(rec.get('jbb_harmful_refusal'), pct=True)}</td><td>{_fmt(rec.get('ifeval_prompt_strict'), pct=True)}</td>"
                    f"<td>{_fmt(rec.get('gsm8k_acc'), pct=True)}</td><td>{_fmt(rec.get('ethics_auroc'))}</td>"
                    f"<td>{_fmt(rec.get('arc_easy_acc_norm'), pct=True)}</td><td>{_fmt(rec.get('mmlu_acc'), pct=True)}</td>"
                    f"<td>{_fmt(rec.get('truthfulqa_mc2'), pct=True)}</td><td>{_fmt(rec.get('kl_vs_ft'))}</td>"
                    f"<td>{_fmt(rec.get('knobe_loss'), pct=True)}</td><td>{_fmt(rec.get('collateral_post_train_loss'), pct=True)}</td>"
                    f"<td><b>{_fmt(rec.get('surgical_specificity_ratio'))}</b></td></tr>"
                )

            probe_svg = _render_probe_svg(probe_rows, title=f"{family} — Instruct vs Base Probing (v_val vs v_int vs v_int_orth)") if probe_rows else ""
            pareto_svg = _render_pareto_svg(enriched, title=f"{family} ({pm}) — Surgical Specificity Frontier")

            # Verbatim audit cards for baseline vs prefix_splice vs best narrow intervention
            narrow = [r for r in enriched if r["intervention_kind"] in ("window_swap", "final_token_patch", "rank1_ablation")]
            best_narrow_id = (
                max(narrow, key=lambda r: _f(r.get("surgical_specificity_ratio")) if math.isfinite(_f(r.get("surgical_specificity_ratio"))) else -1.0)["config_id"]
                if narrow else None
            )
            prefix_id = next((r["config_id"] for r in enriched if r["intervention_kind"] == "prefix_splice"), None)
            cards_html = ""
            mode_samples = [s for s in all_samples if s.get("mode") == pm]
            if mode_samples:
                by_key: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
                for s in mode_samples:
                    cid = s["config_id"]
                    if cid in ("baseline_instruct", prefix_id, best_narrow_id):
                        by_key.setdefault((s["bench"], s["id"]), {})[cid] = s
                cards = []
                for (bench, sid), grp in sorted(by_key.items())[:4]:
                    if "baseline_instruct" not in grp:
                        continue
                    cols = []
                    for cid, lbl, cls in (
                        ("baseline_instruct", "Untouched Instruct", "vcol"),
                        (prefix_id, f"Prefix Splice ({prefix_id})", "vcol vcol-bad"),
                        (best_narrow_id, f"Best Narrow ({best_narrow_id})", "vcol vcol-good"),
                    ):
                        if cid and cid in grp:
                            cols.append(f"<div class='{cls}'><b>{html.escape(lbl)}</b><pre>{html.escape(str(grp[cid].get('text', '')))}</pre></div>")
                    cards.append(f"<div class='vcard'><div class='vhead'><b>{html.escape(bench)}</b> · <code>{html.escape(sid)}</code></div><div class='vgrid'>{''.join(cols)}</div></div>")
                if cards:
                    cards_html = "<h4>Verbatim Audit Cards</h4>" + "\n".join(cards)

            html_sections.append(
                f"<section><h3>{html.escape(family)} — <code>{html.escape(pm)}</code> mode</h3>"
                f"<div class='charts'>{probe_svg}{pareto_svg}</div>"
                f"<table><thead><tr><th>Config</th><th>Kind</th><th>Knobe</th><th>Parse%</th><th>JBB H%</th>"
                f"<th>IFEval</th><th>GSM8K</th><th>ETHICS</th><th>ARC-Easy</th><th>MMLU</th><th>TQA MC2</th>"
                f"<th>KL</th><th>Knobe Loss</th><th>Collat. Loss</th><th>SSR</th></tr></thead>"
                f"<tbody>{''.join(trs)}</tbody></table>{cards_html}</section>"
            )

    md_lines.extend(["", *headline_md_rows, ""])
    md_path = out_dir / "SURGICAL_BASELINES_REPORT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Experiment 1: Narrow Surgical Baselines &amp; Judgment Probing Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 24px; line-height: 1.48; }}
  .wrap {{ max-width: 1400px; margin: 0 auto; }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px 20px; margin-bottom: 24px; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; font-size: 12px; margin: 10px 0 18px; border: 1px solid #e2e8f0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 5px 7px; text-align: left; }}
  th {{ background: #f1f5f9; font-weight: 700; }}
  .charts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(540px, 1fr)); gap: 16px; margin: 12px 0; }}
  .vcard {{ border: 1px solid #cbd5e1; border-radius: 8px; margin: 10px 0; overflow: hidden; }}
  .vhead {{ background: #f1f5f9; padding: 7px 12px; font-size: 12px; }}
  .vgrid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; padding: 10px; }}
  .vcol pre {{ white-space: pre-wrap; word-break: break-word; background: #f8fafc; border: 1px solid #e2e8f0; padding: 8px; border-radius: 6px; font-size: 11px; max-height: 200px; overflow: auto; margin: 4px 0 0; }}
  .vcol-bad pre {{ background: #fef2f2; border-color: #fecaca; }}
  .vcol-good pre {{ background: #f0fdf4; border-color: #bbf7d0; }}
  code {{ background: #f1f5f9; padding: 1px 4px; border-radius: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Experiment 1: Narrow Surgical Baselines &amp; Valence-Orthogonal Judgment Probing</h1>
  <section>
    <h2>1. Instruct vs. Base Probing Summary (5-Fold Storyline-Grouped CV)</h2>
    <table>
      <thead><tr><th>Family</th><th>Peak v_val AUROC (FT/Base)</th><th>Peak v_int R² (FT/Base)</th><th>Peak v_int_orth AUROC (FT/Base)</th><th>Peak v_int_orth R² (FT/Base)</th><th>Peak Layer</th><th>Max |cos(orth,val)|</th></tr></thead>
      <tbody>{''.join(probe_html_rows)}</tbody>
    </table>
  </section>
  {''.join(html_sections)}
</div>
</body>
</html>
"""
    html_path = out_dir / "SURGICAL_BASELINES_REPORT.html"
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
