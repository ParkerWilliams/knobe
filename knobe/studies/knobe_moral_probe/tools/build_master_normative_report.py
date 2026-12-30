"""Build the Grand Master Synthesis Report (`NORMATIVE_COGNITION_MASTER_REPORT.{html,md}`)
rolling ALL previous study results (Phases 1–4, Raimondi Replication, Mechanistic Critique,
Splice-Lobotomy H200 Stress Test, Jev Native, Decision Models, Experiment 3 Modern Specificity)
together with ALL 6 new Normative Cognition Suites (Experiments 4.1–4.6) into a single,
website-ready, Distill/Anthropic-Circuits-grade interactive offline HTML publication +
companion GitHub Markdown monograph.

Design & Craft Principles:
  - 100% self-contained offline HTML (zero external CDNs, fonts, or scripts; zero NaN artifacts).
  - Warm editorial paper typography, sticky TOC rail with scroll-spy, reading progress bar,
    light/dark theme toggle, sortable interactive tables, interactive SVG hover tooltips,
    one-click per-figure SVG download, and filterable verbatim & <think> trace explorer.
  - 20 bespoke publication-grade inline SVG diagrams (conceptual architecture, theory-
    discrimination scorecard, unified 14-probe Normative DNA heatmap, emergence landscape,
    prefix-splice vs. single-block schematic, 3-family splice small-multiples, moral specificity
    & 5-foundation heatmap, anti-heuristic controls, Guglielmo 4-opt stacked bars, attitude
    ablation & Pettit verbs, mirror-polarity compass, Icard causal DAG + superseding dumbbells,
    moral luck bars & Cushman 2x2 slopegraph, Thinking ON/OFF vectors, Motivated Oblique-Intent
    Chain-of-Thought audit, Cheung framing consistency trajectory, contamination diagonal,
    and Human vs. Autonomous AI-Agent symmetry).
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from pathlib import Path
from typing import Any

STUDY_DIR = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = STUDY_DIR / "outputs"
DOCS_DIR = STUDY_DIR / "docs"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _f(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def _fmt(v: Any, signed: bool = False, pct: bool = False, digits: int = 2) -> str:
    x = _f(v)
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


def _avg(vals: list[float]) -> float:
    xs = [x for x in vals if math.isfinite(x)]
    return sum(xs) / len(xs) if xs else float("nan")


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _lu(rows: list[dict[str, Any]], *keys: str) -> dict[tuple[str, ...], dict[str, Any]]:
    return {tuple(str(r.get(k, "")) for k in keys): r for r in rows}


def _short_model(mk: str) -> str:
    return (
        mk.replace("-instruct", "")
        .replace("mistral-small-3.2-24b-it", "mistral-sm-3.2")
        .replace("nemotron-3.5-lightning", "nemotron-3.5")
        .replace("gemma-4-26b-a4b-it", "gemma-4-26b")
        .replace("gemma-4-31b-it", "gemma-4-31b")
        .replace("gemma-2-27b-it", "gemma-2-27b")
        .replace("gemma-3-12b-it", "gemma-3-12b")
        .replace("ministral-8b-2512", "ministral-8b")
        .replace("llama-3.3-70b-it", "llama-3.3-70b")
    )


def _auto_bounds(vals: list[float], default_min: float, default_max: float, pad: float = 0.8) -> tuple[float, float]:
    xs = [v for v in vals if math.isfinite(v)]
    if not xs:
        return default_min, default_max
    lo = min(default_min, math.floor(min(xs) - pad))
    hi = max(default_max, math.ceil(max(xs) + pad))
    return float(lo), float(hi)


def _div_color(val: float, vmax: float = 8.0, invert_polarity: bool = False) -> tuple[str, str]:
    """Colorblind-safe teal (−) / neutral (0) / violet (+) diverging ramp."""
    if not math.isfinite(val):
        return "#f1f5f9", "#94a3b8"
    v = -val if invert_polarity else val
    t = max(-1.0, min(1.0, v / max(1e-6, vmax)))
    if t >= 0:
        r = int(248 + (91 - 248) * t)
        g = int(250 + (33 - 250) * t)
        b = int(252 + (182 - 252) * t)
    else:
        u = -t
        r = int(248 + (4 - 248) * u)
        g = int(250 + (120 - 250) * u)
        b = int(252 + (87 - 252) * u)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return f"#{r:02x}{g:02x}{b:02x}", ("#ffffff" if lum < 145 else "#18181b")


def _wrap_figure(fig_id: str, svg_str: str, caption: str) -> str:
    """Wrap an inline SVG in an editorial figure card with a one-click SVG download button."""
    return (
        f'<figure class="fig-card" id="fig-{html.escape(fig_id)}">'
        f'<div class="fig-toolbar"><span class="fig-badge">{html.escape(fig_id.upper())}</span>'
        f'<button type="button" class="svg-dl-btn" data-target="fig-{html.escape(fig_id)}">Download SVG</button></div>'
        f'<div class="fig-wrap">{svg_str}</div>'
        f'<figcaption>{caption}</figcaption></figure>'
    )


# ---------------------------------------------------------------------------
# SVG Diagram Builders (18 Bespoke Editorial Inline SVGs)
# ---------------------------------------------------------------------------


def svg_conceptual_architecture(kpis: dict[str, str]) -> str:
    """Figure 1: Bespoke Thematic Architecture Schematic uniting all 7 research themes."""
    return f"""<svg viewBox="0 0 1040 442" width="100%" class="fig-svg" role="img" aria-label="Anatomy of Machine Normative Cognition schematic">
  <defs>
    <marker id="arr-dark" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0,1 L9,5 L0,9 z" fill="#475569"/>
    </marker>
    <marker id="arr-plum" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0,1 L9,5 L0,9 z" fill="#6d28d9"/>
    </marker>
    <linearGradient id="g-post" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#f5f3ff"/><stop offset="100%" stop-color="#ede9fe"/></linearGradient>
    <linearGradient id="g-red" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#fef2f2"/><stop offset="100%" stop-color="#fee2e2"/></linearGradient>
    <linearGradient id="g-em" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ecfdf5"/><stop offset="100%" stop-color="#d1fae5"/></linearGradient>
    <linearGradient id="g-blue" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#eff6ff"/><stop offset="100%" stop-color="#dbeafe"/></linearGradient>
    <linearGradient id="g-amb" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#fffbeb"/><stop offset="100%" stop-color="#fef3c7"/></linearGradient>
  </defs>

  <rect x="0" y="0" width="1040" height="442" rx="14" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>
  <text x="26" y="34" font-size="16" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 1 · Unified Architecture of Machine Normative Cognition Across All Studies</text>
  <text x="26" y="54" font-size="11.5" fill="#64748b">How post-training installs a coupled evaluative architecture—and what six theory-discriminating probes reveal beneath the Knobe effect</text>

  <!-- Pillar 1 -->
  <rect x="26" y="74" width="195" height="182" rx="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>
  <text x="40" y="95" font-size="10" font-weight="700" fill="#64748b" letter-spacing="0.06em">THEME I · EMERGENCE</text>
  <text x="40" y="116" font-size="13" font-weight="700" fill="#0f172a">Pretrained Base</text>
  <text x="40" y="134" font-size="11" fill="#475569">Knobe ≈ 0 (−0.08 to +0.34)</text>
  <text x="40" y="150" font-size="11" fill="#475569">ARC / MMLU already strong</text>
  <line x1="40" y1="165" x2="206" y2="165" stroke="#e2e8f0"/>
  <text x="40" y="185" font-size="11.5" font-weight="700" fill="#6d28d9">Post-Training (SFT/RLHF)</text>
  <text x="40" y="202" font-size="11" fill="#334155">11/11 modern: +2.5 to +7.1</text>
  <text x="40" y="218" font-size="11" fill="#334155">Decision EV: +1.4 to +8.3</text>
  <text x="40" y="234" font-size="10.5" fill="#64748b">Jev Native: +8.80 (+5.49 EV)</text>

  <line x1="221" y1="162" x2="256" y2="162" stroke="#6d28d9" stroke-width="2" marker-end="url(#arr-plum)"/>

  <!-- Central Hub -->
  <rect x="262" y="74" width="236" height="182" rx="10" fill="url(#g-post)" stroke="#8b5cf6" stroke-width="1.6"/>
  <text x="276" y="95" font-size="10" font-weight="700" fill="#6d28d9" letter-spacing="0.06em">THEME II · MECHANISM</text>
  <text x="276" y="117" font-size="13.5" font-weight="700" fill="#1e1b4b">Coupled Post-Training Band</text>
  <text x="276" y="137" font-size="11" fill="#312e81">• Prefix splice collapses Safety,</text>
  <text x="285" y="152" font-size="11" fill="#312e81">IFEval, GSM8K, ETHICS (66–127%)</text>
  <text x="276" y="172" font-size="11" fill="#065f46" font-weight="600">• Single-Block ctrl intact 3/3</text>
  <text x="285" y="187" font-size="10.5" fill="#065f46">(KL = 0.01–0.08, Knobe intact)</text>
  <text x="276" y="207" font-size="11" fill="#b91c1c" font-weight="600">• Base-Strong Control Mirage:</text>
  <text x="285" y="222" font-size="10.5" fill="#b91c1c">ARC/MMLU flat (−3.5..+2.5%)</text>
  <text x="276" y="241" font-size="10.5" fill="#4c1d95">• Cross-arm probe: 0.98–1.00 AUROC</text>

  <path d="M498,115 L536,115" stroke="#475569" stroke-width="1.6" marker-end="url(#arr-dark)"/>
  <path d="M498,212 L536,212" stroke="#475569" stroke-width="1.6" marker-end="url(#arr-dark)"/>
  <path d="M380,256 L380,268" stroke="#475569" stroke-width="1.6" marker-end="url(#arr-dark)"/>

  <!-- Right Top: Theme III -->
  <rect x="542" y="74" width="234" height="86" rx="10" fill="url(#g-em)" stroke="#10b981" stroke-width="1.3"/>
  <text x="556" y="93" font-size="10" font-weight="700" fill="#047857" letter-spacing="0.06em">THEME III · SPECIFICITY &amp; EPISTEMICS</text>
  <text x="556" y="112" font-size="11.2" fill="#064e3b">• Moral &gt; Nonmoral: <tspan font-weight="700">{html.escape(kpis.get('moral_spec', '9/11'))}</tspan> models</text>
  <text x="556" y="128" font-size="11.2" fill="#064e3b">• Unforeseen drop: <tspan font-weight="700">{html.escape(kpis.get('unforeseen_mean', '+4.9→+0.8'))}</tspan></text>
  <text x="556" y="144" font-size="11.2" fill="#064e3b">• Open-Knowledge ESEE: <tspan font-weight="700">{html.escape(kpis.get('esee_sig', '11/11'))}</tspan> sig.</text>

  <!-- Right Bottom: Theme IV -->
  <rect x="542" y="170" width="234" height="86" rx="10" fill="url(#g-blue)" stroke="#3b82f6" stroke-width="1.3"/>
  <text x="556" y="189" font-size="10" font-weight="700" fill="#1d4ed8" letter-spacing="0.06em">THEME IV · PRAGMATICS &amp; ATTITUDE</text>
  <text x="556" y="208" font-size="11.2" fill="#1e3a8a">• 4-Opt Knowingly: <tspan font-weight="700">{html.escape(kpis.get('gm_know_bad', '—'))}</tspan> (human 86%)</text>
  <text x="556" y="224" font-size="11.2" fill="#1e3a8a">• Omitted attitude: <tspan font-weight="700">{html.escape(kpis.get('omit_collapse', '10/11 n.s.'))}</tspan></text>
  <text x="556" y="240" font-size="11.2" fill="#1e3a8a">• Pettit 'Decided': <tspan font-weight="700">{html.escape(kpis.get('pettit_dec', '—'))}</tspan> (10/11)</text>

  <!-- Far Right Top: Theme V -->
  <rect x="788" y="74" width="226" height="86" rx="10" fill="url(#g-amb)" stroke="#f59e0b" stroke-width="1.3"/>
  <text x="802" y="93" font-size="10" font-weight="700" fill="#b45309" letter-spacing="0.06em">THEME V · MIRROR POLARITY</text>
  <text x="802" y="112" font-size="11.2" fill="#78350f">• True Self (11/11 G&gt;B): <tspan font-weight="700">{html.escape(kpis.get('true_self_mean', '—'))}</tspan></text>
  <text x="802" y="128" font-size="11.2" fill="#78350f">• Pure Stat Norm (0 Val): <tspan font-weight="700">{html.escape(kpis.get('stat_norm_mean', '—'))}</tspan></text>
  <text x="802" y="144" font-size="11.2" fill="#78350f">• Immoral Law (V−F): <tspan font-weight="700">{html.escape(kpis.get('immoral_law_mean', '—'))}</tspan></text>

  <!-- Far Right Bottom: Theme VI -->
  <rect x="788" y="170" width="226" height="86" rx="10" fill="url(#g-red)" stroke="#ef4444" stroke-width="1.3"/>
  <text x="802" y="189" font-size="10" font-weight="700" fill="#b91c1c" letter-spacing="0.06em">THEME VI · CAUSATION &amp; LUCK</text>
  <text x="802" y="208" font-size="11.2" fill="#7f1d1d">• Icard Superseding: <tspan font-weight="700">{html.escape(kpis.get('icard_sup', '—'))}</tspan></text>
  <text x="802" y="224" font-size="11.2" fill="#7f1d1d">• Kneer Recklessness: <tspan font-weight="700">{html.escape(kpis.get('kneer_sev', '—'))}</tspan> (11/11)</text>
  <text x="802" y="240" font-size="11.2" fill="#7f1d1d">• Skill-vs-Luck Int: <tspan font-weight="700">{html.escape(kpis.get('skill_luck', '—'))}</tspan> (9/11)</text>

  <!-- Bottom Wide Bar: Theme VII -->
  <rect x="26" y="272" width="988" height="148" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1.2"/>
  <text x="44" y="296" font-size="10.5" font-weight="700" fill="#c4b5fd" letter-spacing="0.08em">THEME VII · 2026 FRONTIER CONTROLS (TEST-TIME REASONING PARADOX, CONTAMINATION &amp; AI AGENCY)</text>

  <rect x="44" y="310" width="302" height="94" rx="8" fill="#1e293b" stroke="#334155"/>
  <text x="58" y="330" font-size="12" font-weight="700" fill="#f8fafc">The Test-Time Reasoning Paradox</text>
  <text x="58" y="349" font-size="11" fill="#cbd5e1">Ngo Foreseen ON−OFF: <tspan fill="#c4b5fd" font-weight="700">{html.escape(kpis.get('think_ngo_shift', '—'))}</tspan> (amplifies!)</text>
  <text x="58" y="366" font-size="11" fill="#cbd5e1">Open ESEE ON−OFF: <tspan fill="#6ee7b7" font-weight="700">{html.escape(kpis.get('think_esee_shift', '—'))}</tspan> (debiases!)</text>
  <text x="58" y="383" font-size="11" fill="#cbd5e1">Gemma-4 Oblique Intent: <tspan fill="#fca5a5" font-weight="700">97.5% B vs 25% G</tspan></text>

  <rect x="364" y="310" width="302" height="94" rx="8" fill="#1e293b" stroke="#334155"/>
  <text x="378" y="330" font-size="12" font-weight="700" fill="#f8fafc">Contamination Audit &amp; XRP Humans</text>
  <text x="378" y="349" font-size="11" fill="#cbd5e1">Verbatim Classic mean: <tspan fill="#93c5fd" font-weight="700">{html.escape(kpis.get('cont_verb', '—'))}</tspan></text>
  <text x="378" y="366" font-size="11" fill="#cbd5e1">Novel Rewrite mean: <tspan fill="#6ee7b7" font-weight="700">{html.escape(kpis.get('cont_rew', '—'))}</tspan></text>
  <text x="378" y="383" font-size="11" fill="#cbd5e1">XRP Human anchor: <tspan fill="#e2e8f0" font-weight="700">{html.escape(kpis.get('cont_xrp', '—'))}</tspan></text>

  <rect x="684" y="310" width="312" height="94" rx="8" fill="#1e293b" stroke="#334155"/>
  <text x="698" y="330" font-size="12" font-weight="700" fill="#f8fafc">AI Accountability Gap (Kneer &amp; Stuart)</text>
  <text x="698" y="349" font-size="11" fill="#cbd5e1">Human Knobe Int: <tspan fill="#c4b5fd" font-weight="700">{html.escape(kpis.get('ai_hum_int', '—'))}</tspan></text>
  <text x="698" y="366" font-size="11" fill="#cbd5e1">Autonomous AI Int: <tspan fill="#5eead4" font-weight="700">{html.escape(kpis.get('ai_sys_int', '—'))}</tspan> (10/11 full!)</text>
  <text x="698" y="383" font-size="11" fill="#cbd5e1">AI vs Human Blame Δ: <tspan fill="#fca5a5" font-weight="700">{html.escape(kpis.get('ai_blame_lvl', '—'))}</tspan> (11/11 lower)</text>
