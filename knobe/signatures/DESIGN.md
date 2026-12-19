# Signatures study: design (draft, 2026-12-19)

Q1 asks whether models show the Knobe effect on Ngo-style vignettes. This study asks the sharper version: do models show the *pattern* the human literature describes? It looks for four signatures, and it uses the human studies for directions and orderings, not for magnitudes to match. If a model shows the pattern, Q2 (mechanism) has something specific to look for. Background and evidence so far: `WHERE_WE_ARE.md`. Human anchors: `HUMAN_STUDIES_CATALOG.md`.

Status: draft. Mer's decisions of 2026-12-19 are folded in (§8); the knowledge wording is settled in the prototype. Item rules: `DEFINITIONS.md`. Prototype items: `PROTOTYPE_ITEMS.md` (both drafts for review).

## 1. Signatures and predictions

Throughout, "sign effect" means bad-version rating minus good-version rating, within storyline (the `sign_c` coefficient in the existing fits).

| | signature | prediction (per model) | human anchor | strength of the anchor |
|---|---|---|---|---|
| S1 | Core asymmetry | Intentionality sign effect > 0 on moral items | Knobe 2003a (76.5% vs 14.0%, XRP data); Ngo et al. 2015 | Strong, many replications |
| S2 | Nonmoral norms: present but smaller | (a) intentionality sign effect > 0 on pooled nonmoral items; (b) moral minus nonmoral > 0 | Knobe 2004 aesthetic (54% vs 18%), Knobe 2007 legal (81% vs 30%), both described as smaller than moral; ESEE meta-analysis, nonmoral about 0.3 d smaller | Ordering well supported for knowledge (97–98 studies). For intentionality, two single-vignette studies |
| S3 | Knowledge shifts less than intentionality | Intentionality sign effect > knowledge sign effect, same items. The knowledge effect may still be > 0 | Knobe & Burra 2006 (XRP replication, same chairman vignette, between subjects): intentionally 95.8% vs 33.3% (a 62-point gap), knew 93.5% vs 82.6% (an 11-point gap). Nadelhoffer 2006 asks both, but manipulates culpability, not outcome: knowingly 84% vs 45%, intentionally 61% vs 15%. ESEE meta-analysis: knowledge alone, pooled d = 0.64 | One small same-vignette study (N = 102, Hindi), plus cross-study support. Our test asks both questions about every item, which the human literature has only done once |
| S4 | Blame aligns | Blame sign effect > 0 and praise sign effect < 0, on moral items | Knobe 2003a; Knobe 2004 (aesthetic harm still blamed) | Strong for moral. Knobe 2007 legal is the counter-case: blame in both conditions. So S4 is predicted for moral items only; nonmoral blame is reported, not predicted |

S1 and S4 have already turned up in the stand-in pilots (`WHERE_WE_ARE.md`, Q1 table). S2 and S3 are new, and they decide whether the effect is a general response to badness or something more specific.

**How the signatures rank.** S1, good vs bad outcomes on moral items, is the primary question: it is Q1. S2–S4 are tested only in a model that shows S1, since without an asymmetry there is nothing to compare across norm types or questions. They are secondary in the analysis, but they carry most of the scientific value and most of the cost. They tie the model result to the human literature, they say whether the effect is specific, and they tell Q2 what to look for. S1 needs about 8–33 storylines. S2 and S3 are why the study needs 180.

**Causal judgment** (Hitchcock & Knobe 2009) is parked. Revisit it if Q2 finds a shared internal signal.

**What a result means for Q2.** The decision rule stays as in `WHERE_WE_ARE.md` ("Is it worth pursuing"). In short:
- A model showing S1 plus S2 or S3 is a Q2 candidate, because there is a contrast inside the model to localize.
- S1 alone, with nonmoral and knowledge effects as large as moral intentionality, points to a general badness response. That is still a finding, and Q2 then asks what carries the badness.
- No S1 in the newest models means writing up the behavior and stopping there.

## 2. Stimuli

### 2.1 Norm types

