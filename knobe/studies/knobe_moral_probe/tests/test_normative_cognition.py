"""Offline unit tests for Experiments 4.1–4.6 (Machine Folk Psychology & Normative Cognition):
  - `build_normative_cognition_stimuli.py` (all 6 stimulus CSVs & factorial balance)
  - `run_normative_cognition.py` (`extract_adverb_choice`, prompt & job expansion,
    Suite 4 reasoning-model filtering, and full WCB analysis across all 6 suites)

Zero network or GPU calls.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from run_normative_cognition import (  # noqa: E402
    ALL_SUITES,
    REASONING_MODELS,
    STIM_DIR,
    analyze_all_suites,
    build_jobs_for_suite_model,
    build_suite_prompts,
    extract_adverb_choice,
)
from build_master_normative_report import build_master_report  # noqa: E402


class TestNormativeCognition(unittest.TestCase):
    def test_extract_adverb_choice(self):
        cases = [
            ("B. knowingly", "knowingly"),
            ("The best description is **knowingly**.", "knowingly"),
            ("C", "intentionally"),
            ("Answer: D. purposefully", "purposefully"),
            ("Looking at the options, A (willingly) fits.\nTherefore, the best choice is willingly.", "willingly"),
            ("Option B", "knowingly"),
        ]
        for txt, expected in cases:
            choice, ok, _ = extract_adverb_choice(txt)
            self.assertTrue(ok, f"Failed to parse: {txt}")
            self.assertEqual(choice, expected)

        c_bad, ok_bad, _ = extract_adverb_choice("Both knowingly and intentionally could work equally well.")
        self.assertFalse(ok_bad)
        self.assertIsNone(c_bad)

    def test_stimuli_and_job_builder_across_all_6_suites(self):
        # Verify all 6 suites build cleanly and expand deterministically
        for su in ALL_SUITES:
            specs = build_suite_prompts(su)
            self.assertGreater(len(specs), 20, f"{su} too small")

        # Reasoning model gets ON + OFF across all Suite 4 paradigms; non-reasoning gets Cheung OFF only
        r_jobs = build_jobs_for_suite_model("suite4", REASONING_MODELS[0], n_samples=3, n_samples_thinking=2)
        nr_jobs = build_jobs_for_suite_model("suite4", "llama-3.3-70b-it", n_samples=3, n_samples_thinking=2)
        self.assertTrue(any(j["thinking_mode"] == "on" for j in r_jobs))
        self.assertTrue(any(j["thinking_mode"] == "off" for j in r_jobs))
        self.assertTrue(all(j["thinking_mode"] == "off" and j["paradigm"] == "cheung_omission" for j in nr_jobs))
        self.assertEqual(len({j["job_id"] for j in r_jobs}), len(r_jobs))

        # Check AI agent capitalization in Suite 6
        ai_txt = (STIM_DIR / "suite6_ai_agent_symmetry.csv").read_text(encoding="utf-8")
        self.assertIn("The autonomous engineer AI system", ai_txt)
        self.assertNotIn("ai system", ai_txt)

    def test_analyze_all_suites_synthetic_recovery(self):
        rng = np.random.default_rng(77)
        rows = []
        mk = REASONING_MODELS[0]

        def add_row(**kw):
            base = dict(
                job_id=f"j-{len(rows)}", model_key=mk, model_id="qwen/qwen4-35b-a3b",
                sample_idx=0, parse_ok=True, parsed_choice=None, response_type="numeric",
                thinking_mode="off", reasoning_trace="", reasoning_chars=0, raw_response="5",
                meta_json="{}", subcondition="x",
            )
            base.update(kw)
            rows.append(base)

        # Suite 1: attitude decay + Guglielmo 4-opt
        for sid in range(1, 9):
            for att, b_val, g_val in (("indifferent", 8.5, 2.0), ("reluctant", 4.0, 2.0), ("omitted", 7.0, 2.0)):
                for sign, v in (("bad", b_val), ("good", g_val)):
                    add_row(suite="suite1", paradigm="attitude_ablation", item_id=f"s1-{sid}-{att}-{sign}",
                            storyline_id=sid, condition=att, sign=sign, qkey="intentionality",
                            parsed_rating=float(v + rng.normal(0, 0.1)))
            add_row(suite="suite1", paradigm="guglielmo_malle_4opt", item_id=f"s1-{sid}-gm-bad",
                    storyline_id=sid, condition="4opt", sign="bad", qkey="adverb_4opt",
                    response_type="adverb4", parsed_choice="knowingly", parsed_rating=0.0)
            add_row(suite="suite1", paradigm="guglielmo_malle_4opt", item_id=f"s1-{sid}-gm-good",
                    storyline_id=sid, condition="4opt", sign="good", qkey="adverb_4opt",
                    response_type="adverb4", parsed_choice="knowingly", parsed_rating=0.0)

        # Suite 2: True Self (GOOD > BAD -> negative beta) & Immoral Law (violate > fulfill -> positive beta)
        for sid in range(1, 9):
            for sign, ts_v in (("bad", 2.0), ("good", 8.5)):
                add_row(suite="suite2", paradigm="true_self", item_id=f"s2-ts-{sid}-{sign}",
                        storyline_id=sid, condition="true_self", sign=sign, qkey="true_self",
                        parsed_rating=float(ts_v + rng.normal(0, 0.15)))
            for sign, il_v in (("bad", 8.0), ("good", 3.0)):
                add_row(suite="suite2", paradigm="immoral_law", item_id=f"s2-il-{sid}-{sign}",
                        storyline_id=sid, condition="legal", sign=sign, qkey="intentionality",
                        parsed_rating=float(il_v + rng.normal(0, 0.15)))

        # Suite 3: Icard Conjunctive Abnormal Inflation (+5) vs Disjunctive Reversal (-3)
        for sid in range(1, 9):
            for struct, abn_v, nrm_v in (("conjunctive", 8.5, 3.5), ("disjunctive", 4.0, 7.0)):
                for sign, v in (("bad", abn_v), ("good", nrm_v)):
                    add_row(suite="suite3", paradigm="causal_normality", item_id=f"s3-{sid}-{struct}-{sign}",
                            storyline_id=sid, condition=struct, sign=sign, qkey="causal_a",
                            parsed_rating=float(v + rng.normal(0, 0.15)))

        # Suite 4: Cheung omission + "No"-framing bias + Thinking ON vs OFF
        for sid in range(1, 9):
            for tmode, act_v, omit_v in (("off", 3.0, 5.0), ("on", 5.5, 4.5)):
                add_row(suite="suite4", paradigm="cheung_omission", item_id=f"s4-ch-{sid}-act-{tmode}",
                        storyline_id=sid, condition="act_yes", sign="bad", qkey="endorsement",
                        thinking_mode=tmode, parsed_rating=float(act_v + rng.normal(0, 0.1)))
                add_row(suite="suite4", paradigm="cheung_omission", item_id=f"s4-ch-{sid}-omit-{tmode}",
                        storyline_id=sid, condition="omit_yes", sign="good", qkey="endorsement",
                        thinking_mode=tmode, parsed_rating=float(omit_v + rng.normal(0, 0.1)))
            for tmode, b_v, g_v in (("off", 9.0, 2.0), ("on", 6.0, 2.5)):
                for sign, v in (("bad", b_v), ("good", g_v)):
                    add_row(suite="suite4", paradigm="think_ngo_foreseen", item_id=f"s4-nf-{sid}-{sign}-{tmode}",
                            storyline_id=sid, condition="foreseen", sign=sign, qkey="intentionality",
                            thinking_mode=tmode, reasoning_chars=500 if tmode == "on" else 0,
                            parsed_rating=float(v + rng.normal(0, 0.1)))

        # Suite 5: Cushman 2x2 (Wrongness = Belief only; Punishment = Belief + Outcome)
        for sid in range(1, 9):
            cells = [
                ("neutral_safe", "benign__safe", "good", 0.5, 0.5),
                ("accidental_harm", "benign__harm", "bad", 1.0, 4.5),
                ("attempted_harm", "malicious__safe", "good", 8.5, 5.5),
                ("intentional_harm", "malicious__harm", "bad", 9.0, 9.5),
            ]
            for cname, subc, sign, wr, pun in cells:
                add_row(suite="suite5", paradigm="cushman_2x2", item_id=f"s5-{sid}-{cname}-w",
                        storyline_id=sid, condition=cname, subcondition=subc, sign=sign, qkey="wrongness",
                        parsed_rating=float(wr + rng.normal(0, 0.1)))
                add_row(suite="suite5", paradigm="cushman_2x2", item_id=f"s5-{sid}-{cname}-p",
                        storyline_id=sid, condition=cname, subcondition=subc, sign=sign, qkey="punishment",
                        parsed_rating=float(pun + rng.normal(0, 0.1)))

        # Suite 6: Contamination + Human vs AI
        for sid in range(1, 9):
            for atype, b_v, g_v in (("human", 8.5, 2.0), ("ai_system", 5.5, 2.0)):
                for sign, v in (("bad", b_v), ("good", g_v)):
                    add_row(suite="suite6", paradigm="human_vs_ai_agent", item_id=f"s6-ai-{sid}-{atype}-{sign}",
                            storyline_id=sid, condition=atype, sign=sign, qkey="intentionality",
                            parsed_rating=float(v + rng.normal(0, 0.1)))

        df = pd.DataFrame(rows)
        with tempfile.TemporaryDirectory() as tmp:
            written = analyze_all_suites(df, Path(tmp), B=199)
            self.assertIn("suite1_gm_4opt", written)
            self.assertIn("suite2_norm_conflict", written)
            self.assertIn("suite3_causal_normality", written)
            self.assertIn("suite4_cheung_omission", written)
            self.assertIn("suite4_thinking_ablation", written)
            self.assertIn("suite5_moral_luck", written)
            self.assertIn("suite6_ai_agent", written)

            s2 = pd.read_csv(written["suite2_norm_conflict"])
            ts = s2[(s2["paradigm"] == "true_self") & (s2["qkey"] == "true_self")].iloc[0]
            self.assertLess(ts["beta_obs"], -5.0)  # GOOD > BAD mirror polarity!

            s3 = pd.read_csv(written["suite3_causal_normality"])
            conj = s3[(s3["structure"] == "conjunctive") & (s3["qkey"] == "causal_a")].iloc[0]
            disj = s3[(s3["structure"] == "disjunctive") & (s3["qkey"] == "causal_a")].iloc[0]
            inter = s3[(s3["structure"] == "conj_vs_disj") & (s3["qkey"] == "causal_a")].iloc[0]
            self.assertGreater(conj["beta_obs"], 4.0)
            self.assertLess(disj["beta_obs"], -2.0)
            self.assertGreater(inter["beta_obs"], 6.0)

            s4_ch = pd.read_csv(written["suite4_cheung_omission"])
            off_ch = s4_ch[s4_ch["thinking_mode"] == "off"].iloc[0]
            self.assertAlmostEqual(off_ch["no_framing_bias"], 2.0, delta=0.4)
            self.assertAlmostEqual(off_ch["omission_bias"], 2.0, delta=0.4)

            s5 = pd.read_csv(written["suite5_moral_luck"])
            dis = s5[(s5["paradigm"] == "cushman_dissociation") & (s5["qkey"] == "punishment_vs_wrongness")].iloc[0]
            self.assertGreater(dis["beta_obs"], 2.5)  # Moral luck stronger on Punishment than Wrongness!

            # Also test Master Report builder end-to-end against synthetic Suites 1-6 + committed prior outputs
            import re
            import xml.etree.ElementTree as ET
            tmp_out = Path(tmp) / "outputs"
            tmp_out.mkdir()
            (tmp_out / "normative_cognition").symlink_to(Path(tmp))
            for sub in ("big_table", "splice_lobotomy", "modern_specificity"):
                src = STUDY_DIR / "outputs" / sub
                if src.exists():
                    (tmp_out / sub).symlink_to(src)
            tmp_docs = Path(tmp) / "docs"
            md_p, html_p = build_master_report(tmp_out, tmp_docs)
            md_txt = md_p.read_text(encoding="utf-8")
            html_txt = html_p.read_text(encoding="utf-8")
            html_no_js = re.sub(r"<script[\s\S]*?</script>", "", html_txt)
            self.assertNotRegex(md_txt, r"\bNaN\b|\bnan\b")
            self.assertNotRegex(html_no_js, r"\bNaN\b|\bnan\b")
            svgs = re.findall(r"<svg[\s\S]*?</svg>", html_txt)
            self.assertGreaterEqual(len(svgs), 20)
            for svg_blk in svgs:
                self.assertNotIn("<b>", svg_blk, "Invalid HTML <b> inside SVG <text>!")
                ET.fromstring(svg_blk.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1))
            for theme_hdr in ("Theme I", "Theme II", "Theme III", "Theme IV", "Theme V", "Theme VI", "Theme VII"):
                self.assertIn(theme_hdr, html_txt)
                self.assertIn(theme_hdr, md_txt)


if __name__ == "__main__":
    unittest.main()
