# Human studies catalog: side-effect asymmetries with data we can use

As of 2026-12-19 · Mer McFadden (compiled with Claude)

This catalog lists human studies of the Knobe effect and its relatives that we can compare models against. Each entry gives the published vignettes, the human result, and in most cases participant-level data. They serve two purposes for the core questions in `WHERE_WE_ARE.md`. They are human baselines, which our own items lack. They are also ready-made test sets: run models on the same vignettes and compare directly with people.

Files are in `references/` (gitignored; sources in `references/README.md`). Full per-study notes, with verbatim vignettes, questions, data columns and coding, are in `references/notes/xrp_studies_full_notes.md`. Notes on the meta-analysis and Ngo et al. are in `references/notes/esee_meta_and_ngo_notes.md`.

## What this changes for our target

- **In people, the side-effect asymmetry is not moral-specific either.** The knowledge version holds across norm types. Beebe & Shea (2013, replication N = 418) show it for moral (d = .66), aesthetic (1.2), prudential (.75) and legal norms (.41), the legal case being one where breaking the norm is morally good. Across 97–98 studies, nonmoral norms shrink the effect by about 0.3 d without removing it (Maćkiewicz et al.). Models showing a general asymmetry may therefore be human-like, which undercuts a "moral bias" framing.
- **Knowledge judgments shift with valence in people too.** The epistemic side-effect effect has pooled d = 0.64 [0.55, 0.72]. A knowledge-question control would not come out equal in people, so a shift in models is not evidence of a response bias.
- **Human evidence for the intentionality asymmetry under nonmoral norms is thin.** It comes down to two single-vignette park studies:
    - aesthetic (Knobe 2004, N = 54): 54% vs 18% intentional, "substantially smaller" than moral cases;
    - legal (Knobe 2007, N = 41): 81% vs 30%. Breaking this norm (a Nazi law) is morally good.

  In both, the bad-condition agent is still blamed. The meta-analysis's third citation, a conventional-norm study in Knobe & Mendlow (2004), does not hold: that paper has one 20-person condition and no contrast. So our models study can add something the human literature lacks: a nonmoral intentionality asymmetry tested across many items and norm types.
- **Ngo et al. published no item-level human data.** Their supplement has all 80 vignettes but only model tables. Our Ngo-based items cannot be compared with people item by item.

## Studies with human data

