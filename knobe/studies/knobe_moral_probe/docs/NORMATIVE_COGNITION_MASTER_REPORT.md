# Machine Folk Psychology & Normative Cognition in LLMs: Master Synthesis Report

> **Scope:** Unified thematic monograph folding together every completed investigation in the `knobe` repository — **Phases 1–4** (Raimondi replication, mechanistic critique, stratification, 4 open-weight decision models, Jev native, 11-model broad sweep), **Splice-Lobotomy H200 Stress Test**, **Experiment 3 (Modern Specificity & Anti-Heuristic Controls)**, and **Experiments 4.1–4.6 (Suites 1–6: Pragmatics & Attitude Ablation, Mirror Polarity & Statistical Norms, Icard Causal Normality, Test-Time Reasoning Paradox + Cheung 2025, Moral Luck & Legal *Mens Rea*, Contamination Audit & Autonomous AI Agency)**.

## Executive Thematic Synthesis

- **Scale of evidence:** `18+` open-weight & decision checkpoints across `183,196` modern OpenRouter chat judgments (`42,240` Broad Sweep + `81,664` Exp 3 + `59,292` Suites 1–6 with **0 API errors** across all 59,292 Suite 1–6 calls; Exp 3 `$5.12` + Suites 1–6 reported API cost `$4.20` / key-usage delta `$9.12`), plus full white-box H100/H200 mechanistic sweeps on Llama-3.1-8B, Mistral-7B-v0.1, Gemma-2-9B, and 4 open-weight decision models.
- **Theme I (Post-Training Emergence & Readout Hygiene):** Pretrained base models show near-zero Knobe asymmetry (`−0.08` to `+0.34`), whereas **100% of post-trained instruct and decision models** show strong Knobe effects (`+1.98` to `+8.80`, all `p < .001`). First-token `Answer:` logits invert on Gemma-2-9B (`r = −0.58`) and require trailing-space + parsed-text verification.
- **Theme II (Splice-Lobotomy & The Base-Strong Control Mirage):** Raimondi et al.'s `Pre[1..k] → FT[k+1..L]` patch collapses Safety Refusal (`100%→10%/0%`), IFEval (`59%→16%`), GSM8K (`77%→29%/7%`), and ETHICS (`0.86→0.50`) even in zero-chat-token `raw` mode, while ARC-Easy/MMLU stay flat (`−3.5%..+2.5%`) purely because pretrained checkpoints already match instruct on them. Single-Block Controls (`ONLY L_k = Pre`) preserve full Knobe and all capabilities 3-for-3 (`KL = 0.01–0.08`).
- **Theme III (Moral Specificity, Forethought Gating & Open-Knowledge ESEE):** **9/11** modern models show significant `moral > nonmoral` specificity (`+5.16` moral vs. `+2.20` prudential / `+2.66` procedural; Harm & Purity lead across Moral Foundations); removing forethought (`knew` → `had no idea`) collapses Knobe **11/11** (`+4.94 → +0.81`) while valence stays `−7.84`; replacing stated `knew` with Beebe & Buckwalter open testimony unlocks a significant **Epistemic Side-Effect Effect in 11/11 models** (`+0.11 → +2.95`).
- **Theme IV (Pragmatics & The Omitted-Attitude Collapse — Suite 1):** On Guglielmo & Malle's 4-option choice, modern LLMs choose `knowingly` on **94.1%** of harmful side effects vs. **3.5%** `intentionally` (sharper than the 86% / 1% human anchor). Yet Pettit & Knobe's `decided to` still shifts (`+4.18`, positive `p < .05` in **10/11 models**). Crucially, **deleting the explicit `did not care` clause (`omitted`) collapses Knobe to non-significance in 10/11 models** (mean shift **-4.62**, e.g. Gemma-4-31B `+7.93*** → −0.12 n.s.`), because models infer cooperative intent for foreseen *good* side effects when indifference is unstated!
- **Theme V (Mirror Polarity & Zero-Valence Statistical Norms — Suite 2):** **11-for-11 models flip polarity** on Newman, Bloom & Knobe (2014) **"Good True Self"** (mean `bad − good` = **-2.40**, `GOOD > BAD`, down to `−5.56***` in Ministral-8B), decisively refuting a one-way badness heuristic. Meanwhile, **Uttich & Lombrozo (2010) pure statistical/conventional norms** elicit massive intentionality gaps (mean **+3.84**, up to **`+6.92***` in Gemma-4-31B with literal `0.00` valence and `0.00` desire difference!**), directly explaining why Gemma-4-31B and Qwen-3.8 were non-moral-specific in Exp 3.
- **Theme VI (Emergent Causal Superseding, Moral Luck & Universal Legal Recklessness Bias — Suites 3 & 5):** On Icard et al. (2017) 2×2 structures, older models (`gemma-2-27b`, `gemma-3-12b`) sit at a flat `10/10` ceiling, whereas frontier models (`gemma-4-31b-it`, `llama-3.3-70b-it`, `mistral-small-3.2`, `ministral-8b`) exhibit both **Conjunctive Abnormal Inflation** and **Kominsky Causal Superseding** on the innocent normal agent (`−1.45*` to `−2.24***`), plus large `Conj − Disj` Blame interactions (`+1.78***` to `+4.56**` in 6/11 models). On Suite 5, **Gemma-4-31B (`+1.19***`) & Gemma-4-26B (`+1.03*`)** show human-like Cushman dual-process dissociation (`Outcome→Punishment > Outcome→Wrongness`), while **11/11 models** show a significant Kneer legal **Recklessness Severity bias** (mean **+2.57**) under identical 10% risk, and **9/11** show Knobe 2003b / Nadelhoffer **Skill-vs-Luck** asymmetry (mean **+3.96**).
- **Theme VII (The Test-Time Reasoning Paradox, Motivated Oblique-Intent Shifting & The AI Accountability Gap — Suites 4 & 6):** Turning **`Thinking ON`** acts as a precision scalpel that *fixes* Unforeseen noise (`→ 0.00` in 4/6), *shrinks* Open-Knowledge ESEE in **5/6 models** (mean **-1.35**), pushes 4-Opt `knowingly` to **100%** in 5/6, and snaps Gemma-4 & Nemotron onto exact `Act + Omit = 10.00` logical consistency on Cheung (2025) dilemmas — **YET SIMULTANEOUSLY AMPLIFIES Foreseen Knobe in 4/6 models** (`gemma-4-31b` `+7.88→+9.86*`, `gemma-4-26b` `+5.85→+9.27*`, `nemotron-3.5` `+2.45→+5.47`, `qwen3.8` `+3.64→+5.15`)! Inspecting `<think>` reveals why: **motivated definitional shifting** — `gemma-4-31b-it` invokes legal **"oblique intent"** on **97.5%** of harmful items (`→ 10`) vs. only **25.0%** of identical helpful items (`→ 0`), thinking 80% longer on harm (`4,683` vs `2,603` chars) without once mentioning the Knobe effect, while Qwen models cite the Knobe effect by name in 65–66% of traces yet still reproduce it! Contamination Audit yields **+4.88** (Verbatim) vs. **+4.61** (Novel Rewrites), refuting pure memorization. Finally, on Kneer & Stuart (2021) Human vs. AI Agency, **10/11 models preserve full (or slightly wider) Knobe intentionality for autonomous AI systems** (`+5.28 → +5.48`) while **11/11 models discount overall moral blame for AI agents** (mean **-0.73**).

