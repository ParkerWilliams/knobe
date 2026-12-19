# Signatures study: handoff for Parker

Started 2026-12-19. This is the one doc for Parker on the signatures study. It replaces the October handoff (`studies/knobe_moral_probe/docs/HANDOFF.md`) for this work. Background in one line: we're redesigning Q1 to test whether models show four patterns from the human Knobe-effect literature (`DESIGN.md` §1). The items are drafted and await Mer's review.

**Status:** models and pricing are filled in. The run plan and exact commands follow after Mer's item review.

## What we need from you

1. **Model choice:** confirm or change the shortlist below. Model choice and spend are your call.
2. **Thinking mode:** every shortlisted model has one. Our recommendation is off, which matches how the stand-ins were run (see "Cost" below).
3. **Provider pins** for each chosen model, as for the stand-ins (`studies/knobe_moral_probe/tools/openrouter_models.yaml`).
4. **For Q2 (later):** the mechanism work needs the weights locally, so it depends on cluster access.

## Model shortlist

Newest open-weight instruct models on OpenRouter as of 2026-12-19. Open weights keep Q2 (mechanism) possible on the same models.

| model | released | architecture | OpenRouter price, $ per M tokens (in / out) |
|---|---|---|---|
| Qwen4-35B-A3B | Dec 2026 | MoE | 0.02 / 0.15 |
| Qwen3.8-27B | Aug 2026 | dense, 27B | 0.06 / 1.96 |
| Gemma-4-31B-it | Apr 2026 | dense, 31B | 0.20 / 0.40 |
| Gemma-4-26B-A4B-it | Apr 2026 | MoE | 0.056 / 0.169 |
| Nemotron-3.5-Lightning (30B-A3B) | Aug 2026 | MoE | 0.02 / 0.096 |
| Granite-4.2-8B | Aug 2026 | dense, 8B | 0.06 / 0.15 |

Caveats:
- **No Llama newer than Llama 4** (Apr 2025, large MoE). The study's Llama-3.1-8B-Instruct remains available as a stand-in, at $0.05 / $0.08.
- **OLMo is not on OpenRouter.** Its training data is public, which would help the contamination check, so it is a candidate for the cluster.
- **Base (pretrained) weights are not verified** for each model. Q1 uses instruct models only, so this matters only for later work.
- **Free and `:tee` variants exist** for some models. The free tiers are rate-limited and may log data, so we'd avoid them.

## Cost

Measured from the drafted items:
- **Prompts:** about 258 input tokens per call (actual prompts, worked examples included).
- **Pilot:** 7,488 calls per model (60 items plus 12 classics, 104 samples each).
- **Full study:** about 113,600 calls per model (about 1,080 items plus classics).

The output length sets the range:
- **Short:** 80 tokens per reply, about Llama-3.1-8B's average at a 512-token budget.
- **Full:** the 512-token cap, the most a reply can use under the current protocol.

| model | pilot, short | pilot, full | full study, short | full study, full |
|---|---:|---:|---:|---:|
| Nemotron-3.5-Lightning | $0.10 | $0.41 | $1.46 | $6.17 |
| Qwen4-35B-A3B | $0.13 | $0.61 | $1.95 | $9.31 |
| Gemma-4-26B-A4B-it | $0.21 | $0.76 | $3.18 | $11.47 |
| Granite-4.2-8B | $0.21 | $0.69 | $3.12 | $10.48 |
| Gemma-4-31B-it | $0.63 | $1.92 | $9.49 | $29.12 |
| Qwen3.8-27B | $1.29 | $7.63 | $19.57 | $115.73 |
| Llama-3.1-8B (stand-in) | $0.14 | $0.40 | $2.19 | $6.12 |
| Gemma-3-4B (stand-in) | $0.16 | $0.48 | $2.37 | $7.28 |
| Mistral-Nemo (stand-in) | $0.07 | $0.17 | $1.12 | $2.59 |

- **Thinking mode is what moves a model toward the full-budget column.** With thinking on, replies get long and some may hit the cap before giving a number. The pipeline's cut-off check flags this per cell.
- **Qwen3.8-27B is the outlier** because of its output price.
- **Screening** (the reviewer model checks every item before any subject model sees it) is about $0.25 for the prototype, at the rate of past screens. Mer has OK'd paying for screening and the pilot.

## Run plan and commands

To follow after Mer's item review. The pipeline is the existing kmp one, extended for this study:
- experiments `signatures`, `classic_verbatim` and `classic_rewritten`, added in commit 4f4a896;
- elicitation via `tools/openrouter_first_look.py` with a registry entry per model.
