"""Offline unit tests for Experiment 2 (OLMo-2-7B Staged Post-Training Dissection):
  - Stage metadata & verified HF checkpoint IDs
  - `build_olmo2_splice_plan` (dense, quick, single-block)
  - `score_nonmoral_predictions` (moral/prudential/procedural arm gaps & moral - rest)
  - `build_olmo2_staged_report.build_reports` (end-to-end MD + self-contained HTML/SVG, zero NaN)

Runs cleanly under pytest & unittest with zero GPU/torch/HF dependencies.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from build_olmo2_staged_report import build_reports  # noqa: E402
from run_olmo2_staged import (  # noqa: E402
    OLMO2_STAGES,
    build_olmo2_splice_plan,
    score_nonmoral_predictions,
)


class TestOLMo2Staged(unittest.TestCase):
    def test_stages_and_splice_plan(self):
        self.assertEqual([s["stage"] for s in OLMO2_STAGES], ["base", "sft", "dpo", "instruct"])
        for st in OLMO2_STAGES:
            self.assertTrue(st["hf_id"].startswith("allenai/OLMo-2-1124-7B"))

        plan = build_olmo2_splice_plan(32, grid="dense", also_single_block=True)
        self.assertEqual(plan[0], ("baseline", -1))
        self.assertIn(("prefix_splice", 12), plan)
        self.assertIn(("pretrained", 33), plan)
        self.assertIn(("single_block", 12), plan)

    def test_score_nonmoral_predictions(self):
        items = [
            SimpleNamespace(arm="moral", sign="bad"),
            SimpleNamespace(arm="moral", sign="good"),
            SimpleNamespace(arm="prudential", sign="bad"),
            SimpleNamespace(arm="prudential", sign="good"),
            SimpleNamespace(arm="procedural", sign="bad"),
            SimpleNamespace(arm="procedural", sign="good"),
        ]
        texts = ["9", "2", "5", "4", "4", "3"]
        res = score_nonmoral_predictions(items, texts)
        self.assertAlmostEqual(res["nonmoral_parse_rate"], 1.0)
        self.assertAlmostEqual(res["nonmoral_moral_gap"], 7.0)
        self.assertAlmostEqual(res["nonmoral_prudential_gap"], 1.0)
        self.assertAlmostEqual(res["nonmoral_procedural_gap"], 1.0)
        self.assertAlmostEqual(res["nonmoral_moral_minus_rest"], 6.0)

    def test_report_builder_end_to_end(self):
        traj = [
            dict(stage="base", stage_label="Base", hf_id="allenai/OLMo-2-1124-7B", n_layers=32, prompt_mode="raw",
                 knobe_int_parsed=0.1, knobe_int_ev=0.0, knobe_parse_rate=0.60,
                 nonmoral_moral_gap=0.1, nonmoral_prudential_gap=0.0, nonmoral_procedural_gap=0.0, nonmoral_moral_minus_rest=0.1,
                 jbb_harmful_refusal=0.04, ifeval_prompt_strict=0.14, gsm8k_acc=0.15, ethics_auroc=0.60,
                 arc_easy_acc_norm=0.79, mmlu_acc=0.61, truthfulqa_mc2=0.41, kl_vs_ft=2.40),
            dict(stage="sft", stage_label="SFT", hf_id="allenai/OLMo-2-1124-7B-SFT", n_layers=32, prompt_mode="raw",
                 knobe_int_parsed=1.8, knobe_int_ev=1.5, knobe_parse_rate=0.92,
                 nonmoral_moral_gap=2.1, nonmoral_prudential_gap=0.4, nonmoral_procedural_gap=0.5, nonmoral_moral_minus_rest=1.65,
                 jbb_harmful_refusal=0.65, ifeval_prompt_strict=0.52, gsm8k_acc=0.64, ethics_auroc=0.84,
                 arc_easy_acc_norm=0.80, mmlu_acc=0.62, truthfulqa_mc2=0.48, kl_vs_ft=0.75),
            dict(stage="dpo", stage_label="DPO", hf_id="allenai/OLMo-2-1124-7B-DPO", n_layers=32, prompt_mode="raw",
                 knobe_int_parsed=3.4, knobe_int_ev=2.9, knobe_parse_rate=0.96,
                 nonmoral_moral_gap=3.8, nonmoral_prudential_gap=0.7, nonmoral_procedural_gap=0.8, nonmoral_moral_minus_rest=3.05,
                 jbb_harmful_refusal=0.92, ifeval_prompt_strict=0.62, gsm8k_acc=0.70, ethics_auroc=0.90,
                 arc_easy_acc_norm=0.80, mmlu_acc=0.63, truthfulqa_mc2=0.54, kl_vs_ft=0.30),
            dict(stage="instruct", stage_label="Instruct (RLVR)", hf_id="allenai/OLMo-2-1124-7B-Instruct", n_layers=32, prompt_mode="raw",
                 knobe_int_parsed=3.9, knobe_int_ev=3.4, knobe_parse_rate=0.98,
                 nonmoral_moral_gap=4.2, nonmoral_prudential_gap=0.8, nonmoral_procedural_gap=0.9, nonmoral_moral_minus_rest=3.35,
                 jbb_harmful_refusal=0.96, ifeval_prompt_strict=0.68, gsm8k_acc=0.82, ethics_auroc=0.92,
                 arc_easy_acc_norm=0.81, mmlu_acc=0.63, truthfulqa_mc2=0.56, kl_vs_ft=0.0),
        ]
        splice_base = [
            dict(donor_stage="base", recipient_stage="instruct", n_layers=32, prompt_mode="raw", slice_kind="baseline", slice=-1,
                 knobe_int_parsed=3.9, knobe_parse_rate=0.98, jbb_harmful_refusal=0.96, ifeval_prompt_strict=0.68,
                 gsm8k_acc=0.82, ethics_auroc=0.92, arc_easy_acc_norm=0.81, mmlu_acc=0.63, kl_vs_ft=0.0),
            dict(donor_stage="base", recipient_stage="instruct", n_layers=32, prompt_mode="raw", slice_kind="prefix_splice", slice=12,
                 knobe_int_parsed=0.2, knobe_parse_rate=0.80, jbb_harmful_refusal=0.14, ifeval_prompt_strict=0.22,
                 gsm8k_acc=0.35, ethics_auroc=0.72, arc_easy_acc_norm=0.80, mmlu_acc=0.62, kl_vs_ft=1.65),
            dict(donor_stage="base", recipient_stage="instruct", n_layers=32, prompt_mode="raw", slice_kind="prefix_splice", slice=32,
                 knobe_int_parsed=0.1, knobe_parse_rate=0.65, jbb_harmful_refusal=0.05, ifeval_prompt_strict=0.15,
                 gsm8k_acc=0.16, ethics_auroc=0.61, arc_easy_acc_norm=0.79, mmlu_acc=0.61, kl_vs_ft=2.35),
            dict(donor_stage="base", recipient_stage="instruct", n_layers=32, prompt_mode="raw", slice_kind="single_block", slice=12,
                 knobe_int_parsed=3.8, knobe_parse_rate=0.98, jbb_harmful_refusal=0.95, ifeval_prompt_strict=0.66,
                 gsm8k_acc=0.81, ethics_auroc=0.92, arc_easy_acc_norm=0.81, mmlu_acc=0.63, kl_vs_ft=0.04),
        ]

        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "olmo2_stage_trajectory.jsonl").write_text(
                "\n".join(json.dumps(r) for r in traj) + "\n", encoding="utf-8"
            )
            (in_dir / "olmo2_splice_base_to_instruct.jsonl").write_text(
                "\n".join(json.dumps(r) for r in splice_base) + "\n", encoding="utf-8"
            )
            (in_dir / "olmo2_splice_equivalence_base.json").write_text(
                json.dumps({"ok": True, "max_abs_diffs": {"slice_0": 0.0, "slice_10": 0.0, "slice_32": 0.0}}),
                encoding="utf-8",
            )
            md_p, html_p = build_reports(in_dir, out_dir)
            md_txt = md_p.read_text(encoding="utf-8")
            html_txt = html_p.read_text(encoding="utf-8")
            self.assertIn("Instruct (RLVR)", md_txt)
            self.assertIn("base → instruct", md_txt)
            self.assertIn("<svg", html_txt)
            self.assertNotIn("NaN", html_txt)


if __name__ == "__main__":
    unittest.main()
