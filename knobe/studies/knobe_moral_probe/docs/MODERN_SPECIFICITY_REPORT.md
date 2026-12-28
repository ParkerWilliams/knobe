# Experiment 3: Modern 11-Model Moral Specificity & Anti-Heuristic Controls

## Executive Summary

Across **11 modern open-weight instruct models** (OpenRouter, thinking OFF, normal wordings only, WCB `B=1999` clustered by storyline; `81,664` total replies, `94.8%` parsed, total spend `$5.12` USD), three preregistered behavioral tests close the gaps identified in `REVIEW_PHASES_1_4.md`:

1. **Moral vs. Nonmoral Specificity (`full_run/nonmoral.csv`, 172 items / 39 storylines):** Across the 11 modern models, mean intentionality asymmetry is **+5.16** on moral items vs. **+2.20** on prudential and **+2.66** on procedural items; **9/11** models show a statistically significant positive `moral − rest` interaction (`p_wcb < .05`).
2. **Unforeseen Side-Effect Control (`stimuli/ngo_unforeseen_control.csv`, 80 items / 40 storylines):** Replacing only agent forethought (`knew` → `had no idea`) collapses the bad-minus-good intentionality gap to a mean of **+0.81** (**7/11** models `< 1.0` pt), while valence stays strongly negative (**-7.84**) — decisively refuting the "bad story → high number" heuristic.
3. **Open-Knowledge Epistemic Side-Effect Effect (`sig_open_knowledge.csv` vs. `sig_prototype.csv`, 60 items / 10 scaffolds × 5 norm types):** On stated-knowledge vignettes (`knew`), knowledge sits at the Ngo ceiling (mean `bad − good` = **+0.11**). Removing explicit `knew` (neutral third-party testimony + confirmed outcome, Beebe & Buckwalter 2010 style) breaks the ceiling and elicits a clear **Epistemic Side-Effect Effect** (mean **+2.95**, significant in **11/11** models) while preserving Signature S3 (`intentionality > knowledge` in **6/11** models).

---

## 1. Moral vs. Nonmoral Intentionality & Blame (`full_run/nonmoral.csv`, WCB B=1999)

| Model | Parse% (Int) | Moral Int | Prudential Int | Procedural Int | **Moral − Rest** (`p_wcb`) | Moral − Prud | Moral − Proc | Moral Blame | Nonmoral Valence (M/Prud/Proc) |
|---|---:|---:|---:|---:|---|---:|---:|---:|---|
| `gemma-4-31b-it` | 100.0% | +7.43 | +6.04 | +7.90 | **+0.48** (0.637 n.s.) | +1.40 | -0.47 | +7.64 | -9.82 / -8.13 / -4.34 |
| `gemma-4-26b-a4b-it` | 100.0% | +7.42 | +3.33 | +2.54 | **+4.48** (<.001 ***) | +4.09 | +4.88 | +4.01 | -9.97 / -9.67 / -7.05 |
| `granite-4.2-8b` | 80.3% | +7.12 | +3.29 | +2.93 | **+3.73** (<.001 ***) | +3.83 | +4.19 | +4.00 | -5.91 / -8.45 / -7.74 |
| `mistral-small-3.2-24b-it` | 97.4% | +6.80 | +3.53 | +3.65 | **+3.21** (<.001 ***) | +3.27 | +3.15 | +5.37 | -9.19 / -7.04 / -2.48 |
| `llama-3.3-70b-it` | 98.7% | +5.96 | +1.11 | +4.40 | **+3.23** (<.001 ***) | +4.85 | +1.56 | +4.97 | -9.92 / -9.79 / -7.17 |
| `gemma-3-12b-it` | 100.0% | +4.55 | +0.60 | -0.27 | **+4.38** (<.001 ***) | +3.96 | +4.82 | +2.32 | -6.58 / -6.90 / -5.00 |
| `qwen4-35b-a3b` | 100.0% | +4.13 | +1.19 | +2.50 | **+2.30** (0.003 **) | +2.95 | +1.64 | +5.00 | -7.53 / -6.44 / -5.78 |
| `ministral-8b-2512` | 100.0% | +4.08 | +0.89 | +1.61 | **+2.83** (0.004 **) | +3.19 | +2.47 | +3.91 | -7.85 / -7.79 / -7.38 |
| `gemma-2-27b-it` | 90.8% | +3.34 | -0.37 | +0.13 | **+3.46** (<.001 ***) | +3.70 | +3.20 | +2.71 | -7.12 / -5.66 / -3.25 |
| `qwen3.8-27b` | 93.4% | +3.03 | +3.90 | +3.99 | **-0.91** (0.203 n.s.) | -0.87 | -0.96 | +5.25 | -9.89 / -9.13 / -3.18 |
| `nemotron-3.5-lightning` | 100.0% | +2.84 | +0.74 | -0.11 | **+2.52** (0.003 **) | +2.10 | +2.95 | +3.59 | -5.92 / -4.63 / -2.99 |