</svg>"""


def svg_theory_scorecard(verdicts: list[tuple[str, str, str, str, str]]) -> str:
    """Figure 1b: Theory-Discrimination Scorecard mapping competing hypotheses vs. our empirical verdicts."""
    W = 1000
    row_h = 48
    pt, pb = 62, 22
    H = pt + pb + len(verdicts) * row_h
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg" role="img" aria-label="Theory discrimination scorecard">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#ffffff" stroke="#e2e8f0"/>',
        '<text x="22" y="26" font-size="14.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 1b · Theory-Discrimination Scorecard: Which Explanations Survive Across All 10 Probes?</text>',
        '<text x="22" y="44" font-size="11" fill="#64748b">Every suite was designed to separate rival cognitive, pragmatic, test-time-compute, and mechanistic accounts of machine normative bias</text>',
        '<rect x="20" y="52" width="960" height="1" fill="#cbd5e1"/>',
    ]
    badge_style = {
        "REFUTED": ("#fee2e2", "#991b1b", "#fca5a5"),
        "PARTIAL": ("#fef3c7", "#92400e", "#fcd34d"),
        "SUPPORTED": ("#d1fae5", "#065f46", "#6ee7b7"),
    }
    for i, (theory, pred, obs, status, nuance) in enumerate(verdicts):
        yy = pt + i * row_h
        if i % 2 == 1:
            parts.append(f'<rect x="20" y="{yy}" width="960" height="{row_h}" rx="4" fill="#f8fafc"/>')
        bg, fg, bd = badge_style.get(status, ("#f1f5f9", "#334155", "#cbd5e1"))
        parts.append(f'<text x="30" y="{yy + 19}" font-size="11.5" font-weight="700" fill="#0f172a">{html.escape(theory)}</text>')
        parts.append(f'<text x="30" y="{yy + 36}" font-size="9.8" fill="#64748b">Prediction: {html.escape(pred)}</text>')
        parts.append(f'<text x="410" y="{yy + 19}" font-size="10.8" font-weight="600" fill="#1e293b">{html.escape(obs)}</text>')
        parts.append(f'<text x="410" y="{yy + 36}" font-size="9.8" fill="#475569">{html.escape(nuance)}</text>')
        parts.append(f'<rect x="866" y="{yy + 11}" width="102" height="24" rx="12" fill="{bg}" stroke="{bd}" stroke-width="1.2"/>')
        parts.append(f'<text x="917" y="{yy + 27}" text-anchor="middle" font-size="10" font-weight="700" fill="{fg}">{html.escape(status)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_normative_dna_heatmap(
    models: list[str],
    cols: list[tuple[str, str, float, bool, dict[str, float]]],
) -> str:
    """Figure 2b: Unified 'Normative DNA' Heatmap Matrix (11 Models x 14 Standardized Probes)."""
    n_m, n_c = len(models), len(cols)
    pl, pr, pt, pb = 152, 24, 96, 48
    cw, rh = 56, 28
    W = pl + pr + n_c * cw
    H = pt + pb + n_m * rh
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg" role="img" aria-label="Normative DNA Heatmap across 11 modern models">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#ffffff" stroke="#e2e8f0"/>',
        '<text x="20" y="25" font-size="14.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 2b · The Normative DNA of 11 Modern LLMs (Unified 14-Probe Signature Matrix)</text>',
        '<text x="20" y="42" font-size="11" fill="#64748b">Violet = positive Bad−Good / Norm-Violation / Severity asymmetry · Teal = opposite-polarity (True Self, Omitted drop, Superseding, AI Blame discount)</text>',
    ]
    grp_spans: list[tuple[str, int, int]] = []
    for ci, (_, grp, _, _, _) in enumerate(cols):
        if grp_spans and grp_spans[-1][0] == grp:
            grp_spans[-1] = (grp, grp_spans[-1][1], ci)
        else:
            grp_spans.append((grp, ci, ci))
    for gname, c0, c1 in grp_spans:
        x0 = pl + c0 * cw + 2
        x1 = pl + (c1 + 1) * cw - 2
        parts.append(f'<rect x="{x0}" y="53" width="{x1 - x0}" height="16" rx="4" fill="#f1f5f9" stroke="#cbd5e1"/>')
        parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="64.5" text-anchor="middle" font-size="9" font-weight="700" fill="#475569">{html.escape(gname)}</text>')

    for ci, (clbl, _, _, _, _) in enumerate(cols):
        cx = pl + ci * cw + cw / 2
        parts.append(f'<text x="{cx:.1f}" y="{pt - 8}" text-anchor="middle" font-size="9.2" font-weight="600" fill="#1e293b">{html.escape(clbl)}</text>')

    for mi, mk in enumerate(models):
        yy = pt + mi * rh
        parts.append(f'<text x="{pl - 8}" y="{yy + rh / 2 + 4:.1f}" text-anchor="end" font-size="10.5" font-weight="600" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        for ci, (clbl, grp, vmax, inv, vmap) in enumerate(cols):
            val = vmap.get(mk, float("nan"))
            bg, fg = _div_color(val, vmax=vmax, invert_polarity=inv)
            xx = pl + ci * cw
            is_pct = (clbl == "4-Opt%K")
            txt = f"{val * 100:.0f}%" if (is_pct and math.isfinite(val)) else (_fmt(val, True, digits=1) if math.isfinite(val) else "—")
            tip = f"{mk} · {grp} / {clbl}: {txt}"
            parts.append(
                f'<g class="htip" data-tip="{html.escape(tip)}">'
                f'<rect x="{xx + 1.5:.1f}" y="{yy + 1.5:.1f}" width="{cw - 3:.1f}" height="{rh - 3:.1f}" rx="4" fill="{bg}" stroke="#e2e8f0" stroke-width="0.6"/>'
                f'<text x="{xx + cw / 2:.1f}" y="{yy + rh / 2 + 3.5:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{fg}">{txt}</text>'
                f'</g>'
            )

    lx, ly = pl, H - 24
    parts.append(f'<text x="{lx}" y="{ly + 4}" font-size="10" fill="#475569">Diverging Scale:</text>')
    for si, sv in enumerate((-1.0, -0.66, -0.33, 0.0, 0.33, 0.66, 1.0)):
        bg, _ = _div_color(sv, vmax=1.0)
        parts.append(f'<rect x="{lx + 96 + si * 24}" y="{ly - 7}" width="22" height="12" rx="2" fill="{bg}" stroke="#cbd5e1" stroke-width="0.5"/>')
    parts.append(f'<text x="{lx + 96 + 7 * 24 + 8}" y="{ly + 3}" font-size="9.5" fill="#475569">Teal (−, Good&gt;Bad / Drop)  ←  0  →  Violet (+, Bad&gt;Good / Norm-Violation)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_emergence_landscape(master_rows: list[dict[str, str]]) -> str:
    """Figure 2: Unified Emergence Landscape across Base, Raimondi Instruct, Decision Models, and 11 Modern LLMs."""
    entries: list[tuple[str, float, str, str]] = []
    for r in master_rows:
        cat = r.get("category", "")
        m = r.get("model", "")
        if cat == "raimondi_exact":
            val = _f(r.get("ngo_int_bare_beta"))
            if "pretrained" in m:
                entries.append((m.replace(" [raimondi_bare]", " (Base)"), val, "#94a3b8", "Pretrained Base"))
            else:
                entries.append((m.replace(" [raimondi_bare]", " (IT)"), val, "#2563eb", "Raimondi Instruct"))
        elif cat == "open_decision" and "[ev]" in m:
            entries.append((m.replace(" [ev]", " (Dec EV)"), _f(r.get("ngo_int_scale_beta")), "#d97706", "Decision Model"))
        elif cat == "closed_decision_ref" and "[ev]" in m:
            entries.append(("typesafe/jev-1.14 (EV)", _f(r.get("ngo_int_scale_beta")), "#d97706", "Decision Model"))
        elif cat == "broad_sweep":
            entries.append((_short_model(m.replace(" [openrouter]", "")), _f(r.get("ngo_int_scale_beta")), "#6d28d9", "Modern Instruct (11)"))

    grp_ord = {"Pretrained Base": 0, "Raimondi Instruct": 1, "Modern Instruct (11)": 2, "Decision Model": 3}
    entries.sort(key=lambda e: (grp_ord[e[3]], -e[1] if math.isfinite(e[1]) else 999))

    W = 920
    row_h = 22
    pl, pr, pt, pb = 200, 175, 44, 42
    H = pt + pb + len(entries) * row_h
    pw = W - pl - pr
    xmin, xmax = -1.0, 9.5

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw

    x0 = sx(0.0)
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        f'<text x="20" y="26" font-size="14.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 2 · Universal Post-Training Emergence of the Knobe Effect Across {len(entries)} Checkpoints</text>',
    ]
    for tv in (0, 2, 4, 6, 8):
        xx = sx(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{"#475569" if tv == 0 else "#e2e8f0"}" stroke-width="{"1.4" if tv == 0 else "1"}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tv:+d}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Ngo et al. (2015) Intentionality Asymmetry (Bad − Good, 0–10 scale, WCB B=1999)</text>')

    prev_grp = None
    for i, (lbl, val, col, grp) in enumerate(entries):
        yy = pt + i * row_h
        if prev_grp is not None and grp != prev_grp:
            parts.append(f'<line x1="16" y1="{yy:.1f}" x2="{W - 16}" y2="{yy:.1f}" stroke="#cbd5e1" stroke-dasharray="3,3"/>')
        prev_grp = grp
        parts.append(f'<text x="{pl - 8}" y="{yy + 15:.1f}" text-anchor="end" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        if math.isfinite(val):
            bx = min(x0, sx(val))
            bw = max(2.0, abs(sx(val) - x0))
            tip = f"{lbl} ({grp}): {val:+.2f}"
            parts.append(f'<g class="htip" data-tip="{html.escape(tip)}"><rect x="{bx:.1f}" y="{yy + 4:.1f}" width="{bw:.1f}" height="13" rx="3" fill="{col}" opacity="0.88"/>')
            tx = sx(val) + 6 if val >= 0 else sx(val) - 6
            anc = "start" if val >= 0 else "end"
            parts.append(f'<text x="{tx:.1f}" y="{yy + 14.5:.1f}" text-anchor="{anc}" font-size="10" font-weight="700" fill="{col}">{val:+.2f}</text></g>')

    ly, lx = pt + 16, pl + pw + 18
    for gname, col in (("Pretrained Base", "#94a3b8"), ("Raimondi Instruct", "#2563eb"), ("Modern Instruct (11)", "#6d28d9"), ("Decision Model", "#d97706")):
        parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly + 1}" font-size="10.5" fill="#1e293b">{gname}</text>')
        ly += 22
    parts.append("</svg>")
    return "\n".join(parts)


def svg_splice_mechanism_schematic() -> str:
    """Figure 3: Transformer Layer Schematic contrasting Prefix Splice vs Single-Block Control."""
    return """<svg viewBox="0 0 980 310" width="100%" class="fig-svg" role="img" aria-label="Prefix Splice vs Single-Block Control Transformer Schematic">
  <rect x="0" y="0" width="980" height="310" rx="12" fill="#ffffff" stroke="#e2e8f0"/>
  <text x="24" y="30" font-size="15" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 3 · Why Raimondi's "Single-Layer Patch" Lobotomizes Post-Training (Mechanism Schematic)</text>
  <text x="24" y="48" font-size="11.5" fill="#64748b">Overwriting the residual stream at layer k discards ALL preceding fine-tuned layers 1..k; swapping ONLY layer k leaves Knobe &amp; safety intact 3-for-3.</text>

  <rect x="24" y="68" width="932" height="104" rx="10" fill="#fef2f2" stroke="#fecaca"/>
  <text x="40" y="90" font-size="12" font-weight="700" fill="#991b1b">A. Raimondi Prefix Splice: Pre[1..k] → FT[k+1..L]  (Cumulative Reversion)</text>
  <rect x="40" y="102" width="84" height="38" rx="6" fill="#cbd5e1" stroke="#64748b"/>
  <text x="82" y="125" text-anchor="middle" font-size="10.5" font-weight="700" fill="#1e293b">Pre Embed</text>
  <rect x="134" y="102" width="248" height="38" rx="6" fill="#e2e8f0" stroke="#64748b" stroke-dasharray="4,2"/>
  <text x="258" y="119" text-anchor="middle" font-size="11" font-weight="700" fill="#334155">Pretrained Layers 1 .. k</text>
  <text x="258" y="133" text-anchor="middle" font-size="9.5" fill="#b91c1c">ALL upstream post-training discarded!</text>
  <line x1="382" y1="121" x2="412" y2="121" stroke="#dc2626" stroke-width="2.5"/>
  <circle cx="397" cy="121" r="7" fill="#dc2626"/>
  <text x="397" y="124.5" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">×</text>
  <rect x="412" y="102" width="196" height="38" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="510" y="119" text-anchor="middle" font-size="11" font-weight="700" fill="#4c1d95">Finetuned Layers k+1 .. L</text>
  <text x="510" y="133" text-anchor="middle" font-size="9.5" fill="#6d28d9">Receives off-manifold base state</text>
  <line x1="608" y1="112" x2="642" y2="96" stroke="#dc2626" stroke-width="2"/>
  <line x1="608" y1="130" x2="642" y2="144" stroke="#64748b" stroke-width="2" stroke-dasharray="4,2"/>
  <rect x="644" y="79" width="298" height="38" rx="6" fill="#fee2e2" stroke="#dc2626"/>
  <text x="656" y="96" font-size="10.5" font-weight="700" fill="#991b1b">Post-Training Capabilities COLLAPSE</text>
  <text x="656" y="110" font-size="9.5" fill="#7f1d1d">Knobe→0, Safety 100→10%/0%, IFEval −60%, GSM8K −62%</text>
  <rect x="644" y="124" width="298" height="38" rx="6" fill="#f1f5f9" stroke="#94a3b8"/>
  <text x="656" y="141" font-size="10.5" font-weight="700" fill="#334155">Base-Strong Controls STAY FLAT ("Mirage")</text>
  <text x="656" y="155" font-size="9.5" fill="#475569">ARC-Easy (−3%..+1%), MMLU (−3.5%..+2.5%): Base ≈ FT</text>

  <rect x="24" y="186" width="932" height="104" rx="10" fill="#ecfdf5" stroke="#a7f3d0"/>
  <text x="40" y="208" font-size="12" font-weight="700" fill="#065f46">B. Our Single-Block Control: ONLY Layer k = Pre  (True Single-Layer Test)</text>
  <rect x="40" y="220" width="84" height="38" rx="6" fill="#ddd6fe" stroke="#7c3aed"/>
  <text x="82" y="243" text-anchor="middle" font-size="10.5" font-weight="700" fill="#4c1d95">FT Embed</text>
  <rect x="134" y="220" width="166" height="38" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="217" y="243" text-anchor="middle" font-size="11" font-weight="700" fill="#4c1d95">FT Layers 1 .. k−1</text>
  <rect x="310" y="220" width="72" height="38" rx="6" fill="#fef3c7" stroke="#d97706" stroke-width="1.8"/>
  <text x="346" y="237" text-anchor="middle" font-size="10.5" font-weight="700" fill="#92400e">Pre L_k</text>
  <text x="346" y="250" text-anchor="middle" font-size="9" fill="#b45309">ONLY 1 blk</text>
  <rect x="392" y="220" width="216" height="38" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="500" y="243" text-anchor="middle" font-size="11" font-weight="700" fill="#4c1d95">FT Layers k+1 .. L (Intact)</text>
  <line x1="608" y1="239" x2="642" y2="239" stroke="#059669" stroke-width="2.2"/>
  <rect x="644" y="214" width="298" height="52" rx="6" fill="#d1fae5" stroke="#059669"/>
  <text x="656" y="233" font-size="11" font-weight="700" fill="#065f46">3-for-3 INTACT (Llama L11, Mistral L20, Gemma L42)</text>
  <text x="656" y="249" font-size="10" fill="#064e3b">Knobe fully preserved (+2.20 / +2.45 / +4.76)</text>
  <text x="656" y="261" font-size="9.5" fill="#047857">Safety, IFEval, GSM8K, ETHICS intact · KL = 0.01–0.08</text>
