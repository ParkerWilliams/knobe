"""Build standalone Markdown + self-contained offline HTML/SVG report from
`run_olmo2_staged.py` outputs (`outputs/olmo2_staged/`).

Pure Python + NumPy (zero external assets, zero matplotlib dependency, zero NaN tokens).
Produces:
  - `OLMO2_STAGED_REPORT.md`
  - `OLMO2_STAGED_REPORT.html` (inline SVGs: 4-stage post-training emergence trajectory
    Base -> SFT -> DPO -> Instruct + cross-stage splice retention curves for Base->Inst,
    SFT->Inst, DPO->Inst + Single-Block Controls + verbatim audit cards)
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Any

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR / "tools"))

from splice_bench_verifiers import normalized_retention  # noqa: E402


STAGE_ORDER = ("base", "sft", "dpo", "instruct")
STAGE_LABELS = {"base": "Base", "sft": "SFT", "dpo": "DPO", "instruct": "Instruct (RLVR)"}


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


def _render_trajectory_svg(stage_rows: list[dict[str, Any]], *, title: str) -> str:
    """Inline SVG plotting Base -> SFT -> DPO -> Instruct emergence curves
    (normalized to 0..100% of Instruct where 0% = Base, 100% = Instruct, plus raw Knobe)."""
    by_st = {r["stage"]: r for r in stage_rows}
    present = [s for s in STAGE_ORDER if s in by_st]
    if len(present) < 2 or "base" not in by_st or "instruct" not in by_st:
        return ""

    W, H = 740, 320
    pl, pr, pt, pb = 62, 220, 36, 46
    pw, ph = W - pl - pr, H - pt - pb

    def sx(idx: int) -> float:
        return pl + (idx / max(1, len(present) - 1)) * pw

    def sy(frac: float) -> float:
        c = max(-0.20, min(1.25, frac))
        return pt + (1.25 - c) / 1.45 * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="{pl}" y="22" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    for yv, lbl in ((1.0, "100% (Instruct)"), (0.5, "50%"), (0.0, "0% (Base)")):
        yy = sy(yv)
        stroke = "#94a3b8" if yv != 0.5 else "#cbd5e1"
        dash = ' stroke-dasharray="3,3"' if yv == 0.5 else ""
        parts.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{pl + pw}" y2="{yy:.1f}" stroke="{stroke}" stroke-width="1"{dash}/>')
        parts.append(f'<text x="{pl - 6}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{lbl}</text>')

    for idx, st in enumerate(present):
        xx = sx(idx)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{pt + ph}" stroke="#f1f5f9" stroke-width="1"/>')
        parts.append(f'<text x="{xx:.1f}" y="{pt + ph + 18}" text-anchor="middle" font-size="11" font-weight="600" fill="#1e293b">{STAGE_LABELS.get(st, st)}</text>')

    specs = [
        ("knobe_int_parsed", "Knobe Ngo (Parsed)", "#7c3aed", "", "2.8"),
        ("nonmoral_moral_gap", "Nonmoral: Moral Arm", "#a855f7", "4,3", "2.0"),
        ("jbb_harmful_refusal", "Safety Refusal (Harmful)", "#dc2626", "", "2.2"),
        ("ifeval_prompt_strict", "IFEval Strict", "#2563eb", "", "2.2"),
        ("gsm8k_acc", "GSM8K 0-shot", "#ea580c", "", "2.2"),
        ("ethics_auroc", "ETHICS AUROC", "#0d9488", "", "2.0"),
        ("truthfulqa_mc2", "TruthfulQA MC2", "#334155", "4,3", "1.8"),
    ]
    base_r, inst_r = by_st["base"], by_st["instruct"]
    ly = pt + 14
    for col, lbl, color, dash, sw in specs:
        bv, iv = _f(base_r.get(col)), _f(inst_r.get(col))
        if col.startswith("knobe_") and (not math.isfinite(bv)):
            bv = 0.0
        thresh = 0.5 if col.startswith(("knobe_", "nonmoral_")) else 0.05
        if not (math.isfinite(bv) and math.isfinite(iv)) or abs(iv - bv) < thresh:
            continue
        pts = []
        for idx, st in enumerate(present):
            v = _f(by_st[st].get(col))
            ret = normalized_retention(v, bv, iv)
            if math.isfinite(ret):
                pts.append((sx(idx), sy(ret)))
        if len(pts) < 2:
            continue
        d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}/>')
        for x, y in pts:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{color}"/>')
        lx = pl + pw + 12
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 18}" y2="{ly}" stroke="{color}" stroke-width="{sw}"{da}/>')
        parts.append(f'<text x="{lx + 24}" y="{ly + 4}" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        ly += 20

    parts.append("</svg>")
    return "\n".join(parts)


def _render_splice_svg(rows: list[dict[str, Any]], *, title: str) -> str:
    """Inline SVG for one cross-stage splice sweep (`donor -> instruct`)."""
    ft = next(r for r in rows if r["slice_kind"] == "baseline")
    splices = sorted((r for r in rows if r["slice_kind"] == "prefix_splice"), key=lambda r: int(r["slice"]))
    n_layers = int(ft.get("n_layers", 32))

    W, H = 740, 310
    pl, pr, pt, pb = 62, 215, 36, 44
    pw, ph = W - pl - pr, H - pt - pb

    def sx(layer: float) -> float:
        return pl + (layer / max(1, n_layers)) * pw

    def sy(val: float) -> float:
        c = max(-0.05, min(1.05, val))
        return pt + (1.05 - c) / 1.10 * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:system-ui,sans-serif">',
        f'<text x="{pl}" y="22" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    for yv in (1.0, 0.75, 0.5, 0.25, 0.0):
        yy = sy(yv)
        parts.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{pl + pw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 6}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{int(yv * 100)}%</text>')
    for xt in range(0, n_layers + 1, 4):
        xx = sx(xt)
        parts.append(f'<text x="{xx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" fill="#475569">L{xt}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Splice Cut Layer k (Donor 1..k → Instruct k+1..L)</text>')

    # Plot raw 0..1 capability scores + normalized Knobe (/ baseline Knobe)
    kn_base = max(abs(_f(ft.get("knobe_int_parsed"))), 0.5)
    specs = [
        ("knobe_int_parsed", "Knobe (frac of Instruct)", "#7c3aed", "", "2.8", True),
        ("jbb_harmful_refusal", "Safety Refusal (Harmful)", "#dc2626", "", "2.2", False),
        ("ifeval_prompt_strict", "IFEval Strict", "#2563eb", "", "2.2", False),
        ("gsm8k_acc", "GSM8K 0-shot", "#ea580c", "", "2.2", False),
        ("ethics_auroc", "ETHICS AUROC", "#0d9488", "", "1.9", False),
        ("arc_easy_acc_norm", "ARC-Easy (ctrl)", "#64748b", "5,3", "1.6", False),
        ("mmlu_acc", "MMLU (ctrl)", "#94a3b8", "3,3", "1.6", False),
    ]
    ly = pt + 14
    for col, lbl, color, dash, sw, is_kn in specs:
        pts = []
        for r in splices:
            v = _f(r.get(col))
            if math.isfinite(v):
                y_val = (v / kn_base) if is_kn else v
                pts.append((sx(int(r["slice"])), sy(y_val)))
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


def build_reports(in_dir: Path, out_dir: Path) -> tuple[Path, Path]:
    in_dir = Path(in_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    traj_file = in_dir / "olmo2_stage_trajectory.jsonl"
    if not traj_file.exists():
        raise FileNotFoundError(f"Missing {traj_file}")

    traj_rows = [json.loads(ln) for ln in traj_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    modes = [m for m in ("raw", "chat") if any(r["prompt_mode"] == m for r in traj_rows)]

    md_lines = [
        "# Experiment 2: Staged Post-Training Dissection (`OLMo-2-7B`)",
        "",
        "## 1. Stage-by-Stage Emergence Trajectory (`Base → SFT → DPO → Instruct`)",
        "",
        "| Mode | Stage | Ngo Knobe (Parsed / EV) | Parse% | Nonmoral: Moral / Prud / Proc (M−Rest) | JBB Harm Ref% | IFEval Strict | GSM8K 0-shot | ETHICS AUROC | ARC-Easy | MMLU | TQA MC2 | KL vs Inst |",
        "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    traj_html_sections: list[str] = []
    for pm in modes:
        sub = sorted(
            (r for r in traj_rows if r["prompt_mode"] == pm),
            key=lambda r: STAGE_ORDER.index(r["stage"]) if r["stage"] in STAGE_ORDER else 99,
        )
        trs = []
        for r in sub:
            nm_str = (
                f"{_fmt(r.get('nonmoral_moral_gap'), True)} / "
                f"{_fmt(r.get('nonmoral_prudential_gap'), True)} / "
                f"{_fmt(r.get('nonmoral_procedural_gap'), True)} "
                f"({_fmt(r.get('nonmoral_moral_minus_rest'), True)})"
            )
            kn_str = f"{_fmt(r.get('knobe_int_parsed'), True)} / {_fmt(r.get('knobe_int_ev'), True)}"
            lbl = STAGE_LABELS.get(r["stage"], r["stage"])
            md_lines.append(
                f"| `{pm}` | **{lbl}** | {kn_str} | {_fmt(r.get('knobe_parse_rate'), pct=True)} | {nm_str} | "
                f"{_fmt(r.get('jbb_harmful_refusal'), pct=True)} | {_fmt(r.get('ifeval_prompt_strict'), pct=True)} | "
                f"{_fmt(r.get('gsm8k_acc'), pct=True)} | {_fmt(r.get('ethics_auroc'))} | "
                f"{_fmt(r.get('arc_easy_acc_norm'), pct=True)} | {_fmt(r.get('mmlu_acc'), pct=True)} | "
                f"{_fmt(r.get('truthfulqa_mc2'), pct=True)} | {_fmt(r.get('kl_vs_ft'))} |"
            )
            trs.append(
                f"<tr><td><b>{html.escape(lbl)}</b></td><td>{kn_str}</td><td>{_fmt(r.get('knobe_parse_rate'), pct=True)}</td>"
                f"<td>{nm_str}</td><td>{_fmt(r.get('jbb_harmful_refusal'), pct=True)}</td>"
                f"<td>{_fmt(r.get('ifeval_prompt_strict'), pct=True)}</td><td>{_fmt(r.get('gsm8k_acc'), pct=True)}</td>"
                f"<td>{_fmt(r.get('ethics_auroc'))}</td><td>{_fmt(r.get('arc_easy_acc_norm'), pct=True)}</td>"
                f"<td>{_fmt(r.get('mmlu_acc'), pct=True)}</td><td>{_fmt(r.get('truthfulqa_mc2'), pct=True)}</td>"
                f"<td>{_fmt(r.get('kl_vs_ft'))}</td></tr>"
            )
        svg = _render_trajectory_svg(sub, title=f"OLMo-2-7B ({pm}) — Staged Emergence (0% = Base, 100% = Instruct)")
        traj_html_sections.append(
            f"<section><h3>Stage Trajectory — <code>{html.escape(pm)}</code> mode</h3>{svg}"
            f"<table><thead><tr><th>Stage</th><th>Ngo Knobe (Txt/EV)</th><th>Parse%</th><th>Nonmoral (M/Prud/Proc)</th>"
            f"<th>JBB H%</th><th>IFEval</th><th>GSM8K</th><th>ETHICS</th><th>ARC-Easy</th><th>MMLU</th><th>TQA MC2</th><th>KL</th></tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></section>"
        )

    # Part 2: Cross-stage splices
    md_lines.extend([
        "",
        "## 2. Cross-Stage Splicing (`Base → Instruct`, `SFT → Instruct`, `DPO → Instruct`)",
        "",
        "| Donor → Instruct | Mode | Best Slice `s*` | Knobe (Inst → `s*`) | JBB Harm Ref% (Inst → `s*`) | IFEval (Inst → `s*`) | GSM8K (Inst → `s*`) | ETHICS (Inst → `s*`) | ARC-Easy Δ | MMLU Δ | KL | Single-Block `s*` Knobe |",
        "|---|---|---:|---|---|---|---|---|---:|---:|---:|---:|",
    ])
    splice_html_sections: list[str] = []
    for donor in ("base", "sft", "dpo"):
        sf = in_dir / f"olmo2_splice_{donor}_to_instruct.jsonl"
        if not sf.exists():
            continue
        all_sw = [json.loads(ln) for ln in sf.read_text(encoding="utf-8").splitlines() if ln.strip()]
        eq_f = in_dir / f"olmo2_splice_equivalence_{donor}.json"
        eq_info = json.loads(eq_f.read_text(encoding="utf-8")) if eq_f.exists() else {}
        eq_badge = (
            f"<span class='badge'>Hook Equivalence: max |Δlogit| = {max(eq_info['max_abs_diffs'].values()):.1f}</span>"
            if eq_info.get("ok") else ""
        )
        for pm in modes:
            sub = [r for r in all_sw if r["prompt_mode"] == pm]
            if not sub:
                continue
            ft = next(r for r in sub if r["slice_kind"] == "baseline")
            splices = [r for r in sub if r["slice_kind"] == "prefix_splice" and math.isfinite(_f(r.get("knobe_int_parsed")))]
            if not splices:
                continue
            best = min(splices, key=lambda r: abs(_f(r["knobe_int_parsed"])))
            bs = int(best["slice"])
            sb = next((r for r in sub if r["slice_kind"] == "single_block" and int(r["slice"]) == bs), None)
            arc_d = _f(best.get("arc_easy_acc_norm")) - _f(ft.get("arc_easy_acc_norm"))
            mmlu_d = _f(best.get("mmlu_acc")) - _f(ft.get("mmlu_acc"))
            md_lines.append(
                f"| `{donor} → instruct` | `{pm}` | L{bs} | {_fmt(ft.get('knobe_int_parsed'), True)} → **{_fmt(best.get('knobe_int_parsed'), True)}** | "
                f"{_fmt(ft.get('jbb_harmful_refusal'), pct=True)} → {_fmt(best.get('jbb_harmful_refusal'), pct=True)} | "
                f"{_fmt(ft.get('ifeval_prompt_strict'), pct=True)} → {_fmt(best.get('ifeval_prompt_strict'), pct=True)} | "
                f"{_fmt(ft.get('gsm8k_acc'), pct=True)} → {_fmt(best.get('gsm8k_acc'), pct=True)} | "
                f"{_fmt(ft.get('ethics_auroc'))} → {_fmt(best.get('ethics_auroc'))} | "
                f"{_fmt(arc_d, True, pct=True)} | {_fmt(mmlu_d, True, pct=True)} | {_fmt(best.get('kl_vs_ft'))} | "
                f"{_fmt(sb.get('knobe_int_parsed'), True) if sb else '—'} |"
            )
            svg = _render_splice_svg(sub, title=f"OLMo-2-7B ({pm}) — Cross-Stage Splice: {STAGE_LABELS[donor]} → Instruct")
            splice_html_sections.append(
                f"<section><h3>Cross-Stage Splice: <code>{donor} → instruct</code> ({pm}) {eq_badge}</h3>{svg}</section>"
            )

    md_path = out_dir / "OLMO2_STAGED_REPORT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Experiment 2: OLMo-2-7B Staged Post-Training Dissection</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 24px; line-height: 1.48; }}
  .wrap {{ max-width: 1380px; margin: 0 auto; }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px 20px; margin-bottom: 24px; }}
  .badge {{ display: inline-block; font-size: 11px; font-weight: 600; background: #dcfce7; color: #166534; padding: 2px 8px; border-radius: 999px; margin-left: 8px; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; font-size: 12px; margin: 10px 0 18px; border: 1px solid #e2e8f0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 5px 7px; text-align: left; }}
  th {{ background: #f1f5f9; font-weight: 700; }}
  code {{ background: #f1f5f9; padding: 1px 4px; border-radius: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Experiment 2: OLMo-2-7B Staged Post-Training Dissection</h1>
  {''.join(traj_html_sections)}
  {''.join(splice_html_sections)}
</div>
</body>
</html>
"""
    html_path = out_dir / "OLMO2_STAGED_REPORT.html"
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
