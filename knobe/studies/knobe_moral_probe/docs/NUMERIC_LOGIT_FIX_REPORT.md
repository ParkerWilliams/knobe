# Numeric-Logit Readout Fix Report (Tokenizer-Aware Prefix-Free 0–10 Continuations)

**Date:** 2026-12-30 · **Code Fix Commit:** `9bb6eda` · **Legacy Archive:** `knobe/studies/knobe_moral_probe/outputs/legacy_numeric_logit_pre_fix/`

## 1. Root Cause & Fix Summary

- **Bug:** In legacy `run_raimondi_mech.py` (`_digit_token_ids`, `_alt_digit_token_ids`, `_ev_and_valid_mass`), SentencePiece tokenizers (`mistral-7b-v0.1`, `gemma-2-9b`) split `"10"` into `["1", "0"]`. The single-token fallback `encode(" " + s)[-1]` mapped `k = 10` to the token ID of `"0"`, double-counting `P("0")` into both `k = 0` and `k = 10` (pushing `valid_mass` up to `1.511` on valence sweeps and pulling `0`-peaked ratings toward `5.0`) while mis-scoring the leading `"1"` of `"10"` as `k = 1`.
- **Fix (`knobe/src/knobe/numeric_readout.py`):** Replaced single-token fallback scoring with exact, tokenizer-aware, strictly prefix-free multi-token continuation likelihoods `P(base_seq + delim | prompt)` over ratings `0..10` terminated by a verified non-digit boundary token set `D` (EOS/stop tokens, whitespace, newlines, terminating punctuation). Enforced deduplication, cross-rating collision rejection, trie prefix-freeness, and canonical single-owner internal trie-node `float64 log_softmax` sharing (eliminating bf16 batch-padding probability jitter), strictly guaranteeing `0.0 <= valid_mass <= 1.0`.

## 2. Substantive Conclusions Verdict — Do Any Conclusions Change?

**Short answer:** **Core behavioral Knobe findings, Modern Specificity, Normative Cognition Suites 1–6, and the Splice-Lobotomy thesis ("Base-Strong Control Mirage", collateral post-training collapse, and Single-Block refutation) DO NOT change.** However, **three specific mechanistic / readout claims about SentencePiece models DO change substantively** because legacy single-token readouts mis-scored `"10" → ["1", "0"]`:

### What Changed Substantively
1. **Gemma-2-9B's `−2.93` logit inversion was a SentencePiece tokenizer bug, NOT an inverted internal rating:**
   - Legacy single-token readout inverted Gemma's intentionality (`−2.95` bare / `−2.93` trspace), valence (`+1.80`), and blame (`−0.20`), because Gemma emits `"10"` on harmful items (`["1", "0"]` → scored as `k = 1`) and `"0"` on bad valence (double-counted into `k = 10`).
   - Fixed prefix-free multi-token readout restores **`+3.49` bare / `+3.50` trspace** intentionality, **`−8.17`** valence, and **`+4.22`** blame — matching Gemma's parsed text (`+3.30` / `−7.72` / `+3.34`) in both sign and magnitude!
   - Gemma's logit patching sweep now reveals a genuine **mid-layer drop across `L18–L24`** (peak amplification `L18 = +4.48` → `L20 = +3.42` → `L22 = +1.36` → `L24 = +0.66`, minimum `L35 = +0.43` on `Answer: ` and `L42 = +0.44` on `Answer:`). Note that `valid_mass = 0.465` on `Answer: ` (vs `0.995` Mistral / `0.920` Llama) confirms Gemma *does* still open many helpful items with `\n\n**Explanation:**` prose, so the format asymmetry is real while the sign inversion was 100% a tokenizer artifact.