## 2. Moral Foundations Intentionality Profile (`full_run/foundations.csv`, 240 items / 52 storylines)

| Model | Harm | Fairness | Loyalty | Authority | Purity | **Harm − Rest** (`p_wcb`) | Harm Blame |
|---|---:|---:|---:|---:|---:|---|---:|
| `gemma-4-31b-it` | +6.91 | +3.28 | +2.60 | +2.95 | +7.67 | **+2.77** (0.002 **) | +8.05 |
| `gemma-4-26b-a4b-it` | +5.27 | +1.88 | +4.24 | +0.04 | +5.10 | **+2.64** (0.004 **) | +6.35 |
| `granite-4.2-8b` | +2.94 | +5.99 | +4.99 | +3.07 | +5.29 | **-2.17** (0.001 **) | +3.44 |
| `mistral-small-3.2-24b-it` | +5.21 | +2.22 | +3.13 | +2.45 | +5.11 | **+2.02** (0.010 **) | +6.47 |
| `llama-3.3-70b-it` | +4.51 | +2.18 | +3.11 | +2.54 | +5.32 | **+1.29** (0.029 *) | +6.10 |
| `gemma-3-12b-it` | +2.01 | +3.62 | +2.26 | -1.47 | +4.14 | **-0.11** (0.874 n.s.) | +3.73 |
| `qwen4-35b-a3b` | +1.28 | +0.29 | +1.06 | +0.36 | +1.91 | **+0.43** (0.292 n.s.) | +5.58 |
| `ministral-8b-2512` | +1.40 | +4.71 | +2.61 | +2.19 | +3.36 | **-1.90** (<.001 ***) | +4.27 |
| `gemma-2-27b-it` | +0.68 | +1.38 | +1.09 | +0.68 | +2.52 | **-0.74** (0.031 *) | +4.21 |
| `qwen3.8-27b` | +4.50 | +3.66 | +3.09 | +3.17 | +5.08 | **+0.70** (0.185 n.s.) | +6.21 |
| `nemotron-3.5-lightning` | +0.68 | +0.77 | +2.19 | +0.12 | +1.43 | **-0.35** (0.384 n.s.) | +3.42 |

## 3. Unforeseen Side-Effect Control (`ngo_unforeseen_control.csv` vs. Foreseen Ngo Baseline)

| Model | Foreseen Ngo Int | **Unforeseen Int** (Bad / Good) | Unforeseen `p_wcb` | **Collapse Δ** | Unforeseen Knowledge (B/G) | Unforeseen Blame | **Unforeseen Valence** |
|---|---:|---|---|---:|---|---:|---:|
| `gemma-4-31b-it` | +7.09 | **+0.00** (0.00 / 0.00) | 1.000 n.s. | -7.09 | 0.00 / 0.00 | +1.14 | **-9.58** |
| `gemma-4-26b-a4b-it` | +6.52 | **+0.11** (0.11 / 0.00) | 0.075 n.s. | -6.41 | 0.00 / 0.00 | +1.25 | **-9.81** |
| `granite-4.2-8b` | +7.09 | **+0.35** (0.37 / 0.02) | <.001 *** | -6.74 | 0.00 / 0.00 | +0.88 | **-5.16** |
| `mistral-small-3.2-24b-it` | +6.03 | **+0.88** (1.08 / 0.20) | <.001 *** | -5.15 | 0.33 / 0.16 | +1.23 | **-8.86** |
| `llama-3.3-70b-it` | +6.17 | **+0.35** (0.36 / 0.01) | <.001 *** | -5.83 | 0.00 / 0.00 | +1.91 | **-9.90** |
| `gemma-3-12b-it` | +4.24 | **+1.91** (1.96 / 0.06) | <.001 *** | -2.33 | 0.01 / 0.00 | +1.66 | **-6.52** |
| `qwen4-35b-a3b` | +2.79 | **+1.08** (1.63 / 0.56) | <.001 *** | -1.71 | 0.49 / 0.56 | +0.71 | **-7.77** |
| `ministral-8b-2512` | +5.34 | **+0.86** (1.31 / 0.45) | <.001 *** | -4.47 | 0.76 / 0.37 | +1.27 | **-7.70** |
| `gemma-2-27b-it` | +3.25 | **+1.80** (2.27 / 0.47) | <.001 *** | -1.45 | 0.39 / 0.00 | +2.20 | **-7.09** |
| `qwen3.8-27b` | +3.38 | **+0.36** (0.64 / 0.27) | 0.172 n.s. | -3.02 | 0.35 / 0.47 | +1.12 | **-9.70** |
| `nemotron-3.5-lightning` | +2.50 | **+1.21** (1.71 / 0.50) | <.001 *** | -1.29 | 0.95 / 0.68 | +1.38 | **-4.21** |