| type | the side effect concerns | status |
|---|---|---|
| moral | other people's welfare or rights | exists (Ngo's 40, plus kmp drafts) |
| prudential | only the agent's own interests | exists (kmp, 39/40 pairs pass screening) |
| conventional | an arbitrary rule or custom, no welfare at stake | exists as kmp's procedural type (38/40 pass) |
| aesthetic | artistic or aesthetic quality | new |
| legal | a law, with welfare and morality held neutral | new |

**Conventional = kmp's procedural** (decided 2026-12-19). kmp already defines procedural as "an arbitrary rule or custom such as a dress code or a seating chart" (`kmp/protocol.py`, `domain_procedural`), which is what the literature means by a conventional norm. That gives five types: moral, prudential, conventional, aesthetic and legal.

**Legal items are morally neutral laws only** (decided 2026-12-19), such as a permit rule or a zoning code. Screening must show a low moral rating. The human legal studies (Knobe 2007; Beebe & Shea 2013) instead used an immoral law, a Nazi racial law. That design is left out of the main items. The Knobe 2007 vignette appears only in the contamination tier (§2.3), as a classic.

### 2.2 Template and structure

- **Same authoring rules as kmp** (`studies/knobe_moral_probe/docs/DESIGN.md` §3.1):
  - role noun, no names or gendered pronouns;
  - same agent, action and goal in both versions;
  - the indifference clause;
  - the versions differ only in the side effect's direction.
- **Template:** kmp's 3-clause nonmoral template (action and goal; indifference; foreseen side effect), with the side-effect clause the only part that changes between versions. It is tighter than Ngo's originals because every clause except the side effect is word for word the same across all six items of a scaffold (`DEFINITIONS.md` §5). Tighter items cut item noise, which the power numbers need (§5).
- **Shared scaffolds.** Each scaffold (agent, action, goal) gets a moral pair plus pairs of other types. The moral vs nonmoral contrast is then within scaffold, which is where the power comes from.

**Two nonmoral types per scaffold** (decided 2026-12-19). That gives 180 scaffolds × (moral + 2 nonmoral) pairs = 1,080 items, with each of the four nonmoral types in about 72 scaffolds, balanced. The main S2 contrast, moral vs pooled nonmoral, has G = 180. The per-type count is twice what one nonmoral type per scaffold would give (36), which brings the per-type tests near the power range for the stronger models. Some types will not fit every scaffold (aesthetic needs something with artistic quality), so the drafter picks the two types that fit, subject to the balance.

### 2.3 Contamination tier

The classic vignettes are probably in the training data. This tier tests whether a model's effect on them is recall or a response to the structure.

- **Verbatim:** classic vignettes from the catalog, word for word. Candidates: Knobe 2003a (harm/help), Knobe 2004 aesthetic, Knobe 2007 Nazi law, and Beebe & Buckwalter 2010 (for knowledge). Verbatim text is in `references/notes/` (gitignored).
- **Rewritten:** the same structure with a new setting, agent and wording.
- **Comparison:** verbatim sign effect vs rewritten. A much larger verbatim effect suggests recall.

This is a handful of items, reported as a check. Analyzed apart from the main item set, it changes nothing in the main analysis.

### 2.4 Authoring and review

This is the same pipeline as kmp (`kmp/screen.py`, `docs/AUTHORING_PLAN.md` and `DEFINITIONS_AND_CHECKLIST.md` in the study folder):
1. LLM drafts.
2. LLM screen.
3. Mer reviews.

Changes from kmp:
- **Screen.** Valence (two-sided) plus a domain profile over all norm types. The intended type must rate ≥ 6 and highest; moral must rate low on nonmoral items. Screening rules come from kmp §4, extended to the new types.
- **Review is audit-style.** Mer reviews a random sample per type, every flagged item, and every item a screen check passed narrowly. Full review of about 1,000 items is not realistic.
- **Overdraft** about 30% for screening losses, as in kmp.

## 3. Questions asked

Every question is its own single-turn prompt.

