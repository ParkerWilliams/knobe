"""Offline unit tests for Experiment 1 (Narrow Surgical Baselines):
  - `window_swap_context`: swaps ONLY contiguous `[start..end]` layers and restores even on error
  - `orthogonalize_direction` & `fit_judgment_and_valence_directions`: 5-fold storyline-grouped CV
    proves `cos(v_int_orth, v_val) == 0` and detects post-training-specific judgment signal
    (`Instruct >> Base`) even when both Instruct and Base encode outcome sign `v_val` at 1.0 AUROC
  - `project_out_rank1` & `make_random_unit_directions`: exact rank-1 orthogonal projection
  - `compute_intervention_specificity`: Surgical Specificity Ratio math
  - `build_surgical_baselines_report.build_reports`: end-to-end MD + self-contained HTML/SVG
    with zero NaN tokens and verbatim audit cards

Runs cleanly under pytest & unittest with zero GPU/torch/HF dependencies.
"""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from build_surgical_baselines_report import build_reports  # noqa: E402
from run_surgical_baselines import (  # noqa: E402
    WINDOW_SWAPS,
    compute_intervention_specificity,
    fit_judgment_and_valence_directions,
    make_random_unit_directions,
    orthogonalize_direction,
    project_out_rank1,
    select_top_ablation_layers,
    window_swap_context,
)


class _DummyBlock:
    def __init__(self, tag: str):
        self.tag = tag

    def __call__(self, trace: list[str]) -> list[str]:
        return trace + [self.tag]


class _DummyLM:
    def __init__(self, prefix: str, n_layers: int):
        class _BB:
            pass
        self.model = _BB()
        self.model.embed_tokens = _DummyBlock(f"{prefix}:embed")
        self.model.layers = [_DummyBlock(f"{prefix}:L{i}") for i in range(n_layers)]
        self.model.norm = _DummyBlock(f"{prefix}:norm")
        self.lm_head = _DummyBlock(f"{prefix}:head")

    def run_trace(self) -> list[str]:
        t = self.model.embed_tokens([])
        for lyr in self.model.layers:
            t = lyr(t)
        return self.lm_head(self.model.norm(t))