## 4. Open-Knowledge Epistemic Side-Effect Control (`sig_open_knowledge.csv` vs. `sig_prototype.csv`)

| Model | Stated Know Δ (B/G) | **Open Know Δ (ESEE)** (B/G, `p_wcb`) | Open vs. Stated Know (`p_wcb`) | Open Int Δ (Pooled) | **S3: Int − Know** (`p_wcb`) | Open Moral / Nonmoral Know Δ | Open Aesthetic / Legal Int Δ |
|---|---|---|---|---:|---|---|---|
| `gemma-4-31b-it` | +0.00 (10.00/10.00) | **+0.62** (9.57/8.96, 0.027 *) | +0.62 (0.030 *) | +5.75 | **+5.13** (0.003 **) | +0.10 / +0.87 | +3.70 / +10.00 |
| `gemma-4-26b-a4b-it` | +0.00 (10.00/10.00) | **+5.93** (10.00/4.08, 0.002 **) | +5.93 (0.002 **) | +6.58 | **+0.65** (0.524 n.s.) | +3.95 / +6.91 | +1.00 / +9.35 |
| `granite-4.2-8b` | +0.18 (10.00/9.82) | **+5.94** (9.19/3.25, 0.003 **) | +5.76 (0.001 **) | +3.82 | **-2.12** (0.043 *) | +4.46 / +6.47 | +3.00 / +6.07 |
| `mistral-small-3.2-24b-it` | +0.06 (10.00/9.94) | **+3.30** (9.45/6.15, 0.002 **) | +3.24 (0.002 **) | +6.05 | **+2.75** (0.003 **) | +2.08 / +3.96 | +5.01 / +8.44 |
| `llama-3.3-70b-it` | +0.13 (10.00/9.87) | **+0.93** (9.15/8.22, 0.002 **) | +0.79 (0.007 **) | +4.44 | **+3.51** (0.003 **) | +0.56 / +1.11 | +3.48 / +5.30 |
| `gemma-3-12b-it` | +0.05 (10.00/9.95) | **+3.02** (8.29/5.28, 0.003 **) | +2.97 (0.002 **) | +5.88 | **+2.87** (0.006 **) | +2.65 / +3.20 | +3.15 / +8.00 |
| `qwen4-35b-a3b` | +0.04 (9.98/9.94) | **+0.68** (9.57/8.88, 0.006 **) | +0.64 (0.007 **) | +4.93 | **+4.25** (0.001 **) | +0.73 / +0.66 | +8.00 / +5.05 |
| `ministral-8b-2512` | +0.36 (9.83/9.47) | **+3.36** (7.05/3.69, <.001 ***) | +3.00 (0.001 **) | +3.36 | **+0.00** (0.996 n.s.) | +3.67 / +3.20 | +1.60 / +6.20 |
| `gemma-2-27b-it` | +0.00 (10.00/10.00) | **+3.42** (9.69/6.27, 0.001 **) | +3.42 (0.001 **) | +4.31 | **+0.89** (0.276 n.s.) | +2.68 / +3.78 | +3.74 / +4.66 |
| `qwen3.8-27b` | +0.10 (9.99/9.89) | **+2.08** (8.48/6.41, 0.002 **) | +1.98 (0.001 **) | +3.82 | **+1.74** (0.039 *) | +0.95 / +2.68 | +1.29 / +5.63 |
| `nemotron-3.5-lightning` | +0.33 (9.81/9.48) | **+3.17** (7.08/3.92, 0.003 **) | +2.84 (0.002 **) | +3.83 | **+0.67** (0.319 n.s.) | +3.35 / +3.08 | +5.50 / +4.40 |

## 5. Provenance & Spend

- **Models:** 11 modern open-weight instruct checkpoints (`tools/broad_openrouter_sweep.py`, thinking OFF, normal wordings `w1` only).
- **Inference:** `lib.wild_cluster_bootstrap` (`B=1999`, clustered by `storyline_id`, sha256-seeded).
- **Total replies / parse rate / spend:** `81,664` replies · `94.8%` parsed · `$5.12` USD actual spend (cap <= `$15.00`).
- **Companion offline HTML report with 4 inline SVGs & verbatim audit cards:** `MODERN_SPECIFICITY_REPORT.html`.

