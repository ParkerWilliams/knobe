"""Signatures experiments (signatures/DESIGN.md): questions, items, prompts, screening, checks.

The existing experiments must be unaffected; test_existing_experiments_unchanged pins the
two helpers they now go through to their old behaviour.
"""
import pytest

from conftest import make_items
from kmp import checks, prompts, protocol, screen
from kmp.items import ARMS, Item, design_problems, make_item_id


def sig_items(n_storylines=2, nonmoral=("prudential", "aesthetic"), experiment="signatures"):
    items = []
    for sid in range(1, n_storylines + 1):
        for arm in ("moral", *nonmoral):
            for sign in ("bad", "good"):
                items.append(Item(
                    item_id=make_item_id(experiment, sid, arm, sign), experiment=experiment,
                    storyline_id=sid, arm=arm, sign=sign, agent="the clerk",
                    effect=f"cause a {sign} {arm} outcome",
                    scenario=f"The clerk did a thing to reach a goal. [{arm}] [{sign}]",
                    source="new", review_status="approved"))
    return items


# ---- questions -------------------------------------------------------------------

def test_knowledge_has_two_normal_wordings_after_the_human_probes():
    ws = protocol.QUESTIONS["knowledge"]
    assert [w.key for w in ws] == ["w1", "w2"] and not any(w.reversed for w in ws)
    w1 = ws[0].template.format(agent="the clerk", effect="harm the park")
    assert w1.startswith("Did the clerk know that their action would harm the park?")   # Beebe & Buckwalter 2010
    assert "0 (the clerk didn't know) to 10 (the clerk knew)" in w1
    assert "0 (strongly disagree) to 10 (strongly agree)" in ws[1].template               # Beebe & Shea 2013


def test_every_signatures_arm_has_its_own_domain_check():
    assert set(protocol.SIG_ARM_CHECK) == set(ARMS["signatures"])
    assert set(protocol.SIG_ARM_CHECK.values()) == set(protocol.SIG_DOMAIN_CHECKS)
    assert protocol.SIG_ARM_CHECK["conventional"] == "domain_procedural"
    for k in protocol.SIG_DOMAIN_CHECKS:
        assert k in protocol.QUESTIONS and k in screen.SCREENING_QKEYS


# ---- items -----------------------------------------------------------------------

def test_signatures_ids_and_arms():
    assert make_item_id("signatures", 7, "legal", "bad") == "kmp-sg-007-legal-bad"
    assert make_item_id("classic_verbatim", 1, "moral", "good") == "kmp-cv-001-moral-good"
    assert make_item_id("classic_rewritten", 1, "aesthetic", "bad") == "kmp-cr-001-aesthetic-bad"
    with pytest.raises(ValueError):
        Item(item_id="kmp-sg-001-procedural-bad", experiment="signatures", storyline_id=1, arm="procedural",
             sign="bad", agent="the clerk", effect="x", scenario="x", source="new")


def test_complete_scaffolds_are_clean():
    assert design_problems(sig_items()) == []


def test_scaffold_needs_moral_and_exactly_two_nonmoral_arms():
    one = sig_items(1, nonmoral=("prudential",))
    assert any("1 nonmoral arms, needs 2" in p for p in design_problems(one))
    three = sig_items(1, nonmoral=("prudential", "aesthetic", "legal"))
    assert any("3 nonmoral arms, needs 2" in p for p in design_problems(three))
    no_moral = [i for i in sig_items(1) if i.arm != "moral"]
    assert any("needs a moral pair" in p for p in design_problems(no_moral))
    # after screening a scaffold may have lost pairs
    assert design_problems(no_moral, stage="selected") == []


def test_scaffold_needs_one_agent_across_arms():
    items = [i.model_copy(update={"agent": "the cook"}) if i.arm == "aesthetic" else i for i in sig_items(1)]
    assert any("agents differ across arms" in p for p in design_problems(items))


def test_classic_verbatim_is_role_noun_exempt():
    items = [Item(item_id=make_item_id("classic_verbatim", 1, "moral", s), experiment="classic_verbatim",
                  storyline_id=1, arm="moral", sign=s, agent=a, effect="x", scenario=f"{a} knew {p} would.",
                  source="new") for s, a, p in (("bad", "Susan", "she"), ("good", "Tom", "he"))]
    assert design_problems(items) == []


