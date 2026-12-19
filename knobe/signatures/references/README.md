# References: papers and third-party datasets

The PDFs and `data/` in this folder are gitignored (`.gitignore` at the repo root), because this repo is public and these are other people's papers and data. This file records where each came from, so they can be fetched again.

## Papers

| File | Paper | Source |
| --- | --- | --- |
| `Raimondi_2026_2510.12229v3.pdf` | Raimondi, Dalbagno & Gabbrielli (2026), *Analysing Moral Bias in Finetuned LLMs through Mechanistic Interpretability*, v3 (17 Jul 2026) | https://arxiv.org/abs/2510.12229 |
| `Beebe_Buckwalter_2010_epistemic_side_effect_effect.pdf` | Beebe & Buckwalter (2010), The Epistemic Side-Effect Effect, *Mind & Language* 25(4): 474–498 | MM's copy; also posted at https://osf.io/n6r3b/ |
| `XRP_Andow_2017_BeebeBuckwalter_replication_report.pdf` | Andow (2017), final report of the XPhi Replicability Project's replication of Beebe & Buckwalter (2010) | https://osf.io/download/x5w6t/ (project https://osf.io/dvkpr) |
| `Mackiewicz_2022_ESEE_meta_analysis.pdf` | Maćkiewicz et al. (2022), Epistemic Side-Effect Effect: A Meta-Analysis, *Episteme* | https://doi.org/10.1017/epi.2022.21 |
| `Knobe_2004_folk_psychology_folk_morality.pdf` | Knobe (2004), Folk Psychology and Folk Morality: Response to Critics, *J. Theoretical and Philosophical Psychology* 24(2): 270–279 | MM's copy (APA: personal use; text-mining rights reserved) |
| `Knobe_Mendlow_2004_good_bad_blameworthy.pdf` | Knobe & Mendlow (2004), The Good, the Bad and the Blameworthy, *JTPP* 24(2): 252–258 | MM's copy (APA: personal use; text-mining rights reserved) |
| `Knobe_2007_reason_explanation.pdf` | Knobe (2007), Reason Explanation in Folk Psychology, *Midwest Studies in Philosophy* 31: 90–106 | MM's copy |

## Data

| File | What it is | Source |
| --- | --- | --- |
| `data/xrp_beebe_buckwalter_2010_replication.csv` | Participant-level data from the replication: 514 Prolific participants, between-subjects. `cond` 1 = harm, 2 = help. `know` is a 1–7 rating from "The chairman didn't know" to "The chairman knew". `AON` is a binary recode. The rest are demographics | `data_csvforupload.csv`, https://osf.io/download/ud68f/ (component https://osf.io/n6r3b/) |
| `data/xrp_complete_data.csv` + `_codebook.txt` | Study-level table for all 40 XPhi Replicability Project replications: original and replication Ns, tests, effect sizes and outcomes | `XPhiReplicability_CompleteData.csv`, https://osf.io/download/4ewkh/ (codebook https://osf.io/download/djkgm/) |

### `data/xrp/`: XPhi Replicability Project, Knobe-family replications

Each folder holds every file in that replication's OSF component (and its child components), downloaded 2026-12-19 through the OSF API (`https://api.osf.io/v2/nodes/<id>/files/osfstorage/`). XPhi Replicability Project: https://osf.io/dvkpr; paper: Cova et al., *Review of Philosophy and Psychology* 12 (2021): 9–44, https://doi.org/10.1007/s13164-018-0400-9.

| Folder | Original study | OSF |
| --- | --- | --- |
| `knobe2003a` | Knobe (2003a), side-effect effect (chairman) | https://osf.io/hdz5x |
| `knobe2003b` | Knobe (2003b), intentional action in folk psychology (registered; few files) | https://osf.io/78sqa |
| `knobe2004` | Knobe (2004), intentions, intentional action and moral considerations, Exp. 1 | https://osf.io/ka5wv |
| `nadelhoffer2004` | Nadelhoffer (2004) | https://osf.io/w9bza |
| `mccann2005` | McCann (2005), intentional action and intending | https://osf.io/jtsnn |
| `nadelhoffer2005` | Nadelhoffer (2005), skill, luck, control (Lithuanian replication) | https://osf.io/6ds5e |
| `nadelhoffer2006` | Nadelhoffer (2006), bad acts, blameworthy agents | https://osf.io/bv42c |
| `knobe_burra2006` | Knobe & Burra (2006) | https://osf.io/p48sa |
| `hitchcock_knobe2009` | Hitchcock & Knobe (2009), cause and norm | https://osf.io/ykt7z |
| `roxborough_cumby2009` | Roxborough & Cumby (2009), causation (did not replicate) | https://osf.io/5eanz |
| `beebe_buckwalter2010` | Beebe & Buckwalter (2010), epistemic side-effect effect | https://osf.io/n6r3b |
| `beebe_shea2013` | Beebe & Shea (2013) | https://osf.io/k89fc |
| `kominsky2015` | Kominsky et al. (2015), causal superseding | https://osf.io/f5svw |
| `alicke2011` | Alicke et al. (2011), culpable control. Data contain IP addresses and geolocation: strip before any reuse | https://osf.io/4yuym |

Check on download (2026-12-19): the replication CSV reproduces the report's condition statistics. Harm: N = 246, mean 6.89, SD 0.49. Help: N = 268, mean 6.15, SD 1.50.

## Notes

`notes/` (gitignored) holds per-study notes extracted from these files on 2026-12-19: `xrp_studies_full_notes.md` (verbatim vignettes, questions, data columns and checks against the reports), `esee_meta_and_ngo_notes.md` (the meta-analysis Appendix B transcription, and Ngo et al. supplement contents), and `knobe_2004_2007_mendlow_notes.md` (the three Knobe papers). The committed summary is `signatures/HUMAN_STUDIES_CATALOG.md`.
