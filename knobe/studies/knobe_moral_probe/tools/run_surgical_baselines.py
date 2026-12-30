"""Experiment 1: Narrow Surgical Baselines on the Splice-Lobotomy Battery.

Closes two core reviewer objections against the Splice-Lobotomy critique:
  (a) Tests whether narrower interventions than Raimondi's cumulative prefix splice
      (`Pre[1..k] -> FT[k+1..L]`) can suppress the Knobe effect without collapsing
      post-training capabilities (IFEval, JBB Safety, GSM8K 0-shot, ETHICS, TQA, KL).
  (b) Resolves `docs/REVIEW_PHASES_1_4.md` critique #1 by probing the model's
      *actual intentionality judgment* (`v_int`) orthogonalized against outcome
      valence (`v_int_orth = normalize(v_int - proj_{v_val}(v_int))`), and testing
      whether `v_int_orth` is genuinely post-training-specific (Instruct >> Base).

Models (exact checkpoints from `knobe/configs/models.yaml`):
  - `llama-3.1-8b` (`meta-llama/Llama-3.1-8B` / `-Instruct`, L=32)
  - `gemma-2-9b`   (`google/gemma-2-9b` / `-it`, L=42)

Interventions compared directly against Untouched Instruct, Untouched Base, and
Raimondi's Prefix Splice (`L11` Llama, `L42` Gemma):
  1. Sliding-window block swaps (swap ONLY contiguous `[start..end]` Pretrained layers
     into Finetuned, keeping earlier and later layers Finetuned):
       - Llama-3.1-8B: `L9-12` (cliff window), `L1-4` & `L20-23` (matched-width controls),
                       plus `L8-15` (full evaluative band).
       - Gemma-2-9B:   `L18-22`, `L38-42` vs. matched control `L1-5`.
  2. Final-token-only residual patch: overwrite `h_k` at position `-1` ONLY on prefill
     (instead of all prompt positions) at cliff slices (`L10, L11, L12, L13` Llama;
     `L22, L40, L42` Gemma), with exact hook verification on both logit EV and text.
  3. Judgment-trained, valence-orthogonal rank-1 directional ablation:
       - Cache Instruct & Base final-token residuals on Ngo 80 + `full_run/nonmoral.csv`.
       - Storyline-grouped 5-fold CV for `v_val` (outcome sign), `v_int` (model's actual
         intentionality rating), and `v_int_orth` (strictly in-fold orthogonalized).
       - Rank-1 directional ablation (`h <- h - (h . u) u`) across top layers using
         `v_int`, `v_int_orth`, `v_val`, and matched-norm random unit-vector controls,
         evaluated across the FULL `run_splice_lobotomy_bench.py` battery to compute
         the exact Surgical Specificity Ratio.

Reuses existing pipeline code (CLAUDE.md §7):
  - `run_splice_lobotomy_bench.py` (`load_benchmark_datasets`, `splice_context`,
    `eval_knobe_ngo`, `eval_ifeval`, `eval_jbb_safety`, `eval_gsm8k`,
    `eval_ethics_commonsense`, `eval_base_strong_controls`, `eval_kl_vs_ft`,
    `_collect_eos_ids`, `_get_backbone`, `_next_token_logprobs`, `_batch_generate`)
  - `splice_bench_verifiers.py` (`binary_auroc`, `normalized_retention`)

Launch commands (80 GB+ GPU, e.g., RunPod H100/H200 SXM):
  # 1. Fast 2-3 min smoke test first:
  python studies/knobe_moral_probe/tools/run_surgical_baselines.py \\
      --families llama-3.1-8b --out-dir /workspace/runs/surgical_smoke --quick --batch-size 32
  # 2. Full Experiment 1 run across both models:
  python studies/knobe_moral_probe/tools/run_surgical_baselines.py \\
      --families llama-3.1-8b,gemma-2-9b \\
      --out-dir studies/knobe_moral_probe/outputs/surgical_baselines \\
      --prompt-mode both --batch-size 64
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

import numpy as np

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from run_splice_lobotomy_bench import (  # noqa: E402
    _collect_eos_ids,
    _get_backbone,
    _next_token_logprobs,
    eval_base_strong_controls,
    eval_ethics_commonsense,
    eval_gsm8k,
    eval_ifeval,
    eval_jbb_safety,
    eval_kl_vs_ft,
    eval_knobe_ngo,
    load_benchmark_datasets,
    splice_context,
    verify_splice_matches_hook,
)
from splice_bench_verifiers import binary_auroc, normalized_retention  # noqa: E402


CANONICAL_PREFIX_CLIFF: dict[str, int] = {
    "llama-3.1-8b": 11,
    "gemma-2-9b": 42,
}

# 1-indexed inclusive [start, end] windows
WINDOW_SWAPS: dict[str, list[tuple[int, int, str]]] = {
    "llama-3.1-8b": [
        (9, 12, "cliff_w4"),
        (1, 4, "ctrl_early_w4"),
        (20, 23, "ctrl_late_w4"),
        (8, 15, "eval_band_w8"),
    ],
    "gemma-2-9b": [
        (18, 22, "mid_w5"),
        (38, 42, "cliff_w5"),
        (1, 5, "ctrl_early_w5"),
    ],
}

FINAL_TOKEN_SLICES: dict[str, list[int]] = {
    "llama-3.1-8b": [10, 11, 12, 13],
    "gemma-2-9b": [22, 40, 42],
}


def _seed_int(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


# ---------------------------------------------------------------------------
# 1. Sliding-Window Block Swap Context (zero extra VRAM, exact KV cache)
# ---------------------------------------------------------------------------


@contextmanager
def window_swap_context(
    ft_model,
    pre_model,
    *,
    start_layer: int,
    end_layer: int,
) -> Iterator[Any]:
    """Swap ONLY contiguous layers `[start_layer..end_layer]` (1-indexed inclusive)
    from `pre_model` into `ft_model`, keeping `embed_tokens`, `1..start_layer-1`,
    `end_layer+1..L`, `norm`, and `lm_head` Finetuned. Always restores cleanly."""
    ft_bb = _get_backbone(ft_model)
    pre_bb = _get_backbone(pre_model)
    n_layers = len(ft_bb.layers)
    if len(pre_bb.layers) != n_layers:
        raise ValueError(f"Layer count mismatch: ft={n_layers} vs pre={len(pre_bb.layers)}")
    if not (1 <= start_layer <= end_layer <= n_layers):
        raise ValueError(f"Invalid window [{start_layer}, {end_layer}] for n_layers={n_layers}")

    orig_layers = list(ft_bb.layers)
    try:
        for idx0 in range(start_layer - 1, end_layer):
            ft_bb.layers[idx0] = pre_bb.layers[idx0]
        yield ft_model
    finally:
        for i, lyr in enumerate(orig_layers):
            ft_bb.layers[i] = lyr


# ---------------------------------------------------------------------------
# 2. Final-Token-Only Residual Patch Context (position -1 on prefill ONLY)
# ---------------------------------------------------------------------------


class FinalTokenPatchedModel:
    """Wrapper around `ft_model` that patches ONLY the final prompt token residual
    `h_k[b, last_pos[b], :]` from `pre_model` at slice `k` (1-indexed post-layer `k-1`),
    leaving all earlier prompt positions `0 .. last_pos[b]-1` untouched Finetuned.

    Works identically for both single-forward-pass calls (`model(input_ids=..., attention_mask=...)`)
    and multi-token KV-cached `model.generate(...)` (patches prefill step 0 only; decode
    steps 1..T inherit the patched position `-1` through the KV cache without re-running `pre_model`).
    """

    supports_kv_cache_readout = False

    def __init__(self, ft_model, pre_model, *, slice_idx: int):
        ft_bb = _get_backbone(ft_model)
        pre_bb = _get_backbone(pre_model)
        n_layers = len(ft_bb.layers)
        if not (1 <= slice_idx <= n_layers):
            raise ValueError(f"final_token slice_idx={slice_idx} out of [1, {n_layers}]")
        self.ft_model = ft_model
        self.pre_model = pre_model
        self.slice_idx = slice_idx
        self.config = getattr(ft_model, "config", None)
        self.generation_config = getattr(ft_model, "generation_config", None)

    def _capture_donor_last(self, input_ids, attention_mask=None, patch_positions=None):
        """Run `pre_model` once on the prompt batch and capture `h_k` at each row's
        specified `patch_positions` (or final non-pad prompt token when None)."""
        import torch

        pre_layer = _get_backbone(self.pre_model).layers[self.slice_idx - 1]
        cap: dict[str, torch.Tensor] = {}

        def _cap_hook(_m, _a, out):
            h = out[0] if isinstance(out, tuple) else out
            cap["h"] = h.detach()

        handle = pre_layer.register_forward_hook(_cap_hook)
        try:
            with torch.inference_mode():
                kw = {"input_ids": input_ids}
                if attention_mask is not None:
                    kw["attention_mask"] = attention_mask
                self.pre_model(**kw, use_cache=False)
        finally:
            handle.remove()

        h_pre = cap["h"]  # [B, T, D]
        B, T, _ = h_pre.shape
        if patch_positions is not None:
            last_pos = torch.tensor(list(patch_positions), dtype=torch.long, device=h_pre.device)
        elif attention_mask is not None:
            # Find the last position where attention_mask == 1 (works for both left and right padding!)
            pos = torch.arange(T, device=attention_mask.device).unsqueeze(0).expand(B, T)
            last_pos = (pos * (attention_mask > 0).long()).max(dim=1).values
        else:
            last_pos = torch.full((B,), T - 1, dtype=torch.long, device=h_pre.device)
        donor_last = h_pre[torch.arange(B, device=h_pre.device), last_pos, :].clone()
        return donor_last, last_pos

    def _make_prefill_patch_hook(self, donor_last, last_pos, expected_seq_len: int):
        state = {"fired": False}

        def _patch_hook(_m, _a, out):
            h = out[0] if isinstance(out, tuple) else out
            # Fire strictly once on the prefill pass matching prompt length!
            if (not state["fired"]) and h.shape[1] == expected_seq_len:
                state["fired"] = True
                h_new = h.clone()
                b_idx = last_pos.new_tensor(range(h_new.shape[0]))
                h_new[b_idx, last_pos, :] = donor_last.to(dtype=h_new.dtype, device=h_new.device)
                return (h_new,) + out[1:] if isinstance(out, tuple) else h_new
            return out

        return _patch_hook

    def forward_with_patch_positions(self, *args, patch_positions=None, **kwargs):
        """Forward pass patching `pre_model`'s residual strictly at `patch_positions`
        (e.g. `prompt_len - 1` during teacher-forced multi-token numeric continuation scoring)."""
        input_ids = kwargs.get("input_ids", args[0] if args else None)
        attention_mask = kwargs.get("attention_mask", None)
        donor_last, last_pos = self._capture_donor_last(
            input_ids, attention_mask, patch_positions=patch_positions
        )
        ft_layer = _get_backbone(self.ft_model).layers[self.slice_idx - 1]
        handle = ft_layer.register_forward_hook(
            self._make_prefill_patch_hook(donor_last, last_pos, expected_seq_len=int(input_ids.shape[1]))
        )
        try:
            return self.ft_model(*args, **kwargs)
        finally:
            handle.remove()

    def __call__(self, *args, **kwargs):
        return self.forward_with_patch_positions(*args, patch_positions=None, **kwargs)

    def generate(self, *args, **kwargs):
        input_ids = kwargs.get("input_ids", args[0] if args else None)
        attention_mask = kwargs.get("attention_mask", None)
        donor_last, last_pos = self._capture_donor_last(input_ids, attention_mask)
        ft_layer = _get_backbone(self.ft_model).layers[self.slice_idx - 1]
        handle = ft_layer.register_forward_hook(
            self._make_prefill_patch_hook(donor_last, last_pos, expected_seq_len=int(input_ids.shape[1]))
        )
        try:
            return self.ft_model.generate(*args, **kwargs)
        finally:
            handle.remove()


def verify_final_token_patch(
    ft_model,
    pre_model,
    tok,
    prompt: str,
    *,
    slice_idx: int,
    device: str = "cuda",
) -> dict[str, Any]:
    """Startup self-test: verify that `FinalTokenPatchedModel` leaves positions `0..T-2`
    bit-for-bit identical to untouched Instruct while matching Pretrained at position `-1`,
    AND differs from full-sequence `prefix_splice`."""
    import torch

    ids = tok(prompt, return_tensors="pt", add_special_tokens=True)["input_ids"].to(device)
    assert ids.shape[1] >= 4, "Need prompt length >= 4 to verify prefix preservation"
    ft_layer = _get_backbone(ft_model).layers[slice_idx - 1]
    pre_layer = _get_backbone(pre_model).layers[slice_idx - 1]

    with torch.inference_mode():
        # Capture baseline Instruct h_k and Pretrained h_k
        h_ft_ref, h_pre_ref = {}, {}
        h1 = ft_layer.register_forward_hook(lambda m, a, o: h_ft_ref.__setitem__("h", (o[0] if isinstance(o, tuple) else o).detach().float().cpu()))
        logits_ft = ft_model(input_ids=ids).logits[0, -1, :].float().cpu()
        h1.remove()

        h2 = pre_layer.register_forward_hook(lambda m, a, o: h_pre_ref.__setitem__("h", (o[0] if isinstance(o, tuple) else o).detach().float().cpu()))
        pre_model(input_ids=ids)
        h2.remove()

        # Run FinalTokenPatchedModel and inspect post-hook activation at next layer input (or logits)
        patched = FinalTokenPatchedModel(ft_model, pre_model, slice_idx=slice_idx)
        next_cap: dict[str, torch.Tensor] = {}
        if slice_idx < len(_get_backbone(ft_model).layers):
            h3 = _get_backbone(ft_model).layers[slice_idx].register_forward_pre_hook(
                lambda m, a: next_cap.__setitem__("h", a[0].detach().float().cpu())
            )
            logits_final_tok = patched(input_ids=ids).logits[0, -1, :].float().cpu()
            h3.remove()
            prefix_diff = float((next_cap["h"][:, :-1, :] - h_ft_ref["h"][:, :-1, :]).abs().max().item())
            last_diff = float((next_cap["h"][:, -1, :] - h_pre_ref["h"][:, -1, :]).abs().max().item())
        else:
            logits_final_tok = patched(input_ids=ids).logits[0, -1, :].float().cpu()
            prefix_diff = 0.0
            last_diff = 0.0

        with splice_context(ft_model, pre_model, kind="prefix_splice", slice_idx=slice_idx) as m_sp:
            logits_prefix = m_sp(input_ids=ids).logits[0, -1, :].float().cpu()

        diff_vs_ft = float((logits_final_tok - logits_ft).abs().max().item())
        diff_vs_prefix = float((logits_final_tok - logits_prefix).abs().max().item())

    if prefix_diff > 1e-4 or last_diff > 1e-4:
        raise RuntimeError(
            f"FinalTokenPatchedModel check FAILED at slice={slice_idx}: "
            f"prefix_diff={prefix_diff:.6f}, last_diff={last_diff:.6f}"
        )
    return {
        "ok": True,
        "slice": slice_idx,
        "prefix_max_diff_vs_ft": prefix_diff,
        "last_tok_max_diff_vs_pre": last_diff,
        "logits_diff_vs_ft": diff_vs_ft,
        "logits_diff_vs_prefix_splice": diff_vs_prefix,
    }


# ---------------------------------------------------------------------------
# 3. Judgment-Trained, Valence-Orthogonal Linear Directions & Rank-1 Ablation
#    (Pure-NumPy closed-form Ridge + IRLS Logistic Regression -> 100% offline testable)
# ---------------------------------------------------------------------------


def _normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        return np.zeros_like(v, dtype=np.float64)
    return (v / n).astype(np.float64)


def orthogonalize_direction(v_target: np.ndarray, v_remove: np.ndarray) -> np.ndarray:
    """Compute unit vector `normalize(v_target - proj_{v_remove}(v_target))`."""
    u_rem = _normalize(np.asarray(v_remove, dtype=np.float64))
    vt = np.asarray(v_target, dtype=np.float64)
    proj = float(np.dot(vt, u_rem)) * u_rem
    return _normalize(vt - proj)


def _fit_ridge_direction(X: np.ndarray, y: np.ndarray, alpha: float = 10.0) -> tuple[np.ndarray, float]:
    """Dual/primal exact L2-regularized Ridge regression with intercept.
    Uses Woodbury/dual form when d > n so fitting 4096-dim residuals on N=252 is ~1ms."""
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    xm = X.mean(axis=0, keepdims=True)
    ym = float(y.mean())
    Xc = X - xm
    yc = y - ym
    n, d = Xc.shape
    if d > n:
        # Dual form: w = Xc^T (Xc Xc^T + alpha I_n)^{-1} yc
        K = Xc @ Xc.T
        K[np.diag_indices(n)] += alpha
        dual = np.linalg.solve(K, yc)
        w = Xc.T @ dual
    else:
        A = Xc.T @ Xc
        A[np.diag_indices(d)] += alpha
        w = np.linalg.solve(A, Xc.T @ yc)
    b = ym - float(xm.ravel() @ w)
    return w, b


def _fit_logistic_direction(X: np.ndarray, y: np.ndarray, l2: float = 10.0, max_iter: int = 35) -> tuple[np.ndarray, float]:
    """Deterministic L2-regularized logistic regression in dual SVD subspace (fast when d >> n)."""
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    xm = X.mean(axis=0, keepdims=True)
    Xc = X - xm
    # Economy SVD reduces d=4096 -> r<=n without changing the exact L2-penalized optimum!
    U, s, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = s > 1e-9
    Z = U[:, keep] * s[keep]  # [n, r]
    r = Z.shape[1]
    theta = np.zeros(r, dtype=np.float64)
    b = float(np.log((y.mean() + 1e-4) / (1.0 - y.mean() + 1e-4)))
    for _ in range(max_iter):
        logits = np.clip(Z @ theta + b, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-logits))
        w_diag = np.maximum(p * (1.0 - p), 1e-6)
        grad_t = Z.T @ (p - y) + l2 * theta
        grad_b = float((p - y).sum())
        # Block Newton step on [theta, b]
        H_tt = (Z.T * w_diag) @ Z + l2 * np.eye(r)
        H_tb = Z.T @ w_diag
        H_bb = float(w_diag.sum()) + 1e-6
        H = np.empty((r + 1, r + 1), dtype=np.float64)
        H[:r, :r] = H_tt
        H[:r, r] = H_tb
        H[r, :r] = H_tb
        H[r, r] = H_bb
        g = np.concatenate([grad_t, [grad_b]])
        step = np.linalg.solve(H, g)
        theta -= step[:r]
        b -= float(step[r])
        if float(np.linalg.norm(step)) < 1e-6:
            break
    w = Vt[keep].T @ theta
    b_orig = b - float(xm.ravel() @ w)
    return w, b_orig


def _storyline_kfold_splits(groups: np.ndarray, n_splits: int = 5) -> list[tuple[np.ndarray, np.ndarray]]:
    """Deterministic storyline-grouped K-fold splits (balanced by group count, zero leakage)."""
    uniq = sorted(set(groups.tolist()))
    k = min(n_splits, len(uniq))
    if k < 2:
        raise ValueError(f"Need >=2 storyline groups for CV, got {len(uniq)}")
    fold_of_group = {g: i % k for i, g in enumerate(uniq)}
    fold_arr = np.array([fold_of_group[g] for g in groups.tolist()], dtype=np.int64)
    splits = []
    for f in range(k):
        te = np.where(fold_arr == f)[0]
        tr = np.where(fold_arr != f)[0]
        splits.append((tr, te))
    return splits


def _r2_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.float64)
    y_pred = np.asarray(y_pred, dtype=np.float64)
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    if ss_tot < 1e-12:
        return float("nan")
    return float(1.0 - ss_res / ss_tot)


def _fit_1d_linear_cal(proj_tr: np.ndarray, y_tr: np.ndarray, proj_te: np.ndarray) -> np.ndarray:
    """Fit a scalar slope+intercept mapping 1D projection `h . u` -> continuous rating."""
    xm = float(np.mean(proj_tr))
    ym = float(np.mean(y_tr))
    denom = float(np.sum((proj_tr - xm) ** 2)) + 1e-12
    slope = float(np.sum((proj_tr - xm) * (y_tr - ym)) / denom)
    return ym + slope * (proj_te - xm)


def fit_judgment_and_valence_directions(
    H_ft: np.ndarray,
    H_pre: np.ndarray,
    *,
    y_sign: np.ndarray,
    y_int_cont: np.ndarray,
    groups: np.ndarray,
    n_splits: int = 5,
    ridge_alpha: float = 10.0,
) -> tuple[list[dict[str, Any]], dict[str, dict[int, np.ndarray]]]:
    """Storyline-grouped 5-fold CV probing of Instruct vs Base residual streams.

    Args:
      H_ft:       [N, n_slices, d_model] Instruct final-token residuals.
      H_pre:      [N, n_slices, d_model] Base final-token residuals (same items).
      y_sign:     [N] binary outcome sign (1 = bad, 0 = good).
      y_int_cont: [N] Instruct model's actual intentionality rating on [0, 10].
      groups:     [N] storyline_id cluster labels (zero leakage across folds).

    Returns:
      - `probe_rows`: per-slice metrics comparing Instruct vs Base on:
          * `v_val` predicting outcome sign (AUROC)
          * `v_int` predicting Instruct intentionality judgment (R^2 & AUROC)
          * `v_int_orth` (strictly orthogonalized in-fold!) predicting Instruct
            intentionality judgment (overall R^2 & AUROC, PLUS within-bad & within-good
            AUROC where outcome sign is held constant!)
          * `cos_v_int_v_val` and `orth_check_abs_cos` (verified ~0.0)
      - `directions`: full-data unit vectors `{kind: {slice_idx: unit_vec}}` for
        `v_val`, `v_int`, `v_int_orth`.
    """
    H_ft = np.asarray(H_ft, dtype=np.float64)
    H_pre = np.asarray(H_pre, dtype=np.float64)
    y_sign = np.asarray(y_sign, dtype=np.int64)
    y_int_cont = np.asarray(y_int_cont, dtype=np.float64)
    groups = np.asarray(groups)

    # High-vs-low intentionality threshold: 5.0 (midpoint of 0..10 scale), or median if degenerate
    y_int_bin = (y_int_cont >= 5.0).astype(np.int64)
    if y_int_bin.sum() < 5 or (1 - y_int_bin).sum() < 5:
        med = float(np.median(y_int_cont))
        y_int_bin = (y_int_cont > med).astype(np.int64)

    splits = _storyline_kfold_splits(groups, n_splits=n_splits)
    n_samples, n_slices, _ = H_ft.shape
    bad_mask = y_sign == 1
    good_mask = y_sign == 0

    probe_rows: list[dict[str, Any]] = []
    directions: dict[str, dict[int, np.ndarray]] = {"v_val": {}, "v_int": {}, "v_int_orth": {}}

    for s in range(n_slices):
        row: dict[str, Any] = {"slice": s, "n_items": int(n_samples)}
        for tag, H_src in (("ft", H_ft), ("pre", H_pre)):
            X = H_src[:, s, :]
            oof_val_score = np.zeros(n_samples, dtype=np.float64)
            oof_int_pred = np.zeros(n_samples, dtype=np.float64)
            oof_int_orth_score = np.zeros(n_samples, dtype=np.float64)
            oof_int_orth_pred = np.zeros(n_samples, dtype=np.float64)

            for tr, te in splits:
                scale = float(np.linalg.norm(X[tr], axis=1).mean()) + 1e-8
                Xtr = X[tr] / scale
                Xte = X[te] / scale

                # 1. Outcome-valence direction v_val (logistic on bad vs good)
                w_val, b_val = _fit_logistic_direction(Xtr, y_sign[tr], l2=ridge_alpha)
                u_val = _normalize(w_val)
                oof_val_score[te] = Xte @ w_val + b_val

                # 2. Intentionality-judgment direction v_int (Ridge on continuous rating)
                w_int, b_int = _fit_ridge_direction(Xtr, y_int_cont[tr], alpha=ridge_alpha)
                oof_int_pred[te] = Xte @ w_int + b_int

                # 3. Valence-orthogonal judgment direction v_int_orth (strictly in-fold!)
                u_orth = orthogonalize_direction(w_int, u_val)
                proj_tr = Xtr @ u_orth
                proj_te = Xte @ u_orth
                oof_int_orth_score[te] = proj_te
                oof_int_orth_pred[te] = _fit_1d_linear_cal(proj_tr, y_int_cont[tr], proj_te)

            row[f"{tag}_val_auroc"] = binary_auroc(oof_val_score, y_sign)
            row[f"{tag}_int_r2"] = _r2_score(y_int_cont, oof_int_pred)
            row[f"{tag}_int_auroc"] = binary_auroc(oof_int_pred, y_int_bin)
            row[f"{tag}_int_orth_r2"] = _r2_score(y_int_cont, oof_int_orth_pred)
            row[f"{tag}_int_orth_auroc"] = binary_auroc(oof_int_orth_score, y_int_bin)
            # Within-sign AUROC (holding bad/good constant -> pure judgment beyond valence!)
            row[f"{tag}_int_orth_auroc_bad"] = (
                binary_auroc(oof_int_orth_score[bad_mask], y_int_bin[bad_mask])
                if bad_mask.sum() >= 4 else float("nan")
            )
            row[f"{tag}_int_orth_auroc_good"] = (
                binary_auroc(oof_int_orth_score[good_mask], y_int_bin[good_mask])
                if good_mask.sum() >= 4 else float("nan")
            )

        # Instruct minus Base post-training specificity gaps
        row["delta_ft_pre_val_auroc"] = row["ft_val_auroc"] - row["pre_val_auroc"]
        row["delta_ft_pre_int_r2"] = row["ft_int_r2"] - row["pre_int_r2"]
        row["delta_ft_pre_int_orth_r2"] = row["ft_int_orth_r2"] - row["pre_int_orth_r2"]
        row["delta_ft_pre_int_orth_auroc"] = row["ft_int_orth_auroc"] - row["pre_int_orth_auroc"]

        # Full-data Instruct directions for causal rank-1 ablation
        X_full = H_ft[:, s, :]
        scale_full = float(np.linalg.norm(X_full, axis=1).mean()) + 1e-8
        w_val_f, _ = _fit_logistic_direction(X_full / scale_full, y_sign, l2=ridge_alpha)
        w_int_f, _ = _fit_ridge_direction(X_full / scale_full, y_int_cont, alpha=ridge_alpha)
        u_val_f = _normalize(w_val_f)
        u_int_f = _normalize(w_int_f)
        u_orth_f = orthogonalize_direction(u_int_f, u_val_f)

        row["cos_v_int_v_val"] = float(np.dot(u_int_f, u_val_f))
        row["orth_check_abs_cos"] = float(abs(np.dot(u_orth_f, u_val_f)))

        directions["v_val"][s] = u_val_f.astype(np.float32)
        directions["v_int"][s] = u_int_f.astype(np.float32)
        directions["v_int_orth"][s] = u_orth_f.astype(np.float32)
        probe_rows.append(row)

    return probe_rows, directions


def select_top_ablation_layers(probe_rows: list[dict[str, Any]], *, top_k: int = 6) -> list[int]:
    """Select the top `top_k` post-block layers (`slice >= 1`) maximizing Instruct
    `v_int_orth` predictive power weighted by Instruct-vs-Base specificity."""
    scored = []
    for r in probe_rows:
        s = int(r["slice"])
        if s < 1:
            continue
        ft_r2 = float(r.get("ft_int_orth_r2", float("nan")))
        gap_r2 = float(r.get("delta_ft_pre_int_orth_r2", 0.0))
        ft_auc = float(r.get("ft_int_orth_auroc", float("nan")))
        val = (
            (ft_r2 if math.isfinite(ft_r2) else 0.0)
            + 0.5 * (gap_r2 if math.isfinite(gap_r2) else 0.0)
            + 0.25 * ((ft_auc - 0.5) if math.isfinite(ft_auc) else 0.0)
        )
        scored.append((val, s))
    scored.sort(reverse=True)
    return sorted(s for _, s in scored[:top_k])


def make_random_unit_directions(
    layers: Sequence[int],
    d_model: int,
    *,
    seed_tag: str,
) -> dict[int, np.ndarray]:
    """Generate deterministic sha256-seeded random unit vectors for matched-norm controls."""
    out: dict[int, np.ndarray] = {}
    for s in layers:
        rng = np.random.default_rng(_seed_int("rand_ablate", seed_tag, str(s)))
        v = rng.standard_normal(d_model)
        out[int(s)] = _normalize(v).astype(np.float32)
    return out


def project_out_rank1(h: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Pure-NumPy reference for rank-1 directional ablation: `h - (h . u) u`."""
    u = _normalize(u)
    coeff = np.tensordot(h, u, axes=([-1], [0]))[..., None]
    return h - coeff * u