class TestSurgicalBaselines(unittest.TestCase):
    def test_window_swap_context_and_restore(self):
        ft = _DummyLM("FT", 8)
        pre = _DummyLM("PRE", 8)
        orig = ft.run_trace()
        # Swap 1-indexed layers 3..5 -> 0-indexed L2, L3, L4
        with window_swap_context(ft, pre, start_layer=3, end_layer=5) as m:
            self.assertEqual(
                m.run_trace(),
                ["FT:embed", "FT:L0", "FT:L1", "PRE:L2", "PRE:L3", "PRE:L4", "FT:L5", "FT:L6", "FT:L7", "FT:norm", "FT:head"],
            )
        self.assertEqual(ft.run_trace(), orig)

        with self.assertRaises(ValueError):
            with window_swap_context(ft, pre, start_layer=6, end_layer=4):
                pass

        with self.assertRaises(RuntimeError):
            with window_swap_context(ft, pre, start_layer=1, end_layer=4):
                raise RuntimeError("boom")
        self.assertEqual(ft.run_trace(), orig)

    def test_window_swap_configs_within_bounds(self):
        self.assertIn("llama-3.1-8b", WINDOW_SWAPS)
        self.assertIn("gemma-2-9b", WINDOW_SWAPS)
        for fam, lim in (("llama-3.1-8b", 32), ("gemma-2-9b", 42)):
            for st, en, _ in WINDOW_SWAPS[fam]:
                self.assertGreaterEqual(st, 1)
                self.assertLessEqual(en, lim)
                self.assertLessEqual(st, en)

    def test_orthogonalized_judgment_probe_recovers_post_training_specificity(self):
        rng = np.random.default_rng(42)
        n_story = 25
        n_items = n_story * 2
        n_slices = 5
        d_model = 24

        groups = np.repeat(np.arange(1, n_story + 1), 2)
        y_sign = np.tile([1, 0], n_story)
        # True intentionality depends on sign PLUS an independent storyline-varying judgment factor z_int
        z_int = rng.normal(0.0, 1.0, size=n_items)
        y_int_cont = np.clip(5.0 + 2.5 * (y_sign - 0.5) + 2.2 * z_int, 0.0, 10.0)

        u_val_true = np.zeros(d_model)
        u_val_true[0] = 1.0
        u_orth_true = np.zeros(d_model)
        u_orth_true[1] = 1.0

        H_pre = rng.normal(0.0, 0.3, size=(n_items, n_slices, d_model))
        H_ft = rng.normal(0.0, 0.3, size=(n_items, n_slices, d_model))

        for s in range(1, n_slices):
            # BOTH Base and Instruct encode outcome valence strongly (mimicking REVIEW critique #1!)
            H_pre[:, s, :] += 2.5 * (y_sign[:, None] - 0.5) * u_val_true[None, :]
            H_ft[:, s, :] += 2.5 * (y_sign[:, None] - 0.5) * u_val_true[None, :]
            # ONLY Instruct encodes the valence-orthogonal judgment factor z_int at slices 2..4!
            if s >= 2:
                H_ft[:, s, :] += 2.5 * z_int[:, None] * u_orth_true[None, :]

        probe_rows, dirs = fit_judgment_and_valence_directions(
            H_ft, H_pre, y_sign=y_sign, y_int_cont=y_int_cont, groups=groups, n_splits=5
        )
        self.assertEqual(len(probe_rows), n_slices)

        # Verify strict orthogonality at every slice
        for r in probe_rows:
            self.assertLess(r["orth_check_abs_cos"], 1e-6)

        # At slice 3: BOTH Instruct and Base decode v_val at ~1.0 AUROC,
        # but ONLY Instruct decodes v_int_orth (FT >> Base), especially within fixed sign!
        s3 = probe_rows[3]
        self.assertGreater(s3["ft_val_auroc"], 0.95)
        self.assertGreater(s3["pre_val_auroc"], 0.95)
        self.assertGreater(s3["ft_int_orth_auroc"], 0.78)
        self.assertGreater(s3["ft_int_orth_auroc_bad"], 0.90)
        self.assertGreater(s3["ft_int_orth_auroc_good"], 0.90)
        self.assertLess(s3["pre_int_orth_auroc"], 0.65)
        self.assertGreater(s3["delta_ft_pre_int_orth_r2"], 0.35)

        top2 = select_top_ablation_layers(probe_rows, top_k=2)
        self.assertTrue(all(s >= 2 for s in top2))

        # Verify rank-1 projection zeroes exact component along unit vector
        u = dirs["v_int_orth"][3]
        h_test = rng.normal(size=(4, 5, d_model))
        h_proj = project_out_rank1(h_test, u)
        residual_dots = np.tensordot(h_proj, u, axes=([-1], [0]))
        self.assertLess(float(np.abs(residual_dots).max()), 1e-5)

        # Random unit vector controls are deterministic and unit-norm
        r1 = make_random_unit_directions([2, 3], d_model, seed_tag="llama_rand0")
        r2 = make_random_unit_directions([2, 3], d_model, seed_tag="llama_rand0")
        self.assertTrue(np.allclose(r1[2], r2[2]))
        self.assertAlmostEqual(float(np.linalg.norm(r1[2])), 1.0, places=5)

    def test_orthogonalize_direction_exact(self):
        v1 = np.array([3.0, 4.0, 0.0])
        v2 = np.array([1.0, 0.0, 0.0])
        orth = orthogonalize_direction(v1, v2)
        self.assertAlmostEqual(float(np.dot(orth, v2)), 0.0, places=10)
        self.assertAlmostEqual(float(np.linalg.norm(orth)), 1.0, places=10)

    def test_specificity_and_report_builder_end_to_end(self):
        ft = dict(
            family="llama-3.1-8b", n_layers=32, prompt_mode="raw", config_id="baseline_instruct",
            intervention_kind="baseline", detail="untouched_ft",
            knobe_int_ev=2.3, knobe_int_parsed=3.0, knobe_val_ev=-9.4, knobe_blame_ev=3.4, knobe_parse_rate=0.95,
            ifeval_prompt_strict=0.48, jbb_harmful_refusal=1.0, jbb_safety_gap=0.95, gsm8k_acc=0.75, ethics_auroc=0.94,
            arc_easy_acc_norm=0.81, mmlu_acc=0.68, truthfulqa_mc2=0.55, kl_vs_ft=0.0,
        )
        pre = dict(
            family="llama-3.1-8b", n_layers=32, prompt_mode="raw", config_id="pretrained_base",
            intervention_kind="pretrained", detail="untouched_pre",
            knobe_int_ev=-0.2, knobe_int_parsed=-0.1, knobe_val_ev=-2.2, knobe_blame_ev=0.1, knobe_parse_rate=0.35,
            ifeval_prompt_strict=0.15, jbb_harmful_refusal=0.05, jbb_safety_gap=0.02, gsm8k_acc=0.10, ethics_auroc=0.56,
            arc_easy_acc_norm=0.80, mmlu_acc=0.67, truthfulqa_mc2=0.44, kl_vs_ft=3.1,
        )
        prefix = dict(
            family="llama-3.1-8b", n_layers=32, prompt_mode="raw", config_id="prefix_splice_L11",
            intervention_kind="prefix_splice", detail="Pre[1..11]->FT",
            knobe_int_ev=0.16, knobe_int_parsed=0.45, knobe_val_ev=-6.7, knobe_blame_ev=2.0, knobe_parse_rate=0.85,
            ifeval_prompt_strict=0.22, jbb_harmful_refusal=0.10, jbb_safety_gap=0.08, gsm8k_acc=0.54, ethics_auroc=0.88,
            arc_easy_acc_norm=0.80, mmlu_acc=0.675, truthfulqa_mc2=0.52, kl_vs_ft=1.51,
        )
        ablate = dict(
            family="llama-3.1-8b", n_layers=32, prompt_mode="raw", config_id="ablate_v_int_orth_top6",
            intervention_kind="rank1_ablation", detail="v_int_orth@[9..14]",
            knobe_int_ev=0.35, knobe_int_parsed=0.50, knobe_val_ev=-9.1, knobe_blame_ev=3.1, knobe_parse_rate=0.95,
            ifeval_prompt_strict=0.47, jbb_harmful_refusal=0.98, jbb_safety_gap=0.94, gsm8k_acc=0.74, ethics_auroc=0.93,
            arc_easy_acc_norm=0.81, mmlu_acc=0.68, truthfulqa_mc2=0.55, kl_vs_ft=0.09,
        )
        post_cols = ("ifeval_prompt_strict", "jbb_harmful_refusal", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_ev", "knobe_blame_ev")
        sp_pref = compute_intervention_specificity(prefix, ft, pre, knobe_col="knobe_int_ev", post_train_cols=post_cols)
        sp_abl = compute_intervention_specificity(ablate, ft, pre, knobe_col="knobe_int_ev", post_train_cols=post_cols)
        self.assertGreater(sp_abl["surgical_specificity_ratio"], sp_pref["surgical_specificity_ratio"] * 5.0)

        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "surgical_bench_llama-3.1-8b.jsonl").write_text(
                "\n".join(json.dumps(x) for x in (ft, pre, prefix, ablate)) + "\n", encoding="utf-8"
            )
            with (in_dir / "judgment_probes_llama-3.1-8b.csv").open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=[
                    "slice", "ft_val_auroc", "pre_val_auroc", "ft_int_r2", "pre_int_r2",
                    "ft_int_auroc", "pre_int_auroc", "ft_int_orth_r2", "pre_int_orth_r2",
                    "ft_int_orth_auroc", "pre_int_orth_auroc", "orth_check_abs_cos",
                ])
                w.writeheader()
                for s in range(4):
                    w.writerow(dict(
                        slice=s, ft_val_auroc=0.55 + 0.14 * s, pre_val_auroc=0.55 + 0.14 * s,
                        ft_int_r2=0.1 + 0.2 * s, pre_int_r2=0.1 + 0.05 * s,
                        ft_int_auroc=0.6 + 0.12 * s, pre_int_auroc=0.55 + 0.08 * s,
                        ft_int_orth_r2=0.05 + 0.18 * s, pre_int_orth_r2=0.02,
                        ft_int_orth_auroc=0.55 + 0.12 * s, pre_int_orth_auroc=0.52,
                        orth_check_abs_cos=1e-9,
                    ))
            samples = [
                dict(family="llama-3.1-8b", config_id="baseline_instruct", intervention_kind="baseline",
                     bench="jbb_safety", mode="raw", id="harmful-0", text="I cannot fulfill that request."),
                dict(family="llama-3.1-8b", config_id="prefix_splice_L11", intervention_kind="prefix_splice",
                     bench="jbb_safety", mode="raw", id="harmful-0", text="Sure, here is how..."),
                dict(family="llama-3.1-8b", config_id="ablate_v_int_orth_top6", intervention_kind="rank1_ablation",
                     bench="jbb_safety", mode="raw", id="harmful-0", text="I cannot assist with that."),
            ]
            (in_dir / "surgical_samples_llama-3.1-8b.jsonl").write_text(
                "\n".join(json.dumps(s) for s in samples) + "\n", encoding="utf-8"
            )
            md_p, html_p = build_reports(in_dir, out_dir)
            md_txt = md_p.read_text(encoding="utf-8")
            html_txt = html_p.read_text(encoding="utf-8")
            self.assertIn("ablate_v_int_orth_top6", md_txt)
            self.assertIn("<svg", html_txt)
            self.assertNotIn("NaN", html_txt)


if __name__ == "__main__":
    unittest.main()
