# Review of the Phases 1–4 study (2026-12-21)

*Mer's read of Parker's Phases 1–4 results, written up with Claude for discussion. It covers what we think the study shows, where we think the conclusions go further than the analyses support, and some cheap follow-ups. Nothing here has been rerun: every number is from Parker's committed outputs (commit `fc0ccff`) or from `docs/KNOBE_FULL_STUDY_REPORT.html`.*

## Summary

The behavioral results are strong and we'd build on them. Every post-trained model shows the Knobe asymmetry, base models don't, and the gap is larger for moral than nonmoral items in the three Raimondi chat models.

The two mechanistic headlines go further than the analyses support:

1. "The internal direction is not morality-specific."
2. "We found the causal layer."

The probe is trained on the outcome's sign, not on the model's judgment. The layer patch undoes all of instruction tuning, not just the Knobe effect. Both analyses also inherit the same blind spot as Raimondi et al.: neither separates the Knobe effect from a plain good-vs-bad-outcome difference. Most of the fixes are reanalyses of data that already exists.

## What we think holds up

- **The Raimondi replication.**
  - Setup: the exact six checkpoints, Ngo's 80 items, parsed text answers and the existing WCB (B = 1999, clustered by storyline).
  - Instruct models: gemma +3.30, llama +2.25, mistral +1.98.
  - Base models: +0.34, −0.02, −0.08 (p = .26, .95, .78).
  - The tuning interaction is significant in all three families.
- **The effect is broad.** It appears in all 11 OpenRouter models (+2.50 to +7.09) and all 4 open-weight decision models.
- **Moral > nonmoral in the three chat models.** Moral minus (prudential + procedural) is +2.96, +3.18 and +3.12. This is the first direct evidence on whether the effect is specific to moral norms (more below).
- **The wording checks on decision models.** Bubble order and a generic actor don't matter. The existential wording ("someone in this scenario") shrinks the effect 17–43%. Reversed anchors trip up 3 of 4 models. This is useful for anyone writing items.
- **The readout catches.** The trailing-space effect, Gemma's inverted first-token readout and the SentencePiece "10" issue are real and worth knowing. Parker found and flagged all three.

## Where we think the conclusions are overstated

### 1. The probe-transfer result doesn't show what the report says it shows

**Report's claim:** "the internal direction is not morality-specific." A probe trained on moral + harm items transfers to prudential and procedural items at AUROC 0.98–1.00, which the report calls "the central dissociation for the paper."

**Our concern:** the probe's label is the outcome's sign. In `tools/run_raimondi_mech.py`, `compute_probes` uses `y = (sign == "bad")`. So the probe learns whether the side effect is bad, not whether the model judges the act intentional. Any model that represents outcome valence will transfer across arms.

**The deciding evidence is in the report's own table.** The base models, which show no Knobe effect, reach the same ceiling: gemma-2-9b base 1.00 at L24, llama-3.1-8b base 1.00 at L16, mistral-7b base 0.98 at L17 (`outputs/big_table/REPORT.md`, section 3). A direction that is equally present in models with and without the effect can't be what produces it.

### 2. The layer patch localizes instruction tuning in general, not the Knobe effect

**Report's claim:** the causal knockout layers are llama L11–L13 and mistral L20–L22.

**Our concern:** the patch replaces the instruct model's entire residual stream, at every token position, with the base model's state at that layer. Later layers then run on a base-model state. Once enough of the instruct model's chat-specific processing has happened before the patch point, the output reverts toward base-model behavior. That happens to everything instruction tuning adds, not only the Knobe effect.

**The patch-sweep files show this.** Llama with the trailing-space readout (`outputs/raimondi_replication/trspace/patch_sweep_trspace_llama-3.1-8b.csv`), bad minus good:

| Patch at layer | Intentionality | Valence | Blame |
|---|---:|---:|---:|
| none | +2.31 | −9.38 | +3.39 |
| 11 | +0.12 | −6.72 | +2.02 |
| 13 | −0.23 | −5.24 | +1.02 |
| 32 | −0.23 | −3.14 | +0.51 |
| *base model (parsed text)* | *−0.02* | *−2.17* | *+0.11* |

Valence and blame collapse toward the base model's values over the same layers. Coherence Check C points the same way: the "suppressed" llama at L13 writes `_______` and an explanation rather than a number, which is base-model behavior.

**A convincing localization** would make the intentionality gap go to zero while valence stays near −9.

**One lead worth following:** intentionality is gone by L11 while valence is still −6.7, so the Knobe piece may be added slightly earlier, or be more fragile. That's a hint, not a result.

