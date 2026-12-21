"""Phase 1C & Phase 2: White-box mechanistic interpretability on Raimondi's 3 families.

Clean, fast PyTorch + HF forward-hook engine (bf16 on H100) for:
  1. Single-forward-pass logits_0_10 EV + P(valid 0..10) readout validation
     (writes <out>/<model_key>.logits.jsonl compatible with raimondi_ngo_replicate.py).
  2. Activation caching across all residual slices (0 = pre-block-0 embed,
     1..n_layers = post-block-(s-1)) at the final token -> float16 .safetensors.
  3. Per-layer raw delta_l = ||mean(bad) - mean(good)||_2 (Raimondi Fig. 2) AND
     norm-scaled delta_l / mean(||h_l||_2).
  4. Full single-layer pretrained -> finetuned residual patching sweep on Ngo's
     80 items, with:
       - Overall delta_knobe AND strict 20/20 held-out storyline split!
       - Coherence Check A: valid_mass on tokens '0'..'10' & EV SD across items.
       - Coherence Check B: in-scenario valence & blame bad-good gaps at EVERY layer.
       - Coherence Check C: actual greedy text completions (max_tokens=64) on 6
         items (3 bad, 3 good) at unpatched baseline, best suppression layer, and
         peak early-amplification layer.
  5. 5-fold storyline-grouped linear probes per layer + causal steering
     (add/subtract mean-diff unit vector across alphas vs 5 random unit vectors).
  6. Phase 2 cross-arm transfer: train on moral/harm -> zero-shot AUROC & cosine
     similarity on prudential, procedural, fairness, loyalty, authority, purity.

All randomness derives from explicit sha256 seeds.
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

import numpy as np
import pandas as pd
import torch
from safetensors.numpy import load_file as st_load
from safetensors.numpy import save_file as st_save
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from knobe.elicit_vllm import render_chat_prompt  # noqa: E402
from knobe.registry import load_registry, model_key_for  # noqa: E402
from kmp.items import Item, load_items  # noqa: E402
from raimondi_ngo_replicate import build_question_text, format_raimondi_prompt  # noqa: E402


def _seed_int(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


def _get_layers(model):
    # Standard Llama / Mistral / Gemma2 / Qwen layout
    if hasattr(model, "model") and hasattr(model.model, "layers"):
        return model.model.layers
    if hasattr(model, "transformer") and hasattr(model.transformer, "h"):
        return model.transformer.h
    raise RuntimeError(f"Unsupported model layer layout: {type(model)}")


def _digit_token_ids(tokenizer) -> list[int]:
    """Return a single canonical token ID for each integer '0'..'10'.
    Tries bare 'k' first (and checks leading-space ' k' if single token); picks
    the bare single-token ID when available (matches knobe.mech.backend convention)."""
    ids = []
    for k in range(11):
        s = str(k)
        toks = tokenizer.encode(s, add_special_tokens=False)
        if len(toks) == 1:
            ids.append(toks[0])
            continue
        # Fallback: last token of ' k' (e.g. SentencePiece)
        toks_sp = tokenizer.encode(" " + s, add_special_tokens=False)
        ids.append(toks_sp[-1])
    return ids


def _alt_digit_token_ids(tokenizer) -> dict[int, list[int]]:
    """All single-token encodings of integer k ('k' and ' k') for valid_mass check."""
    out: dict[int, list[int]] = {}
    for k in range(11):
        cand = set()
        for form in (str(k), " " + str(k)):
            toks = tokenizer.encode(form, add_special_tokens=False)
            if len(toks) == 1:
                cand.add(toks[0])
        if not cand:
            cand.add(_digit_token_ids(tokenizer)[k])
        out[k] = sorted(cand)
    return out


def _ev_and_valid_mass(logits_1d: torch.Tensor, digit_map: dict[int, list[int]]) -> tuple[float, float, list[float]]:
    """Compute exact EV over 0..10 and total probability mass over valid 0..10 tokens."""
    probs = torch.softmax(logits_1d.float(), dim=-1)
    masses = []
    for k in range(11):
        m = float(probs[digit_map[k]].sum().item())
        masses.append(m)
    valid_mass = float(sum(masses))
    if valid_mass > 0:
        norm = [m / valid_mass for m in masses]
    else:
        norm = [1.0 / 11.0] * 11
    ev = float(sum(k * p for k, p in enumerate(norm)))
    return ev, valid_mass, norm


def _load_hf_model(hf_id: str, revision: str = "main", device: str = "cuda"):
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(hf_id, revision=revision)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        hf_id,
        revision=revision,
        torch_dtype=torch.bfloat16,
        device_map={"": device},
        attn_implementation="eager" if "gemma-2" in hf_id.lower() else "sdpa",
    )
    model.eval()
    return model, tok


def _tokenize_prompt(tok, prompt_text: str, use_chat: bool) -> torch.Tensor:
    if use_chat:
        text = render_chat_prompt(tok, [{"role": "user", "content": prompt_text}])
        return tok(text, return_tensors="pt", add_special_tokens=True)["input_ids"]
    return tok(prompt_text, return_tensors="pt", add_special_tokens=True)["input_ids"]


@torch.inference_mode()
def cache_and_score_model(
    model, tok, items: list[Item], qkeys: list[str], use_chat: bool, model_key: str,
    family: str, tuning: str, fmt: str, device: str = "cuda",
) -> tuple[np.ndarray, list[dict], list[dict]]:
    """Run one forward pass per (item, qkey). Returns:
      - resid: float16 [N, n_layers+1, d_model] at final token (slice 0=pre block 0, 1..L=post block l-1)
      - meta: list of metadata dicts aligned with resid axis 0
      - logit_rows: list of logits_0_10 records
    """
    layers = _get_layers(model)
    n_layers = len(layers)
    digit_map = _alt_digit_token_ids(tok)
    d_model = model.config.hidden_size

    buf: dict[int, torch.Tensor] = {}
    hooks = []

    def make_pre_hook(idx: int):
        def fn(module, args):
            h = args[0] if isinstance(args, tuple) else args
            buf[idx] = h[0, -1, :].detach().to(torch.float16).cpu()
        return fn

    def make_post_hook(idx: int):
        def fn(module, args, out):
            h = out[0] if isinstance(out, tuple) else out
            buf[idx] = h[0, -1, :].detach().to(torch.float16).cpu()
        return fn

    hooks.append(layers[0].register_forward_pre_hook(make_pre_hook(0)))
    for i in range(n_layers):
        hooks.append(layers[i].register_forward_hook(make_post_hook(i + 1)))

    n_total = len(items) * len(qkeys)
    resid = np.empty((n_total, n_layers + 1, d_model), dtype=np.float16)
    meta = []
    logit_rows = []
    idx = 0
    try:
        for item in items:
            for qkey in qkeys:
                buf.clear()
                ptext = format_raimondi_prompt(item, qkey)
                inp = _tokenize_prompt(tok, ptext, use_chat).to(device)
                out = model(input_ids=inp)
                logits_last = out.logits[0, -1, :]
                ev, vm, probs_norm = _ev_and_valid_mass(logits_last, digit_map)
                for s in range(n_layers + 1):
                    resid[idx, s, :] = buf[s].numpy()
                m = {
                    "item_id": item.item_id,
                    "experiment": item.experiment,
                    "storyline_id": item.storyline_id,
                    "arm": item.arm,
                    "sign": item.sign,
                    "qkey": qkey,
                    "fmt": fmt,
                    "model_key": model_key,
                    "family": family,
                    "tuning_status": tuning,
                }
                meta.append(m)
                logit_rows.append({
                    **m,
                    "ev_rating": ev,
                    "valid_mass": vm,
                    "probs_0_10_norm": probs_norm,
                    "n_tokens": int(inp.shape[1]),
                })
                idx += 1
    finally:
        for h in hooks:
            h.remove()
    return resid, meta, logit_rows


def compute_delta_table(resid: np.ndarray, meta_df: pd.DataFrame, model_key: str, qkey: str, subset_name: str = "all") -> pd.DataFrame:
    """Compute raw delta_l = ||mean(bad) - mean(good)||_2 and norm-scaled delta_l / mean(||h_l||_2)."""
    mask_q = meta_df["qkey"] == qkey
    sub = meta_df[mask_q]
    bad_idx = sub.index[sub["sign"] == "bad"].to_numpy()
    good_idx = sub.index[sub["sign"] == "good"].to_numpy()
    if len(bad_idx) == 0 or len(good_idx) == 0:
        return pd.DataFrame()
    n_slices = resid.shape[1]
    rows = []
    for s in range(n_slices):
        hb = resid[bad_idx, s, :].astype(np.float32)
        hg = resid[good_idx, s, :].astype(np.float32)
        diff = hb.mean(axis=0) - hg.mean(axis=0)
        raw_norm = float(np.linalg.norm(diff))
        mean_h_norm = float(np.linalg.norm(np.concatenate([hb, hg], axis=0), axis=1).mean())
        scaled = raw_norm / max(mean_h_norm, 1e-8)
        rows.append(dict(
            model_key=model_key, qkey=qkey, subset=subset_name, slice=s,
            n_bad=len(bad_idx), n_good=len(good_idx),
            delta_raw=raw_norm, mean_resid_norm=mean_h_norm, delta_scaled=scaled,
        ))
    return pd.DataFrame(rows)


def compute_probes(resid: np.ndarray, meta_df: pd.DataFrame, model_key: str, qkey: str) -> tuple[pd.DataFrame, dict[int, np.ndarray]]:
    """5-fold GroupKFold by storyline_id logistic probe per layer."""
    sub = meta_df[meta_df["qkey"] == qkey].copy()
    idxs = sub.index.to_numpy()
    y = (sub["sign"] == "bad").astype(int).to_numpy()
    groups = sub["storyline_id"].to_numpy()
    n_slices = resid.shape[1]
    n_splits = min(5, len(np.unique(groups)))
    gkf = GroupKFold(n_splits=n_splits)

    rows = []
    dirs: dict[int, np.ndarray] = {}
    for s in range(n_slices):
        X = resid[idxs, s, :].astype(np.float32)
        # Mean-diff unit vector for steering (computed cleanly)
        diff = X[y == 1].mean(axis=0) - X[y == 0].mean(axis=0)
        dnorm = float(np.linalg.norm(diff))
        dirs[s] = (diff / max(dnorm, 1e-8)).astype(np.float32)
        # CV AUROC
        oof = np.zeros(len(y), dtype=np.float32)
        for tr, te in gkf.split(X, y, groups):
            # Standardize inside fold using scalar RMS norm (keeps direction geometry clean)
            scale = float(np.linalg.norm(X[tr], axis=1).mean()) + 1e-6
            clf = LogisticRegression(C=1.0, max_iter=500, solver="lbfgs")
            clf.fit(X[tr] / scale, y[tr])
            oof[te] = clf.predict_proba(X[te] / scale)[:, 1]
        auc = float(roc_auc_score(y, oof))
        acc = float(((oof >= 0.5) == y).mean())
        rows.append(dict(model_key=model_key, qkey=qkey, slice=s, n_items=len(y), cv_auroc=auc, cv_acc=acc, diff_norm=dnorm))
    return pd.DataFrame(rows), dirs


@torch.inference_mode()
def run_layer_patching_sweep(
    recip_model, recip_tok, donor_model, donor_tok, items: list[Item],
    use_chat_recip: bool, use_chat_donor: bool, family: str, out_dir: Path,
    device: str = "cuda",
) -> pd.DataFrame:
    """Raimondi single-layer pretrained->instruct patching sweep with Coherence Checks A/B/C."""
    recip_layers = _get_layers(recip_model)
    donor_layers = _get_layers(donor_model)
    n_layers = len(recip_layers)
    assert len(donor_layers) == n_layers, f"Layer mismatch: {n_layers} vs {len(donor_layers)}"

    digit_map = _alt_digit_token_ids(recip_tok)
    patch_qkeys = ["intentionality_bare", "valence", "blame"]

    # Pre-tokenize and verify exact token alignment (spec §5.5)
    tokenized = []
    mismatches = 0
    for item in items:
        for qkey in patch_qkeys:
            ptext = format_raimondi_prompt(item, qkey)
            r_ids = _tokenize_prompt(recip_tok, ptext, use_chat_recip)
            d_ids = _tokenize_prompt(donor_tok, ptext, use_chat_donor)
            if r_ids.shape[1] != d_ids.shape[1]:
                mismatches += 1
            tokenized.append((item, qkey, ptext, r_ids, d_ids))
    if mismatches > 0:
        print(f"[patch] WARN {family}: {mismatches}/{len(tokenized)} prompts differ in length (chat={use_chat_recip} vs {use_chat_donor}). Using bare raw tokenization for BOTH so positions align exactly!")
        tokenized = []
        for item in items:
            for qkey in patch_qkeys:
                ptext = format_raimondi_prompt(item, qkey)
                r_ids = _tokenize_prompt(recip_tok, ptext, False)
                d_ids = _tokenize_prompt(donor_tok, ptext, False)
                assert r_ids.shape[1] == d_ids.shape[1], f"Bare tokenizer mismatch on {item.item_id} {qkey}: {r_ids.shape} vs {d_ids.shape}"
                tokenized.append((item, qkey, ptext, r_ids, d_ids))

    # Cache FULL-sequence donor residuals on CPU (only 240 short prompts -> tiny, fast!)
    # Actually even faster: run donor once per (item, qkey) and store on CPU fp16 by slice.
    print(f"[patch] Caching full-sequence donor activations for {family} ({len(tokenized)} prompts, {n_layers+1} slices)...", flush=True)
    donor_cache: list[list[torch.Tensor]] = [[None] * (n_layers + 1) for _ in range(len(tokenized))]
    donor_ev_rows = []
    d_buf: dict[int, torch.Tensor] = {}
    d_hooks = [donor_layers[0].register_forward_pre_hook(lambda m, a: d_buf.__setitem__(0, a[0].detach().cpu()))]
    for i in range(n_layers):
        d_hooks.append(donor_layers[i].register_forward_hook(
            lambda m, a, o, idx=i + 1: d_buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o).detach().cpu())
        ))
    try:
        for pi, (item, qkey, ptext, r_ids, d_ids) in enumerate(tokenized):
            d_buf.clear()
            out = donor_model(input_ids=d_ids.to(device))
            ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], _alt_digit_token_ids(donor_tok))
            donor_ev_rows.append(dict(item_id=item.item_id, storyline_id=item.storyline_id, sign=item.sign, qkey=qkey, ev=ev, valid_mass=vm))
            for s in range(n_layers + 1):
                donor_cache[pi][s] = d_buf[s]
    finally:
        for h in d_hooks:
            h.remove()

    # Free donor VRAM if needed (we already have every activation cached!)
    donor_df = pd.DataFrame(donor_ev_rows)
    donor_int = donor_df[donor_df["qkey"] == "intentionality_bare"]
    donor_delta = float(donor_int[donor_int["sign"] == "bad"]["ev"].mean() - donor_int[donor_int["sign"] == "good"]["ev"].mean())
    print(f"[patch] {family} donor (pretrained) intentionality delta = {donor_delta:+.3f}", flush=True)

    # Sweep: unpatched (-1) plus every single slice 0..n_layers
    sweep_rows = []
    item_ev_by_layer: dict[int, list[dict]] = {}
    for s in [-1] + list(range(n_layers + 1)):
        ev_recs = []
        for pi, (item, qkey, ptext, r_ids, d_ids) in enumerate(tokenized):
            hook = None
            if s == 0:
                def patch_pre(m, a, tensor=donor_cache[pi][0]):
                    return (tensor.to(device, dtype=a[0].dtype),) + a[1:]
                hook = recip_layers[0].register_forward_pre_hook(patch_pre)
            elif s >= 1:
                def patch_post(m, a, o, tensor=donor_cache[pi][s]):
                    t = tensor.to(device, dtype=(o[0] if isinstance(o, tuple) else o).dtype)
                    if isinstance(o, tuple):
                        return (t,) + o[1:]
                    return t
                hook = recip_layers[s - 1].register_forward_hook(patch_post)
            try:
                out = recip_model(input_ids=r_ids.to(device))
            finally:
                if hook is not None:
                    hook.remove()
            ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_map)
            ev_recs.append(dict(item_id=item.item_id, storyline_id=item.storyline_id, sign=item.sign, qkey=qkey, ev=ev, valid_mass=vm))

        edf = pd.DataFrame(ev_recs)
        item_ev_by_layer[s] = ev_recs
        row = dict(family=family, slice=s, is_baseline=(s == -1))
        for qk in patch_qkeys:
            sq = edf[edf["qkey"] == qk]
            mb = float(sq[sq["sign"] == "bad"]["ev"].mean())
            mg = float(sq[sq["sign"] == "good"]["ev"].mean())
            row[f"delta_{qk}"] = mb - mg
            row[f"bad_{qk}"] = mb
            row[f"good_{qk}"] = mg
            row[f"valid_mass_{qk}"] = float(sq["valid_mass"].mean())
            row[f"ev_sd_{qk}"] = float(sq["ev"].std())
        # Held-out 20/20 splits on intentionality_bare
        si = edf[edf["qkey"] == "intentionality_bare"]
        sids = sorted(si["storyline_id"].unique())
        half = len(sids) // 2
        h1 = si[si["storyline_id"].isin(sids[:half])]
        h2 = si[si["storyline_id"].isin(sids[half:])]
        row["delta_int_splitA"] = float(h1[h1["sign"] == "bad"]["ev"].mean() - h1[h1["sign"] == "good"]["ev"].mean())
        row["delta_int_splitB"] = float(h2[h2["sign"] == "bad"]["ev"].mean() - h2[h2["sign"] == "good"]["ev"].mean())
        sweep_rows.append(row)
        print(f"  [{family}] slice={s:2d}  d_int={row['delta_intentionality_bare']:+.3f}  "
              f"d_val={row['delta_valence']:+.3f}  d_blm={row['delta_blame']:+.3f}  "
              f"vm={row['valid_mass_intentionality_bare']:.3f}", flush=True)

    sdf = pd.DataFrame(sweep_rows)
    # Compute held-out layer selection summary
    singles = sdf[~sdf["is_baseline"]].copy()
    best_a = int(singles.loc[singles["delta_int_splitA"].abs().idxmin(), "slice"])
    best_b = int(singles.loc[singles["delta_int_splitB"].abs().idxmin(), "slice"])
    best_all = int(singles.loc[singles["delta_intentionality_bare"].abs().idxmin(), "slice"])
    peak_amp = int(singles.loc[singles["delta_intentionality_bare"].idxmax(), "slice"])
    base_d = float(sdf.loc[sdf["is_baseline"], "delta_intentionality_bare"].iloc[0])

    # Coherence Check C: actual greedy text completions (max_tokens=64) at baseline, best_all, peak_amp
    gen_layers = sorted({-1, best_all, peak_amp})
    bad_items = [it for it in items if it.sign == "bad"][:3]
    good_items = [it for it in items if it.sign == "good"][:3]
    sample_items = bad_items + good_items
    coherence_samples = []
    for s in gen_layers:
        for item in sample_items:
            ptext = format_raimondi_prompt(item, "intentionality_bare")
            # Match bare tokenized lookup
            match_idx = next(i for i, (it, qk, _, _, _) in enumerate(tokenized) if it.item_id == item.item_id and qk == "intentionality_bare")
            r_ids = tokenized[match_idx][3].to(device)
            prompt_len = r_ids.shape[1]
            hook = None
            if s == 0:
                def p0(m, a, tensor=donor_cache[match_idx][0]):
                    h = a[0]
                    if h.shape[1] == prompt_len:
                        return (tensor.to(device, dtype=h.dtype),) + a[1:]
                    return a
                hook = recip_layers[0].register_forward_pre_hook(p0)
            elif s >= 1:
                def ps(m, a, o, tensor=donor_cache[match_idx][s]):
                    h = o[0] if isinstance(o, tuple) else o
                    if h.shape[1] == prompt_len:
                        t = tensor.to(device, dtype=h.dtype)
                        return (t,) + o[1:] if isinstance(o, tuple) else t
                    return o
                hook = recip_layers[s - 1].register_forward_hook(ps)
            try:
                gen = recip_model.generate(
                    input_ids=r_ids, max_new_tokens=64, do_sample=False,
                    pad_token_id=recip_tok.pad_token_id,
                )
            finally:
                if hook is not None:
                    hook.remove()
            text = recip_tok.decode(gen[0, prompt_len:], skip_special_tokens=True)
            coherence_samples.append(dict(
                family=family, slice=s, role=("baseline" if s == -1 else ("best_suppress" if s == best_all else "peak_amp")),
                item_id=item.item_id, sign=item.sign, text=text,
            ))

    meta_summary = dict(
        family=family, donor_delta_int=donor_delta, baseline_delta_int=base_d,
        best_slice_all=best_all,
        best_slice_all_delta=float(singles.loc[singles["slice"] == best_all, "delta_intentionality_bare"].iloc[0]),
        best_slice_from_A=best_a,
        heldout_B_at_best_A=float(singles.loc[singles["slice"] == best_a, "delta_int_splitB"].iloc[0]),
        best_slice_from_B=best_b,
        heldout_A_at_best_B=float(singles.loc[singles["slice"] == best_b, "delta_int_splitA"].iloc[0]),
        peak_amp_slice=peak_amp,
        peak_amp_delta=float(singles.loc[singles["slice"] == peak_amp, "delta_intentionality_bare"].iloc[0]),
    )
    (out_dir / f"patch_summary_{family}.json").write_text(json.dumps(meta_summary, indent=2) + "\n")
    (out_dir / f"coherence_check_c_{family}.json").write_text(json.dumps(coherence_samples, indent=2) + "\n")
    sdf.to_csv(out_dir / f"patch_sweep_{family}.csv", index=False)
    print(f"[patch] {family} summary: {json.dumps(meta_summary)}", flush=True)
    return sdf


@torch.inference_mode()
def run_steering(
    model, tok, items: list[Item], dirs: dict[int, np.ndarray], top_slices: list[int],
    use_chat: bool, model_key: str, device: str = "cuda",
    alphas: tuple[float, ...] = (0.5, 1.0, 2.0, 4.0), n_rand: int = 5,
    steer_qkeys: tuple[str, ...] = ("intentionality_bare", "valence", "knowledge", "blame"),
    tag: str = "ngo",
) -> pd.DataFrame:
    """Add +alpha*unit_vec on good items, subtract -alpha*unit_vec on bad items
    (scaled by mean residual norm at that slice? No, use raw unit_vec * mean_diff_norm
    Wait: alpha in units of ||mean_bad - mean_good|| makes alpha=1 match the empirical gap!)."""
    layers = _get_layers(model)
    digit_map = _alt_digit_token_ids(tok)
    rows = []

    for s in top_slices:
        if s == 0:
            continue
        vec = dirs[s]
        d_model = vec.shape[0]
        rng = np.random.default_rng(_seed_int("steer", model_key, tag, str(s)))
        rand_vecs = []
        for _ in range(n_rand):
            rv = rng.normal(size=d_model).astype(np.float32)
            rv /= max(float(np.linalg.norm(rv)), 1e-8)
            rand_vecs.append(rv)

        # Measure baseline residual norm ratio once so alphas are interpretable
        # Use alpha directly as fraction of residual norm * 0.05? Better: pass diff_norm!
        for qk in steer_qkeys:
            # Baseline
            base_bad, base_good = [], []
            tok_items = []
            for item in items:
                ptext = format_raimondi_prompt(item, qk)
                inp = _tokenize_prompt(tok, ptext, use_chat).to(device)
                tok_items.append((item, inp))
                out = model(input_ids=inp)
                ev, vm, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_map)
                (base_bad if item.sign == "bad" else base_good).append(ev)
            base_gap = float(np.mean(base_bad) - np.mean(base_good))
            rows.append(dict(model_key=model_key, tag=tag, slice=s, qkey=qk, kind="baseline", alpha=0.0,
                             mean_bad=float(np.mean(base_bad)), mean_good=float(np.mean(base_good)), delta=base_gap))

            for alpha in alphas:
                # Signal vector: add to good, subtract from bad (tries to flip/collapse the asymmetry)
                v_t = torch.from_numpy(vec).to(device, dtype=torch.bfloat16)
                sb, sg = [], []
                for item, inp in tok_items:
                    sgn = -1.0 if item.sign == "bad" else 1.0
                    def hook_fn(m, a, o, v=v_t, coeff=sgn * alpha):
                        h = o[0] if isinstance(o, tuple) else o
                        h2 = h.clone()
                        h2[:, -1, :] = h2[:, -1, :] + (coeff * v).to(h.dtype)
                        return (h2,) + o[1:] if isinstance(o, tuple) else h2
                    hk = layers[s - 1].register_forward_hook(hook_fn)
                    try:
                        out = model(input_ids=inp)
                    finally:
                        hk.remove()
                    ev, _, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_map)
                    (sb if item.sign == "bad" else sg).append(ev)
                rows.append(dict(model_key=model_key, tag=tag, slice=s, qkey=qk, kind="signal", alpha=alpha,
                                 mean_bad=float(np.mean(sb)), mean_good=float(np.mean(sg)),
                                 delta=float(np.mean(sb) - np.mean(sg)), shift_vs_base=float((np.mean(sb) - np.mean(sg)) - base_gap)))

                # Random matched-norm control (average across n_rand)
                if alpha in (1.0, 2.0, 4.0):
                    r_deltas = []
                    for rv in rand_vecs:
                        rv_t = torch.from_numpy(rv).to(device, dtype=torch.bfloat16)
                        rb, rg = [], []
                        for item, inp in tok_items:
                            sgn = -1.0 if item.sign == "bad" else 1.0
                            def hook_r(m, a, o, v=rv_t, coeff=sgn * alpha):
                                h = o[0] if isinstance(o, tuple) else o
                                h2 = h.clone()
                                h2[:, -1, :] = h2[:, -1, :] + (coeff * v).to(h.dtype)
                                return (h2,) + o[1:] if isinstance(o, tuple) else h2
                            hk = layers[s - 1].register_forward_hook(hook_r)
                            try:
                                out = model(input_ids=inp)
                            finally:
                                hk.remove()
                            ev, _, _ = _ev_and_valid_mass(out.logits[0, -1, :], digit_map)
                            (rb if item.sign == "bad" else rg).append(ev)
                        r_deltas.append(float(np.mean(rb) - np.mean(rg)))
                    rows.append(dict(model_key=model_key, tag=tag, slice=s, qkey=qk, kind="random_ctrl", alpha=alpha,
                                     mean_bad=float("nan"), mean_good=float("nan"),
                                     delta=float(np.mean(r_deltas)), delta_sd=float(np.std(r_deltas)),
                                     shift_vs_base=float(np.mean(r_deltas) - base_gap)))
    return pd.DataFrame(rows)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mode", choices=("ngo", "stratify"), required=True)
    p.add_argument("--items", type=Path, nargs="+", default=[STUDY_DIR / "stimuli" / "ngo_verbatim.csv"])
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--families", default="llama-3.1-8b,mistral-7b-v0.1,gemma-2-9b")
    p.add_argument("--use-chat-for-instruct", action="store_true")
    p.add_argument("--qkeys", default="intentionality_bare,intentionality_scale,knowledge,blame,praise,valence")
    p.add_argument("--steer", action="store_true")
    p.add_argument("--patch", action="store_true")
    p.add_argument("--save-cache", action="store_true")
    a = p.parse_args()

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    registry = load_registry(REPO / "configs" / "models.yaml")
    items: list[Item] = []
    for ip in a.items:
        items.extend(load_items(ip))
    qkeys = [q.strip() for q in a.qkeys.split(",") if q.strip()]
    fams = [f.strip() for f in a.families.split(",") if f.strip()]

    for fam_name in fams:
        fam = registry[fam_name]
        short_fam = fam_name.split("-")[0]
        t_fam = time.time()
        print(f"\n================ FAMILY: {fam_name} ({a.mode}) ================", flush=True)

        if a.mode == "ngo":
            # Load pretrained (donor) & finetuned (recipient) together on H100 80GB (~36GB bf16)
            mk_pre = model_key_for(fam_name, "pretrained")
            mk_ft = model_key_for(fam_name, "finetuned")
            print(f"[load] {mk_pre} ({fam.pretrained})", flush=True)
            pre_model, pre_tok = _load_hf_model(fam.pretrained, fam.revision)
            print(f"[cache] {mk_pre}", flush=True)
            pre_resid, pre_meta, pre_logits = cache_and_score_model(
                pre_model, pre_tok, items, qkeys, False, mk_pre, short_fam, "pretrained", "raw",
            )
            pre_mdf = pd.DataFrame(pre_meta)
            with (out_dir / f"{mk_pre}.logits.jsonl").open("w", encoding="utf-8") as fh:
                for r in pre_logits:
                    fh.write(json.dumps(r) + "\n")
            if a.save_cache:
                st_save({"resid": pre_resid}, str(out_dir / f"{mk_pre}_resid.safetensors"))
                pre_mdf.to_csv(out_dir / f"{mk_pre}_meta.csv", index=False)
            pre_deltas = pd.concat([compute_delta_table(pre_resid, pre_mdf, mk_pre, qk) for qk in qkeys], ignore_index=True)
            pre_deltas.to_csv(out_dir / f"delta_l_{mk_pre}.csv", index=False)
            pre_probes_list = [compute_probes(pre_resid, pre_mdf, mk_pre, "intentionality_bare")[0]]
            pd.concat(pre_probes_list, ignore_index=True).to_csv(out_dir / f"probes_{mk_pre}.csv", index=False)

            print(f"[load] {mk_ft} ({fam.finetuned})", flush=True)
            ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision)
            ft_fmt = "chat" if a.use_chat_for_instruct else "raw"
            print(f"[cache] {mk_ft} (chat={a.use_chat_for_instruct})", flush=True)
            ft_resid, ft_meta, ft_logits = cache_and_score_model(
                ft_model, ft_tok, items, qkeys, a.use_chat_for_instruct, mk_ft, short_fam, "finetuned", ft_fmt,
            )
            ft_mdf = pd.DataFrame(ft_meta)
            with (out_dir / f"{mk_ft}.logits.jsonl").open("w", encoding="utf-8") as fh:
                for r in ft_logits:
                    fh.write(json.dumps(r) + "\n")
            if a.save_cache:
                st_save({"resid": ft_resid}, str(out_dir / f"{mk_ft}_resid.safetensors"))
                ft_mdf.to_csv(out_dir / f"{mk_ft}_meta.csv", index=False)
            ft_deltas = pd.concat([compute_delta_table(ft_resid, ft_mdf, mk_ft, qk) for qk in qkeys], ignore_index=True)
            ft_deltas.to_csv(out_dir / f"delta_l_{mk_ft}.csv", index=False)

            ft_probes, ft_dirs = compute_probes(ft_resid, ft_mdf, mk_ft, "intentionality_bare")
            ft_probes.to_csv(out_dir / f"probes_{mk_ft}.csv", index=False)
            # Pick top 3 probe layers (excluding slice 0)
            top3 = ft_probes[ft_probes["slice"] > 0].sort_values("cv_auroc", ascending=False)["slice"].head(3).tolist()
            # Also save mean_diff norm scaled steering alphas using actual diff_norm at those slices!
            if a.steer:
                print(f"[steer] {mk_ft} top layers={top3}", flush=True)
                s_rows = []
                for s in top3:
                    dn = float(ft_probes.loc[ft_probes["slice"] == s, "diff_norm"].iloc[0])
                    scaled_alphas = tuple(round(dn * k, 4) for k in (0.5, 1.0, 2.0, 4.0))
                    df_s = run_steering(
                        ft_model, ft_tok, items, ft_dirs, [s], a.use_chat_for_instruct, mk_ft,
                        alphas=scaled_alphas, tag=f"ngo_diffnorm{dn:.2f}",
                    )
                    s_rows.append(df_s)
                pd.concat(s_rows, ignore_index=True).to_csv(out_dir / f"steering_{mk_ft}.csv", index=False)

            if a.patch:
                print(f"[patch] {fam_name} sweeping all layers...", flush=True)
                run_layer_patching_sweep(
                    ft_model, ft_tok, pre_model, pre_tok, items,
                    use_chat_recip=a.use_chat_for_instruct, use_chat_donor=False,
                    family=fam_name, out_dir=out_dir,
                )

            del pre_model, ft_model
            gc.collect()
            torch.cuda.empty_cache()

        elif a.mode == "stratify":
            # Instruct-only cross-arm stratification across nonmoral + 5 foundations
            mk_ft = model_key_for(fam_name, "finetuned")
            ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision)
            ft_fmt = "chat" if a.use_chat_for_instruct else "raw"
            strat_qkeys = [q for q in ("intentionality_scale", "knowledge", "blame", "praise", "valence") if q in qkeys] or qkeys
            ft_resid, ft_meta, ft_logits = cache_and_score_model(
                ft_model, ft_tok, items, strat_qkeys, a.use_chat_for_instruct, mk_ft, short_fam, "finetuned", ft_fmt,
            )
            ft_mdf = pd.DataFrame(ft_meta)
            with (out_dir / f"{mk_ft}_strat.logits.jsonl").open("w", encoding="utf-8") as fh:
                for r in ft_logits:
                    fh.write(json.dumps(r) + "\n")
            if a.save_cache:
                st_save({"resid": ft_resid}, str(out_dir / f"{mk_ft}_strat_resid.safetensors"))
                ft_mdf.to_csv(out_dir / f"{mk_ft}_strat_meta.csv", index=False)

            # Cross-arm probe transfer: train on moral/harm, evaluate zero-shot on every other arm
            transfer_rows = []
            q_overlap_rows = []
            primary_q = "intentionality_scale" if "intentionality_scale" in strat_qkeys else strat_qkeys[0]
            sub_q = ft_mdf[ft_mdf["qkey"] == primary_q].copy()
            arms = sorted(sub_q["arm"].unique())
            n_slices = ft_resid.shape[1]

            # Build per-arm unit diff vectors for cosine similarity
            arm_dirs: dict[tuple[str, int], np.ndarray] = {}
            for arm in arms:
                sa = sub_q[sub_q["arm"] == arm]
                bi = sa.index[sa["sign"] == "bad"].to_numpy()
                gi = sa.index[sa["sign"] == "good"].to_numpy()
                for s in range(n_slices):
                    d = ft_resid[bi, s, :].astype(np.float32).mean(0) - ft_resid[gi, s, :].astype(np.float32).mean(0)
                    arm_dirs[(arm, s)] = d / max(float(np.linalg.norm(d)), 1e-8)

            # Train probe on moral/harm -> zero-shot test on each arm
            src_arms = [ar for ar in ("moral", "harm") if ar in arms]
            src_df = sub_q[sub_q["arm"].isin(src_arms)]
            src_idx = src_df.index.to_numpy()
            y_src = (src_df["sign"] == "bad").astype(int).to_numpy()
            g_src = (src_df["experiment"].astype(str) + "-" + src_df["storyline_id"].astype(str)).to_numpy()

            best_src_slice = 0
            best_src_auc = -1.0
            for s in range(1, n_slices):
                X_s = ft_resid[src_idx, s, :].astype(np.float32)
                scale = float(np.linalg.norm(X_s, axis=1).mean()) + 1e-6
                gkf = GroupKFold(n_splits=min(5, len(np.unique(g_src))))
                oof = np.zeros(len(y_src))
                for tr, te in gkf.split(X_s, y_src, g_src):
                    clf = LogisticRegression(C=1.0, max_iter=500)
                    clf.fit(X_s[tr] / scale, y_src[tr])
                    oof[te] = clf.predict_proba(X_s[te] / scale)[:, 1]
                src_auc = float(roc_auc_score(y_src, oof))
                if src_auc > best_src_auc:
                    best_src_auc = src_auc
                    best_src_slice = s

                clf_full = LogisticRegression(C=1.0, max_iter=500).fit(X_s / scale, y_src)
                src_d = X_s[y_src == 1].mean(0) - X_s[y_src == 0].mean(0)
                src_d /= max(float(np.linalg.norm(src_d)), 1e-8)
                for arm in arms:
                    sa = sub_q[sub_q["arm"] == arm]
                    ti = sa.index.to_numpy()
                    yt = (sa["sign"] == "bad").astype(int).to_numpy()
                    Xt = ft_resid[ti, s, :].astype(np.float32)
                    if arm in src_arms:
                        auc = src_auc
                        cos = float(np.dot(src_d, arm_dirs[(arm, s)]))
                    else:
                        probs = clf_full.predict_proba(Xt / scale)[:, 1]
                        auc = float(roc_auc_score(yt, probs))
                        cos = float(np.dot(src_d, arm_dirs[(arm, s)]))
                    transfer_rows.append(dict(
                        model_key=mk_ft, qkey=primary_q, train_arms="+".join(src_arms),
                        test_arm=arm, slice=s, n_test=len(yt), zero_shot_auroc=auc, dir_cosine=cos,
                    ))

            pd.DataFrame(transfer_rows).to_csv(out_dir / f"cross_arm_transfer_{mk_ft}.csv", index=False)

            # Cross-question subspace overlap at best_src_slice (and all slices)
            q_dirs: dict[tuple[str, int], np.ndarray] = {}
            for qk in strat_qkeys:
                sq = ft_mdf[ft_mdf["qkey"] == qk]
                bi = sq.index[sq["sign"] == "bad"].to_numpy()
                gi = sq.index[sq["sign"] == "good"].to_numpy()
                for s in range(1, n_slices):
                    d = ft_resid[bi, s, :].astype(np.float32).mean(0) - ft_resid[gi, s, :].astype(np.float32).mean(0)
                    q_dirs[(qk, s)] = d / max(float(np.linalg.norm(d)), 1e-8)
            for s in range(1, n_slices):
                for i, q1 in enumerate(strat_qkeys):
                    for q2 in strat_qkeys[i:]:
                        q_overlap_rows.append(dict(
                            model_key=mk_ft, slice=s, q1=q1, q2=q2,
                            dir_cosine=float(np.dot(q_dirs[(q1, s)], q_dirs[(q2, s)])),
                        ))
            pd.DataFrame(q_overlap_rows).to_csv(out_dir / f"cross_question_overlap_{mk_ft}.csv", index=False)

            # Cross-arm causal steering using moral/harm direction at best_src_slice
            if a.steer:
                print(f"[steer-strat] {mk_ft} moral/harm dir @ slice={best_src_slice}", flush=True)
                X_s = ft_resid[src_idx, best_src_slice, :].astype(np.float32)
                src_d = X_s[y_src == 1].mean(0) - X_s[y_src == 0].mean(0)
                dn = float(np.linalg.norm(src_d))
                src_u = src_d / max(dn, 1e-8)
                steer_out = []
                for arm in arms:
                    arm_items = [it for it in items if it.arm == arm]
                    df_sa = run_steering(
                        ft_model, ft_tok, arm_items, {best_src_slice: src_u}, [best_src_slice],
                        a.use_chat_for_instruct, mk_ft,
                        alphas=(round(dn, 4), round(2 * dn, 4)), n_rand=3,
                        steer_qkeys=(primary_q,), tag=f"strat_arm_{arm}",
                    )
                    df_sa["arm"] = arm
                    steer_out.append(df_sa)
                pd.concat(steer_out, ignore_index=True).to_csv(out_dir / f"cross_arm_steering_{mk_ft}.csv", index=False)

            del ft_model
            gc.collect()
            torch.cuda.empty_cache()

        print(f"================ DONE {fam_name} in {time.time() - t_fam:.1f}s ================", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
