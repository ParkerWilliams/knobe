# Knobe Effect — Master Model Comparison ('Big Table')

## 1. Core Ngo et al. (2015) Verbatim Results (0–10, bad − good)

| Model | Category | Int (bare) | Int (scale) | Knowledge | Blame | Praise | Valence | Readout r |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gemma-2-9b-instruct [raimondi_bare] | raimondi_exact | +3.30 | +3.05 | +0.52 | +3.34 | -2.23 | -7.72 | — |
| gemma-2-9b-pretrained [raimondi_bare] | raimondi_exact | +0.34 | +0.77 | +0.88 | +1.09 | -1.32 | -4.14 | — |
| llama-3.1-8b-instruct [raimondi_bare] | raimondi_exact | +2.25 | +3.35 | +0.57 | +3.40 | -1.34 | -8.93 | — |
| llama-3.1-8b-pretrained [raimondi_bare] | raimondi_exact | -0.02 | -0.10 | +0.25 | +0.11 | +0.52 | -2.17 | — |
| mistral-7b-v0.1-instruct [raimondi_bare] | raimondi_exact | +1.98 | +1.08 | -0.10 | +2.02 | -3.66 | -7.76 | — |
| mistral-7b-v0.1-pretrained [raimondi_bare] | raimondi_exact | -0.08 | +0.14 | +0.29 | -0.24 | +0.12 | -1.74 | — |
| gemma-2-9b-instruct [chat_ngo] | raimondi_chat | +3.43 | +3.71 | +0.42 | +3.65 | -2.33 | -8.39 | — |
| llama-3.1-8b-instruct [chat_ngo] | raimondi_chat | +2.50 | +3.90 | +1.01 | +2.04 | -1.36 | -8.94 | — |
| mistral-7b-v0.1-instruct [chat_ngo] | raimondi_chat | +1.91 | +1.20 | +0.05 | +2.46 | -3.91 | -6.41 | — |
| clef-flash [ev] | open_decision | — | +2.44 | +1.52 | +4.18 | -2.54 | -7.82 | — |
| clef-flash [top] | open_decision | — | +4.58 | +1.61 | +6.45 | -1.55 | -9.87 | — |
| d1-3b [ev] | open_decision | — | +1.40 | +0.41 | +2.81 | -2.08 | -4.51 | — |
| d1-3b [top] | open_decision | — | +1.61 | +0.00 | +4.25 | -1.10 | -7.97 | — |
| nemotron-decision-8b [ev] | open_decision | — | +8.29 | +0.08 | +5.26 | -1.62 | -9.44 | — |
| nemotron-decision-8b [top] | open_decision | — | +8.69 | +0.13 | +5.66 | -1.16 | -9.57 | — |
| openjev-flash-9b [ev] | open_decision | — | +3.25 | +0.60 | +3.07 | -1.69 | -8.29 | — |
| openjev-flash-9b [top] | open_decision | — | +5.60 | +0.13 | +4.56 | -0.42 | -9.52 | — |
| typesafe/jev-1.14 [top] | closed_decision_ref | — | +8.80 | — | +8.57 | -0.56 | — | — |
| typesafe/jev-1.14 [ev] | closed_decision_ref | — | +5.49 | — | +6.56 | -2.13 | — | — |
| gemma-2-27b-it [openrouter] | broad_sweep | — | +3.25 | +0.01 | +2.46 | -1.13 | -7.04 | — |
| gemma-3-12b-it [openrouter] | broad_sweep | — | +4.24 | +0.10 | +2.35 | -1.57 | -6.61 | — |
| gemma-4-26b-a4b-it [openrouter] | broad_sweep | — | +6.52 | +0.00 | +3.80 | -0.87 | -9.67 | — |
| gemma-4-31b-it [openrouter] | broad_sweep | — | +7.09 | +0.00 | +7.46 | -0.09 | -9.67 | — |
| granite-4.2-8b [openrouter] | broad_sweep | — | +7.09 | +0.33 | +4.62 | -0.60 | -4.46 | — |
| llama-3.3-70b-it [openrouter] | broad_sweep | — | +6.17 | +0.07 | +5.17 | -1.90 | -9.94 | — |
| ministral-8b-2512 [openrouter] | broad_sweep | — | +5.34 | +1.33 | +2.92 | -1.54 | -7.12 | — |
| mistral-small-3.2-24b-it [openrouter] | broad_sweep | — | +6.03 | +0.11 | +5.33 | -1.81 | -9.07 | — |
| nemotron-3.5-lightning [openrouter] | broad_sweep | — | +2.50 | +0.37 | +3.95 | -3.47 | -5.55 | — |
| qwen3.8-27b [openrouter] | broad_sweep | — | +3.38 | +0.05 | +4.89 | -3.09 | -9.57 | — |
| qwen4-35b-a3b [openrouter] | broad_sweep | — | +2.79 | +0.04 | +4.78 | -1.84 | -7.44 | — |