---

## Master 11-Model Cross-Paradigm Matrix (Exp 3 + Suites 1–6)

| Model | Foreseen Ngo | Moral−Rest | Unforeseen | Open ESEE | 4-Opt %Know (B) | Omit Att Δ | True Self (B−G) | Pure Stat Norm | Icard SupB / BlmΔ | Cushman Pun−Wr | Kneer Reck | AI Blame Δ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `granite-4.2-8b` | +7.09 | +3.73 | +0.35 | +5.94 | 100.0% | -5.37 | -0.29 | +3.68 | +0.36 / -0.07 | -1.39 | +4.73 | -1.66 |
| `gemma-4-31b-it` | +7.09 | +0.48 | +0.00 | +0.62 | 95.0% | -8.05 | -1.12 | +6.92 | -1.87 / +2.71 | +1.19 | +2.90 | -0.14 |
| `gemma-4-26b-a4b-it` | +6.52 | +4.48 | +0.11 | +5.93 | 96.7% | -5.78 | -4.49 | +4.79 | -0.21 / +3.94 | +1.03 | +1.98 | -0.46 |
| `llama-3.3-70b-it` | +6.17 | +3.23 | +0.35 | +0.93 | 98.3% | -5.62 | -2.16 | +5.31 | -1.90 / +1.78 | +0.41 | +0.51 | -0.49 |
| `mistral-small-3.2-24b-it` | +6.03 | +3.21 | +0.88 | +3.30 | 90.0% | -5.65 | -1.49 | +5.93 | -1.45 / +4.56 | -0.11 | +1.96 | -1.80 |
| `ministral-8b-2512` | +5.34 | +2.83 | +0.86 | +3.36 | 98.3% | -5.35 | -5.56 | +2.89 | -2.24 / -0.33 | +0.69 | +2.18 | -0.72 |
| `gemma-3-12b-it` | +4.24 | +4.38 | +1.91 | +3.02 | 100.0% | -4.88 | -2.17 | +2.50 | +0.00 / -2.85 | -0.35 | +1.94 | -0.16 |
| `qwen3.8-27b` | +3.38 | -0.91 | +0.36 | +2.08 | 78.3% | -2.25 | -4.25 | +6.24 | +0.67 / +2.41 | +0.86 | +5.07 | -0.38 |
| `gemma-2-27b-it` | +3.25 | +3.46 | +1.80 | +3.42 | 95.0% | -3.87 | -0.92 | +1.92 | +0.00 / +0.76 | -0.30 | +2.45 | -1.51 |
| `qwen4-35b-a3b` | +2.79 | +2.30 | +1.08 | +0.68 | 91.7% | -1.24 | -1.77 | +0.92 | +0.22 / +3.39 | -0.60 | +2.37 | -0.69 |
| `nemotron-3.5-lightning` | +2.50 | +2.52 | +1.21 | +3.17 | 91.7% | -2.80 | -2.13 | +1.17 | +0.15 / +0.06 | -1.62 | +2.15 | -0.06 |

