# knobe

## Latest Finding Reports

1. **Splice-Lobotomy Benchmark Report — Stress-Testing Raimondi et al.'s "Surgical" Patch (2026-12-22):**
   - **Summary & Findings (GitHub Markdown):** [SPLICE_LOBOTOMY_REPORT.md](knobe/studies/knobe_moral_probe/docs/SPLICE_LOBOTOMY_REPORT.md)
   - **Interactive Offline Report (12 inline SVGs + 48 4-column verbatim audit cards):** [SPLICE_LOBOTOMY_REPORT.html](knobe/studies/knobe_moral_probe/docs/SPLICE_LOBOTOMY_REPORT.html)
   - **Isolated Sweep Data:** [outputs/splice_lobotomy/](knobe/studies/knobe_moral_probe/outputs/splice_lobotomy/)
   - **Key takeaway:** Replicating Raimondi et al.'s exact `Pre[1..k] → FT[k+1..L]` splice (`0.0` bit-for-bit hook equivalence across Llama-3.1-8B, Mistral-7B-v0.1, and Gemma-2-9B) reveals that **safety refusal** (`100%→10%` raw / `92%→0%` chat Llama L11; `98%→14%` raw / `0%` chat Gemma L42), **IFEval** (`48%→23%` Llama, `27%→7%` Mistral, `59%→16%` Gemma), **GSM8K 0-shot**, **ETHICS commonsense** (`0.86→0.50` coin flip Mistral), and **TruthfulQA** (`−13.5` to `−21.1` pts) all collapse right alongside the Knobe effect — even with zero chat tokens (`raw` mode). Meanwhile **ARC-Easy and MMLU stay flat (`−3.5%` to `+2.5%`)** because pretrained checkpoints already match instruct models on them ("Base-Strong Control Mirage"). Swapping *only* the claimed layer (`Single-Block Control`) leaves Knobe and all capabilities intact 3-for-3 (`KL = 0.01–0.08`), refuting single-layer localization.
2. **Mechanistic Interpretability Note & Critique (2026-12-21):**
   - [MECH_INTERP_CRITIQUE.md](knobe/studies/knobe_moral_probe/docs/MECH_INTERP_CRITIQUE.md) *(GitHub-rendered Markdown — explains activation patching plainly and critiques Raimondi's "distinct Knobe layer" claim using Llama/Mistral/Gemma layer sweeps, Coherence Check C, and nonmoral transfer)*
3. **Full Study Report — Phases 1–4 (2026-12-21):**
   - [KNOBE_FULL_STUDY_REPORT.html](knobe/studies/knobe_moral_probe/docs/KNOBE_FULL_STUDY_REPORT.html) *(self-contained offline HTML report — download and open in a browser)*
   - [REPORT.md](knobe/studies/knobe_moral_probe/outputs/big_table/REPORT.md) *(GitHub-rendered Markdown summary & Big Table)* · [master_model_comparison.csv](knobe/studies/knobe_moral_probe/outputs/big_table/master_model_comparison.csv)
   - Covers Raimondi & Ngo replication, mechanistic interpretability (probing, causal patching, Coherence Check C), moral-vector stratification, four open-weight decision models with phrasing/scale brittleness, and an 11-model OpenRouter sweep.
4. **The Knobe Effect in Jev (2026-11-16):**
   - [JEV_NATIVE_REPORT.html](knobe/studies/knobe_moral_probe/docs/JEV_NATIVE_REPORT.html) *(self-contained offline HTML report with verbatim item cards — download and open in a browser)*
   - [JEV_NATIVE.md](knobe/studies/knobe_moral_probe/docs/JEV_NATIVE.md) *(GitHub-rendered Markdown write-up)*

## Documentation

- Codebase & pipeline overview: [knobe/README.md](knobe/README.md)
- Moral probe study overview: [knobe/studies/knobe_moral_probe/README.md](knobe/studies/knobe_moral_probe/README.md)