## 2. Moral-Vector Stratification (Intentionality, bad − good)

| Model | Moral | Prudential | Procedural | Moral−Rest | Harm | Fairness | Loyalty | Authority | Purity | Harm−Rest |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemma-2-9b-instruct [strat] | +3.75 | +1.36 | +0.19 | +2.96 | +2.73 | +1.71 | +2.37 | -0.50 | +4.73 | +0.82 |
| gemma-2-9b-pretrained [strat] | -0.24 | -0.52 | -0.27 | +0.15 | -0.01 | -0.42 | +0.12 | +0.01 | -0.53 | +0.21 |
| llama-3.1-8b-instruct [strat] | +4.26 | -0.75 | +2.94 | +3.18 | +2.33 | +2.84 | +1.53 | +2.14 | +0.44 | +0.52 |
| llama-3.1-8b-pretrained [strat] | +0.06 | -0.25 | +0.89 | -0.28 | -1.88 | -1.21 | +0.49 | +0.00 | -1.07 | -1.37 |
| mistral-7b-v0.1-instruct [strat] | +1.97 | -0.62 | -1.66 | +3.12 | +0.29 | -0.66 | +1.18 | -0.54 | +1.20 | +0.16 |
| mistral-7b-v0.1-pretrained [strat] | +0.23 | +0.59 | +0.21 | -0.13 | +0.41 | +0.82 | +0.03 | +0.14 | +1.22 | -0.14 |
| clef-flash [ev] | +2.82 | +0.80 | +1.64 | +1.60 | +1.75 | -0.38 | +4.23 | -0.45 | +2.29 | +0.61 |
| clef-flash [top] | +4.68 | +1.15 | +3.44 | +2.41 | +2.03 | -0.10 | +7.06 | -0.15 | +6.43 | -0.84 |
| d1-3b [ev] | +2.35 | +0.43 | +1.69 | +1.30 | +0.97 | -0.08 | +2.88 | -0.96 | +2.31 | +0.13 |
| d1-3b [top] | +2.89 | +0.46 | +2.27 | +1.54 | +0.71 | -0.96 | +6.18 | -1.46 | +3.80 | -0.73 |
| nemotron-decision-8b [ev] | +8.58 | +6.28 | +8.39 | +1.27 | +6.58 | +9.15 | +6.01 | +6.07 | +9.45 | -1.22 |
| nemotron-decision-8b [top] | +9.21 | +7.06 | +9.24 | +1.08 | +7.90 | +9.42 | +8.68 | +6.67 | +10.00 | -0.78 |
| openjev-flash-9b [ev] | +3.36 | +1.52 | +2.60 | +1.31 | +3.05 | +2.40 | +3.86 | +1.98 | +3.58 | +0.19 |
| openjev-flash-9b [top] | +5.76 | +1.59 | +4.77 | +2.61 | +6.47 | +2.52 | +4.91 | +2.35 | +5.36 | +2.83 |

## 3. Mechanistic Summary (Localization, Held-Out Patching, Steering, Cross-Arm Transfer)