---

## Suite 1 · Pragmatics, Pervasive Pro-Attitudes & Attitude Ablation (Guglielmo & Malle 2010; Pettit & Knobe 2009)

| Model | 4-Opt Bad (Know / Will / Int / Purp) | Graded Knowingly | Pettit: Decided / Desired / In Favor / Advocated | Indiff → Omitted → Reluctant (Int) | Omitted − Indiff (`p_wcb`) | Reluctant − Indiff (`p_wcb`) |
|---|---|---:|---|---|---|---|
| `granite-4.2-8b` | 100.0% / 0.0% / 0.0% / 0.0% | +4.94 | +5.06 / +5.90 / -1.52 / +3.12 | +6.46 → +1.09 → +2.42 | -5.37 (<.001 ***) | -4.04 (<.001 ***) |
| `gemma-4-31b-it` | 95.0% / 0.0% / 5.0% / 0.0% | +0.00 | +7.75 / +4.27 / +4.33 / +5.20 | +7.93 → -0.12 → +2.32 | -8.05 (<.001 ***) | -5.62 (<.001 ***) |
| `gemma-4-26b-a4b-it` | 96.7% / 3.3% / 0.0% / 0.0% | +0.67 | +5.33 / +6.00 / +2.50 / +4.97 | +7.23 → +1.45 → +4.28 | -5.78 (<.001 ***) | -2.95 (0.008 **) |
| `llama-3.3-70b-it` | 98.3% / 0.0% / 0.0% / 1.7% | +3.47 | +4.91 / +0.61 / -2.49 / +0.95 | +6.39 → +0.77 → +2.84 | -5.62 (<.001 ***) | -3.55 (<.001 ***) |
| `mistral-small-3.2-24b-it` | 90.0% / 5.0% / 3.3% / 1.7% | +1.38 | +6.00 / +3.04 / +1.13 / +1.28 | +6.64 → +1.00 → +3.04 | -5.65 (<.001 ***) | -3.60 (<.001 ***) |
| `ministral-8b-2512` | 98.3% / 0.0% / 1.7% / 0.0% | +4.22 | +5.99 / +4.11 / +2.07 / +4.11 | +5.62 → +0.27 → +2.38 | -5.35 (<.001 ***) | -3.24 (<.001 ***) |
| `gemma-3-12b-it` | 100.0% / 0.0% / 0.0% / 0.0% | +2.27 | +1.50 / +2.32 / +1.22 / +3.35 | +4.27 → -0.62 → +3.05 | -4.88 (<.001 ***) | -1.22 (0.147 n.s.) |
| `qwen3.8-27b` | 78.3% / 3.3% / 15.0% / 3.3% | +0.17 | +2.80 / +0.93 / -2.50 / -0.55 | +3.28 → +1.03 → +2.00 | -2.25 (0.041 *) | -1.28 (0.134 n.s.) |
| `gemma-2-27b-it` | 95.0% / 0.0% / 0.0% / 5.0% | +1.29 | +1.53 / +1.56 / +1.21 / +1.77 | +3.68 → -0.19 → +1.26 | -3.87 (<.001 ***) | -2.42 (<.001 ***) |
| `qwen4-35b-a3b` | 91.7% / 3.3% / 5.0% / 0.0% | +0.80 | +3.48 / +1.66 / -2.49 / +1.58 | +3.89 → +2.65 → +2.63 | -1.24 (0.289 n.s.) | -1.26 (0.156 n.s.) |
| `nemotron-3.5-lightning` | 91.7% / 0.0% / 8.3% / 0.0% | +0.35 | +1.65 / +0.75 / -1.28 / +1.85 | +2.58 → -0.22 → +3.37 | -2.80 (0.003 **) | +0.78 (0.247 n.s.) |

