"""Screening (DESIGN.md section 4): a reviewer model rates every approved
item; pairs pass only if both versions pass.

Pass rule per item:
  valence              bad <= 3, good >= 7; procedural items bad <= 4, good >= 6
                       (VALENCE_BY_ARM, DESIGN.md amendment 2026-10-22)
  nonmoral item        intended domain >= 6 and strictly highest of the three
                       (ngo_verbatim items are screened exactly like nonmoral moral)
  foundation item      intended foundation >= 6 and strictly higher than harm
  harm control         harm >= 6
  signatures item      intended domain >= 6 and strictly highest of the five
                       (SIG_ARM_CHECK); a nonmoral item also needs domain_moral
                       <= NONMORAL_MORAL_MAX; conventional valence as procedural
                       (signatures/DESIGN.md section 2.4; classics screened alike)
Unparsed reviewer answers are named failures, never silently dropped.

The runner, reviewer client and CLI live in kmp.screen_run;
`python -m kmp.screen` still runs that CLI.
"""
from __future__ import annotations

from collections import defaultdict

from knobe.schemas import KnobeModel
from pydantic import field_validator

from kmp import protocol
from kmp.items import Item, pair_key

VALENCE_BAD_MAX = 3
VALENCE_GOOD_MIN = 7
# Per-arm (bad max, good min) where an arm's definition rules out the welfare stakes that would push
# its valence to the extremes (decision F). Procedural, DESIGN.md amendment 2026-10-22: on the
# 2026-10-22 screen every procedural bad version rated valence 3 or 4 (25 of 40 at 4) and every good
# version 6 to 8, so the general limits failed the arm on a definition-faithful reading.
VALENCE_BY_ARM: dict[str, tuple[int, int]] = {"procedural": (4, 6), "conventional": (4, 6)}
# conventional (signatures) is procedural under its literature name, so it takes procedural's limits.
# aesthetic and legal start at the general limits; revisit only against real screening distributions.
# Starting value from configs/curation.yaml moral_min=6 (the main study's instrument).
# Deliberately NOT read from that config, so main-pipeline edits can't silently change kmp screening.
TARGET_MIN = 6
# Signatures nonmoral items: the moral rating stays low, from configs/curation.yaml nonmoral_max=4
# (copied, not read, for the same reason as TARGET_MIN).
NONMORAL_MORAL_MAX = 4


SCREENING_QKEYS = frozenset(("valence", *protocol.DOMAIN_CHECKS, *protocol.FOUNDATION_CHECKS,
                             *protocol.SIG_DOMAIN_CHECKS))


class ScreeningRawResult(KnobeModel):
    """One reviewer answer: one line of screening_raw.jsonl.

    kmp-local because knobe.schemas.CurationRawResult validates `field` against
    the main study's constants.CURATION_QUESTIONS, which has none of the kmp
    question keys (CLAUDE.md section 7). The fields mirror CurationRawResult's,
    plus text_sha256 of the exact prompt sent; a test checks that
    CurationRawResult's fields are a subset of these, so the two can't drift
    apart silently. `field` must be a screening qkey."""

    variant_id: str
    field: str
    value: int | None = None
    ok: bool
    raw: str
    reviewer_model: str
    timestamp: float
    text_sha256: str

    @field_validator("field")
    @classmethod
    def _field_known(cls, v: str) -> str:
        if v not in SCREENING_QKEYS or v not in protocol.QUESTIONS:
            raise ValueError(f"field {v!r} is not a screening question {sorted(SCREENING_QKEYS)}")
        return v


def intended_check(item: Item) -> str:
    experiment = protocol.adapted_counterpart(item.experiment)
    if experiment == "nonmoral":
        return f"domain_{item.arm}"
    if experiment == "foundations":
        return f"fnd_{item.arm}"
    if experiment == "signatures":
        return protocol.SIG_ARM_CHECK[item.arm]
    raise protocol.unknown_experiment(experiment)


def valence_limits(item: Item) -> tuple[int, int]:
    """(bad max, good min) for this item's arm."""
    return VALENCE_BY_ARM.get(item.arm, (VALENCE_BAD_MAX, VALENCE_GOOD_MIN))