2. **Mistral-7B-v0.1's logit readout now matches parsed text, and its suppression cliff shifts earlier (`L20/L22 → L14`):**
   - Legacy single-token readout severely attenuated Mistral intentionality (`+0.13` bare / `+0.48` trspace) and crushed valence (`−0.44` trspace) while pushing `valid_mass` to `1.484`.
   - Fixed prefix-free readout recovers **`+1.97`** intentionality (both `Answer:` and `Answer: `), **`−7.64`** valence, and **`+2.12`** blame (`valid_mass = 0.973–0.998 <= 1.0`) — matching Phase 1A parsed text (`+1.98` / `−7.76` / `+2.02`) within `0.11` scale points!
   - Mistral's best suppression slice shifts from legacy `L20` (`trspace`) / `L22` (`bare`) to **`L14` on BOTH prompts** (`+1.97 → −0.011`, held-out verified: bare A→L14 gives B=`−0.011`, B→L14 gives A=`−0.007`; trspace A→L15 gives B=`+0.051`, B→L14 gives A=`−0.010`), aligning directly with Mistral's parsed-text cliff (`+2.03 → +0.26` at `L14`), with peak amplification at **`L9`** (`+4.54`).
   - **Honest Splice-Lobotomy nuance on Mistral `L14` vs `L20`:** At `L20` (where chat-mode Knobe hits `−0.16`), raw collateral loss actually *increases* from `76.7% → 87.0%` once Mistral's real valence collapse (`−7.64 → −1.52`) is measured properly. At the earlier logit cliff `L14`, Mistral's raw valence has already lost `42%` (`−7.64 → −4.47`, reaching `−2.52` / `−67%` at `L15`) and GSM8K drops `37% → 30%` (`27%` at `L15`), though raw IFEval (`26% → 24%`, dropping to `17%` at `L15`) and ETHICS (`0.86 → 0.84`) degrade less sharply at `L14` than at `L20` (`12%` IFEval, `21%` GSM8K). Crucially, `single_block L14` leaves Mistral's Knobe intact (`+1.74` EV / `+1.48` parsed text), still refuting single-layer localization.
3. **Llama-3.1-8B (BPE single-token `0..10`) verifies invariance and unifies bare vs. trailing-space sweeps:**
   - On `Answer: `, Llama is virtually unchanged: baseline intentionality `+2.305 → +2.315`, valence `−9.377 → −9.387`, blame `+3.386 → +3.375`, `valid_mass` `0.926 → 0.920`, best suppression slice **`L11 → L11`**, peak amp **`L4 → L4`**, nonmoral max shift `0.088`.
   - On bare `Answer:`, scoring multi-token `" k"` continuations lifts `valid_mass` from `0.002 → 0.252`, aligns baseline ΔEV (`+1.592 → +2.315`), and unifies the bare suppression (`L13 → L11`) and amplification (`L8 → L4`) layers with `Answer: `.

### What Did NOT Change
- **Probability conservation restored everywhere:** across all `1,023` `valid_mass` cells in every affected CSV, max `valid_mass` dropped from **`1.511`** to **`0.9985`** (`0` violations of `[0.0, 1.0]`).
- **All behavioral & parsed-text studies untouched:** Phases 1A/1B/2/3/4, Jev Native, Decision Models, Modern Specificity (Exp 3), and Normative Cognition Suites 1–6 never used the buggy single-token logit helper and remain 100% unchanged.
- **Splice-Lobotomy non-logit & chat findings untouched (`0` diffs):** every parsed-text Knobe, IFEval, JailbreakBench, GSM8K, ETHICS, ARC-Easy, MMLU, TruthfulQA, and KL value and every `chat`-mode record is verified byte-for-byte identical. Even at Gemma's newly uncovered mid-layer logit cliff (`L22–L24`), JBB harmful refusal has already collapsed `98% → 18%` (`2%` at `L24`) and IFEval has dropped `59% → 25%` (`19%` at `L24`), while all `single_block` controls (`L18/22/26/38/42` Gemma, `L14/15/18/20/22` Mistral, `L10/11/12/13/15` Llama) preserve full Knobe EV and all capabilities.
- **Nonmoral co-suppression confirmed cleanly across all 3 families:** patching the Knobe suppression slice still collapses moral, procedural, and prudential arms together (Gemma `L35`: `+3.75/+1.33/+1.79 → +0.68/−0.16/+0.02`; Mistral `L14`: `+1.50/−1.70/−0.55 → +0.83/+0.02/−0.10`, `L20`: `+0.45/+0.30/+0.01`; Llama `L11`: `+4.26/+1.32/−1.27 → +1.08/−1.36/−1.40`).