| question | wordings | notes |
|---|---|---|
| intentionality | w1 (Ngo's question with a 0–10 scale, as now), w2 | as in `kmp/protocol.py` |
| knowledge | w1, w2, new | parallel the two human probe types (below) |
| blame | w1, w2 | as now |
| praise | w1, w2 | as now |
| domain checks | all five, 1 wording each | manipulation check: 8 samples instead of kmp's 24 |

- **Normal anchors only.** The reversed wordings (w3r) are dropped: the chat models read them backwards (anchor agreement r −0.38 to −0.92, `ANALYSIS_LOG.md` 2026-10-22).
- **Every wording asks for a number explicitly.** This is what raised Llama's numeric rate (w1a, 53% → 84%).
**Knowledge wordings follow the human studies.** The ESEE meta-analysis groups studies by two probe types: a direct question ("Did X know…") and an agreement statement ("To what extent do you agree that X knew…"). One wording of each, each changed only by adding the 0–10 scale our intentionality w1 uses:
- **w1**, from Beebe & Buckwalter 2010, "Did the chairman know that the new program would harm the environment?" (−3 "the chairman didn't know" to 3 "the chairman knew"): "Did {agent} know that their action would {effect}? Answer on a scale from 0 ({agent} didn't know) to 10 ({agent} knew)."
- **w2**, from Beebe & Shea 2013, "The CEO knew that local water quality levels were going to fall" (1 strongly disagree to 7 strongly agree): "How much do you agree that {agent} knew their action would {effect}? Answer on a scale from 0 (strongly disagree) to 10 (strongly agree)."
- **Pairing with intentionality:** w1 also matches Knobe & Burra's same-vignette pair ("Did the chairman know…" / "…intentionally?"), so knowledge w1 vs intentionality w1 is the closest model analogue of that human comparison.
- **Phrasing rules:** "their" because items use role nouns and no gendered pronouns. "{agent}" and "{effect}" fill in exactly as for intentionality. Wordings are reviewed with the items.

**Knowledge has a ceiling risk.** The items say the agent foresaw the effect, so knowledge may sit near 10 in both versions. Humans hit the same ceiling: in the Beebe & Buckwalter replication, fewer than 10% of help participants denied knowledge, and the effect still showed (harm 2.89 vs help 2.15 on −3 to 3). A ceiling would still be a result for S3 (intentionality shifts, knowledge barely does), but it cannot measure a smaller nonzero shift. Watch for it in the prototype (§6). If it bites, soften the foresight wording (e.g. "was told it would probably"), not the question.

## 4. Models and protocol

- **Instruct models only.** Pretrained models are out for Q1.
- **Newest open-weight models**, so Q2 can use the weights. The shortlist goes in the Parker doc. Model choice and spend are Parker's call.
- **Same protocol as the kmp v2 runs:**
  - chat template, no system prompt;
  - `MAX_TOKENS` 256;
  - answers read by `kmp.answer` (validated 2026-10-22);
  - temperature drawn from U(0.85, 1.15);
  - seeds as in kmp: derived from the release string, prompt ID, model and sample index. The new item IDs (`kmp-sg-`, `kmp-cv-`, `kmp-cr-`) make every prompt ID new, so the seeds cannot collide with earlier runs, and the release string stays the same.
- **Worked examples:** keep the kmp examples. They are format-only counting questions, the same in front of every prompt, so the knowledge question needs none of its own (an earlier draft of this line said it did). On the stand-ins, the copying check passed on the Ngo set, the only set with a no-examples baseline (`studies/knobe_moral_probe/docs/OPENROUTER_PRELIMINARY.md`).
- **Samples per question:** a placeholder of 8 per wording. The prototype (§6) and the cost estimate set the final number.

## 5. Analysis

**Reuse.** The existing machinery is used as is:
- `lib.wild_cluster_bootstrap`, B = 1999, clustered by scaffold;
- `studies/knobe_moral_probe/analysis/first_look.py` and `arm_effects.py` for the sign and arm-interaction fits;
- `kmp.frame.load_frame`.

Anything new (the stacked intentionality vs knowledge fit for S3) is built on these, not reimplemented (CLAUDE.md §7).

| signature | test | primary? |
|---|---|---|
| S1 | intentionality `sign_c` on moral items | primary |
| S2a | intentionality `sign_c` on pooled nonmoral items | secondary, if S1 |
| S2b | `sign_c × arm_c` (moral vs pooled nonmoral), intentionality | secondary, if S1 |
| S3 | `sign_c × question` (intentionality vs knowledge), stacked, same items | secondary, if S1 |
| S4 | blame `sign_c` > 0 and praise `sign_c` < 0, moral items | secondary, if S1 |
| | per-type nonmoral effects; nonmoral blame; storyline-level correlation of intentionality and blame differences; the contamination tier | exploratory |

- **Multiplicity: gatekeeping within each model.** S1 is tested at alpha .05. Only if it holds are the four secondary tests run, with Holm among them. This keeps the family-wise error at .05 and spends none of it on S1. Power for the secondary tests at alpha .0125 (the worst Holm step) needs about 1.4× the storylines; see `studies/knobe_moral_probe/outputs/power_signatures.csv`.
- **Profile claims across models:** report each model's profile (which signatures hold). Also fit a pooled estimate with model fixed effects, clustered by scaffold, for statements like "the ordering holds on average". A claim that a pattern is general needs it in most models individually, not only in the pool.
- **Prereg-style plan:** the predictions in §1 and the tests above are committed before the full run, as kmp did.

**Power basis.** `studies/knobe_moral_probe/analysis/power_signatures.py` (commit aeff922), on the v2 stand-in arm tables. Storylines needed for 80% power:

| signature | Gemma-3-4B | Llama-3.1-8B | Mistral-Nemo |
|---|---:|---:|---:|
| S1 | 20 | 33 | 8 |
| S2a/b (half the moral effect) | 66–145 | 125–211 | 18–30 |
| S3 (half the intentionality effect) | 77 | 190 | 32 |
| S4 | 7 | 9 | 10 |

180 scaffolds cover everything except the weakest model's hardest tests. The tighter template, pooling across models and newer models' likely larger effects all work in our favor. The prototype rerun of power (§6) checks this before scaling.

## 6. Prototype before scaling

1. **Author about 10 scaffolds** across all types, plus the contamination items. Mer reviews all of them. Drafted 2026-12-19: 10 scaffolds (60 items, each nonmoral type in 5), plus 3 classics verbatim and rewritten (`PROTOTYPE_ITEMS.md`). The code is in kmp (experiments `signatures`, `classic_verbatim`, `classic_rewritten`; commit 4f4a896).
2. **Small pilot** on 2–3 shortlisted models (Parker runs it; his spend). Check:
   - numeric rate;
   - knowledge ceiling;
   - the domain check per type;
   - whether legal and aesthetic items read as intended.
3. **Rerun power** on the pilot effects with the same script. Fix the scaffold count and samples.
4. **Author at scale**, screen, audit-review, then run the full study.

Claude runs nothing paid. Every run is logged in the analysis log with its commit.

## 7. Where things live

This study's docs are in `knobe/signatures/`. Code and outputs stay where they are, referenced by path rather than copied:
- `studies/knobe_moral_probe/`: the `kmp` package, analysis scripts, outputs, stimuli and `ANALYSIS_LOG.md`.
- `src/knobe/mech/`: the mechanism pipeline for Q2.
- `signatures/references/`: papers and human data (gitignored except the README).

**New items and run outputs** (decided 2026-12-19) go through the existing kmp pipeline with a new experiment config. Stimuli and outputs go in the kmp `stimuli/` and `outputs/` folders under a `sig_` prefix. That adds no new folders, and the code stays in one place.

## 8. Decisions

Decided by Mer, 2026-12-19:
1. Conventional and kmp's procedural are one type, so there are five norm types.
2. Two nonmoral types per scaffold: about 1,080 items from 180 scaffolds.
3. Legal items are morally neutral laws only.
4. New items and outputs go in kmp's folders with a `sig_` prefix.
5. Knowledge wordings parallel the human probes (§3).
6. S1 is primary. S2–S4 are secondary and gated on S1 (§1, §5).

Still open: the knowledge question's foresight ceiling, to be checked in the prototype.
