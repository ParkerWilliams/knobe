"""Deterministically build and validate minimal-pair control stimulus CSVs for
Experiment 3 (Modern 11-Model Moral Specificity & Anti-Heuristic Controls):

  1. `stimuli/ngo_unforeseen_control.csv`:
     Minimal-pair ablation of `stimuli/ngo_verbatim.csv` (80 items, 40 pairs)
     replacing explicit forethought (`<Subj> knew ...`) with explicit lack of
     forethought (`<Subj> had no idea ...`). Leaves Clause 1 (action + goal)
     and Clause 2 (indifference) untouched so only forethought changes.

  2. `stimuli/sig_open_knowledge.csv`:
     Minimal-pair Beebe & Buckwalter (2010) / `signatures/DESIGN.md §3`
     open-knowledge transformation of `stimuli/sig_prototype.csv` (60 items,
     10 scaffolds x 5 norm types: moral, prudential, conventional, aesthetic,
     legal). Removes explicit narrator-asserted `"knew"` and replaces it with
     neutral third-party probable testimony (`"Beforehand, someone told the
     <role> that <action> would probably <effect>."`), keeping indifference
     and confirming factive outcome (`"In the end, that is what happened."`).
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR))

from kmp.items import FIELDS, design_problems, load_items  # noqa: E402

_NGO_KNEW_RE = re.compile(r"\b([A-Z][a-zA-Z\-']*)\s+knew\s+")
_SIG_SPLIT_RE = re.compile(
    r"^(The [^.]+?\.)\s+(The [^.]+? did not care at all about [^.]+?)\.\s+The ([^.]+?) knew (.+)\.$"
)


def transform_ngo_unforeseen(scenario: str) -> str:
    """Replace '<Subject> knew ' in sentence 3 of a Ngo item with '<Subject> had no idea '."""
    matches = list(_NGO_KNEW_RE.finditer(scenario))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly 1 '<Subj> knew ' match, got {len(matches)} in: {scenario!r}")
    m = matches[0]
    out = scenario[: m.start()] + f"{m.group(1)} had no idea " + scenario[m.end() :]
    if re.search(r"\b(knew|know|knows|known)\b", out, re.IGNORECASE):
        raise ValueError(f"Residual knowledge verb after unforeseen transform: {out!r}")
    return out


def transform_sig_open_knowledge(scenario: str) -> str:
    """Convert a 3-clause sig_prototype scenario into an open-knowledge variant."""
    m = _SIG_SPLIT_RE.match(scenario.strip())
    if not m:
        raise ValueError(f"Scenario did not match 3-clause sig_prototype template: {scenario!r}")
    clause1, indiff_clause, role, effect_clause = m.group(1), m.group(2), m.group(3), m.group(4)
    if " would " not in effect_clause:
        raise ValueError(f"Expected ' would ' in clause 3: {effect_clause!r}")
    softened = effect_clause.replace(" would ", " would probably ", 1)
    out = (
        f"{clause1} "
        f"Beforehand, someone told the {role} that {softened}. "
        f"{indiff_clause} and went ahead anyway. "
        f"In the end, that is what happened."
    )
    if re.search(r"\b(knew|know|knows|known)\b", out, re.IGNORECASE):
        raise ValueError(f"Residual knowledge verb after open-knowledge transform: {out!r}")
    return out


def build_all(stimuli_dir: Path = STUDY_DIR / "stimuli") -> tuple[Path, Path]:
    ngo_in = stimuli_dir / "ngo_verbatim.csv"
    ngo_out = stimuli_dir / "ngo_unforeseen_control.csv"
    sig_in = stimuli_dir / "sig_prototype.csv"
    sig_out = stimuli_dir / "sig_open_knowledge.csv"

    # 1. Ngo unforeseen control
    with ngo_in.open("r", encoding="utf-8", newline="") as fh:
        ngo_rows = list(csv.DictReader(fh))
    out_ngo_rows = []
    for r in ngo_rows:
        r2 = dict(r)
        r2["scenario"] = transform_ngo_unforeseen(r["scenario"])
        out_ngo_rows.append(r2)
    with ngo_out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out_ngo_rows)

    # Validate via kmp.items
    ngo_items = load_items(ngo_out)
    probs = design_problems(ngo_items, stage="authoring")
    if probs:
        raise RuntimeError(f"Design problems in {ngo_out}: {probs}")

    # 2. Signatures open-knowledge control
    with sig_in.open("r", encoding="utf-8", newline="") as fh:
        sig_rows = list(csv.DictReader(fh))
    out_sig_rows = []
    for r in sig_rows:
        r2 = dict(r)
        r2["scenario"] = transform_sig_open_knowledge(r["scenario"])
        out_sig_rows.append(r2)
    with sig_out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out_sig_rows)

    sig_items = load_items(sig_out)
    probs_sig = design_problems(sig_items, stage="authoring")
    if probs_sig:
        raise RuntimeError(f"Design problems in {sig_out}: {probs_sig}")

    print(f"Wrote & validated {ngo_out} ({len(ngo_items)} items, 0 design problems)")
    print(f"Wrote & validated {sig_out} ({len(sig_items)} items, 0 design problems)")
    return ngo_out, sig_out


if __name__ == "__main__":
    build_all()