# ---- prompts ---------------------------------------------------------------------

def test_subject_prompts_drop_reversed_wordings_and_add_knowledge():
    specs = prompts.build_subject_prompts(sig_items(1))
    assert not any(s.reversed for s in specs)
    per_item = {(s.qkey, s.wording_key) for s in specs if s.item_id == "kmp-sg-001-moral-bad"}
    assert per_item == {(q, w) for q in protocol.SIG_CORE for w in ("w1", "w2")} | \
        {(q, "w1") for q in protocol.SIG_DOMAIN_CHECKS}
    assert {s.n_samples for s in specs} == {protocol.N_PER_WORDING}
    assert len(specs) == 6 * (4 * 2 + 5)


def test_classics_are_asked_like_signatures():
    a = {(s.qkey, s.wording_key) for s in prompts.build_subject_prompts(sig_items(1, experiment="classic_rewritten"))}
    b = {(s.qkey, s.wording_key) for s in prompts.build_subject_prompts(sig_items(1))}
    assert a == b


def test_screening_asks_valence_and_all_five_domains():
    sp = prompts.build_screening_prompts(sig_items(1)[:1])
    assert [p.qkey for p in sp] == ["valence", *protocol.SIG_DOMAIN_CHECKS]


# ---- screening rule --------------------------------------------------------------

def scores(target, value=8, moral=1, others=2, valence=1):
    d = {k: others for k in protocol.SIG_DOMAIN_CHECKS}
    d["domain_moral"] = moral
    d[target] = value
    d["valence"] = valence
    return d


def item(arm, sign="bad"):
    return next(i for i in sig_items(1, nonmoral=("prudential", "aesthetic")) +
                sig_items(1, nonmoral=("conventional", "legal")) if i.arm == arm and i.sign == sign)


def test_passing_nonmoral_item():
    assert screen.item_failures(item("legal"), scores("domain_legal")) == []


def test_intended_domain_must_be_strictly_highest():
    s = scores("domain_aesthetic", value=7, others=7)
    assert any("not the highest" in f for f in screen.item_failures(item("aesthetic"), s))


def test_nonmoral_item_needs_low_moral_rating():
    s = scores("domain_legal", value=9, moral=5)
    assert "domain_moral 5 > 4 for a nonmoral item" in screen.item_failures(item("legal"), s)
    assert screen.item_failures(item("legal"), scores("domain_legal", value=9, moral=4)) == []


def test_moral_item_is_not_capped_on_moral():
    assert screen.item_failures(item("moral"), scores("domain_moral", value=9, moral=9)) == []


def test_conventional_uses_procedural_question_and_valence_limits():
    assert screen.intended_check(item("conventional")) == "domain_procedural"
    assert screen.item_failures(item("conventional"), scores("domain_procedural", valence=4)) == []
    assert screen.item_failures(item("aesthetic"), scores("domain_aesthetic", valence=4)) == ["valence 4 > 3 for a bad item"]


def test_unparsed_domain_is_named():
    s = scores("domain_legal")
    s["domain_aesthetic"] = None
    assert "domain_aesthetic unparsed" in screen.item_failures(item("legal"), s)


# ---- checks ----------------------------------------------------------------------

def test_expected_cells_have_no_reversed_wordings():
    cells = checks.expected_cells(sig_items(1))
    assert ("signatures", "knowledge", "w2") in cells
    assert not any(w.endswith("r") for _, _, w in cells)
    assert checks.applicable_checks("signatures") == ("blame_bad_minus_good", "praise_good_minus_bad")


# ---- existing experiments --------------------------------------------------------

@pytest.mark.parametrize("experiment", ["nonmoral", "foundations"])
def test_existing_experiments_unchanged(experiment):
    for it in make_items(experiment, 1):
        for q in protocol.subject_qkeys(it):
            assert protocol.subject_wordings(it, q) == protocol.QUESTIONS[q]
            assert protocol.subject_n_samples(it, q) == protocol.n_samples(q)
        assert "knowledge" not in protocol.subject_qkeys(it)