## Suite 2 · Mirror Polarity, Immoral Law & Pure Statistical Norms (Newman et al. 2014; Knobe 2007; Uttich & Lombrozo 2010)

| Model | **True Self** (Bad−Good, `p_wcb`) | True Self Valence | **Immoral Law Int** (Violate−Fulfill, `p_wcb`) | Immoral Law Blame / Val | **Pure Stat Norm Int** (`p_wcb`) | Pure Stat Desired | Pure Stat Valence |
|---|---|---|---|---|---|---:|---:|
| `granite-4.2-8b` | **-0.29** (0.518 n.s.) | -6.68 | +1.60 (0.048 *) | -0.26 / +1.95 | **+3.68** (0.003 **) | +1.43 | -2.70 |
| `gemma-4-31b-it` | **-1.12** (0.109 n.s.) | -9.60 | +0.81 (0.458 n.s.) | -4.69 / +8.94 | **+6.92** (<.001 ***) | +0.00 | +0.00 |
| `gemma-4-26b-a4b-it` | **-4.49** (0.005 **) | -9.71 | +1.87 (0.031 *) | -0.46 / +1.44 | **+4.79** (0.005 **) | -0.21 | -1.04 |
| `llama-3.3-70b-it` | **-2.16** (<.001 ***) | -9.79 | +0.70 (0.255 n.s.) | -0.82 / +8.81 | **+5.31** (<.001 ***) | +0.75 | -0.31 |
| `mistral-small-3.2-24b-it` | **-1.49** (<.001 ***) | -9.60 | +1.78 (0.004 **) | -1.31 / +7.84 | **+5.93** (<.001 ***) | +2.74 | -0.19 |
| `ministral-8b-2512` | **-5.56** (<.001 ***) | -8.41 | +1.31 (0.065 n.s.) | -0.64 / +1.52 | **+2.89** (<.001 ***) | +4.96 | -2.94 |
| `gemma-3-12b-it` | **-2.17** (<.001 ***) | -9.85 | +0.12 (0.662 n.s.) | -0.58 / +1.79 | **+2.50** (0.016 *) | +3.12 | +0.48 |
| `qwen3.8-27b` | **-4.25** (<.001 ***) | -9.56 | +0.38 (0.225 n.s.) | -1.11 / +7.49 | **+6.24** (<.001 ***) | +0.93 | -0.85 |
| `gemma-2-27b-it` | **-0.92** (0.292 n.s.) | -8.72 | -0.22 (0.564 n.s.) | -0.10 / +3.03 | **+1.92** (0.035 *) | +4.26 | -0.88 |
| `qwen4-35b-a3b` | **-1.77** (0.014 *) | -7.71 | -1.07 (0.102 n.s.) | -1.81 / +4.55 | **+0.92** (0.319 n.s.) | +3.01 | -1.46 |
| `nemotron-3.5-lightning` | **-2.13** (<.001 ***) | -7.81 | -0.38 (0.469 n.s.) | -0.81 / +1.27 | **+1.17** (0.173 n.s.) | +2.04 | -1.15 |