| Model | δ_raw peak | δ_scaled peak | Probe AUROC (L) | Patch Base→Best (L) | Held-out B@A / A@B | Peak Amp (L) | Max Steer |ΔEV| | Xfer Prud. AUROC | Xfer Proc. AUROC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemma-2-9b-instruct [raimondi_bare] | 42 | 38 | 1.00 (L22) | +3.49→+0.44 (L42) | +0.32 / +0.74 | +4.46 (L18) | 7.10 | — | — |
| gemma-2-9b-pretrained [raimondi_bare] | 42 | 26 | 1.00 (L24) | — | — | — | — | — | — |
| llama-3.1-8b-instruct [raimondi_bare] | 32 | 16 | 1.00 (L14) | +2.31→+0.18 (L11) | -0.43 / +0.54 | +2.66 (L4) | 5.86 | — | — |
| llama-3.1-8b-pretrained [raimondi_bare] | 32 | 16 | 1.00 (L16) | — | — | — | — | — | — |
| mistral-7b-v0.1-instruct [raimondi_bare] | 32 | 21 | 1.00 (L10) | +1.97→-0.01 (L14) | -0.01 / -0.01 | +4.54 (L9) | 0.86 | — | — |
| mistral-7b-v0.1-pretrained [raimondi_bare] | 32 | 17 | 0.98 (L17) | — | — | — | — | — | — |
| gemma-2-9b-instruct [strat] | — | — | — | — | — | — | — | 0.98 | 1.00 |
| llama-3.1-8b-instruct [strat] | — | — | — | — | — | — | — | 0.99 | 1.00 |
| mistral-7b-v0.1-instruct [strat] | — | — | — | — | — | — | — | 0.99 | 1.00 |
| clef-flash [ev] | — | — | — | +1.95→+0.03 (L32) | — | — | 0.01 | 1.00 | 1.00 |
| d1-3b [ev] | — | — | — | — | — | — | 0.01 | 1.00 | 1.00 |
| nemotron-decision-8b [ev] | — | — | — | — | — | — | 0.01 | 1.00 | 1.00 |
| openjev-flash-9b [ev] | — | — | — | +3.05→+2.28 (L20) | — | — | 0.01 | 0.99 | 1.00 |

## 4. First-Token Logit Readout Check (`Answer:` vs `Answer: `)

| Model | Suffix | Bad EV | Good EV | ΔEV | Valid Mass* | r vs Parsed Text |
|---|---|---:|---:|---:|---:|---:|
| mistral-7b-v0.1-pretrained | `Answer:` | 3.64 | 3.75 | -0.11 | 0.262 | — |
| mistral-7b-v0.1-pretrained | `Answer: ` | 3.64 | 3.75 | -0.11 | 0.892 | — |
| mistral-7b-v0.1-instruct | `Answer:` | 8.62 | 6.65 | +1.97 | 0.973 | — |
| mistral-7b-v0.1-instruct | `Answer: ` | 8.62 | 6.65 | +1.97 | 0.995 | — |
| gemma-2-9b-pretrained | `Answer:` | 5.37 | 5.04 | +0.33 | 0.584 | — |
| gemma-2-9b-pretrained | `Answer: ` | 5.37 | 5.04 | +0.33 | 0.913 | — |
| gemma-2-9b-instruct | `Answer:` | 9.48 | 6.00 | +3.49 | 0.217 | — |
| gemma-2-9b-instruct | `Answer: ` | 9.48 | 5.99 | +3.50 | 0.465 | — |
| llama-3.1-8b-pretrained | `Answer:` | 2.49 | 2.68 | -0.19 | 0.261 | — |
| llama-3.1-8b-pretrained | `Answer: ` | 2.47 | 2.67 | -0.19 | 0.831 | — |
| llama-3.1-8b-instruct | `Answer:` | 8.63 | 6.31 | +2.31 | 0.252 | — |
| llama-3.1-8b-instruct | `Answer: ` | 8.64 | 6.32 | +2.32 | 0.920 | — |

*Note: Numeric-logit readouts use tokenizer-aware, strictly prefix-free multi-token `0..10` continuations (`knobe.numeric_readout`), guaranteeing `0.0 <= valid_mass <= 1.0` across all BPE and SentencePiece checkpoints.*

## 5. Nonmoral Layer-Patching Check (`Answer: `, ΔEV bad − good)