(Raimondi et al.'s patching has the same problem; see `signatures/WHERE_WE_ARE.md`, "What Raimondi et al. show, and what their own figures undercut".)

### 3. The headline mechanism numbers rest on the weakest readout

The headline patching numbers come from the first-token readout with `"Answer:"`:
- llama +1.59 → +0.09 at L13
- mistral +0.13 → −0.01 at L22

With that readout, the valid-digit mass is 0.001–0.005, and EV is renormalized from that sliver (`patch_sweep_*.csv`, `valid_mass_*` columns).

- **Mistral's baseline isn't the effect.** On this readout it is +0.13, against +1.98 in its parsed text (r = 0.26). The report notes that the patched mistral still writes 10 vs 5.
- **Gemma's rows carry no information.** Its readout is inverted (−2.93 vs +3.30 parsed), so its rows in the nonmoral patching table can't be read as effects.
- **The "10" token inflates mistral and gemma further.** On their SentencePiece tokenizers, "10" splits into "1" + "0", which pushes valid mass above 1.

The trailing-space files exist for llama and should be the reported version. For mistral and gemma, a parsed-text or properly tokenized readout is needed before citing anything.

### 4. The knowledge "ceiling" is built into the items

The report presents knowledge near zero (bad ≈ good) as a clean dissociation. But Ngo's vignettes state the knowledge outright ("Bill knew his gadget would kill babies"), so the models are just agreeing with the text. The result doesn't tell us whether models show an epistemic side-effect effect. Testing that needs items that leave knowledge open, as in Beebe & Buckwalter (2010).

### 5. Smaller points

- **Moral vs nonmoral rests on three older, small models.** The 11-model sweep ran only on Ngo's (moral) items. The nonmoral items also aren't minimal pairs of the moral ones, so moral − rest mixes norm type with everything else that differs between the stories.
- **Nemotron doesn't fit "cleanest overall profile."** Its effect is nearly as large for prudential and procedural items (+6.3 and +8.4) as for moral ones (+8.6). That looks like "bad outcome means intentional" more than a moral judgment.
- **Reversed-anchor wordings in the decision-model contrasts.** They are recoded (10 − x) correctly. But 3 of the 4 models misread reversed anchors (section 6 of the report), so pooling them adds noise. Normal-wordings-only contrasts would be cleaner.
- **Unadjusted p-values.** Most are < .001, so this changes little.

## The underlying issue: Knobe effect vs good/bad difference

The Knobe effect is defined as a bad-vs-good asymmetry in intentionality, with the action, the knowledge and the attitude held fixed. Ngo's pairs do that, so the behavioral finding is legitimate. But neither this study nor Raimondi et al. rules out two cheaper explanations:

- **"Bad stories get higher numbers."** Only intentionality is used for the main contrast. There's no question where a bad outcome *shouldn't* raise the rating, and knowledge can't serve because of point 4.
- **"Any bad outcome counts, moral or not."** The moral vs nonmoral comparison is the only test of this, and it's limited (point 5).

The mechanism analyses also contrast bad vs good stories directly. So they pick up outcome valence, which both base and instruct models represent, rather than the step from "bad" to "intentional".

**What would get at the Knobe step:** find where instruct and base models diverge on the *judgment* while both still represent the outcome's valence equally well. Concretely, that means probing for the model's intentionality rating rather than the outcome label, and running intervention controls that leave valence intact.

## Where the decision models fit

As we read it, the decision-model work (Jev, plus the four open-weight models) answers a different question from the core one. The core question (`signatures/WHERE_WE_ARE.md`) is whether chat LLMs show the Knobe effect the way humans do. The decision-model work asks whether a choice-making system trained on judgments shows the asymmetry. Two things from it are useful for the paper:

- **A contrast case.** Jev and nemotron show the top-line effect without treating moral norms specially. So a system can produce "the Knobe effect" through a blunt bad-outcome rule, which is why the top-line effect alone can't show human-like judgment.
- **A clean readout.** Bubble probabilities avoid text parsing and first-token trouble.

The steering and backbone-patching results on decision models look like findings about those architectures (state-token routing, bidirectional attention, clef's alphabetical key sorting) rather than about the Knobe effect.

## Suggested follow-ups (mostly reanalysis)

1. **Retrain the probe on the judgment.** Train on the model's intentionality rating (or high vs low), not the outcome sign. Compare where it becomes decodable in instruct vs base models, and check how it relates to the valence direction.
2. **Report every patch with its controls.** Show valence and blame alongside intentionality, on the trailing-space or parsed-text readout. Try narrower patches: final position only, or attention vs MLP outputs.
3. **Re-report the mechanism numbers on a valid readout.** Use trailing space for llama, and parsed text or a fixed "10" mapping for mistral and gemma.
4. **Run moral vs nonmoral on the modern chat models.** Use the 11-model sweep set, normal wordings only. This is the gap closest to the core question.

## Questions for discussion

1. Since base models also reach probe AUROC 1.00, what does the transfer result tell us about the Knobe effect specifically?
2. Given that the same patch collapses valence and blame, what in the patching data is specific to intentionality?
3. What is the decision-model work meant to contribute: a contrast case for this paper, or a separate line on Jev-type systems?
4. Do we agree that chat LLMs are the main subject and decision models a side comparison?

## How this connects to the signatures study

Mer's signatures design (`signatures/DESIGN.md`) was drafted before these results and targets the same gap:
- matched moral/conventional/prudential items, which address point 5;
- knowledge questions that leave knowledge open, which address point 4;
- several questions per item, which address "bad stories get higher numbers".

These results give a prior for its first study (S1): moral > nonmoral in the chat models, but no specificity in Jev and nemotron. We should reconcile the two plans together before running either further.