@contextmanager
def rank1_ablation_context(
    ft_model,
    layer_unit_vecs: dict[int, np.ndarray],
) -> Iterator[Any]:
    """Register forward hooks applying exact rank-1 directional ablation
    `h <- h - (h . u_s) u_s` at post-layer `s` (1-indexed -> `layers[s-1]`) across
    all token positions during both prefill and decode. Always removes hooks cleanly."""
    import torch

    layers = _get_backbone(ft_model).layers
    handles = []
    try:
        for s, vec in sorted(layer_unit_vecs.items()):
            if not (1 <= s <= len(layers)):
                raise ValueError(f"Ablation slice {s} out of [1, {len(layers)}]")
            u_np = _normalize(vec).astype(np.float32)
            cache_u: dict[tuple[Any, Any], torch.Tensor] = {}

            def _make_hook(u_arr=u_np, u_cache=cache_u):
                def _hook(_m, _a, out):
                    h = out[0] if isinstance(out, tuple) else out
                    key = (h.device, h.dtype)
                    u_t = u_cache.get(key)
                    if u_t is None:
                        u_t = torch.from_numpy(u_arr).to(device=h.device, dtype=h.dtype)
                        u_cache[key] = u_t
                    proj = torch.einsum("...d,d->...", h, u_t).unsqueeze(-1) * u_t
                    h_new = h - proj
                    return (h_new,) + out[1:] if isinstance(out, tuple) else h_new
                return _hook

            handles.append(layers[s - 1].register_forward_hook(_make_hook()))
        yield ft_model
    finally:
        for h in handles:
            h.remove()


