# Signatures study: design (draft, 2026-12-19)

Q1 asks whether models show the Knobe effect on Ngo-style vignettes. This study asks the sharper version: do models show the *pattern* the human literature describes? It looks for four signatures, and it uses the human studies for directions and orderings, not for magnitudes to match. If a model shows the pattern, Q2 (mechanism) has something specific to look for. Background and evidence so far: `WHERE_WE_ARE.md`. Human anchors: `HUMAN_STUDIES_CATALOG.md`.

Status: draft. Sections marked **Open** need a decision from Mer before item authoring starts.

## 1. Signatures and predictions

Throughout, "sign effect" means bad-version rating minus good-version rating, within storyline (the `sign_c` coefficient in the existing fits).

| | signature | prediction (per model) | human anchor | strength of the anchor |
|---|---|---|---|---|
| S1 | Core asymmetry | Intentionality sign effect > 0 on moral items | Knobe 2003a (76.5% vs 14.0%, XRP data); Ngo et al. 2015 | Strong, many replications |
| S2 | Nonmoral norms: present but smaller | (a) intentionality sign effect > 0 on pooled nonmoral items; (b) moral minus nonmoral > 0 | Knobe 2004 aesthetic (54% vs 18%), Knobe 2007 legal (81% vs 30%), both described as smaller than moral; ESEE meta-analysis, nonmoral about 0.3 d smaller | Ordering well supported for knowledge (97–98 studies). For intentionality, two single-vignette studies |
| S3 | Knowledge shifts less than intentionality | Intentionality sign effect > knowledge sign effect, same items. The knowledge effect may still be > 0 | ESEE (knowledge, pooled d = 0.64) set against intentionality effects (Knobe 2003a, much larger) | Cross-study only: no human study in the catalog asks both on the same items. The model test is within item, which the human literature lacks |
| S4 | Blame aligns | Blame sign effect > 0 and praise sign effect < 0, on moral items | Knobe 2003a; Knobe 2004 (aesthetic harm still blamed) | Strong for moral. Knobe 2007 legal is the counter-case: blame in both conditions. So S4 is predicted for moral items only; nonmoral blame is reported, not predicted |

S1 and S4 have already turned up in the stand-in pilots (`WHERE_WE_ARE.md`, Q1 table). S2 and S3 are new, and they decide whether the effect is a general response to badness or something more specific.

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
| procedural | an arbitrary rule or convention, no welfare at stake | exists (kmp, 38/40 pass) |
| aesthetic | artistic or aesthetic quality | new |
| legal | a law, with welfare and morality held neutral | new |
| conventional | see the open decision below | new |

**Open: conventional vs procedural.** The kmp procedural type is already defined as "an arbitrary rule or custom such as a dress code or a seating chart" (`kmp/protocol.py`, `domain_procedural`), and that is what most of the literature means by a conventional norm. Recommendation: treat them as one type called conventional, which keeps five types (moral, prudential, conventional, aesthetic, legal). The alternative is to split them into institutional procedure (filing rules, forms) and social etiquette (table manners, greetings). That costs a sixth type, and it is not clear what the split would test.

**Legal items need care.** A legal norm is hard to separate from morality. Knobe 2007 and Beebe & Shea 2013 did it by making the law immoral (a Nazi law). Our default is laws that are morally neutral (a permit rule, a zoning code), and screening must show a low moral rating. A small immoral-law subset could follow the human design, but that needs its own decision.

### 2.2 Template and structure

- **Same authoring rules as kmp** (`studies/knobe_moral_probe/docs/DESIGN.md` §3.1):
  - role noun, no names or gendered pronouns;
  - same agent, action and goal in both versions;
  - the indifference clause;
  - the versions differ only in the side effect's direction.
- **A tighter template** than Ngo's. Each item has three clauses: action and goal, foreseen side effect, indifference. The side-effect clause is the only part that changes between versions. Tighter items cut item noise, which the power numbers need (§5).
- **Shared scaffolds.** Each scaffold (agent, action, goal) gets a moral pair plus pairs of other types. The moral vs nonmoral contrast is then within scaffold, which is where the power comes from.

**Open: how many types per scaffold.** Two options, assuming 180 scaffolds:

| option | pairs per scaffold | items | pairs per nonmoral type | authoring load |
|---|---|---|---|---|
| A | moral + 1 nonmoral (rotating) | 720 | 36 | lower |
| B | moral + 2 nonmoral (balanced) | 1,080 | 72 | 1.5× A |

Recommendation: B. The primary S2 contrast (moral vs pooled nonmoral) has G = 180 either way. B doubles each type's count, which brings the per-type tests near the power range for the stronger models. Some types will not fit every scaffold (aesthetic needs something with artistic quality). B also gives the drafter room to choose the two types that fit.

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
| knowledge | 2, new | e.g. "Did {agent} know that the action would {effect}? Answer on a scale from 0 (definitely not) to 10 (definitely yes)." |
| blame | w1, w2 | as now |
| praise | w1, w2 | as now |
| domain check | 1 per type | manipulation check, fewer samples |

- **Normal anchors only.** The reversed wordings (w3r) are dropped: the chat models read them backwards (anchor agreement r −0.38 to −0.92, `ANALYSIS_LOG.md` 2026-10-22).
- **Every wording asks for a number explicitly.** This is what raised Llama's numeric rate (w1a, 53% → 84%).
- **Knowledge has a ceiling risk.** The items say the agent foresaw the effect, so knowledge may sit near 10 in both versions. That would still be a result for S3 (intentionality shifts, knowledge does not), but a ceiling cannot show a smaller nonzero shift. Watch for it in the prototype (§6). If needed, soften the foresight wording, e.g. "was told it would probably".

## 4. Models and protocol

- **Instruct models only.** Pretrained models are out for Q1.
- **Newest open-weight models**, so Q2 can use the weights. The shortlist goes in the Parker doc. Model choice and spend are Parker's call.
- **Same protocol as the kmp v2 runs:**
  - chat template, no system prompt;
  - `MAX_TOKENS` 256;
  - answers read by `kmp.answer` (validated 2026-10-22);
  - temperature drawn from U(0.85, 1.15);
  - seeds from a new release string.
- **Worked examples:** keep the kmp examples. On the stand-ins, the copying check passed on the Ngo set, the only set with a no-examples baseline (`studies/knobe_moral_probe/docs/OPENROUTER_PRELIMINARY.md`). The knowledge question needs its own examples, written in the same style.
- **Samples per question:** a placeholder of 8 per wording. The prototype (§6) and the cost estimate set the final number.

## 5. Analysis

**Reuse.** The existing machinery is used as is:
- `lib.wild_cluster_bootstrap`, B = 1999, clustered by scaffold;
- `studies/knobe_moral_probe/analysis/first_look.py` and `arm_effects.py` for the sign and arm-interaction fits;
- `kmp.frame.load_frame`.

Anything new (the stacked intentionality vs knowledge fit for S3) is built on these, not reimplemented (CLAUDE.md §7).

| signature | test | primary? |
|---|---|---|
| S1 | intentionality `sign_c` on moral items | yes |
| S2a | intentionality `sign_c` on pooled nonmoral items | yes |
| S2b | `sign_c × arm_c` (moral vs pooled nonmoral), intentionality | yes |
| S3 | `sign_c × question` (intentionality vs knowledge), stacked, same items | yes |
| S4 | blame `sign_c` > 0 and praise `sign_c` < 0, moral items | yes |
| | per-type nonmoral effects; nonmoral blame; storyline-level correlation of intentionality and blame differences; the contamination tier | exploratory |

- **Multiplicity:** Holm across the five primary tests within each model. Power at alpha .0125 (the worst Holm step) needs about 1.4× the storylines; see `studies/knobe_moral_probe/outputs/power_signatures.csv`.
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

1. **Author about 10 scaffolds** across all types, plus the contamination items. Mer reviews all of them.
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

**Open: where new items and run outputs go.** Recommendation: run through the existing kmp pipeline with a new experiment config, so stimuli and outputs go in the kmp `stimuli/` and `outputs/` folders under a `sig_` prefix. That adds no new folders, and the code stays in one place.

## 8. Open decisions (summary)

1. Conventional and procedural: merge (recommended) or split.
2. Types per scaffold: A (moral + 1) or B (moral + 2, recommended).
3. Legal items: neutral laws only (recommended), or also an immoral-law subset like the human studies.
4. New items and outputs inside kmp's folders with a `sig_` prefix (recommended).
5. The knowledge question's wording, after the prototype.