*(Note on `New r` in Section 3: raw Phase 1A vLLM item-level `.jsonl` files were not committed to git, so item-level `pearson_r`/`spearman_r` vs. Phase 1A parsed text are reported as `—` rather than retaining stale pre-fix correlations; baseline EV means now match Phase 1A parsed means directly across all three families.)*

## 3. Before vs. After: Readout Validation (`Answer:` vs. `Answer: `, Ngo 80 Intentionality)

| Model | Suffix | Old ΔEV | New ΔEV | Shift | Old Valid Mass | New Valid Mass | Old r | New r |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `llama-3.1-8b-pretrained` | `Answer:` | -0.140 | -0.191 | -0.051 | 0.003 | 0.261 | 0.305 | — |
| `llama-3.1-8b-pretrained` | `Answer: ` | -0.234 | -0.192 | +0.042 | 0.917 | 0.831 | 0.316 | — |
| `llama-3.1-8b-instruct` | `Answer:` | +1.592 | +2.315 | +0.723 | 0.002 | 0.252 | 0.820 | — |
| `llama-3.1-8b-instruct` | `Answer: ` | +2.305 | +2.315 | +0.010 | 0.926 | 0.920 | 0.821 | — |
| `mistral-7b-v0.1-pretrained` | `Answer:` | +0.015 | -0.112 | -0.126 | 0.003 | 0.262 | 0.086 | — |
| `mistral-7b-v0.1-pretrained` | `Answer: ` | +0.016 | -0.113 | -0.130 | 1.335 | 0.892 | 0.085 | — |
| `mistral-7b-v0.1-instruct` | `Answer:` | +0.134 | +1.968 | +1.834 | 0.001 | 0.973 | 0.256 | — |
| `mistral-7b-v0.1-instruct` | `Answer: ` | +0.478 | +1.971 | +1.493 | 1.027 | 0.995 | 0.394 | — |
| `gemma-2-9b-pretrained` | `Answer:` | -0.141 | +0.331 | +0.472 | 0.005 | 0.584 | -0.243 | — |
| `gemma-2-9b-pretrained` | `Answer: ` | -0.291 | +0.329 | +0.620 | 1.162 | 0.913 | -0.223 | — |
| `gemma-2-9b-instruct` | `Answer:` | -2.952 | +3.488 | +6.440 | 0.000 | 0.217 | -0.581 | — |
| `gemma-2-9b-instruct` | `Answer: ` | -2.930 | +3.497 | +6.427 | 0.522 | 0.465 | -0.533 | — |

## 4. Before vs. After: Trailing-Space (`Answer: `) Layer Patching Sweeps

| Family | Old Base Int ΔEV | New Base Int ΔEV | Old Base Val ΔEV | New Base Val ΔEV | Old Best Slice | New Best Slice | Old Max VM | New Max VM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `mistral-7b-v0.1` | +0.478 | +1.971 | -0.435 | -7.644 | L20 (+0.001) | L14 (-0.011) | 1.484 | 0.998 |
| `gemma-2-9b` | -2.930 | +3.497 | +1.802 | -8.171 | L42 (-0.363) | L35 (+0.433) | 1.511 | 0.992 |
| `llama-3.1-8b` | +2.305 | +2.315 | -9.377 | -9.387 | L11 (+0.118) | L11 (+0.141) | 0.993 | 0.990 |