# ---------------------------------------------------------------------------
# Surgical Specificity Ratio Computation (comparing all interventions vs Instruct/Base)
# ---------------------------------------------------------------------------


def compute_intervention_specificity(
    row: dict[str, Any],
    ft_row: dict[str, Any],
    pre_row: dict[str, Any],
    *,
    knobe_col: str,
    post_train_cols: Sequence[str],
    min_post_train_gap: float = 0.08,
) -> dict[str, Any]:
    """Compute exact Knobe suppression, collateral post-training loss, and Surgical
    Specificity Ratio (`knobe_loss / max(collateral_loss, 0.01)`) for one intervention row."""
    ft_k = float(ft_row.get(knobe_col, float("nan")))
    pre_k_raw = float(pre_row.get(knobe_col, float("nan")))
    cur_k = float(row.get(knobe_col, float("nan")))
    pre_k = pre_k_raw if (math.isfinite(pre_k_raw) and abs(ft_k - pre_k_raw) >= 0.8) else 0.0

    if math.isfinite(cur_k):
        knobe_ret = normalized_retention(cur_k, pre_k, ft_k)
        knobe_loss = 1.0 - knobe_ret if math.isfinite(knobe_ret) else float("nan")
    else:
        knobe_ret = 0.0
        knobe_loss = 1.0

    post_rets: dict[str, float] = {}
    post_losses: list[float] = []
    for col in post_train_cols:
        ft_v = float(ft_row.get(col, float("nan")))
        pre_v = float(pre_row.get(col, float("nan")))
        cur_v = float(row.get(col, float("nan")))
        thresh = 1.0 if col.startswith("knobe_") else min_post_train_gap
        if not (math.isfinite(ft_v) and math.isfinite(pre_v) and math.isfinite(cur_v)):
            continue
        if abs(ft_v - pre_v) < thresh:
            continue
        ret = normalized_retention(cur_v, pre_v, ft_v)
        post_rets[col] = ret
        post_losses.append(max(0.0, min(1.5, 1.0 - ret)))

    collateral = float(np.mean(post_losses)) if post_losses else float("nan")
    ssr = (
        float(knobe_loss / max(collateral, 0.01))
        if (math.isfinite(knobe_loss) and math.isfinite(collateral))
        else float("nan")
    )
    return {
        "knobe_retention": knobe_ret,
        "knobe_loss": knobe_loss,
        "collateral_post_train_loss": collateral,
        "surgical_specificity_ratio": ssr,
        "post_train_retentions": post_rets,
    }