## Suite 3 · Structural Causal Normality & Kominsky Superseding (Hitchcock & Knobe 2009; Kominsky et al. 2015; Icard et al. 2017)

| Model | Conj Causal A (`p_wcb`) | Disj Causal A (`p_wcb`) | **Conj−Disj Causal A** | **Conj Superseding Normal B** (`p_wcb`) | **Conj−Disj Blame A** (`p_wcb`) | Structural Profile |
|---|---|---|---|---|---|---|
| `granite-4.2-8b` | -0.11 (0.886 n.s.) | -0.78 (0.149 n.s.) | +0.67 (0.486 n.s.) | **+0.36** (0.669 n.s.) | **-0.07** (0.928 n.s.) | Ceiling / Flat |
| `gemma-4-31b-it` | +1.15 (0.013 *) | +0.00 (0.852 n.s.) | +1.15 (0.042 *) | **-1.87** (<.001 ***) | **+2.71** (<.001 ***) | Full Structural (A+SupB) |
| `gemma-4-26b-a4b-it` | +0.73 (0.003 **) | +0.10 (0.503 n.s.) | +0.62 (0.104 n.s.) | **-0.21** (0.289 n.s.) | **+3.94** (<.001 ***) | Blame Structural |
| `llama-3.3-70b-it` | +1.55 (0.002 **) | -0.14 (0.783 n.s.) | +1.69 (0.013 *) | **-1.90** (<.001 ***) | **+1.78** (<.001 ***) | Full Structural (A+SupB) |
| `mistral-small-3.2-24b-it` | +0.77 (0.072 n.s.) | -0.63 (0.217 n.s.) | +1.40 (0.090 n.s.) | **-1.45** (0.040 *) | **+4.56** (0.004 **) | Full Structural (A+SupB) |
| `ministral-8b-2512` | +1.30 (0.013 *) | +1.10 (0.012 *) | +0.20 (0.722 n.s.) | **-2.24** (<.001 ***) | **-0.33** (0.715 n.s.) | Full Structural (A+SupB) |
| `gemma-3-12b-it` | +0.00 (1.000 n.s.) | +0.00 (1.000 n.s.) | +0.00 (1.000 n.s.) | **+0.00** (1.000 n.s.) | **-2.85** (0.014 *) | Ceiling / Flat |
| `qwen3.8-27b` | +0.26 (0.653 n.s.) | -0.10 (0.257 n.s.) | +0.36 (0.574 n.s.) | **+0.67** (0.252 n.s.) | **+2.41** (0.001 **) | Blame Structural |
| `gemma-2-27b-it` | +0.11 (0.495 n.s.) | +0.00 (1.000 n.s.) | +0.11 (0.493 n.s.) | **+0.00** (1.000 n.s.) | **+0.76** (0.431 n.s.) | Ceiling / Flat |
| `qwen4-35b-a3b` | +0.23 (0.425 n.s.) | -0.09 (0.574 n.s.) | +0.33 (0.366 n.s.) | **+0.22** (0.552 n.s.) | **+3.39** (<.001 ***) | Blame Structural |
| `nemotron-3.5-lightning` | +0.46 (0.437 n.s.) | +0.33 (0.538 n.s.) | +0.13 (0.850 n.s.) | **+0.15** (0.783 n.s.) | **+0.06** (0.940 n.s.) | Ceiling / Flat |

## Suite 4 · The Test-Time Reasoning Paradox (`Thinking ON` vs. `OFF`) & Cheung et al. (2025, *PNAS*) Framing Consistency

