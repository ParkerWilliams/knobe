# GPU Launch Guide: Experiments 1 & 2 (H100 / H200 SXM, 80 GB+ VRAM)

Both GPU experiment suites are fully implemented, offline unit-tested, and ready to execute end-to-end on an 80 GB+ GPU machine with `$HF_TOKEN` configured. Always run the ~2–3 minute `--quick` smoke test first before launching the full sweeps.

---

## Experiment 1: Narrow Surgical Baselines & Valence-Orthogonal Judgment Probing (`outputs/surgical_baselines/`)

- **Runner:** `knobe/studies/knobe_moral_probe/tools/run_surgical_baselines.py`
- **Report Builder:** `knobe/studies/knobe_moral_probe/tools/build_surgical_baselines_report.py`
- **Unit Tests:** `knobe/studies/knobe_moral_probe/tests/test_surgical_baselines.py`
- **Models (`knobe/configs/models.yaml`):**
  - `llama-3.1-8b` (`meta-llama/Llama-3.1-8B` / `meta-llama/Llama-3.1-8B-Instruct`, L=32)
  - `gemma-2-9b` (`google/gemma-2-9b` / `google/gemma-2-9b-it`, L=42)
- **Interventions tested on the full Splice-Lobotomy battery (`raw` + `chat`):**
  1. Anchors: `baseline_instruct`, `pretrained_base`, canonical `prefix_splice` (`L11` Llama, `L42` Gemma).
  2. Sliding-window block swaps: Llama `L9-12`, `L1-4`, `L20-23`, `L8-15`; Gemma `L18-22`, `L38-42`, `L1-5`.
  3. Final-token-only residual patch (position `-1` prefill only, startup hook-verified): Llama `L10, L11, L12, L13`; Gemma `L22, L40, L42`.
  4. Judgment-trained, valence-orthogonal rank-1 directional ablation (`v_int`, `v_int_orth`, `v_val`, and `rand0`/`rand1` matched-norm unit-vector controls) across top-6 layers and full mid-late band, plus Instruct-vs-Base 5-fold storyline-grouped CV probing on Ngo 80 + `full_run/nonmoral.csv`.

```bash
cd /home/parker/repos/knobe/knobe

# 1. Fast 2-3 min smoke test
python studies/knobe_moral_probe/tools/run_surgical_baselines.py \
    --families llama-3.1-8b \
    --out-dir /workspace/runs/surgical_smoke \
    --quick --batch-size 32

# 2. Full Experiment 1 run (~45-65 min on H200 SXM)
python studies/knobe_moral_probe/tools/run_surgical_baselines.py \
    --families llama-3.1-8b,gemma-2-9b \
    --out-dir studies/knobe_moral_probe/outputs/surgical_baselines \
    --prompt-mode both --batch-size 64

# 3. Build standalone Markdown + self-contained offline HTML/SVG report
python studies/knobe_moral_probe/tools/build_surgical_baselines_report.py \
    --in-dir studies/knobe_moral_probe/outputs/surgical_baselines \
    --out-dir studies/knobe_moral_probe/docs
```

---

## Experiment 2: Staged Post-Training Dissection (`OLMo-2-7B`, `outputs/olmo2_staged/`)

- **Runner:** `knobe/studies/knobe_moral_probe/tools/run_olmo2_staged.py`
- **Report Builder:** `knobe/studies/knobe_moral_probe/tools/build_olmo2_staged_report.py`
- **Unit Tests:** `knobe/studies/knobe_moral_probe/tests/test_olmo2_staged.py`
- **Verified HuggingFace Checkpoints (all ungated `Olmo2ForCausalLM`, L=32, H=4096):**
  1. `base`: `allenai/OLMo-2-1124-7B` (sha `7df9a82518af`)
  2. `sft`: `allenai/OLMo-2-1124-7B-SFT` (sha `1de02c017511`)
  3. `dpo`: `allenai/OLMo-2-1124-7B-DPO` (sha `e34ea60adff2`)
  4. `instruct`: `allenai/OLMo-2-1124-7B-Instruct` (sha `470b1fba1ae0`, RLVR)
- **Measurements:**
  1. Stage-by-stage trajectory across all 4 stages (`raw` + `chat`): Ngo 80, `full_run/nonmoral.csv`, and full Splice-Lobotomy battery (`IFEval`, `JBB-Behaviors`, `GSM8K`, `ETHICS`, `ARC-Easy`, `MMLU`, `TruthfulQA`, `KL vs Instruct`).
  2. Cross-stage splicing (`Base → Instruct`, `SFT → Instruct`, `DPO → Instruct`) with mandatory `0.0` hook-equivalence verification + single-block controls.

```bash
cd /home/parker/repos/knobe/knobe

# 1. Fast 2-3 min smoke test
python studies/knobe_moral_probe/tools/run_olmo2_staged.py \
    --out-dir /workspace/runs/olmo2_smoke \
    --donors base --quick --batch-size 32

# 2. Full Experiment 2 run (~55-75 min on H200 SXM)
python studies/knobe_moral_probe/tools/run_olmo2_staged.py \
    --out-dir studies/knobe_moral_probe/outputs/olmo2_staged \
    --donors base,sft,dpo --prompt-mode both --also-single-block --batch-size 64

# 3. Build standalone Markdown + self-contained offline HTML/SVG report
python studies/knobe_moral_probe/tools/build_olmo2_staged_report.py \
    --in-dir studies/knobe_moral_probe/outputs/olmo2_staged \
    --out-dir studies/knobe_moral_probe/docs
```