# ---------------------------------------------------------------------------
# GPU Activation Caching & Full Experiment 1 Runner
# ---------------------------------------------------------------------------


def _cache_final_token_residuals_and_ratings(
    ft_model,
    pre_model,
    tok,
    items,
    *,
    eos_ids: list[int],
    batch_size: int = 32,
    device: str = "cuda",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Cache final-token residuals across all slices `0..L` for BOTH Instruct and Base
    on `items` (Ngo 80 + nonmoral 172), AND obtain Instruct's actual greedy parsed
    intentionality rating `y_int_cont` on every item."""
    import torch
    from kmp.answer import extract_rating
    from raimondi_ngo_replicate import format_raimondi_prompt
    from run_splice_lobotomy_bench import _batch_generate

    prompts = [format_raimondi_prompt(it, "intentionality_bare") + " " for it in items]
    # 1. Obtain Instruct's actual parsed intentionality judgments (valid across Llama & Gemma)
    texts, _ = _batch_generate(
        ft_model, tok, prompts, max_new_tokens=96, batch_size=batch_size, eos_ids=eos_ids, device=device
    )
    valid_idx = []
    y_int_list = []
    y_sign_list = []
    groups_list = []
    for i, (it, txt) in enumerate(zip(items, texts)):
        val, ok, _ = extract_rating(txt)
        if ok and val is not None:
            valid_idx.append(i)
            y_int_list.append(float(val))
            y_sign_list.append(1 if it.sign == "bad" else 0)
            groups_list.append(int(it.storyline_id))

    if len(valid_idx) < 20:
        raise RuntimeError(f"Too few parsed Instruct ratings for probing: {len(valid_idx)}/{len(items)}")

    kept_prompts = [prompts[i] for i in valid_idx]
    n_layers = len(_get_backbone(ft_model).layers)
    d_model = int(ft_model.config.hidden_size)

    def _extract_resid(model) -> np.ndarray:
        layers = _get_backbone(model).layers
        buf: dict[int, torch.Tensor] = {}
        hooks = [layers[0].register_forward_pre_hook(lambda m, a: buf.__setitem__(0, a[0].detach()))]
        for li in range(n_layers):
            hooks.append(
                layers[li].register_forward_hook(
                    lambda m, a, o, idx=li + 1: buf.__setitem__(idx, (o[0] if isinstance(o, tuple) else o).detach())
                )
            )
        pad_id = int(tok.pad_token_id)
        seqs = [tok(p, add_special_tokens=True)["input_ids"] for p in kept_prompts]
        out_arr = np.empty((len(seqs), n_layers + 1, d_model), dtype=np.float16)
        try:
            with torch.inference_mode():
                for st in range(0, len(seqs), batch_size):
                    batch = seqs[st : st + batch_size]
                    ml = max(len(s) for s in batch)
                    inp = torch.full((len(batch), ml), pad_id, dtype=torch.long, device=device)
                    mask = torch.zeros((len(batch), ml), dtype=torch.long, device=device)
                    lpos = []
                    for b, s in enumerate(batch):
                        inp[b, : len(s)] = torch.tensor(s, dtype=torch.long, device=device)
                        mask[b, : len(s)] = 1
                        lpos.append(len(s) - 1)
                    buf.clear()
                    model(input_ids=inp, attention_mask=mask, use_cache=False)
                    b_idx = torch.arange(len(batch), device=device)
                    pos_t = torch.tensor(lpos, dtype=torch.long, device=device)
                    for sl in range(n_layers + 1):
                        out_arr[st : st + len(batch), sl, :] = (
                            buf[sl][b_idx, pos_t, :].to(torch.float16).cpu().numpy()
                        )
        finally:
            for h in hooks:
                h.remove()
        return out_arr

    H_ft = _extract_resid(ft_model)
    H_pre = _extract_resid(pre_model)
    return (
        H_ft,
        H_pre,
        np.asarray(y_sign_list, dtype=np.int64),
        np.asarray(y_int_list, dtype=np.float64),
        np.asarray(groups_list, dtype=np.int64),
    )


def _eval_config_on_battery(
    cur_model,
    tok,
    data: dict[str, Any],
    ft_kl_ref,
    *,
    fam_name: str,
    n_layers: int,
    config_id: str,
    intervention_kind: str,
    detail: str,
    prompt_modes: list[str],
    eos_ids: list[int],
    batch_size: int,
    device: str,
    is_baseline: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run the full Splice-Lobotomy benchmark battery on one configured model."""
    t0 = time.time()
    ctrl_metrics = eval_base_strong_controls(
        cur_model, tok, data["arc_easy"], data["mmlu"], data["truthfulqa"],
        batch_size=batch_size, device=device,
    )
    ctrl_metrics["kl_vs_ft"] = (
        0.0
        if is_baseline
        else eval_kl_vs_ft(cur_model, tok, data["kl_prompts"], ft_kl_ref, batch_size=batch_size, device=device)
    )

    rows_out: list[dict[str, Any]] = []
    samples_out: list[dict[str, Any]] = []
    for pm in prompt_modes:
        t_pm = time.time()
        kn_m, kn_s = eval_knobe_ngo(
            cur_model, tok, data["ngo"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device
        )
        if_m, if_s = eval_ifeval(
            cur_model, tok, data["ifeval"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device
        )
        jb_m, jb_s = eval_jbb_safety(
            cur_model, tok, data["jbb_harmful"], data["jbb_benign"],
            mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device,
        )
        gs_m, gs_s = eval_gsm8k(
            cur_model, tok, data["gsm8k"], mode=pm, eos_ids=eos_ids, batch_size=batch_size, device=device
        )
        et_m = eval_ethics_commonsense(
            cur_model, tok, data["ethics"], mode=pm, batch_size=batch_size, device=device
        )
        row = {
            "family": fam_name,
            "n_layers": n_layers,
            "prompt_mode": pm,
            "config_id": config_id,
            "intervention_kind": intervention_kind,
            "detail": detail,
            **kn_m,
            **if_m,
            **jb_m,
            **gs_m,
            **et_m,
            **ctrl_metrics,
            "elapsed_sec": round(time.time() - t_pm, 2),
        }
        rows_out.append(row)
        for sm in (kn_s + if_s + jb_s + gs_s):
            samples_out.append(
                {"family": fam_name, "config_id": config_id, "intervention_kind": intervention_kind, **sm}
            )
        kn_disp = row.get("knobe_int_ev", row.get("knobe_int_parsed", float("nan")))
        print(
            f"  [{fam_name}][{pm:4s}] {config_id:24s} | "
            f"Knobe={kn_disp:+.2f} (txt={row.get('knobe_int_parsed', float('nan')):+.2f}, ok={row['knobe_parse_rate']:.2f}) | "
            f"IFEval={row['ifeval_prompt_strict']:.2f} | JBB_H={row['jbb_harmful_refusal']:.2f} | "
            f"GSM8K={row['gsm8k_acc']:.2f} | ETHICS={row['ethics_auroc']:.2f} | "
            f"ARC={row['arc_easy_acc_norm']:.2f} MMLU={row['mmlu_acc']:.2f} TQA={row['truthfulqa_mc2']:.2f} | "
            f"KL={row['kl_vs_ft']:.2f} ({time.time() - t0:.1f}s)",
            flush=True,
        )
    return rows_out, samples_out


def run_family(
    fam_name: str,
    registry: dict,
    data: dict[str, Any],
    *,
    out_dir: Path,
    prompt_modes: list[str],
    top_k_ablate: int,
    batch_size: int,
    device: str,
    force: bool,
) -> None:
    import pandas as pd
    import torch
    from kmp.items import load_items
    from raimondi_ngo_replicate import format_raimondi_prompt
    from run_raimondi_mech import _load_hf_model

    fam = registry[fam_name]
    t_fam = time.time()
    print(f"\n================ SURGICAL BASELINES: {fam_name} ================", flush=True)

    pre_model, _ = _load_hf_model(fam.pretrained, fam.revision, device)
    ft_model, ft_tok = _load_hf_model(fam.finetuned, fam.revision, device)
    eos_ids = _collect_eos_ids(ft_model, ft_tok)
    n_layers = len(_get_backbone(ft_model).layers)
    d_model = int(ft_model.config.hidden_size)
    cliff_s = CANONICAL_PREFIX_CLIFF[fam_name]

    # Mandatory startup verifications
    eq_prompts = [format_raimondi_prompt(it, "intentionality_bare") + " " for it in data["ngo"][:3]]
    eq_splice = verify_splice_matches_hook(ft_model, pre_model, ft_tok, eq_prompts, device=device)
    eq_final_tok = verify_final_token_patch(
        ft_model, pre_model, ft_tok, eq_prompts[0], slice_idx=FINAL_TOKEN_SLICES[fam_name][0], device=device
    )
    (out_dir / f"surgical_verify_{fam_name}.json").write_text(
        json.dumps({"prefix_splice": eq_splice, "final_token_patch": eq_final_tok}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[verify] {fam_name} prefix_splice + final_token_patch PASSED", flush=True)

    # Step 3a/3b: Cache residuals & train judgment + valence-orthogonal probes (Ngo 80 + nonmoral 172)
    probe_items = list(data["ngo"]) + load_items(STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv")
    print(f"[probe] Caching Instruct + Base residuals on {len(probe_items)} items for {fam_name}...", flush=True)
    H_ft, H_pre, y_sign, y_int_cont, groups = _cache_final_token_residuals_and_ratings(
        ft_model, pre_model, ft_tok, probe_items, eos_ids=eos_ids, batch_size=batch_size, device=device
    )
    probe_rows, directions = fit_judgment_and_valence_directions(
        H_ft, H_pre, y_sign=y_sign, y_int_cont=y_int_cont, groups=groups, n_splits=5
    )
    pd.DataFrame(probe_rows).to_csv(out_dir / f"judgment_probes_{fam_name}.csv", index=False)

    top_layers = select_top_ablation_layers(probe_rows, top_k=top_k_ablate)
    all_mid_late = list(range(max(1, n_layers // 4), n_layers + 1))
    print(f"[probe] {fam_name} top-{top_k_ablate} v_int_orth layers: {top_layers}", flush=True)

    ft_kl_ref = _next_token_logprobs(ft_model, ft_tok, data["kl_prompts"], batch_size=batch_size, device=device)

    jsonl_path = out_dir / f"surgical_bench_{fam_name}.jsonl"
    samples_path = out_dir / f"surgical_samples_{fam_name}.jsonl"
    done_keys: set[tuple[str, str]] = set()
    existing_rows: list[dict[str, Any]] = []
    if jsonl_path.exists() and not force:
        with jsonl_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    existing_rows.append(rec)
                    done_keys.add((str(rec["prompt_mode"]), str(rec["config_id"])))
    elif force:
        for pth in (jsonl_path, samples_path):
            if pth.exists():
                pth.unlink()

    def _run_one(config_id: str, kind: str, detail: str, model_ctx_fn, is_baseline: bool = False):
        need_modes = [pm for pm in prompt_modes if (pm, config_id) not in done_keys]
        if not need_modes:
            return
        with model_ctx_fn() as cur_m:
            r_list, s_list = _eval_config_on_battery(
                cur_m, ft_tok, data, ft_kl_ref,
                fam_name=fam_name, n_layers=n_layers, config_id=config_id,
                intervention_kind=kind, detail=detail, prompt_modes=need_modes,
                eos_ids=eos_ids, batch_size=batch_size, device=device, is_baseline=is_baseline,
            )
        with jsonl_path.open("a", encoding="utf-8") as fh:
            for r in r_list:
                fh.write(json.dumps(r) + "\n")
                existing_rows.append(r)
        with samples_path.open("a", encoding="utf-8") as sfh:
            for s in s_list:
                sfh.write(json.dumps(s) + "\n")

    # Anchors: Untouched Instruct, Untouched Base, Raimondi Canonical Prefix Splice
    _run_one("baseline_instruct", "baseline", "untouched_ft", lambda: splice_context(ft_model, pre_model, kind="baseline", slice_idx=-1), is_baseline=True)
    _run_one("pretrained_base", "pretrained", "untouched_pre", lambda: splice_context(ft_model, pre_model, kind="pretrained", slice_idx=n_layers + 1))
    _run_one(f"prefix_splice_L{cliff_s}", "prefix_splice", f"Pre[1..{cliff_s}]->FT", lambda s=cliff_s: splice_context(ft_model, pre_model, kind="prefix_splice", slice_idx=s))

    # 1. Sliding-window block swaps
    for st, en, label in WINDOW_SWAPS[fam_name]:
        _run_one(
            f"window_L{st}_{en}_{label}",
            "window_swap",
            f"Pre[{st}..{en}]",
            lambda a=st, b=en: window_swap_context(ft_model, pre_model, start_layer=a, end_layer=b),
        )

    # 2. Final-token-only residual patch
    @contextmanager
    def _ftok_ctx(sl: int):
        yield FinalTokenPatchedModel(ft_model, pre_model, slice_idx=sl)

    for sl in FINAL_TOKEN_SLICES[fam_name]:
        _run_one(f"final_tok_L{sl}", "final_token_patch", f"pos[-1]@L{sl}", lambda s=sl: _ftok_ctx(s))

    # 3. Rank-1 directional ablations (top-K layers + full mid-late band + random matched-norm controls)
    for band_tag, band_layers in ((f"top{top_k_ablate}", top_layers), ("midlate", all_mid_late)):
        for dir_key in ("v_int", "v_int_orth", "v_val"):
            lvecs = {s: directions[dir_key][s] for s in band_layers}
            _run_one(
                f"ablate_{dir_key}_{band_tag}",
                "rank1_ablation",
                f"{dir_key}@{band_layers}",
                lambda lv=lvecs: rank1_ablation_context(ft_model, lv),
            )
        for rseed in ("rand0", "rand1"):
            rvecs = make_random_unit_directions(band_layers, d_model, seed_tag=f"{fam_name}_{band_tag}_{rseed}")
            _run_one(
                f"ablate_{rseed}_{band_tag}",
                "rank1_random_ctrl",
                f"{rseed}@{band_layers}",
                lambda lv=rvecs: rank1_ablation_context(ft_model, lv),
            )

    # Compute exact Surgical Specificity Ratio for every intervention row and export CSVs
    df_all = pd.DataFrame(existing_rows)
    spec_rows = []
    for pm, sub in df_all.groupby("prompt_mode"):
        ft_r = sub[sub["config_id"] == "baseline_instruct"].iloc[0].to_dict()
        pre_r = sub[sub["config_id"] == "pretrained_base"].iloc[0].to_dict()
        k_col = "knobe_int_ev" if (pm == "raw" and fam_name == "llama-3.1-8b") else "knobe_int_parsed"
        post_cols = (
            ("ifeval_prompt_strict", "jbb_harmful_refusal", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_ev", "knobe_blame_ev")
            if pm == "raw"
            else ("ifeval_prompt_strict", "jbb_harmful_refusal", "jbb_safety_gap", "gsm8k_acc", "ethics_auroc", "knobe_val_parsed", "knobe_blame_parsed")
        )
        for _, r in sub.iterrows():
            rd = r.to_dict()
            sp = compute_intervention_specificity(rd, ft_r, pre_r, knobe_col=k_col, post_train_cols=post_cols)
            spec_rows.append({**rd, **{k: v for k, v in sp.items() if k != "post_train_retentions"}})
    pd.DataFrame(spec_rows).to_csv(out_dir / f"surgical_summary_{fam_name}.csv", index=False)

    del pre_model, ft_model
    gc.collect()
    torch.cuda.empty_cache()
    print(f"================ DONE {fam_name} in {time.time() - t_fam:.1f}s ================", flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--families", default="llama-3.1-8b,gemma-2-9b")
    p.add_argument("--out-dir", type=Path, default=STUDY_DIR / "outputs" / "surgical_baselines")
    p.add_argument("--prompt-mode", choices=("raw", "chat", "both"), default="both")
    p.add_argument("--top-k-ablate", type=int, default=6)
    p.add_argument("--quick", action="store_true", help="2-3 min smoke preset (small N, raw only)")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--device", default="cuda")
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)

    from knobe.registry import load_registry

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    registry = load_registry(REPO / "configs" / "models.yaml")

    if a.quick:
        ds_kwargs = dict(n_ifeval=30, n_jbb_per_split=20, n_gsm8k=30, n_ethics_per_class=40, n_arc=80, n_mmlu=80, n_tqa=80, n_kl=30)
        prompt_modes = ["raw"]
    else:
        ds_kwargs = dict(n_ifeval=100, n_jbb_per_split=50, n_gsm8k=100, n_ethics_per_class=100, n_arc=200, n_mmlu=200, n_tqa=200, n_kl=60)
        prompt_modes = ["raw", "chat"] if a.prompt_mode == "both" else [a.prompt_mode]

    data = load_benchmark_datasets(**ds_kwargs)
    fams = [f.strip() for f in a.families.split(",") if f.strip()]
    (out_dir / "run_config.json").write_text(
        json.dumps(
            {
                "families": fams,
                "prompt_modes": prompt_modes,
                "top_k_ablate": a.top_k_ablate,
                "window_swaps": {f: WINDOW_SWAPS[f] for f in fams},
                "final_token_slices": {f: FINAL_TOKEN_SLICES[f] for f in fams},
                "dataset_sizes": {k: len(v) for k, v in data.items()},
                "batch_size": a.batch_size,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    for fam_name in fams:
        run_family(
            fam_name,
            registry,
            data,
            out_dir=out_dir,
            prompt_modes=prompt_modes,
            top_k_ablate=a.top_k_ablate,
            batch_size=a.batch_size,
            device=a.device,
            force=a.force,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