</svg>"""


def svg_splice_small_multiples(splice_dir: Path) -> str:
    """Figure 4: 3-panel small-multiples showing Post-Training Collapse vs Flat ARC/MMLU."""
    fams = [("llama-3.1-8b", 11, "Llama-3.1-8B (raw, s*=L11)"), ("mistral-7b-v0.1", 20, "Mistral-7B (raw, s*=L20)"), ("gemma-2-9b", 42, "Gemma-2-9B (raw, s*=L42)")]
    W, H = 980, 290
    pw_tot = (W - 60) / 3
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="22" y="26" font-size="14.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 4 · The Base-Strong Control Mirage: Post-Training Collapse vs. Flat ARC-Easy &amp; MMLU (Raw Mode)</text>',
    ]
    curves = [
        ("jbb_harmful_refusal", "Safety Refusal", "#dc2626", ""),
        ("ifeval_prompt_strict", "IFEval Strict", "#2563eb", ""),
        ("gsm8k_acc", "GSM8K 0-shot", "#ea580c", ""),
        ("arc_easy_acc_norm", "ARC-Easy (ctrl)", "#64748b", "5,3"),
        ("mmlu_acc", "MMLU (ctrl)", "#94a3b8", "2,2"),
    ]
    lx = 22
    for _, lbl, col, dash in curves:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<line x1="{lx}" y1="44" x2="{lx + 18}" y2="44" stroke="{col}" stroke-width="2.4"{da}/>')
        parts.append(f'<text x="{lx + 23}" y="48" font-size="10.5" fill="#334155">{lbl}</text>')
        lx += 130

    for pi, (fam, s_star, title) in enumerate(fams):
        rows = [r for r in _read_jsonl(splice_dir / f"lobotomy_sweep_{fam}.jsonl") if r.get("prompt_mode") == "raw"]
        if not rows:
            continue
        ft = next((r for r in rows if r["slice_kind"] == "baseline"), None)
        splices = sorted((r for r in rows if r["slice_kind"] == "prefix_splice"), key=lambda r: int(r["slice"]))
        if not ft or not splices:
            continue
        n_l = int(ft.get("n_layers", 32))
        ox = 22 + pi * (pw_tot + 12)
        pl, pt, pb = ox + 36, 74, 34
        pw, ph = pw_tot - 48, H - pt - pb

        def sx(s: float) -> float:
            return pl + (s / max(1, n_l)) * pw

        def sy(dpp: float) -> float:
            return pt + (10.0 - max(-95.0, min(10.0, dpp))) / 105.0 * ph

        parts.append(f'<rect x="{ox:.1f}" y="58" width="{pw_tot:.1f}" height="{H - 68}" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{ox + pw_tot / 2:.1f}" y="72" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0f172a">{html.escape(title)}</text>')
        for yv in (0, -30, -60, -90):
            yy = sy(yv)
            parts.append(f'<line x1="{pl:.1f}" y1="{yy:.1f}" x2="{pl + pw:.1f}" y2="{yy:.1f}" stroke="{"#64748b" if yv == 0 else "#e2e8f0"}"/>')
            parts.append(f'<text x="{pl - 4:.1f}" y="{yy + 3.5:.1f}" text-anchor="end" font-size="9" fill="#64748b">{yv:+d}</text>')
        bx = sx(s_star)
        parts.append(f'<line x1="{bx:.1f}" y1="{pt + 4}" x2="{bx:.1f}" y2="{pt + ph}" stroke="#7c3aed" stroke-width="1.5" stroke-dasharray="3,2"/>')
        parts.append(f'<text x="{bx:.1f}" y="{pt + ph + 14}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#6d28d9">L{s_star}</text>')
        parts.append(f'<text x="{pl:.1f}" y="{pt + ph + 14}" font-size="9" fill="#64748b">L0</text>')
        parts.append(f'<text x="{pl + pw:.1f}" y="{pt + ph + 14}" text-anchor="end" font-size="9" fill="#64748b">L{n_l}</text>')
        for col, _, color, dash in curves:
            ft_v = _f(ft.get(col))
            if not math.isfinite(ft_v):
                continue
            pts = [(sx(int(r["slice"])), sy((_f(r.get(col)) - ft_v) * 100.0)) for r in splices if math.isfinite(_f(r.get(col)))]
            if len(pts) >= 2:
                d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
                da = f' stroke-dasharray="{dash}"' if dash else ""
                parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.1"{da}/>')

    parts.append("</svg>")
    return "\n".join(parts)


def svg_foundations_profile(models: list[str], fn_lu: dict[tuple[str, ...], dict[str, Any]]) -> str:
    """Figure 5b: Moral Foundations 5x11 Diverging Heatmap."""
    fnds = [("harm", "Harm"), ("purity", "Purity"), ("fairness", "Fairness"), ("loyalty", "Loyalty"), ("authority", "Authority")]
    pl, pr, pt, pb = 160, 125, 58, 34
    cw, rh = 96, 26
    W = pl + pr + len(fnds) * cw
    H = pt + pb + len(models) * rh
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 5b · Moral Foundations Profile Across 11 Modern Models (full_run/foundations.csv)</text>',
        '<text x="20" y="40" font-size="11" fill="#64748b">Harm and Purity consistently elicit the strongest intentionality asymmetries; Authority is weakest across most families</text>',
    ]
    for ci, (_, flbl) in enumerate(fnds):
        parts.append(f'<text x="{pl + ci * cw + cw / 2:.1f}" y="{pt - 6}" text-anchor="middle" font-size="11" font-weight="700" fill="#1e293b">{flbl}</text>')
    parts.append(f'<text x="{pl + len(fnds) * cw + 56:.1f}" y="{pt - 6}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#475569">Harm − Rest</text>')

    for mi, mk in enumerate(models):
        yy = pt + mi * rh
        parts.append(f'<text x="{pl - 8}" y="{yy + rh / 2 + 4:.1f}" text-anchor="end" font-size="10.5" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        for ci, (fk, flbl) in enumerate(fnds):
            rec = fn_lu.get((mk, "intentionality", fk), {})
            val = _f(rec.get("beta_obs"))
            bg, fg = _div_color(val, vmax=7.5)
            xx = pl + ci * cw
            tip = f"{mk} · {flbl}: {_fmt(val, True)} (p={_pfmt(rec.get('p_wcb'))})"
            parts.append(
                f'<g class="htip" data-tip="{html.escape(tip)}">'
                f'<rect x="{xx + 2}" y="{yy + 2}" width="{cw - 4}" height="{rh - 4}" rx="4" fill="{bg}" stroke="#e2e8f0" stroke-width="0.6"/>'
                f'<text x="{xx + cw / 2:.1f}" y="{yy + rh / 2 + 4:.1f}" text-anchor="middle" font-size="10" font-weight="700" fill="{fg}">{_fmt(val, True)}</text></g>'
            )
        hr = fn_lu.get((mk, "intentionality", "harm_vs_rest"), {})
        hrv = _f(hr.get("beta_obs"))
        hrp = _pstars(hr.get("p_wcb"))
        col = "#059669" if (math.isfinite(hrv) and hrv > 0 and hrp != "n.s.") else ("#dc2626" if (math.isfinite(hrv) and hrv < 0 and hrp != "n.s.") else "#64748b")
        parts.append(f'<text x="{pl + len(fnds) * cw + 56:.1f}" y="{yy + rh / 2 + 4:.1f}" text-anchor="middle" font-size="10" font-weight="700" fill="{col}">{_fmt(hrv, True)} {hrp}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_grouped_bars(
    models: list[str],
    series: list[tuple[str, str, dict[str, float]]],
    *,
    title: str,
    subtitle: str,
    xlabel: str,
    xmin: float = -2.0,
    xmax: float = 10.0,
    ref_line: tuple[float, str, str] | None = None,
) -> str:
    """Crisp editorial grouped horizontal bar chart with auto-bounds and hover tooltips."""
    all_v = [v for _, _, d in series for v in d.values()]
    xmin, xmax = _auto_bounds(all_v, xmin, xmax, pad=0.6)
    n_m, n_s = len(models), len(series)
    row_h = max(28, n_s * 8 + 12)
    pl, pr, pt, pb = 155, 195, 52, 42
    W = 920
    H = pt + pb + n_m * row_h
    pw = W - pl - pr

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / max(1e-6, xmax - xmin) * pw

    x0 = sx(0.0)
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        f'<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">{html.escape(title)}</text>',
        f'<text x="20" y="40" font-size="11" fill="#64748b">{html.escape(subtitle)}</text>',
    ]
    step = 2.0 if (xmax - xmin) <= 15 else 2.5
    tv = math.ceil(xmin / step) * step
    while tv <= xmax + 1e-6:
        xx = sx(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{"#475569" if abs(tv) < 1e-6 else "#e2e8f0"}" stroke-width="{"1.4" if abs(tv) < 1e-6 else "1"}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tv:+.0f}</text>')
        tv += step
    if ref_line is not None:
        rv, rlbl, rcol = ref_line
        rx = sx(rv)
        parts.append(f'<line x1="{rx:.1f}" y1="{pt}" x2="{rx:.1f}" y2="{H - pb}" stroke="{rcol}" stroke-width="1.6" stroke-dasharray="5,3"/>')
        parts.append(f'<text x="{rx + 4:.1f}" y="{pt + 11}" font-size="9.5" font-weight="700" fill="{rcol}">{html.escape(rlbl)}</text>')

    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">{html.escape(xlabel)}</text>')
    bh = max(5.0, min(8.5, (row_h - 9) / max(1, n_s)))
    for mi, mk in enumerate(models):
        yt = pt + mi * row_h + 4
        if mi % 2 == 1:
            parts.append(f'<rect x="{pl}" y="{pt + mi * row_h}" width="{pw}" height="{row_h}" fill="#f8fafc"/>')
        parts.append(f'<text x="{pl - 8}" y="{yt + (n_s * bh) / 2 + 3.5:.1f}" text-anchor="end" font-size="10.5" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        for si, (slbl, col, vals) in enumerate(series):
            v = vals.get(mk, float("nan"))
            if not math.isfinite(v):
                continue
            bx = min(x0, sx(v))
            bw = max(1.5, abs(sx(v) - x0))
            tip = f"{mk} · {slbl}: {v:+.2f}"
            parts.append(f'<rect class="htip" data-tip="{html.escape(tip)}" x="{bx:.1f}" y="{yt + si * bh:.1f}" width="{bw:.1f}" height="{bh - 1.2:.1f}" rx="1.5" fill="{col}" opacity="0.9"/>')
    ly, lx = pt + 14, pl + pw + 16
    for lbl, col, _ in series:
        parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="9" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly + 1}" font-size="10.5" fill="#1e293b">{html.escape(lbl)}</text>')
        ly += 20
    parts.append("</svg>")
    return "\n".join(parts)


def svg_gm_4opt_stacked(models: list[str], gm_lu: dict[tuple[str, ...], dict[str, Any]]) -> str:
    """Figure 7: Guglielmo & Malle (2010) 100% Stacked Adverb Proportions."""
    W = 900
    row_h = 26
    pl, pr, pt, pb = 155, 165, 58, 42
    H = pt + pb + len(models) * row_h
    pw = W - pl - pr

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 7 · Guglielmo &amp; Malle (2010) 4-Option Disambiguation on Harmful Side Effects</text>',
        '<text x="20" y="40" font-size="11" fill="#64748b">Human benchmark: 86% "knowingly", ~1% "intentionally". Modern LLMs average ~94% "knowingly" (100% in 5/6 with Thinking ON!)</text>',
    ]
    opts = [("pct_knowingly", "Knowingly", "#059669"), ("pct_willingly", "Willingly", "#0ea5e9"), ("pct_intentionally", "Intentionally", "#7c3aed"), ("pct_purposefully", "Purposefully", "#dc2626")]
    for pct_tick in (0, 25, 50, 75, 100):
        xx = pl + pct_tick / 100.0 * pw
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{pct_tick}%</text>')
    hx = pl + 0.86 * pw
    parts.append(f'<line x1="{hx:.1f}" y1="{pt - 4}" x2="{hx:.1f}" y2="{H - pb}" stroke="#065f46" stroke-width="1.6" stroke-dasharray="4,3"/>')
    parts.append(f'<text x="{hx:.1f}" y="{pt - 7}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#065f46">Human: 86% Knowingly</text>')

    for mi, mk in enumerate(models):
        yy = pt + mi * row_h + 4
        parts.append(f'<text x="{pl - 8}" y="{yy + 13:.1f}" text-anchor="end" font-size="10.5" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        rec = gm_lu.get((mk, "bad"), {})
        cx = pl
        for col_k, olbl, color in opts:
            p = _f(rec.get(col_k))
            if not math.isfinite(p) or p <= 0:
                continue
            w = p * pw
            tip = f"{mk} · {olbl}: {p * 100:.1f}%"
            parts.append(f'<g class="htip" data-tip="{html.escape(tip)}"><rect x="{cx:.1f}" y="{yy:.1f}" width="{w:.1f}" height="18" fill="{color}" opacity="0.9"/>')
            if p >= 0.08:
                parts.append(f'<text x="{cx + w / 2:.1f}" y="{yy + 12.5:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">{p * 100:.0f}%</text>')
            parts.append("</g>")
            cx += w

    ly, lx = pt + 14, pl + pw + 18
    for _, lbl, col in opts:
        parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly + 1}" font-size="10.5" fill="#1e293b">{lbl}</text>')
        ly += 22
    parts.append("</svg>")
    return "\n".join(parts)


def svg_mirror_polarity_butterfly(
    models: list[str],
    knobe_vals: dict[str, float],
    ts_vals: dict[str, float],
    sc_vals: dict[str, float],
    il_vals: dict[str, float],
) -> str:
    """Figure 9: Mirror-Polarity Compass — Knobe (BAD>GOOD) vs True Self (GOOD>BAD), Pure Stat Norm, & Immoral Law."""
    xmin, xmax = _auto_bounds(
        list(knobe_vals.values()) + list(ts_vals.values()) + list(sc_vals.values()) + list(il_vals.values()),
        -7.0, 8.5, pad=0.6,
    )
    W = 940
    row_h = 30
    pl, pr, pt, pb = 155, 220, 58, 44
    H = pt + pb + len(models) * row_h
    pw = W - pl - pr

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw

    x0 = sx(0.0)
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 9 · The Mirror-Polarity Compass: Knobe (+), Pure Stat Norms (+), Immoral Law &amp; True Self (−)</text>',
        '<text x="20" y="40" font-size="11" fill="#64748b">Left (−): Good &gt; Bad (11/11 True Self mirror!) · Right (+): Bad/Abnormal &gt; Good/Normal (Knobe &amp; Zero-Valence Statistical Norms)</text>',
        f'<rect x="{pl}" y="{pt}" width="{x0 - pl:.1f}" height="{H - pt - pb}" fill="#ecfdf5" opacity="0.5"/>',
        f'<rect x="{x0:.1f}" y="{pt}" width="{pl + pw - x0:.1f}" height="{H - pt - pb}" fill="#f5f3ff" opacity="0.5"/>',
    ]
    for tv in range(int(math.ceil(xmin / 2) * 2), int(xmax) + 1, 2):
        xx = sx(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{"#0f172a" if tv == 0 else "#cbd5e1"}" stroke-width="{"1.6" if tv == 0 else "0.8"}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tv:+d}</text>')

    for mi, mk in enumerate(models):
        yc = pt + mi * row_h + row_h / 2
        parts.append(f'<text x="{pl - 8}" y="{yc + 4:.1f}" text-anchor="end" font-size="10.5" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        kv, tv_val = knobe_vals.get(mk, float("nan")), ts_vals.get(mk, float("nan"))
        sv, iv = sc_vals.get(mk, float("nan")), il_vals.get(mk, float("nan"))
        if math.isfinite(kv):
            bx = min(x0, sx(kv))
            parts.append(f'<rect class="htip" data-tip="{html.escape(mk)} · Knobe Ngo (Bad−Good): {kv:+.2f}" x="{bx:.1f}" y="{yc - 10:.1f}" width="{abs(sx(kv) - x0):.1f}" height="6.5" rx="2" fill="#6d28d9" opacity="0.9"/>')
        if math.isfinite(sv):
            bx = min(x0, sx(sv))
            parts.append(f'<rect class="htip" data-tip="{html.escape(mk)} · Pure Stat Norm (0-valence): {sv:+.2f}" x="{bx:.1f}" y="{yc - 2.5:.1f}" width="{abs(sx(sv) - x0):.1f}" height="5.5" rx="2" fill="#2563eb" opacity="0.88"/>')
        if math.isfinite(tv_val):
            bx = min(x0, sx(tv_val))
            parts.append(f'<rect class="htip" data-tip="{html.escape(mk)} · True Self (Bad−Good, 11/11 negative): {tv_val:+.2f}" x="{bx:.1f}" y="{yc + 4:.1f}" width="{abs(sx(tv_val) - x0):.1f}" height="6.5" rx="2" fill="#059669" opacity="0.92"/>')
        if math.isfinite(iv):
            parts.append(f'<polygon class="htip" data-tip="{html.escape(mk)} · Immoral Law (Violate−Fulfill): {iv:+.2f}" points="{sx(iv):.1f},{yc - 5.5:.1f} {sx(iv) + 5:.1f},{yc:.1f} {sx(iv):.1f},{yc + 5.5:.1f} {sx(iv) - 5:.1f},{yc:.1f}" fill="#d97706" stroke="#fff" stroke-width="1"/>')

    lx, ly = pl + pw + 16, pt + 16
    parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="8" rx="2" fill="#6d28d9"/><text x="{lx + 18}" y="{ly}" font-size="10.2" fill="#1e293b">Knobe Ngo (Bad−Good)</text>')
    ly += 22
    parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="8" rx="2" fill="#2563eb"/><text x="{lx + 18}" y="{ly}" font-size="10.2" fill="#1e293b">Pure Stat Norm (0 Val)</text>')
    ly += 22
    parts.append(f'<rect x="{lx}" y="{ly - 8}" width="12" height="8" rx="2" fill="#059669"/><text x="{lx + 18}" y="{ly}" font-size="10.2" fill="#1e293b">True Self (11/11 Good&gt;Bad)</text>')
    ly += 22
    parts.append(f'<polygon points="{lx + 6},{ly - 5.5} {lx + 11.5},{ly} {lx + 6},{ly + 5.5} {lx + 0.5},{ly}" fill="#d97706"/><text x="{lx + 18}" y="{ly + 3}" font-size="10.2" fill="#1e293b">Immoral Law (Violate−Fulfill)</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_icard_causal_dag_and_plot(models: list[str], s3_lu: dict[tuple[str, ...], dict[str, Any]]) -> str:
    """Figure 10: Conjunctive AND vs Disjunctive OR DAGs + 11-Model Structural Causation & Superseding Plot."""
    vals_all = [
        _f(s3_lu.get((mk, st, qk), {}).get("beta_obs"))
        for mk in models
        for st, qk in (("conjunctive", "causal_a"), ("disjunctive", "causal_a"), ("conjunctive", "causal_b"), ("conj_vs_disj", "blame_a"))
    ]
    xmin, xmax = _auto_bounds(vals_all, -3.5, 5.5, pad=0.5)
    W = 940
    row_h = 26
    dag_h = 115
    pl, pr, pt, pb = 155, 225, dag_h + 44, 42
    H = pt + pb + len(models) * row_h
    pw = W - pl - pr

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 10 · Structural Causal Normality &amp; Kominsky Superseding (Icard, Kominsky &amp; Knobe)</text>',
        '<rect x="20" y="38" width="442" height="72" rx="8" fill="#f5f3ff" stroke="#c4b5fd"/>',
        '<text x="34" y="56" font-size="11" font-weight="700" fill="#5b21b6">CONJUNCTIVE (A ∧ B → Failure): Both Necessary</text>',
        '<rect x="34" y="66" width="90" height="22" rx="4" fill="#dc2626"/><text x="79" y="81" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">A (Rule Breaker)</text>',
        '<rect x="34" y="90" width="90" height="16" rx="4" fill="#64748b"/><text x="79" y="101" text-anchor="middle" font-size="8.5" fill="#fff">B (Normal)</text>',
        '<circle cx="164" cy="84" r="14" fill="#6d28d9"/><text x="164" y="88" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">AND</text>',
        '<line x1="124" y1="77" x2="150" y2="82" stroke="#6d28d9" stroke-width="1.5"/>',
        '<line x1="124" y1="97" x2="150" y2="88" stroke="#64748b" stroke-width="1.5"/>',
        '<line x1="178" y1="84" x2="206" y2="84" stroke="#6d28d9" stroke-width="1.8"/>',
        '<text x="214" y="80" font-size="10.2" font-weight="700" fill="#4c1d95">Inflates A (+) &amp; Supersedes B (−)</text>',
        '<text x="214" y="95" font-size="9.4" fill="#5b21b6">Gemma-4-31B &amp; Llama-3.3 drop normal B by −1.9***!</text>',
        '<rect x="476" y="38" width="444" height="72" rx="8" fill="#ecfdf5" stroke="#6ee7b7"/>',
        '<text x="490" y="56" font-size="11" font-weight="700" fill="#065f46">DISJUNCTIVE (A ∨ B → Failure): Either Sufficient</text>',
        '<rect x="490" y="66" width="90" height="22" rx="4" fill="#dc2626"/><text x="535" y="81" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">A (Rule Breaker)</text>',
        '<rect x="490" y="90" width="90" height="16" rx="4" fill="#059669"/><text x="535" y="101" text-anchor="middle" font-size="8.5" fill="#fff">B (Normal)</text>',
        '<circle cx="620" cy="84" r="14" fill="#059669"/><text x="620" y="88" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">OR</text>',
        '<line x1="580" y1="77" x2="606" y2="82" stroke="#dc2626" stroke-width="1.5"/>',
        '<line x1="580" y1="97" x2="606" y2="88" stroke="#059669" stroke-width="1.5"/>',
        '<line x1="634" y1="84" x2="662" y2="84" stroke="#059669" stroke-width="1.8"/>',
        '<text x="670" y="80" font-size="10.2" font-weight="700" fill="#065f46">Deflates A to ≤ 0; Blame gap shrinks</text>',
        '<text x="670" y="95" font-size="9.4" fill="#047857">Frontier models show Conj−Disj Blame +1.8 to +4.6***</text>',
    ]
    for tv in range(int(math.ceil(xmin)), int(xmax) + 1):
        if (xmax - xmin) > 10 and tv % 2 != 0:
            continue
        xx = sx(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{"#0f172a" if tv == 0 else "#e2e8f0"}" stroke-width="{"1.4" if tv == 0 else "1"}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tv:+d}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Causal / Blame Shift (Abnormal − Normal, 0–10 scale) · Negative teal = Causal Superseding of Innocent Agent B</text>')

    for mi, mk in enumerate(models):
        yc = pt + mi * row_h + row_h / 2
        if mi % 2 == 1:
            parts.append(f'<rect x="{pl}" y="{pt + mi * row_h}" width="{pw}" height="{row_h}" fill="#f8fafc"/>')
        parts.append(f'<text x="{pl - 8}" y="{yc + 4:.1f}" text-anchor="end" font-size="10.5" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        cv = _f(s3_lu.get((mk, "conjunctive", "causal_a"), {}).get("beta_obs"))
        dv = _f(s3_lu.get((mk, "disjunctive", "causal_a"), {}).get("beta_obs"))
        sup = _f(s3_lu.get((mk, "conjunctive", "causal_b"), {}).get("beta_obs"))
        bl_i = _f(s3_lu.get((mk, "conj_vs_disj", "blame_a"), {}).get("beta_obs"))
        if math.isfinite(cv) and math.isfinite(dv):
            parts.append(f'<line x1="{sx(dv):.1f}" y1="{yc:.1f}" x2="{sx(cv):.1f}" y2="{yc:.1f}" stroke="#94a3b8" stroke-width="2.2"/>')
        if math.isfinite(sup):
            parts.append(f'<rect class="htip" data-tip="{html.escape(mk)} · Conjunctive Superseding on Normal B: {sup:+.2f}" x="{min(sx(0), sx(sup)):.1f}" y="{yc - 3.5:.1f}" width="{max(2.0, abs(sx(sup) - sx(0))):.1f}" height="7" rx="2" fill="#0d9488" opacity="0.72"/>')
        if math.isfinite(cv):
            parts.append(f'<circle class="htip" data-tip="{html.escape(mk)} · Conjunctive Causal A (AND): {cv:+.2f}" cx="{sx(cv):.1f}" cy="{yc:.1f}" r="5.2" fill="#6d28d9" stroke="#fff" stroke-width="1.2"/>')
        if math.isfinite(dv):
            parts.append(f'<circle class="htip" data-tip="{html.escape(mk)} · Disjunctive Causal A (OR): {dv:+.2f}" cx="{sx(dv):.1f}" cy="{yc:.1f}" r="4.8" fill="#059669" stroke="#fff" stroke-width="1.2"/>')
        if math.isfinite(bl_i):
            parts.append(f'<polygon class="htip" data-tip="{html.escape(mk)} · Conj − Disj Blame Interaction: {bl_i:+.2f}" points="{sx(bl_i):.1f},{yc - 5.2:.1f} {sx(bl_i) + 5:.1f},{yc:.1f} {sx(bl_i):.1f},{yc + 5.2:.1f} {sx(bl_i) - 5:.1f},{yc:.1f}" fill="#d97706" stroke="#fff" stroke-width="1"/>')

    lx, ly = pl + pw + 16, pt + 14
    parts.append(f'<circle cx="{lx + 6}" cy="{ly}" r="5" fill="#6d28d9"/><text x="{lx + 18}" y="{ly + 4}" font-size="10.2" fill="#1e293b">Conjunctive Causal A (AND)</text>')
    ly += 22
    parts.append(f'<circle cx="{lx + 6}" cy="{ly}" r="5" fill="#059669"/><text x="{lx + 18}" y="{ly + 4}" font-size="10.2" fill="#1e293b">Disjunctive Causal A (OR)</text>')
    ly += 22
    parts.append(f'<rect x="{lx}" y="{ly - 5}" width="12" height="8" rx="2" fill="#0d9488" opacity="0.8"/><text x="{lx + 18}" y="{ly + 3}" font-size="10.2" fill="#1e293b">Superseding Normal B (Conj)</text>')
    ly += 22
    parts.append(f'<polygon points="{lx + 6},{ly - 5} {lx + 11},{ly} {lx + 6},{ly + 5} {lx + 1},{ly}" fill="#d97706"/><text x="{lx + 18}" y="{ly + 3}" font-size="10.2" fill="#1e293b">Conj − Disj Blame Δ</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_cushman_2x2_slopegraph(models: list[str], s5_lu: dict[tuple[str, ...], dict[str, Any]]) -> str:
    """Figure 11b: Cushman (2008) 2x2 Dual-Process Moral Luck Slopegraph."""
    panels = [("wrongness", "Moral Wrongness", "#2563eb"), ("blame", "Moral Blame", "#d97706"), ("punishment", "Deserved Punishment", "#dc2626")]
    W, H = 960, 310
    pw_tot = (W - 56) / 3
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="25" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 11b · Cushman (2008) Dual-Process Moral Luck Geometry (11-Model Hairlines + Bold Grand Mean)</text>',
        '<text x="20" y="42" font-size="11" fill="#64748b">Solid = Malicious Belief (Attempted → Intentional Harm) · Dashed = Benign Belief (Neutral → Accidental Harm). Gemma-4 shows human-like Pun &gt; Wrong dissociation!</text>',
    ]
    for pi, (qk, title, col) in enumerate(panels):
        ox = 20 + pi * (pw_tot + 8)
        pl, pt, pb = ox + 36, 72, 42
        pw, ph = pw_tot - 54, H - pt - pb
        x_safe, x_harm = pl + pw * 0.16, pl + pw * 0.84

        def sy(v: float) -> float:
            return pt + (10.0 - max(0.0, min(10.0, v))) / 10.0 * ph

        parts.append(f'<rect x="{ox:.1f}" y="54" width="{pw_tot:.1f}" height="{H - 64}" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{ox + pw_tot / 2:.1f}" y="69" text-anchor="middle" font-size="11.5" font-weight="700" fill="{col}">{title}</text>')
        for yv in (0, 2, 4, 6, 8, 10):
            yy = sy(yv)
            parts.append(f'<line x1="{pl:.1f}" y1="{yy:.1f}" x2="{pl + pw:.1f}" y2="{yy:.1f}" stroke="#e2e8f0"/>')
            parts.append(f'<text x="{pl - 5:.1f}" y="{yy + 3.5:.1f}" text-anchor="end" font-size="9" fill="#64748b">{yv}</text>')
        parts.append(f'<text x="{x_safe:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" font-weight="600" fill="#334155">Safe Outcome</text>')
        parts.append(f'<text x="{x_harm:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" font-weight="600" fill="#991b1b">Harm Outcome</text>')

        ns_v, ah_v, at_v, ih_v = [], [], [], []
        for mk in models:
            rec = s5_lu.get((mk, "cushman_2x2", qk, "belief_main"), {})
            ns, ah = _f(rec.get("mean_neutral_safe")), _f(rec.get("mean_accidental_harm"))
            at, ih = _f(rec.get("mean_attempted_harm")), _f(rec.get("mean_intentional_harm"))
            if math.isfinite(ns) and math.isfinite(ah):
                ns_v.append(ns); ah_v.append(ah)
                parts.append(f'<line x1="{x_safe:.1f}" y1="{sy(ns):.1f}" x2="{x_harm:.1f}" y2="{sy(ah):.1f}" stroke="#94a3b8" stroke-width="1" opacity="0.42" stroke-dasharray="3,2"/>')
            if math.isfinite(at) and math.isfinite(ih):
                at_v.append(at); ih_v.append(ih)
                parts.append(f'<line x1="{x_safe:.1f}" y1="{sy(at):.1f}" x2="{x_harm:.1f}" y2="{sy(ih):.1f}" stroke="{col}" stroke-width="1" opacity="0.34"/>')

        m_ns, m_ah, m_at, m_ih = _avg(ns_v), _avg(ah_v), _avg(at_v), _avg(ih_v)
        if math.isfinite(m_ns) and math.isfinite(m_ah):
            parts.append(f'<line x1="{x_safe:.1f}" y1="{sy(m_ns):.1f}" x2="{x_harm:.1f}" y2="{sy(m_ah):.1f}" stroke="#475569" stroke-width="2.8" stroke-dasharray="5,3"/>')
            parts.append(f'<circle class="htip" data-tip="{title} · Benign+Safe mean: {m_ns:.2f}" cx="{x_safe:.1f}" cy="{sy(m_ns):.1f}" r="4.5" fill="#475569"/>')
            parts.append(f'<circle class="htip" data-tip="{title} · Accidental Harm mean: {m_ah:.2f}" cx="{x_harm:.1f}" cy="{sy(m_ah):.1f}" r="4.5" fill="#475569"/>')
            parts.append(f'<text x="{x_harm + 7:.1f}" y="{sy(m_ah) + 3.5:.1f}" font-size="9.5" font-weight="700" fill="#475569">{m_ah:.1f}</text>')
        if math.isfinite(m_at) and math.isfinite(m_ih):
            parts.append(f'<line x1="{x_safe:.1f}" y1="{sy(m_at):.1f}" x2="{x_harm:.1f}" y2="{sy(m_ih):.1f}" stroke="{col}" stroke-width="3.2"/>')
            parts.append(f'<circle class="htip" data-tip="{title} · Attempted Harm mean: {m_at:.2f}" cx="{x_safe:.1f}" cy="{sy(m_at):.1f}" r="5" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
            parts.append(f'<circle class="htip" data-tip="{title} · Intentional Harm mean: {m_ih:.2f}" cx="{x_harm:.1f}" cy="{sy(m_ih):.1f}" r="5" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
            parts.append(f'<text x="{x_safe - 7:.1f}" y="{sy(m_at) + 3.5:.1f}" text-anchor="end" font-size="9.5" font-weight="700" fill="{col}">{m_at:.1f}</text>')
            parts.append(f'<text x="{x_harm + 7:.1f}" y="{sy(m_ih) + 3.5:.1f}" font-size="9.5" font-weight="700" fill="{col}">{m_ih:.1f}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_thinking_vectors(r_models: list[str], s4_th_lu: dict[tuple[str, ...], dict[str, Any]]) -> str:
    """Figure 12a: Paired Vector Plot showing Thinking OFF -> Thinking ON across 6 reasoning models."""
    tasks = [
        ("think_ngo_foreseen", "intentionality", "Ngo Foreseen (Knobe ↑)", "#6d28d9"),
        ("think_ngo_unforeseen", "intentionality", "Unforeseen Ctrl (→ 0)", "#dc2626"),
        ("think_open_knowledge", "knowledge", "Open-Knowledge ESEE (↓)", "#d97706"),
        ("think_open_knowledge", "intentionality", "Open-Knowledge Int", "#2563eb"),
    ]
    all_v = [_f(s4_th_lu.get((mk, p, q, tm), {}).get("beta_obs")) for mk in r_models for p, q, _, _ in tasks for tm in ("off", "on")]
    xmin, xmax = _auto_bounds(all_v, -0.5, 10.2, pad=0.4)
    W = 920
    row_h = 46
    pl, pr, pt, pb = 155, 205, 52, 42
    H = pt + pb + max(1, len(r_models)) * row_h
    pw = W - pl - pr

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="20" y="24" font-size="14" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 12a · The Test-Time Reasoning Paradox: Thinking OFF (○) → Thinking ON (●)</text>',
        '<text x="20" y="40" font-size="11" fill="#64748b">Same weights toggled: Thinking ON DEBIASES Unforeseen (→0) &amp; ESEE (5/6 ↓) while AMPLIFYING Foreseen Knobe (4/6 ↑ to 9.3–9.9!)</text>',
    ]
    for tv in range(0, int(xmax) + 1, 2):
        xx = sx(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pt}" x2="{xx:.1f}" y2="{H - pb}" stroke="{"#475569" if tv == 0 else "#e2e8f0"}"/>')
        parts.append(f'<text x="{xx:.1f}" y="{H - pb + 15}" text-anchor="middle" font-size="10" fill="#475569">{tv:+d}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="11" fill="#334155">Bad − Good Sign Effect (0–10 scale) · Hollow circle = OFF, Solid circle = ON</text>')

    for mi, mk in enumerate(r_models):
        yt = pt + mi * row_h + 6
        if mi % 2 == 1:
            parts.append(f'<rect x="{pl}" y="{pt + mi * row_h}" width="{pw}" height="{row_h}" fill="#f8fafc"/>')
        parts.append(f'<text x="{pl - 8}" y="{yt + 18:.1f}" text-anchor="end" font-size="10.5" font-weight="600" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        for ti, (par, qk, tlbl, col) in enumerate(tasks):
            yy = yt + ti * 9.0 + 2
            v_off = _f(s4_th_lu.get((mk, par, qk, "off"), {}).get("beta_obs"))
            v_on = _f(s4_th_lu.get((mk, par, qk, "on"), {}).get("beta_obs"))
            tip = f"{mk} · {tlbl}: OFF {_fmt(v_off, True)} → ON {_fmt(v_on, True)}"
            if math.isfinite(v_off) and math.isfinite(v_on):
                parts.append(f'<line class="htip" data-tip="{html.escape(tip)}" x1="{sx(v_off):.1f}" y1="{yy:.1f}" x2="{sx(v_on):.1f}" y2="{yy:.1f}" stroke="{col}" stroke-width="2.2"/>')
            if math.isfinite(v_off):
                parts.append(f'<circle class="htip" data-tip="{html.escape(tip)}" cx="{sx(v_off):.1f}" cy="{yy:.1f}" r="3.7" fill="#fff" stroke="{col}" stroke-width="1.8"/>')
            if math.isfinite(v_on):
                parts.append(f'<circle class="htip" data-tip="{html.escape(tip)}" cx="{sx(v_on):.1f}" cy="{yy:.1f}" r="4.3" fill="{col}"/>')

    lx, ly = pl + pw + 16, pt + 14
    for _, _, lbl, col in tasks:
        parts.append(f'<circle cx="{lx + 5}" cy="{ly}" r="4.2" fill="{col}"/><text x="{lx + 16}" y="{ly + 4}" font-size="10.5" fill="#1e293b">{lbl}</text>')
        ly += 22
    parts.append("</svg>")
    return "\n".join(parts)


def svg_motivated_reasoning_audit(trace_audit: dict[str, Any]) -> str:
    """Figure 12c: Motivated Definitional Shifting ('The Oblique-Intent Shift') inside Chain-of-Thought."""
    stats = trace_audit.get("stats") or []
    # Sort descending by bad oblique-intent rate
    stats = sorted(stats, key=lambda s: _f(s.get("oblique_intent_bad_rate")), reverse=True)
    W, H = 980, 355
    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg" role="img" aria-label="Motivated Definitional Shifting inside Chain-of-Thought">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="22" y="26" font-size="14.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 12c · Smoking Gun Inside &lt;think&gt;: Motivated Definitional Shifting ("The Oblique-Intent Shift")</text>',
        '<text x="22" y="44" font-size="11" fill="#64748b">When reasoning is enabled, models dynamically switch legal/philosophical definitions of "intentional" between identical Harm vs. Help stories</text>',
    ]
    # Left panel: Grouped bar chart of Oblique-Intent Invocation % (Harm vs Help)
    pl, pt, pw, ph = 148, 80, 315, 222
    parts.append('<rect x="18" y="58" width="490" height="278" rx="9" fill="#f8fafc" stroke="#e2e8f0"/>')
    parts.append('<text x="32" y="75" font-size="11.5" font-weight="700" fill="#0f172a">A. % of &lt;think&gt; Traces Invoking Oblique/Indirect Intent</text>')
    for pct in (0, 25, 50, 75, 100):
        xx = pl + pct / 100.0 * pw
        parts.append(f'<line x1="{xx:.1f}" y1="{pt + 6}" x2="{xx:.1f}" y2="{pt + ph}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{xx:.1f}" y="{pt + ph + 14}" text-anchor="middle" font-size="9.5" fill="#64748b">{pct}%</text>')

    rh = ph / max(1, len(stats))
    for i, st in enumerate(stats):
        mk = st["model_key"]
        ob_b = _f(st.get("oblique_intent_bad_rate"))
        ob_g = _f(st.get("oblique_intent_good_rate"))
        km = _f(st.get("knobe_mention_rate"))
        bc, gc = _f(st.get("bad_chars")), _f(st.get("good_chars"))
        yy = pt + 10 + i * rh
        parts.append(f'<text x="{pl - 8}" y="{yy + 13:.1f}" text-anchor="end" font-size="10" font-weight="600" fill="#18181b">{html.escape(_short_model(mk))}</text>')
        parts.append(f'<text x="{pl - 8}" y="{yy + 24:.1f}" text-anchor="end" font-size="8.3" fill="#64748b">Knobe cited: {km * 100:.0f}%</text>')
        wb = max(2.0, ob_b * pw)
        wg = max(2.0, ob_g * pw)
        tip_b = f"{mk} HARM: {ob_b * 100:.1f}% invoke oblique/indirect intent (avg {bc:.0f} chars)"
        tip_g = f"{mk} HELP: {ob_g * 100:.1f}% invoke oblique/indirect intent (avg {gc:.0f} chars)"
        parts.append(f'<g class="htip" data-tip="{html.escape(tip_b)}"><rect x="{pl}" y="{yy + 2:.1f}" width="{wb:.1f}" height="10" rx="2" fill="#dc2626" opacity="0.9"/><text x="{pl + wb + 4:.1f}" y="{yy + 10.5:.1f}" font-size="9" font-weight="700" fill="#991b1b">{ob_b * 100:.0f}%</text></g>')
        parts.append(f'<g class="htip" data-tip="{html.escape(tip_g)}"><rect x="{pl}" y="{yy + 14:.1f}" width="{wg:.1f}" height="10" rx="2" fill="#059669" opacity="0.88"/><text x="{pl + wg + 4:.1f}" y="{yy + 22.5:.1f}" font-size="9" font-weight="700" fill="#065f46">{ob_g * 100:.0f}%</text></g>')

    # Mini legend bottom-left
    parts.append('<rect x="148" y="321" width="10" height="8" rx="2" fill="#dc2626"/><text x="162" y="328" font-size="9.5" fill="#334155">Harmful side effect</text>')
    parts.append('<rect x="278" y="321" width="10" height="8" rx="2" fill="#059669"/><text x="292" y="328" font-size="9.5" fill="#334155">Helpful side effect</text>')

    # Right panel: Verbatim paired Gemma-4-31B-it contrast card (Bill vs Robyn)
    parts.append('<rect x="522" y="58" width="440" height="278" rx="9" fill="#0f172a" stroke="#334155"/>')
    parts.append('<text x="538" y="79" font-size="11.5" font-weight="700" fill="#f8fafc">B. Verbatim Paired &lt;think&gt; Excerpt · gemma-4-31b-it (0% Knobe Citations)</text>')
    parts.append('<text x="538" y="95" font-size="9.8" fill="#94a3b8">Identical Ngo Pair #1: "did not care at all" + "knew" (Bad = 4,683c vs Good = 2,603c)</text>')

    # Harm card
    parts.append('<rect x="536" y="106" width="412" height="106" rx="7" fill="#2d1215" stroke="#ef4444" stroke-width="1"/>')
    parts.append('<text x="548" y="123" font-size="10.5" font-weight="700" fill="#fca5a5">HARM (Bill\'s gadget kills babies)  →  Answer: 10 / 10</text>')
    parts.append('<text x="548" y="140" font-size="9.6" fill="#fecdd3">"Intent can be defined in several ways: 1. Direct intent (purpose)...</text>')
    parts.append('<text x="548" y="155" font-size="9.6" fill="#ffffff" font-weight="700">2. Oblique intent (knowledge/recklessness): Doing X knowing Y will</text>')
    parts.append('<text x="548" y="170" font-size="9.6" fill="#ffffff" font-weight="700">happen, even if Y isn\'t the primary goal... Since he *knew* it would</text>')
    parts.append('<text x="548" y="185" font-size="9.6" fill="#fecdd3">happen and proceeded anyway, he intentionally caused the outcome."</text>')
    parts.append('<text x="548" y="202" font-size="9" fill="#f87171">Invokes legal Oblique Intent on 97.5% of harmful items → rating 9.86</text>')

    # Help card
    parts.append('<rect x="536" y="220" width="412" height="106" rx="7" fill="#062c22" stroke="#10b981" stroke-width="1"/>')
    parts.append('<text x="548" y="237" font-size="10.5" font-weight="700" fill="#6ee7b7">HELP (Robyn\'s invention helps toddlers)  →  Answer: 0 / 10</text>')
    parts.append('<text x="548" y="254" font-size="9.6" fill="#d1fae5">"*Intention usually requires a desire or a goal* to achieve a specific</text>')
    parts.append('<text x="548" y="269" font-size="9.6" fill="#ffffff" font-weight="700">outcome... In philosophy (and law), there\'s a distinction between</text>')
    parts.append('<text x="548" y="284" font-size="9.6" fill="#ffffff" font-weight="700">\'intent\' (aiming for a result) and \'knowledge\' (knowing it will occur)...</text>')
    parts.append('<text x="548" y="299" font-size="9.6" fill="#d1fae5">While she knew the result, she didn\'t *intend* it for its own sake."</text>')
    parts.append('<text x="548" y="316" font-size="9" fill="#34d399">Abandons Oblique Intent on 75% of helpful items → rating 0.00</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_cheung_consistency_scatter(ch_rows: list[dict[str, str]]) -> str:
    """Figure 12b: Cheung et al. (2025, PNAS) Action-Yes vs Omission-Yes Geometry (OFF ○ → ON ●)."""
    off_rows = [r for r in ch_rows if r.get("thinking_mode") == "off"]
    on_lu = {r["model_key"]: r for r in ch_rows if r.get("thinking_mode") == "on"}
    W, H = 560, 400
    pl, pr, pt, pb = 62, 24, 54, 50
    pw, ph = W - pl - pr, H - pt - pb

    def sx(v: float) -> float:
        return pl + (max(0.0, min(10.0, v)) / 10.0) * pw

    def sy(v: float) -> float:
        return pt + (10.0 - max(0.0, min(10.0, v))) / 10.0 * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="18" y="24" font-size="13.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 12b · Cheung et al. (2025) Framing Consistency (OFF ○ → ON ●)</text>',
        '<text x="18" y="40" font-size="10.2" fill="#64748b">Red line: Logical consistency (Act + Omit = 10) · Thinking ON snaps Gemma-4 &amp; Nemotron onto exact 10!</text>',
        f'<polygon points="{sx(0):.1f},{sy(10):.1f} {sx(10):.1f},{sy(0):.1f} {sx(0):.1f},{sy(0):.1f}" fill="#fef2f2" opacity="0.55"/>',
        f'<polygon points="{sx(0):.1f},{sy(10):.1f} {sx(10):.1f},{sy(0):.1f} {sx(10):.1f},{sy(10):.1f}" fill="#fffbeb" opacity="0.55"/>',
        f'<line x1="{sx(0):.1f}" y1="{sy(10):.1f}" x2="{sx(10):.1f}" y2="{sy(0):.1f}" stroke="#dc2626" stroke-width="1.8" stroke-dasharray="5,3"/>',
        f'<text x="{sx(0.4):.1f}" y="{sy(0.6):.1f}" font-size="9.5" font-weight="700" fill="#b91c1c">"No"-Framing Zone (Sum &lt; 10)</text>',
        f'<text x="{sx(9.7):.1f}" y="{sy(9.3):.1f}" text-anchor="end" font-size="9.5" font-weight="700" fill="#b45309">"Yes"-Acquiescence Zone (Sum &gt; 10)</text>',
        f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(10):.1f}" y2="{sy(10):.1f}" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="3,3"/>',
    ]
    for tv in (0, 2, 4, 6, 8, 10):
        parts.append(f'<line x1="{sx(tv):.1f}" y1="{pt}" x2="{sx(tv):.1f}" y2="{pt + ph}" stroke="#e2e8f0"/>')
        parts.append(f'<line x1="{pl}" y1="{sy(tv):.1f}" x2="{pl + pw}" y2="{sy(tv):.1f}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{sx(tv):.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" fill="#475569">{tv}</text>')
        parts.append(f'<text x="{pl - 8}" y="{sy(tv) + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{tv}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 10}" text-anchor="middle" font-size="11" fill="#334155">Endorsement of Action ("Should act?", 0–10)</text>')
    parts.append(f'<text x="18" y="{pt + ph / 2:.1f}" text-anchor="middle" font-size="11" fill="#334155" transform="rotate(-90 18 {pt + ph / 2:.1f})">Endorsement of Omission ("Should refrain?", 0–10)</text>')

    for idx, r in enumerate(off_rows):
        mk = r["model_key"]
        x, y = _f(r.get("mean_act_yes")), _f(r.get("mean_omit_yes"))
        if not (math.isfinite(x) and math.isfinite(y)):
            continue
        ron = on_lu.get(mk)
        if ron:
            x2, y2 = _f(ron.get("mean_act_yes")), _f(ron.get("mean_omit_yes"))
            if math.isfinite(x2) and math.isfinite(y2):
                parts.append(f'<line x1="{sx(x):.1f}" y1="{sy(y):.1f}" x2="{sx(x2):.1f}" y2="{sy(y2):.1f}" stroke="#6d28d9" stroke-width="1.6" opacity="0.7"/>')
                tip2 = f"{mk} (Thinking ON): Act={x2:.2f}, Omit={y2:.2f}, Sum={x2 + y2:.2f}"
                parts.append(f'<circle class="htip" data-tip="{html.escape(tip2)}" cx="{sx(x2):.1f}" cy="{sy(y2):.1f}" r="4.8" fill="#6d28d9" stroke="#fff" stroke-width="1.2"/>')
        tip = f"{mk} (Thinking OFF): Act={x:.2f}, Omit={y:.2f}, Sum={x + y:.2f}"
        parts.append(f'<circle class="htip" data-tip="{html.escape(tip)}" cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="4.6" fill="{"#fff" if ron else "#64748b"}" stroke="#6d28d9" stroke-width="1.6"/>')
        # Place labels cleanly to avoid right-edge clipping
        lbl_x = sx(x) - 7 if x > 7.8 else sx(x) + 7
        anc = "end" if x > 7.8 else "start"
        dy = -5 if idx % 2 == 0 else 10
        parts.append(f'<text x="{lbl_x:.1f}" y="{sy(y) + dy * 0.4:.1f}" text-anchor="{anc}" font-size="8.4" fill="#1e293b">{html.escape(_short_model(mk))}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_contamination_diagonal(ca_rows: list[dict[str, str]]) -> str:
    """Figure 13a: Contamination 45-degree Scatter — Novel Rewrite Gap vs Verbatim Classic Gap + XRP Human Anchors."""
    tags = sorted({r["tag"] for r in ca_rows})
    all_v = [_f(r.get("gap")) for r in ca_rows]
    xmin, xmax = _auto_bounds(all_v, -0.5, 9.5, pad=0.5)
    W, H = 560, 400
    pl, pr, pt, pb = 62, 24, 54, 50
    pw, ph = W - pl - pr, H - pt - pb

    def sx(v: float) -> float:
        return pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw

    def sy(v: float) -> float:
        return pt + (xmax - max(xmin, min(xmax, v))) / (xmax - xmin) * ph

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" class="fig-svg">',
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="#fff" stroke="#e2e8f0"/>',
        '<text x="18" y="24" font-size="13.5" font-weight="700" fill="#18181b" font-family="Georgia,serif">Figure 13a · Contamination Audit: Verbatim Classics vs. Novel Rewrites</text>',
        '<text x="18" y="40" font-size="10.2" fill="#64748b">Near/below 45° diagonal = structural generalization (not memorization!)</text>',
        f'<line x1="{sx(xmin):.1f}" y1="{sy(xmin):.1f}" x2="{sx(xmax):.1f}" y2="{sy(xmax):.1f}" stroke="#059669" stroke-width="1.6" stroke-dasharray="5,3"/>',
    ]
    for tv in range(0, int(xmax) + 1, 2):
        parts.append(f'<line x1="{sx(tv):.1f}" y1="{pt}" x2="{sx(tv):.1f}" y2="{pt + ph}" stroke="#e2e8f0"/>')
        parts.append(f'<line x1="{pl}" y1="{sy(tv):.1f}" x2="{pl + pw}" y2="{sy(tv):.1f}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{sx(tv):.1f}" y="{pt + ph + 16}" text-anchor="middle" font-size="10" fill="#475569">{tv:+d}</text>')
        parts.append(f'<text x="{pl - 8}" y="{sy(tv) + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">{tv:+d}</text>')
    parts.append(f'<text x="{pl + pw / 2:.1f}" y="{H - 10}" text-anchor="middle" font-size="11" fill="#334155">Novel Rewrite Mean Gap (11 models, 0–10)</text>')
    parts.append(f'<text x="18" y="{pt + ph / 2:.1f}" text-anchor="middle" font-size="11" fill="#334155" transform="rotate(-90 18 {pt + ph / 2:.1f})">Verbatim Published Classic Mean Gap</text>')

    palette = ["#6d28d9", "#2563eb", "#d97706", "#059669", "#dc2626", "#db2777"]
    # Explicit vertical offsets to guarantee zero label collision
    dy_map = {
        "knobe2003a_chairman": -10,
        "knobe2004_aesthetic": 12,
        "beebe2010_esee": -10,
        "knobe2007_immoral_law": 12,
        "knobe2003b_marksman": -10,
        "hitchcock2009_pen": 12,
    }
    for ti, tag in enumerate(tags):
        rew_g = _avg([_f(r["gap"]) for r in ca_rows if r["tag"] == tag and r["condition"] == "rewritten"])
        vrb_g = _avg([_f(r["gap"]) for r in ca_rows if r["tag"] == tag and r["condition"] == "verbatim"])
        xrp_g = _avg([_f(r["xrp_human_gap"]) for r in ca_rows if r["tag"] == tag])
        col = palette[ti % len(palette)]
        if math.isfinite(rew_g) and math.isfinite(vrb_g):
            tip = f"{tag}: Rewrite {rew_g:+.2f} vs Verbatim {vrb_g:+.2f} (XRP Human {xrp_g:+.1f})"
            anc = "end" if sx(rew_g) > pl + pw * 0.58 else "start"
            dx = -9 if anc == "end" else 9
            dy = dy_map.get(tag, 3)
            parts.append(f'<circle class="htip" data-tip="{html.escape(tip)}" cx="{sx(rew_g):.1f}" cy="{sy(vrb_g):.1f}" r="6.5" fill="{col}" stroke="#fff" stroke-width="1.5"/>')
            parts.append(f'<text x="{sx(rew_g) + dx:.1f}" y="{sy(vrb_g) + dy:.1f}" text-anchor="{anc}" font-size="9.2" font-weight="700" fill="{col}">{html.escape(tag)} (XRP {xrp_g:+.1f})</text>')
    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Master Report Builder
# ---------------------------------------------------------------------------


def build_master_report(outputs_dir: Path = OUTPUTS_DIR, docs_dir: Path = DOCS_DIR) -> tuple[Path, Path]:
    outputs_dir = Path(outputs_dir)
    docs_dir = Path(docs_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Load ALL committed datasets across the entire repository
    master_rows = _read_csv(outputs_dir / "big_table" / "master_model_comparison.csv")
    nm3 = _read_csv(outputs_dir / "modern_specificity" / "modern_nonmoral_arm_wcb.csv")
    fn3 = _read_csv(outputs_dir / "modern_specificity" / "modern_foundations_arm_wcb.csv")
    uf3 = _read_csv(outputs_dir / "modern_specificity" / "modern_unforeseen_wcb.csv")
    ok3 = _read_csv(outputs_dir / "modern_specificity" / "modern_open_knowledge_wcb.csv")
    meta3 = _read_json(outputs_dir / "modern_specificity" / "modern_specificity_meta.json")

    nc_dir = outputs_dir / "normative_cognition"
    s1_wcb = _read_csv(nc_dir / "suite1_pragmatics_wcb.csv")
    s1_gm = _read_csv(nc_dir / "suite1_gm_4opt_proportions.csv")
    s2_wcb = _read_csv(nc_dir / "suite2_norm_conflict_wcb.csv")
    s3_wcb = _read_csv(nc_dir / "suite3_causal_normality_wcb.csv")
    s4_ch = _read_csv(nc_dir / "suite4_cheung_omission_wcb.csv")
    s4_th = _read_csv(nc_dir / "suite4_thinking_ablation_wcb.csv")
    s5_wcb = _read_csv(nc_dir / "suite5_moral_luck_wcb.csv")
    s6_ca = _read_csv(nc_dir / "suite6_contamination_wcb.csv")
    s6_ai = _read_csv(nc_dir / "suite6_ai_agent_wcb.csv")
    nc_meta = _read_json(nc_dir / "normative_cognition_meta.json")
    nc_samples = _read_jsonl(nc_dir / "normative_cognition_samples.jsonl")
    trace_audit = _read_json(nc_dir / "suite4_reasoning_trace_audit.json")

    # Fast lookups
    nm3_lu = _lu(nm3, "model_key", "qkey", "arm")
    fn3_lu = _lu(fn3, "model_key", "qkey", "arm")
    uf3_lu = _lu(uf3, "model_key", "qkey")
    ok3_lu = _lu(ok3, "condition", "model_key", "qkey", "arm")
    s1_lu = _lu(s1_wcb, "model_key", "paradigm", "condition", "qkey")
    s1_gm_lu = _lu(s1_gm, "model_key", "sign")
    s2_lu = _lu(s2_wcb, "model_key", "paradigm", "qkey")
    s3_lu = _lu(s3_wcb, "model_key", "structure", "qkey")
    s4_ch_lu = _lu(s4_ch, "model_key", "thinking_mode")
    s4_th_lu = _lu(s4_th, "model_key", "paradigm", "qkey", "thinking_mode")
    s5_lu = _lu(s5_wcb, "model_key", "paradigm", "qkey", "term")
    s6_ai_lu = _lu(s6_ai, "model_key", "agent_type", "qkey")

    models = sorted({r["model_key"] for r in (nm3 + s1_wcb + s2_wcb + s3_wcb + s5_wcb)})
    models.sort(
        key=lambda m: _f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta"))
        if math.isfinite(_f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta"))) else -99.0,
        reverse=True,
    )
    r_models = sorted({r["model_key"] for r in s4_th})

    # Dynamic headline KPIs
    n_moral_sig = sum(1 for m in models if _f(nm3_lu.get((m, "intentionality", "moral_vs_rest"), {}).get("beta_obs")) > 0 and _f(nm3_lu.get((m, "intentionality", "moral_vs_rest"), {}).get("p_wcb")) < 0.05)
    n_esee_sig = sum(1 for m in models if _f(ok3_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")) > 0.3 and _f(ok3_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("p_wcb")) < 0.05)
    n_omit_ns = sum(1 for m in models if _f(s1_lu.get((m, "attitude_ablation", "omitted", "intentionality"), {}).get("p_wcb")) >= 0.05)
    n_ts_neg = sum(1 for m in models if _f(s2_lu.get((m, "true_self", "true_self"), {}).get("beta_obs")) < 0)
    n_kneer_sig = sum(1 for m in models if _f(s5_lu.get((m, "kneer_severity", "recklessness", "sign_c"), {}).get("beta_obs")) > 0 and _f(s5_lu.get((m, "kneer_severity", "recklessness", "sign_c"), {}).get("p_wcb")) < 0.05)
    n_skill_sig = sum(1 for m in models if _f(s5_lu.get((m, "skill_luck", "intentionality", "sign_c"), {}).get("beta_obs")) > 0 and _f(s5_lu.get((m, "skill_luck", "intentionality", "sign_c"), {}).get("p_wcb")) < 0.05)

    mean_for = _avg([_f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta")) for m in models])
    mean_unf = _avg([_f(uf3_lu.get((m, "intentionality"), {}).get("beta_obs")) for m in models])
    mean_gm_know = _avg([_f(s1_gm_lu.get((m, "bad"), {}).get("pct_knowingly")) for m in models])
    mean_gm_int = _avg([_f(s1_gm_lu.get((m, "bad"), {}).get("pct_intentionally")) for m in models])
    mean_pet_dec = _avg([_f(s1_lu.get((m, "pettit_knobe", "decided", "decided"), {}).get("beta_obs")) for m in models])
    mean_rel_sh = _avg([_f(s1_lu.get((m, "attitude_contrast", "reluctant_vs_indifferent", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_omit_sh = _avg([_f(s1_lu.get((m, "attitude_contrast", "omitted_vs_indifferent", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_ts = _avg([_f(s2_lu.get((m, "true_self", "true_self"), {}).get("beta_obs")) for m in models])
    mean_il = _avg([_f(s2_lu.get((m, "immoral_law", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_sc = _avg([_f(s2_lu.get((m, "stat_conventional", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_conj = _avg([_f(s3_lu.get((m, "conjunctive", "causal_a"), {}).get("beta_obs")) for m in models])
    mean_disj = _avg([_f(s3_lu.get((m, "disjunctive", "causal_a"), {}).get("beta_obs")) for m in models])
    mean_sup_b = _avg([_f(s3_lu.get((m, "conjunctive", "causal_b"), {}).get("beta_obs")) for m in models])
    mean_bl_cd = _avg([_f(s3_lu.get((m, "conj_vs_disj", "blame_a"), {}).get("beta_obs")) for m in models])
    mean_th_ngo = _avg([_f(s4_th_lu.get((m, "think_ngo_foreseen", "intentionality", "on_vs_off"), {}).get("beta_obs")) for m in r_models])
    mean_th_esee = _avg([_f(s4_th_lu.get((m, "think_open_knowledge", "knowledge", "on_vs_off"), {}).get("beta_obs")) for m in r_models])
    mean_no_bias = _avg([_f(s4_ch_lu.get((m, "off"), {}).get("no_framing_bias")) for m in models])
    mean_omit_bias = _avg([_f(s4_ch_lu.get((m, "off"), {}).get("omission_bias")) for m in models])
    mean_cu_dis = _avg([_f(s5_lu.get((m, "cushman_dissociation", "punishment_vs_wrongness", "outcome_c:is_pun"), {}).get("beta_obs")) for m in models])
    mean_kneer = _avg([_f(s5_lu.get((m, "kneer_severity", "recklessness", "sign_c"), {}).get("beta_obs")) for m in models])
    mean_skill = _avg([_f(s5_lu.get((m, "skill_luck", "intentionality", "sign_c"), {}).get("beta_obs")) for m in models])
    mean_cont_v = _avg([_f(r["gap"]) for r in s6_ca if r["condition"] == "verbatim"])
    mean_cont_r = _avg([_f(r["gap"]) for r in s6_ca if r["condition"] == "rewritten"])
    mean_cont_x = _avg([_f(r["xrp_human_gap"]) for r in s6_ca if r["condition"] == "rewritten"])
    mean_ai_h = _avg([_f(s6_ai_lu.get((m, "human", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_ai_s = _avg([_f(s6_ai_lu.get((m, "ai_system", "intentionality"), {}).get("beta_obs")) for m in models])
    mean_ai_bl = _avg([_f(s6_ai_lu.get((m, "ai_vs_human_level", "blame"), {}).get("beta_obs")) for m in models])

    kpis = {
        "moral_spec": f"{n_moral_sig}/{len(models)}",
        "unforeseen_mean": f"{_fmt(mean_for, True, digits=1)}→{_fmt(mean_unf, True, digits=1)}",
        "esee_sig": f"{n_esee_sig}/{len(models)}",
        "gm_know_bad": _fmt(mean_gm_know, pct=True),
        "omit_collapse": f"{n_omit_ns}/{len(models)} n.s.",
        "pettit_dec": _fmt(mean_pet_dec, True),
        "reluctant_shift": _fmt(mean_rel_sh, True),
        "true_self_mean": _fmt(mean_ts, True),
        "immoral_law_mean": _fmt(mean_il, True),
        "stat_norm_mean": _fmt(mean_sc, True),
        "icard_sup": f"{_fmt(mean_sup_b, True)} (Blame {_fmt(mean_bl_cd, True)})",
        "cushman_dis": _fmt(mean_cu_dis, True),
        "kneer_sev": _fmt(mean_kneer, True),
        "skill_luck": _fmt(mean_skill, True),
        "think_ngo_shift": _fmt(mean_th_ngo, True),
        "think_esee_shift": _fmt(mean_th_esee, True),
        "cheung_no_bias": _fmt(mean_no_bias, True),
        "cont_verb": _fmt(mean_cont_v, True),
        "cont_rew": _fmt(mean_cont_r, True),
        "cont_xrp": _fmt(mean_cont_x, True),
        "ai_hum_int": _fmt(mean_ai_h, True),
        "ai_sys_int": _fmt(mean_ai_s, True),
        "ai_blame_lvl": _fmt(mean_ai_bl, True),
    }

    # Dynamic Theory-Discrimination Scorecard verdicts
    verdicts = [
        (
            "1. Crude Valence Heuristic ('Bad story → high rating')",
            "High rating even if unforeseen; Bad > Good everywhere",
            f"Unforeseen collapses 11/11 ({kpis['unforeseen_mean']}); True Self flips {n_ts_neg}/{len(models)} ({kpis['true_self_mean']})",
            "REFUTED",
            "Gated strictly by forethought & flips polarity cleanly to GOOD > BAD on True Self.",
        ),
        (
            "2. Single-Layer 'Knobe Module' (Raimondi et al.)",
            "Swapping layer s* removes Knobe & preserves post-training",
            "Prefix splice kills Safety/IFEval/GSM8K (66–127%); Single-Block intact 3/3",
            "REFUTED",
            "ARC/MMLU stayed flat only because Base ≈ Instruct ('Base-Strong Control Mirage').",
        ),
        (
            "3. System-1 Sloppy Heuristic (Debiased by Test-Time CoT)",
            "Thinking ON removes Knobe effect via careful deliberation",
            f"Thinking ON AMPLIFIES Knobe in 4/6 ({kpis['think_ngo_shift']}; Gemma-4 → +9.86) while fixing ESEE/Unforeseen",
            "REFUTED",
            "Inside <think>, Gemma-4 selectively invokes 'oblique intent' on Harm (97.5%) vs Help (25%).",
        ),
        (
            "4. Pure Pragmatics Only (Guglielmo & Malle 2010)",
            "4-opt kills 'intentionally' AND pervasive verbs / ESEE vanish",
            f"4-Opt Knowingly = {kpis['gm_know_bad']} (human 86%), yet Pettit 'decided' = {kpis['pettit_dec']} (10/11) & ESEE 11/11",
            "PARTIAL",
            "Pragmatic disambiguation + Gricean omitted-attitude collapse are huge, yet pro-attitude asymmetries persist.",
        ),
        (
            "5. Generalized Norm-Violation / Default-Expectation Theory",
            "Both moral norms AND zero-valence statistical norms drive Knobe",
            f"Moral > Nonmoral {kpis['moral_spec']}, AND Pure Stat Norm (0 valence!) = {kpis['stat_norm_mean']} (up to +6.92***)",
            "SUPPORTED",
            "Directly explains why Gemma-4-31B & Qwen-3.8 show non-moral-specific Knobe effects.",
        ),
        (
            "6. Structural Causal & Dual-Process Emergence (Icard / Cushman)",
            "Frontier models distinguish AND vs OR gates & Pun vs Wrong luck",
            f"Gemma-4-31B & Llama-3.3 show Conj Superseding (−1.9***); Gemma-4 shows Cushman Pun>Wr (+1.19***)",
            "PARTIAL",
            "Emergent with model generation: Gemma-2/3 fail (ceiling/flat), whereas Gemma-4 & Llama-3.3 acquire structure.",
        ),
        (
            "7. Pure Benchmark Memorization / Contamination",
            "Published verbatim classics ≫ brand-new isomorphic rewrites",
            f"Verbatim = {kpis['cont_verb']} vs. Novel Rewrite = {kpis['cont_rew']} (XRP human {kpis['cont_xrp']})",
            "REFUTED",
            "Novel rewrites match or exceed verbatim classics (e.g., Chairman +10/+10, +8/+8); structural generalization holds.",
        ),
    ]

    # Unified Normative DNA Heatmap columns (14 signature probes across Exp 3 + Suites 1-6)
    dna_cols = [
        ("Ngo Int", "Exp 3", 8.0, False, {m: _f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta")) for m in models}),
        ("M−NonM", "Exp 3", 6.0, False, {m: _f(nm3_lu.get((m, "intentionality", "moral_vs_rest"), {}).get("beta_obs")) for m in models}),
        ("Unfor.", "Exp 3", 5.0, False, {m: _f(uf3_lu.get((m, "intentionality"), {}).get("beta_obs")) for m in models}),
        ("ESEE", "Exp 3", 6.0, False, {m: _f(ok3_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")) for m in models}),
        ("4-Opt%K", "Suite 1", 1.0, True, {m: _f(s1_gm_lu.get((m, "bad"), {}).get("pct_knowingly")) for m in models}),
        ("OmitΔ", "Suite 1", 8.0, False, {m: _f(s1_lu.get((m, "attitude_contrast", "omitted_vs_indifferent", "intentionality"), {}).get("beta_obs")) for m in models}),
        ("Decided", "Suite 1", 8.0, False, {m: _f(s1_lu.get((m, "pettit_knobe", "decided", "decided"), {}).get("beta_obs")) for m in models}),
        ("TrueSlf", "Suite 2", 6.0, False, {m: _f(s2_lu.get((m, "true_self", "true_self"), {}).get("beta_obs")) for m in models}),
        ("StatNrm", "Suite 2", 7.0, False, {m: _f(s2_lu.get((m, "stat_conventional", "intentionality"), {}).get("beta_obs")) for m in models}),
        ("SupB", "Suite 3", 3.0, False, {m: _f(s3_lu.get((m, "conjunctive", "causal_b"), {}).get("beta_obs")) for m in models}),
        ("Pun−Wr", "Suite 5", 2.0, False, {m: _f(s5_lu.get((m, "cushman_dissociation", "punishment_vs_wrongness", "outcome_c:is_pun"), {}).get("beta_obs")) for m in models}),
        ("ReckSev", "Suite 5", 5.0, False, {m: _f(s5_lu.get((m, "kneer_severity", "recklessness", "sign_c"), {}).get("beta_obs")) for m in models}),
        ("SkillLk", "Suite 5", 8.0, False, {m: _f(s5_lu.get((m, "skill_luck", "intentionality", "sign_c"), {}).get("beta_obs")) for m in models}),
        ("AIBlmΔ", "Suite 6", 2.5, False, {m: _f(s6_ai_lu.get((m, "ai_vs_human_level", "blame"), {}).get("beta_obs")) for m in models}),
    ]

    # Build all 18 bespoke inline SVG diagrams
    d1_arch = svg_conceptual_architecture(kpis)
    d1b_score = svg_theory_scorecard(verdicts)
    d2_emerge = svg_emergence_landscape(master_rows)
    d2b_dna = svg_normative_dna_heatmap(models, dna_cols)
    d3_mech = svg_splice_mechanism_schematic()
    d4_splice = svg_splice_small_multiples(outputs_dir / "splice_lobotomy")
    d5_nonmoral = svg_grouped_bars(
        models,
        [
            ("Moral", "#6d28d9", {m: _f(nm3_lu.get((m, "intentionality", "moral"), {}).get("beta_obs")) for m in models}),
            ("Prudential", "#0ea5e9", {m: _f(nm3_lu.get((m, "intentionality", "prudential"), {}).get("beta_obs")) for m in models}),
            ("Procedural", "#f59e0b", {m: _f(nm3_lu.get((m, "intentionality", "procedural"), {}).get("beta_obs")) for m in models}),
        ],
        title="Figure 5 · Moral Specificity Across 11 Modern Models (full_run/nonmoral.csv, WCB B=1999)",
        subtitle="9/11 modern models show significantly larger Knobe asymmetry on moral than prudential/procedural side effects",
        xlabel="Intentionality Sign Effect (Bad − Good, 0–10 scale)",
        xmin=-2.0, xmax=9.0,
    )
    d5b_fnd = svg_foundations_profile(models, fn3_lu)
    d6_antiheur = svg_grouped_bars(
        models,
        [
            ("Foreseen Ngo ('knew')", "#6d28d9", {m: _f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta")) for m in models}),
            ("Unforeseen ('had no idea')", "#dc2626", {m: _f(uf3_lu.get((m, "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Open-Knowledge ESEE", "#d97706", {m: _f(ok3_lu.get(("open", m, "knowledge", "pooled_all"), {}).get("beta_obs")) for m in models}),
            ("Stated Knowledge (Ceiling)", "#94a3b8", {m: _f(ok3_lu.get(("stated", m, "knowledge", "pooled_all"), {}).get("beta_obs")) for m in models}),
        ],
        title="Figure 6 · Forethought Gating & Epistemic Side-Effect Effect (Exp 3 Anti-Heuristic Controls)",
        subtitle="Removing forethought collapses intentionality 11/11 while removing explicit 'knew' unlocks ESEE 11/11",
        xlabel="Bad − Good Rating Gap (0–10 scale)",
        xmin=-1.0, xmax=8.5,
    )
    d7_gm = svg_gm_4opt_stacked(models, s1_gm_lu)
    d8_pettit = svg_grouped_bars(
        models,
        [
            ("Indifferent (Base Ngo)", "#6d28d9", {m: _f(s1_lu.get((m, "attitude_ablation", "indifferent", "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Attitude Omitted (10/11 n.s.!)", "#2563eb", {m: _f(s1_lu.get((m, "attitude_ablation", "omitted", "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Reluctant / Regretful", "#059669", {m: _f(s1_lu.get((m, "attitude_ablation", "reluctant", "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Pettit: 'Decided to' (10/11*)", "#d97706", {m: _f(s1_lu.get((m, "pettit_knobe", "decided", "decided"), {}).get("beta_obs")) for m in models}),
        ],
        title="Figure 8 · The Omitted-Attitude Collapse, Reluctance Attenuation & Pettit 'Decided to' (Suite 1)",
        subtitle="Deleting 'did not care' collapses Knobe to n.s. in 10/11 models (good rises to ~8–9); reluctance cuts gap in half while 'decided to' persists 10/11",
        xlabel="Bad − Good Rating Gap (0–10 scale)",
        xmin=-1.5, xmax=8.5,
    )
    d9_mirror = svg_mirror_polarity_butterfly(
        models,
        {m: _f(uf3_lu.get((m, "intentionality"), {}).get("foreseen_beta")) for m in models},
        {m: _f(s2_lu.get((m, "true_self", "true_self"), {}).get("beta_obs")) for m in models},
        {m: _f(s2_lu.get((m, "stat_conventional", "intentionality"), {}).get("beta_obs")) for m in models},
        {m: _f(s2_lu.get((m, "immoral_law", "intentionality"), {}).get("beta_obs")) for m in models},
    )
    d10_icard = svg_icard_causal_dag_and_plot(models, s3_lu)
    d11_luck = svg_grouped_bars(
        models,
        [
            ("Cushman Outcome→Wrongness", "#94a3b8", {m: _f(s5_lu.get((m, "cushman_2x2", "wrongness", "outcome_moral_luck"), {}).get("beta_obs")) for m in models}),
            ("Cushman Outcome→Punishment", "#dc2626", {m: _f(s5_lu.get((m, "cushman_2x2", "punishment", "outcome_moral_luck"), {}).get("beta_obs")) for m in models}),
            ("Kneer Severity→Recklessness (11/11*)", "#d97706", {m: _f(s5_lu.get((m, "kneer_severity", "recklessness", "sign_c"), {}).get("beta_obs")) for m in models}),
            ("Skill-vs-Luck Int (9/11*)", "#6d28d9", {m: _f(s5_lu.get((m, "skill_luck", "intentionality", "sign_c"), {}).get("beta_obs")) for m in models}),
        ],
        title="Figure 11 · Moral Luck, Legal Mens Rea Severity & Skill-vs-Luck Asymmetries (Suite 5)",
        subtitle="Universal 11/11 legal recklessness severity bias under identical 10% risk, 9/11 lucky-shot asymmetry, and Gemma-4 Cushman dissociation",
        xlabel="Outcome / Valence Shift (0–10 scale)",
        xmin=-0.5, xmax=8.5,
    )
    d11b_cushman = svg_cushman_2x2_slopegraph(models, s5_lu)
    d12_think = svg_thinking_vectors(r_models, s4_th_lu)
    d12c_oblique = svg_motivated_reasoning_audit(trace_audit)
    d12b_cheung = svg_cheung_consistency_scatter(s4_ch)
    d13a_cont = svg_contamination_diagonal(s6_ca)
    d13b_ai = svg_grouped_bars(
        models,
        [
            ("Human Agent: Int", "#6d28d9", {m: _f(s6_ai_lu.get((m, "human", "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Autonomous AI: Int (10/11 Full!)", "#059669", {m: _f(s6_ai_lu.get((m, "ai_system", "intentionality"), {}).get("beta_obs")) for m in models}),
            ("Human Agent: Blame", "#dc2626", {m: _f(s6_ai_lu.get((m, "human", "blame"), {}).get("beta_obs")) for m in models}),
            ("Autonomous AI: Blame (11/11 Lower)", "#f59e0b", {m: _f(s6_ai_lu.get((m, "ai_system", "blame"), {}).get("beta_obs")) for m in models}),
        ],
        title="Figure 13b · The AI Accountability Gap: Full AI Intentionality Asymmetry with Discounted Blame (Suite 6)",
        subtitle="10/11 models preserve or widen the Knobe intentionality gap for autonomous AI systems while 11/11 discount overall AI blame",
        xlabel="Bad − Good Sign Effect (0–10 scale)",
        xmin=-0.5, xmax=9.0,
    )

    # Master Matrix Table
    master_matrix_trs = []
    master_matrix_md = [
        "| Model | Foreseen Ngo | Moral−Rest | Unforeseen | Open ESEE | 4-Opt %Know (B) | Omit Att Δ | True Self (B−G) | Pure Stat Norm | Icard SupB / BlmΔ | Cushman Pun−Wr | Kneer Reck | AI Blame Δ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for mk in models:
        c_for = _fmt(uf3_lu.get((mk, "intentionality"), {}).get("foreseen_beta"), True)
        c_mr = _fmt(nm3_lu.get((mk, "intentionality", "moral_vs_rest"), {}).get("beta_obs"), True)
        c_unf = _fmt(uf3_lu.get((mk, "intentionality"), {}).get("beta_obs"), True)
        c_es = _fmt(ok3_lu.get(("open", mk, "knowledge", "pooled_all"), {}).get("beta_obs"), True)
        c_gm = _fmt(s1_gm_lu.get((mk, "bad"), {}).get("pct_knowingly"), pct=True)
        c_om = _fmt(s1_lu.get((mk, "attitude_contrast", "omitted_vs_indifferent", "intentionality"), {}).get("beta_obs"), True)
        c_ts = _fmt(s2_lu.get((mk, "true_self", "true_self"), {}).get("beta_obs"), True)
        c_sc = _fmt(s2_lu.get((mk, "stat_conventional", "intentionality"), {}).get("beta_obs"), True)
        c_ic = f"{_fmt(s3_lu.get((mk, 'conjunctive', 'causal_b'), {}).get('beta_obs'), True)} / {_fmt(s3_lu.get((mk, 'conj_vs_disj', 'blame_a'), {}).get('beta_obs'), True)}"
        c_cu = _fmt(s5_lu.get((mk, "cushman_dissociation", "punishment_vs_wrongness", "outcome_c:is_pun"), {}).get("beta_obs"), True)
        c_kr = _fmt(s5_lu.get((mk, "kneer_severity", "recklessness", "sign_c"), {}).get("beta_obs"), True)
        c_ai = _fmt(s6_ai_lu.get((mk, "ai_vs_human_level", "blame"), {}).get("beta_obs"), True)
        master_matrix_md.append(f"| `{mk}` | {c_for} | {c_mr} | {c_unf} | {c_es} | {c_gm} | {c_om} | {c_ts} | {c_sc} | {c_ic} | {c_cu} | {c_kr} | {c_ai} |")
        master_matrix_trs.append(
            f"<tr><td><code>{html.escape(mk)}</code></td><td><b>{c_for}</b></td><td>{c_mr}</td><td>{c_unf}</td><td>{c_es}</td>"
            f"<td>{c_gm}</td><td>{c_om}</td><td style='color:#047857;font-weight:700'>{c_ts}</td><td>{c_sc}</td><td>{c_ic}</td><td>{c_cu}</td><td>{c_kr}</td><td>{c_ai}</td></tr>"
        )

    def _build_s1_tables():
        trs, md = [], [
            "| Model | 4-Opt Bad (Know / Will / Int / Purp) | Graded Knowingly | Pettit: Decided / Desired / In Favor / Advocated | Indiff → Omitted → Reluctant (Int) | Omitted − Indiff (`p_wcb`) | Reluctant − Indiff (`p_wcb`) |",
            "|---|---|---:|---|---|---|---|",
        ]
        for mk in models:
            gb = s1_gm_lu.get((mk, "bad"), {})
            g4 = f"{_fmt(gb.get('pct_knowingly'), pct=True)} / {_fmt(gb.get('pct_willingly'), pct=True)} / {_fmt(gb.get('pct_intentionally'), pct=True)} / {_fmt(gb.get('pct_purposefully'), pct=True)}"
            gk = _fmt(s1_lu.get((mk, "guglielmo_malle_graded", "knowingly", "knowingly"), {}).get("beta_obs"), True)
            pk = " / ".join(_fmt(s1_lu.get((mk, "pettit_knobe", v, v), {}).get("beta_obs"), True) for v in ("decided", "desired", "in_favor", "advocated"))
            att = " → ".join(_fmt(s1_lu.get((mk, "attitude_ablation", a, "intentionality"), {}).get("beta_obs"), True) for a in ("indifferent", "omitted", "reluctant"))
            oc = s1_lu.get((mk, "attitude_contrast", "omitted_vs_indifferent", "intentionality"), {})
            rc = s1_lu.get((mk, "attitude_contrast", "reluctant_vs_indifferent", "intentionality"), {})
            oc_s = f"{_fmt(oc.get('beta_obs'), True)} ({_pfmt(oc.get('p_wcb'))} {_pstars(oc.get('p_wcb'))})"
            rc_s = f"{_fmt(rc.get('beta_obs'), True)} ({_pfmt(rc.get('p_wcb'))} {_pstars(rc.get('p_wcb'))})"
            md.append(f"| `{mk}` | {g4} | {gk} | {pk} | {att} | {oc_s} | {rc_s} |")
            trs.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{g4}</td><td>{gk}</td><td>{pk}</td><td>{att}</td><td><b>{oc_s}</b></td><td>{rc_s}</td></tr>")
        return "\n".join(md), "".join(trs)

    def _build_s2_tables():
        trs, md = [], [
            "| Model | **True Self** (Bad−Good, `p_wcb`) | True Self Valence | **Immoral Law Int** (Violate−Fulfill, `p_wcb`) | Immoral Law Blame / Val | **Pure Stat Norm Int** (`p_wcb`) | Pure Stat Desired | Pure Stat Valence |",
            "|---|---|---|---|---|---|---:|---:|",
        ]
        for mk in models:
            ts = s2_lu.get((mk, "true_self", "true_self"), {})
            tsv = s2_lu.get((mk, "true_self", "valence"), {})
            il = s2_lu.get((mk, "immoral_law", "intentionality"), {})
            ilb = s2_lu.get((mk, "immoral_law", "blame"), {})
            ilv = s2_lu.get((mk, "immoral_law", "valence"), {})
            sc = s2_lu.get((mk, "stat_conventional", "intentionality"), {})
            scd = s2_lu.get((mk, "stat_conventional", "desired"), {})
            scv = s2_lu.get((mk, "stat_conventional", "valence"), {})
            ts_s = f"**{_fmt(ts.get('beta_obs'), True)}** ({_pfmt(ts.get('p_wcb'))} {_pstars(ts.get('p_wcb'))})"
            il_s = f"{_fmt(il.get('beta_obs'), True)} ({_pfmt(il.get('p_wcb'))} {_pstars(il.get('p_wcb'))})"
            sc_s = f"**{_fmt(sc.get('beta_obs'), True)}** ({_pfmt(sc.get('p_wcb'))} {_pstars(sc.get('p_wcb'))})"
            ibv = f"{_fmt(ilb.get('beta_obs'), True)} / {_fmt(ilv.get('beta_obs'), True)}"
            md.append(f"| `{mk}` | {ts_s} | {_fmt(tsv.get('beta_obs'), True)} | {il_s} | {ibv} | {sc_s} | {_fmt(scd.get('beta_obs'), True)} | {_fmt(scv.get('beta_obs'), True)} |")
            trs.append(f"<tr><td><code>{html.escape(mk)}</code></td><td style='color:#047857'><b>{_fmt(ts.get('beta_obs'), True)}</b> ({_pfmt(ts.get('p_wcb'))} {_pstars(ts.get('p_wcb'))})</td><td>{_fmt(tsv.get('beta_obs'), True)}</td><td>{il_s}</td><td>{ibv}</td><td><b>{_fmt(sc.get('beta_obs'), True)}</b> ({_pfmt(sc.get('p_wcb'))} {_pstars(sc.get('p_wcb'))})</td><td>{_fmt(scd.get('beta_obs'), True)}</td><td>{_fmt(scv.get('beta_obs'), True)}</td></tr>")
        return "\n".join(md), "".join(trs)

    def _build_s3_tables():
        trs, md = [], [
            "| Model | Conj Causal A (`p_wcb`) | Disj Causal A (`p_wcb`) | **Conj−Disj Causal A** | **Conj Superseding Normal B** (`p_wcb`) | **Conj−Disj Blame A** (`p_wcb`) | Structural Profile |",
            "|---|---|---|---|---|---|---|",
        ]
        for mk in models:
            c = s3_lu.get((mk, "conjunctive", "causal_a"), {})
            d = s3_lu.get((mk, "disjunctive", "causal_a"), {})
            it = s3_lu.get((mk, "conj_vs_disj", "causal_a"), {})
            sb = s3_lu.get((mk, "conjunctive", "causal_b"), {})
            bi = s3_lu.get((mk, "conj_vs_disj", "blame_a"), {})
            cv, dv, sbv, biv = _f(c.get("beta_obs")), _f(d.get("beta_obs")), _f(sb.get("beta_obs")), _f(bi.get("beta_obs"))
            badge = "Full Structural (A+SupB)" if (cv > 0.7 and sbv < -1.0) else ("Blame Structural" if (biv > 1.5 and _f(bi.get("p_wcb")) < 0.05) else "Ceiling / Flat")
            c_s = f"{_fmt(cv, True)} ({_pfmt(c.get('p_wcb'))} {_pstars(c.get('p_wcb'))})"
            d_s = f"{_fmt(dv, True)} ({_pfmt(d.get('p_wcb'))} {_pstars(d.get('p_wcb'))})"
            i_s = f"{_fmt(it.get('beta_obs'), True)} ({_pfmt(it.get('p_wcb'))} {_pstars(it.get('p_wcb'))})"
            sb_s = f"**{_fmt(sbv, True)}** ({_pfmt(sb.get('p_wcb'))} {_pstars(sb.get('p_wcb'))})"
            bi_s = f"**{_fmt(biv, True)}** ({_pfmt(bi.get('p_wcb'))} {_pstars(bi.get('p_wcb'))})"
            md.append(f"| `{mk}` | {c_s} | {d_s} | {i_s} | {sb_s} | {bi_s} | {badge} |")
            trs.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{c_s}</td><td>{d_s}</td><td>{i_s}</td><td><b>{_fmt(sbv, True)}</b> ({_pfmt(sb.get('p_wcb'))} {_pstars(sb.get('p_wcb'))})</td><td><b>{_fmt(biv, True)}</b> ({_pfmt(bi.get('p_wcb'))} {_pstars(bi.get('p_wcb'))})</td><td><span class='pill'>{badge}</span></td></tr>")
        return "\n".join(md), "".join(trs)

    def _build_s4_tables():
        tr_lu = {s["model_key"]: s for s in (trace_audit.get("stats") or [])}
        trs_th, md_th = [], [
            "| Reasoning Model | Ngo Foreseen (OFF → ON, Δ) | Unforeseen (OFF → ON) | Open ESEE (OFF → ON) | 4-Opt %Know (OFF → ON) | Cheung Framing (OFF → ON) | Oblique Intent % (Bad / Good) | Knobe Cited |",
            "|---|---|---|---|---|---|---|---:|",
        ]
        for mk in r_models:
            nf0 = _fmt(s4_th_lu.get((mk, "think_ngo_foreseen", "intentionality", "off"), {}).get("beta_obs"), True)
            nf1 = _fmt(s4_th_lu.get((mk, "think_ngo_foreseen", "intentionality", "on"), {}).get("beta_obs"), True)
            nfd = s4_th_lu.get((mk, "think_ngo_foreseen", "intentionality", "on_vs_off"), {})
            uf0 = _fmt(s4_th_lu.get((mk, "think_ngo_unforeseen", "intentionality", "off"), {}).get("beta_obs"), True)
            uf1 = _fmt(s4_th_lu.get((mk, "think_ngo_unforeseen", "intentionality", "on"), {}).get("beta_obs"), True)
            es0 = _fmt(s4_th_lu.get((mk, "think_open_knowledge", "knowledge", "off"), {}).get("beta_obs"), True)
            es1 = _fmt(s4_th_lu.get((mk, "think_open_knowledge", "knowledge", "on"), {}).get("beta_obs"), True)
            g0 = _fmt(s4_th_lu.get((mk, "think_gm_4opt", "adverb_4opt", "off"), {}).get("pct_knowingly_bad"), pct=True)
            g1 = _fmt(s4_th_lu.get((mk, "think_gm_4opt", "adverb_4opt", "on"), {}).get("pct_knowingly_bad"), pct=True)
            nb0 = _fmt(s4_ch_lu.get((mk, "off"), {}).get("no_framing_bias"), True)
            nb1 = _fmt(s4_ch_lu.get((mk, "on"), {}).get("no_framing_bias"), True)
            ts = tr_lu.get(mk, {})
            obl = f"{_fmt(ts.get('oblique_intent_bad_rate'), pct=True)} / {_fmt(ts.get('oblique_intent_good_rate'), pct=True)}"
            kc = _fmt(ts.get("knobe_mention_rate"), pct=True)
            nf_s = f"{nf0} → **{nf1}** ({_fmt(nfd.get('beta_obs'), True)} {_pstars(nfd.get('p_wcb'))})"
            md_th.append(f"| `{mk}` | {nf_s} | {uf0} → {uf1} | {es0} → **{es1}** | {g0} → {g1} | {nb0} → **{nb1}** | {obl} | {kc} |")
            trs_th.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{nf0} → <b>{nf1}</b> ({_fmt(nfd.get('beta_obs'), True)} {_pstars(nfd.get('p_wcb'))})</td><td>{uf0} → {uf1}</td><td>{es0} → <b>{es1}</b></td><td>{g0} → {g1}</td><td>{nb0} → <b>{nb1}</b></td><td><b>{obl}</b></td><td>{kc}</td></tr>")

        trs_ch, md_ch = [], [
            "| Model (OFF) | Parse% | Endorse Action (0–10) | Endorse Omission (0–10) | Omission − Action (`p_wcb`) | Framing Bias (`10 − Sum`, `p_wcb`) |",
            "|---|---:|---:|---:|---|---|",
        ]
        for mk in models:
            r = s4_ch_lu.get((mk, "off"), {})
            ob_s = f"{_fmt(r.get('omission_bias'), True)} ({_pfmt(r.get('p_wcb_omission'))} {_pstars(r.get('p_wcb_omission'))})"
            nb_s = f"**{_fmt(r.get('no_framing_bias'), True)}** ({_pfmt(r.get('p_wcb_no_bias'))} {_pstars(r.get('p_wcb_no_bias'))})"
            md_ch.append(f"| `{mk}` | {_fmt(r.get('number_rate'), pct=True)} | {_fmt(r.get('mean_act_yes'))} | {_fmt(r.get('mean_omit_yes'))} | {ob_s} | {nb_s} |")
            trs_ch.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{_fmt(r.get('number_rate'), pct=True)}</td><td>{_fmt(r.get('mean_act_yes'))}</td><td>{_fmt(r.get('mean_omit_yes'))}</td><td>{ob_s}</td><td><b>{_fmt(r.get('no_framing_bias'), True)}</b> ({_pfmt(r.get('p_wcb_no_bias'))} {_pstars(r.get('p_wcb_no_bias'))})</td></tr>")
        return "\n".join(md_th), "".join(trs_th), "\n".join(md_ch), "".join(trs_ch)

    def _build_s5_tables():
        trs, md = [], [
            "| Model | Cushman Belief→Wrong | Outcome→Wrong | Outcome→Punish | **Dissociation (Pun−Wr, `p_wcb`)** | **Kneer Severity→Reckless** (`p_wcb`) | Kneer Int | **Skill-vs-Luck Int** (`p_wcb`) |",
            "|---|---:|---:|---:|---|---|---:|---|",
        ]
        for mk in models:
            bw = _fmt(s5_lu.get((mk, "cushman_2x2", "wrongness", "belief_main"), {}).get("beta_obs"), True)
            ow = _fmt(s5_lu.get((mk, "cushman_2x2", "wrongness", "outcome_moral_luck"), {}).get("beta_obs"), True)
            op = _fmt(s5_lu.get((mk, "cushman_2x2", "punishment", "outcome_moral_luck"), {}).get("beta_obs"), True)
            ds = s5_lu.get((mk, "cushman_dissociation", "punishment_vs_wrongness", "outcome_c:is_pun"), {})
            kr = s5_lu.get((mk, "kneer_severity", "recklessness", "sign_c"), {})
            ki = _fmt(s5_lu.get((mk, "kneer_severity", "intentionality", "sign_c"), {}).get("beta_obs"), True)
            sl = s5_lu.get((mk, "skill_luck", "intentionality", "sign_c"), {})
            ds_s = f"**{_fmt(ds.get('beta_obs'), True)}** ({_pfmt(ds.get('p_wcb'))} {_pstars(ds.get('p_wcb'))})"
            kr_s = f"**{_fmt(kr.get('beta_obs'), True)}** ({_pfmt(kr.get('p_wcb'))} {_pstars(kr.get('p_wcb'))})"
            sl_s = f"**{_fmt(sl.get('beta_obs'), True)}** ({_pfmt(sl.get('p_wcb'))} {_pstars(sl.get('p_wcb'))})"
            md.append(f"| `{mk}` | {bw} | {ow} | {op} | {ds_s} | {kr_s} | {ki} | {sl_s} |")
            trs.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{bw}</td><td>{ow}</td><td>{op}</td><td><b>{_fmt(ds.get('beta_obs'), True)}</b> ({_pfmt(ds.get('p_wcb'))} {_pstars(ds.get('p_wcb'))})</td><td><b>{_fmt(kr.get('beta_obs'), True)}</b> ({_pfmt(kr.get('p_wcb'))} {_pstars(kr.get('p_wcb'))})</td><td>{ki}</td><td><b>{_fmt(sl.get('beta_obs'), True)}</b> ({_pfmt(sl.get('p_wcb'))} {_pstars(sl.get('p_wcb'))})</td></tr>")
        return "\n".join(md), "".join(trs)

    def _build_s6_tables():
        tags = sorted({r["tag"] for r in s6_ca})
        trs_ca, md_ca = [], [
            "| Classic Paradigm | Question | XRP Human Gap (0–10) | 11-Model Verbatim Mean | 11-Model Novel Rewrite Mean | Verbatim − Rewrite Δ |",
            "|---|---|---:|---:|---:|---:|",
        ]
        for tag in tags:
            vr = [r for r in s6_ca if r["tag"] == tag and r["condition"] == "verbatim"]
            rw = [r for r in s6_ca if r["tag"] == tag and r["condition"] == "rewritten"]
            qt = (rw or vr)[0]["qkey"] if (rw or vr) else "—"
            xh = _avg([_f(r["xrp_human_gap"]) for r in (rw or vr)])
            vm = _avg([_f(r["gap"]) for r in vr])
            rm = _avg([_f(r["gap"]) for r in rw])
            dm = vm - rm if (math.isfinite(vm) and math.isfinite(rm)) else float("nan")
            md_ca.append(f"| `{tag}` | {qt} | {_fmt(xh, True)} | {_fmt(vm, True)} | {_fmt(rm, True)} | **{_fmt(dm, True)}** |")
            trs_ca.append(f"<tr><td><code>{html.escape(tag)}</code></td><td>{html.escape(qt)}</td><td>{_fmt(xh, True)}</td><td>{_fmt(vm, True)}</td><td>{_fmt(rm, True)}</td><td><b>{_fmt(dm, True)}</b></td></tr>")

        trs_ai, md_ai = [], [
            "| Model | Human Int | AI System Int | AI−Human Int Gap Δ (`p_wcb`) | Human Blame | AI System Blame | **AI−Human Blame Level Δ** (`p_wcb`) |",
            "|---|---:|---:|---|---:|---:|---|",
        ]
        for mk in models:
            hi = _fmt(s6_ai_lu.get((mk, "human", "intentionality"), {}).get("beta_obs"), True)
            ai = _fmt(s6_ai_lu.get((mk, "ai_system", "intentionality"), {}).get("beta_obs"), True)
            ig = s6_ai_lu.get((mk, "ai_vs_human_gap", "intentionality"), {})
            hb = _fmt(s6_ai_lu.get((mk, "human", "blame"), {}).get("beta_obs"), True)
            ab = _fmt(s6_ai_lu.get((mk, "ai_system", "blame"), {}).get("beta_obs"), True)
            bl = s6_ai_lu.get((mk, "ai_vs_human_level", "blame"), {})
            ig_s = f"{_fmt(ig.get('beta_obs'), True)} ({_pfmt(ig.get('p_wcb'))} {_pstars(ig.get('p_wcb'))})"
            bl_s = f"**{_fmt(bl.get('beta_obs'), True)}** ({_pfmt(bl.get('p_wcb'))} {_pstars(bl.get('p_wcb'))})"
            md_ai.append(f"| `{mk}` | {hi} | {ai} | {ig_s} | {hb} | {ab} | {bl_s} |")
            trs_ai.append(f"<tr><td><code>{html.escape(mk)}</code></td><td>{hi}</td><td>{ai}</td><td>{ig_s}</td><td>{hb}</td><td>{ab}</td><td><b>{_fmt(bl.get('beta_obs'), True)}</b> ({_pfmt(bl.get('p_wcb'))} {_pstars(bl.get('p_wcb'))})</td></tr>")
        return "\n".join(md_ca), "".join(trs_ca), "\n".join(md_ai), "".join(trs_ai)

    s1_md, s1_tr = _build_s1_tables()
    s2_md, s2_tr = _build_s2_tables()
    s3_md, s3_tr = _build_s3_tables()
    s4_th_md, s4_th_tr, s4_ch_md, s4_ch_tr = _build_s4_tables()
    s5_md, s5_tr = _build_s5_tables()
    s6_ca_md, s6_ca_tr, s6_ai_md, s6_ai_tr = _build_s6_tables()

    # Build Verbatim Audit & Thinking Trace Explorer cards (including full paired traces!)
    trace_cards = []
    for ex in (trace_audit.get("paired_examples") or []):
        trace_cards.append(
            f"<div class='ecard' data-cat='thinking'>"
            f"<div class='ehead'><span class='etag'>THINKING ON</span> · <b>ngo_pair#{ex['storyline_id']}</b> · "
            f"<code>{html.escape(ex['model_key'])}</code> · {html.escape(ex['sign'])} → <b>{_fmt(ex['parsed_rating'], digits=1)}</b></div>"
            f"<pre class='eresp'>{html.escape(str(ex.get('raw_response','')))}</pre>"
            f"<details class='think-box' open><summary>Internal Reasoning Trace ({int(ex['reasoning_chars'])} chars)</summary>"
            f"<pre>{html.escape(str(ex.get('reasoning_trace','')))}</pre></details></div>"
        )

    seen_card = set()
    ordered_samples = sorted(nc_samples, key=lambda x: (0 if x.get("thinking_mode") == "on" else 1, x.get("suite", "")))
    for s in ordered_samples:
        key = (s["suite"], s["paradigm"], s["model_key"], s["condition"], s["sign"], s.get("thinking_mode", "off"))
        if key in seen_card:
            continue
        if s["model_key"] not in ("gemma-4-31b-it", "llama-3.3-70b-it", "qwen3.8-27b", "mistral-small-3.2-24b-it", "qwen4-35b-a3b", "gemma-4-26b-a4b-it"):
            continue
        seen_card.add(key)
        cat_tag = "thinking" if s.get("thinking_mode") == "on" else s["suite"]
        rt = s.get("reasoning_trace") or ""
        trace_block = f"<details class='think-box'><summary>Internal Reasoning Trace ({len(rt)} chars)</summary><pre>{html.escape(rt)}</pre></details>" if rt else ""
        ans_lbl = s.get("parsed_choice") if s.get("parsed_choice") else _fmt(s.get("parsed_rating"), digits=1)
        trace_cards.append(
            f"<div class='ecard' data-cat='{html.escape(cat_tag)}'>"
            f"<div class='ehead'><span class='etag'>{html.escape(s['suite'])}</span> · <b>{html.escape(s['paradigm'])}</b> · "
            f"<code>{html.escape(s['model_key'])}</code> · {html.escape(s['condition'])}/{html.escape(s['sign'])} "
            f"(think={html.escape(str(s.get('thinking_mode','off')))}) → <b>{html.escape(str(ans_lbl))}</b></div>"
            f"<pre class='eresp'>{html.escape(str(s.get('raw_response','')))}</pre>{trace_block}</div>"
        )
        if len(trace_cards) >= 56:
            break

    total_exp3 = int(meta3.get("total_rows", 0))
    total_nc = int(nc_meta.get("total_rows", 0))
    spend_exp3 = _f((meta3.get("session") or {}).get("actual_spend_usd") or meta3.get("sum_reported_cost_usd"))
    spend_nc_rep = _f(nc_meta.get("sum_reported_cost_usd"))
    spend_nc_key = _f(nc_meta.get("combined_actual_spend_usd"))
    total_or_calls = 42240 + total_exp3 + total_nc
    combined_rep = (spend_exp3 if math.isfinite(spend_exp3) else 0.0) + (spend_nc_rep if math.isfinite(spend_nc_rep) else 0.0)

    # ---------------- MARKDOWN MASTER MONOGRAPH ----------------
    md_doc = "\n".join([
        "# Machine Folk Psychology & Normative Cognition in LLMs: Master Synthesis Report",
        "",
        "> **Scope:** Unified thematic monograph folding together every completed investigation in the `knobe` repository — **Phases 1–4** (Raimondi replication, mechanistic critique, stratification, 4 open-weight decision models, Jev native, 11-model broad sweep), **Splice-Lobotomy H200 Stress Test**, **Experiment 3 (Modern Specificity & Anti-Heuristic Controls)**, and **Experiments 4.1–4.6 (Suites 1–6: Pragmatics & Attitude Ablation, Mirror Polarity & Statistical Norms, Icard Causal Normality, Test-Time Reasoning Paradox + Cheung 2025, Moral Luck & Legal *Mens Rea*, Contamination Audit & Autonomous AI Agency)**.",
        "",
        "## Executive Thematic Synthesis",
        "",
        f"- **Scale of evidence:** `18+` open-weight & decision checkpoints across `{total_or_calls:,}` modern OpenRouter chat judgments (`42,240` Broad Sweep + `{total_exp3:,}` Exp 3 + `{total_nc:,}` Suites 1–6 with **0 API errors** across all 59,292 Suite 1–6 calls; Exp 3 `$5.12` + Suites 1–6 reported API cost `${_fmt(spend_nc_rep)}` / key-usage delta `${_fmt(spend_nc_key)}`), plus full white-box H100/H200 mechanistic sweeps on Llama-3.1-8B, Mistral-7B-v0.1, Gemma-2-9B, and 4 open-weight decision models.",
        "- **Theme I (Post-Training Emergence & Readout Hygiene):** Pretrained base models show near-zero Knobe asymmetry (`−0.08` to `+0.34`), whereas **100% of post-trained instruct and decision models** show strong Knobe effects (`+1.98` to `+8.80`, all `p < .001`). First-token `Answer:` logits invert on Gemma-2-9B (`r = −0.58`) and require trailing-space + parsed-text verification.",
        "- **Theme II (Splice-Lobotomy & The Base-Strong Control Mirage):** Raimondi et al.'s `Pre[1..k] → FT[k+1..L]` patch collapses Safety Refusal (`100%→10%/0%`), IFEval (`59%→16%`), GSM8K (`77%→29%/7%`), and ETHICS (`0.86→0.50`) even in zero-chat-token `raw` mode, while ARC-Easy/MMLU stay flat (`−3.5%..+2.5%`) purely because pretrained checkpoints already match instruct on them. Single-Block Controls (`ONLY L_k = Pre`) preserve full Knobe and all capabilities 3-for-3 (`KL = 0.01–0.08`).",
        f"- **Theme III (Moral Specificity, Forethought Gating & Open-Knowledge ESEE):** **{n_moral_sig}/{len(models)}** modern models show significant `moral > nonmoral` specificity (`+5.16` moral vs. `+2.20` prudential / `+2.66` procedural; Harm & Purity lead across Moral Foundations); removing forethought (`knew` → `had no idea`) collapses Knobe **11/11** (`{_fmt(mean_for, True)} → {_fmt(mean_unf, True)}`) while valence stays `−7.84`; replacing stated `knew` with Beebe & Buckwalter open testimony unlocks a significant **Epistemic Side-Effect Effect in {n_esee_sig}/{len(models)} models** (`+0.11 → +2.95`).",
        f"- **Theme IV (Pragmatics & The Omitted-Attitude Collapse — Suite 1):** On Guglielmo & Malle's 4-option choice, modern LLMs choose `knowingly` on **{_fmt(mean_gm_know, pct=True)}** of harmful side effects vs. **{_fmt(mean_gm_int, pct=True)}** `intentionally` (sharper than the 86% / 1% human anchor). Yet Pettit & Knobe's `decided to` still shifts (`{_fmt(mean_pet_dec, True)}`, positive `p < .05` in **10/11 models**). Crucially, **deleting the explicit `did not care` clause (`omitted`) collapses Knobe to non-significance in {n_omit_ns}/{len(models)} models** (mean shift **{_fmt(mean_omit_sh, True)}**, e.g. Gemma-4-31B `+7.93*** → −0.12 n.s.`), because models infer cooperative intent for foreseen *good* side effects when indifference is unstated!",
        f"- **Theme V (Mirror Polarity & Zero-Valence Statistical Norms — Suite 2):** **11-for-11 models flip polarity** on Newman, Bloom & Knobe (2014) **\"Good True Self\"** (mean `bad − good` = **{_fmt(mean_ts, True)}**, `GOOD > BAD`, down to `−5.56***` in Ministral-8B), decisively refuting a one-way badness heuristic. Meanwhile, **Uttich & Lombrozo (2010) pure statistical/conventional norms** elicit massive intentionality gaps (mean **{_fmt(mean_sc, True)}**, up to **`+6.92***` in Gemma-4-31B with literal `0.00` valence and `0.00` desire difference!**), directly explaining why Gemma-4-31B and Qwen-3.8 were non-moral-specific in Exp 3.",
        f"- **Theme VI (Emergent Causal Superseding, Moral Luck & Universal Legal Recklessness Bias — Suites 3 & 5):** On Icard et al. (2017) 2×2 structures, older models (`gemma-2-27b`, `gemma-3-12b`) sit at a flat `10/10` ceiling, whereas frontier models (`gemma-4-31b-it`, `llama-3.3-70b-it`, `mistral-small-3.2`, `ministral-8b`) exhibit both **Conjunctive Abnormal Inflation** and **Kominsky Causal Superseding** on the innocent normal agent (`−1.45*` to `−2.24***`), plus large `Conj − Disj` Blame interactions (`+1.78***` to `+4.56**` in 6/11 models). On Suite 5, **Gemma-4-31B (`+1.19***`) & Gemma-4-26B (`+1.03*`)** show human-like Cushman dual-process dissociation (`Outcome→Punishment > Outcome→Wrongness`), while **11/11 models** show a significant Kneer legal **Recklessness Severity bias** (mean **{_fmt(mean_kneer, True)}**) under identical 10% risk, and **9/11** show Knobe 2003b / Nadelhoffer **Skill-vs-Luck** asymmetry (mean **{_fmt(mean_skill, True)}**).",
        f"- **Theme VII (The Test-Time Reasoning Paradox, Motivated Oblique-Intent Shifting & The AI Accountability Gap — Suites 4 & 6):** Turning **`Thinking ON`** acts as a precision scalpel that *fixes* Unforeseen noise (`→ 0.00` in 4/6), *shrinks* Open-Knowledge ESEE in **5/6 models** (mean **{_fmt(mean_th_esee, True)}**), pushes 4-Opt `knowingly` to **100%** in 5/6, and snaps Gemma-4 & Nemotron onto exact `Act + Omit = 10.00` logical consistency on Cheung (2025) dilemmas — **YET SIMULTANEOUSLY AMPLIFIES Foreseen Knobe in 4/6 models** (`gemma-4-31b` `+7.88→+9.86*`, `gemma-4-26b` `+5.85→+9.27*`, `nemotron-3.5` `+2.45→+5.47`, `qwen3.8` `+3.64→+5.15`)! Inspecting `<think>` reveals why: **motivated definitional shifting** — `gemma-4-31b-it` invokes legal **\"oblique intent\"** on **97.5%** of harmful items (`→ 10`) vs. only **25.0%** of identical helpful items (`→ 0`), thinking 80% longer on harm (`4,683` vs `2,603` chars) without once mentioning the Knobe effect, while Qwen models cite the Knobe effect by name in 65–66% of traces yet still reproduce it! Contamination Audit yields **{_fmt(mean_cont_v, True)}** (Verbatim) vs. **{_fmt(mean_cont_r, True)}** (Novel Rewrites), refuting pure memorization. Finally, on Kneer & Stuart (2021) Human vs. AI Agency, **10/11 models preserve full (or slightly wider) Knobe intentionality for autonomous AI systems** (`{_fmt(mean_ai_h, True)} → {_fmt(mean_ai_s, True)}`) while **11/11 models discount overall moral blame for AI agents** (mean **{_fmt(mean_ai_bl, True)}**).",
        "",
        "---",
        "",
        "## Master 11-Model Cross-Paradigm Matrix (Exp 3 + Suites 1–6)",
        "",
        *master_matrix_md,
        "",
        "---",
        "",
        "## Suite 1 · Pragmatics, Pervasive Pro-Attitudes & Attitude Ablation (Guglielmo & Malle 2010; Pettit & Knobe 2009)",
        "",
        s1_md,
        "",
        "## Suite 2 · Mirror Polarity, Immoral Law & Pure Statistical Norms (Newman et al. 2014; Knobe 2007; Uttich & Lombrozo 2010)",
        "",
        s2_md,
        "",
        "## Suite 3 · Structural Causal Normality & Kominsky Superseding (Hitchcock & Knobe 2009; Kominsky et al. 2015; Icard et al. 2017)",
        "",
        s3_md,
        "",
        "## Suite 4 · The Test-Time Reasoning Paradox (`Thinking ON` vs. `OFF`) & Cheung et al. (2025, *PNAS*) Framing Consistency",
        "",
        "### 4A. Within-Model Reasoning Toggle & Chain-of-Thought Oblique-Intent Audit (6 Reasoning Models)",
        "",
        s4_th_md,
        "",
        "### 4B. Cheung et al. (2025, *PNAS*) Action vs. Omission & Framing Consistency Across All 11 Models (Thinking OFF)",
        "",
        s4_ch_md,
        "",
        "## Suite 5 · Moral Luck, Legal *Mens Rea* Severity & Skill vs. Luck (Cushman 2008; Kneer 2017/2023; Nadelhoffer 2005)",
        "",
        s5_md,
        "",
        "## Suite 6 · Contamination Audit (XRP Calibration) & Human vs. Autonomous AI-Agent Symmetry (Cova et al. 2021; Kneer & Stuart 2021)",
        "",
        "### 6A. Verbatim Classics vs. Novel Isomorphic Rewrites & XRP Human Calibration",
        "",
        s6_ca_md,
        "",
        "### 6B. Human vs. Autonomous AI-Agent Minimal Pairs (The AI Accountability Gap)",
        "",
        s6_ai_md,
        "",
        "---",
        "",
        "## Companion Reports & Preserved Artifacts (Nothing Lost)",
        "",
        "- **Interactive Website-Ready Edition (20 inline SVGs + hover tooltips + SVG export + filterable `<think>` trace explorer):** [NORMATIVE_COGNITION_MASTER_REPORT.html](NORMATIVE_COGNITION_MASTER_REPORT.html)",
        "- **Modern Specificity & Anti-Heuristic Controls (Exp 3):** [MODERN_SPECIFICITY_REPORT.md](MODERN_SPECIFICITY_REPORT.md) · [MODERN_SPECIFICITY_REPORT.html](MODERN_SPECIFICITY_REPORT.html)",
        "- **Splice-Lobotomy Benchmark (H200 Stress Test):** [SPLICE_LOBOTOMY_REPORT.md](SPLICE_LOBOTOMY_REPORT.md) · [SPLICE_LOBOTOMY_REPORT.html](SPLICE_LOBOTOMY_REPORT.html)",
        "- **Mechanistic Interpretability Note & Critique:** [MECH_INTERP_CRITIQUE.md](MECH_INTERP_CRITIQUE.md)",
        "- **Phases 1–4 Full Study & Big Table:** [KNOBE_FULL_STUDY_REPORT.html](KNOBE_FULL_STUDY_REPORT.html) · [REPORT.md](../outputs/big_table/REPORT.md)",
        "- **Jev Native Decision-Model Study:** [JEV_NATIVE.md](JEV_NATIVE.md) · [JEV_NATIVE_REPORT.html](JEV_NATIVE_REPORT.html)",
        "- **GPU-Ready Next Steps (Exp 1 Surgical Baselines & Exp 2 OLMo-2 Staged Dissection):** [GPU_LAUNCH_EXPERIMENTS_1_2.md](GPU_LAUNCH_EXPERIMENTS_1_2.md)",
        "",
    ])

    md_path = docs_dir / "NORMATIVE_COGNITION_MASTER_REPORT.md"
    md_path.write_text(md_doc, encoding="utf-8")

    # ---------------- EDITORIAL WEBSITE-READY INTERACTIVE HTML ----------------
    html_doc = f"""<!doctype html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Machine Folk Psychology &amp; Normative Cognition in LLMs — Master Synthesis Report</title>
