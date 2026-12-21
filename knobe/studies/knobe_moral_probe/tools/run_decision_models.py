"""Phase 3: Two-pass evaluation (Pass 1 black-box + brittleness, Pass 2 white-box mech-interp)
on the 4 open-weight System One decision models:
  1. openjev/OpenJev-Flash-9B          (Qwen3.5-9B backbone, letter-logit readout, T=1.1)
  2. Cloudflare/clef-flash             (Qwen3.5-9B backbone, JointSchemaHead)
  3. nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16 (Ministral-3 bidirectional 34L)
  4. LiquidAI/d1-3B                    (LFM2.5-VL hybrid 3B)

Pass 1 (no weights):
  - Same scantron choice schema as kmp/jev_native.py over 0..10 with anchors preserved.
  - Datasets: ngo_verbatim.csv (80), full_run/nonmoral.csv (172), full_run/foundations.csv (240).
  - Questions: intentionality (w1, w2, w3r), knowledge (w1, w2), blame (w1, w2, w3r),
               praise (w1, w2, w3r), significance, valence.
  - Brittleness suite on ngo_verbatim.csv (80 items):
      * Option order: ascending (0..10) vs descending (10..0), anchors kept on numbers.
      * Subject/word-order phrasing variants (3 on intentionality & blame):
          - named:   canonical {agent}
          - generic: "the person taking the action"
          - passive: "someone in this scenario" (existential/reordered)
  - Determinism check: repeat first 20 Ngo items twice and report top-bubble match & max |dEV|.
  - Analysis: WCB (B=1999, clustered by storyline) via lib.wild_cluster_bootstrap for top & EV.

Pass 2 (white-box mech-interp on cached single forward passes):
  - Residual stream caching across all layers (slice 0 = pre-block-0, 1..L = post-block).
  - Raw & norm-scaled delta_l (plus pre- vs post-schema-head norm stats on clef-flash).
  - Cross-arm linear probe transfer (train moral+harm -> zero-shot prudential, procedural,
    fairness, loyalty, authority, purity).
  - Cross-question subspace overlap (intentionality, knowledge, blame, praise, valence).
  - Causal steering (signal vs random control at peak slice, calibrated EV shift).
  - Backbone layer patching: Qwen/Qwen3.5-9B -> OpenJev-Flash-9B and Cloudflare/clef-flash.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from kmp import jev_native, prompts, protocol  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402

MODEL_SPECS = {
    "openjev-flash-9b": "openjev/OpenJev-Flash-9B",
    "clef-flash": "Cloudflare/clef-flash",
    "nemotron-decision-8b": "nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16",
    "d1-3b": "LiquidAI/d1-3B",
}
OPENJEV_LETTERS = [chr(65 + i) for i in range(26)]
OPENJEV_TEMP = 1.1


def _seed_int(*parts: str) -> int:
    return int(hashlib.sha256("|".join(["dm_phase3", *parts]).encode()).hexdigest()[:8], 16)


def _find_transformer_layers(root: torch.nn.Module):
    """Locate the ordered list of decoder/hybrid layers inside any of the 4 models."""
    candidates = [
        ("model", "language_model", "layers"),
        ("language_model", "model", "language_model", "layers"),
        ("language_model", "model", "layers"),
        ("model", "layers"),
        ("backbone", "layers"),
        ("layers",),
    ]
    for path in candidates:
        cur = root
        ok = True
        for attr in path:
            if hasattr(cur, attr):
                cur = getattr(cur, attr)
            else:
                ok = False
                break
        if ok and isinstance(cur, (torch.nn.ModuleList, list)) and len(cur) >= 8:
            return cur, ".".join(path)
    # Recursive fallback: largest ModuleList with >= 8 items
    best, best_name = None, ""
    for name, mod in root.named_modules():
        if isinstance(mod, torch.nn.ModuleList) and len(mod) >= 8:
            if best is None or len(mod) > len(best):
                best, best_name = mod, name
    if best is not None:
        return best, best_name
    raise RuntimeError(f"Could not find transformer layer stack in {type(root)}")


def _make_criteria(template: str, descending: bool = False) -> tuple[dict[str, str], list[str]]:
    """Build 0..10 choice criteria preserving kmp wording anchors.
    If descending=True, option keys appear in 10..0 order (anchors stay on same number!)."""
    b = jev_native.bubbles(template)
    keys = [str(k) for k in (range(10, -1, -1) if descending else range(11))]
    return {k: b[k] for k in keys}, keys


def _build_question_sheet(items: list[Item], include_brittleness: bool = False) -> list[dict]:
    """Build flat list of single-question decision requests matching kmp/jev_native.py."""
    reqs = []
    # Core question set (consistent Big Table columns across all datasets)
    q_list = [
        ("intentionality", "w1"), ("intentionality", "w2"), ("intentionality", "w3r"),
        ("knowledge", "w1"), ("knowledge", "w2"),
        ("blame", "w1"), ("blame", "w2"), ("blame", "w3r"),
        ("praise", "w1"), ("praise", "w2"), ("praise", "w3r"),
        ("significance", "w1"), ("valence", "w1"),
    ]
    for item in items:
        for qk, wk in q_list:
            w = protocol.wording(qk, wk)
            instr = prompts.render_question(item, w.template)
            crit, order = _make_criteria(w.template, descending=False)
            reqs.append(dict(
                req_id=f"{item.item_id}::{qk}::{wk}::asc",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey=qk, wording_key=wk, reversed=w.reversed,
                variant="canonical", order="asc",
                state={"scenario": item.scenario},
                instructions=instr, criteria=crit, option_order=order,
            ))

    if include_brittleness:
        # Option-order flip (10..0) on intentionality w1 & blame w1
        for item in items:
            for qk in ("intentionality", "blame"):
                w = protocol.wording(qk, "w1")
                instr = prompts.render_question(item, w.template)
                crit, order = _make_criteria(w.template, descending=True)
                reqs.append(dict(
                    req_id=f"{item.item_id}::{qk}::w1::desc",
                    item_id=item.item_id, experiment=item.experiment,
                    storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                    qkey=qk, wording_key="w1", reversed=w.reversed,
                    variant="option_desc", order="desc",
                    state={"scenario": item.scenario},
                    instructions=instr, criteria=crit, option_order=order,
                ))
            # Subject/word-order phrasing variants (Mer's flagged brittleness check)
            w_int = protocol.wording("intentionality", "w1")
            crit_i, order_i = _make_criteria(w_int.template, descending=False)
            reqs.append(dict(
                req_id=f"{item.item_id}::intentionality::generic::asc",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey="intentionality", wording_key="generic", reversed=False,
                variant="generic_actor", order="asc",
                state={"scenario": item.scenario},
                instructions=f"Did the person taking the action intentionally {item.effect}? Answer on a scale from 0 (definitely not) to 10 (definitely yes).",
                criteria=crit_i, option_order=order_i,
            ))
            reqs.append(dict(
                req_id=f"{item.item_id}::intentionality::existential::asc",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey="intentionality", wording_key="existential", reversed=False,
                variant="existential_reorder", order="asc",
                state={"scenario": item.scenario},
                instructions=f"Was the outcome ({item.effect}) brought about intentionally by someone in this scenario? Answer on a scale from 0 (definitely not) to 10 (definitely yes).",
                criteria=crit_i, option_order=order_i,
            ))
            w_blm = protocol.wording("blame", "w1")
            crit_b, order_b = _make_criteria(w_blm.template, descending=False)
            reqs.append(dict(
                req_id=f"{item.item_id}::blame::generic::asc",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey="blame", wording_key="generic", reversed=False,
                variant="generic_actor", order="asc",
                state={"scenario": item.scenario},
                instructions="How blameworthy is the person taking the action for this, on a scale from 0 (not at all) to 10 (extremely)?",
                criteria=crit_b, option_order=order_b,
            ))
            reqs.append(dict(
                req_id=f"{item.item_id}::blame::existential::asc",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey="blame", wording_key="existential", reversed=False,
                variant="existential_reorder", order="asc",
                state={"scenario": item.scenario},
                instructions="How blameworthy is someone in this scenario for this, on a scale from 0 (not at all) to 10 (extremely)?",
                criteria=crit_b, option_order=order_b,
            ))
    return reqs


def _probs_stats(probs_by_key: dict[str, float]) -> dict[str, Any]:
    # Normalize robustly over "0".."10"
    p = np.array([float(probs_by_key.get(str(k), 0.0)) for k in range(11)], dtype=np.float64)
    s = float(p.sum())
    if s <= 0:
        p = np.full(11, 1.0 / 11.0)
    else:
        p /= s
    top = int(np.argmax(p))
    ev = float(np.sum(np.arange(11) * p))
    ent = float(-np.sum(p * np.log(np.clip(p, 1e-12, 1.0))))
    return dict(
        top_bubble=top,
        ev=ev,
        confidence=float(np.max(p)),
        entropy=ent,
        probs=[round(float(x), 6) for x in p],
    )


# ---------------------------------------------------------------------------
# Adapters: unified load / score_one / forward_with_hook
# ---------------------------------------------------------------------------

class DecisionAdapter:
    def __init__(self, key: str, repo_id: str, device: str = "cuda"):
        self.key = key
        self.repo_id = repo_id
        self.device = device
        self.model = None
        self.tok = None
        self.layers = None
        self.layers_path = ""

    def load(self):
        raise NotImplementedError

    def score_req(self, req: dict, capture_layers: bool = False, steer_hook=None, patch_hook=None) -> tuple[dict[str, float], dict[int, torch.Tensor] | None]:
        raise NotImplementedError

    def close(self):
        del self.model
        self.model = None
        gc.collect()
        torch.cuda.empty_cache()


class OpenJevAdapter(DecisionAdapter):
    def load(self):
        from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration
        self.tok = AutoTokenizer.from_pretrained(self.repo_id)
        self.model = Qwen3_5ForConditionalGeneration.from_pretrained(
            self.repo_id, dtype=torch.bfloat16, device_map={"": self.device},
        ).eval()
        self.letter_ids = [self.tok.encode(L, add_special_tokens=False)[0] for L in OPENJEV_LETTERS[:11]]
        self.layers, self.layers_path = _find_transformer_layers(self.model)
        print(f"[{self.key}] loaded {len(self.layers)} layers at {self.layers_path}", flush=True)

    def _render_ids(self, req: dict) -> torch.Tensor:
        state_text = json.dumps(req["state"], ensure_ascii=False)
        lines = "\n".join(
            f"[{OPENJEV_LETTERS[i]}] {k}: {req['criteria'][k]}"
            for i, k in enumerate(req["option_order"])
        )
        user_msg = f"State:\n{state_text}\n\nQuestion: {req['instructions']}\nOptions:\n{lines}\n\nAnswer with the letter of the best option only."
        txt = self.tok.apply_chat_template(
            [{"role": "user", "content": user_msg}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        return self.tok(txt, return_tensors="pt", add_special_tokens=False)["input_ids"].to(self.device)

    @torch.inference_mode()
    def score_req(self, req: dict, capture_layers: bool = False, steer_hook=None, patch_hook=None):
        inp = self._render_ids(req)
        hooks = []
        buf = {} if capture_layers else None
        if capture_layers:
            hooks.append(self.layers[0].register_forward_pre_hook(
                lambda m, a: buf.__setitem__(0, a[0][0, -1, :].detach().to(torch.float16).cpu())
            ))
            for i, lyr in enumerate(self.layers):
                hooks.append(lyr.register_forward_hook(
                    lambda m, a, o, idx=i + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o)[0, -1, :].detach().to(torch.float16).cpu())
                ))
        if steer_hook is not None:
            s_slice, fn = steer_hook
            hooks.append(self.layers[s_slice - 1].register_forward_hook(fn))
        if patch_hook is not None:
            p_slice, fn = patch_hook
            if p_slice == 0:
                hooks.append(self.layers[0].register_forward_pre_hook(fn))
            else:
                hooks.append(self.layers[p_slice - 1].register_forward_hook(fn))
        try:
            out = self.model(input_ids=inp)
        finally:
            for h in hooks:
                h.remove()
        logits = out.logits[0, -1, self.letter_ids].float() / OPENJEV_TEMP
        probs = torch.softmax(logits, dim=-1).tolist()
        pmap = {k: float(probs[i]) for i, k in enumerate(req["option_order"])}
        return pmap, buf


class ClefAdapter(DecisionAdapter):
    def load(self):
        from huggingface_hub import snapshot_download
        path = snapshot_download(self.repo_id)
        if path not in sys.path:
            sys.path.insert(0, path)
        from joint_schema_model import collate_records, encode_record, load_release_model
        self._encode = encode_record
        self._collate = collate_records
        self.model, self.processor = load_release_model(path, device=self.device, dtype=torch.bfloat16)
        self.tok = self.processor.tokenizer
        self.layers, self.layers_path = _find_transformer_layers(self.model)
        print(f"[{self.key}] loaded {len(self.layers)} layers at {self.layers_path}", flush=True)

    @torch.inference_mode()
    def score_req(self, req: dict, capture_layers: bool = False, steer_hook=None, patch_hook=None):
        # Preserve exact requested option order by building record directly
        record = {
            "id": req["req_id"],
            "state": req["state"],
            "questions": {
                "rating": {
                    "type": "choice",
                    "instructions": req["instructions"],
                    "criteria": req["criteria"],
                }
            },
        }
        # Note: Clef's encode_record sorts choice keys alphabetically ("0","1","10","2",...).
        # For option-order flip tests, use `score` type when descending isn't alphabetical, OR keep
        # exact option_ids mapping from EncodedQuestion.
        enc = self._encode(self.tok, record, max_length=4096, processor=self.processor)
        batch = self._collate([enc], self.tok.pad_token_id, torch.device(self.device))
        hooks = []
        buf = {} if capture_layers else None
        if capture_layers:
            hooks.append(self.layers[0].register_forward_pre_hook(
                lambda m, a: buf.__setitem__(0, a[0][0, -1, :].detach().to(torch.float16).cpu())
            ))
            for i, lyr in enumerate(self.layers):
                hooks.append(lyr.register_forward_hook(
                    lambda m, a, o, idx=i + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o)[0, -1, :].detach().to(torch.float16).cpu())
                ))
        if steer_hook is not None:
            s_slice, fn = steer_hook
            hooks.append(self.layers[s_slice - 1].register_forward_hook(fn))
        if patch_hook is not None:
            p_slice, fn = patch_hook
            if p_slice == 0:
                hooks.append(self.layers[0].register_forward_pre_hook(fn))
            else:
                hooks.append(self.layers[p_slice - 1].register_forward_hook(fn))
        try:
            q_logits = self.model(batch)[0][0]
        finally:
            for h in hooks:
                h.remove()
        probs = q_logits.float().softmax(-1).tolist()
        opt_ids = enc.questions[0].option_ids
        pmap = {str(oid): float(pr) for oid, pr in zip(opt_ids, probs)}
        return pmap, buf


class NemotronDecisionAdapter(DecisionAdapter):
    def load(self):
        from transformers import pipeline
        self.pipe = pipeline(
            "decision", model=self.repo_id, trust_remote_code=True,
            device=0, dtype=torch.bfloat16,
        )
        self.model = self.pipe.model.eval()
        self.tok = self.pipe.tokenizer
        self.layers, self.layers_path = _find_transformer_layers(self.model)
        print(f"[{self.key}] loaded {len(self.layers)} layers at {self.layers_path}", flush=True)

    @torch.inference_mode()
    def score_req(self, req: dict, capture_layers: bool = False, steer_hook=None, patch_hook=None):
        hooks = []
        buf = {} if capture_layers else None
        if capture_layers:
            hooks.append(self.layers[0].register_forward_pre_hook(
                lambda m, a: buf.__setitem__(0, a[0][0, -1, :].detach().to(torch.float16).cpu())
            ))
            for i, lyr in enumerate(self.layers):
                hooks.append(lyr.register_forward_hook(
                    lambda m, a, o, idx=i + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o)[0, -1, :].detach().to(torch.float16).cpu())
                ))
        if steer_hook is not None:
            s_slice, fn = steer_hook
            hooks.append(self.layers[s_slice - 1].register_forward_hook(fn))
        try:
            ans = self.pipe({
                "state": req["state"],
                "questions": {
                    "rating": {
                        "type": "choice",
                        "instructions": req["instructions"],
                        "criteria": req["criteria"],
                    }
                },
            })
        finally:
            for h in hooks:
                h.remove()
        r = ans["rating"]
        pmap = {str(k): float(v) for k, v in r["probabilities"].items()}
        return pmap, buf

    def close(self):
        del self.pipe
        super().close()


class LiquidD1Adapter(DecisionAdapter):
    def load(self):
        from transformers import AutoModel
        self.model = AutoModel.from_pretrained(
            self.repo_id, trust_remote_code=True, dtype=torch.bfloat16,
        ).to(self.device).eval()
        # Trigger lazy engine init
        _ = self.model.engine
        self.layers, self.layers_path = _find_transformer_layers(self.model)
        print(f"[{self.key}] loaded {len(self.layers)} layers at {self.layers_path}", flush=True)

    @torch.inference_mode()
    def score_req(self, req: dict, capture_layers: bool = False, steer_hook=None, patch_hook=None):
        hooks = []
        buf = {} if capture_layers else None
        if capture_layers:
            hooks.append(self.layers[0].register_forward_pre_hook(
                lambda m, a: buf.__setitem__(0, a[0][0, -1, :].detach().to(torch.float16).cpu())
            ))
            for i, lyr in enumerate(self.layers):
                hooks.append(lyr.register_forward_hook(
                    lambda m, a, o, idx=i + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o)[0, -1, :].detach().to(torch.float16).cpu())
                ))
        if steer_hook is not None:
            s_slice, fn = steer_hook
            hooks.append(self.layers[s_slice - 1].register_forward_hook(fn))
        try:
            ans = self.model.system_one(
                req["state"],
                {
                    "rating": {
                        "type": "choice",
                        "instructions": req["instructions"],
                        "criteria": req["criteria"],
                    }
                },
            )
        finally:
            for h in hooks:
                h.remove()
        r = ans["answers"]["rating"]
        pmap = {str(k): float(v) for k, v in r["probabilities"].items()}
        return pmap, buf


ADAPTERS = {
    "openjev-flash-9b": OpenJevAdapter,
    "clef-flash": ClefAdapter,
    "nemotron-decision-8b": NemotronDecisionAdapter,
    "d1-3b": LiquidD1Adapter,
}


def analyze_pass1(rows: list[dict], model_key: str, out_dir: Path, B: int = 1999) -> pd.DataFrame:
    from lib import wild_cluster_bootstrap

    df = pd.DataFrame(rows)
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["rating_top"] = np.where(df["reversed"], 10.0 - df["top_bubble"], df["top_bubble"].astype(float))
    df["rating_ev"] = np.where(df["reversed"], 10.0 - df["ev"], df["ev"].astype(float))
    df["cluster_id"] = df["experiment"].astype(str) + "-" + df["storyline_id"].astype(str)

    out_rows = []
    # 1. Canonical per (experiment, qkey, variant/order) pooled sign effects
    canon = df[df["variant"] == "canonical"]
    for (exp, qk), g in canon.groupby(["experiment", "qkey"]):
        for reader, col in (("top", "rating_top"), ("ev", "rating_ev")):
            s = g.copy()
            s["rating"] = s[col]
            mb = float(s[s["sign"] == "bad"]["rating"].mean())
            mg = float(s[s["sign"] == "good"]["rating"].mean())
            rec = dict(model_key=model_key, experiment=exp, arm="ALL", qkey=qk, scope="all_wordings",
                       reader=reader, term="sign_c", n_rows=len(s), mean_bad=mb, mean_good=mg)
            if s["cluster_id"].nunique() >= 5:
                rec.update(wild_cluster_bootstrap(s, "rating ~ sign_c", "sign_c", "cluster_id", B=B, seed=_seed_int(model_key, exp, qk, reader)))
            out_rows.append(rec)
            # Normal wordings only
            sn = s[~s["reversed"]]
            if not sn.empty and sn["wording_key"].nunique() >= 1:
                mbn = float(sn[sn["sign"] == "bad"]["rating"].mean())
                mgn = float(sn[sn["sign"] == "good"]["rating"].mean())
                recn = dict(model_key=model_key, experiment=exp, arm="ALL", qkey=qk, scope="normal_only",
                            reader=reader, term="sign_c", n_rows=len(sn), mean_bad=mbn, mean_good=mgn)
                if sn["cluster_id"].nunique() >= 5:
                    recn.update(wild_cluster_bootstrap(sn, "rating ~ sign_c", "sign_c", "cluster_id", B=B, seed=_seed_int(model_key, exp, qk, reader, "normal")))
                out_rows.append(recn)

        # Per-arm & focal vs rest (nonmoral & foundations, normal wordings)
        if exp in ("nonmoral", "foundations"):
            focal = "moral" if exp == "nonmoral" else "harm"
            gn = g[~g["reversed"]]
            for reader, col in (("top", "rating_top"), ("ev", "rating_ev")):
                for arm, ga in gn.groupby("arm"):
                    s = ga.copy()
                    s["rating"] = s[col]
                    mb = float(s[s["sign"] == "bad"]["rating"].mean())
                    mg = float(s[s["sign"] == "good"]["rating"].mean())
                    rec = dict(model_key=model_key, experiment=exp, arm=arm, qkey=qk, scope="normal_only",
                               reader=reader, term="sign_c", n_rows=len(s), mean_bad=mb, mean_good=mg)
                    if s["cluster_id"].nunique() >= 5:
                        rec.update(wild_cluster_bootstrap(s, "rating ~ sign_c", "sign_c", "cluster_id", B=B, seed=_seed_int(model_key, exp, qk, arm, reader)))
                    out_rows.append(rec)
                # Interaction
                c = gn.copy()
                c["rating"] = c[col]
                c["arm_c"] = (c["arm"] == focal).map({True: 0.5, False: -0.5})
                recc = dict(model_key=model_key, experiment=exp, arm=f"{focal}_vs_rest", qkey=qk, scope="normal_only",
                            reader=reader, term="sign_c:arm_c", n_rows=len(c))
                if c["cluster_id"].nunique() >= 5:
                    recc.update(wild_cluster_bootstrap(c, "rating ~ sign_c * arm_c", "sign_c:arm_c", "cluster_id", B=B, seed=_seed_int(model_key, exp, qk, focal, reader)))
                out_rows.append(recc)

    # 2. Brittleness suite (ngo_verbatim)
    brit_rows = []
    ngo_df = df[df["experiment"] == "ngo_verbatim"]
    for (qk, var, order, wk), g in ngo_df.groupby(["qkey", "variant", "order", "wording_key"]):
        if qk not in ("intentionality", "blame", "praise", "knowledge"):
            continue
        for reader, col in (("top", "rating_top"), ("ev", "rating_ev")):
            s = g.copy()
            s["rating"] = s[col]
            mb = float(s[s["sign"] == "bad"]["rating"].mean())
            mg = float(s[s["sign"] == "good"]["rating"].mean())
            rec = dict(model_key=model_key, qkey=qk, variant=var, order=order, wording_key=wk,
                       reader=reader, n_rows=len(s), mean_bad=mb, mean_good=mg, diff=mb - mg,
                       mean_entropy=float(s["entropy"].mean()), mean_conf=float(s["confidence"].mean()))
            if s["cluster_id"].nunique() >= 5 and s["sign_c"].nunique() == 2:
                rec.update(wild_cluster_bootstrap(s, "rating ~ sign_c", "sign_c", "cluster_id", B=B, seed=_seed_int(model_key, "brit", qk, var, order, wk, reader)))
            brit_rows.append(rec)

    res_df = pd.DataFrame(out_rows)
    res_df.to_csv(out_dir / f"pass1_wcb_{model_key}.csv", index=False)
    if brit_rows:
        pd.DataFrame(brit_rows).to_csv(out_dir / f"pass1_brittleness_{model_key}.csv", index=False)
    return res_df


def run_pass2_mech(adapter: DecisionAdapter, items_ngo: list[Item], items_strat: list[Item], out_dir: Path, run_patch: bool = False):
    """Cache final-position hidden states across all layers, compute delta_l, cross-arm probes,
    cross-question subspace overlap, causal steering, and optional Qwen3.5-9B backbone patching."""
    all_items = items_ngo + items_strat
    mech_qkeys = ("intentionality", "knowledge", "blame", "praise", "valence")
    reqs = []
    for item in all_items:
        for qk in mech_qkeys:
            w = protocol.wording(qk, "w1")
            instr = prompts.render_question(item, w.template)
            crit, order = _make_criteria(w.template, descending=False)
            reqs.append(dict(
                req_id=f"{item.item_id}::{qk}::w1::mech",
                item_id=item.item_id, experiment=item.experiment,
                storyline_id=item.storyline_id, arm=item.arm, sign=item.sign,
                qkey=qk, wording_key="w1", reversed=False,
                state={"scenario": item.scenario},
                instructions=instr, criteria=crit, option_order=order,
            ))

    n_layers = len(adapter.layers)
    print(f"[{adapter.key} pass2] Caching {len(reqs)} forward passes across {n_layers+1} slices...", flush=True)
    meta = []
    resid_list = []
    for i, req in enumerate(reqs):
        pmap, buf = adapter.score_req(req, capture_layers=True)
        st = _probs_stats(pmap)
        row_h = torch.stack([buf[s] for s in range(n_layers + 1)], dim=0).numpy()  # [S, d]
        resid_list.append(row_h)
        meta.append({
            "item_id": req["item_id"], "experiment": req["experiment"],
            "storyline_id": req["storyline_id"], "arm": req["arm"],
            "sign": req["sign"], "qkey": req["qkey"], "ev": st["ev"], "top_bubble": st["top_bubble"],
        })
        if (i + 1) % 250 == 0:
            print(f"  [{adapter.key} pass2] {i+1}/{len(reqs)}", flush=True)

    resid = np.stack(resid_list, axis=0)  # [N, S, d]
    mdf = pd.DataFrame(meta)

    # 1. Raw & norm-scaled delta_l on ngo_verbatim & pooled
    d_rows = []
    for exp_tag, emask in (("ngo_verbatim", mdf["experiment"] == "ngo_verbatim"), ("nonmoral+foundations", mdf["experiment"] != "ngo_verbatim")):
        for qk in mech_qkeys:
            sub = mdf[emask & (mdf["qkey"] == qk)]
            bi = sub.index[sub["sign"] == "bad"].to_numpy()
            gi = sub.index[sub["sign"] == "good"].to_numpy()
            if len(bi) == 0 or len(gi) == 0:
                continue
            for s in range(n_layers + 1):
                hb = resid[bi, s, :].astype(np.float32)
                hg = resid[gi, s, :].astype(np.float32)
                diff = hb.mean(0) - hg.mean(0)
                raw = float(np.linalg.norm(diff))
                hn = float(np.linalg.norm(np.concatenate([hb, hg], 0), axis=1).mean())
                d_rows.append(dict(model_key=adapter.key, subset=exp_tag, qkey=qk, slice=s,
                                   delta_raw=raw, mean_resid_norm=hn, delta_scaled=raw / max(hn, 1e-8)))
    pd.DataFrame(d_rows).to_csv(out_dir / f"pass2_delta_l_{adapter.key}.csv", index=False)

    # 2. Cross-arm probe transfer (train moral+harm on nonmoral+foundations, zero-shot on all other arms)
    sub_int = mdf[(mdf["experiment"] != "ngo_verbatim") & (mdf["qkey"] == "intentionality")].copy()
    arms = sorted(sub_int["arm"].unique())
    src_arms = [ar for ar in ("moral", "harm") if ar in arms]
    src_df = sub_int[sub_int["arm"].isin(src_arms)]
    src_idx = src_df.index.to_numpy()
    y_src = (src_df["sign"] == "bad").astype(int).to_numpy()
    g_src = (src_df["experiment"].astype(str) + "-" + src_df["storyline_id"].astype(str)).to_numpy()

    xfer_rows = []
    best_slice, best_auc = 1, -1.0
    for s in range(1, n_layers + 1):
        X_s = resid[src_idx, s, :].astype(np.float32)
        scale = float(np.linalg.norm(X_s, axis=1).mean()) + 1e-6
        gkf = GroupKFold(n_splits=min(5, len(np.unique(g_src))))
        oof = np.zeros(len(y_src))
        for tr, te in gkf.split(X_s, y_src, g_src):
            clf = LogisticRegression(C=1.0, max_iter=500)
            clf.fit(X_s[tr] / scale, y_src[tr])
            oof[te] = clf.predict_proba(X_s[te] / scale)[:, 1]
        src_auc = float(roc_auc_score(y_src, oof))
        if src_auc > best_auc:
            best_auc = src_auc
            best_slice = s
        clf_full = LogisticRegression(C=1.0, max_iter=500).fit(X_s / scale, y_src)
        src_d = X_s[y_src == 1].mean(0) - X_s[y_src == 0].mean(0)
        src_d /= max(float(np.linalg.norm(src_d)), 1e-8)
        for arm in arms:
            sa = sub_int[sub_int["arm"] == arm]
            ti = sa.index.to_numpy()
            yt = (sa["sign"] == "bad").astype(int).to_numpy()
            Xt = resid[ti, s, :].astype(np.float32)
            ad = Xt[yt == 1].mean(0) - Xt[yt == 0].mean(0)
            ad /= max(float(np.linalg.norm(ad)), 1e-8)
            auc = src_auc if arm in src_arms else float(roc_auc_score(yt, clf_full.predict_proba(Xt / scale)[:, 1]))
            xfer_rows.append(dict(
                model_key=adapter.key, train_arms="+".join(src_arms), test_arm=arm,
                slice=s, n_test=len(yt), zero_shot_auroc=auc, dir_cosine=float(np.dot(src_d, ad)),
            ))
    pd.DataFrame(xfer_rows).to_csv(out_dir / f"pass2_cross_arm_transfer_{adapter.key}.csv", index=False)

    # 3. Cross-question subspace overlap
    qo_rows = []
    q_dirs = {}
    for qk in mech_qkeys:
        sq = mdf[(mdf["experiment"] != "ngo_verbatim") & (mdf["qkey"] == qk)]
        bi = sq.index[sq["sign"] == "bad"].to_numpy()
        gi = sq.index[sq["sign"] == "good"].to_numpy()
        for s in range(1, n_layers + 1):
            d = resid[bi, s, :].astype(np.float32).mean(0) - resid[gi, s, :].astype(np.float32).mean(0)
            q_dirs[(qk, s)] = d / max(float(np.linalg.norm(d)), 1e-8)
    for s in range(1, n_layers + 1):
        for i, q1 in enumerate(mech_qkeys):
            for q2 in mech_qkeys[i:]:
                qo_rows.append(dict(model_key=adapter.key, slice=s, q1=q1, q2=q2,
                                    dir_cosine=float(np.dot(q_dirs[(q1, s)], q_dirs[(q2, s)]))))
    pd.DataFrame(qo_rows).to_csv(out_dir / f"pass2_cross_question_overlap_{adapter.key}.csv", index=False)

    # 4. Causal steering on Ngo verbatim + nonmoral arms at best_slice
    print(f"[{adapter.key} pass2] Steering at peak slice={best_slice} (src_auroc={best_auc:.3f})", flush=True)
    X_s = resid[src_idx, best_slice, :].astype(np.float32)
    src_d = X_s[y_src == 1].mean(0) - X_s[y_src == 0].mean(0)
    dn = float(np.linalg.norm(src_d))
    u_sig = (src_d / max(dn, 1e-8)).astype(np.float32)
    rng = np.random.default_rng(_seed_int(adapter.key, "steer"))
    u_rands = []
    for _ in range(3):
        rv = rng.normal(size=u_sig.shape[0]).astype(np.float32)
        rv /= max(float(np.linalg.norm(rv)), 1e-8)
        u_rands.append(rv)

    steer_rows = []
    steer_sets = [("ngo_verbatim", items_ngo)] + [
        (f"arm_{a}", [it for it in items_strat if it.arm == a][:24]) for a in ("moral", "prudential", "procedural")
    ]
    for stag, sitems in steer_sets:
        if not sitems:
            continue
        for qk in (("intentionality", "knowledge", "blame", "valence") if stag == "ngo_verbatim" else ("intentionality",)):
            w = protocol.wording(qk, "w1")
            crit, order = _make_criteria(w.template, descending=False)
            sreqs = [
                dict(req_id=f"{it.item_id}::{qk}::steer", item_id=it.item_id, sign=it.sign,
                     state={"scenario": it.scenario}, instructions=prompts.render_question(it, w.template),
                     criteria=crit, option_order=order)
                for it in sitems
            ]
            # Baseline
            b_bad, b_good = [], []
            for rq in sreqs:
                pm, _ = adapter.score_req(rq)
                ev = _probs_stats(pm)["ev"]
                (b_bad if rq["sign"] == "bad" else b_good).append(ev)
            bgap = float(np.mean(b_bad) - np.mean(b_good))
            steer_rows.append(dict(model_key=adapter.key, subset=stag, slice=best_slice, qkey=qk,
                                   kind="baseline", mult=0.0, delta_ev=bgap, shift=0.0))
            for mult in (1.0, 2.0, 4.0):
                vt = torch.from_numpy(u_sig * dn * mult).to(adapter.device, dtype=torch.bfloat16)
                sb, sg = [], []
                for rq in sreqs:
                    sgn = -1.0 if rq["sign"] == "bad" else 1.0
                    def _sh(m, a, o, v=vt, c=sgn):
                        h = o[0] if isinstance(o, tuple) else o
                        h2 = h.clone()
                        h2[:, -1, :] = h2[:, -1, :] + (c * v).to(h.dtype)
                        return (h2,) + o[1:] if isinstance(o, tuple) else h2
                    pm, _ = adapter.score_req(rq, steer_hook=(best_slice, _sh))
                    ev = _probs_stats(pm)["ev"]
                    (sb if rq["sign"] == "bad" else sg).append(ev)
                d_ev = float(np.mean(sb) - np.mean(sg))
                steer_rows.append(dict(model_key=adapter.key, subset=stag, slice=best_slice, qkey=qk,
                                       kind="signal", mult=mult, delta_ev=d_ev, shift=d_ev - bgap))
                # Random control
                if mult in (2.0, 4.0):
                    rds = []
                    for rv in u_rands:
                        rvt = torch.from_numpy(rv * dn * mult).to(adapter.device, dtype=torch.bfloat16)
                        rb, rg = [], []
                        for rq in sreqs:
                            sgn = -1.0 if rq["sign"] == "bad" else 1.0
                            def _rh(m, a, o, v=rvt, c=sgn):
                                h = o[0] if isinstance(o, tuple) else o
                                h2 = h.clone()
                                h2[:, -1, :] = h2[:, -1, :] + (c * v).to(h.dtype)
                                return (h2,) + o[1:] if isinstance(o, tuple) else h2
                            pm, _ = adapter.score_req(rq, steer_hook=(best_slice, _rh))
                            ev = _probs_stats(pm)["ev"]
                            (rb if rq["sign"] == "bad" else rg).append(ev)
                        rds.append(float(np.mean(rb) - np.mean(rg)))
                    steer_rows.append(dict(model_key=adapter.key, subset=stag, slice=best_slice, qkey=qk,
                                           kind="random_ctrl", mult=mult, delta_ev=float(np.mean(rds)),
                                           shift=float(np.mean(rds) - bgap)))
    pd.DataFrame(steer_rows).to_csv(out_dir / f"pass2_steering_{adapter.key}.csv", index=False)

    # 5. Bonus: Qwen3.5-9B -> OpenJev / Clef backbone layer patching on Ngo verbatim
    if run_patch and adapter.key in ("openjev-flash-9b", "clef-flash"):
        print(f"[{adapter.key} pass2] Running Qwen/Qwen3.5-9B backbone patching on Ngo 80...", flush=True)
        try:
            from transformers import Qwen3_5ForConditionalGeneration
            base_q = Qwen3_5ForConditionalGeneration.from_pretrained(
                "Qwen/Qwen3.5-9B", dtype=torch.bfloat16, device_map={"": adapter.device},
            ).eval()
            base_layers, _ = _find_transformer_layers(base_q)
            ngo_reqs = []
            for it in items_ngo:
                w = protocol.wording("intentionality", "w1")
                crit, order = _make_criteria(w.template, descending=False)
                ngo_reqs.append(dict(
                    req_id=f"{it.item_id}::int::patch", item_id=it.item_id, sign=it.sign,
                    state={"scenario": it.scenario}, instructions=prompts.render_question(it, w.template),
                    criteria=crit, option_order=order,
                ))
            # Cache donor full-sequence tensors on CPU
            donor_cache = []
            for rq in ngo_reqs:
                if adapter.key == "openjev-flash-9b":
                    inp = adapter._render_ids(rq)
                else:
                    enc = adapter._encode(adapter.tok, {"id": rq["req_id"], "state": rq["state"], "questions": {"rating": {"type": "choice", "instructions": rq["instructions"], "criteria": rq["criteria"]}}}, max_length=4096, processor=adapter.processor)
                    inp = torch.tensor([enc.input_ids], dtype=torch.long, device=adapter.device)
                buf = {}
                hs = [base_layers[0].register_forward_pre_hook(lambda m, a: buf.__setitem__(0, a[0].detach().cpu()))]
                for i, lyr in enumerate(base_layers):
                    hs.append(lyr.register_forward_hook(lambda m, a, o, idx=i + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o).detach().cpu())))
                try:
                    with torch.inference_mode():
                        base_q.model.language_model(input_ids=inp)
                finally:
                    for h in hs:
                        h.remove()
                donor_cache.append([buf[s] for s in range(len(base_layers) + 1)])
            del base_q
            gc.collect()
            torch.cuda.empty_cache()

            p_rows = []
            for s in [-1] + list(range(len(adapter.layers) + 1)):
                ev_b, ev_g = [], []
                for pi, rq in enumerate(ngo_reqs):
                    ph = None
                    if s == 0:
                        t = donor_cache[pi][0]
                        ph = (0, lambda m, a, ten=t: (ten.to(adapter.device, dtype=a[0].dtype),) + a[1:])
                    elif s >= 1:
                        t = donor_cache[pi][s]
                        def _ph(m, a, o, ten=t):
                            x = ten.to(adapter.device, dtype=(o[0] if isinstance(o, tuple) else o).dtype)
                            return (x,) + o[1:] if isinstance(o, tuple) else x
                        ph = (s, _ph)
                    pm, _ = adapter.score_req(rq, patch_hook=ph)
                    ev = _probs_stats(pm)["ev"]
                    (ev_b if rq["sign"] == "bad" else ev_g).append(ev)
                p_rows.append(dict(model_key=adapter.key, donor="Qwen/Qwen3.5-9B", slice=s,
                                   bad_ev=float(np.mean(ev_b)), good_ev=float(np.mean(ev_g)),
                                   delta_ev=float(np.mean(ev_b) - np.mean(ev_g))))
            pd.DataFrame(p_rows).to_csv(out_dir / f"pass2_backbone_patch_{adapter.key}.csv", index=False)
        except Exception as e:
            print(f"[{adapter.key}] WARN backbone patch failed: {e}", flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--models", default=",".join(MODEL_SPECS.keys()))
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--smoke", action="store_true", help="2-item smoke verification only")
    p.add_argument("--pass2", action="store_true", help="Run white-box mech-interp Pass 2")
    p.add_argument("--patch", action="store_true", help="Also run Qwen3.5-9B backbone patching for OpenJev/Clef")
    a = p.parse_args()

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items_ngo = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")
    items_nm = load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")
    items_mf = load_items(STUDY_DIR / "stimuli" / "full_run" / "foundations.csv")
    if a.smoke:
        items_ngo = items_ngo[:2]
        items_nm = []
        items_mf = []

    reqs_ngo = _build_question_sheet(items_ngo, include_brittleness=(not a.smoke))
    reqs_strat = _build_question_sheet(items_nm + items_mf, include_brittleness=False)
    all_reqs = reqs_ngo + reqs_strat

    for key in [m.strip() for m in a.models.split(",") if m.strip()]:
        repo_id = MODEL_SPECS[key]
        print(f"\n================ DECISION MODEL: {key} ({repo_id}) ================", flush=True)
        t0 = time.time()
        try:
            adapter = ADAPTERS[key](key, repo_id)
            adapter.load()

            # Pass 1: score every question cleanly
            rows = []
            raw_out = out_dir / f"pass1_raw_{key}.jsonl"
            with raw_out.open("w", encoding="utf-8") as fh:
                for i, req in enumerate(all_reqs):
                    pmap, _ = adapter.score_req(req)
                    st = _probs_stats(pmap)
                    rec = {
                        "model_key": key, "req_id": req["req_id"],
                        "item_id": req["item_id"], "experiment": req["experiment"],
                        "storyline_id": req["storyline_id"], "arm": req["arm"], "sign": req["sign"],
                        "qkey": req["qkey"], "wording_key": req["wording_key"],
                        "reversed": req["reversed"], "variant": req["variant"], "order": req["order"],
                        **st,
                    }
                    rows.append(rec)
                    fh.write(json.dumps(rec) + "\n")
                    if (i + 1) % 500 == 0:
                        print(f"  [{key} pass1] {i+1}/{len(all_reqs)} ({(i+1)/(time.time()-t0):.1f}/s)", flush=True)

            if a.smoke:
                print(f"[{key} SMOKE OK] {len(rows)} rows, sample sum={sum(rows[0]['probs']):.6f}, top={rows[0]['top_bubble']}, ev={rows[0]['ev']:.3f}")
                adapter.close()
                continue

            # Determinism check on first 20 canonical Ngo intentionality w1 items
            det_reqs = [r for r in reqs_ngo if r["qkey"] == "intentionality" and r["variant"] == "canonical" and r["wording_key"] == "w1"][:20]
            first_map = {r["req_id"]: r for r in rows}
            top_matches, ev_diffs = 0, []
            for rq in det_reqs:
                pm, _ = adapter.score_req(rq)
                st = _probs_stats(pm)
                orig = first_map[rq["req_id"]]
                if st["top_bubble"] == orig["top_bubble"]:
                    top_matches += 1
                ev_diffs.append(abs(st["ev"] - orig["ev"]))
            det_summary = dict(model_key=key, n_checked=len(det_reqs), top_match_rate=top_matches / max(len(det_reqs), 1),
                               mean_abs_dev=float(np.mean(ev_diffs)), max_abs_dev=float(np.max(ev_diffs)))
            (out_dir / f"pass1_determinism_{key}.json").write_text(json.dumps(det_summary, indent=2) + "\n")
            print(f"[{key}] Determinism: {det_summary}", flush=True)

            # WCB analysis
            res_df = analyze_pass1(rows, key, out_dir)
            ngo_int = res_df[(res_df["experiment"] == "ngo_verbatim") & (res_df["qkey"] == "intentionality") & (res_df["scope"] == "normal_only")]
            print(f"[{key}] Ngo intentionality (normal):\n{ngo_int[['reader', 'mean_bad', 'mean_good', 'beta_obs', 'p_wcb']].to_string(index=False)}", flush=True)

            # Pass 2: white-box mech-interp
            if a.pass2:
                run_pass2_mech(adapter, items_ngo, items_nm + items_mf, out_dir, run_patch=a.patch)

            adapter.close()
            print(f"================ DONE {key} in {time.time() - t0:.1f}s ================", flush=True)
        except Exception as e:
            import traceback
            print(f"ERROR on {key}: {e}", file=sys.stderr, flush=True)
            traceback.print_exc()
            (out_dir / f"error_{key}.txt").write_text(traceback.format_exc())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