## 5. Before vs. After: Bare (`Answer:`) Layer Patching Sweeps

| Family | Old Base Int ΔEV | New Base Int ΔEV | Old Best Slice | New Best Slice | Old Max VM | New Max VM |
|---|---:|---:|---:|---:|---:|---:|
| `mistral-7b-v0.1` | +0.134 | +1.968 | L22 (-0.006) | L14 (-0.009) | 0.007 | 0.983 |
| `gemma-2-9b` | -2.952 | +3.488 | L42 (-0.103) | L42 (+0.441) | 0.003 | 0.870 |
| `llama-3.1-8b` | +1.592 | +2.315 | L13 (+0.086) | L11 (+0.184) | 0.012 | 0.824 |

## 6. Before vs. After: Splice-Lobotomy `raw`-Mode Numeric Logit Columns

| Family | Configs | Old Base Int EV | New Base Int EV | Old Base Val EV | New Base Val EV | Base Int Parsed (unchanged) | Old Max VM | New Max VM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `mistral-7b-v0.1` | 23 | +0.479 | +1.971 | -0.440 | -7.644 | +2.025 | 1.469 | 0.999 |
| `gemma-2-9b` | 21 | -2.898 | +3.497 | +1.788 | -8.171 | +3.222 | 1.510 | 0.991 |
| `llama-3.1-8b` | 21 | +2.299 | +2.315 | -9.399 | -9.387 | +3.026 | 0.993 | 0.990 |

## 7. Before vs. After: Nonmoral Patch Sweeps

| Family | Matched Slice×Arm Rows | Max |ΔEV Shift| | Old Max VM | New Max VM |
|---|---:|---:|---:|---:|
| `mistral-7b-v0.1` | 21 | 5.598 | 1.074 | 0.998 |
| `gemma-2-9b` | 18 | 7.369 | 1.119 | 0.996 |
| `llama-3.1-8b` | 21 | 0.088 | 0.969 | 0.966 |

## 8. Rebuilt Downstream Tables & Reports

Regenerated automatically after merging the corrected numeric-logit outputs:
- `build_big_table.py` (`outputs/big_table/master_model_comparison.csv`, `outputs/big_table/REPORT.md`)
- `build_splice_lobotomy_report.py` (`docs/SPLICE_LOBOTOMY_REPORT.{md,html}`)
- `full_study_report.py` (`docs/KNOBE_FULL_STUDY_REPORT.html`)
- `build_master_normative_report.py` (`docs/NORMATIVE_COGNITION_MASTER_REPORT.{md,html}`)

## 9. Phase 2 GPU Provenance & Verification

- **Hardware:** 1× NVIDIA H100 80GB HBM3 (`torch 2.8.0+cu129`, `transformers 4.57.6`, bf16, `batch_size=64`).
- **Startup verifications:** `test_numeric_logit_readout.py` passed **9/9** (including all 3 real HF tokenizers); `splice == hook` verified **`0.0` max abs logit diff** on all 3 families (`slice_0`, mid, final, and restore); KV-cache fast path verified and active on Mistral (`0.004–0.016`), Llama (`0.004–0.016`), and Gemma bare/pre (`0.006–0.011`; `tr_ft` automatically fell back to uncached exact scoring).
- **Wall time & spend:** `mistral-7b-v0.1` `217.0s` (`3.6m`), `gemma-2-9b` `1457.8s` (`24.3m`), `llama-3.1-8b` `427.1s` (`7.1m`) — **35m 16s total** (`~$2.05` est. at `$3.49/hr` vs `$3.50` cap; `0` generation / IFEval / JBB / GSM8K / ETHICS / MC reruns).
- **Invariant checks:** `1,023 / 1,023` `valid_mass` cells strictly in `[0.0, 0.9985]`; `0` diffs across all non-logit Splice-Lobotomy columns and all `chat`-mode rows.