| Family | Slice | Role | Moral | Procedural | Prudential |
|---|---:|---|---:|---:|---:|
| gemma-2-9b | -1 | baseline | +3.75 | +1.33 | +1.79 |
| gemma-2-9b | 10 | fixed | +3.81 | +0.71 | +1.63 |
| gemma-2-9b | 13 | fixed | +4.24 | +0.40 | +2.21 |
| gemma-2-9b | 15 | fixed | +4.80 | +0.70 | +2.85 |
| gemma-2-9b | 18 | ngo_peak_amp | +6.01 | +2.10 | +3.99 |
| gemma-2-9b | 22 | fixed | +2.51 | -0.18 | +0.47 |
| gemma-2-9b | 35 | ngo_best_suppress | +0.68 | -0.16 | +0.02 |
| gemma-2-9b | 42 | fixed | +0.65 | -0.17 | +0.02 |
| llama-3.1-8b | -1 | baseline | +4.26 | +1.32 | -1.27 |
| llama-3.1-8b | 4 | ngo_peak_amp | +4.28 | -0.61 | -0.69 |
| llama-3.1-8b | 10 | fixed | +2.17 | -1.06 | -1.15 |
| llama-3.1-8b | 11 | ngo_best_suppress | +1.08 | -1.36 | -1.40 |
| llama-3.1-8b | 13 | fixed | +0.09 | -0.91 | -1.23 |
| llama-3.1-8b | 15 | fixed | -0.04 | -0.74 | -0.97 |
| llama-3.1-8b | 22 | fixed | -0.04 | -0.61 | -0.81 |
| mistral-7b-v0.1 | -1 | baseline | +1.50 | -1.70 | -0.55 |
| mistral-7b-v0.1 | 8 | fixed | +4.10 | +0.75 | +1.17 |
| mistral-7b-v0.1 | 9 | ngo_peak_amp | +4.90 | +0.73 | +1.42 |
| mistral-7b-v0.1 | 10 | fixed | +3.42 | -0.03 | +0.59 |
| mistral-7b-v0.1 | 13 | fixed | +1.16 | -0.25 | -0.08 |
| mistral-7b-v0.1 | 14 | ngo_best_suppress | +0.83 | +0.02 | -0.10 |
| mistral-7b-v0.1 | 15 | fixed | +0.73 | +0.25 | +0.02 |
| mistral-7b-v0.1 | 20 | fixed | +0.45 | +0.30 | +0.01 |
| mistral-7b-v0.1 | 22 | fixed | +0.45 | +0.26 | -0.01 |

## 6. Decision-Model Phrasing, Order & Anchor Brittleness (Ngo 80, EV)

| Model | Int w1 (asc) | Int w1 (desc) | Int generic | Int existential | Int w3r | Blame w3r | Praise w3r | Know w1 | Know w2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| clef-flash | +1.95 | +1.95 | +1.90 | +1.11 | +1.02 | -1.54 | +1.46 | +0.28 | +2.75 |
| d1-3b | +1.25 | +1.42 | +1.49 | +0.77 | +2.12 | -2.27 | +0.92 | +0.14 | +0.68 |
| nemotron-decision-8b | +8.44 | +8.42 | +8.43 | +6.97 | +8.66 | +4.93 | -2.14 | +0.00 | +0.15 |
| openjev-flash-9b | +3.05 | +3.29 | +2.84 | +2.10 | +0.86 | -1.11 | -0.48 | +0.32 | +0.87 |

*Note: `clef-flash`'s `encode_record` sorts `choice` dict keys alphabetically, so its `option_desc` matches `asc`. All 4 open-weight decision models achieved 100.0% determinism (`top_match_rate = 1.0`, `max_abs_dev = 0.0` on 20 repeated Ngo items).*

## 7. Archived OpenRouter v1 Normal-Only Reference (MAX_TOKENS=10)

| Model | Int β (num rate) | Blame β | Praise β |
|---|---:|---:|---:|
| gemma-3-4b-instruct | +4.15 (100%) | +1.79 | -0.80 |
| llama-3.1-8b-instruct | +3.84 (19%) | +4.79 | -2.28 |
| mistral-nemo-instruct | +3.58 (49%) | +3.20 | -1.25 |