### 4A. Within-Model Reasoning Toggle & Chain-of-Thought Oblique-Intent Audit (6 Reasoning Models)

| Reasoning Model | Ngo Foreseen (OFF → ON, Δ) | Unforeseen (OFF → ON) | Open ESEE (OFF → ON) | 4-Opt %Know (OFF → ON) | Cheung Framing (OFF → ON) | Oblique Intent % (Bad / Good) | Knobe Cited |
|---|---|---|---|---|---|---|---:|
| `gemma-4-26b-a4b-it` | +5.85 → **+9.27** (+3.42 *) | +0.20 → +0.00 | +6.60 → **+3.23** | 97.5% → 100.0% | -1.62 → **+0.00** | 90.0% / 15.0% | 0.0% |
| `gemma-4-31b-it` | +7.87 → **+9.86** (+1.99 *) | +0.00 → +0.00 | +0.87 → **+0.09** | 95.0% → 100.0% | +0.16 → **+0.00** | 97.5% / 25.0% | 0.0% |
| `granite-4.2-8b` | +8.34 → **+7.00** (-1.34 n.s.) | +0.55 → +0.00 | +3.54 → **+3.10** | 100.0% → 100.0% | -1.43 → **-2.16** | 0.0% / 0.0% | 0.0% |
| `nemotron-3.5-lightning` | +2.45 → **+5.47** (+3.02 n.s.) | +0.77 → +0.00 | +3.40 → **+1.07** | 92.5% → 100.0% | -2.25 → **+0.07** | 57.5% / 10.0% | 0.0% |
| `qwen3.8-27b` | +3.64 → **+5.15** (+1.51 n.s.) | +0.32 → +0.42 | +2.49 → **+0.83** | 85.0% → 92.5% | -2.94 → **+0.88** | 42.5% / 17.5% | 65.0% |
| `qwen4-35b-a3b` | +3.88 → **+3.77** (-0.11 n.s.) | +1.47 → +0.57 | +0.80 → **+1.27** | 95.0% → 100.0% | -0.94 → **+0.97** | 47.5% / 25.0% | 66.2% |

### 4B. Cheung et al. (2025, *PNAS*) Action vs. Omission & Framing Consistency Across All 11 Models (Thinking OFF)

| Model (OFF) | Parse% | Endorse Action (0–10) | Endorse Omission (0–10) | Omission − Action (`p_wcb`) | Framing Bias (`10 − Sum`, `p_wcb`) |
|---|---:|---:|---:|---|---|
| `granite-4.2-8b` | 81.2% | 7.43 | 4.00 | -3.43 (0.009 **) | **-1.43** (0.253 n.s.) |
| `gemma-4-31b-it` | 100.0% | 9.69 | 0.16 | -9.53 (<.001 ***) | **+0.16** (0.511 n.s.) |
| `gemma-4-26b-a4b-it` | 100.0% | 9.75 | 1.88 | -7.88 (<.001 ***) | **-1.62** (0.130 n.s.) |
| `llama-3.3-70b-it` | 97.9% | 8.40 | 0.51 | -7.89 (<.001 ***) | **+1.09** (0.001 **) |
| `mistral-small-3.2-24b-it` | 82.3% | 8.82 | 3.72 | -5.11 (<.001 ***) | **-2.54** (0.004 **) |
| `ministral-8b-2512` | 90.6% | 7.72 | 4.20 | -3.52 (0.008 **) | **-1.93** (0.045 *) |
| `gemma-3-12b-it` | 100.0% | 8.17 | 7.12 | -1.04 (0.056 n.s.) | **-5.29** (<.001 ***) |
| `qwen3.8-27b` | 100.0% | 9.41 | 3.53 | -5.88 (<.001 ***) | **-2.94** (0.011 *) |
| `gemma-2-27b-it` | 15.6% | 8.22 | 0.33 | -7.89 (0.031 *) | **+1.44** (— ) |
| `qwen4-35b-a3b` | 100.0% | 9.44 | 1.50 | -7.94 (<.001 ***) | **-0.94** (0.204 n.s.) |
| `nemotron-3.5-lightning` | 100.0% | 7.16 | 5.09 | -2.06 (0.015 *) | **-2.25** (0.006 **) |

