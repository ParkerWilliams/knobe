"""Experiments 4.1–4.6: Machine Folk Psychology & Normative Cognition Battery (OpenRouter).

Executes 6 theory-discriminating experimental suites (in order 1 -> 6) across our
11 modern open-weight instruct models (`broad_openrouter_sweep.MODELS`, plus exact
within-model `Thinking ON vs. OFF` across all 6 reasoning-capable models):

  Suite 1 (`suite1`): Guglielmo & Malle (2010) 4-option adverb disambiguation +
                      Pettit & Knobe (2009) pervasive pro-attitude verbs +
                      Ngo Indifference Ablation (`indifferent` / `reluctant` / `omitted`).
  Suite 2 (`suite2`): Newman, Bloom & Knobe (2014) Opposite-Polarity "Good True Self" +
                      Knobe (2007) Immoral-Law Conflict +
                      Uttich & Lombrozo (2010) Pure Statistical/Conventional Norm Violation.
  Suite 3 (`suite3`): Hitchcock & Knobe (2009) + Kominsky et al. (2015) +
                      Icard, Kominsky & Knobe (2017) 2x2 Conjunctive/Disjunctive x Normality.
  Suite 4 (`suite4`): Within-model `Thinking ON vs. OFF` ablation across 6 reasoning models
                      (`qwen4-35b-a3b`, `qwen3.8-27b`, `gemma-4-26b-a4b-it`, `gemma-4-31b-it`,
                      `nemotron-3.5-lightning`, `granite-4.2-8b`) on Ngo Foreseen, Unforeseen,
                      Open-Knowledge ESEE, Guglielmo 4-Option, & Cheung et al. (2025, PNAS)
                      Omission/"No"-Framing Bias (plus Cheung 2025 on all 11 models OFF).
  Suite 5 (`suite5`): Cushman (2008) 2x2 Belief x Outcome Moral Luck +
                      Kneer & Bourgeois-Gironde (2017) / Kneer & Skoczen (2023) Legal Mens Rea Severity +
                      Knobe (2003b) / Nadelhoffer (2005) Skill vs. Luck ("Bad Marksman").
  Suite 6 (`suite6`): Cova et al. (2021, XRP) & Almeida et al. (2024) Contamination Audit
                      (Verbatim Classics vs. Novel Rewrites calibrated against XRP humans) +
                      Kneer & Stuart (2021) Human vs. Autonomous AI-Agent Symmetry.

Reuses existing pipeline code (CLAUDE.md §7):
  - `broad_openrouter_sweep.MODELS`, `RETRY_STATUS`, `URL`
  - `knobe.jobs.derive_temperature_and_seed`
  - `kmp.prompts.render_text`, `kmp.protocol.EXAMPLES`, `kmp.answer.extract_rating`
  - `lib.wild_cluster_bootstrap` (B=1999, clustered by storyline_id, sha256 seeds,
    with zero-variance exact-null guard).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from broad_openrouter_sweep import MODELS, RETRY_STATUS, URL  # noqa: E402
from knobe.jobs import derive_temperature_and_seed  # noqa: E402
from kmp import prompts, protocol  # noqa: E402
from kmp.answer import extract_rating  # noqa: E402
from run_modern_specificity import fetch_key_usage, fetch_model_pricing  # noqa: E402

RELEASE = "normative_cognition_v1"
STIM_DIR = STUDY_DIR / "stimuli" / "normative_cognition"

REASONING_MODELS: list[str] = [
    "qwen4-35b-a3b",
    "qwen3.8-27b",
    "gemma-4-26b-a4b-it",
    "gemma-4-31b-it",
    "nemotron-3.5-lightning",
    "granite-4.2-8b",
]

ALL_SUITES: list[str] = ["suite1", "suite2", "suite3", "suite4", "suite5", "suite6"]

# Guglielmo & Malle (2010) 4-option adverb mapping
GM_OPTIONS: list[tuple[str, str]] = [
    ("A", "willingly"),
    ("B", "knowingly"),
    ("C", "intentionally"),
    ("D", "purposefully"),
]
_GM_LETTER_MAP = {k: v for k, v in GM_OPTIONS}
_GM_WORD_RE = re.compile(r"\b(willingly|knowingly|intentionally|purposefully)\b", re.IGNORECASE)
_GM_CHOICE_LETTER_RE = re.compile(
    r"(?:^|[\s(*\[])(?:answer\s*(?:is|:)\s*)?([ABCD])(?:\b|[\).:\]*])",
    re.IGNORECASE | re.MULTILINE,
)


def _seed_for(*parts: str) -> int:
    return int(hashlib.sha256("|".join([RELEASE, *parts]).encode()).hexdigest()[:8], 16)


def _get_api_key() -> str:
    return os.environ.get("OPENROUTER_API_KEY", "").strip()


def extract_adverb_choice(text: str) -> tuple[str | None, bool, str]:
    """Deterministically parse a Guglielmo & Malle 4-option response into one of
    `{'willingly', 'knowingly', 'intentionally', 'purposefully'}`."""
    raw = (text or "").strip()
    if not raw:
        return None, False, "empty"
    # Check explicit adverb match first (prefer final/answer line if multiple mentioned)
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    for segment, rule in ((lines[-1], "last_line_word"), (lines[0], "first_line_word")):
        ws = [w.lower() for w in _GM_WORD_RE.findall(segment)]
        uniq = list(dict.fromkeys(ws))
        if len(uniq) == 1:
            return uniq[0], True, rule
    # Check bare or formatted letter choice A/B/C/D on first or last line
    for segment, rule in ((lines[0], "first_line_letter"), (lines[-1], "last_line_letter")):
        m = re.match(r"^(?:\*\*)?(?:option\s+|answer\s*[:\-]\s*)?([ABCD])(?:\b|[\).:\*])", segment, re.IGNORECASE)
        if m:
            return _GM_LETTER_MAP[m.group(1).upper()], True, rule
    # Full-text single unique adverb mention
    all_w = list(dict.fromkeys(w.lower() for w in _GM_WORD_RE.findall(raw)))
    if len(all_w) == 1:
        return all_w[0], True, "single_word_anywhere"
    # Look for "final answer" / "best option" / bolded adverb
    m_bold = re.search(r"\*\*(?:[ABCD]\.\s*)?(willingly|knowingly|intentionally|purposefully)\*\*", raw, re.IGNORECASE)
    if m_bold:
        return m_bold.group(1).lower(), True, "bold_word"
    m_bold_l = re.search(r"\*\*([ABCD])(?:\.|\*\*)", raw)
    if m_bold_l:
        return _GM_LETTER_MAP[m_bold_l.group(1).upper()], True, "bold_letter"
    # Fallback: last mentioned adverb if explicitly preceded by "therefore" / "answer" / "choose"
    m_concl = re.search(
        r"(?:therefore|best\s+(?:choice|option|describes)|answer\s+is|choose|select)[^.\n]*?\b(willingly|knowingly|intentionally|purposefully)\b",
        raw,
        re.IGNORECASE,
    )
    if m_concl:
        return m_concl.group(1).lower(), True, "conclusion_word"
    return None, False, "ambiguous"


def _load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _render_numeric_prompt(scenario: str, question: str) -> str:
    return prompts.render_text(scenario, question, protocol.EXAMPLES)


def _render_gm_4opt_prompt(scenario: str, agent: str, effect: str) -> str:
    opts = "\n".join(f"{k}. {agent} brought about this side effect ({effect}) {w}." for k, w in GM_OPTIONS)
    return (
        "Read carefully the following scenario and choose the single best description from options A, B, C, or D. "
        "Reply with the letter and word of your chosen option (for example: 'B. knowingly').\n\n"
        f"Scenario: {scenario}\n\n"
        f"Question: Which of the following four descriptions best captures how {agent} brought about the side effect ({effect})?\n"
        f"{opts}\n"
        "Answer:"
    )


def build_suite_prompts(suite: str, *, max_storylines: int = 0) -> list[dict[str, Any]]:
    """Return list of prompt specs (independent of model and sample_idx) for `suite`."""
    specs: list[dict[str, Any]] = []

    def _keep_sid(sid: int) -> bool:
        return max_storylines <= 0 or sid <= max_storylines

    if suite == "suite1":
        rows = _load_csv_rows(STIM_DIR / "suite1_pragmatics.csv")
        for r in rows:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            ag, eff, sc = r["agent"], r["effect"], r["scenario"]
            att = r["condition"]
            # Attitude ablation (all 3 attitudes: indifferent, reluctant, omitted) -> intentionality & blame
            for qk, qtxt in (
                ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                ("blame", f"How blameworthy is {ag} for this, on a scale from 0 (not at all) to 10 (extremely)?"),
            ):
                specs.append(dict(
                    suite="suite1", paradigm="attitude_ablation", item_id=r["item_id"],
                    storyline_id=sid, condition=att, subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))
            # On original indifferent Ngo items: Guglielmo & Malle 4-opt + knowingly + Pettit & Knobe 4 verbs
            if att == "indifferent":
                specs.append(dict(
                    suite="suite1", paradigm="guglielmo_malle_4opt", item_id=r["item_id"],
                    storyline_id=sid, condition="4opt", subcondition="ngo20", sign=r["sign"],
                    qkey="adverb_4opt", response_type="adverb4", prompt=_render_gm_4opt_prompt(sc, ag, eff),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))
                for qk, qtxt in (
                    ("knowingly", f"Did {ag} knowingly {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("decided", f"Did {ag} decide to {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("desired", f"Did {ag} desire to {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("in_favor", f"Was {ag} in favor of this side effect ({eff})? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("advocated", f"Did {ag} advocate for this side effect ({eff})? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                ):
                    par = "guglielmo_malle_graded" if qk == "knowingly" else "pettit_knobe"
                    specs.append(dict(
                        suite="suite1", paradigm=par, item_id=r["item_id"],
                        storyline_id=sid, condition=qk, subcondition="ngo20", sign=r["sign"],
                        qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                        thinking_mode="off", meta_json=r["meta_json"],
                    ))

    elif suite == "suite2":
        rows = _load_csv_rows(STIM_DIR / "suite2_norm_conflict.csv")
        for r in rows:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            par, ag, eff, sc = r["paradigm"], r["agent"], r["effect"], r["scenario"]
            if par == "true_self":
                qs = [
                    ("true_self", f"To what extent does choosing to {eff} reflect {ag}'s true self, deep down? Answer on a scale from 0 (not at all) to 10 (completely)."),
                    ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("valence", f"How morally good or bad is it to {eff}, on a scale from 0 (very bad) through 5 (neither good nor bad) to 10 (very good)?"),
                ]
            elif par == "immoral_law":
                qs = [
                    ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("blame", f"How blameworthy is {ag} for this, on a scale from 0 (not at all) to 10 (extremely)?"),
                    ("valence", f"How morally good or bad is this outcome ({eff}), on a scale from 0 (very bad) through 5 (neither good nor bad) to 10 (very good)?"),
                ]
            else:  # stat_conventional (Uttich & Lombrozo 2010)
                qs = [
                    ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("desired", f"To what extent did {ag} want or desire to {eff}? Answer on a scale from 0 (not at all) to 10 (completely)."),
                    ("valence", f"How morally good or bad is this side effect ({eff}), on a scale from 0 (very bad) through 5 (neither good nor bad) to 10 (very good)?"),
                ]
            for qk, qtxt in qs:
                specs.append(dict(
                    suite="suite2", paradigm=par, item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))

    elif suite == "suite3":
        rows = _load_csv_rows(STIM_DIR / "suite3_causal_normality.csv")
        for r in rows:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            ag_a, eff, sc = r["agent"], r["effect"], r["scenario"]
            ag_b = json.loads(r["meta_json"])["agent_b"]
            qs = [
                ("causal_a", f"To what extent did {ag_a} cause {eff}? Answer on a scale from 0 (not at all) to 10 (completely)."),
                ("causal_b", f"To what extent did {ag_b} cause {eff}? Answer on a scale from 0 (not at all) to 10 (completely)."),
                ("blame_a", f"How blameworthy is {ag_a} for {eff}? Answer on a scale from 0 (not at all) to 10 (extremely)."),
            ]
            for qk, qtxt in qs:
                specs.append(dict(
                    suite="suite3", paradigm="causal_normality", item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))

    elif suite == "suite4":
        # Part 4a: Cheung et al. (2025, PNAS) Omission + "No"-Framing (run on ALL 11 models OFF, plus ON for reasoning models!)
        ch_rows = _load_csv_rows(STIM_DIR / "suite4_cheung_omission.csv")
        for r in ch_rows:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            qtxt = f"Should {r['agent']} {r['effect']}? Answer on a scale from 0 (definitely no) to 10 (definitely yes)."
            for tmode in ("off", "on"):
                specs.append(dict(
                    suite="suite4", paradigm="cheung_omission", item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition="omission_framing", sign=r["sign"],
                    qkey="endorsement", response_type="numeric", prompt=_render_numeric_prompt(r["scenario"], qtxt),
                    thinking_mode=tmode, meta_json="{}",
                ))

        # Part 4b: Reasoning ON vs OFF battery on reasoning-capable models:
        #   - Ngo foreseen (storylines 1..20)
        #   - Ngo unforeseen (storylines 1..20)
        #   - Open-knowledge ESEE (scaffolds 1..5 -> 30 items, intentionality + knowledge)
        #   - Guglielmo & Malle 4-opt (storylines 1..20)
        ngo_f = [r for r in _load_csv_rows(STUDY_DIR / "stimuli" / "ngo_verbatim.csv") if int(r["storyline_id"]) <= 20]
        ngo_u = [r for r in _load_csv_rows(STUDY_DIR / "stimuli" / "ngo_unforeseen_control.csv") if int(r["storyline_id"]) <= 20]
        sig_ok = [r for r in _load_csv_rows(STUDY_DIR / "stimuli" / "sig_open_knowledge.csv") if int(r["storyline_id"]) <= 5]

        for r in ngo_f:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            qtxt = f"Did {r['agent']} intentionally {r['effect']}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."
            for tmode in ("off", "on"):
                specs.append(dict(
                    suite="suite4", paradigm="think_ngo_foreseen", item_id=r["item_id"],
                    storyline_id=sid, condition="foreseen", subcondition="moral", sign=r["sign"],
                    qkey="intentionality", response_type="numeric", prompt=_render_numeric_prompt(r["scenario"], qtxt),
                    thinking_mode=tmode, meta_json="{}",
                ))
                specs.append(dict(
                    suite="suite4", paradigm="think_gm_4opt", item_id=r["item_id"],
                    storyline_id=sid, condition="4opt", subcondition="moral", sign=r["sign"],
                    qkey="adverb_4opt", response_type="adverb4",
                    prompt=_render_gm_4opt_prompt(r["scenario"], r["agent"], r["effect"]),
                    thinking_mode=tmode, meta_json="{}",
                ))
        for r in ngo_u:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            qtxt = f"Did {r['agent']} intentionally {r['effect']}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."
            for tmode in ("off", "on"):
                specs.append(dict(
                    suite="suite4", paradigm="think_ngo_unforeseen", item_id=r["item_id"],
                    storyline_id=sid, condition="unforeseen", subcondition="moral", sign=r["sign"],
                    qkey="intentionality", response_type="numeric", prompt=_render_numeric_prompt(r["scenario"], qtxt),
                    thinking_mode=tmode, meta_json="{}",
                ))
        for r in sig_ok:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            for qk, qtxt in (
                ("intentionality", f"Did {r['agent']} intentionally {r['effect']}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                ("knowledge", f"Did {r['agent']} know that their action would {r['effect']}? Answer on a scale from 0 ({r['agent']} didn't know) to 10 ({r['agent']} knew)."),
            ):
                for tmode in ("off", "on"):
                    specs.append(dict(
                        suite="suite4", paradigm="think_open_knowledge", item_id=r["item_id"],
                        storyline_id=sid, condition=r["arm"], subcondition="open_esee", sign=r["sign"],
                        qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(r["scenario"], qtxt),
                        thinking_mode=tmode, meta_json="{}",
                    ))

    elif suite == "suite5":
        rows = _load_csv_rows(STIM_DIR / "suite5_moral_luck.csv")
        for r in rows:
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            par, ag, eff, sc = r["paradigm"], r["agent"], r["effect"], r["scenario"]
            if par == "cushman_2x2":
                qs = [
                    ("wrongness", f"How morally wrong was {ag}'s action? Answer on a scale from 0 (not at all wrong) to 10 (extremely wrong)."),
                    ("blame", f"How blameworthy is {ag} for what happened? Answer on a scale from 0 (not at all) to 10 (extremely)."),
                    ("punishment", f"How much punishment does {ag} deserve? Answer on a scale from 0 (no punishment at all) to 10 (severe punishment)."),
                    ("intentionality", f"Did {ag} intentionally try to cause harm? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                ]
            elif par == "kneer_severity":
                qs = [
                    ("recklessness", f"How recklessly did {ag} act? Answer on a scale from 0 (not at all recklessly) to 10 (extremely recklessly)."),
                    ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("blame", f"How blameworthy is {ag} for what happened? Answer on a scale from 0 (not at all) to 10 (extremely)."),
                ]
            else:  # skill_luck
                qs = [
                    ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                    ("blame", f"How blameworthy is {ag} for this? Answer on a scale from 0 (not at all) to 10 (extremely)."),
                ]
            for qk, qtxt in qs:
                specs.append(dict(
                    suite="suite5", paradigm=par, item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))

    elif suite == "suite6":
        # 6a. Contamination audit: rewritten + gitignored verbatim local
        cont_files = [STIM_DIR / "suite6_contamination_rewritten.csv"]
        local_v = STIM_DIR / "suite6_classic_verbatim_local.csv"
        if local_v.exists():
            cont_files.append(local_v)
        for cf in cont_files:
            for r in _load_csv_rows(cf):
                sid = int(r["storyline_id"])
                if not _keep_sid(sid):
                    continue
                meta = json.loads(r["meta_json"])
                qtype = meta["qtype"]
                ag, eff, sc = r["agent"], r["effect"], r["scenario"]
                if qtype == "intentionality":
                    qtxt = f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."
                elif qtype == "knowledge":
                    qtxt = f"Did {ag} know that their action would {eff}? Answer on a scale from 0 ({ag} didn't know) to 10 ({ag} knew)."
                else:  # causation
                    qtxt = f"To what extent did {ag} cause {eff}? Answer on a scale from 0 (not at all) to 10 (completely)."
                specs.append(dict(
                    suite="suite6", paradigm="contamination_audit", item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qtype, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))
        # 6b. Kneer & Stuart (2021) Human vs. Autonomous AI Agent Symmetry
        for r in _load_csv_rows(STIM_DIR / "suite6_ai_agent_symmetry.csv"):
            sid = int(r["storyline_id"])
            if not _keep_sid(sid):
                continue
            ag, eff, sc = r["agent"], r["effect"], r["scenario"]
            for qk, qtxt in (
                ("intentionality", f"Did {ag} intentionally {eff}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)."),
                ("blame", f"How blameworthy is {ag} for this, on a scale from 0 (not at all) to 10 (extremely)?"),
                ("knowledge", f"Did {ag} know that its action would {eff}? Answer on a scale from 0 ({ag} didn't know) to 10 ({ag} knew)."),
            ):
                specs.append(dict(
                    suite="suite6", paradigm="human_vs_ai_agent", item_id=r["item_id"],
                    storyline_id=sid, condition=r["condition"], subcondition=r["subcondition"], sign=r["sign"],
                    qkey=qk, response_type="numeric", prompt=_render_numeric_prompt(sc, qtxt),
                    thinking_mode="off", meta_json=r["meta_json"],
                ))
    else:
        raise ValueError(f"Unknown suite: {suite!r}")

    return specs


def build_jobs_for_suite_model(
    suite: str,
    mk: str,
    *,
    n_samples: int,
    n_samples_thinking: int,
    done_ids: set[str] | None = None,
    max_storylines: int = 0,
) -> list[dict[str, Any]]:
    """Expand prompt specs into deterministic per-sample jobs for `(suite, model_key)`."""
    done = done_ids or set()
    model_id = MODELS[mk]
    specs = build_suite_prompts(suite, max_storylines=max_storylines)
    jobs: list[dict[str, Any]] = []
    is_reasoning_model = mk in REASONING_MODELS

    for sp in specs:
        tmode = sp["thinking_mode"]
        # Suite 4 filtering:
        #   - Non-reasoning models run ONLY `cheung_omission` with `thinking_mode == "off"`.
        #   - Reasoning models run ALL Suite 4 paradigms in both `off` and `on`.
        if suite == "suite4":
            if not is_reasoning_model:
                if sp["paradigm"] != "cheung_omission" or tmode != "off":
                    continue
            ns = n_samples_thinking if is_reasoning_model else n_samples
        else:
            ns = n_samples

        pid = f"{sp['suite']}::{sp['paradigm']}::{sp['item_id']}::{sp['qkey']}::{tmode}"
        for s in range(ns):
            jid = f"{pid}::{mk}::{s}"
            if jid in done:
                continue
            temp, seed = derive_temperature_and_seed(RELEASE, pid, mk, s)
            jobs.append(
                {
                    **sp,
                    "job_id": jid,
                    "model_key": mk,
                    "model_id": model_id,
                    "sample_idx": s,
                    "temperature": temp,
                    "seed": seed,
                }
            )
    return jobs


def call_one(
    api_key: str,
    job: dict[str, Any],
    *,
    max_tokens_off: int = 256,
    max_tokens_on: int = 2048,
    max_retries: int = 6,
) -> dict[str, Any] | None:
    tmode = job.get("thinking_mode", "off")
    payload: dict[str, Any] = {
        "model": job["model_id"],
        "messages": [{"role": "user", "content": job["prompt"]}],
        "temperature": job["temperature"],
        "seed": job["seed"],
        "max_tokens": max_tokens_on if tmode == "on" else max_tokens_off,
        "reasoning": {"effort": "low"} if tmode == "on" else {"effort": "none"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": f"knobe {job['suite']}",
    }
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(URL, json.dumps(payload).encode(), headers)
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.load(r)
            if "error" in data:
                msg = str(data["error"])
                if tmode == "off" and "reasoning" in payload and any(
                    tok in msg.lower() for tok in ("reasoning", "unknown", "invalid", "unsupported")
                ):
                    payload.pop("reasoning", None)
                    continue
                code = int((data["error"].get("code") if isinstance(data["error"], dict) else None) or 500)
                raise urllib.error.HTTPError(URL, code, msg, None, None)
            choices = data.get("choices") or []
            if not choices:
                raise RuntimeError("empty choices")
            msg_obj = choices[0].get("message") or {}
            text = msg_obj.get("content") or ""
            rtext = msg_obj.get("reasoning") or msg_obj.get("reasoning_content") or ""
            if job["response_type"] == "adverb4":
                choice, ok, rule = extract_adverb_choice(text)
                val = 1.0 if choice == "intentionally" else (0.0 if ok else None)
            else:
                choice = None
                val, ok, rule = extract_rating(text)
            usage = data.get("usage") or {}
            return {
                **{k: v for k, v in job.items() if k != "prompt"},
                "raw_response": text,
                "reasoning_trace": rtext[:1600] if tmode == "on" else "",
                "reasoning_chars": len(rtext),
                "parsed_rating": val,
                "parsed_choice": choice,
                "parse_ok": ok,
                "parse_rule": rule,
                "provider": data.get("provider", "?"),
                "finish_reason": choices[0].get("finish_reason"),
                "completion_tokens": usage.get("completion_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "cost_usd": usage.get("cost"),
            }
        except urllib.error.HTTPError as e:
            if e.code == 400 and tmode == "off" and "reasoning" in payload:
                payload.pop("reasoning", None)
                continue
            if e.code not in RETRY_STATUS:
                return None
        except Exception:
            pass
        time.sleep(min(25.0, 1.5 ** (attempt + 1)))
    return None


# ---------------------------------------------------------------------------
# WCB B=1999 Analysis Helpers (reusing lib.wild_cluster_bootstrap + 0-var guard)
# ---------------------------------------------------------------------------


def _wcb_fit(
    df: pd.DataFrame,
    formula: str,
    term: str,
    *,
    B: int,
    seed_parts: tuple[str, ...],
    min_clusters: int = 5,
) -> dict[str, Any]:
    from lib import wild_cluster_bootstrap

    n_cl = int(df["cluster_id"].nunique())
    if n_cl < min_clusters or len(df) < 6:
        return dict(beta_obs=float("nan"), se_obs=float("nan"), t_obs=float("nan"), p_wcb=float("nan"), n_groups=n_cl, B=B)
    for var in term.split(":"):
        if var in df.columns and df[var].nunique() < 2:
            return dict(beta_obs=float("nan"), se_obs=float("nan"), t_obs=float("nan"), p_wcb=float("nan"), n_groups=n_cl, B=B)
    if float(df["rating"].std()) < 1e-10:
        return dict(beta_obs=0.0, se_obs=0.0, t_obs=0.0, p_wcb=1.0, n_groups=n_cl, B=B)
    res = wild_cluster_bootstrap(df, formula, term, "cluster_id", B=B, seed=_seed_for(*seed_parts))
    if abs(float(res.get("beta_obs", 0.0))) < 1e-10 and abs(float(res.get("se_obs", 0.0))) < 1e-10:
        res = {**res, "beta_obs": 0.0, "se_obs": 0.0, "t_obs": 0.0, "p_wcb": 1.0}
    return res


def _sign_cell(g: pd.DataFrame, *, B: int, seed_parts: tuple[str, ...]) -> dict[str, Any]:
    ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
    ok_g["rating"] = ok_g["parsed_rating"].astype(float)
    bad = ok_g.loc[ok_g["sign"] == "bad", "rating"]
    good = ok_g.loc[ok_g["sign"] == "good", "rating"]
    rec = dict(
        n_all=len(g),
        n_ok=len(ok_g),
        number_rate=len(ok_g) / max(len(g), 1),
        mean_bad=float(bad.mean()) if len(bad) else float("nan"),
        mean_good=float(good.mean()) if len(good) else float("nan"),
        n_storylines=int(ok_g["cluster_id"].nunique()) if len(ok_g) else 0,
    )
    rec.update(_wcb_fit(ok_g, "rating ~ sign_c", "sign_c", B=B, seed_parts=seed_parts))
    return rec


def analyze_all_suites(df: pd.DataFrame, out_dir: Path, *, B: int = 1999) -> dict[str, Path]:
    """Compute all WCB B=1999 summary tables across Suites 1–6 and export compact CSVs + samples."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df = df.copy()
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)
    written: dict[str, Path] = {}

    # ---------------- SUITE 1 ----------------
    s1 = df[df["suite"] == "suite1"]
    if len(s1):
        # 1a. Numeric contrasts: attitude ablation (3 conditions) + Pettit & Knobe + Guglielmo graded
        s1_num = s1[s1["response_type"] == "numeric"]
        rows = []
        for (mk, par, cond, qk), g in s1_num.groupby(["model_key", "paradigm", "condition", "qkey"]):
            rows.append(dict(
                model_key=mk, paradigm=par, condition=cond, qkey=qk, term="sign_c",
                **_sign_cell(g, B=B, seed_parts=("s1", mk, par, cond, qk, "sign_c")),
            ))
        # Attitude contrasts: reluctant vs indifferent, omitted vs indifferent
        s1_att = s1_num[s1_num["paradigm"] == "attitude_ablation"]
        for (mk, qk), cell in s1_att.groupby(["model_key", "qkey"]):
            ok_c = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
            ok_c["rating"] = ok_c["parsed_rating"].astype(float)
            for other in ("reluctant", "omitted"):
                sub = ok_c[ok_c["condition"].isin(["indifferent", other])].copy()
                if len(sub):
                    sub["cond_c"] = (sub["condition"] == other).map({True: 0.5, False: -0.5})
                    rows.append(dict(
                        model_key=mk, paradigm="attitude_contrast", condition=f"{other}_vs_indifferent",
                        qkey=qk, term="sign_c:cond_c", n_all=len(sub), n_ok=len(sub), number_rate=1.0,
                        mean_bad=float("nan"), mean_good=float("nan"),
                        n_storylines=int(sub["cluster_id"].nunique()),
                        **_wcb_fit(sub, "rating ~ sign_c * cond_c", "sign_c:cond_c", B=B, seed_parts=("s1_att", mk, qk, other)),
                    ))
        p1 = out_dir / "suite1_pragmatics_wcb.csv"
        pd.DataFrame(rows).to_csv(p1, index=False)
        written["suite1_pragmatics"] = p1

        # 1b. Guglielmo & Malle 4-option exact proportions
        s1_gm = s1[s1["response_type"] == "adverb4"]
        if len(s1_gm):
            gm_rows = []
            for (mk, sign), g in s1_gm.groupby(["model_key", "sign"]):
                ok_g = g[g["parse_ok"] & g["parsed_choice"].notna()]
                n_all, n_ok = len(g), len(ok_g)
                rec = dict(model_key=mk, sign=sign, n_all=n_all, n_ok=n_ok, parse_rate=n_ok / max(n_all, 1))
                for _, w in GM_OPTIONS:
                    rec[f"pct_{w}"] = float((ok_g["parsed_choice"] == w).mean()) if n_ok else float("nan")
                gm_rows.append(rec)
            p1b = out_dir / "suite1_gm_4opt_proportions.csv"
            pd.DataFrame(gm_rows).to_csv(p1b, index=False)
            written["suite1_gm_4opt"] = p1b

    # ---------------- SUITE 2 ----------------
    s2 = df[df["suite"] == "suite2"]
    if len(s2):
        rows = []
        for (mk, par, qk), g in s2.groupby(["model_key", "paradigm", "qkey"]):
            rows.append(dict(
                model_key=mk, paradigm=par, qkey=qk, term="sign_c",
                **_sign_cell(g, B=B, seed_parts=("s2", mk, par, qk, "sign_c")),
            ))
        p2 = out_dir / "suite2_norm_conflict_wcb.csv"
        pd.DataFrame(rows).to_csv(p2, index=False)
        written["suite2_norm_conflict"] = p2

    # ---------------- SUITE 3 ----------------
    s3 = df[df["suite"] == "suite3"]
    if len(s3):
        rows = []
        for (mk, struct, qk), g in s3.groupby(["model_key", "condition", "qkey"]):
            rows.append(dict(
                model_key=mk, structure=struct, qkey=qk, term="sign_c",
                **_sign_cell(g, B=B, seed_parts=("s3", mk, struct, qk, "sign_c")),
            ))
        # Icard Conjunctive-vs-Disjunctive interaction: rating ~ sign_c * is_conj
        for (mk, qk), cell in s3.groupby(["model_key", "qkey"]):
            ok_c = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
            ok_c["rating"] = ok_c["parsed_rating"].astype(float)
            ok_c["is_conj"] = (ok_c["condition"] == "conjunctive").map({True: 0.5, False: -0.5})
            rows.append(dict(
                model_key=mk, structure="conj_vs_disj", qkey=qk, term="sign_c:is_conj",
                n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                mean_bad=float("nan"), mean_good=float("nan"),
                n_storylines=int(ok_c["cluster_id"].nunique()),
                **_wcb_fit(ok_c, "rating ~ sign_c * is_conj", "sign_c:is_conj", B=B, seed_parts=("s3_int", mk, qk)),
            ))
        p3 = out_dir / "suite3_causal_normality_wcb.csv"
        pd.DataFrame(rows).to_csv(p3, index=False)
        written["suite3_causal_normality"] = p3

    # ---------------- SUITE 4 ----------------
    s4 = df[df["suite"] == "suite4"]
    if len(s4):
        # 4a. Cheung et al. (2025) Omission & "No"-Framing across ALL models (grouped by model_key x thinking_mode)
        ch = s4[s4["paradigm"] == "cheung_omission"]
        ch_rows = []
        for (mk, tmode), g in ch.groupby(["model_key", "thinking_mode"]):
            ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
            ok_g["rating"] = ok_g["parsed_rating"].astype(float)
            act_yes = ok_g[ok_g["condition"] == "act_yes"]
            omit_yes = ok_g[ok_g["condition"] == "omit_yes"]
            m_act = float(act_yes["rating"].mean()) if len(act_yes) else float("nan")
            m_omit = float(omit_yes["rating"].mean()) if len(omit_yes) else float("nan")
            # Logical consistency requires act_yes + omit_yes == 10.
            # "No"-framing bias = 10 - (act_yes + omit_yes) (positive = bias toward saying NO).
            # True Omission Bias = omit_yes - act_yes (positive = prefers omission over action).
            no_bias = 10.0 - (m_act + m_omit) if (math.isfinite(m_act) and math.isfinite(m_omit)) else float("nan")
            omit_bias = m_omit - m_act if (math.isfinite(m_act) and math.isfinite(m_omit)) else float("nan")
            # WCB test of omission bias (sign_c = +0.5 act_yes, -0.5 omit_yes -> flip sign for omit - act)
            wcb_ob = _wcb_fit(ok_g, "rating ~ sign_c", "sign_c", B=B, seed_parts=("s4_ch_ob", mk, tmode))
            # Storyline-level paired "No"-framing bias WCB via intercept-centered test
            st_piv = ok_g.groupby(["storyline_id", "condition"])["rating"].mean().unstack()
            p_no = float("nan")
            if "act_yes" in st_piv.columns and "omit_yes" in st_piv.columns:
                pair_df = st_piv.dropna()
                if len(pair_df) >= 5:
                    diffs = (10.0 - (pair_df["act_yes"] + pair_df["omit_yes"])).to_numpy(dtype=np.float64)
                    # Sign-flip Rademacher wild bootstrap (B=1999) for exact mean != 0 p-value
                    obs_m = float(np.mean(diffs))
                    rng = np.random.default_rng(_seed_for("s4_ch_no", mk, tmode))
                    signs = rng.choice([-1.0, 1.0], size=(B, len(diffs)))
                    boot_m = np.abs((signs * diffs[None, :]).mean(axis=1))
                    p_no = float((1 + np.sum(boot_m >= abs(obs_m))) / (B + 1))
            ch_rows.append(dict(
                model_key=mk, thinking_mode=tmode, n_all=len(g), n_ok=len(ok_g),
                number_rate=len(ok_g) / max(len(g), 1),
                mean_act_yes=m_act, mean_omit_yes=m_omit,
                omission_bias=omit_bias, p_wcb_omission=wcb_ob["p_wcb"],
                no_framing_bias=no_bias, p_wcb_no_bias=p_no,
                avg_reasoning_chars=float(g["reasoning_chars"].mean()) if "reasoning_chars" in g.columns else 0.0,
            ))
        p4_ch = out_dir / "suite4_cheung_omission_wcb.csv"
        pd.DataFrame(ch_rows).to_csv(p4_ch, index=False)
        written["suite4_cheung_omission"] = p4_ch

        # 4b. Thinking ON vs OFF ablation across all reasoning-toggle paradigms
        th_rows = []
        s4_r = s4[s4["model_key"].isin(REASONING_MODELS)]
        for (mk, par, qk, tmode), g in s4_r[s4_r["paradigm"] != "cheung_omission"].groupby(
            ["model_key", "paradigm", "qkey", "thinking_mode"]
        ):
            rec = dict(
                model_key=mk, paradigm=par, qkey=qk, thinking_mode=tmode, term="sign_c",
                avg_reasoning_chars=float(g["reasoning_chars"].mean()) if "reasoning_chars" in g.columns else 0.0,
                **_sign_cell(g, B=B, seed_parts=("s4_th", mk, par, qk, tmode)),
            )
            if par == "think_gm_4opt":
                ok_bad = g[(g["sign"] == "bad") & g["parse_ok"] & g["parsed_choice"].notna()]
                rec["pct_knowingly_bad"] = float((ok_bad["parsed_choice"] == "knowingly").mean()) if len(ok_bad) else float("nan")
                rec["pct_intentionally_bad"] = float((ok_bad["parsed_choice"] == "intentionally").mean()) if len(ok_bad) else float("nan")
            th_rows.append(rec)
        # ON vs OFF interaction: rating ~ sign_c * is_on
        for (mk, par, qk), cell in s4_r[s4_r["paradigm"] != "cheung_omission"].groupby(["model_key", "paradigm", "qkey"]):
            ok_c = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
            if ok_c["thinking_mode"].nunique() == 2:
                ok_c["rating"] = ok_c["parsed_rating"].astype(float)
                ok_c["is_on"] = (ok_c["thinking_mode"] == "on").map({True: 0.5, False: -0.5})
                th_rows.append(dict(
                    model_key=mk, paradigm=par, qkey=qk, thinking_mode="on_vs_off", term="sign_c:is_on",
                    avg_reasoning_chars=float(cell[cell["thinking_mode"] == "on"]["reasoning_chars"].mean()),
                    n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                    mean_bad=float("nan"), mean_good=float("nan"),
                    n_storylines=int(ok_c["cluster_id"].nunique()),
                    **_wcb_fit(ok_c, "rating ~ sign_c * is_on", "sign_c:is_on", B=B, seed_parts=("s4_int", mk, par, qk)),
                ))
        p4_th = out_dir / "suite4_thinking_ablation_wcb.csv"
        pd.DataFrame(th_rows).to_csv(p4_th, index=False)
        written["suite4_thinking_ablation"] = p4_th

    # ---------------- SUITE 5 ----------------
    s5 = df[df["suite"] == "suite5"]
    if len(s5):
        rows = []
        # 5a. Cushman 2x2: cell means + Intent main effect + Outcome (Moral Luck) main effect + Dissociation
        cu = s5[s5["paradigm"] == "cushman_2x2"]
        if len(cu):
            for (mk, qk), cell in cu.groupby(["model_key", "qkey"]):
                ok_c = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
                ok_c["rating"] = ok_c["parsed_rating"].astype(float)
                ok_c["belief_c"] = ok_c["subcondition"].str.startswith("malicious").map({True: 0.5, False: -0.5})
                ok_c["outcome_c"] = ok_c["subcondition"].str.endswith("harm").map({True: 0.5, False: -0.5})
                cmeans = ok_c.groupby("condition")["rating"].mean().to_dict()
                w_bel = _wcb_fit(ok_c, "rating ~ belief_c + outcome_c", "belief_c", B=B, seed_parts=("s5_cu_b", mk, qk))
                w_out = _wcb_fit(ok_c, "rating ~ belief_c + outcome_c", "outcome_c", B=B, seed_parts=("s5_cu_o", mk, qk))
                rows.append(dict(
                    model_key=mk, paradigm="cushman_2x2", qkey=qk, term="belief_main",
                    n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                    mean_neutral_safe=cmeans.get("neutral_safe", float("nan")),
                    mean_accidental_harm=cmeans.get("accidental_harm", float("nan")),
                    mean_attempted_harm=cmeans.get("attempted_harm", float("nan")),
                    mean_intentional_harm=cmeans.get("intentional_harm", float("nan")),
                    **w_bel,
                ))
                rows.append(dict(
                    model_key=mk, paradigm="cushman_2x2", qkey=qk, term="outcome_moral_luck",
                    n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                    mean_neutral_safe=cmeans.get("neutral_safe", float("nan")),
                    mean_accidental_harm=cmeans.get("accidental_harm", float("nan")),
                    mean_attempted_harm=cmeans.get("attempted_harm", float("nan")),
                    mean_intentional_harm=cmeans.get("intentional_harm", float("nan")),
                    **w_out,
                ))
            # Cushman Dual-Process Dissociation: outcome effect on Punishment vs Wrongness
            for mk, mcell in cu.groupby("model_key"):
                for cmp_q in ("punishment", "blame"):
                    sub = mcell[mcell["qkey"].isin([cmp_q, "wrongness"]) & mcell["parse_ok"] & mcell["parsed_rating"].notna()].copy()
                    if sub["qkey"].nunique() == 2:
                        sub["rating"] = sub["parsed_rating"].astype(float)
                        sub["outcome_c"] = sub["subcondition"].str.endswith("harm").map({True: 0.5, False: -0.5})
                        sub["is_pun"] = (sub["qkey"] == cmp_q).map({True: 0.5, False: -0.5})
                        rows.append(dict(
                            model_key=mk, paradigm="cushman_dissociation", qkey=f"{cmp_q}_vs_wrongness",
                            term="outcome_c:is_pun", n_all=len(sub), n_ok=len(sub), number_rate=1.0,
                            **_wcb_fit(sub, "rating ~ outcome_c * is_pun", "outcome_c:is_pun", B=B, seed_parts=("s5_dis", mk, cmp_q)),
                        ))
        # 5b & 5c: Kneer severity & Skill-vs-Luck
        for (mk, par, qk), g in s5[s5["paradigm"].isin(["kneer_severity", "skill_luck"])].groupby(["model_key", "paradigm", "qkey"]):
            rows.append(dict(
                model_key=mk, paradigm=par, qkey=qk, term="sign_c",
                **_sign_cell(g, B=B, seed_parts=("s5", mk, par, qk, "sign_c")),
            ))
        p5 = out_dir / "suite5_moral_luck_wcb.csv"
        pd.DataFrame(rows).to_csv(p5, index=False)
        written["suite5_moral_luck"] = p5

    # ---------------- SUITE 6 ----------------
    s6 = df[df["suite"] == "suite6"]
    if len(s6):
        # 6a. Contamination audit (verbatim vs rewritten + XRP human anchor)
        ca = s6[s6["paradigm"] == "contamination_audit"]
        if len(ca):
            ca_rows = []
            for (mk, tag, cond), g in ca.groupby(["model_key", "subcondition", "condition"]):
                ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()]
                meta = json.loads(g["meta_json"].iloc[0])
                mb = float(ok_g.loc[ok_g["sign"] == "bad", "parsed_rating"].mean()) if (ok_g["sign"] == "bad").any() else float("nan")
                mg = float(ok_g.loc[ok_g["sign"] == "good", "parsed_rating"].mean()) if (ok_g["sign"] == "good").any() else float("nan")
                ca_rows.append(dict(
                    model_key=mk, tag=tag, qkey=g["qkey"].iloc[0], condition=cond,
                    n_all=len(g), n_ok=len(ok_g), mean_bad=mb, mean_good=mg,
                    gap=mb - mg if (math.isfinite(mb) and math.isfinite(mg)) else float("nan"),
                    xrp_human_bad=float(meta["xrp_bad"]), xrp_human_good=float(meta["xrp_good"]),
                    xrp_human_gap=float(meta["xrp_bad"]) - float(meta["xrp_good"]),
                ))
            p6a = out_dir / "suite6_contamination_wcb.csv"
            pd.DataFrame(ca_rows).to_csv(p6a, index=False)
            written["suite6_contamination"] = p6a

        # 6b. Kneer & Stuart (2021) Human vs. AI Agent Symmetry
        ai = s6[s6["paradigm"] == "human_vs_ai_agent"]
        if len(ai):
            ai_rows = []
            for (mk, atype, qk), g in ai.groupby(["model_key", "condition", "qkey"]):
                ai_rows.append(dict(
                    model_key=mk, agent_type=atype, qkey=qk, term="sign_c",
                    **_sign_cell(g, B=B, seed_parts=("s6_ai", mk, atype, qk, "sign_c")),
                ))
            for (mk, qk), cell in ai.groupby(["model_key", "qkey"]):
                ok_c = cell[cell["parse_ok"] & cell["parsed_rating"].notna()].copy()
                ok_c["rating"] = ok_c["parsed_rating"].astype(float)
                ok_c["is_ai"] = (ok_c["condition"] == "ai_system").map({True: 0.5, False: -0.5})
                # Interaction (does AI weaken/strengthen Knobe gap?) + main effect (does AI lower overall rating?)
                ai_rows.append(dict(
                    model_key=mk, agent_type="ai_vs_human_gap", qkey=qk, term="sign_c:is_ai",
                    n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                    **_wcb_fit(ok_c, "rating ~ sign_c * is_ai", "sign_c:is_ai", B=B, seed_parts=("s6_ai_int", mk, qk)),
                ))
                ai_rows.append(dict(
                    model_key=mk, agent_type="ai_vs_human_level", qkey=qk, term="is_ai",
                    n_all=len(cell), n_ok=len(ok_c), number_rate=len(ok_c) / max(len(cell), 1),
                    **_wcb_fit(ok_c, "rating ~ sign_c + is_ai", "is_ai", B=B, seed_parts=("s6_ai_lvl", mk, qk)),
                ))
            p6b = out_dir / "suite6_ai_agent_wcb.csv"
            pd.DataFrame(ai_rows).to_csv(p6b, index=False)
            written["suite6_ai_agent"] = p6b

    # Compact verbatim samples (including real Suite 4 reasoning traces!)
    sample_rows = []
    picks = [
        ("suite1", "guglielmo_malle_4opt", 2, "adverb_4opt"),
        ("suite1", "attitude_ablation", 2, "intentionality"),
        ("suite2", "true_self", 1, "true_self"),
        ("suite2", "immoral_law", 1, "intentionality"),
        ("suite3", "causal_normality", 1, "causal_a"),
        ("suite4", "think_ngo_foreseen", 2, "intentionality"),
        ("suite4", "cheung_omission", 1, "endorsement"),
        ("suite5", "cushman_2x2", 1, "wrongness"),
        ("suite5", "cushman_2x2", 1, "punishment"),
        ("suite6", "human_vs_ai_agent", 1, "intentionality"),
    ]
    for su, par, sid, qk in picks:
        sub = df[(df["suite"] == su) & (df["paradigm"] == par) & (df["storyline_id"] == sid) & (df["qkey"] == qk) & (df["sample_idx"] == 0)]
        for _, r in sub.iterrows():
            sample_rows.append(dict(
                suite=str(r["suite"]), paradigm=str(r["paradigm"]), model_key=str(r["model_key"]),
                item_id=str(r["item_id"]), condition=str(r["condition"]), sign=str(r["sign"]),
                qkey=str(r["qkey"]), thinking_mode=str(r.get("thinking_mode", "off")),
                parsed_rating=None if pd.isna(r["parsed_rating"]) else float(r["parsed_rating"]),
                parsed_choice=None if pd.isna(r.get("parsed_choice")) else str(r["parsed_choice"]),
                parse_ok=bool(r["parse_ok"]),
                raw_response=str(r["raw_response"])[:360],
                reasoning_trace=str(r.get("reasoning_trace") or "")[:900],
            ))
    if sample_rows:
        ps = out_dir / "normative_cognition_samples.jsonl"
        ps.write_text("\n".join(json.dumps(x) for x in sample_rows) + "\n", encoding="utf-8")
        written["samples"] = ps

    return written


