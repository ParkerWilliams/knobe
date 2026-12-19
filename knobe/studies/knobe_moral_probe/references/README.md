# References: papers and third-party datasets

The PDFs and `data/` in this folder are gitignored (`.gitignore` at the repo root), because this repo is public and these are other people's papers and data. This file records where each came from, so they can be fetched again.

## Papers

| File | Paper | Source |
| --- | --- | --- |
| `Raimondi_2026_2510.12229v3.pdf` | Raimondi, Dalbagno & Gabbrielli (2026), *Analysing Moral Bias in Finetuned LLMs through Mechanistic Interpretability*, v3 (17 Jul 2026) | https://arxiv.org/abs/2510.12229 |
| `Beebe_Buckwalter_2010_epistemic_side_effect_effect.pdf` | Beebe & Buckwalter (2010), The Epistemic Side-Effect Effect, *Mind & Language* 25(4): 474–498 | MM's copy; also posted at https://osf.io/n6r3b/ |
| `XRP_Andow_2017_BeebeBuckwalter_replication_report.pdf` | Andow (2017), final report of the XPhi Replicability Project's replication of Beebe & Buckwalter (2010) | https://osf.io/download/x5w6t/ (project https://osf.io/dvkpr) |
| `Mackiewicz_2022_ESEE_meta_analysis.pdf` | Maćkiewicz et al. (2022), Epistemic Side-Effect Effect: A Meta-Analysis, *Episteme* | https://doi.org/10.1017/epi.2022.21 |

## Data

| File | What it is | Source |
| --- | --- | --- |
| `data/xrp_beebe_buckwalter_2010_replication.csv` | Participant-level data from the replication: 514 Prolific participants, between-subjects. `cond` 1 = harm, 2 = help. `know` is a 1–7 rating from "The chairman didn't know" to "The chairman knew". `AON` is a binary recode. The rest are demographics | `data_csvforupload.csv`, https://osf.io/download/ud68f/ (component https://osf.io/n6r3b/) |
| `data/xrp_complete_data.csv` + `_codebook.txt` | Study-level table for all 40 XPhi Replicability Project replications: original and replication Ns, tests, effect sizes and outcomes | `XPhiReplicability_CompleteData.csv`, https://osf.io/download/4ewkh/ (codebook https://osf.io/download/djkgm/) |

Check on download (2026-12-19): the replication CSV reproduces the report's condition statistics. Harm: N = 246, mean 6.89, SD 0.49. Help: N = 268, mean 6.15, SD 1.50.