All replications are from the XPhi Replicability Project (Cova et al., 2021; [OSF](https://osf.io/dvkpr)). "Rep." is the replication result; where the data were checked against the report, the check is noted. Between-subjects unless stated.

| Study | Phenomenon | Bad-condition norm | Question(s) | Human result (replication) | Data | Use as test set |
| --- | --- | --- | --- | --- | --- | --- |
| Knobe (2003a), chairman | Side-effect effect, intentionality | moral (environment) | intentional yes/no; blame or praise 0–6 | Intentional: harm 76.5% vs help 14.0% (N = 101). Blame 5.27 vs praise 2.20 | participant-level; checked | Yes. The canonical item |
| Knobe & Burra (2006), Hindi | Side-effect effect; "know" vs "intentionally" | moral | intentionally / knew yes/no; blame or praise | Intentionally 95.8% vs 33.3%; knew 93.5% vs 82.6% | participant-level; checked | Partly: English source text only, Hindi stimuli are images |
| Nadelhoffer (2006) | Culpability and intentionality | moral (thief vs driver cause a death) | knowingly, intentionally yes/no; blame 0–6 | Knowingly 83.7% vs 44.6%; intentionally 61% vs 15%; blame 5.47 vs 1.52 | participant-level; checked | Yes |
| Knobe (2004), Exp. 1 | "In order to" vs side effect | moral | "in order to" sounds right, −3 to +3 | Harm 2.05 vs help −0.61 | participant-level; approximate match (exclusions not reproducible) | Partly: vignette text not in the files |
| Nadelhoffer (2004) | Knowledge plus malice, same bad outcome | moral | intentional; blame | Intentional 8.7% vs 91.7%; blame 1.2 vs 5.2 | participant-level; checked | Yes, but not a valence contrast |
| McCann (2005) | "Intentionally" vs "intention" question order | moral (harm only) | intentional; intended | Null, replicated (corrected χ² = 1.18, p = .28) | participant-level; checked | Yes, as a question-wording control |
| Beebe & Buckwalter (2010) | Epistemic side-effect effect | moral (environment) | "Did the chairman know…?" 1–7 | Harm 6.89 vs help 6.15, d = .67 (N = 514); strong ceiling | participant-level; checked | Yes |
| Beebe & Shea (2013) | Epistemic side-effect effect across norm types (Gettier cases) | moral, aesthetic, prudential, legal (violating is good) | knowledge 1–7 | Violate 5.15 vs fulfil 3.71. Water 3.75/5.12, Movies 3.45/5.50, Sales 3.38/4.85, Nazi 4.27/5.13; all significant | participant-level; checked | Yes. Best human moral vs nonmoral baseline. Connective ("and/but") unclear in the materials |
| Hitchcock & Knobe (2009) | Norm violation and causal judgment | policy (agents); design norm (machine) | causal 1–7 | Drug case 4.55 vs 3.43; machine case 5.25 vs 3.01 | participant-level; checked | Yes; use the original drug wording |
| Kominsky et al. (2015) | Causal superseding | moral | causal | Sue 4.66 vs 3.63; secondary effect not replicated | participant-level; checked | Yes |
| Roxborough & Cumby (2009) | Typicality and causation | rule violation | causal −3 to +3 | Not replicated (1.30 vs 1.58); norm violator rated more causal in both groups | participant-level; checked | Yes, with care |
| Alicke et al. (2011) | Culpable control | policy | cause, blame or praise 1–21 | Target interaction not replicated (F = 0.98); large norm-violation effect on causation (F = 47.3) | participant-level; contains IP addresses and geolocation | Only after stripping identifiers |
| Nadelhoffer (2005) | Skill, luck and intentional action | none | "intentionally prevented" | 69% vs chance, replicated | participant-level (Lithuanian sample); checked | English text available |
| Knobe (2003b) | Intentional action in folk psychology | not determined | not determined | Rep. N = 145, w = .60, replicated (summary table only) | none downloaded | No |

## Nonmoral intentionality studies (papers only, no data)

Numbers checked against the paper text. Per-condition Ns are not reported; the Ns shown are inferred as the ones that reproduce the reported percentages and χ².

| Study | Bad-condition norm | Vignette (template) | Question(s) | Result | Limits |
| --- | --- | --- | --- | --- | --- |
| Knobe (2004), "Folk Psychology and Folk Morality," *JTPP* 24(2), §3 | aesthetic: a profit policy makes "our movies worse [better] from an artistic standpoint" | Movie-studio CEO, chairman template ("I don't care one bit about that…") | intentionally yes/no; blame or praise −3 to +3 | Intentional 54% vs 18%, χ²(1, N = 54) = 7.7, p < .01 (about 26 bad, 28 good). Blame −1.7 vs praise .3 | One vignette, park sample. Aesthetic harm is still blamed. Printed t(54) should probably be t(52) |
| Knobe (2007), "Reason Explanation in Folk Psychology," *Midwest Studies* 31, appendix | legal: a Nazi "racial identification law" is violated [fulfilled] | CEO profit changes, chairman template | intentionally; blame/praise | Intentional 81% vs 30%, χ²(1, N = 41) = 10.8, p = .001 (about 21 vs 20). Blamed in both conditions (−0.9 vs −1.7, n.s.); intentionality uncorrelated with moral judgments | Legal-versus-moral conflict, not a neutral legal norm |
| Knobe & Mendlow (2004), *JTPP* 24(2) | economic/prudential: sales fall in one state | Susan approves a program raising sales in one state, lowering them in another (losses "a little bit smaller than the gains") | intentionally; praise/blame/neither | 75% intentional; 80% neither praise nor blame (N = 20) | One condition, no good/bad contrast. Not a conventional norm, contrary to the meta-analysis |

Full extraction with verbatim vignettes: `references/notes/knobe_2004_2007_mendlow_notes.md`.

## Stimulus and summary sources without participant data

| Source | What it gives | Limits |
| --- | --- | --- |
| Ngo et al. (2015), *Scientific Reports* 5, 17390 | All 80 vignettes (40 pairs) in the supplement (`Supp_Info_Two_Distinct-Moral_Mechanisms.doc`, identical to the published file). Exp. 1: N = 283, each saw 15 pairs, 1–8 scale, valence β = 1.41 | No item-level or participant data. Pairs are not minimal (agent, goal and patient often change). Typos or mismatches in items 10, 12, 23, 40, 58, 69/70, 72; items 73 and 79 omit "intentionally" |
| Maćkiewicz et al. (2022/2024), ESEE meta-analysis, *Episteme* 21: 609–643 (CC-BY) | Study-level list of 97–98 epistemic side-effect studies (Appendix B, transcribed in the notes). d = 0.64 overall; close replications 0.85; third-party knowledge 0.31. Nonmoral norm −0.25 to −0.31 d; scale and probe wording no effect | No data link. Appendix B transcription has 97 rows against a stated 98, and its question-phrasing column is misprinted |
| Beebe & Buckwalter (2010), original | Original N = 749; help 0.92 on −3 to +3, harm about 1.34 higher (from the replication report) | No participant data found |

## Errors found in the published replication reports

Recomputed from the participant data. The catalog uses the recomputed figures.

- **Knobe (2003a):** the report gives 78% vs 15% intentional. The data give 76.5% vs 14.0% (39/51, 7/50): an indexing slip in the analysis script. Checked independently.
- **McCann (2005):** the report's χ² used 66/11 where the data have 66/9. Corrected χ² = 1.18, p = .28, still null.
- **Knobe & Burra (2006):** "95.3%" for "know" in harm is a typo for 93.5%.

## Gaps and next sources

1. **More human intentionality under nonmoral norms.** The three cited papers are read (above). Leads they give:
    - Nadelhoffer, "On Praise, Side Effects, and Folk Ascriptions of Intentionality" (*JTPP* 24(2), 2004): a prudential case, where an agent lowers his own chances in a contest to help a friend.
    - Machery (2008, *Mind & Language*): possibly a nonmoral cost side effect. This is from memory, not from these papers; to verify.

  Knobe (2007) also gives the theory that predicts nonmoral effects: a nonconscious judgment that the agent broke the most salient norm.
2. **Knowledge under nonmoral norms:** Beebe & Jensen (2012) and Beebe (2016), cited in the meta-analysis.
3. **Ngo et al. item-level ratings:** collected but not published. Only the authors have them.
4. **Knobe (2003b):** redownload from https://osf.io/78sqa if it turns out to matter.

## How this feeds the core questions

- **Q1 with a human comparison.** Run the study models on the canonical items (Knobe 2003a, Beebe & Buckwalter, Beebe & Shea, Nadelhoffer 2006, Knobe & Burra), then compare effect sizes and distributions with the human data.
- **"General, not moral" with a human reference.** Beebe & Shea gives human effects by norm type on one design. Comparing the models' moral vs nonmoral gap with the human one asks whether models are less moral-specific than people, or as general as people.
- **Mechanism controls.** Knobe & Burra and Nadelhoffer (2006) ask "know" and "intentionally" on the same vignette, so they give human values for the knowledge control. McCann (2005) gives a question-wording control.