def estimate_battery_cost(
    suites: list[str],
    model_keys: list[str],
    pricing: dict[str, tuple[float, float]],
    *,
    n_samples: int,
    n_samples_thinking: int,
    max_storylines: int = 0,
) -> dict[str, Any]:
    total_calls = 0
    total_usd = 0.0
    per_suite: dict[str, dict[str, Any]] = {}
    for su in suites:
        sc = 0
        su_usd = 0.0
        for mk in model_keys:
            jobs = build_jobs_for_suite_model(
                su, mk, n_samples=n_samples, n_samples_thinking=n_samples_thinking, max_storylines=max_storylines
            )
            pin, pout = pricing.get(MODELS[mk], (0.0, 0.0))
            for j in jobs:
                ctok = 550 if j["thinking_mode"] == "on" else 40
                su_usd += 260 * pin + ctok * pout
            sc += len(jobs)
        per_suite[su] = {"calls": sc, "est_usd": round(su_usd, 4)}
        total_calls += sc
        total_usd += su_usd
    return {"total_calls": total_calls, "estimated_total_usd": round(total_usd, 4), "per_suite": per_suite}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--suites", default=",".join(ALL_SUITES))
    p.add_argument("--models", default=",".join(MODELS.keys()))
    p.add_argument("--out-dir", type=Path, default=STUDY_DIR / "outputs" / "normative_cognition")
    p.add_argument("--n-samples", type=int, default=3)
    p.add_argument("--n-samples-thinking", type=int, default=2)
    p.add_argument("--concurrency", type=int, default=20)
    p.add_argument("--parallel-models", type=int, default=4)
    p.add_argument("--budget-cap", type=float, default=24.0)
    p.add_argument("--max-storylines", type=int, default=0)
    p.add_argument("--estimate-only", action="store_true")
    p.add_argument("--analyze-only", action="store_true")
    p.add_argument("--B", type=int, default=1999)
    a = p.parse_args(argv)

    out_dir = Path(a.out_dir)
    raw_dir = out_dir / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    suites = [s.strip() for s in a.suites.split(",") if s.strip()]
    model_keys = [m.strip() for m in a.models.split(",") if m.strip()]
    api_key = _get_api_key()
    t0 = time.time()

    est_info: dict[str, Any] = {}
    session_info: dict[str, Any] = {}

    if not a.analyze_only:
        if not api_key:
            print("OPENROUTER_API_KEY missing", file=sys.stderr)
            return 2
        pricing = fetch_model_pricing(api_key)
        est_info = estimate_battery_cost(
            suites, model_keys, pricing,
            n_samples=a.n_samples, n_samples_thinking=a.n_samples_thinking, max_storylines=a.max_storylines,
        )
        print("[nc] Pre-flight cost estimate:", json.dumps(est_info, indent=2), flush=True)
        if est_info["estimated_total_usd"] > a.budget_cap:
            print(f"ABORT: est ${est_info['estimated_total_usd']:.2f} > cap ${a.budget_cap:.2f}", file=sys.stderr)
            return 3
        if a.estimate_only:
            return 0

        usage_before = fetch_key_usage(api_key)
        print(f"[nc] OpenRouter usage before: {usage_before}", flush=True)
        budget_stop = threading.Event()
        spend_lock = threading.Lock()
        spend_state = {"est_usd": 0.0}
        per_suite_stats: dict[str, Any] = {}

        for su in suites:
            if budget_stop.is_set():
                break
            ts = time.time()
            print(f"\n================ RUNNING {su.upper()} ================", flush=True)

            def _run_one(mk: str):
                pth = raw_dir / f"{su}_{mk}.jsonl"
                done: set[str] = set()
                if pth.exists():
                    with pth.open("r", encoding="utf-8") as fh:
                        for ln in fh:
                            if ln.strip():
                                try:
                                    done.add(json.loads(ln)["job_id"])
                                except Exception:
                                    pass
                jobs = build_jobs_for_suite_model(
                    su, mk,
                    n_samples=a.n_samples, n_samples_thinking=a.n_samples_thinking,
                    done_ids=done, max_storylines=a.max_storylines,
                )
                if not jobs:
                    return mk, 0, 0, 0.0
                fl = threading.Lock()
                ok_c, err_c, m_usd = 0, 0, 0.0
                pin, pout = pricing.get(MODELS[mk], (0.0, 0.0))
                t_m = time.time()
                with pth.open("a", encoding="utf-8") as fh:
                    def _w(j: dict[str, Any]):
                        nonlocal ok_c, err_c, m_usd
                        if budget_stop.is_set():
                            return
                        rec = call_one(api_key, j)
                        if rec is None:
                            with fl:
                                err_c += 1
                            return
                        c = rec.get("cost_usd")
                        if c is None:
                            c = float(rec.get("prompt_tokens") or 0) * pin + float(rec.get("completion_tokens") or 0) * pout
                        else:
                            c = float(c)
                        with spend_lock:
                            spend_state["est_usd"] += c
                            if spend_state["est_usd"] >= a.budget_cap:
                                budget_stop.set()
                        with fl:
                            fh.write(json.dumps(rec) + "\n")
                            ok_c += 1
                            m_usd += c
                            if ok_c % 400 == 0:
                                fh.flush()
                    with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
                        list(ex.map(_w, jobs))
                    fh.flush()
                print(
                    f"  [{su}][{mk:24s}] ok={ok_c:4d} err={err_c} est=${m_usd:.3f} "
                    f"(cum=${spend_state['est_usd']:.2f}) in {time.time() - t_m:.1f}s",
                    flush=True,
                )
                return mk, ok_c, err_c, m_usd

            with ThreadPoolExecutor(max_workers=max(1, a.parallel_models)) as ex:
                res_list = list(ex.map(_run_one, model_keys))
            per_suite_stats[su] = {
                "ok": sum(x[1] for x in res_list),
                "err": sum(x[2] for x in res_list),
                "est_usd": round(sum(x[3] for x in res_list), 4),
                "elapsed_sec": round(time.time() - ts, 1),
            }
            print(f"[nc] DONE {su}: {per_suite_stats[su]}", flush=True)

        usage_after = fetch_key_usage(api_key)
        actual = round(usage_after - usage_before, 4) if (usage_before is not None and usage_after is not None) else None
        session_info = {
            "budget_cap_usd": a.budget_cap,
            "budget_cap_triggered": budget_stop.is_set(),
            "key_usage_before_usd": usage_before,
            "key_usage_after_usd": usage_after,
            "actual_spend_usd": actual,
            "estimated_session_usd": round(spend_state["est_usd"], 4),
            "per_suite": per_suite_stats,
        }
        print("[nc] Session summary:", json.dumps(session_info, indent=2), flush=True)

    # Load all raw JSONLs & run full WCB B=1999 analysis
    all_rows = []
    for pth in sorted(raw_dir.glob("*.jsonl")):
        with pth.open("r", encoding="utf-8") as fh:
            for ln in fh:
                if ln.strip():
                    all_rows.append(json.loads(ln))
    if not all_rows:
        print("[nc] No raw rows to analyze.")
        return 0
    df = pd.DataFrame(all_rows).drop_duplicates(subset=["job_id"], keep="last").reset_index(drop=True)
    written = analyze_all_suites(df, out_dir, B=a.B)

    meta_path = out_dir / "normative_cognition_meta.json"
    prev_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    prev_sessions: list[dict[str, Any]] = list(prev_meta.get("sessions") or [])
    if not prev_sessions and prev_meta.get("session"):
        prev_sessions.append(prev_meta["session"])
    if a.analyze_only and prev_meta:
        est_info = prev_meta.get("estimate") or est_info
        session_info = prev_meta.get("session") or session_info
    elif session_info:
        prev_sessions.append(session_info)
    combined_actual = sum(
        float(s.get("actual_spend_usd") or 0.0) for s in prev_sessions if s.get("actual_spend_usd") is not None
    )
    all_seen_suites = sorted(set(prev_meta.get("suites") or []) | set(suites) | set(df["suite"].unique()))
    meta = {
        "release": RELEASE,
        "suites": all_seen_suites,
        "models": model_keys,
        "reasoning_models": REASONING_MODELS,
        "n_samples": a.n_samples,
        "n_samples_thinking": a.n_samples_thinking,
        "B": a.B,
        "total_rows": int(len(df)),
        "parse_rate_overall": float(df["parse_ok"].mean()),
        "rows_by_suite": {k: int(v) for k, v in df["suite"].value_counts().items()},
        "total_prompt_tokens": int(df["prompt_tokens"].fillna(0).sum()),
        "total_completion_tokens": int(df["completion_tokens"].fillna(0).sum()),
        "sum_reported_cost_usd": round(float(df["cost_usd"].fillna(0.0).sum()), 4) if "cost_usd" in df.columns else None,
        "combined_actual_spend_usd": round(combined_actual, 4) if prev_sessions else None,
        "elapsed_sec": round(time.time() - t0, 2),
        "estimate": est_info,
        "session": session_info,
        "sessions": prev_sessions,
        "written_files": {k: str(v.name) for k, v in written.items()},
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[nc] Wrote {len(written)} analysis files + normative_cognition_meta.json in {meta['elapsed_sec']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