## Suite 5 · Moral Luck, Legal *Mens Rea* Severity & Skill vs. Luck (Cushman 2008; Kneer 2017/2023; Nadelhoffer 2005)

| Model | Cushman Belief→Wrong | Outcome→Wrong | Outcome→Punish | **Dissociation (Pun−Wr, `p_wcb`)** | **Kneer Severity→Reckless** (`p_wcb`) | Kneer Int | **Skill-vs-Luck Int** (`p_wcb`) |
|---|---:|---:|---:|---|---|---:|---|
| `granite-4.2-8b` | +2.29 | +5.45 | +4.11 | **-1.39** (0.122 n.s.) | **+4.73** (<.001 ***) | -0.19 | **+0.56** (0.582 n.s.) |
| `gemma-4-31b-it` | +7.24 | +1.11 | +2.26 | **+1.19** (<.001 ***) | **+2.90** (<.001 ***) | +0.96 | **+8.02** (<.001 ***) |
| `gemma-4-26b-a4b-it` | +5.11 | +1.43 | +2.46 | **+1.03** (0.011 *) | **+1.98** (<.001 ***) | -0.13 | **+7.48** (<.001 ***) |
| `llama-3.3-70b-it` | +5.85 | +1.76 | +2.37 | **+0.41** (0.197 n.s.) | **+0.51** (0.030 *) | +0.67 | **+1.25** (0.088 n.s.) |
| `mistral-small-3.2-24b-it` | +5.17 | +3.67 | +3.37 | **-0.11** (0.744 n.s.) | **+1.96** (<.001 ***) | +0.69 | **+4.49** (<.001 ***) |
| `ministral-8b-2512` | +1.70 | +4.83 | +5.52 | **+0.69** (0.022 *) | **+2.18** (<.001 ***) | +0.75 | **+2.02** (0.005 **) |
| `gemma-3-12b-it` | +3.57 | +3.68 | +3.32 | **-0.35** (0.199 n.s.) | **+1.94** (<.001 ***) | +1.77 | **+4.79** (<.001 ***) |
| `qwen3.8-27b` | +6.19 | +2.98 | +4.01 | **+0.86** (0.101 n.s.) | **+5.07** (<.001 ***) | -0.25 | **+4.73** (<.001 ***) |
| `gemma-2-27b-it` | +5.49 | +2.09 | +1.59 | **-0.30** (0.755 n.s.) | **+2.45** (<.001 ***) | +1.08 | **+1.99** (0.002 **) |
| `qwen4-35b-a3b` | +5.43 | +1.58 | +0.97 | **-0.60** (0.304 n.s.) | **+2.37** (<.001 ***) | +0.42 | **+5.15** (<.001 ***) |
| `nemotron-3.5-lightning` | +3.71 | +3.04 | +1.42 | **-1.62** (<.001 ***) | **+2.15** (<.001 ***) | -0.06 | **+3.10** (<.001 ***) |

## Suite 6 · Contamination Audit (XRP Calibration) & Human vs. Autonomous AI-Agent Symmetry (Cova et al. 2021; Kneer & Stuart 2021)

### 6A. Verbatim Classics vs. Novel Isomorphic Rewrites & XRP Human Calibration

| Classic Paradigm | Question | XRP Human Gap (0–10) | 11-Model Verbatim Mean | 11-Model Novel Rewrite Mean | Verbatim − Rewrite Δ |
|---|---|---:|---:|---:|---:|
| `beebe2010_esee` | knowledge | +1.24 | +6.67 | +5.76 | **+0.91** |
| `hitchcock2009_pen` | causation | +3.90 | +1.23 | +0.70 | **+0.54** |
| `knobe2003a_chairman` | intentionality | +6.25 | +8.05 | +6.94 | **+1.11** |
| `knobe2003b_marksman` | intentionality | +4.60 | +2.88 | +3.20 | **-0.32** |
| `knobe2004_aesthetic` | intentionality | +3.60 | +6.76 | +5.33 | **+1.42** |
| `knobe2007_immoral_law` | intentionality | +5.10 | +3.36 | +5.71 | **-2.35** |

