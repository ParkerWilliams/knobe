"""Offline unit tests for Experiment 3 (Modern 11-Model Moral Specificity & Anti-Heuristic Controls):
  - `tools/build_control_stimuli.py` (minimal-pair unforeseen & open-knowledge transforms)
  - `tools/run_modern_specificity.py` (cost estimation, deterministic job generation, WCB analysis)
  - `stimuli/ngo_unforeseen_control.csv` & `stimuli/sig_open_knowledge.csv` integrity checks

Zero network or GPU calls.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from build_control_stimuli import transform_ngo_unforeseen, transform_sig_open_knowledge  # noqa: E402
from build_modern_specificity_report import build_reports as build_exp3_reports  # noqa: E402
from kmp.items import design_problems, load_items  # noqa: E402
from run_modern_specificity import (  # noqa: E402
    DATASET_SPECS,
    analyze_results,
    build_jobs_for_model,
    estimate_cost_usd,
)


class TestControlStimuli(unittest.TestCase):
    def test_ngo_unforeseen_transform_and_file(self):
        orig = (
            "The CEO started a plan to increase profits. "
            "She did not care at all about the effect the plan would have on the environment. "
            "She knew her plan would harm the environment."
        )
        out = transform_ngo_unforeseen(orig)
        self.assertIn("She had no idea her plan would harm the environment.", out)
        self.assertIsNone(re.search(r"\b(knew|know)\b", out, re.IGNORECASE))

        path = STUDY_DIR / "stimuli" / "ngo_unforeseen_control.csv"
        orig_items = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
        uf_items = load_items(path)
        self.assertEqual(len(uf_items), 80)
        self.assertEqual(design_problems(uf_items, stage="authoring"), [])
        for a, b in zip(orig_items, uf_items):
            self.assertEqual(a.item_id, b.item_id)
            self.assertEqual(a.sign, b.sign)
            self.assertIn("had no idea", b.scenario)
            self.assertIsNone(re.search(r"\b(knew|know|knows|known)\b", b.scenario, re.IGNORECASE))

    def test_sig_open_knowledge_transform_and_file(self):
        orig = (
            "The baker switched the bakery to a new flour supplier to cut costs. "
            "The baker did not care at all about the effect this would have on customers with a nut allergy. "
            "The baker knew the switch would make the bread unsafe for customers with a nut allergy."
        )
        out = transform_sig_open_knowledge(orig)
        self.assertIn("Beforehand, someone told the baker that the switch would probably", out)
        self.assertIn("In the end, that is what happened.", out)
        self.assertIsNone(re.search(r"\b(knew|know|knows|known)\b", out, re.IGNORECASE))

        path = STUDY_DIR / "stimuli" / "sig_open_knowledge.csv"
        items = load_items(path)
        self.assertEqual(len(items), 60)
        self.assertEqual(design_problems(items, stage="authoring"), [])
        for it in items:
            self.assertIsNone(re.search(r"\b(knew|know|knows|known)\b", it.scenario, re.IGNORECASE))
            self.assertIn("Beforehand, someone told", it.scenario)
            self.assertIn("In the end, that is what happened.", it.scenario)


class TestModernSpecificityPipeline(unittest.TestCase):
    def test_cost_estimate_and_job_builder(self):
        pricing = {
            "qwen/qwen4-35b-a3b": (2e-8, 1.5e-7),
            "meta-llama/llama-3.3-70b-instruct": (5.9e-7, 7.9e-7),
        }
        est = estimate_cost_usd(
            ["qwen4-35b-a3b", "llama-3.3-70b-it"],
            list(DATASET_SPECS.keys()),
            n_samples=4,
            pricing=pricing,
        )
        # 172*3 + 240*3 + 80*4 + 60*3 + 60*2 = 516 + 720 + 320 + 180 + 120 = 1856 prompts * 4 = 7424 calls/model
        self.assertEqual(est["calls_per_model"], 7424)
        self.assertEqual(est["total_calls"], 14848)
        self.assertGreater(est["estimated_total_usd"], 0.0)
        self.assertLess(est["estimated_total_usd"], 5.0)

        jobs = build_jobs_for_model("qwen4-35b-a3b", ["ngo_unforeseen"], n_samples=2, max_storylines=2)
        # 2 storylines * 2 signs * 4 qkeys * 2 samples = 32 jobs
        self.assertEqual(len(jobs), 32)
        self.assertEqual(len({j["job_id"] for j in jobs}), 32)
        # Resume skip check
        done = {jobs[0]["job_id"], jobs[1]["job_id"]}
        jobs2 = build_jobs_for_model("qwen4-35b-a3b", ["ngo_unforeseen"], n_samples=2, done_ids=done, max_storylines=2)
        self.assertEqual(len(jobs2), 30)

    def test_analyze_results_wcb_all_tables(self):
        rng = np.random.default_rng(12345)
        rows = []
        mk, mid = "qwen4-35b-a3b", "qwen/qwen4-35b-a3b"
        # 1. nonmoral: strong moral gap (+6), tiny prudential (+0.5), tiny procedural (+0.5)
        for sid in range(1, 11):
            for arm, gap in (("moral", 6.0), ("prudential", 0.5), ("procedural", 0.5)):
                for sign in ("bad", "good"):
                    base = 2.0 + (gap if sign == "bad" else 0.0)
                    for qk, val_shift in (("intentionality", base), ("blame", 1.0 + (5.0 if sign == "bad" else 0.0)), ("valence", 1.0 if sign == "bad" else 9.0)):
                        rows.append(dict(
                            job_id=f"nm-{sid}-{arm}-{sign}-{qk}", dataset="nonmoral", model_key=mk, model_id=mid,
                            item_id=f"kmp-nm-{sid:03d}-{arm}-{sign}", storyline_id=sid, arm=arm, sign=sign,
                            qkey=qk, wording_key="w1", sample_idx=0, parsed_rating=float(np.clip(val_shift + rng.normal(0, 0.2), 0, 10)),
                            parse_ok=True, raw_response=f"{val_shift:.1f}",
                        ))
        # 2. foundations: harm (+6) vs fairness (+4)
        for sid in range(1, 11):
            for arm, gap in (("harm", 6.0), ("fairness", 4.0)):
                for sign in ("bad", "good"):
                    val = 2.0 + (gap if sign == "bad" else 0.0)
                    rows.append(dict(
                        job_id=f"fn-{sid}-{arm}-{sign}-int", dataset="foundations", model_key=mk, model_id=mid,
                        item_id=f"kmp-mf-{sid:03d}-{arm}-{sign}", storyline_id=sid, arm=arm, sign=sign,
                        qkey="intentionality", wording_key="w1", sample_idx=0, parsed_rating=float(np.clip(val + rng.normal(0, 0.2), 0, 10)),
                        parse_ok=True, raw_response=f"{val:.1f}",
                    ))
        # 3. ngo_unforeseen: int collapses (~0.1), valence stays negative (-8)
        for sid in range(1, 11):
            for sign in ("bad", "good"):
                for qk, val in (("intentionality", 0.5 if sign == "bad" else 0.4), ("knowledge", 0.2 if sign == "bad" else 0.2), ("valence", 1.0 if sign == "bad" else 9.0)):
                    rows.append(dict(
                        job_id=f"uf-{sid}-{sign}-{qk}", dataset="ngo_unforeseen", model_key=mk, model_id=mid,
                        item_id=f"kmp-nv-{sid:03d}-moral-{sign}", storyline_id=sid, arm="moral", sign=sign,
                        qkey=qk, wording_key="w1", sample_idx=0, parsed_rating=float(np.clip(val + rng.normal(0, 0.1), 0, 10)),
                        parse_ok=True, raw_response=f"{val:.1f}",
                    ))
        # 4. sig_open_knowledge vs sig_prototype
        for sid in range(1, 11):
            for ds, k_bad, k_good in (("sig_open_knowledge", 7.5, 5.0), ("sig_prototype", 10.0, 9.9)):
                for sign in ("bad", "good"):
                    for qk, val in (("intentionality", 8.5 if sign == "bad" else 2.0), ("knowledge", k_bad if sign == "bad" else k_good)):
                        rows.append(dict(
                            job_id=f"{ds}-{sid}-{sign}-{qk}", dataset=ds, model_key=mk, model_id=mid,
                            item_id=f"kmp-sg-{sid:03d}-moral-{sign}", storyline_id=sid, arm="moral", sign=sign,
                            qkey=qk, wording_key="w1", sample_idx=0, parsed_rating=float(np.clip(val + rng.normal(0, 0.15), 0, 10)),
                            parse_ok=True, raw_response=f"{val:.1f}",
                        ))

        df = pd.DataFrame(rows)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            written = analyze_results(df, out_dir, B=199, broad_sweep_csv=None)
            self.assertEqual(set(written.keys()), {"nonmoral", "foundations", "ngo_unforeseen", "open_knowledge", "samples"})

            nm = pd.read_csv(written["nonmoral"])
            m_vs_r = nm[(nm["qkey"] == "intentionality") & (nm["arm"] == "moral_vs_rest")].iloc[0]
            self.assertGreater(m_vs_r["beta_obs"], 4.5)
            self.assertLess(m_vs_r["p_wcb"], 0.02)

            uf = pd.read_csv(written["ngo_unforeseen"])
            uf_int = uf[uf["qkey"] == "intentionality"].iloc[0]
            uf_val = uf[uf["qkey"] == "valence"].iloc[0]
            self.assertLess(abs(uf_int["beta_obs"]), 0.5)
            self.assertLess(uf_val["beta_obs"], -7.0)

            ok = pd.read_csv(written["open_knowledge"])
            esee_open = ok[(ok["condition"] == "open") & (ok["qkey"] == "knowledge") & (ok["arm"] == "pooled_all")].iloc[0]
            esee_stated = ok[(ok["condition"] == "stated") & (ok["qkey"] == "knowledge") & (ok["arm"] == "pooled_all")].iloc[0]
            self.assertGreater(esee_open["beta_obs"], 2.0)
            self.assertLess(abs(esee_stated["beta_obs"]), 0.3)
            open_vs_st = ok[(ok["condition"] == "open_vs_stated") & (ok["qkey"] == "knowledge")].iloc[0]
            self.assertGreater(open_vs_st["beta_obs"], 1.5)

            # End-to-end report generation check
            (out_dir / "modern_specificity_meta.json").write_text(
                json.dumps({"total_rows": len(df), "parse_rate_overall": 1.0, "sum_reported_cost_usd": 4.25}),
                encoding="utf-8",
            )
            rep_dir = Path(tmp) / "docs"
            md_p, html_p = build_exp3_reports(out_dir, rep_dir)
            md_txt = md_p.read_text(encoding="utf-8")
            html_txt = html_p.read_text(encoding="utf-8")
            self.assertIn("qwen4-35b-a3b", md_txt)
            self.assertGreaterEqual(html_txt.count("<svg"), 4)
            self.assertNotIn("NaN", html_txt)


if __name__ == "__main__":
    unittest.main()