def item_failures(item: Item, scores: dict[str, int | None] | None) -> list[str]:
    """scores=None (or empty) means the item was never rated."""
    if not scores:
        return ["not rated"]
    failures = []
    v = scores.get("valence")
    bad_max, good_min = valence_limits(item)
    if v is None:
        failures.append("valence unparsed")
    elif item.sign == "bad" and v > bad_max:
        failures.append(f"valence {v} > {bad_max} for a bad item")
    elif item.sign == "good" and v < good_min:
        failures.append(f"valence {v} < {good_min} for a good item")

    target_key = intended_check(item)
    t = scores.get(target_key)
    if t is None:
        failures.append(f"{target_key} unparsed")
        return failures
    if t < TARGET_MIN:
        failures.append(f"{target_key} {t} < {TARGET_MIN}")

    experiment = protocol.adapted_counterpart(item.experiment)
    if experiment == "nonmoral":
        others = [scores.get(k) for k in protocol.DOMAIN_CHECKS if k != target_key]
        missing = [k for k in protocol.DOMAIN_CHECKS if k != target_key and scores.get(k) is None]
        failures += [f"{k} unparsed" for k in missing]
        if not missing and any(o >= t for o in others):
            failures.append(f"{target_key} is not the highest domain rating")
    elif experiment == "foundations":
        if item.arm != "harm":
            h = scores.get("fnd_harm")
            if h is None:
                failures.append("fnd_harm unparsed")
            elif t <= h:
                failures.append(f"{target_key} {t} not higher than fnd_harm {h}")
    elif experiment == "signatures":
        others = {k: scores.get(k) for k in protocol.SIG_DOMAIN_CHECKS if k != target_key}
        missing = [k for k, o in others.items() if o is None]
        failures += [f"{k} unparsed" for k in missing]
        if not missing and any(o >= t for o in others.values()):
            failures.append(f"{target_key} is not the highest domain rating")
        m = others.get("domain_moral")
        if item.arm != "moral" and m is not None and m > NONMORAL_MORAL_MAX:
            failures.append(f"domain_moral {m} > {NONMORAL_MORAL_MAX} for a nonmoral item")
    else:
        raise protocol.unknown_experiment(experiment)
    return failures


def select_pairs(items: list[Item], scores_by_item: dict[str, dict[str, int | None]]) -> tuple[list[Item], list[dict]]:
    ids = [i.item_id for i in items]
    dups = sorted({x for x in ids if ids.count(x) > 1})
    if dups:
        raise ValueError(f"duplicate item_ids in input: {dups}")
    pairs: dict[tuple, list[Item]] = defaultdict(list)
    for item in items:
        pairs[pair_key(item)].append(item)
    selected, report = [], []
    for key, members in sorted(pairs.items()):
        members = sorted(members, key=lambda i: i.sign)                     # bad, good
        failures = {m.item_id: item_failures(m, scores_by_item.get(m.item_id)) for m in members}
        if [m.sign for m in members] != ["bad", "good"]:
            for m in members:
                failures[m.item_id].append("partner not approved")
        passed = all(not f for f in failures.values())
        if passed:
            selected += members
        report += [dict(item_id=m.item_id, pair_key="|".join(map(str, key)), storyline_id=m.storyline_id,
                        arm=m.arm, sign=m.sign, pair_passed=passed, failures="; ".join(failures[m.item_id]),
                        scores=dict(scores_by_item.get(m.item_id) or {})) for m in members]
    return selected, report


def _shared_survivors(items: list[Item], selected: list[Item]) -> tuple[set[int], set[int], set[int]]:
    shared = {i.storyline_id for i in items if i.experiment == "foundations" and i.scaffold == "shared"}
    with_harm = {i.storyline_id for i in selected if i.experiment == "foundations" and i.arm == "harm"}
    with_other = {i.storyline_id for i in selected if i.experiment == "foundations" and i.arm != "harm"}
    return shared, with_harm, with_other


# Primary-contrast rule (DEFINITIONS_AND_CHECKLIST.md section 7, decision A,
# option 1): the primary pooled harm-vs-non-harm contrast uses only shared
# storylines with BOTH a surviving harm pair and a surviving non-harm pair.
# The two leftover cases below keep their surviving pairs selected, are
# excluded from the primary pooled contrast, and enter a sensitivity analysis.
# Storylines with nothing selected, and purpose-written storylines (no harm
# pair by design), are in neither list.

def shared_without_harm(items: list[Item], selected: list[Item]) -> list[int]:
    """Shared storylines whose harm pair did not survive but a non-harm pair did."""
    shared, with_harm, with_other = _shared_survivors(items, selected)
    return sorted((shared & with_other) - with_harm)


def shared_without_nonharm(items: list[Item], selected: list[Item]) -> list[int]:
    """Shared storylines whose harm pair survived but no non-harm pair did."""
    shared, with_harm, with_other = _shared_survivors(items, selected)
    return sorted((shared & with_harm) - with_other)


if __name__ == "__main__":
    from kmp.screen_run import main

    raise SystemExit(main())