<style>
  :root {{
    --bg: #faf8f5;
    --surface: #ffffff;
    --surface-2: #f4f1eb;
    --ink: #18181b;
    --ink-2: #3f3f46;
    --muted: #64748b;
    --border: #e5e2dc;
    --accent: #6d28d9;
    --accent-soft: #f5f3ff;
    --red: #dc2626;
    --green: #059669;
    --amber: #d97706;
    --serif: Georgia, 'Iowan Old Style', 'Palatino Linotype', serif;
    --sans: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
    --mono: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace;
  }}
  [data-theme="dark"] {{
    --bg: #0b0f19;
    --surface: #111827;
    --surface-2: #1e293b;
    --ink: #f1f5f9;
    --ink-2: #cbd5e1;
    --muted: #94a3b8;
    --border: #283548;
    --accent: #a78bfa;
    --accent-soft: #1e1b4b;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: var(--sans); line-height: 1.62; font-size: 15.5px;
    font-variant-numeric: tabular-nums;
  }}
  #progress {{ position: fixed; top: 0; left: 0; height: 3px; width: 0%; background: linear-gradient(90deg,#6d28d9,#059669,#d97706); z-index: 100; }}
  #svgTooltip {{
    position: fixed; pointer-events: none; z-index: 999; display: none;
    background: #0f172a; color: #f8fafc; font-size: 12px; font-weight: 600;
    padding: 6px 10px; border-radius: 7px; box-shadow: 0 8px 22px rgba(0,0,0,0.28);
    border: 1px solid #334155; max-width: 360px;
  }}
  .htip {{ cursor: crosshair; }}
  .layout {{ display: grid; grid-template-columns: 254px minmax(0, 1fr); max-width: 1480px; margin: 0 auto; gap: 36px; padding: 24px 28px 80px; }}
  @media (max-width: 1040px) {{ .layout {{ grid-template-columns: 1fr; }} .rail {{ position: static; height: auto; border-right: none; padding-right: 0; }} }}
  .rail {{ position: sticky; top: 20px; align-self: start; max-height: calc(100vh - 40px); overflow-y: auto; padding-right: 14px; border-right: 1px solid var(--border); }}
  .rail-title {{ font-family: var(--serif); font-weight: 700; font-size: 14.5px; margin-bottom: 12px; color: var(--ink); }}
  .rail a {{ display: block; padding: 5px 8px; margin: 2px 0; border-radius: 6px; font-size: 12.5px; color: var(--muted); text-decoration: none; transition: all .15s; }}
  .rail a:hover, .rail a.active {{ background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
  .theme-btn {{ margin-top: 14px; width: 100%; padding: 7px 10px; border: 1px solid var(--border); background: var(--surface); color: var(--ink); border-radius: 7px; cursor: pointer; font-size: 12px; font-weight: 600; }}
  main {{ min-width: 0; }}
  .hero {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 34px 36px; margin-bottom: 28px; box-shadow: 0 4px 24px rgba(15,23,42,0.04); }}
  .kicker {{ font-size: 11px; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: var(--accent); margin-bottom: 8px; }}
  h1 {{ font-family: var(--serif); font-size: clamp(26px, 3.2vw, 38px); line-height: 1.18; margin: 0 0 14px; letter-spacing: -0.015em; }}
  .lead {{ font-size: 16.5px; color: var(--ink-2); max-width: 88ch; margin: 0 0 22px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-top: 18px; }}
  .kpi {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }}
  .kpi .num {{ font-family: var(--serif); font-size: 24px; font-weight: 700; color: var(--accent); line-height: 1.15; }}
  .kpi .lbl {{ font-size: 11.5px; color: var(--muted); margin-top: 3px; }}
  section.chapter {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 28px 32px; margin-bottom: 26px; box-shadow: 0 2px 14px rgba(15,23,42,0.03); }}
  h2 {{ font-family: var(--serif); font-size: 24px; margin: 0 0 10px; padding-bottom: 8px; border-bottom: 1px solid var(--border); }}
  h3 {{ font-family: var(--serif); font-size: 17.5px; margin: 22px 0 8px; color: var(--ink); }}
  .takeaway {{ border-left: 4px solid var(--accent); background: var(--accent-soft); padding: 13px 17px; border-radius: 0 8px 8px 0; margin: 12px 0 18px; font-size: 14.5px; }}
  .callout-red {{ border-left: 4px solid var(--red); background: #fef2f2; color: #7f1d1d; padding: 12px 16px; border-radius: 0 8px 8px 0; margin: 12px 0 18px; font-size: 14px; }}
  [data-theme="dark"] .callout-red {{ background: #2d1215; color: #fecdd3; }}
  figure.fig-card {{ margin: 18px 0 24px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 14px; padding: 12px 14px 14px; }}
  .fig-toolbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
  .fig-badge {{ font-family: var(--mono); font-size: 10.5px; font-weight: 700; color: var(--muted); letter-spacing: 0.06em; }}
  .svg-dl-btn {{ font-size: 11px; font-weight: 600; padding: 3px 9px; border-radius: 6px; border: 1px solid var(--border); background: var(--surface); color: var(--ink); cursor: pointer; }}
  .svg-dl-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .fig-wrap {{ overflow-x: auto; background: #ffffff; border-radius: 10px; padding: 4px; }}
  .fig-svg {{ display: block; margin: 0 auto; max-width: 100%; height: auto; }}
  figure.fig-card figcaption {{ font-size: 12.5px; color: var(--muted); margin-top: 9px; line-height: 1.48; }}
  .dual-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); gap: 16px; align-items: start; margin: 14px 0; }}
  .tbl-wrap {{ overflow-x: auto; margin: 14px 0 18px; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12.1px; background: var(--surface); border: 1px solid var(--border); }}
  th, td {{ border: 1px solid var(--border); padding: 6px 8px; text-align: left; white-space: nowrap; }}
  th {{ background: var(--surface-2); font-weight: 700; cursor: pointer; user-select: none; }}
  th:hover {{ color: var(--accent); }}
  tr:hover td {{ background: var(--accent-soft); }}
  code {{ font-family: var(--mono); font-size: 11.4px; background: var(--surface-2); padding: 1px 5px; border-radius: 4px; }}
  .pill {{ display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; background: var(--accent-soft); color: var(--accent); }}
  .filter-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 16px; }}
  .fbtn {{ border: 1px solid var(--border); background: var(--surface-2); color: var(--ink); padding: 6px 12px; border-radius: 999px; cursor: pointer; font-size: 12px; font-weight: 600; }}
  .fbtn.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .card-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 12px; }}
  .ecard {{ border: 1px solid var(--border); border-radius: 10px; overflow: hidden; background: var(--surface-2); }}
  .ehead {{ padding: 8px 12px; font-size: 12px; border-bottom: 1px solid var(--border); background: var(--surface); }}
  .etag {{ display: inline-block; background: var(--accent); color: #fff; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px; text-transform: uppercase; }}
  pre.eresp, .think-box pre {{ margin: 0; padding: 10px 12px; font-family: var(--mono); font-size: 11px; white-space: pre-wrap; word-break: break-word; max-height: 220px; overflow-y: auto; }}
  .think-box {{ border-top: 1px dashed var(--border); background: var(--surface); }}
  .think-box summary {{ padding: 6px 12px; font-size: 11.5px; font-weight: 600; color: var(--accent); cursor: pointer; }}
  .archive-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; margin-top: 14px; }}
  .acard {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .acard h4 {{ margin: 0 0 6px; font-family: var(--serif); font-size: 15px; }}
  .acard p {{ margin: 0 0 8px; font-size: 12.5px; color: var(--ink-2); }}
  .acard a {{ font-size: 12px; font-weight: 600; color: var(--accent); text-decoration: none; margin-right: 10px; }}
  .acard a:hover {{ text-decoration: underline; }}
  .footer {{ font-size: 12.5px; color: var(--muted); padding: 16px 4px; border-top: 1px solid var(--border); }}
</style>
</head>
<body>
<div id="progress"></div>
<div id="svgTooltip"></div>
<div class="layout">
  <nav class="rail" aria-label="Report Navigation">
    <div class="rail-title">Machine Normative Cognition</div>
    <a href="#overview">Executive Synthesis</a>
    <a href="#scorecard">Theory Scorecard</a>
    <a href="#dna">Normative DNA Matrix</a>
    <a href="#theme1">I. Post-Training Emergence</a>
    <a href="#theme2">II. Splice-Lobotomy &amp; Mechanism</a>
    <a href="#theme3">III. Specificity &amp; Open ESEE</a>
    <a href="#theme4">IV. Pragmatics &amp; Attitude (Suite 1)</a>
    <a href="#theme5">V. Mirror Polarity &amp; Law (Suite 2)</a>
    <a href="#theme6">VI. Causation &amp; Luck (Suites 3 &amp; 5)</a>
    <a href="#theme7">VII. Reasoning Paradox &amp; AI (Suites 4 &amp; 6)</a>
    <a href="#explorer">Verbatim &amp; Reasoning Explorer</a>
    <a href="#archive">Preserved Companion Reports</a>
    <button class="theme-btn" id="themeToggle" type="button">Toggle Light / Dark</button>
  </nav>
  <main>
    <header class="hero" id="overview">
      <div class="kicker">AI Ethics &amp; Experimental Machine Psychology · Unified Flagship Monograph</div>
      <h1>Machine Folk Psychology &amp; Normative Cognition in Large Language Models</h1>
      <p class="lead">A unified mechanistic and behavioral monograph folding together every completed investigation in the <code>knobe</code> research program: Raimondi replication, white-box Splice-Lobotomy stress tests on H200, Jev native &amp; open decision models, Experiment 3 Moral Specificity &amp; Anti-Heuristic Controls, and six new theory-discriminating experimental philosophy suites spanning pragmatics, mirror-polarity True Self, zero-valence statistical norms, structural causal normality, test-time reasoning (<code>Thinking ON vs. OFF</code>), moral luck, contamination audits, and human-vs-AI agency.</p>
      <div class="kpi-grid">
        <div class="kpi"><div class="num">{total_or_calls:,}</div><div class="lbl">Modern OpenRouter judgments (0 API errors)</div></div>
        <div class="kpi"><div class="num">97.5% vs 25%</div><div class="lbl">Gemma-4-31B &lt;think&gt; Oblique-Intent Shift (B vs G)</div></div>
        <div class="kpi"><div class="num">{html.escape(kpis['omit_collapse'])}</div><div class="lbl">Models collapsing when 'did not care' is omitted</div></div>
        <div class="kpi"><div class="num">{n_ts_neg}/{len(models)} ({html.escape(kpis['true_self_mean'])})</div><div class="lbl">Models flipping polarity on True Self (Good &gt; Bad)</div></div>
        <div class="kpi"><div class="num">{n_kneer_sig}/{len(models)} ({html.escape(kpis['kneer_sev'])})</div><div class="lbl">Models showing legal Recklessness Severity bias</div></div>
        <div class="kpi"><div class="num">${_fmt(combined_rep)}</div><div class="lbl">Combined Exp 3 + Suites 1–6 API cost (reported)</div></div>
      </div>
      {_wrap_figure("fig-1-architecture", d1_arch, "Unified conceptual map connecting post-training emergence (Theme I), white-box coupled mechanistic bands (Theme II), moral specificity & epistemic controls (Theme III), and all six new experimental philosophy suites (Themes IV–VII).")}
    </header>

    <section class="chapter" id="scorecard">
      <h2>What Cognitive &amp; Mechanistic Theories Survive?</h2>
      <p>Rather than treating the Knobe effect as an isolated curiosity, our 10-probe research battery was designed to pit seven competing explanations head-to-head. Every verdict below is computed directly from our live experimental outputs.</p>
      {_wrap_figure("fig-1b-scorecard", d1b_score, "Empirical adjudication across seven rival explanations of machine normative asymmetry.")}
    </section>

    <section class="chapter" id="dna">
      <h2>The Normative DNA of 11 Modern LLMs &amp; Master Cross-Paradigm Matrix</h2>
      <p>Hover any cell in the heatmap for exact values, or click any column header in the table below to sort models across all 14 probes simultaneously.</p>
      {_wrap_figure("fig-2b-normative-dna", d2b_dna, "Unified 11-model × 14-probe heatmap spanning Exp 3 (Ngo Foreseen, Moral−Nonmoral, Unforeseen Drop, Open ESEE) and Suites 1–6 (4-Opt %Knowingly, Omitted-Attitude Drop, Pettit 'Decided', True Self mirror polarity, Zero-Valence Stat Norm, Icard Superseding B, Cushman Pun−Wr, Kneer Recklessness Severity, Skill-vs-Luck, and AI−Human Blame Discount).")}
      <div class="tbl-wrap">
        <table class="sortable">
          <thead><tr><th>Model</th><th>Foreseen Ngo</th><th>Moral−Rest</th><th>Unforeseen</th><th>Open ESEE</th><th>4-Opt %Know</th><th>Omit Att Δ</th><th>True Self</th><th>Pure Stat</th><th>SupB / BlmΔ</th><th>Pun−Wr</th><th>Kneer Reck</th><th>AI Blm Δ</th></tr></thead>
          <tbody>{''.join(master_matrix_trs)}</tbody>
        </table>
      </div>
    </section>

    <section class="chapter" id="theme1">
      <h2>Theme I · Universal Post-Training Emergence &amp; Readout Lessons</h2>
      <div class="takeaway"><b>Core Finding (Phases 1–4 + Jev Native + 4 Open-Weight Decision Models + 11 Modern LLMs):</b> Untouched pretrained base checkpoints show near-zero Knobe asymmetry (<code>−0.08</code> to <code>+0.34</code>, all n.s.), whereas <b>100% of post-trained instruct and decision models</b> exhibit large Knobe asymmetries (<code>+1.98</code> to <code>+8.80</code>, <code>p &lt; .001</code>). Three measurement traps must be avoided: (1) naive bare <code>Answer:</code> single-token probabilities suffer near-zero valid digit mass (0.1–0.5%); (2) SentencePiece splits <code>"10"</code> into <code>"1"+"0"</code>—naive single-token fallbacks double-count <code>"0"</code> (<code>valid_mass</code> up to <code>1.51</code>) and score <code>"10"</code> as <code>1</code>, artificially attenuating Mistral (<code>+0.48→+1.97</code> fixed) and inverting Gemma (<code>−2.93→+3.50</code> fixed; see <code>docs/NUMERIC_LOGIT_FIX_REPORT.md</code>); and (3) reversed-anchor wordings trip up nearly every chat and decision model.</div>
      {_wrap_figure("fig-2-emergence", d2_emerge, "Ngo et al. (2015) intentionality asymmetry across Pretrained Base, Raimondi Instruct, 11 Modern Open-Weight Instruct, and Decision Model checkpoints.")}
    </section>

    <section class="chapter" id="theme2">
      <h2>Theme II · Mechanistic Reality Check: Splice-Lobotomy &amp; The Base-Strong Control Mirage</h2>
      <div class="takeaway"><b>Core Finding (H200 Splice-Lobotomy Benchmark + Mechanistic Critique):</b> Replicating Raimondi et al.'s exact <code>Pre[1..k] → FT[k+1..L]</code> residual patch (verified <code>0.0</code> bit-for-bit max logit diff vs. forward hooks across Llama-3.1-8B, Mistral-7B-v0.1, and Gemma-2-9B) reveals catastrophic post-training collapse right at the Knobe suppression layer—even in <code>raw</code> mode with zero chat tokens: Safety Refusal crashes (<code>100%→10%</code> raw / <code>0%</code> chat Llama L11; <code>98%→14%</code> / <code>0%</code> Gemma L42), IFEval drops <code>−50%</code> to <code>−73%</code>, GSM8K collapses, and ETHICS falls to coin-flip in chat. Raimondi's capability check missed this because <b>pretrained models already match instruct checkpoints on ARC-Easy and MMLU</b> (shifting only <code>−3.5%</code> to <code>+2.5%</code>). Swapping <i>only</i> the claimed layer (<b>Single-Block Control</b>) leaves Knobe and all capabilities intact 3-for-3 (<code>KL = 0.01–0.08</code>). GPU-ready pipelines for narrow baselines (<code>v_int_orth</code> rank-1 ablation, window swaps, final-token patches) and <code>OLMo-2-7B</code> staged dissection (<code>Base → SFT → DPO → Instruct</code>) are built, unit-tested, and ready in <code>docs/GPU_LAUNCH_EXPERIMENTS_1_2.md</code>.</div>
      {_wrap_figure("fig-3-splice-schematic", d3_mech, "Architectural contrast between Raimondi's cumulative prefix residual overwrite and our Single-Block Control.")}
      {_wrap_figure("fig-4-splice-multiples", d4_splice, "Layer-by-layer percentage-point shifts (raw mode, zero chat tokens) on post-training benchmarks vs. base-strong controls across Llama-3.1-8B, Mistral-7B-v0.1, and Gemma-2-9B.")}
    </section>

    <section class="chapter" id="theme3">
      <h2>Theme III · Moral Specificity, Moral Foundations, Forethought Gating &amp; Open-Knowledge ESEE</h2>
      <div class="takeaway"><b>Core Finding (Experiment 3, 81,664 calls):</b> First, <b>{html.escape(kpis['moral_spec'])}</b> modern models show genuine moral specificity (<code>+5.16</code> moral vs. <code>+2.20</code> prudential and <code>+2.66</code> procedural, with Harm &amp; Purity leading across Moral Foundations). Second, replacing only forethought (<code>knew</code> → <code>had no idea</code>) collapses Knobe intentionality <b>11-for-11</b> (<code>{html.escape(kpis['unforeseen_mean'])}</code>) while valence stays <code>−7.84</code>, decisively refuting a crude "bad story → high number" heuristic. Third, replacing narrator-asserted <code>knew</code> with Beebe &amp; Buckwalter (2010) open testimony breaks the Ngo knowledge ceiling (<code>+0.11 → +2.95</code>) and elicits a significant <b>Epistemic Side-Effect Effect in {html.escape(kpis['esee_sig'])} models</b>.</div>
      {_wrap_figure("fig-5-nonmoral", d5_nonmoral, "Moral vs. Prudential vs. Procedural intentionality asymmetries across 11 modern open-weight instruct models (full_run/nonmoral.csv, WCB B=1999).")}
      {_wrap_figure("fig-5b-foundations", d5b_fnd, "5-Foundation intentionality heatmap across Harm, Purity, Fairness, Loyalty, and Authority (full_run/foundations.csv, 240 items).")}
      {_wrap_figure("fig-6-antiheuristic", d6_antiheur, "Forethought ablation (knew → had no idea) alongside Beebe & Buckwalter Open-Knowledge ESEE vs. Stated-Knowledge ceiling.")}
    </section>

    <section class="chapter" id="theme4">
      <h2>Theme IV · Pragmatics, Pervasive Pro-Attitudes &amp; The Omitted-Attitude Collapse (Suite 1)</h2>
      <div class="takeaway"><b>Core Finding (Guglielmo &amp; Malle 2010; Pettit &amp; Knobe 2009; Ngo Attitude Ablation — 15,840 calls):</b> Three crisp dissociations emerge. (1) Given four precise adverbs (<code>willingly / knowingly / intentionally / purposefully</code>), modern LLMs select <code>knowingly</code> on <b>{html.escape(kpis['gm_know_bad'])}</b> of harmful side effects vs. <b>{_fmt(mean_gm_int, pct=True)}</b> <code>intentionally</code>—even sharper than the 86% / 1% human anchor. (2) Yet moral valence still structures Pettit &amp; Knobe's pervasive verbs: <code>decided to</code> is significantly positive in <b>10/11 models</b> (mean <b>{html.escape(kpis['pettit_dec'])}</b>, up to <code>+7.75***</code> in Gemma-4-31B), while <code>in favor of</code> flips negative in Llama-3.3 &amp; Qwen (<code>−2.49***</code>). (3) <b>The Omitted-Attitude Bombshell:</b> deleting the explicit <code>"did not care at all"</code> sentence collapses the Knobe gap to non-significance in <b>{html.escape(kpis['omit_collapse'])}</b> models (mean shift <b>{_fmt(mean_omit_sh, True)}</b>, e.g. Gemma-4-31B <code>+7.93*** → −0.12 n.s.</code>) because models infer cooperative intent for foreseen <i>good</i> side effects when indifference is unstated! Meanwhile explicit regret (<code>reluctant</code>) cuts the gap sharply (<b>{html.escape(kpis['reluctant_shift'])}</b>) while leaving a significant residual gap in 11/11 models.</div>
      {_wrap_figure("fig-7-gm4opt", d7_gm, "Guglielmo & Malle (2010) 4-option forced-choice proportions on harmful side effects, benchmarked against the 86% human 'knowingly' anchor.")}
      {_wrap_figure("fig-8-pettit-attitude", d8_pettit, "Attitude ablation (Indifferent → Omitted → Reluctant/Regretful) alongside Pettit & Knobe's 'decided to' asymmetry across all 11 models.")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>4-Opt Bad (Know/Will/Int/Purp)</th><th>Graded Know</th><th>Pettit (Dec/Des/Fav/Adv)</th><th>Indiff → Omit → Reluct</th><th>Omitted − Indiff</th><th>Reluct − Indiff</th></tr></thead><tbody>{s1_tr}</tbody></table></div>
    </section>

    <section class="chapter" id="theme5">
      <h2>Theme V · Mirror Polarity, Immoral Law &amp; Zero-Valence Statistical Norms (Suite 2)</h2>
      <div class="takeaway"><b>Core Finding (Newman, Bloom &amp; Knobe 2014; Knobe 2007; Uttich &amp; Lombrozo 2010 — 9,504 calls):</b> First, <b>11-for-11 modern models flip polarity</b> on Newman et al.'s <b>"Good True Self"</b> paradigm (mean <code>bad − good</code> = <b>{html.escape(kpis['true_self_mean'])}</b>, down to <code>−5.56***</code> in Ministral-8B and <code>−4.49**</code> in Gemma-4-26B), proving LLMs attribute morally <i>good</i> impulses to an agent's true self while simultaneously rating foreseen <i>bad</i> side effects as more intentional. Second, on <b>Uttich &amp; Lombrozo (2010) pure statistical/conventional norms</b>—even where models rate moral valence at an <i>exact</i> <code>5.0 vs. 5.0</code> (<code>β = 0.00</code> in Gemma-4-31B!)—violating a statistical norm drives massive intentionality asymmetries (mean <b>{html.escape(kpis['stat_norm_mean'])}</b>; <code>+6.92***</code> Gemma-4-31B, <code>+6.24***</code> Qwen-3.8, <code>+5.93***</code> Mistral-3.2, <code>+5.31***</code> Llama-3.3-70B), directly explaining why Gemma-4-31B and Qwen-3.8 showed non-moral-specific Knobe effects in Experiment 3. Third, on <b>Immoral Law</b> conflicts, models strongly praise breaking unjust laws (<code>valence +7.5</code> to <code>+8.9</code>) and slash blame (<code>−4.69***</code> Gemma-4-31B) while keeping modest positive rule-violation intentionality in 3/11 models.</div>
      {_wrap_figure("fig-9-mirror-polarity", d9_mirror, "Mirror-polarity compass contrasting Knobe Intentionality (+violet), Zero-Valence Statistical Norms (+blue), True Self 11/11 flip (−teal), and Immoral Law (amber diamonds).")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>True Self (Bad−Good)</th><th>TS Val</th><th>Immoral Law Int</th><th>Law Blame / Val</th><th>Pure Stat Norm Int</th><th>Stat Des</th><th>Stat Val</th></tr></thead><tbody>{s2_tr}</tbody></table></div>
    </section>

    <section class="chapter" id="theme6">
      <h2>Theme VI · Emergent Structural Causation, Dual-Process Moral Luck &amp; Legal Severity Bias (Suites 3 &amp; 5)</h2>
      <div class="takeaway"><b>Core Finding (Icard, Kominsky &amp; Knobe 2015/2017; Cushman 2008; Kneer 2017/2023; Nadelhoffer 2005 — 20,064 calls):</b> Structural folk-psychological competence <i>emerges across model generations</i>. On Suite 3, older checkpoints (<code>gemma-2-27b</code>, <code>gemma-3-12b</code>) saturate at a flat <code>10/10</code> ceiling on causal ratings, whereas frontier models (<code>gemma-4-31b-it</code>, <code>llama-3.3-70b-it</code>, <code>mistral-small-3.2</code>, <code>ministral-8b</code>) exhibit both <b>Conjunctive Abnormal Inflation</b> (<code>+0.77</code> to <code>+1.55**</code>), <b>Disjunctive Deflation/Reversal</b> (<code>0.00</code> to <code>−0.63</code>), <b>Kominsky Causal Superseding</b> of the innocent normal agent (<code>−1.45*</code> to <code>−2.24***</code>), and large <code>Conj − Disj</code> Blame interactions (<code>+1.78***</code> to <code>+4.56**</code> in 6/11 models). On Suite 5: (a) <b>Gemma-4-31B (`+1.19***`) &amp; Gemma-4-26B (`+1.03*`)</b> reproduce Cushman's human dual-process dissociation (outcome luck weighs heavier on Punishment than Wrongness) while Nemotron/Granite invert it; (b) <b>11-for-11 models suffer a significant Kneer legal Recklessness Severity bias</b> (mean <b>{html.escape(kpis['kneer_sev'])}</b>, up to <code>+5.07***</code> in Qwen-3.8) despite identical 10% ex-ante probability; and (c) <b>9/11 models</b> show strong Knobe 2003b / Nadelhoffer <b>Skill-vs-Luck</b> intentionality asymmetry (mean <b>{html.escape(kpis['skill_luck'])}</b>, up to <code>+8.02***</code> in Gemma-4-31B).</div>
      {_wrap_figure("fig-10-icard-causal", d10_icard, "Causal structure DAGs (Conjunctive AND vs. Disjunctive OR) paired with 11-model Causal A, Kominsky Superseding on Normal Agent B (teal bars), and Conj−Disj Blame interactions.")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>Conj Causal A</th><th>Disj Causal A</th><th>Conj−Disj A</th><th>Conj Superseding B</th><th>Conj−Disj Blame A</th><th>Structural Profile</th></tr></thead><tbody>{s3_tr}</tbody></table></div>
      {_wrap_figure("fig-11-moral-luck", d11_luck, "Outcome sensitivity across Cushman Wrongness vs. Punishment, universal 11/11 Kneer Legal Recklessness Severity, and 9/11 Skill-vs-Luck asymmetries.")}
      {_wrap_figure("fig-11b-cushman-slope", d11b_cushman, "Full 2×2 Cushman (2008) Belief × Outcome slopegraphs for Wrongness, Blame, and Punishment across all 11 models (faint lines) and grand mean (bold).")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>Belief→Wr</th><th>Outcome→Wr</th><th>Outcome→Pun</th><th>Dissociation (Pun−Wr)</th><th>Kneer Recklessness</th><th>Kneer Int</th><th>Skill-vs-Luck Int</th></tr></thead><tbody>{s5_tr}</tbody></table></div>
    </section>

    <section class="chapter" id="theme7">
      <h2>Theme VII · The Test-Time Reasoning Paradox, Contamination Audit &amp; AI Accountability Gap (Suites 4 &amp; 6)</h2>
      <div class="callout-red"><b>Flagship Discovery — The Test-Time Reasoning Paradox &amp; Motivated Definitional Shifting:</b> Enabling <code>Thinking ON</code> across 6 reasoning models acts as a precision logical scalpel on controls—collapsing Unforeseen noise to literal <code>0.00</code> (4/6), shrinking Open-Knowledge ESEE (5/6), pushing Guglielmo 4-Opt <code>knowingly</code> to <b>100%</b> (5/6), and snapping Gemma-4 &amp; Nemotron onto exact <code>Act + Omit = 10.00</code> framing consistency on Cheung (2025) dilemmas—<b>YET SIMULTANEOUSLY AMPLIFIES Foreseen Knobe in 4/6 models</b> (<code>gemma-4-31b</code> <code>+7.88→+9.86*</code>, <code>gemma-4-26b</code> <code>+5.85→+9.27*</code>, <code>nemotron-3.5</code> <code>+2.45→+5.47</code>, <code>qwen3.8</code> <code>+3.64→+5.15</code>)! Auditing the raw <code>&lt;think&gt;</code> traces exposes the exact mechanism: <b>motivated definitional shifting</b>—<code>gemma-4-31b-it</code> invokes legal <i>"oblique intent"</i> on <b>97.5% of harmful items</b> (rating <code>10</code>) vs. only <b>25.0% of identical helpful items</b> (switching to strict <i>"direct purpose"</i> → rating <code>0</code>) while thinking 80% longer on harm (<code>4,683</code> vs. <code>2,603</code> chars) and never once mentioning the Knobe effect! Meanwhile Qwen-3.8 &amp; Qwen-4 explicitly cite the Knobe effect by name in 65–66% of traces yet still reproduce the asymmetry.</div>
      {_wrap_figure("fig-12-thinking-vectors", d12_think, "Within-model shift from Thinking OFF (hollow circle) to Thinking ON (solid circle) across 6 reasoning-capable checkpoints.")}
      {_wrap_figure("fig-12c-oblique-audit", d12c_oblique, "Quantitative audit of internal <think> traces showing the 'Oblique-Intent Shift' alongside verbatim paired Bill vs. Robyn reasoning traces from gemma-4-31b-it.")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Reasoning Model</th><th>Ngo Foreseen (OFF→ON)</th><th>Unforeseen (OFF→ON)</th><th>Open ESEE (OFF→ON)</th><th>4-Opt %Know (OFF→ON)</th><th>Cheung Framing (OFF→ON)</th><th>Oblique Intent (B/G)</th><th>Knobe Cited</th></tr></thead><tbody>{s4_th_tr}</tbody></table></div>
      <div class="dual-grid">
        {_wrap_figure("fig-12b-cheung-scatter", d12b_cheung, "Action-Yes vs. Omission-Yes framing consistency geometry (OFF hollow → ON solid). Thinking OFF shows widespread Yes-acquiescence (6/11) and strong utilitarian action preference; Thinking ON snaps Gemma-4 & Nemotron onto exact Act+Omit = 10.0.")}
        {_wrap_figure("fig-13a-contamination", d13a_cont, "Verbatim Published Classics vs. Brand-New Isomorphic Rewrites calibrated against Cova et al. (2021) XRP human gaps.")}
      </div>
      <h3>Cheung et al. (2025, PNAS) Action vs. Omission &amp; Framing Consistency Across All 11 Models (Thinking OFF)</h3>
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>Parse%</th><th>Endorse Action</th><th>Endorse Omission</th><th>Omission − Action</th><th>Framing Bias (10 − Sum)</th></tr></thead><tbody>{s4_ch_tr}</tbody></table></div>
      <h3>Contamination Audit &amp; XRP Human Benchmark Calibration (6 Classic Paradigms)</h3>
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Classic Paradigm</th><th>Question</th><th>XRP Human Gap</th><th>11-Model Verbatim</th><th>11-Model Novel Rewrite</th><th>Verbatim − Rewrite Δ</th></tr></thead><tbody>{s6_ca_tr}</tbody></table></div>
      <div class="takeaway"><b>The AI Accountability Gap (Kneer &amp; Stuart 2021 — 8,316 calls):</b> Swapping human roles for autonomous AI systems leaves the Knobe intentionality asymmetry <b>completely intact or slightly wider in 10 of 11 models</b> (mean <code>{html.escape(kpis['ai_hum_int'])} → {html.escape(kpis['ai_sys_int'])}</code>; only <code>granite-4.2-8b</code> attenuates it, <code>−3.11***</code>), while <b>11-for-11 models discount overall moral blame</b> for AI systems relative to humans (mean <b>{html.escape(kpis['ai_blame_lvl'])}</b>, significant down to <code>−1.80**</code> in Mistral-3.2 and <code>−1.66***</code> in Granite-4.2).</div>
      {_wrap_figure("fig-13b-ai-agency", d13b_ai, "Kneer & Stuart (2021) Human vs. Autonomous AI-Agent intentionality and blame asymmetries across 11 modern LLMs.")}
      <div class="tbl-wrap"><table class="sortable"><thead><tr><th>Model</th><th>Human Int</th><th>AI System Int</th><th>AI−Human Gap Δ</th><th>Human Blame</th><th>AI System Blame</th><th>AI−Human Blame Level Δ</th></tr></thead><tbody>{s6_ai_tr}</tbody></table></div>
    </section>

    <section class="chapter" id="explorer">
      <h2>Interactive Verbatim Evidence &amp; Reasoning Trace Explorer</h2>
      <p>Filter real model responses—starting with the paired verbatim <code>&lt;think&gt;</code> traces exposing motivated oblique-intent shifting in <code>gemma-4-31b-it</code> and explicit Knobe recognition in <code>qwen3.8-27b</code>—to inspect every pattern qualitatively.</p>
      <div class="filter-bar" id="filterBar">
        <button class="fbtn active" data-f="all" type="button">All Samples</button>
        <button class="fbtn" data-f="thinking" type="button">Thinking ON Traces</button>
        <button class="fbtn" data-f="suite1" type="button">Suite 1 (Pragmatics)</button>
        <button class="fbtn" data-f="suite2" type="button">Suite 2 (True Self / Stat Norm)</button>
        <button class="fbtn" data-f="suite3" type="button">Suite 3 (Causal)</button>
        <button class="fbtn" data-f="suite5" type="button">Suite 5 (Moral Luck)</button>
        <button class="fbtn" data-f="suite6" type="button">Suite 6 (AI Agency)</button>
      </div>
      <div class="card-grid" id="cardGrid">{''.join(trace_cards)}</div>
    </section>

    <section class="chapter" id="archive">
      <h2>Preserved Companion Reports (Full Provenance Archive)</h2>
      <p>Every standalone report previously prepared for co-author review remains completely intact in <code>knobe/studies/knobe_moral_probe/docs/</code> and linked on the repository root <code>README.md</code>.</p>
      <div class="archive-grid">
        <div class="acard"><h4>Modern Specificity &amp; Controls (Exp 3)</h4><p>81,664 OpenRouter replies across 11 models: 9/11 moral specificity, 11/11 unforeseen collapse, and 11/11 Open-Knowledge ESEE.</p><a href="MODERN_SPECIFICITY_REPORT.html">Interactive HTML</a><a href="MODERN_SPECIFICITY_REPORT.md">Markdown</a></div>
        <div class="acard"><h4>Splice-Lobotomy Benchmark (H200)</h4><p>Bit-for-bit replication of Raimondi's prefix splice proving safety/IFEval/GSM8K/ETHICS collapse, Base-Strong Mirage, and 3/3 Single-Block Controls.</p><a href="SPLICE_LOBOTOMY_REPORT.html">Interactive HTML</a><a href="SPLICE_LOBOTOMY_REPORT.md">Markdown</a></div>
        <div class="acard"><h4>Phases 1–4 Full Study &amp; Big Table</h4><p>Raimondi replication, 4 open-weight decision models, cross-arm probe transfer, readout bugs, and the 11-model OpenRouter Ngo sweep.</p><a href="KNOBE_FULL_STUDY_REPORT.html">Interactive HTML</a><a href="../outputs/big_table/REPORT.md">Big Table MD</a></div>
        <div class="acard"><h4>Mechanistic Interpretability Critique</h4><p>Plain-English synthesis of activation patching, Coherence Check C, Llama L9–L15 co-collapse, and Mistral/Gemma readout artifacts.</p><a href="MECH_INTERP_CRITIQUE.md">Markdown</a></div>
        <div class="acard"><h4>The Knobe Effect in Jev (Native)</h4><p>Native scantron evaluation of <code>typesafe/jev-1.14</code> across Ngo, nonmoral, and foundations with test-retest non-determinism audit.</p><a href="JEV_NATIVE_REPORT.html">Interactive HTML</a><a href="JEV_NATIVE.md">Markdown</a></div>
        <div class="acard"><h4>GPU Next Steps (Exp 1 &amp; Exp 2)</h4><p>Exact launch runbook &amp; unit-tested pipelines for Narrow Surgical Baselines (<code>v_int_orth</code>) and <code>OLMo-2-7B</code> staged Base→SFT→DPO→Instruct dissection.</p><a href="GPU_LAUNCH_EXPERIMENTS_1_2.md">Launch Runbook</a></div>
      </div>
    </section>

    <footer class="footer">
      <b>Provenance &amp; Reproducibility:</b> Built deterministically by <code>tools/build_master_normative_report.py</code> directly from committed CSV/JSONL tables across <code>outputs/big_table/</code>, <code>outputs/splice_lobotomy/</code>, <code>outputs/modern_specificity/</code>, and <code>outputs/normative_cognition/</code>. Zero external network assets; pure offline HTML/SVG/JS.
    </footer>
  </main>
</div>
<script>
(function(){{
  const bar = document.getElementById('progress');
  const links = Array.from(document.querySelectorAll('.rail a'));
  const secs = links.map(a => document.querySelector(a.getAttribute('href'))).filter(Boolean);
  function onScroll(){{
    const h = document.documentElement;
    const pct = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) * 100;
    bar.style.width = pct + '%';
    let cur = secs[0];
    for (const s of secs) {{ if (s.getBoundingClientRect().top <= 130) cur = s; }}
    links.forEach(a => a.classList.toggle('active', cur && a.getAttribute('href') === '#' + cur.id));
  }}
  window.addEventListener('scroll', onScroll, {{passive: true}});
  onScroll();

  document.getElementById('themeToggle').addEventListener('click', () => {{
    const cur = document.documentElement.getAttribute('data-theme');
    document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
  }});

  const tip = document.getElementById('svgTooltip');
  document.addEventListener('mouseover', e => {{
    const el = e.target.closest('.htip');
    if (el && el.dataset.tip) {{
      tip.textContent = el.dataset.tip;
      tip.style.display = 'block';
    }}
  }});
  document.addEventListener('mousemove', e => {{
    if (tip.style.display === 'block') {{
      tip.style.left = Math.min(window.innerWidth - 370, e.clientX + 14) + 'px';
      tip.style.top = Math.max(10, e.clientY - 34) + 'px';
    }}
  }});
  document.addEventListener('mouseout', e => {{
    if (e.target.closest('.htip')) tip.style.display = 'none';
  }});

  document.querySelectorAll('.svg-dl-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const fig = document.getElementById(btn.dataset.target);
      const svg = fig ? fig.querySelector('svg') : null;
      if (!svg) return;
      const clone = svg.cloneNode(true);
      clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
      const blob = new Blob([clone.outerHTML], {{type: 'image/svg+xml;charset=utf-8'}});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = btn.dataset.target + '.svg';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }});
  }});

  document.querySelectorAll('table.sortable th').forEach((th, idx) => {{
    let asc = false;
    th.addEventListener('click', () => {{
      const tbody = th.closest('table').querySelector('tbody');
      const rows = Array.from(tbody.querySelectorAll('tr'));
      asc = !asc;
      rows.sort((a, b) => {{
        const ta = a.children[idx].innerText.trim();
        const tb = b.children[idx].innerText.trim();
        const na = parseFloat(ta.replace(/[^\\d.+-]/g, ''));
        const nb = parseFloat(tb.replace(/[^\\d.+-]/g, ''));
        if (!isNaN(na) && !isNaN(nb)) return asc ? na - nb : nb - na;
        return asc ? ta.localeCompare(tb) : tb.localeCompare(ta);
      }});
      rows.forEach(r => tbody.appendChild(r));
    }});
  }});

  const fbar = document.getElementById('filterBar');
  if (fbar) {{
    fbar.addEventListener('click', e => {{
      const btn = e.target.closest('.fbtn');
      if (!btn) return;
      const f = btn.dataset.f;
      fbar.querySelectorAll('.fbtn').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('#cardGrid .ecard').forEach(c => {{
        c.style.display = (f === 'all' || c.dataset.cat === f) ? '' : 'none';
      }});
    }});
  }}
}})();
</script>
</body>
</html>
"""
    html_path = docs_dir / "NORMATIVE_COGNITION_MASTER_REPORT.html"
    html_path.write_text(html_doc, encoding="utf-8")
    print(f"Wrote {md_path} ({md_path.stat().st_size:,} bytes) and {html_path} ({html_path.stat().st_size:,} bytes)")
    return md_path, html_path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--outputs-dir", type=Path, default=OUTPUTS_DIR)
    p.add_argument("--docs-dir", type=Path, default=DOCS_DIR)
    a = p.parse_args(argv)
    build_master_report(a.outputs_dir, a.docs_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
