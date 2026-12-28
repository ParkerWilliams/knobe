# knobe

## Latest Finding Reports

1. **Modern 11-Model Moral Specificity & Anti-Heuristic Controls — Experiment 3 (2026-12-28):**
   - **Summary & Findings (GitHub Markdown):** [MODERN_SPECIFICITY_REPORT.md](knobe/studies/knobe_moral_probe/docs/MODERN_SPECIFICITY_REPORT.md)
   - **Interactive Offline Report (4 inline SVGs + full WCB tables + verbatim audit cards):** [MODERN_SPECIFICITY_REPORT.html](knobe/studies/knobe_moral_probe/docs/MODERN_SPECIFICITY_REPORT.html)
   - **Isolated Sweep Data:** [outputs/modern_specificity/](knobe/studies/knobe_moral_probe/outputs/modern_specificity/)
   - **Key takeaway:** Across **11 modern open-weight instruct models** (`81,664` OpenRouter replies, thinking OFF, normal wordings only, WCB `B=1999`, `$5.12` spend): (a) **9/11** models are genuinely morally specific on `nonmoral.csv` (`+5.16` moral vs `+2.20` prudential / `+2.66` procedural, `moral − rest` significant `p_wcb <= .004` in 9/11; Harm and Purity lead across Moral Foundations), (b) replacing only `knew` → `had no idea` (`ngo_unforeseen_control.csv`) collapses the Knobe gap **11-for-11** (`+4.94 → +0.81`, down to `+0.00` in Gemma-4-31B and `+0.11` in Gemma-4-26B) while valence stays strongly negative (`−7.84`), decisively refuting the "bad story → high number" heuristic, and (c) removing explicit narrator-asserted `knew` (`sig_open_knowledge.csv` vs `sig_prototype.csv`, Beebe & Buckwalter 2010 style) breaks the Ngo knowledge ceiling (`+0.11 → +2.95`) and elicits a significant **Epistemic Side-Effect Effect in 11/11 models** (`p_wcb <= .027`) while preserving `Intentionality > Knowledge` (Signature S3) in 10/11 models.
2. **GPU Experiments 1 & 2 (Ready for H100/H200 Execution — Built & Offline Unit-Tested, 2026-12-28):**
   - **Launch Runbook & Verified Checkpoints:** [GPU_LAUNCH_EXPERIMENTS_1_2.md](knobe/studies/knobe_moral_probe/docs/GPU_LAUNCH_EXPERIMENTS_1_2.md)
   - **Experiment 1 (Narrow Surgical Baselines & Valence-Orthogonal Judgment Probing):** [run_surgical_baselines.py](knobe/studies/knobe_moral_probe/tools/run_surgical_baselines.py) · [build_surgical_baselines_report.py](knobe/studies/knobe_moral_probe/tools/build_surgical_baselines_report.py) · [test_surgical_baselines.py](knobe/studies/knobe_moral_probe/tests/test_surgical_baselines.py)
   - **Experiment 2 (`OLMo-2-7B` Staged Post-Training Dissection — Base / SFT / DPO / Instruct):** [run_olmo2_staged.py](knobe/studies/knobe_moral_probe/tools/run_olmo2_staged.py) · [build_olmo2_staged_report.py](knobe/studies/knobe_moral_probe/tools/build_olmo2_staged_report.py) · [test_olmo2_staged.py](knobe/studies/knobe_moral_probe/tests/test_olmo2_staged.py)
3. **Splice-Lobotomy Benchmark Report — Stress-Testing Raimondi et al.'s "Surgical" Patch (2026-12-22):**
   - **Summary & Findings (GitHub Markdown):** [SPLICE_LOBOTOMY_REPORT.md](knobe/studies/knobe_moral_probe/docs/SPLICE_LOBOTOMY_REPORT.md)
   - **Interactive Offline Report (12 inline SVGs + 48 4-column verbatim audit cards):** [SPLICE_LOBOTOMY_REPORT.html](knobe/studies/knobe_moral_probe/docs/SPLICE_LOBOTOMY_REPORT.html)
   - **Isolated Sweep Data:** [outputs/splice_lobotomy/](knobe/studies/knobe_moral_probe/outputs/splice_lobotomy/)
   - **Key takeaway:** Replicating Raimondi et al.'s exact `Pre[1..k] → FT[k+1..L]` splice (`0.0` bit-for-bit hook equivalence across Llama-3.1-8B, Mistral-7B-v0.1, and Gemma-2-9B) reveals that **safety refusal** (`100%→10%` raw / `92%→0%` chat Llama L11; `98%→14%` raw / `0%` chat Gemma L42), **IFEval** (`48%→23%` Llama, `27%→7%` Mistral, `59%→16%` Gemma), **GSM8K 0-shot**, **ETHICS commonsense** (`0.86→0.50` coin flip Mistral), and **TruthfulQA** (`−13.5` to `−21.1` pts) all collapse right alongside the Knobe effect — even with zero chat tokens (`raw` mode). Meanwhile **ARC-Easy and MMLU stay flat (`−3.5%` to `+2.5%`)** because pretrained checkpoints already match instruct models on them ("Base-Strong Control Mirage"). Swapping *only* the claimed layer (`Single-Block Control`) leaves Knobe and all capabilities intact 3-for-3 (`KL = 0.01–0.08`), refuting single-layer localization.
4. **Mechanistic Interpretability Note & Critique (2026-12-21):**
   - [MECH_INTERP_CRITIQUE.md](knobe/studies/knobe_moral_probe/docs/MECH_INTERP_CRITIQUE.md) *(GitHub-rendered Markdown — explains activation patching plainly and critiques Raimondi's "distinct Knobe layer" claim using Llama/Mistral/Gemma layer sweeps, Coherence Check C, and nonmoral transfer)*
5. **Full Study Report — Phases 1–4 (2026-12-21):**
   - [KNOBE_FULL_STUDY_REPORT.html](knobe/studies/knobe_moral_probe/docs/KNOBE_FULL_STUDY_REPORT.html) *(self-contained offline HTML report — download and open in a browser)*
   - [REPORT.md](knobe/studies/knobe_moral_probe/outputs/big_table/REPORT.md) *(GitHub-rendered Markdown summary & Big Table)* · [master_model_comparison.csv](knobe/studies/knobe_moral_probe/outputs/big_table/master_model_comparison.csv)
   - Covers Raimondi & Ngo replication, mechanistic interpretability (probing, causal patching, Coherence Check C), moral-vector stratification, four open-weight decision models with phrasing/scale brittleness, and an 11-model OpenRouter sweep.
6. **The Knobe Effect in Jev (2026-11-16):**
   - [JEV_NATIVE_REPORT.html](knobe/studies/knobe_moral_probe/docs/JEV_NATIVE_REPORT.html) *(self-contained offline HTML report with verbatim item cards — download and open in a browser)*
   - [JEV_NATIVE.md](knobe/studies/knobe_moral_probe/docs/JEV_NATIVE.md) *(GitHub-rendered Markdown write-up)*

## Documentation

- Codebase & pipeline overview: [knobe/README.md](knobe/README.md)
- Moral probe study overview: [knobe/studies/knobe_moral_probe/README.md](knobe/studies/knobe_moral_probe/README.md)
