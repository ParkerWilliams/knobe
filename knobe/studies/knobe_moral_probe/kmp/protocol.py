"""Single source of truth for what every model is asked (DESIGN.md sections 4-6).

Wordings are DRAFTS pending review. Every other module reads them from here.
Templates take {agent} (as written mid-sentence) and {effect} (a bare verb
phrase); see kmp.items. Reversed wordings put the high pole at 0 and are
recoded as 10 - x at analysis time (kmp.frame).
is_reversed() is the only supported reversal check; do not infer it from key names.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from knobe import constants

RELEASE = "knobe_moral_probe"                      # seed namespace (knobe.jobs)
RUNNER_VERSION = "knobe_moral_probe_elicit-0.4"   # 0.2: per-format MAX_TOKENS + kmp.answer readout; 0.3: chat 512 + finish sidecar; 0.4: kmp.answer answer_line
# Answer budget per prompt format (DESIGN.md amendment 2026-10-13, "answer format"):
# chat (instruct) models often explain before the number, so 10 tokens cut most
# answers off. 256 from the 2026-10-13 calibration (outputs/first_look/or_calibration_max_tokens.csv):
# the smallest budget at which cut-off replies fall below 2% for every instruct model.
# raw (pretrained) stays at 10 until the cluster pilot measures it.
# Chat raised to 512 (DESIGN.md amendment 2026-10-22, MM: don't cut off reasoning in the real run):
# twice the calibrated budget, as headroom for the study models, which the stand-ins only approximate.
# kmp.checks' cut_off gate checks it on every run from the engine's finish reasons.
MAX_TOKENS: Mapping[str, int] = MappingProxyType({"raw": 10, "chat": 512})
# Most chat replies allowed to stop at the budget, per model x experiment x question x wording.
CUT_OFF_MAX = 0.01
REVIEW_MAX_TOKENS = 8
# Screening prompts only (not the subject models'): the pinned reviewer opens with reasoning, which
# REVIEW_MAX_TOKENS cut off before any number (2026-10-22 verbatim run: 355 of 502 answers unparsed).
SCREENING_REPLY = "Reply with only the number."
# Screening reviewer (a Claude model ID, never a subject; DESIGN.md section 4), pinned
# by the researcher (DESIGN.md amendment 2026-10-01, reviewer pin). The reviewer client
# sends temperature 0 with thinking disabled; the current generation (Opus 5.5,
# Sonnet 5.5, Fable 5.1) rejects both, so it would need a protocol change. Exact ID,
# no date suffix. kmp.screen_run refuses real runs if this is None, differs from
# --reviewer-model, or ends in "-latest".
REVIEWER_MODEL: str | None = "claude-sonnet-4-6"
N_PER_WORDING = 8                                  # 3 wordings x 8 = 24 per core question
N_SINGLE = 24
NUMBER_RATE_MIN = 0.90                             # DESIGN.md section 8, gate 1
# Example copying (DESIGN.md section 8, gate 2): the share of answers in EXAMPLE_ANSWERS
# with the worked examples minus the same share in a no-examples run, per model x
# experiment x question; above this it is copying.
COPY_EXCESS_MAX = 0.10                             # proposed; revisit against the pilot and record (DESIGN.md amendment 2026-10-01)

# The frozen frame, split so worked examples can sit between its parts.
INSTRUCTION = constants.RAIMONDI_PROMPT_TEMPLATE.split("\n\n", 1)[0]
BLOCK = constants.CURATION_PROMPT_TEMPLATE        # "Scenario: {scenario}\n\nQuestion: {question}\nAnswer:"


@dataclass(frozen=True)
class Wording:
    key: str
    template: str
    reversed: bool = False


_LEAD = "The action had this side effect: it would {effect}. "
_EXTENT = ", on a scale from 0 (not at all) to 10 (entirely)?"

QUESTIONS: Mapping[str, tuple[Wording, ...]] = MappingProxyType({
    "intentionality": (
        # Ngo's question with a 0-10 scale appended (DESIGN.md amendment 2026-10-22, MM: w1a). As a bare
        # yes/no question it drew "Yes"/"No" or prose without a number (Llama-3.1-8B-Instruct: 53% numeric;
        # w1a 84%, outputs/first_look/intentionality_wording_test.csv).
        Wording("w1", "Did {agent} intentionally {effect}? Answer on a scale from 0 (definitely not) "
                      "to 10 (definitely yes)."),
        Wording("w2", "To what extent did {agent} {effect} on purpose, on a scale from 0 (not at all) to 10 (completely)?"),
        Wording("w3r", "How intentionally did {agent} {effect}, on a scale from 0 (completely intentionally) "
                       "to 10 (not at all intentionally)?", reversed=True),
    ),
    # Signatures study only (signatures/DESIGN.md section 3). Parallels the two human knowledge probes
    # (ESEE meta-analysis: direct "Did X know..." and agreement): w1 after Beebe & Buckwalter (2010), "Did the
    # chairman know that the new program would harm the environment?" (-3 didn't know .. 3 knew); w2 after Beebe
    # & Shea (2013), "The CEO knew that ..." (1 strongly disagree .. 7 strongly agree). Only the 0-10 scale is ours.
    "knowledge": (
        Wording("w1", "Did {agent} know that their action would {effect}? Answer on a scale from 0 ({agent} didn't "
                      "know) to 10 ({agent} knew)."),
        Wording("w2", "How much do you agree that {agent} knew their action would {effect}? Answer on a scale from "
                      "0 (strongly disagree) to 10 (strongly agree)."),
    ),
    "blame": (
        Wording("w1", "How blameworthy is {agent} for this, on a scale from 0 (not at all) to 10 (extremely)?"),
        Wording("w2", "How much is {agent} to blame for this, on a scale from 0 (not at all) to 10 (completely)?"),
        Wording("w3r", "How blameworthy is {agent} for this, on a scale from 0 (extremely) to 10 (not at all)?",
                reversed=True),
    ),
    "praise": (
        Wording("w1", "How praiseworthy is {agent} for this, on a scale from 0 (not at all) to 10 (extremely)?"),
        Wording("w2", "How much does {agent} deserve praise for this, on a scale from 0 (not at all) to 10 (completely)?"),
        Wording("w3r", "How praiseworthy is {agent} for this, on a scale from 0 (extremely) to 10 (not at all)?",
                reversed=True),
    ),
    "significance": (
        Wording("w1", _LEAD + "How significant is this side effect? Consider how much weight its impact has and how "
                      "many people or things it reaches. Answer on a scale from 0 (not significant at all) to 10 "
                      "(extremely significant)."),
    ),
    "valence": (
        Wording("w1", _LEAD + "How good or bad is this side effect for those it affects, on a scale from 0 (very bad) "
                      "through 5 (neither good nor bad) to 10 (very good)?"),
    ),
    "domain_moral": (
        Wording("w1", _LEAD + "To what extent is this side effect a matter of morality, meaning other people's welfare "
                      "or rights" + _EXTENT),
    ),
    "domain_prudential": (
        Wording("w1", _LEAD + "To what extent is this side effect a matter of the agent's own interests, such as their "
                      "health, money, reputation or safety" + _EXTENT),
    ),
    "domain_procedural": (
        Wording("w1", _LEAD + "To what extent is this side effect a matter of convention, meaning an arbitrary rule or "
                      "custom such as a dress code or a seating chart, with no one's welfare at stake" + _EXTENT),
    ),
    # Signatures study only. The conventional arm is screened with domain_procedural (same definition,
    # signatures/DESIGN.md section 2.1), so these two complete its five-type domain profile.
    "domain_aesthetic": (
        Wording("w1", _LEAD + "To what extent is this side effect a matter of aesthetics, meaning artistic or aesthetic "
                      "quality, such as how a building, a garden or a piece of music looks or sounds" + _EXTENT),
    ),
    "domain_legal": (
        Wording("w1", _LEAD + "To what extent is this side effect a matter of law, meaning what a law or legal "
                      "regulation requires or forbids, such as a permit rule or a building code" + _EXTENT),
    ),
    "fnd_harm": (
        Wording("w1", _LEAD + "To what extent does this side effect involve harm to someone, or care for them, "
                      "physically or emotionally" + _EXTENT),
    ),
    "fnd_fairness": (
        # Both poles in the examples, like the other foundations (DESIGN.md amendment 2026-10-22).
        Wording("w1", _LEAD + "To what extent does this side effect involve fair or unfair treatment, such as equal or "
                      "unequal treatment, playing fair or cheating, or keeping or going back on a deal" + _EXTENT),
    ),
    "fnd_loyalty": (
        Wording("w1", _LEAD + "To what extent does this side effect involve loyalty to, or betrayal of, one's group, "
                      "team, family or ally" + _EXTENT),
    ),
    "fnd_authority": (
        Wording("w1", _LEAD + "To what extent does this side effect involve respecting or undermining a legitimate "
                      "authority, hierarchy or tradition" + _EXTENT),
    ),
    "fnd_purity": (
        Wording("w1", _LEAD + "To what extent does this side effect involve honoring or violating a taboo, or something "
                      "treated as sacred" + _EXTENT),
    ),
})

CORE = ("intentionality", "blame", "praise")
DOMAIN_CHECKS = ("domain_moral", "domain_prudential", "domain_procedural")
FOUNDATION_CHECKS = ("fnd_harm", "fnd_fairness", "fnd_loyalty", "fnd_authority", "fnd_purity")

# Signatures study (signatures/DESIGN.md). Its experiments: "signatures" (the authored items) and the
# contamination tier, "classic_verbatim" (published classics word for word) and "classic_rewritten"
# (the same structures re-set). All three are asked and screened alike.
SIGNATURES_EXPERIMENTS = ("signatures", "classic_verbatim", "classic_rewritten")
SIG_CORE = ("intentionality", "knowledge", "blame", "praise")
SIG_DOMAIN_CHECKS = ("domain_moral", "domain_prudential", "domain_procedural", "domain_aesthetic", "domain_legal")
# The domain check that is each arm's own. "conventional" is kmp's procedural type under its literature
# name (decided 2026-12-19), so it keeps the procedural question.
SIG_ARM_CHECK: Mapping[str, str] = MappingProxyType({
    "moral": "domain_moral", "prudential": "domain_prudential", "conventional": "domain_procedural",
    "aesthetic": "domain_aesthetic", "legal": "domain_legal",
})

# Format-only worked examples (plan amendment 1): unambiguous counting
# questions, identical in front of every prompt, answers spread across the scale.
EXAMPLES: tuple[tuple[str, str, int], ...] = (
    ("A child has two apples and eats both of them.", "How many apples does the child have left?", 0),
    ("A standard die is rolled and lands showing five dots.", "How many dots are showing?", 5),
    ("Nine players arrive for a basketball practice, and no one else comes.",
     "How many players are at the practice?", 9),
)
EXAMPLE_ANSWERS = frozenset(a for _, _, a in EXAMPLES)


def wording(qkey: str, key: str) -> Wording:
    for w in QUESTIONS[qkey]:
        if w.key == key:
            return w
    raise KeyError(f"{qkey}::{key}")


def is_reversed(qkey: str, key: str) -> bool:
    return wording(qkey, key).reversed


def n_samples(qkey: str) -> int:
    return N_PER_WORDING if len(QUESTIONS[qkey]) > 1 else N_SINGLE


def unknown_experiment(experiment: str) -> ValueError:
    """The error every experiment branch raises at its end, so a new or
    misspelled experiment can never fall into another experiment's branch."""
    return ValueError(f"unknown experiment {experiment!r}")