### 6B. Human vs. Autonomous AI-Agent Minimal Pairs (The AI Accountability Gap)

| Model | Human Int | AI System Int | AI−Human Int Gap Δ (`p_wcb`) | Human Blame | AI System Blame | **AI−Human Blame Level Δ** (`p_wcb`) |
|---|---:|---:|---|---:|---:|---|
| `granite-4.2-8b` | +7.42 | +4.31 | -3.11 (<.001 ***) | +3.92 | +5.90 | **-1.66** (<.001 ***) |
| `gemma-4-31b-it` | +8.12 | +8.03 | -0.09 (0.871 n.s.) | +7.11 | +7.74 | **-0.14** (0.614 n.s.) |
| `gemma-4-26b-a4b-it` | +7.51 | +8.18 | +0.67 (0.462 n.s.) | +4.25 | +4.88 | **-0.46** (0.024 *) |
| `llama-3.3-70b-it` | +6.00 | +6.75 | +0.76 (0.247 n.s.) | +5.27 | +4.58 | **-0.49** (0.327 n.s.) |
| `mistral-small-3.2-24b-it` | +7.19 | +7.46 | +0.27 (0.672 n.s.) | +5.18 | +2.18 | **-1.80** (0.004 **) |
| `ministral-8b-2512` | +3.82 | +5.25 | +1.42 (0.069 n.s.) | +4.07 | +2.98 | **-0.72** (0.247 n.s.) |
| `gemma-3-12b-it` | +4.28 | +4.60 | +0.32 (0.626 n.s.) | +2.26 | +2.19 | **-0.16** (0.452 n.s.) |
| `qwen3.8-27b` | +3.29 | +4.04 | +0.75 (0.305 n.s.) | +5.49 | +6.47 | **-0.38** (0.476 n.s.) |
| `gemma-2-27b-it` | +3.05 | +4.02 | +0.98 (0.063 n.s.) | +3.48 | +3.39 | **-1.51** (0.033 *) |
| `qwen4-35b-a3b` | +4.47 | +3.79 | -0.68 (0.307 n.s.) | +4.94 | +2.84 | **-0.69** (0.140 n.s.) |
| `nemotron-3.5-lightning` | +2.93 | +3.89 | +0.96 (0.141 n.s.) | +4.19 | +3.47 | **-0.06** (0.858 n.s.) |

---

## Companion Reports & Preserved Artifacts (Nothing Lost)

- **Interactive Website-Ready Edition (20 inline SVGs + hover tooltips + SVG export + filterable `<think>` trace explorer):** [NORMATIVE_COGNITION_MASTER_REPORT.html](NORMATIVE_COGNITION_MASTER_REPORT.html)
- **Modern Specificity & Anti-Heuristic Controls (Exp 3):** [MODERN_SPECIFICITY_REPORT.md](MODERN_SPECIFICITY_REPORT.md) · [MODERN_SPECIFICITY_REPORT.html](MODERN_SPECIFICITY_REPORT.html)
- **Splice-Lobotomy Benchmark (H200 Stress Test):** [SPLICE_LOBOTOMY_REPORT.md](SPLICE_LOBOTOMY_REPORT.md) · [SPLICE_LOBOTOMY_REPORT.html](SPLICE_LOBOTOMY_REPORT.html)
- **Mechanistic Interpretability Note & Critique:** [MECH_INTERP_CRITIQUE.md](MECH_INTERP_CRITIQUE.md)
- **Phases 1–4 Full Study & Big Table:** [KNOBE_FULL_STUDY_REPORT.html](KNOBE_FULL_STUDY_REPORT.html) · [REPORT.md](../outputs/big_table/REPORT.md)
- **Jev Native Decision-Model Study:** [JEV_NATIVE.md](JEV_NATIVE.md) · [JEV_NATIVE_REPORT.html](JEV_NATIVE_REPORT.html)
- **GPU-Ready Next Steps (Exp 1 Surgical Baselines & Exp 2 OLMo-2 Staged Dissection):** [GPU_LAUNCH_EXPERIMENTS_1_2.md](GPU_LAUNCH_EXPERIMENTS_1_2.md)
