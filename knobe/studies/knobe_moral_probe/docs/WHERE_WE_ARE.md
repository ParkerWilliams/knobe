# Knobe effect in LLMs: where we are

As of 2026-12-19 · Mer McFadden (drafted with Claude)

This doc pulls the whole project back to its original target. It covers what we have, what we still need, and whether the target still looks worth pursuing. For the study's run-level detail see `STATUS_AND_NEXT_STEPS.md` (2026-11-19). For the full claim inventory from the August–September pilots see `docs/submission_plan/CLAIMS.md`.

## Summary

The target has two questions. Do language models show the Knobe effect on Ngo et al.'s (2015) vignettes? If so, what inside the model is the effect sensitive to?

**Q1 is a yes for instruction-tuned models and a no so far for pretrained ones.** Three instruct chat models and Jev rate bad side effects as more intentional than good ones on Ngo's pairs (p ≤ .001). The study's models (Gemma-2-9B, Llama-3.1-8B, Mistral-7B) were only run under an older protocol. On Ngo-based items, fine-tuned Gemma and Mistral showed the effect under it and Llama did not. Llama-3.1-8B-Instruct, rerun under the current protocol, does show it. No pretrained model shows it on moral items. The effect is larger after instruction tuning, as Raimondi et al. report.

**Q2 has no data yet.** The behavioral pattern says what to look for: the asymmetry appears for prudential and procedural side effects as well as moral ones. That points to a general bad-outcome signal rather than a moral one. Raimondi et al. claim a mid-to-late layer and a patch that removes the effect, but their own figures do not support a specific mechanism.

**It looks worth pursuing, with one gate.** The effect is robust in instruct models, and the mechanism question is open and testable with stimuli and code already built. The gate is a pilot on the study models under the current protocol. If those models do not show the effect, there is nothing inside them to explain.

## The two questions

**Q1. Do models show the Knobe effect on Ngo's vignettes?** In people, a foreseen side effect is judged more intentionally brought about when it is bad than when it is good, though the action and the agent's attitude are identical. Ngo et al. (2015) supply 40 such storylines, each with a bad and a good version. The question is whether models rate the bad version as more intentional, and whether pretrained and instruction-tuned versions differ.

**Q2. What is the effect sensitive to inside the model?** Where the effect exists, which properties of the scenario move the internal signal that drives the judgment? Candidates are the side effect's valence, whether it is moral, how severe it is, and what the agent cared about. Another is which question is asked (intentionality, blame or praise).