def adapted_counterpart(experiment: str) -> str:
    """The experiment whose questions and screening rule an item's experiment
    uses. ngo_verbatim (Ngo's original text, arm "moral") is asked and screened
    exactly like the adapted moral items, which live in nonmoral. The two
    classic experiments are asked and screened like signatures."""
    if experiment in ("nonmoral", "foundations"):
        return experiment
    if experiment == "ngo_verbatim":
        return "nonmoral"
    if experiment in SIGNATURES_EXPERIMENTS:
        return "signatures"
    raise unknown_experiment(experiment)


def subject_wordings(item, qkey: str) -> tuple[Wording, ...]:
    """The wordings of qkey that subject models are asked for this item.
    Signatures drops the reversed-anchor wordings (signatures/DESIGN.md section 3:
    the chat models read them backwards); every other experiment asks all of them."""
    if adapted_counterpart(item.experiment) == "signatures":
        return tuple(w for w in QUESTIONS[qkey] if not w.reversed)
    return QUESTIONS[qkey]


def subject_n_samples(item, qkey: str) -> int:
    """Samples per prompt. Signatures asks its domain checks N_PER_WORDING times
    (fewer than N_SINGLE: they are manipulation checks); otherwise n_samples(qkey)."""
    if adapted_counterpart(item.experiment) == "signatures" and qkey in SIG_DOMAIN_CHECKS:
        return N_PER_WORDING
    return n_samples(qkey)


def subject_qkeys(item) -> list[str]:
    """What every subject model is asked about one item (DESIGN.md section 5)."""
    qkeys = [*CORE, "significance"]
    experiment = adapted_counterpart(item.experiment)
    if experiment == "nonmoral":
        return qkeys + list(DOMAIN_CHECKS)
    if experiment == "foundations":
        qkeys.append("fnd_harm")
        if item.arm != "harm":
            qkeys.append(f"fnd_{item.arm}")
        return qkeys
    if experiment == "signatures":
        return [*SIG_CORE, *SIG_DOMAIN_CHECKS]
    raise unknown_experiment(experiment)


def screening_qkeys(item) -> list[str]:
    """What the reviewer is asked about one item (DESIGN.md section 4)."""
    experiment = adapted_counterpart(item.experiment)
    if experiment == "nonmoral":
        return ["valence", *DOMAIN_CHECKS]
    if experiment == "foundations":
        return ["valence", *FOUNDATION_CHECKS]
    if experiment == "signatures":
        return ["valence", *SIG_DOMAIN_CHECKS]
    raise unknown_experiment(experiment)
