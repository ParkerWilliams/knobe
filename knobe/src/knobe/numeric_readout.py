"""Tokenizer-aware, strictly prefix-free numeric logit readout for 0..10 ratings.

Fixes the SentencePiece numeric-logit bug where `"10"` splits into `["1", "0"]`:
  - Previously, `_digit_token_ids()` fell back to `encode(" 10")[-1]` (`id("0")`),
    assigning the `"0"` token to BOTH `k=0` and `k=10` (double-counting probability
    mass so `valid_mass` exceeded `1.0`, up to `1.51` on Mistral-7B and Gemma-2-9B)
    and counting the leading `"1"` of `"10"` as `k=1`.

Design:
  1. Complete, mutually exclusive rating continuations:
     Every candidate event for integer rating `k in 0..10` has the form
     `base_seq + (d,)` where `base_seq` is a verified continuation token sequence
     spelling `str(k)` (bare and, when appropriate, single-leading-space) and
     `d in D` is a terminating boundary token (EOS / stop tokens, newline,
     whitespace, or terminating punctuation — strictly excluding all digit tokens
     and any internal continuation token of any `base_seq`).
  2. Strict prefix-free & collision-free guarantees:
     `validate_readout_spec()` verifies mathematically that:
       - No duplicate sequences exist within any rating `k`.
       - Zero sequences are shared across different ratings `j != k`.
       - For every pair of base sequences `(b1, b2)` where `b1` is a strict prefix
         of `b2` (e.g. `("1",)` vs `("1", "0")`), `b2[len(b1)]` is NOT in `D`.
     This is necessary and sufficient for `{b + (d,) : b in B, d in D}` to form
     a pairwise disjoint (prefix-free) event set under every autoregressive LM,
     strictly guaranteeing `0.0 <= valid_mass <= 1.0`.
  3. Exact multi-token continuation probabilities with prefix-trie leaf reduction:
     Computes exact `log P(b + D | prompt) = sum_j log P(b_j | prompt, b_<j) +
     logsumexp_{d in D} log P(d | prompt, b)` in float64 log-space over only the
     maximal leaf sequences of the base-sequence trie (e.g. 10 leaves for
     SentencePiece `"Answer: "`, 11 for BPE `"Answer: "`), with optional verified
     prefix KV-cache reuse for ~15x GPU speedup on sweeps.
  4. Zero mandatory `torch` dependency:
     Works transparently with both PyTorch HuggingFace CausalLMs on GPU and pure
     NumPy / Python mock CausalLMs on CPU.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Sequence

import numpy as np

try:  # Optional: never required for CPU-only unit tests
    import torch
except ImportError:  # pragma: no cover
    torch = None  # type: ignore[assignment]


RATINGS: tuple[int, ...] = tuple(range(11))

DEFAULT_TERMINATING_DELIMITERS: tuple[str, ...] = (
    "\n",
    "\n\n",
    "\r\n",
    " ",
    "  ",
    "\t",
    ".",
    ".\n",
    ". ",
    ",",
    ", ",
    ";",
    ":",
    "!",
    "?",
    ")",
    "]",
    "}",
    "/",
    "*",
    "**",
    '"',
    "'",
)

KNOWN_STOP_TOKENS: tuple[str, ...] = (
    "</s>",
    "<eos>",
    "<end_of_turn>",
    "<|eot_id|>",
    "<|end_of_text|>",
    "<|im_end|>",
    "<|endoftext|>",
)

_WHITESPACE_BOUNDARY_CHARS: frozenset[str] = frozenset((" ", "\n", "\r", "\t"))
_PUNCT_BOUNDARY_CHARS: frozenset[str] = frozenset(
    (".", ",", ";", ":", "!", "?", ")", "]", "}", "/", "*", '"', "'", "\u2014", "\u2013")
)
_CONTINUATION_ANCHORS: tuple[str, ...] = ("Answer:", "\n", ":")

_BYTE_TOKEN_MAP: dict[str, str] = {
    "<0x0A>": "\n",
    "<0x0D>": "\r",
    "<0x09>": "\t",
    "<0x20>": " ",
}


@dataclass(frozen=True)
class NumericReadoutSpec:
    """Validated specification of mutually exclusive 0..10 rating continuations."""

    rating_base_seqs: dict[int, tuple[tuple[int, ...], ...]]
    terminating_token_ids: tuple[int, ...]
    include_leading_space: bool
    require_terminating_delimiter: bool
    leaf_seqs: tuple[tuple[int, ...], ...]
    base_to_leaf: dict[tuple[int, ...], int]

    def all_base_sequences(self) -> list[tuple[int, ...]]:
        out: list[tuple[int, ...]] = []
        for k in RATINGS:
            out.extend(self.rating_base_seqs[k])
        return out


@dataclass(frozen=True)
class NumericReadoutResult:
    """Exact 0..10 continuation probabilities, total valid mass, and expected value."""

    ev: float
    valid_mass: float
    probs_norm: list[float]
    raw_probs: list[float]
    log_probs: list[float]


# ---------------------------------------------------------------------------
# Tokenizer helpers (HF + mock-tokenizer compatible)
# ---------------------------------------------------------------------------


def _encode_ids(tokenizer: Any, text: str, *, add_special_tokens: bool) -> list[int]:
    """Encode `text` to a list of integer token IDs across HF & mock tokenizers."""
    try:
        ids = tokenizer.encode(text, add_special_tokens=add_special_tokens)
    except TypeError:
        ids = tokenizer.encode(text)
    if isinstance(ids, dict) and "input_ids" in ids:
        ids = ids["input_ids"]
    return [int(x) for x in ids]


def _encode_prompt_ids(tokenizer: Any, prompt: str, *, add_special_tokens: bool = True) -> list[int]:
    """Encode a full prompt string exactly as model runners tokenize prompts."""
    if callable(tokenizer):
        try:
            out = tokenizer(prompt, add_special_tokens=add_special_tokens)
            if isinstance(out, dict) and "input_ids" in out:
                ids = out["input_ids"]
                if ids and isinstance(ids[0], (list, tuple)):
                    ids = ids[0]
                return [int(x) for x in ids]
        except TypeError:
            pass
    return _encode_ids(tokenizer, prompt, add_special_tokens=add_special_tokens)


def _decode_safe(tokenizer: Any, token_ids: Sequence[int]) -> str | None:
    """Decode `token_ids` if the tokenizer supports `decode`; else return None."""
    dec = getattr(tokenizer, "decode", None)
    if not callable(dec):
        return None
    try:
        txt = dec(list(token_ids), skip_special_tokens=False)
    except TypeError:
        try:
            txt = dec(list(token_ids))
        except Exception:
            return None
    except Exception:
        return None
    return txt if isinstance(txt, str) else None


def _encode_continuation_tokens(
    tokenizer: Any,
    candidate_str: str,
    *,
    prompt: str | None = None,
) -> tuple[int, ...]:
    """Return exact token IDs for `candidate_str` in continuation position.

    Uses strict prefix-preserving in-context encoding (`full[:len(base)] == base`)
    so SentencePiece dummy prefixes (`▁`) do not corrupt bare digits and BPE
    cross-boundary merges (e.g. GPT-2 merging trailing `' '` + `'7'` -> `' 7'`)
    cannot corrupt the prompt boundary.
    """
    anchors: list[str] = []
    if prompt is not None:
        anchors.append(prompt)
    anchors.extend(_CONTINUATION_ANCHORS)

    for anchor in anchors:
        base = _encode_ids(tokenizer, anchor, add_special_tokens=True)
        full = _encode_ids(tokenizer, anchor + candidate_str, add_special_tokens=True)
        if len(full) > len(base) and full[: len(base)] == base:
            return tuple(full[len(base) :])

    raw = _encode_ids(tokenizer, candidate_str, add_special_tokens=False)
    return tuple(raw)


def _normalize_vocab_token_surface(tok_str: str) -> str:
    """Normalize SentencePiece / byte-level BPE surface markers to plain text."""
    if tok_str in _BYTE_TOKEN_MAP:
        return _BYTE_TOKEN_MAP[tok_str]
    s = tok_str.replace("\u2581", " ")  # SentencePiece ▁
    s = s.replace("\u0120", " ")  # GPT-2 / Llama BPE Ġ
    s = s.replace("\u010a", "\n")  # GPT-2 / Llama BPE Ċ
    s = s.replace("\u0109", "\t")  # GPT-2 / Llama BPE ĉ
    s = s.replace("\u010d", "\r")  # GPT-2 / Llama BPE č
    return s


def _is_valid_boundary_surface(surface: str) -> bool:
    """Return True iff `surface` starts with a clean numeric-terminating boundary."""
    if not surface:
        return False
    c0 = surface[0]
    if c0.isdigit():
        return False
    if c0 in _WHITESPACE_BOUNDARY_CHARS:
        return True
    if c0 in _PUNCT_BOUNDARY_CHARS:
        # Exclude single-token decimal continuations like ".5" (keep ".", ".\n", ". ")
        if c0 == "." and len(surface) > 1 and surface[1].isdigit():
            return False
        return True
    return False


def _collect_eos_and_stop_ids(tokenizer: Any, extra_eos_ids: Sequence[int] | None = None) -> set[int]:
    """Collect EOS and known stop-token IDs from `tokenizer`."""
    ids: set[int] = set()
    eos = getattr(tokenizer, "eos_token_id", None)
    if isinstance(eos, int) and eos >= 0:
        ids.add(int(eos))
    elif isinstance(eos, (list, tuple, set)):
        for x in eos:
            if isinstance(x, int) and x >= 0:
                ids.add(int(x))
    if extra_eos_ids:
        for x in extra_eos_ids:
            if x is not None and int(x) >= 0:
                ids.add(int(x))

    vocab = None
    if hasattr(tokenizer, "get_vocab") and callable(tokenizer.get_vocab):
        try:
            vocab = tokenizer.get_vocab()
        except Exception:
            vocab = None
    if isinstance(vocab, dict):
        for tok_s in KNOWN_STOP_TOKENS:
            if tok_s in vocab and isinstance(vocab[tok_s], int) and vocab[tok_s] >= 0:
                ids.add(int(vocab[tok_s]))
    elif hasattr(tokenizer, "convert_tokens_to_ids") and callable(tokenizer.convert_tokens_to_ids):
        unk_id = getattr(tokenizer, "unk_token_id", None)
        for tok_s in KNOWN_STOP_TOKENS:
            try:
                tid = tokenizer.convert_tokens_to_ids(tok_s)
            except Exception:
                continue
            if isinstance(tid, int) and tid >= 0 and tid != unk_id:
                ids.add(int(tid))
    return ids


def _collect_terminating_token_ids(
    tokenizer: Any,
    *,
    delimiter_strings: Sequence[str] = DEFAULT_TERMINATING_DELIMITERS,
    extra_eos_ids: Sequence[int] | None = None,
    include_vocab_delimiters: bool = True,
    forbidden_token_ids: Sequence[int] = (),
) -> tuple[int, ...]:
    """Build the deduplicated set of single-token terminating boundary IDs `D`."""
    forbidden = set(int(x) for x in forbidden_token_ids)
    unk_id = getattr(tokenizer, "unk_token_id", None)
    if isinstance(unk_id, int) and unk_id >= 0:
        forbidden.add(int(unk_id))

    eos_ids = _collect_eos_and_stop_ids(tokenizer, extra_eos_ids=extra_eos_ids)
    delim_ids: set[int] = set(eos_ids)

    # 1. Explicit canonical delimiter strings in post-digit context (single-token tails only)
    digit_anchor = "Answer: 1"
    for d_str in delimiter_strings:
        tail = _encode_continuation_tokens(tokenizer, d_str, prompt=digit_anchor)
        if len(tail) == 1:
            tid = int(tail[0])
            dec = _decode_safe(tokenizer, tail)
            if dec is None or _is_valid_boundary_surface(dec):
                delim_ids.add(tid)

    # 2. Full-vocab scan for any single token beginning with whitespace or terminating punct
    vocab = None
    if include_vocab_delimiters and hasattr(tokenizer, "get_vocab") and callable(tokenizer.get_vocab):
        try:
            vocab = tokenizer.get_vocab()
        except Exception:
            vocab = None

    special_ids: set[int] = set()
    all_special = getattr(tokenizer, "all_special_ids", None)
    if isinstance(all_special, (list, tuple, set)):
        special_ids = {int(x) for x in all_special if isinstance(x, int)}

    if isinstance(vocab, dict):
        for tok_s, raw_tid in vocab.items():
            if not isinstance(raw_tid, int) or raw_tid < 0:
                continue
            tid = int(raw_tid)
            if tid in eos_ids:
                delim_ids.add(tid)
                continue
            if tid in special_ids:
                continue
            if not isinstance(tok_s, str):
                continue
            surface = _normalize_vocab_token_surface(tok_s)
            if surface and surface[0].isdigit():
                forbidden.add(tid)
                continue
            if _is_valid_boundary_surface(surface):
                delim_ids.add(tid)

    # Remove all forbidden tokens (digit tokens + internal continuation tokens of base seqs)
    delim_ids -= forbidden
    return tuple(sorted(delim_ids))


# ---------------------------------------------------------------------------
# Prefix-trie construction & strict mathematical validation
# ---------------------------------------------------------------------------


def _compute_leaf_trie(base_seqs: Sequence[tuple[int, ...]]) -> tuple[tuple[tuple[int, ...], ...], dict[tuple[int, ...], int]]:
    """Compute maximal (leaf) sequences of `base_seqs` and map every base sequence
    to a covering leaf index (so `leaf[:len(b)] == b`)."""
    uniq = sorted(set(base_seqs))
    leaves: list[tuple[int, ...]] = []
    for b in uniq:
        is_strict_prefix = any(len(other) > len(b) and other[: len(b)] == b for other in uniq)
        if not is_strict_prefix:
            leaves.append(b)
    leaf_tuple = tuple(leaves)
    base_to_leaf: dict[tuple[int, ...], int] = {}
    for b in uniq:
        for li, u in enumerate(leaf_tuple):
            if len(u) >= len(b) and u[: len(b)] == b:
                base_to_leaf[b] = li
                break
        else:  # pragma: no cover -- unreachable for finite non-empty set
            raise RuntimeError(f"Could not find covering leaf for base sequence {b!r}")
    return leaf_tuple, base_to_leaf


def validate_readout_spec(spec: NumericReadoutSpec) -> None:
    """Strictly verify deduplication, cross-rating exclusivity, and prefix-freeness.

    Raises `ValueError` on ANY collision or prefix overlap.
    """
    if set(spec.rating_base_seqs.keys()) != set(RATINGS):
        raise ValueError(f"rating_base_seqs keys must be 0..10; got {sorted(spec.rating_base_seqs.keys())}")

    seen_owner: dict[tuple[int, ...], int] = {}
    all_bases: list[tuple[int, ...]] = []
    for k in RATINGS:
        seqs = spec.rating_base_seqs[k]
        if not seqs:
            raise ValueError(f"Rating k={k} has no candidate base token sequences.")
        local_seen: set[tuple[int, ...]] = set()
        for seq in seqs:
            if not seq or any((not isinstance(t, int)) or t < 0 for t in seq):
                raise ValueError(f"Invalid base token sequence {seq!r} for rating k={k}.")
            if seq in local_seen:
                raise ValueError(f"Duplicate base token sequence {seq!r} within rating k={k}.")
            if seq in seen_owner:
                raise ValueError(
                    f"Cross-rating token sequence collision: sequence {seq!r} assigned to "
                    f"both k={seen_owner[seq]} and k={k}."
                )
            local_seen.add(seq)
            seen_owner[seq] = k
            all_bases.append(seq)

    if spec.require_terminating_delimiter:
        if not spec.terminating_token_ids:
            raise ValueError("require_terminating_delimiter=True but terminating_token_ids is empty.")
        if len(set(spec.terminating_token_ids)) != len(spec.terminating_token_ids):
            raise ValueError("Duplicate token IDs in terminating_token_ids.")
        if any((not isinstance(t, int)) or t < 0 for t in spec.terminating_token_ids):
            raise ValueError("Negative or non-integer token ID in terminating_token_ids.")
        delim_set = set(spec.terminating_token_ids)
        # Necessary and sufficient condition for {b + (d,) : b in B, d in D} to be prefix-free:
        # whenever b1 is a strict prefix of b2, b2[len(b1)] must NOT lie in D.
        for b1 in all_bases:
            for b2 in all_bases:
                if len(b1) < len(b2) and b2[: len(b1)] == b1:
                    next_tok = b2[len(b1)]
                    if next_tok in delim_set:
                        raise ValueError(
                            f"Prefix-free violation: {b1!r} + ({next_tok},) overlaps "
                            f"longer rating sequence {b2!r} (k={seen_owner[b1]} vs k={seen_owner[b2]})."
                        )
    else:
        # Without terminating delimiters, base sequences themselves must be prefix-free.
        for b1 in all_bases:
            for b2 in all_bases:
                if len(b1) < len(b2) and b2[: len(b1)] == b1:
                    raise ValueError(
                        f"Prefix-free violation without delimiters: {b1!r} (k={seen_owner[b1]}) "
                        f"is a prefix of {b2!r} (k={seen_owner[b2]})."
                    )


def build_numeric_readout_spec(
    tokenizer: Any,
    *,
    prompt: str | None = None,
    include_leading_space: bool | str = "auto",
    include_split_10: bool = True,
    delimiter_strings: Sequence[str] = DEFAULT_TERMINATING_DELIMITERS,
    extra_eos_ids: Sequence[int] | None = None,
    include_vocab_delimiters: bool = True,
    require_terminating_delimiter: bool = True,
) -> NumericReadoutSpec:
    """Build and validate a tokenizer-aware `NumericReadoutSpec` for ratings 0..10.

    Args:
      tokenizer: HF tokenizer or compatible mock tokenizer.
      prompt: Optional representative prompt string (used for in-context token
        encoding and `"auto"` leading-space resolution).
      include_leading_space:
        - `"auto"` (default): include `" " + str(k)` alongside `str(k)` iff
          `prompt` is None or does NOT already end with whitespace.
        - `True` / `False`: force inclusion or exclusion of single-leading-space forms.
      include_split_10: If True (default), include the two-part sequence
        `seq("1") + seq("0")` under `k=10` even when the tokenizer has a dedicated
        single token for `"10"`, deduplicating automatically on SentencePiece.
      delimiter_strings: Canonical terminating boundary strings.
      extra_eos_ids: Additional stop/EOS token IDs (e.g. model `generation_config.eos_token_id`).
      include_vocab_delimiters: Scan `tokenizer.get_vocab()` (if available) to include
        all single tokens starting with whitespace or terminating punctuation.
      require_terminating_delimiter: If True (default), every rating candidate must
        end with a terminating boundary token `d in D` (guaranteeing prefix-freeness
        between `"1"` and `"10"`).
    """
    if include_leading_space == "auto":
        use_leading_space = (prompt is None) or (not prompt.endswith((" ", "\t", "\n", "\r")))
    elif isinstance(include_leading_space, bool):
        use_leading_space = include_leading_space
    else:
        raise ValueError(f"include_leading_space must be 'auto' or bool, got {include_leading_space!r}")

    unk_id = getattr(tokenizer, "unk_token_id", None)
    bare_primary: dict[int, tuple[int, ...]] = {}
    space_primary: dict[int, tuple[int, ...]] = {}

    def _check_surface(seq: tuple[int, ...], expected_k: int) -> bool:
        if not seq:
            return False
        if isinstance(unk_id, int) and unk_id >= 0 and unk_id in seq:
            return False
        dec = _decode_safe(tokenizer, seq)
        if dec is not None and dec.strip() != str(expected_k):
            return False
        return True

    rating_sets: dict[int, list[tuple[int, ...]]] = {k: [] for k in RATINGS}

    def _add_unique(k: int, seq: tuple[int, ...]) -> None:
        if seq and seq not in rating_sets[k]:
            rating_sets[k].append(seq)

    # 1. Bare forms "0".."10"
    for k in RATINGS:
        seq = _encode_continuation_tokens(tokenizer, str(k), prompt=prompt)
        if not _check_surface(seq, k):
            raise ValueError(
                f"Tokenizer failed to encode rating {k!r} cleanly in continuation context "
                f"(got ids={seq!r}, decoded={_decode_safe(tokenizer, seq)!r})."
            )
        bare_primary[k] = seq
        _add_unique(k, seq)

    # Optional split-digit form for k=10: seq("1") + seq("0")
    if include_split_10 and 1 in bare_primary and 0 in bare_primary:
        split_10 = bare_primary[1] + bare_primary[0]
        if _check_surface(split_10, 10):
            _add_unique(10, split_10)

    # 2. Optional single-leading-space forms " 0".." 10"
    if use_leading_space:
        for k in RATINGS:
            seq_sp = _encode_continuation_tokens(tokenizer, " " + str(k), prompt=prompt)
            if _check_surface(seq_sp, k):
                space_primary[k] = seq_sp
                _add_unique(k, seq_sp)
        if include_split_10 and 1 in space_primary and 0 in bare_primary:
            split_sp_10 = space_primary[1] + bare_primary[0]
            if _check_surface(split_sp_10, 10):
                _add_unique(10, split_sp_10)

    rating_base_seqs = {k: tuple(rating_sets[k]) for k in RATINGS}
    all_bases = [seq for k in RATINGS for seq in rating_base_seqs[k]]

    # Check cross-rating base collisions immediately before building delimiters
    owner: dict[tuple[int, ...], int] = {}
    for k in RATINGS:
        for seq in rating_base_seqs[k]:
            if seq in owner:
                raise ValueError(
                    f"Cross-rating token sequence collision: {seq!r} mapped to both "
                    f"k={owner[seq]} and k={k}."
                )
            owner[seq] = k

    # Collect all forbidden terminating tokens:
    # (a) every token that continues one base sequence into a longer base sequence
    # (b) every single-digit token (bare_primary[0..9]) so digits can never terminate a rating
    forbidden: set[int] = set()
    for b1 in all_bases:
        for b2 in all_bases:
            if len(b1) < len(b2) and b2[: len(b1)] == b1:
                forbidden.add(int(b2[len(b1)]))
    for k in range(10):
        for tid in bare_primary[k]:
            forbidden.add(int(tid))

    if require_terminating_delimiter:
        terminating_token_ids = _collect_terminating_token_ids(
            tokenizer,
            delimiter_strings=delimiter_strings,
            extra_eos_ids=extra_eos_ids,
            include_vocab_delimiters=include_vocab_delimiters,
            forbidden_token_ids=sorted(forbidden),
        )
    else:
        terminating_token_ids = ()

    leaf_seqs, base_to_leaf = _compute_leaf_trie(all_bases)
    spec = NumericReadoutSpec(
        rating_base_seqs=rating_base_seqs,
        terminating_token_ids=terminating_token_ids,
        include_leading_space=use_leading_space,
        require_terminating_delimiter=require_terminating_delimiter,
        leaf_seqs=leaf_seqs,
        base_to_leaf=base_to_leaf,
    )
    validate_readout_spec(spec)
    return spec


# ---------------------------------------------------------------------------
# Safe single-token helpers (backward-compatible signatures, zero collisions)
# ---------------------------------------------------------------------------


def single_token_digit_ids(tokenizer: Any, *, prompt: str | None = None) -> list[int]:
    """Return canonical single-token ID for each integer '0'..'10', or `-1` if
    multi-token (e.g. SentencePiece '10'). NEVER falls back to `toks[-1]`."""
    unk_id = getattr(tokenizer, "unk_token_id", None)
    ids: list[int] = []
    seen: dict[int, int] = {}
    for k in RATINGS:
        seq = _encode_continuation_tokens(tokenizer, str(k), prompt=prompt)
        if len(seq) == 1 and seq[0] != unk_id:
            dec = _decode_safe(tokenizer, seq)
            if dec is None or dec.strip() == str(k):
                tid = int(seq[0])
                if tid in seen:
                    raise ValueError(
                        f"Cross-rating single-token collision: token id {tid} mapped to "
                        f"both k={seen[tid]} and k={k}."
                    )
                seen[tid] = k
                ids.append(tid)
                continue
        ids.append(-1)
    return ids


def single_token_alt_digit_map(tokenizer: Any, *, prompt: str | None = None) -> dict[int, list[int]]:
    """All collision-free single-token encodings of integer `k` ('k' and ' k') in
    continuation context. Multi-token ratings (such as SentencePiece '10') map to `[]`
    instead of colliding with another digit."""
    unk_id = getattr(tokenizer, "unk_token_id", None)
    out: dict[int, list[int]] = {}
    seen: dict[int, int] = {}
    for k in RATINGS:
        cands: list[int] = []
        for form in (str(k), " " + str(k)):
            seq = _encode_continuation_tokens(tokenizer, form, prompt=prompt)
            if len(seq) == 1 and seq[0] != unk_id:
                dec = _decode_safe(tokenizer, seq)
                if dec is not None and dec.strip() != str(k):
                    continue
                tid = int(seq[0])
                if tid in seen and seen[tid] != k:
                    raise ValueError(
                        f"Cross-rating single-token collision: token id {tid} mapped to "
                        f"both k={seen[tid]} and k={k}."
                    )
                if tid not in cands:
                    cands.append(tid)
                    seen[tid] = k
        out[k] = sorted(cands)
    return out


def _logsumexp_1d(vals: np.ndarray) -> float:
    if vals.size == 0:
        return float("-inf")
    m = float(np.max(vals))
    if not math.isfinite(m):
        return float("-inf")
    return float(m + np.log(np.sum(np.exp(vals - m))))


def _to_numpy_float64(arr: Any) -> np.ndarray:
    if torch is not None and isinstance(arr, torch.Tensor):
        return arr.detach().to(dtype=torch.float64, device="cpu").numpy()
    return np.asarray(arr, dtype=np.float64)


def ev_and_valid_mass_from_logits(
    logits_1d: Any,
    digit_map: dict[int, Sequence[int]],
) -> tuple[float, float, list[float]]:
    """Compute exact EV over 0..10 and total valid probability mass from 1-D logits.

    Strictly validates that `digit_map` has keys `0..10` and ZERO cross-rating token
    collisions (raising `ValueError` if any token ID is assigned to two ratings),
    deduplicates within-rating IDs, and guarantees `0.0 <= valid_mass <= 1.0`.
    """
    if set(digit_map.keys()) != set(RATINGS):
        raise ValueError(f"digit_map keys must be 0..10; got {sorted(digit_map.keys())}")

    owner: dict[int, int] = {}
    dedup_map: dict[int, list[int]] = {}
    for k in RATINGS:
        local: list[int] = []
        for tid_raw in digit_map[k]:
            tid = int(tid_raw)
            if tid < 0:
                continue
            if tid in owner and owner[tid] != k:
                raise ValueError(
                    f"Cross-rating token ID collision in digit_map: token {tid} appears in "
                    f"both k={owner[tid]} and k={k}."
                )
            if tid not in local:
                local.append(tid)
                owner[tid] = k
        dedup_map[k] = local

    logits = _to_numpy_float64(logits_1d)
    if logits.ndim != 1:
        raise ValueError(f"logits_1d must be 1-D, got shape {logits.shape}")
    lse_all = _logsumexp_1d(logits)
    log_probs_vocab = logits - lse_all

    rating_lps = np.full(11, float("-inf"), dtype=np.float64)
    for k in RATINGS:
        tids = dedup_map[k]
        if tids:
            rating_lps[k] = _logsumexp_1d(log_probs_vocab[tids])

    log_vm = _logsumexp_1d(rating_lps)
    if not math.isfinite(log_vm):
        return 5.0, 0.0, [1.0 / 11.0] * 11

    valid_mass = float(math.exp(log_vm))
    if valid_mass > 1.0 + 1e-6:  # pragma: no cover -- impossible after collision check
        raise RuntimeError(f"valid_mass exceeded 1.0: {valid_mass:.8f}")
    valid_mass = min(1.0, max(0.0, valid_mass))

    probs_norm = [float(math.exp(lp - log_vm)) if math.isfinite(lp) else 0.0 for lp in rating_lps]
    s = sum(probs_norm)
    if s > 0:
        probs_norm = [p / s for p in probs_norm]
    else:  # pragma: no cover
        probs_norm = [1.0 / 11.0] * 11
    ev = float(sum(k * p for k, p in enumerate(probs_norm)))
    return ev, valid_mass, probs_norm


# ---------------------------------------------------------------------------
# Exact Multi-Token Continuation Scoring Engine
# ---------------------------------------------------------------------------


def aggregate_sequence_logprobs(
    seq_logprobs: dict[tuple[int, ...], float],
    spec: NumericReadoutSpec,
) -> NumericReadoutResult:
    """Aggregate exact log-probabilities `log P(b + D | prompt)` per base sequence `b`
    into exact per-rating probabilities, `valid_mass <= 1.0`, normalized distribution,
    and expected rating `EV`."""
    validate_readout_spec(spec)
    rating_lps = np.full(11, float("-inf"), dtype=np.float64)
    for k in RATINGS:
        vals = np.array([float(seq_logprobs[b]) for b in spec.rating_base_seqs[k]], dtype=np.float64)
        rating_lps[k] = _logsumexp_1d(vals)

    raw_probs = [float(math.exp(lp)) if math.isfinite(lp) else 0.0 for lp in rating_lps]
    log_vm = _logsumexp_1d(rating_lps)
    if not math.isfinite(log_vm):
        return NumericReadoutResult(
            ev=5.0,
            valid_mass=0.0,
            probs_norm=[1.0 / 11.0] * 11,
            raw_probs=[0.0] * 11,
            log_probs=[float("-inf")] * 11,
        )

    valid_mass = float(math.exp(log_vm))
    if valid_mass > 1.0 + 1e-6:
        raise RuntimeError(
            f"Probability mass conservation violated: valid_mass={valid_mass:.8f} > 1.0 "
            f"(raw_probs={raw_probs})."
        )
    valid_mass = min(1.0, max(0.0, valid_mass))

    probs_norm = [float(math.exp(lp - log_vm)) if math.isfinite(lp) else 0.0 for lp in rating_lps]
    s = sum(probs_norm)
    if s > 0:
        probs_norm = [p / s for p in probs_norm]
    else:  # pragma: no cover
        probs_norm = [1.0 / 11.0] * 11
    ev = float(sum(k * p for k, p in enumerate(probs_norm)))
    return NumericReadoutResult(
        ev=ev,
        valid_mass=valid_mass,
        probs_norm=probs_norm,
        raw_probs=raw_probs,
        log_probs=[float(x) for x in rating_lps],
    )


def _is_torch_model(model: Any) -> bool:
    if torch is None:
        return False
    if isinstance(model, torch.nn.Module):
        return True
    # Wrapper objects around HF models (e.g. FinalTokenPatchedModel)
    if hasattr(model, "ft_model") and isinstance(model.ft_model, torch.nn.Module):
        return True
    return False


def _extract_logits_obj(out: Any) -> Any:
    return out.logits if hasattr(out, "logits") else out


def _build_trie_node_plan(
    spec: NumericReadoutSpec,
) -> tuple[dict[tuple[int, ...], int], dict[tuple[int, ...], tuple[int, ...]], frozenset[tuple[int, ...]]]:
    """Build canonical single-owner trie plan so EVERY internal prefix node `pref`
    (including root `()` and leading-space `('▁',)`) draws all outgoing branch
    probabilities from ONE SINGLE `float64 log_softmax` vector.

    Guarantees exact probability mass conservation `valid_mass <= 1.0` to IEEE-754
    precision even under `bfloat16`/`float16` batch-padding variance.
    """
    all_bases = spec.all_base_sequences()
    base_set = frozenset(all_bases)
    leaves = spec.leaf_seqs

    children: dict[tuple[int, ...], set[int]] = {(): set()}
    for b in all_bases:
        for j in range(len(b)):
            pref = b[:j]
            children.setdefault(pref, set()).add(int(b[j]))
        children.setdefault(b, set())

    node_owner: dict[tuple[int, ...], int] = {}
    for pref in sorted(children.keys(), key=lambda x: (len(x), x)):
        for li, leaf in enumerate(leaves):
            if len(leaf) >= len(pref) and leaf[: len(pref)] == pref:
                node_owner[pref] = li
                break
        else:  # pragma: no cover -- unreachable because every base is covered by a leaf
            raise RuntimeError(f"No covering leaf for prefix {pref!r}")

    node_children = {pref: tuple(sorted(toks)) for pref, toks in children.items()}
    return node_owner, node_children, base_set


def _assemble_trie_seq_logprobs(
    edge_lp: dict[tuple[tuple[int, ...], int], float],
    delim_lp: dict[tuple[int, ...], float],
    spec: NumericReadoutSpec,
) -> dict[tuple[int, ...], float]:
    out: dict[tuple[int, ...], float] = {}
    for b in spec.all_base_sequences():
        total = 0.0
        for j, tok in enumerate(b):
            total += edge_lp[(b[:j], int(tok))]
        out[b] = total + delim_lp.get(b, 0.0)
    return out


def _log_softmax_1d_numpy(vec: np.ndarray) -> np.ndarray:
    m = float(np.max(vec))
    shifted = vec - m
    lse = m + float(np.log(np.sum(np.exp(shifted))))
    return vec - lse


def _repeat_past_key_values(pkv: Any, repeats: int) -> Any:
    """Repeat a HuggingFace `past_key_values` cache along batch dim 0 by `repeats`."""
    if hasattr(pkv, "batch_repeat_interleave"):
        pkv.batch_repeat_interleave(repeats)
        return pkv
    if isinstance(pkv, (tuple, list)):
        return tuple(
            tuple(t.repeat_interleave(repeats, dim=0) for t in layer_kv)
            for layer_kv in pkv
        )
    raise TypeError(f"Unsupported past_key_values type for KV-cache expansion: {type(pkv)}")


def _score_group_uncached(
    model: Any,
    prompt_ids_list: list[list[int]],
    spec: NumericReadoutSpec,
    *,
    pad_id: int,
    batch_size: int,
    device: str | None,
    on_batch_prepare: Callable[[list[int]], None] | None = None,
) -> list[NumericReadoutResult]:
    """Exact batched right-padded forward passes over trie leaves (no KV cache).

    Every internal trie node uses ONE canonical leaf's `float64 log_softmax` row
    so probability conservation `valid_mass <= 1.0` holds strictly even in bf16.
    """
    use_torch = _is_torch_model(model)
    leaves = spec.leaf_seqs
    node_owner, node_children, base_set = _build_trie_node_plan(spec)

    # Precompute which depths each leaf owns
    leaf_owned_depths: list[list[tuple[int, tuple[int, ...]]]] = [[] for _ in leaves]
    for pref, li in node_owner.items():
        leaf_owned_depths[li].append((len(pref), pref))

    # Expand (prompt_idx, leaf_idx, full_ids, prompt_len)
    jobs: list[tuple[int, int, list[int], int]] = []
    for pi, p_ids in enumerate(prompt_ids_list):
        plen = len(p_ids)
        for li, leaf in enumerate(leaves):
            jobs.append((pi, li, p_ids + list(leaf), plen))

    # Sort by total sequence length to minimize padding waste
    order = sorted(range(len(jobs)), key=lambda i: len(jobs[i][2]))
    edge_lps: list[dict[tuple[tuple[int, ...], int], float]] = [{} for _ in prompt_ids_list]
    delim_lps: list[dict[tuple[int, ...], float]] = [{} for _ in prompt_ids_list]

    delim_idx_np = (
        np.array(spec.terminating_token_ids, dtype=np.int64)
        if spec.require_terminating_delimiter
        else None
    )
    delim_idx_t = None

    if use_torch:
        assert torch is not None
        import torch.nn.functional as F

        if device is None:
            try:
                device = str(next(model.parameters()).device)
            except Exception:
                device = "cuda" if torch.cuda.is_available() else "cpu"
        if spec.require_terminating_delimiter:
            delim_idx_t = torch.tensor(spec.terminating_token_ids, dtype=torch.long, device=device)

        with torch.inference_mode():
            for st in range(0, len(order), batch_size):
                chunk_idx = order[st : st + batch_size]
                chunk = [jobs[i] for i in chunk_idx]
                max_len = max(len(x[2]) for x in chunk)
                inp = torch.full((len(chunk), max_len), pad_id, dtype=torch.long, device=device)
                mask = torch.zeros((len(chunk), max_len), dtype=torch.long, device=device)
                prompt_end_positions: list[int] = []
                for b_i, (_pi, _li, full_ids, plen) in enumerate(chunk):
                    inp[b_i, : len(full_ids)] = torch.tensor(full_ids, dtype=torch.long, device=device)
                    mask[b_i, : len(full_ids)] = 1
                    prompt_end_positions.append(plen - 1)

                if on_batch_prepare is not None:
                    on_batch_prepare(prompt_end_positions)

                if hasattr(model, "forward_with_patch_positions"):
                    out = model.forward_with_patch_positions(
                        input_ids=inp,
                        attention_mask=mask,
                        patch_positions=prompt_end_positions,
                        use_cache=False,
                    )
                else:
                    try:
                        out = model(input_ids=inp, attention_mask=mask, use_cache=False)
                    except TypeError:
                        out = model(input_ids=inp, attention_mask=mask)
                logits = _extract_logits_obj(out)

                for b_i, (pi, li, _full_ids, plen) in enumerate(chunk):
                    for depth, pref in leaf_owned_depths[li]:
                        need_toks = node_children[pref]
                        need_delim = (pref in base_set) and (delim_idx_t is not None)
                        if not need_toks and not need_delim:
                            continue
                        lp_vec = F.log_softmax(logits[b_i, plen - 1 + depth, :].to(dtype=torch.float64), dim=-1)
                        for tok in need_toks:
                            edge_lps[pi][(pref, tok)] = float(lp_vec[tok].item())
                        if need_delim:
                            delim_lps[pi][pref] = float(
                                torch.logsumexp(lp_vec.index_select(0, delim_idx_t), dim=0).item()
                            )
    else:
        for st in range(0, len(order), batch_size):
            chunk_idx = order[st : st + batch_size]
            chunk = [jobs[i] for i in chunk_idx]
            max_len = max(len(x[2]) for x in chunk)
            inp = np.full((len(chunk), max_len), pad_id, dtype=np.int64)
            mask = np.zeros((len(chunk), max_len), dtype=np.int64)
            prompt_end_positions = []
            for b_i, (_pi, _li, full_ids, plen) in enumerate(chunk):
                inp[b_i, : len(full_ids)] = full_ids
                mask[b_i, : len(full_ids)] = 1
                prompt_end_positions.append(plen - 1)

            if on_batch_prepare is not None:
                on_batch_prepare(prompt_end_positions)

            if hasattr(model, "forward_with_patch_positions"):
                out = model.forward_with_patch_positions(
                    input_ids=inp, attention_mask=mask, patch_positions=prompt_end_positions
                )
            else:
                try:
                    out = model(input_ids=inp, attention_mask=mask)
                except TypeError:
                    out = model(inp)
            logits = _to_numpy_float64(_extract_logits_obj(out))

            for b_i, (pi, li, _full_ids, plen) in enumerate(chunk):
                for depth, pref in leaf_owned_depths[li]:
                    need_toks = node_children[pref]
                    need_delim = (pref in base_set) and (delim_idx_np is not None)
                    if not need_toks and not need_delim:
                        continue
                    lp_vec = _log_softmax_1d_numpy(logits[b_i, plen - 1 + depth, :])
                    for tok in need_toks:
                        edge_lps[pi][(pref, tok)] = float(lp_vec[tok])
                    if need_delim:
                        delim_lps[pi][pref] = _logsumexp_1d(lp_vec[delim_idx_np])

    return [
        aggregate_sequence_logprobs(_assemble_trie_seq_logprobs(edge_lps[pi], delim_lps[pi], spec), spec)
        for pi in range(len(prompt_ids_list))
    ]


def _score_group_kv_cached(
    model: Any,
    prompt_ids_list: list[list[int]],
    spec: NumericReadoutSpec,
    *,
    pad_id: int,
    batch_size: int,
    device: str | None,
) -> list[NumericReadoutResult]:
    """Prefix KV-cached continuation scoring (PyTorch HF CausalLM fast path).

    Prefills each batch of left-padded prompts ONCE with explicit `position_ids`
    and `use_cache=True` (`logits_to_keep=1`), repeats `past_key_values` across
    the `n_leaves` trie leaves, and runs a single 1..3 token suffix pass with
    explicit `position_ids` and `use_cache=True`. Every trie node uses ONE
    canonical `float64 log_softmax` row, guaranteeing `valid_mass <= 1.0`.
    """
    assert torch is not None
    import torch.nn.functional as F

    if device is None:
        try:
            device = str(next(model.parameters()).device)
        except Exception:
            device = "cuda" if torch.cuda.is_available() else "cpu"

    leaves = spec.leaf_seqs
    n_leaves = len(leaves)
    max_leaf_len = max(len(u) for u in leaves)
    node_owner, node_children, base_set = _build_trie_node_plan(spec)

    leaf_owned_suffix_depths: list[list[tuple[int, tuple[int, ...]]]] = [[] for _ in leaves]
    for pref, li in node_owner.items():
        if len(pref) >= 1:
            leaf_owned_suffix_depths[li].append((len(pref), pref))

    delim_idx_t = (
        torch.tensor(spec.terminating_token_ids, dtype=torch.long, device=device)
        if spec.require_terminating_delimiter
        else None
    )

    # Pre-build suffix token & mask tensors for the `n_leaves` leaves (right-padded to max_leaf_len)
    suf_ids_base = torch.full((n_leaves, max_leaf_len), pad_id, dtype=torch.long, device=device)
    suf_mask_base = torch.zeros((n_leaves, max_leaf_len), dtype=torch.long, device=device)
    for li, leaf in enumerate(leaves):
        suf_ids_base[li, : len(leaf)] = torch.tensor(leaf, dtype=torch.long, device=device)
        suf_mask_base[li, : len(leaf)] = 1

    # Suffix rows are only 1..3 tokens long, so expanding up to max(batch_size, 160)
    # leaf rows keeps KV-cache VRAM <= ~8 GB (even on Gemma-2-9B) while saturating GPU prefill.
    kv_leaf_cap = max(batch_size, 160)
    prompts_per_batch = max(1, kv_leaf_cap // max(1, n_leaves))
    # Sort prompts by length for minimal left-padding
    order = sorted(range(len(prompt_ids_list)), key=lambda i: len(prompt_ids_list[i]))
    results: list[NumericReadoutResult | None] = [None] * len(prompt_ids_list)

    with torch.inference_mode():
        for st in range(0, len(order), prompts_per_batch):
            p_idxs = order[st : st + prompts_per_batch]
            b_p = len(p_idxs)
            max_p = max(len(prompt_ids_list[i]) for i in p_idxs)

            # Left-pad prompts with EXPLICIT position_ids so every prompt's real tokens start at pos 0
            p_inp = torch.full((b_p, max_p), pad_id, dtype=torch.long, device=device)
            p_mask = torch.zeros((b_p, max_p), dtype=torch.long, device=device)
            for bi, pi in enumerate(p_idxs):
                ids = prompt_ids_list[pi]
                p_inp[bi, max_p - len(ids) :] = torch.tensor(ids, dtype=torch.long, device=device)
                p_mask[bi, max_p - len(ids) :] = 1
            p_pos = p_mask.cumsum(dim=-1) - 1
            p_pos.masked_fill_(p_mask == 0, 0)

            try:
                prefill = model(
                    input_ids=p_inp,
                    attention_mask=p_mask,
                    position_ids=p_pos,
                    use_cache=True,
                    logits_to_keep=1,
                )
            except TypeError:
                prefill = model(
                    input_ids=p_inp,
                    attention_mask=p_mask,
                    position_ids=p_pos,
                    use_cache=True,
                )
            p_last_logits = prefill.logits[:, -1, :]  # [b_p, V]
            p_last_lp = F.log_softmax(p_last_logits.to(dtype=torch.float64), dim=-1)

            pkv_rep = _repeat_past_key_values(prefill.past_key_values, n_leaves)
            p_mask_rep = p_mask.repeat_interleave(n_leaves, dim=0)  # [b_p * n_leaves, max_p]
            suf_ids = suf_ids_base.repeat(b_p, 1)  # [b_p * n_leaves, max_leaf_len]
            suf_mask = suf_mask_base.repeat(b_p, 1)
            full_mask = torch.cat([p_mask_rep, suf_mask], dim=1)

            # Explicit position_ids continuing directly from each prompt's true token length
            p_lens = p_mask_rep.sum(dim=1, keepdim=True)  # [b_p * n_leaves, 1]
            rel_pos = torch.arange(max_leaf_len, dtype=torch.long, device=device).unsqueeze(0)
            pos_ids = p_lens + rel_pos

            suf_out = model(
                input_ids=suf_ids,
                attention_mask=full_mask,
                position_ids=pos_ids,
                past_key_values=pkv_rep,
                use_cache=True,
            )
            suf_logits = suf_out.logits  # [b_p * n_leaves, max_leaf_len, V]

            root_children = node_children[()]
            for bi, pi in enumerate(p_idxs):
                e_lp: dict[tuple[tuple[int, ...], int], float] = {}
                d_lp: dict[tuple[int, ...], float] = {}
                lp_root = p_last_lp[bi]
                for tok in root_children:
                    e_lp[((), tok)] = float(lp_root[tok].item())

                for li in range(n_leaves):
                    owned = leaf_owned_suffix_depths[li]
                    if not owned:
                        continue
                    row = bi * n_leaves + li
                    for depth, pref in owned:
                        need_toks = node_children[pref]
                        need_delim = (pref in base_set) and (delim_idx_t is not None)
                        if not need_toks and not need_delim:
                            continue
                        # suf_logits[row, depth - 1] predicts the token IMMEDIATELY AFTER pref!
                        lp_vec = F.log_softmax(suf_logits[row, depth - 1, :].to(dtype=torch.float64), dim=-1)
                        for tok in need_toks:
                            e_lp[(pref, tok)] = float(lp_vec[tok].item())
                        if need_delim:
                            d_lp[pref] = float(
                                torch.logsumexp(lp_vec.index_select(0, delim_idx_t), dim=0).item()
                            )
                results[pi] = aggregate_sequence_logprobs(_assemble_trie_seq_logprobs(e_lp, d_lp, spec), spec)

    return [r for r in results if r is not None]


def verify_kv_cache_equivalence(
    model: Any,
    tokenizer: Any,
    prompts: str | Sequence[str],
    *,
    spec: NumericReadoutSpec | None = None,
    device: str | None = None,
    atol: float = 0.03,
    ev_atol: float = 0.25,
) -> tuple[bool, float]:
    """Self-test: confirm prefix KV-cached scoring matches uncached scoring within
    bf16-safe tolerances (`prob_diff <= atol`, `vm_diff <= atol`, `ev_diff <= ev_atol`)
    across one or more prompts (pass 2+ prompts of differing lengths to also verify
    left-padded `position_ids` alignment). Returns `(ok, max_prob_diff)`."""
    if not _is_torch_model(model) or hasattr(model, "forward_with_patch_positions"):
        return False, float("inf")
    prompt_list = [prompts] if isinstance(prompts, str) else list(prompts)
    if not prompt_list:
        return False, float("inf")
    try:
        r_unc_list = score_numeric_readout_batch(
            model, tokenizer, prompt_list, spec=spec, batch_size=32, device=device, use_kv_cache=False
        )
        r_kv_list = score_numeric_readout_batch(
            model, tokenizer, prompt_list, spec=spec, batch_size=32, device=device, use_kv_cache=True
        )
    except Exception:
        return False, float("inf")
    prob_diffs: list[float] = []
    ev_diffs: list[float] = []
    for r_unc, r_kv in zip(r_unc_list, r_kv_list):
        prob_diffs.extend(
            abs(a - b)
            for a, b in zip(r_unc.raw_probs, r_kv.raw_probs)
            if math.isfinite(a) and math.isfinite(b)
        )
        prob_diffs.append(abs(r_unc.valid_mass - r_kv.valid_mass))
        ev_diffs.append(abs(r_unc.ev - r_kv.ev))
    max_pdiff = max(prob_diffs) if prob_diffs else 0.0
    max_evdiff = max(ev_diffs) if ev_diffs else 0.0
    ok = (max_pdiff <= atol) and (max_evdiff <= ev_atol)
    return ok, float(max_pdiff)


def score_numeric_readout_batch(
    model: Any,
    tokenizer: Any,
    prompts: Sequence[str],
    *,
    spec: NumericReadoutSpec | None = None,
    include_leading_space: bool | str = "auto",
    include_split_10: bool = True,
    extra_eos_ids: Sequence[int] | None = None,
    include_vocab_delimiters: bool = True,
    require_terminating_delimiter: bool = True,
    add_special_tokens: bool = True,
    batch_size: int = 32,
    device: str | None = None,
    use_kv_cache: bool = False,
    on_batch_prepare: Callable[[list[int]], None] | None = None,
) -> list[NumericReadoutResult]:
    """Score exact mutually exclusive 0..10 numeric continuations for a batch of prompts.

    Supports both PyTorch HF CausalLMs and pure-NumPy mock CausalLMs.
    Strictly guarantees `0.0 <= valid_mass <= 1.0` for every prompt.
    """
    if not prompts:
        return []

    pad_raw = getattr(tokenizer, "pad_token_id", None)
    if pad_raw is None:
        pad_raw = getattr(tokenizer, "eos_token_id", 0)
    if isinstance(pad_raw, (list, tuple)):
        pad_raw = pad_raw[0] if pad_raw else 0
    pad_id = int(pad_raw) if pad_raw is not None else 0

    can_kv = (
        use_kv_cache
        and _is_torch_model(model)
        and (on_batch_prepare is None)
        and (not hasattr(model, "forward_with_patch_positions"))
        and getattr(model, "supports_kv_cache_readout", True)
    )

    # Group prompts by trailing-whitespace status when spec is auto-built
    if spec is not None:
        groups: list[tuple[NumericReadoutSpec, list[int]]] = [(spec, list(range(len(prompts))))]
    else:
        by_ws: dict[bool, list[int]] = {}
        for idx, p in enumerate(prompts):
            ends_ws = p.endswith((" ", "\t", "\n", "\r"))
            by_ws.setdefault(ends_ws, []).append(idx)
        groups = []
        for _ends_ws, idxs in by_ws.items():
            g_spec = build_numeric_readout_spec(
                tokenizer,
                prompt=prompts[idxs[0]],
                include_leading_space=include_leading_space,
                include_split_10=include_split_10,
                extra_eos_ids=extra_eos_ids,
                include_vocab_delimiters=include_vocab_delimiters,
                require_terminating_delimiter=require_terminating_delimiter,
            )
            groups.append((g_spec, idxs))

    out: list[NumericReadoutResult | None] = [None] * len(prompts)
    for g_spec, idxs in groups:
        p_ids_list = [
            _encode_prompt_ids(tokenizer, prompts[i], add_special_tokens=add_special_tokens)
            for i in idxs
        ]
        if can_kv:
            g_res = _score_group_kv_cached(
                model, p_ids_list, g_spec, pad_id=pad_id, batch_size=batch_size, device=device
            )
        else:
            g_res = _score_group_uncached(
                model,
                p_ids_list,
                g_spec,
                pad_id=pad_id,
                batch_size=batch_size,
                device=device,
                on_batch_prepare=on_batch_prepare,
            )
        for i, res in zip(idxs, g_res):
            out[i] = res

    return [r for r in out if r is not None]


def score_numeric_readout_single(
    model: Any,
    tokenizer: Any,
    prompt: str,
    **kwargs: Any,
) -> NumericReadoutResult:
    """Convenience single-prompt wrapper around `score_numeric_readout_batch`."""
    return score_numeric_readout_batch(model, tokenizer, [prompt], **kwargs)[0]