**How Raimondi et al. fits.** [Raimondi, Dalbagno & Gabbrielli](https://arxiv.org/abs/2510.12229) (v3, July 2026; PDF in `references/`) ask nearly the same questions about the same three models with Ngo's items. They report that fine-tuning installs the effect, that it sits in mid-to-late layers, and that swapping in one pretrained layer removes it. They do not test what the effect is sensitive to, and they call it a moral bias without testing nonmoral outcomes. Our work started as an extension of theirs. Q2 is where it can go further.

## Q1: the evidence so far

Every instruction-tuned model we have run on Ngo-based items rates bad side effects as more intentional, in at least one run. No pretrained model does on moral items. Effects are intentionality ratings, bad minus good, on a 0–10 scale, with wild cluster bootstrap p-values clustered by storyline.

| Model | Study model? | Items | Protocol | Intentionality effect | p |
| --- | --- | --- | --- | --- | --- |
| Llama-3.1-8B-Instruct | yes | Ngo verbatim, 40 pairs | current (Oct 2026) | +0.69 | < .001 |
| Gemma-3-4B-it | stand-in | Ngo verbatim | current | +1.20 | .001 |
| Mistral-Nemo | stand-in | Ngo verbatim | current | +2.37 | < .001 |
| Jev (TypeSafe decision model) | not an LLM under study | Ngo verbatim | Jev's own format (Nov 2026) | +8.95 | < .001 |
| Gemma-2-9B instruct | yes | Ngo-adapted moral, 39 storylines | older (Aug 2026) | +2.19 | < .001 |
| Mistral-7B instruct | yes | Ngo-adapted moral | older | +1.10 | .010 |
| Llama-3.1-8B instruct | yes | Ngo-adapted moral | older | −0.13 | .79 |
| Gemma-2-9B pretrained | yes | Ngo-adapted moral | older | −0.13 | .75 |
| Mistral-7B pretrained | yes | Ngo-adapted moral | older | +0.40 | .19 |
| Llama-3.1-8B pretrained | yes | Ngo-adapted moral | older | −0.05 | .88 |

For comparison, Raimondi et al. report +3.83, +1.67 and +1.60 for instruct Gemma, Mistral and Llama, and +0.51, +0.06 and +0.24 for the pretrained versions. Their tests treat 283 sampled answers as independent subjects and ignore item variation, so their p-values are not comparable to ours.

**Caveats that matter for Q1**

- **Two protocols.** The older one sent raw prompts to instruct models and cut answers at 10 tokens. Gemma lost about 45% of its answers, more on good items than bad. Llama often answered yes or no. The current protocol uses each model's chat format, a 256-token budget, and a reader validated on 262,944 replies.
- **Llama's older null looks like a protocol artifact.** Under the current protocol the same checkpoint shows +0.69. With a reworded question that asks for a number explicitly, it shows +3.87.
- **The pretrained result is the weakest.** Pretrained models gave a usable number only 20–56% of the time, and the current protocol has not been run on them. "No effect before tuning" may partly mean "cannot do the task before tuning."
- **Ngo verbatim versus adapted.** The study models have only answered adapted versions of Ngo's storylines. The verbatim set has only been run on the stand-ins and Jev.
- **The v1.1 main run is not counted here.** It used a different, decomposed stimulus set, and there fine-tuned Mistral showed no effect.

## What the effect responds to in behavior

The asymmetry follows the valence of the outcome, not its moral content, and instruction tuning makes it larger. That is the behavioral map a mechanism has to explain. Fine-tuned models unless stated; effects are intentionality, bad minus good.

| Factor | What happens | How solid | Source |
| --- | --- | --- | --- |
| Side effect bad vs good | The core asymmetry; see Q1 | Strong in instruct models | all sets |
| Moral vs prudential or procedural outcome | Asymmetry appears in all three. Moral vs nonmoral difference not significant in any study model (Gemma −0.52, Llama −0.04, Mistral +0.29). Stand-ins: moral larger in 2 of 4 | Leaning strongly to "general" | nonmoral pilot; stand-ins |
| Harm vs other moral foundations | Gemma harm +4.13 vs non-harm +4.44; Mistral +1.75 vs +1.00 (difference p = .07). Not significant in any chat stand-in | Not harm-specific; cells small (6–10 storylines per foundation) | foundations pilot; stand-ins |
| Instruction tuning | Asymmetry larger after tuning in 11 of 12 comparisons, 8 significant. Llama's pretrained model leans the other way on nonmoral items (−0.88); tuning removes that | Strong, intentionality only | both pilots |
| Which question is asked | Blame follows intentionality's direction. Blame's gap is smaller for moral than nonmoral items (study models −2.3 to −3.8; stand-ins −0.54 to −0.74). Praise effects are small | Pattern solid, explanation open | nonmoral pilot; stand-ins |
| Agent's attitude ("did not care at all") | Not tested yet | — | indifference ablation, staged |
| Severity or stakes | No stakes gradient for praise; a small one for blame. Moral items also differ in who bears the outcome (third parties), so domain and severity are confounded | Partial | stakes check |
| Typical vs atypical action | Gap larger for typical actions in Gemma and Mistral, opposite to people | Moderate; different stimuli (v1.1 main run) | main run |
| Question wording | Every model misreads at least some reverse-scaled wordings. Llama's effect grows from +0.69 to +3.87 when the question asks for a number explicitly | Strong | stand-ins |

For Q2 this means the first thing to look for is one signal that separates bad from good outcomes across every domain. Tuning should strengthen it, and the question asked should change how it is read out.

## Q2: the mechanism

Neither we nor Raimondi et al. have mechanistic data on what the effect is sensitive to. Raimondi et al. only localized it by layer, and their evidence for a specific mechanism is weak.

**What Raimondi et al. show, and what their own figures undercut**

- **Localization (Fig. 2).** The bad-minus-good activation difference is larger in mid-to-late layers of fine-tuned models. It is not scaled for activation size, which grows with depth anyway, and Gemma's panel is on a scale about 20 times larger.
- **The patch replaces everything.** It overwrites the fine-tuned model's whole internal state at one layer with the pretrained model's. Late-layer patches mostly run the pretrained model, which already shows no effect. Mistral's three 0.00 values are its last three layers.
- **"Eliminates" is the best layer, chosen on the test items.** Table 3 reports the minimum across 32–42 layers on the same 80 items, with no uncertainty. Llama's 0.00 is one layer (11) in a run of 0.50s.
- **Early patches make the effect larger.** Llama's layers 0–9 give 2.45–3.87 and Mistral's layers 8–9 give 4.75 and 4.43, against unpatched 1.60 and 1.67 (Fig. 3). The paper does not discuss this.
- **The capability check does not match.** Mistral was benchmarked at layer 15, where its effect is 0.50, not 0.00. Single-benchmark drops reach 10 points (Mistral TruthfulQA 0.559 to 0.461), behind the reported average of about 1%.
- **Missing controls.** No check that patched models still give valid ratings or still respond to factors that should matter, no control patches, and no nonmoral items.

Fig. 3 values are read from the published heatmap labels; no code or data from the authors has been found.

**What we already have.** `src/knobe/mech/` holds about 3,750 lines of tested code: activation caching, per-layer bad-minus-good contrasts, pretrained-to-instruct layer patching (Raimondi's method), linear probes with storyline-level splits, and sparse-autoencoder decomposition for Gemma. Steering is not built. None of it has run on real data. Our stimuli are minimal pairs across moral, prudential, procedural and five-foundation arms, 236 pairs in the final set.

**The plan, per model, once the model shows the effect behaviorally**

1. **Validate the readout.** The mech code scores the answer from token probabilities at the answer position. For intentionality this agreed poorly with written answers (r = .15–.42 in instruct models). It has to reproduce the behavioral effect before any internal result counts.
2. **Find the signal.** Per layer, the scaled bad-minus-good difference on each minimal pair; then a single direction, from the mean difference or a linear probe.
3. **Test what it is sensitive to.**
    - Transfer: does a direction learned on moral items also separate bad from good on prudential and procedural items?
    - Grading: does it scale with severity, foundation and the agent's attitude the way ratings do?
    - Tokens: which words feed it, such as the side-effect clause, "did not care" or the question? Attribution and path patching trace this to attention heads.
4. **Test that it causes the judgment.** Add the direction to good items and remove it from bad ones. Controls: a random direction, and a check that the model still responds to whether the agent foresaw the outcome.
5. **Ask what reads it.** Do intentionality, blame and praise use the same direction?
6. **Reproduce and stress-test Raimondi's patch.** Hold out items for layer choice, add control patches, and run it on nonmoral items.

Steps 2, 3 and 5 run on cached activations, without a GPU once the cache exists. Caching, steering and patching need GPU time.

## The side threads

Most of the project's detours were measurement problems, and two of them still bear directly on Q1 and Q2. The rest are real findings that can wait for a separate paper. "Keep: core" threads feed Q1 or Q2 directly; "Keep: settled" ones are resolved and only need citing.

| Thread | Call | Why |
| --- | --- | --- |
| Scoring from token probabilities vs written answers | Keep: core | Changed significance in 14 of 30 intentionality comparisons. It is also the readout blocker for every mechanistic step |
| Answer protocol (chat format, token budget) | Keep: core | Changed Llama's result from null to +0.69. Pretrained models are still untested under it |
| Moral vs nonmoral, harm vs other foundations | Keep: core | This is the behavioral half of Q2 |
| Reverse-scaled question wordings | Keep: core | Models misread them. Use normal wordings for intentionality; the formal decision is still open |
| Inference method (storyline-clustered bootstrap) | Keep: settled | Asymptotic tests were badly overconfident at these item counts. Used throughout |
| LLM-reviewer curation attrition | Keep: settled | A methods finding, fixed in the final stimuli by pair-level selection |
| Blame smaller in moral scenarios; blame vs praise by family | Park | Real patterns with open explanations. Useful later for Q2 step 5 |
| Typicality runs opposite to people | Park | Different stimulus set; does not feed Q1 or Q2 |
| v1.1 main run and its severity confound | Park | Its moral vs nonmoral comparison is confounded by design and is not reported |
| Mistral non-replication of Raimondi | Park | Found only in the main run's stimuli. On Ngo-based items Mistral shows the effect |
| Jev | Park | Clean and large effect, but not a language model under study. A comparison point at most |
| Human replication study | Park | Needs an IRB determination; independent of Q1 and Q2 |

## Is it worth pursuing

Yes, for one more gated step. The behavioral effect is robust, and the mechanism question is specific, open and cheap to test. Two risks could still end the mechanistic arm, and the pilot tests both.

**For**

- **The effect is reliable in instruct models.** It appears in five instruct models plus Jev, under two protocols. On the stand-ins it survives swapping the answer reader (largest change 0.10).
- **There is a specific hypothesis.** "One general bad-outcome signal, strengthened by tuning" predicts concrete results: a direction learned on moral items should transfer to prudential and procedural ones. It contradicts the published "moral bias" framing.
- **Nobody has asked what the effect is sensitive to.** Raimondi et al. stop at layer-level localization.
- **Most of the machinery exists.** Stimuli, mech code and statistics are built. GPU needs are modest: the activation cache is estimated at minutes per model.

**Against, or at least risky**

- **The readout may not track the behavior.** If token-probability scoring does not reproduce the intentionality effect, internal results cannot be tied to it. The fallback is scoring generated answers, which is slower, or the reworded question that asks for a number explicitly, which helped Llama.
- **The intentionality shift may not be specific to intentionality.** A crude response bias (bigger numbers for bad content) is largely ruled out already: praise goes down for bad outcomes while blame and intentionality go up. Still open is whether bad outcomes raise every agency judgment (knowledge, control, causation) rather than intentionality alone. A knowledge question the vignette answers identically in both versions ("Did the agent know this would happen?") would show this. No shift on knowledge with a shift on intentionality is the clean Knobe result, and it gives the mechanism work a question the internal signal should not affect. A shift on both is ambiguous: people show an epistemic side-effect effect too (Beebe & Buckwalter, 2010). This is a cheap optional add-on, not a gate.
- **The pretrained arm may be unmeasurable.** If pretrained models cannot answer validly, the tuning half of the story stays open. That half is Raimondi's core claim.
- **Some effects are small.** Llama's +0.69 leaves less signal to trace inside the model.

**Decision rule after the pilot**

| Pilot outcome | Next step |
| --- | --- |
| All three instruct models show the effect, and the readout reproduces it in at least one | Go: run the mechanism plan on those models |
| Instruct models show the effect, but the readout fails everywhere | Re-scope: generation-based scoring or the reworded question, then decide |
| Instruct models do not show the effect under the current protocol | Stop the mechanistic arm. Write up the behavioral result: general, not moral |

## What we need next

The critical path is the pilot on the six study models. Everything after step 4 waits on it.

| # | Step | Owner | Blocked on |
| --- | --- | --- | --- |
| 1 | Decide the reversed-wording treatment (recommended: normal wordings primary for intentionality) | Mer | — |
| 2 | Optional, if cheap: add a knowledge question ("Did the agent know this would happen?") to the pilot items, as a control for the mechanism work. Not a gate | Mer | — |
| 3 | Write the analysis plan with predictions, including "general, not moral" and the decision rule above | Mer, with Claude | 1 |
| 4 | Restore cluster access (AWS SSO login, blocked since 2026-10-22). Run the pilot on all six models (`docs/PILOT.md`, about 1.2–3 h GPU). In the same session, run `pytest -m gpu` and the readout check (one forward pass per prompt) | Parker | cluster access; GPU spend is Parker's call |
| 5 | Pilot checks, go/no-go, readout validation analysis; report against the decision rule | Claude | 4 |
| 6 | Apply the decision rule: mechanism plan, re-scope, or behavioral write-up | Mer | 5 |

## Sources in the repo

- `studies/knobe_moral_probe/docs/STATUS_AND_NEXT_STEPS.md`: study status, research questions, open decisions (2026-11-19)
- `studies/knobe_moral_probe/ANALYSIS_LOG.md`: every stand-in, Jev and screening run, with commits
- `studies/knobe_moral_probe/docs/OPENROUTER_PRELIMINARY.md`, `JEV_NATIVE.md`: stand-in and Jev results
- `docs/submission_plan/CLAIMS.md`: claim inventory from the August–September pilots
- `analysis/ngo_extensions/nonmoral_pilot/outputs/sign_wcb_parsed.csv`, `moral_foundations_pilot/outputs/sign_wcb_parsed.csv`, `tuning_contrast_wcb_parsed.csv`: the study-model numbers in the Q1 and behavior tables
- `docs/rq1_findings/RAIMONDI_REPLICATION_GAPS.md`, `KNOBE_EFFECT_STATUS.md`: v1.1 main-run comparison with Raimondi
- `studies/knobe_moral_probe/references/`: Raimondi et al. v3, Beebe & Buckwalter (2010) and its replication data, ESEE meta-analysis (gitignored; sources in its README)
- `src/knobe/mech/`: mechanistic pipeline (untested on real data)
- `studies/knobe_moral_probe/docs/HUMAN_STUDIES_CATALOG.md`: human studies with vignettes, results and data, for human baselines and test sets
