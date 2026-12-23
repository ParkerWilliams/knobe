# Mechanistic Interpretability Note: Does the Knobe Effect Live in a Distinct Layer?

**Date:** 2026-12-21  
**Status:** Synthesis note of committed Phases 1–4 outputs (`fc0ccff`; no new fits)

This short report documents how our mechanistic-interpretability experiments replicate and stress-test Raimondi, Dalbagno & Gabbrielli's localization claim, explains the patching setup in plain terms, and lays out why a single pretrained→finetuned layer cliff should **not** be over-interpreted as a dedicated "Knobe-only module."

---

## 1. Paper Map & Scope

- **Knobe (2003)** (*Analysis*): Original human philosophy paper (CEO / environment vignette) naming the Knobe effect.
- **Ngo et al. (2015)** (*Scientific Reports*): Human psychology paper — **not** an LLM paper. Source of the 40 paired scenarios (80 vignettes) and the broad human baseline where harmful foreseen side effects are rated far more intentional than helpful ones, with blame/praise asymmetric and knowledge roughly matched.
- **Raimondi, Dalbagno & Gabbrielli (2025/2026)** ([arXiv:2510.12229](https://arxiv.org/abs/2510.12229)): The LLM + mechanistic-interpretability paper. Evaluates three pretrained-vs-instruct model families (Gemma-2-9B, Llama-3.1-8B, Mistral-7B-v0.1) on Ngo's 80 items, shows the Knobe effect emerges after finetuning, and uses activation distance plus pretrained→finetuned layer patching to claim the bias localizes to specific layers.

Full citations and links: [REFERENCES.md](REFERENCES.md).

---

## 2. What the Experiment Actually Does (Plain-English Mechanics)

During prompt processing (**prefill**), all prompt tokens move through layers `1..L` in parallel, producing a `[seq_len, d_model]` residual-stream activation table ("working notes") after each layer. No tokens are dropped and no attention heads are ablated; the full model always runs end-to-end.

1. **Observational checks (model untouched):**
   - **Activation distance ($\delta_{\text{raw}}$) & norm-scaled distance ($\delta_{\text{scaled}}$):** At each layer, average the final-token residual vectors for the 40 harmful vs. 40 helpful items and measure the distance between the two averages (dividing by mean residual norm removes artificial depth growth).
   - **Linear probes:** 5-fold storyline-grouped logistic regression predicting harmful vs. helpful from each layer's final-token vector.
   - **What this does *not* show:** Linear separability of `bad` vs. `good` is **not** the Knobe effect. Pretrained Llama, Gemma, and Mistral show essentially zero Knobe effect (`−0.02`, `+0.34`, `−0.08`), yet their `bad`-vs-`good` probes still hit **0.98–1.00 AUROC**.

2. **Causal activation patching (1D splice sweep, $L+1$ runs — not $2^L$ subsets):**
   - Start from the **finetuned (instruct)** model (`slice = -1` is the untouched finetuned baseline; `slice = 0` swaps only the input word embeddings before Layer 1).
   - For each single cut point $k \in \{0, 1, \dots, L\}$, replace Layers `1..k` with the **un-finetuned (pretrained)** model's residual-stream activations for the same prompt, then let the **finetuned** model's Layers `k+1..L` finish normally and output the `0–10` rating:

   ```text
   Prompt --> [Pretrained: Layers 1..k] --handoff--> [Finetuned: Layers k+1..L] --> 0-10 Answer
   ```

   - The outcome metric is **$\Delta\text{EV}$** = `mean(EV on harmful stories) − mean(EV on helpful stories)` over digits `0..10` (positive = classic Knobe effect, near `0` = gone, negative = reversed).
   - **Why bottom-up?** Keeping the **finetuned** model on the output side preserves its `0–10` instruction-following head across the whole sweep so a drop isn't confounded with losing numeric formatting (a **necessity** test). Running top-down (finetuned `1..k` → pretrained `k+1..L`) would test **sufficiency**, but is confounded by pretrained checkpoints failing to follow `0–10` rating instructions reliably.

---

## 3. Core Finding & Critique: General Finetuning Transition vs. "Knobe-Only Layer"

Looking at the full **Llama-3.1-8B (`Answer: ` trailing-space readout)** sweep from [patch_sweep_trspace_llama-3.1-8b.csv](../outputs/raimondi_replication/trspace/patch_sweep_trspace_llama-3.1-8b.csv) reveals why claiming a single "Knobe-only layer" overstates the result:

| Cut Layer (`1..k` un-finetuned) | Intentionality ($\Delta\text{EV}$) | Valence ($\Delta\text{EV}$) | Blame ($\Delta\text{EV}$) | Valid Digit Mass (`0..10`) |
|---:|---:|---:|---:|---:|
| Baseline (`-1`, all finetuned) | `+2.31` | `−9.38` | `+3.39` | `92.6%` |
| **L8** | `+2.17` | `−8.41` | `+3.66` | `93.0%` |
| **L9** | `+1.81` | `−8.36` | `+3.52` | `92.7%` |
| **L10** | `+0.78` | `−7.54` | `+2.96` | `89.6%` |
| **L11** | **`+0.12`** | `−6.72` | `+2.02` | `85.4%` |
| **L12** | `−0.28` | `−5.63` | `+1.34` | `83.0%` |
| **L15** | `−0.35` | `−4.43` | `+0.79` | `83.8%` |
| **L32** (nearly all un-finetuned) | `−0.23` | `−3.13` | `+0.51` | `95.9%` |

**Central critique:** **All three finetuned evaluative judgments — Intentionality, Valence, and Blame — drop together across L9–L15** and then sit completely flat from L16–L32. What the splice cliff mainly exposes is the mid-layer band where instruction/alignment finetuning functionally reshapes high-level evaluative judgments relative to the base model — *not* an isolated "Knobe-only organ."

*(Modest nuance: Intentionality finishes its drop ~2 layers earlier — already 95% gone at L11 while Valence remains at 72% / `−6.72` and Blame at 60% / `+2.02` — before Blame and Valence finish dropping across L11–L15. That is a small timing lead inside a shared evaluative transition, not proof of an independent intentionality circuit.)*

---

## 4. Five Converging Reasons Not to Claim a Single "Knobe Layer"

1. **Co-collapse of Valence & Blame.** In Llama-3.1-8B, all three measures decline across L9–L15. In **Mistral-7B-v0.1** (`Answer: ` readout, [patch_sweep_trspace_mistral-7b-v0.1.csv](../outputs/raimondi_replication/trspace/patch_sweep_trspace_mistral-7b-v0.1.csv)), Intentionality drops from `+0.48` (peak amp `+2.01` at L8) to `+0.001` at L20 while **Blame collapses simultaneously** (`+1.33 → +0.18`).
2. **No consistent layer across architectures.** The drop moves dramatically across families: **L9–L12** in Llama-3.1-8B, **L15–L20** in Mistral-7B-v0.1, and only the final layer **L42** in Gemma-2-9B (`−2.93 → −0.36` trailing space; `−2.95 → −0.10` bare, [patch_sweep_trspace_gemma-2-9b.csv](../outputs/raimondi_replication/trspace/patch_sweep_trspace_gemma-2-9b.csv)).
3. **Readout and coherence caveats (Checks A/B/C):**
   - Unnormalized $\delta_{\text{raw}}$ peaks at the final layer purely from residual-norm growth; norm-scaled $\delta_{\text{scaled}}$ shifts peaks inward (**L16** Llama, **L21** Mistral, **L38** Gemma).
   - **Llama L11/L13** passes Checks A/B/C cleanly (`85.4%` valid digit mass and coherent prose in [coherence_check_c_llama-3.1-8b.json](../outputs/raimondi_replication/coherence_check_c_llama-3.1-8b.json)).
   - **Mistral bare L22** flattens the first-token logit gap (`+0.13 → −0.01`), yet greedy full-text completions **still wrote `10` on all 3 harmful items and `5` on all 3 helpful items** ([coherence_check_c_mistral-7b-v0.1.json](../outputs/raimondi_replication/coherence_check_c_mistral-7b-v0.1.json)).
   - **Gemma** bare first-token logits anti-correlate with parsed text (`r = −0.58`; `r = −0.53` trailing space) because helpful items start with prose (`**Explanation:**...`), and L42 prefill patching leaves greedy text unchanged ([coherence_check_c_gemma-2-9b.json](../outputs/raimondi_replication/coherence_check_c_gemma-2-9b.json)).
4. **Not uniquely moral (Phase 2 cross-arm transfer & nonmoral patching).** Linear probes trained *only* on moral+harm items classify **prudential** and **procedural** vignettes zero-shot at **0.98–1.00 AUROC** in every model tested. Patching Mistral's single Ngo suppression layer (L20) collapses moral (`+1.50 → +0.30`), procedural (`+3.89 → +0.29`), and prudential (`+0.44 → +0.05`) together ([nonmoral_patch_mistral-7b-v0.1.csv](../outputs/raimondi_replication/trspace/nonmoral_patch_mistral-7b-v0.1.csv)).
5. **Decision models exhibit large Knobe effects without a linear steering knob.** All four open-weight decision models show strong Knobe effects (`nemotron-decision-8b` EV `+8.29`, `openjev-flash-9b` `+3.25`, `clef-flash` `+2.44`, `d1-3b` `+1.40`), yet single-direction linear steering produces virtually zero shift (`max |ΔEV| ≤ 0.01`).

---

## 5. Recommended Framing for the Paper

- **What we cleanly replicate:** Raimondi's *behavioral* result (finetuning introduces the Knobe effect across all three families on Ngo's exact 80 items) and a coherent, held-out-validated mid-layer splice drop in Llama-3.1-8B (L11–L13).
- **What we qualify:** That splice cliff should **not** be presented as a dedicated, moral-specific "Knobe module." Valence and Blame transition in the same mid-layer band (L9–L15 in Llama; Blame co-collapses in Mistral), nonmoral arms share the same internal direction (`0.98–1.00` AUROC) and co-collapse under patching, the layer varies across architectures, and first-token logit sweeps alone produce false positives in Mistral and Gemma without Coherence Check C.
- **Full companion reports & tables:** [SPLICE_LOBOTOMY_REPORT.md](SPLICE_LOBOTOMY_REPORT.md) / [SPLICE_LOBOTOMY_REPORT.html](SPLICE_LOBOTOMY_REPORT.html) *(2026-12-22 H200 stress test proving Raimondi's splice collapses safety refusal, IFEval, GSM8K, and ETHICS while ARC-Easy/MMLU stay flat, and refuting single-layer localization 3-for-3 via Single-Block Controls)* · [KNOBE_FULL_STUDY_REPORT.html](KNOBE_FULL_STUDY_REPORT.html) (Phases 1–4 offline HTML report) · [REPORT.md](../outputs/big_table/REPORT.md) (Big Table Markdown summary).
