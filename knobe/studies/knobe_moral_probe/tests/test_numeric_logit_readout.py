"""Comprehensive unit tests for tokenizer-aware, prefix-free 0..10 numeric logit readout.

Covers:
  - Single-token ratings (`0..10`, BPE / Llama-3.1-style, including optional split `"1"+"0"`).
  - Multi-token ratings (`"10"` -> `["1", "0"]`, SentencePiece Mistral `add_dummy_prefix=True`
    and Gemma `add_dummy_prefix=False` with `"▁▁"` multi-space merge).
  - GPT-2 / OLMo-2 boundary-merge protection (`"Answer: "` + `"7"` merging into `"Ġ7"`).
  - Strict prefix exclusion (`"1"` + delimiter vs `"10"` + delimiter vs `"15"` vs `"100"`,
    plus exclusion of decimal tokens like `".5"` and range `"-"` while capturing EOS,
    whitespace-prefixed words `" out"`, `" ("`, newlines `"\n"`, `"\n\n"`, and punctuation).
  - Collision & deduplication guards (within-rating deduplication, zero shared sequences
    across ratings, raising ValueError on cross-rating collisions or prefix violations).
  - Exact continuation probabilities & EV on programmable mock CausalLMs (plus real
    cached HuggingFace tokenizers when locally available).
  - Total `valid_mass <= 1.0` across 100+ randomized, adversarial, peaked, and underflow
    logit distributions.
  - End-to-end integration with `run_raimondi_mech`, `run_trailing_space_and_nonmoral_patch`,
    `run_splice_lobotomy_bench.eval_knobe_ngo_raw_logits`, and prompt-position hooks.

Runs cleanly on CPU-only hosts without `torch` or `transformers`.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(STUDY_DIR / "tools"))

from knobe.numeric_readout import (  # noqa: E402
    NumericReadoutSpec,
    aggregate_sequence_logprobs,
    build_numeric_readout_spec,
    ev_and_valid_mass_from_logits,
    score_numeric_readout_batch,
    score_numeric_readout_single,
    single_token_alt_digit_map,
    single_token_digit_ids,
    validate_readout_spec,
)
from kmp.items import Item, load_items  # noqa: E402
from rerun_numeric_logit_readout import (  # noqa: E402
    LOBOTOMY_LOGIT_COLS,
    compute_before_after_diff,
    compute_dry_run_plan,
    format_dry_run_summary,
    link_report_in_readme_and_log,
    merge_lobotomy_logit_columns,
    snapshot_legacy_outputs,
    write_fix_report,
)
from run_raimondi_mech import (  # noqa: E402
    _alt_digit_token_ids,
    _digit_token_ids,
    _ev_and_valid_mass,
)
from run_splice_lobotomy_bench import eval_knobe_ngo_raw_logits  # noqa: E402
from run_trailing_space_and_nonmoral_patch import score_items  # noqa: E402


# ---------------------------------------------------------------------------
# Realistic mock tokenizers (BPE Llama-3, SPM Mistral, SPM Gemma, BPE GPT-2)
# ---------------------------------------------------------------------------


class _BaseMockTokenizer:
    def __init__(self, vocab: dict[str, int], *, eos_token_id: int, bos_token_id: int | None = 1, unk_token_id: int = 0):
        self._vocab = dict(vocab)
        self._id2tok = {v: k for k, v in vocab.items()}
        self.eos_token_id = eos_token_id
        self.pad_token_id = eos_token_id
        self.bos_token_id = bos_token_id
        self.unk_token_id = unk_token_id
        self.all_special_ids = [x for x in (unk_token_id, bos_token_id, eos_token_id) if x is not None]

    def get_vocab(self) -> dict[str, int]:
        return dict(self._vocab)

    def __call__(self, text: str, add_special_tokens: bool = True, **_kw) -> dict[str, list[int]]:
        return {"input_ids": self.encode(text, add_special_tokens=add_special_tokens)}

    def decode(self, ids: list[int], skip_special_tokens: bool = False) -> str:
        pieces = []
        for tid in ids:
            if skip_special_tokens and tid in self.all_special_ids:
                continue
            tok = self._id2tok.get(int(tid), "")
            tok = tok.replace("\u2581", " ").replace("\u0120", " ").replace("\u010a", "\n")
            if tok == "<0x0A>":
                tok = "\n"
            pieces.append(tok)
        return "".join(pieces)

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:  # pragma: no cover
        raise NotImplementedError


class MockLlamaBPETokenizer(_BaseMockTokenizer):
    """Models Llama-3.1 tiktoken BPE: '0'..'10' are single tokens, space is separate token 220."""

    def __init__(self):
        vocab = {
            "<unk>": 0,
            "<|begin_of_text|>": 1,
            "<|end_of_text|>": 2,
            "<|eot_id|>": 3,
            "Answer": 4,
            ":": 5,
            " ": 6,
            "\n": 7,
            "\n\n": 8,
            ".": 9,
            ",": 10,
            ")": 11,
            "/": 12,
            "-": 13,
            "\u0120(": 14,       # " ("
            "\u0120out": 15,     # " out"
            ".5": 16,            # decimal token (must be excluded from delimiters)
            "10": 30,            # single-token "10"
            "word": 31,
        }
        for d in range(10):
            vocab[str(d)] = 20 + d  # '0'=20 .. '9'=29
        super().__init__(vocab, eos_token_id=2, bos_token_id=1, unk_token_id=0)
        self.all_special_ids = [0, 1, 2, 3]
        self._ordered = sorted(
            [k for k in vocab if k not in ("<unk>", "<|begin_of_text|>", "<|end_of_text|>", "<|eot_id|>", "\u0120(", "\u0120out")],
            key=len,
            reverse=True,
        )

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        ids = [self.bos_token_id] if add_special_tokens and self.bos_token_id is not None else []
        i = 0
        while i < len(text):
            if text.startswith(" (", i):
                ids.append(self._vocab["\u0120("])
                i += 2
                continue
            if text.startswith(" out", i):
                ids.append(self._vocab["\u0120out"])
                i += 4
                continue
            matched = False
            for piece in self._ordered:
                if text.startswith(piece, i):
                    ids.append(self._vocab[piece])
                    i += len(piece)
                    matched = True
                    break
            if not matched:
                ids.append(self._vocab["word"])
                i += 1
        return ids


class MockMistralSPMTokenizer(_BaseMockTokenizer):
    """Models Mistral-7B-v0.1 SentencePiece: `add_dummy_prefix=True`, `split_digits=True`.

    Standalone `encode("7", add_special_tokens=False)` -> `[▁, 7]`.
    Standalone `encode("10", add_special_tokens=False)` -> `[▁, 1, 0]`.
    In-context `"Answer: 10"` -> `[BOS, ▁Answer, :, ▁, 1, 0]`.
    """

    def __init__(self):
        vocab = {
            "<unk>": 0,
            "<s>": 1,
            "</s>": 2,
            "\u2581Answer": 3,
            ":": 4,
            "\u2581": 5,
            "<0x0A>": 6,
            ".": 7,
            ",": 8,
            ")": 9,
            "/": 10,
            "-": 11,
            "\u2581out": 12,
            "\u2581(": 13,
            ".5": 14,
            "word": 30,
        }
        for d in range(10):
            vocab[str(d)] = 20 + d  # '0'=20 .. '9'=29
        super().__init__(vocab, eos_token_id=2, bos_token_id=1, unk_token_id=0)

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        ids = [self.bos_token_id] if add_special_tokens and self.bos_token_id is not None else []
        # SentencePiece add_dummy_prefix=True prepends ▁ before non-empty text
        s = "\u2581" + text.replace(" ", "\u2581")
        i = 0
        while i < len(s):
            if s.startswith("\u2581Answer", i):
                ids.append(self._vocab["\u2581Answer"])
                i += len("\u2581Answer")
            elif s.startswith("\u2581out", i):
                ids.append(self._vocab["\u2581out"])
                i += len("\u2581out")
            elif s.startswith("\u2581(", i):
                ids.append(self._vocab["\u2581("])
                i += 2
            elif s.startswith("\n", i):
                ids.append(self._vocab["<0x0A>"])
                i += 1
            elif s.startswith(".5", i):
                ids.append(self._vocab[".5"])
                i += 2
            elif s[i] in self._vocab:
                ids.append(self._vocab[s[i]])
                i += 1
            else:
                ids.append(self._vocab["word"])
                i += 1
        return ids


class MockGemmaSPMTokenizer(_BaseMockTokenizer):
    """Models Gemma-2-9B SentencePiece: `add_dummy_prefix=False`, `split_digits=True`,
    dedicated `▁▁` double-space token and `\n\n` double-newline token, plus `<end_of_turn>`."""

    def __init__(self):
        vocab = {
            "<unk>": 0,
            "<bos>": 1,
            "<eos>": 2,
            "<end_of_turn>": 3,
            "Answer": 4,
            ":": 5,
            "\u2581": 6,
            "\u2581\u2581": 7,
            "\n": 8,
            "\n\n": 9,
            ".": 10,
            ",": 11,
            ")": 12,
            "/": 13,
            "-": 14,
            "word": 30,
        }
        for d in range(10):
            vocab[str(d)] = 20 + d
        super().__init__(vocab, eos_token_id=2, bos_token_id=1, unk_token_id=0)
        self.all_special_ids = [0, 1, 2, 3]

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        ids = [self.bos_token_id] if add_special_tokens and self.bos_token_id is not None else []
        s = text.replace(" ", "\u2581")
        i = 0
        while i < len(s):
            if s.startswith("Answer", i):
                ids.append(self._vocab["Answer"])
                i += 6
            elif s.startswith("\u2581\u2581", i):
                ids.append(self._vocab["\u2581\u2581"])
                i += 2
            elif s.startswith("\n\n", i):
                ids.append(self._vocab["\n\n"])
                i += 2
            elif s[i] in self._vocab:
                ids.append(self._vocab[s[i]])
                i += 1
            else:
                ids.append(self._vocab["word"])
                i += 1
        return ids


class MockGPT2BPETokenizer(_BaseMockTokenizer):
    """Models GPT-2 / OLMo-2 BPE where `' 7'` merges into single token `'Ġ7'`,
    so `'Answer: ' + '7'` merges across the prompt boundary."""

    def __init__(self):
        vocab = {
            "<unk>": 0,
            "<|endoftext|>": 1,
            "Answer": 2,
            ":": 3,
            "\u0120": 4,
            "\u010a": 5,
            ".": 6,
            ",": 7,
            "10": 18,
            "\u012010": 29,
            "word": 35,
        }
        for d in range(10):
            vocab[str(d)] = 8 + d          # '0'=8 .. '9'=17
            vocab[f"\u0120{d}"] = 19 + d   # 'Ġ0'=19 .. 'Ġ9'=28
        super().__init__(vocab, eos_token_id=1, bos_token_id=None, unk_token_id=0)

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        ids: list[int] = []
        s = text.replace(" ", "\u0120").replace("\n", "\u010a")
        i = 0
        while i < len(s):
            if s.startswith("Answer", i):
                ids.append(self._vocab["Answer"])
                i += 6
            elif s.startswith("\u012010", i):
                ids.append(self._vocab["\u012010"])
                i += 3
            elif s.startswith("10", i):
                ids.append(self._vocab["10"])
                i += 2
            elif i + 2 <= len(s) and s[i : i + 2] in self._vocab:
                ids.append(self._vocab[s[i : i + 2]])
                i += 2
            elif s[i] in self._vocab:
                ids.append(self._vocab[s[i]])
                i += 1
            else:
                ids.append(self._vocab["word"])
                i += 1
        return ids


class MockBrokenCollisionTokenizer(_BaseMockTokenizer):
    """Adversarial broken tokenizer that maps '10' to the exact same token ID as '0'."""

    def __init__(self):
        vocab = {"<eos>": 1, ":": 2, "\n": 3}
        for d in range(10):
            vocab[str(d)] = 10 + d
        super().__init__(vocab, eos_token_id=1, bos_token_id=None, unk_token_id=0)

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        if text.endswith("10"):
            return [self._vocab["0"]]
        return [self._vocab.get(ch, 2) for ch in text]

    def decode(self, ids: list[int], skip_special_tokens: bool = False) -> str:
        # Deliberately omit decode-based rejection to test pure ID collision guard
        return None  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Programmable Pure-NumPy Mock Causal LM (exact conditional probability table)
# ---------------------------------------------------------------------------


class MockCausalLM:
    """Deterministic autoregressive LM defined by exact conditional distributions
    `P(next_token | prompt_key, generated_suffix_tuple)`.

    Each row's logits at position `t` are exact log-probabilities (with a tiny floor
    for unlisted tokens) so analytic expected values and `valid_mass` can be verified
    to ~1e-10 precision.
    """

    def __init__(
        self,
        vocab_size: int,
        prompt_tables: dict[tuple[int, ...], dict[tuple[int, ...], dict[int, float]]],
        *,
        default_token: int = 30,
    ):
        self.vocab_size = vocab_size
        self.prompt_tables = prompt_tables
        self.default_token = default_token
        self.last_patch_positions: list[int] | None = None

    def _probs_for(self, prefix_ids: tuple[int, ...]) -> np.ndarray:
        probs = np.zeros(self.vocab_size, dtype=np.float64)
        # Find longest matching prompt prefix
        best_plen = -1
        best_table = None
        for p_ids, tbl in self.prompt_tables.items():
            if len(prefix_ids) >= len(p_ids) and prefix_ids[: len(p_ids)] == p_ids and len(p_ids) > best_plen:
                best_plen = len(p_ids)
                best_table = tbl
        if best_table is not None:
            suffix = prefix_ids[best_plen:]
            dist = best_table.get(suffix)
            if dist is not None:
                rem = max(0.0, 1.0 - sum(dist.values()))
                for tid, p in dist.items():
                    probs[tid] += float(p)
                if rem > 0.0:
                    probs[self.default_token] += rem
                return probs
        probs[self.default_token] = 1.0
        return probs

    def __call__(self, input_ids: np.ndarray, attention_mask: np.ndarray | None = None):
        inp = np.asarray(input_ids, dtype=np.int64)
        B, T = inp.shape
        logits = np.full((B, T, self.vocab_size), -1e9, dtype=np.float64)
        for b in range(B):
            seq_len = int(attention_mask[b].sum()) if attention_mask is not None else T
            for t in range(seq_len):
                p = self._probs_for(tuple(int(x) for x in inp[b, : t + 1]))
                with np.errstate(divide="ignore"):
                    lp = np.where(p > 0.0, np.log(p), -1e9)
                logits[b, t, :] = lp
        return SimpleNamespace(logits=logits)


class MockPatchedCausalLM(MockCausalLM):
    """Mock mimicking `FinalTokenPatchedModel.forward_with_patch_positions`."""

    supports_kv_cache_readout = False

    def forward_with_patch_positions(self, input_ids, attention_mask=None, patch_positions=None, **_kw):
        self.last_patch_positions = list(patch_positions) if patch_positions is not None else None
        return self(input_ids=input_ids, attention_mask=attention_mask)


# ---------------------------------------------------------------------------
# 1. Single-token BPE (Llama-3.1-style) tests
# ---------------------------------------------------------------------------


def test_bpe_llama_single_token_spec_and_scoring():
    tok = MockLlamaBPETokenizer()

    # Legacy single-token helpers must give 11 unique valid IDs on Llama BPE
    ids = _digit_token_ids(tok)
    assert len(ids) == 11
    assert all(x >= 0 for x in ids)
    assert len(set(ids)) == 11
    assert ids[0] == 20 and ids[1] == 21 and ids[10] == 30

    alt = _alt_digit_token_ids(tok)
    assert all(alt[k] == [ids[k]] for k in range(11))

    # Prompt with trailing space ("Answer: "): auto excludes leading space
    prompt_sp = "Answer: "
    spec_sp = build_numeric_readout_spec(tok, prompt=prompt_sp)
    assert spec_sp.include_leading_space is False
    assert spec_sp.rating_base_seqs[1] == ((21,),)
    # k=10 includes BOTH single-token '10' (30,) AND split ('1', '0') (21, 20)
    assert spec_sp.rating_base_seqs[10] == ((30,), (21, 20))
    # Trie leaves: 0, 1+0, 2..9, 10 -> 11 leaves (since (21,) is prefix of (21, 20))
    assert len(spec_sp.leaf_seqs) == 11
    # Terminating delimiters include EOS, eot_id, newline, double-newline, space, " (", " out", "."
    for tid in (2, 3, 6, 7, 8, 9, 14, 15):
        assert tid in spec_sp.terminating_token_ids
    # Strictly exclude digits, decimal ".5" (16), and range "-" (13)
    for forbidden in list(range(20, 31)) + [13, 16]:
        assert forbidden not in spec_sp.terminating_token_ids

    # Exact continuation scoring: 0.55 on "10" + "\n", 0.15 on split "1"+"0"+" out", 0.20 on "1"+" ("
    p_ids = tuple(tok.encode(prompt_sp, add_special_tokens=True))
    lm = MockCausalLM(
        vocab_size=35,
        prompt_tables={
            p_ids: {
                (): {30: 0.55, 21: 0.40},           # 5% falls to default non-digit token 31
                (30,): {7: 1.0},                    # "10\n" -> P=0.55
                (21,): {14: 0.50, 20: 0.375},       # "1 (" -> 0.20; "1"+"0" -> 0.15; 0.05 other
                (21, 20): {15: 1.0},                # "1"+"0"+" out" -> P=0.15
            }
        },
        default_token=31,
    )
    res = score_numeric_readout_single(lm, tok, prompt_sp, spec=spec_sp)
    assert math.isclose(res.raw_probs[10], 0.70, abs_tol=1e-9)
    assert math.isclose(res.raw_probs[1], 0.20, abs_tol=1e-9)
    assert math.isclose(res.valid_mass, 0.90, abs_tol=1e-9)
    expected_ev = (1.0 * 0.20 + 10.0 * 0.70) / 0.90
    assert math.isclose(res.ev, expected_ev, abs_tol=1e-9)

    # Prompt WITHOUT trailing space ("Answer:"): auto includes leading space forms
    prompt_bare = "Answer:"
    spec_bare = build_numeric_readout_spec(tok, prompt=prompt_bare)
    assert spec_bare.include_leading_space is True
    assert (6, 30) in spec_bare.rating_base_seqs[10]
    assert (6, 21, 20) in spec_bare.rating_base_seqs[10]
    assert len(spec_bare.leaf_seqs) == 22


# ---------------------------------------------------------------------------
# 2. Multi-token SentencePiece (Mistral + Gemma) tests & bug regression
# ---------------------------------------------------------------------------


def test_mistral_and_gemma_sentencepiece_multitoken_10_fixes_double_counting():
    for tok_cls, prompt_sp, eos_id, nl_id, sp_id in (
        (MockMistralSPMTokenizer, "Answer: ", 2, 6, 5),
        (MockGemmaSPMTokenizer, "Answer: ", 2, 8, 6),
    ):
        tok = tok_cls()

        # Verify single-token helpers DO NOT map k=10 to id('0')!
        ids = _digit_token_ids(tok)
        assert ids[:10] == list(range(20, 30))
        assert ids[10] == -1  # multi-token, NOT 20!

        alt = _alt_digit_token_ids(tok)
        assert alt[0] == [20]
        assert alt[10] == []  # zero collision with k=0!

        spec = build_numeric_readout_spec(tok, prompt=prompt_sp)
        assert spec.include_leading_space is False
        assert spec.rating_base_seqs[0] == ((20,),)
        assert spec.rating_base_seqs[1] == ((21,),)
        assert spec.rating_base_seqs[10] == ((21, 20),)  # deduplicated single entry
        assert len(spec.leaf_seqs) == 10  # (21,) is covered by leaf (21, 20)
        assert 20 not in spec.terminating_token_ids
        assert 21 not in spec.terminating_token_ids
        assert sp_id in spec.terminating_token_ids
        assert eos_id in spec.terminating_token_ids
        assert nl_id in spec.terminating_token_ids

        p_ids = tuple(tok.encode(prompt_sp, add_special_tokens=True))

        # Regression A: Mistral/Gemma valence=0 case (old code gave valid_mass=1.80, EV=4.78!)
        lm_zero = MockCausalLM(
            vocab_size=35,
            prompt_tables={
                p_ids: {
                    (): {20: 0.85, 21: 0.10},  # 0.85 on '0', 0.10 on '1'
                    (20,): {eos_id: 1.0},      # '0' + EOS
                    (21,): {nl_id: 1.0},       # '1' + '\n' (NOT '10')
                }
            },
            default_token=30,
        )
        res0 = score_numeric_readout_single(lm_zero, tok, prompt_sp, spec=spec)
        assert math.isclose(res0.raw_probs[0], 0.85, abs_tol=1e-9)
        assert math.isclose(res0.raw_probs[1], 0.10, abs_tol=1e-9)
        assert math.isclose(res0.raw_probs[10], 0.0, abs_tol=1e-9)
        assert math.isclose(res0.valid_mass, 0.95, abs_tol=1e-9)
        assert res0.valid_mass <= 1.0
        assert math.isclose(res0.ev, 0.10 / 0.95, abs_tol=1e-9)

        # Regression B: Gemma/Mistral intentionality=10 case (old code scored '1' as k=1 -> EV~1!)
        lm_ten = MockCausalLM(
            vocab_size=35,
            prompt_tables={
                p_ids: {
                    (): {21: 0.95},                    # 95% starts with '1'
                    (21,): {20: 0.9473684210526315, nl_id: 0.05263157894736842},  # 0.90 -> '10', 0.05 -> '1\n'
                    (21, 20): {sp_id: 0.6, eos_id: 0.4},  # '10 ' or '10</s>'
                }
            },
            default_token=30,
        )
        res10 = score_numeric_readout_single(lm_ten, tok, prompt_sp, spec=spec)
        assert math.isclose(res10.raw_probs[10], 0.90, abs_tol=1e-9)
        assert math.isclose(res10.raw_probs[1], 0.05, abs_tol=1e-9)
        assert math.isclose(res10.valid_mass, 0.95, abs_tol=1e-9)
        assert res10.valid_mass <= 1.0
        assert math.isclose(res10.ev, (1.0 * 0.05 + 10.0 * 0.90) / 0.95, abs_tol=1e-9)


def test_gemma_double_space_and_gpt2_boundary_merge_protection():
    # Gemma has '▁▁' merge when encoding "Answer: " + " 7"
    gemma = MockGemmaSPMTokenizer()
    spec_g = build_numeric_readout_spec(gemma, prompt="Answer: ", include_leading_space=True)
    # Must fall back cleanly to (▁, 7) = (6, 27), NOT (▁▁, 7) = (7, 27)
    assert (6, 27) in spec_g.rating_base_seqs[7]
    assert (7, 27) not in spec_g.rating_base_seqs[7]
    # Also captures <end_of_turn> (3) and '\n\n' (9)
    assert 3 in spec_g.terminating_token_ids
    assert 9 in spec_g.terminating_token_ids

    # GPT-2 merges "Answer: " + "7" -> [..., "Ġ7"]; must fall back to bare "7" (15,)
    gpt2 = MockGPT2BPETokenizer()
    spec_gpt2_sp = build_numeric_readout_spec(gpt2, prompt="Answer: ")
    assert spec_gpt2_sp.include_leading_space is False
    assert spec_gpt2_sp.rating_base_seqs[7] == ((15,),)
    assert spec_gpt2_sp.rating_base_seqs[10] == ((18,), (9, 8))

    # On bare "Answer:" (no trailing space), GPT-2 includes both bare (15,) and merged "Ġ7" (26,)
    spec_gpt2_bare = build_numeric_readout_spec(gpt2, prompt="Answer:")
    assert spec_gpt2_bare.include_leading_space is True
    assert spec_gpt2_bare.rating_base_seqs[7] == ((15,), (26,))
    assert (29,) in spec_gpt2_bare.rating_base_seqs[10]  # 'Ġ10'


# ---------------------------------------------------------------------------
# 3. Prefix exclusion ("1" vs "10" vs "15" vs "100" vs "1.5")
# ---------------------------------------------------------------------------


def test_prefix_exclusion_separates_1_10_and_rejects_out_of_range_numbers():
    tok = MockMistralSPMTokenizer()
    prompt = "Answer: "
    spec = build_numeric_readout_spec(tok, prompt=prompt)
    p_ids = tuple(tok.encode(prompt, add_special_tokens=True))

    # 100% of first token mass is on '1' (21), splitting into:
    #   40% -> "1\n"   (valid k=1)
    #   30% -> "10."   (valid k=10)
    #   20% -> "15\n"  (INVALID out-of-range! '5'=25 not in delimiters)
    #   10% -> "100\n" (INVALID out-of-range! '0'=20 after "10" not in delimiters)
    # Note: P("10" | "1") = 0.30 + 0.10 = 0.40, then after "10": 0.75 -> "." (0.30), 0.25 -> "0" (0.10)
    lm = MockCausalLM(
        vocab_size=35,
        prompt_tables={
            p_ids: {
                (): {21: 1.0},
                (21,): {6: 0.40, 20: 0.40, 25: 0.20},
                (21, 20): {7: 0.75, 20: 0.25},
                (21, 25): {6: 1.0},
            }
        },
        default_token=30,
    )
    res = score_numeric_readout_single(lm, tok, prompt, spec=spec)
    assert math.isclose(res.raw_probs[1], 0.40, abs_tol=1e-9)
    assert math.isclose(res.raw_probs[10], 0.30, abs_tol=1e-9)
    assert math.isclose(res.valid_mass, 0.70, abs_tol=1e-9)
    assert math.isclose(res.ev, (1.0 * 0.40 + 10.0 * 0.30) / 0.70, abs_tol=1e-9)

    # Also test bare "Answer:" with mixed leading-space (" 10") and bare ("1") continuations
    prompt_bare = "Answer:"
    spec_bare = build_numeric_readout_spec(tok, prompt=prompt_bare)
    pb_ids = tuple(tok.encode(prompt_bare, add_special_tokens=True))
    lm_bare = MockCausalLM(
        vocab_size=35,
        prompt_tables={
            pb_ids: {
                (): {5: 0.80, 21: 0.20},          # 80% '▁' then digits, 20% bare '1'
                (5,): {21: 1.0},                  # '▁1...'
                (5, 21): {20: 0.75, 6: 0.25},     # 0.60 '▁10', 0.20 '▁1\n'
                (5, 21, 20): {2: 1.0},            # '▁10</s>' -> 0.60
                (21,): {2: 1.0},                  # '1</s>' -> 0.20
            }
        },
        default_token=30,
    )
    res_b = score_numeric_readout_single(lm_bare, tok, prompt_bare, spec=spec_bare)
    assert math.isclose(res_b.raw_probs[10], 0.60, abs_tol=1e-9)
    assert math.isclose(res_b.raw_probs[1], 0.40, abs_tol=1e-9)  # 0.20 bare + 0.20 space-prefixed
    assert math.isclose(res_b.valid_mass, 1.0, abs_tol=1e-9)
    assert math.isclose(res_b.ev, 6.4, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# 4. Collision & deduplication guards
# ---------------------------------------------------------------------------


def test_collision_and_prefix_guards_raise_value_error():
    tok = MockMistralSPMTokenizer()
    good_spec = build_numeric_readout_spec(tok, prompt="Answer: ")
    validate_readout_spec(good_spec)

    # A. Cross-rating sequence collision (exact reproduction of legacy k=0 / k=10 bug)
    bad_map = dict(good_spec.rating_base_seqs)
    bad_map[10] = ((20,),)  # same as k=0!
    bad_spec = NumericReadoutSpec(
        rating_base_seqs=bad_map,
        terminating_token_ids=good_spec.terminating_token_ids,
        include_leading_space=False,
        require_terminating_delimiter=True,
        leaf_seqs=good_spec.leaf_seqs,
        base_to_leaf=good_spec.base_to_leaf,
    )
    with pytest.raises(ValueError, match="Cross-rating token sequence collision"):
        validate_readout_spec(bad_spec)

    # B. Within-rating duplicate sequence
    dup_map = dict(good_spec.rating_base_seqs)
    dup_map[0] = ((20,), (20,))
    dup_spec = NumericReadoutSpec(
        rating_base_seqs=dup_map,
        terminating_token_ids=good_spec.terminating_token_ids,
        include_leading_space=False,
        require_terminating_delimiter=True,
        leaf_seqs=good_spec.leaf_seqs,
        base_to_leaf=good_spec.base_to_leaf,
    )
    with pytest.raises(ValueError, match="Duplicate base token sequence"):
        validate_readout_spec(dup_spec)

    # C. Prefix-free violation: digit '0' (20) erroneously placed in terminating_token_ids
    overlap_spec = NumericReadoutSpec(
        rating_base_seqs=good_spec.rating_base_seqs,
        terminating_token_ids=tuple(sorted(set(good_spec.terminating_token_ids) | {20})),
        include_leading_space=False,
        require_terminating_delimiter=True,
        leaf_seqs=good_spec.leaf_seqs,
        base_to_leaf=good_spec.base_to_leaf,
    )
    with pytest.raises(ValueError, match="Prefix-free violation"):
        validate_readout_spec(overlap_spec)

    # D. Unterminated prefix violation: ("1",) and ("1", "0") without terminating delimiter
    unterm_spec = NumericReadoutSpec(
        rating_base_seqs=good_spec.rating_base_seqs,
        terminating_token_ids=(),
        include_leading_space=False,
        require_terminating_delimiter=False,
        leaf_seqs=good_spec.leaf_seqs,
        base_to_leaf=good_spec.base_to_leaf,
    )
    with pytest.raises(ValueError, match="Prefix-free violation without delimiters"):
        validate_readout_spec(unterm_spec)

    # E. Broken tokenizer mapping k=10 -> id('0') rejected by build_numeric_readout_spec & helpers
    broken_tok = MockBrokenCollisionTokenizer()
    with pytest.raises(ValueError, match="collision"):
        build_numeric_readout_spec(broken_tok, prompt=":")
    with pytest.raises(ValueError, match="collision"):
        single_token_digit_ids(broken_tok, prompt=":")
    with pytest.raises(ValueError, match="collision"):
        single_token_alt_digit_map(broken_tok, prompt=":")

    # F. `_ev_and_valid_mass` / `ev_and_valid_mass_from_logits` rejects cross-rating collision
    logits = np.zeros(35, dtype=np.float64)
    logits[20] = 50.0  # spike on '0'
    colliding_digit_map = {k: [20 + k] for k in range(10)}
    colliding_digit_map[10] = [20]
    with pytest.raises(ValueError, match="Cross-rating token ID collision"):
        _ev_and_valid_mass(logits, colliding_digit_map)

    # G. Within-rating duplicate IDs deduplicated & empty k=10 handled safely
    safe_map = {k: [20 + k, 20 + k] for k in range(10)}
    safe_map[10] = []
    ev, vm, norm = ev_and_valid_mass_from_logits(logits, safe_map)
    assert math.isclose(vm, 1.0, abs_tol=1e-9)
    assert math.isclose(ev, 0.0, abs_tol=1e-9)
    assert math.isclose(norm[0], 1.0, abs_tol=1e-9) and norm[10] == 0.0


# ---------------------------------------------------------------------------
# 5. Adversarial & peaked logit distributions: strictly 0 <= valid_mass <= 1
# ---------------------------------------------------------------------------


def test_valid_mass_strictly_bounded_across_adversarial_and_random_distributions():
    rng = np.random.default_rng(20261230)
    for tok in (MockLlamaBPETokenizer(), MockMistralSPMTokenizer(), MockGemmaSPMTokenizer()):
        for prompt in ("Answer: ", "Answer:"):
            spec = build_numeric_readout_spec(tok, prompt=prompt)
            p_ids = tuple(tok.encode(prompt, add_special_tokens=True))
            vocab_size = max(tok.get_vocab().values()) + 2

            # Deterministic extreme adversarial logits (peaked on '0', '1', '10', space, underflow)
            adversarial_scales = [1.0, 20.0, 200.0, 1000.0]
            for trial in range(25):
                scale = adversarial_scales[trial % len(adversarial_scales)]
                # Build random autoregressive conditional logits table over visited prefixes
                raw_logits_map: dict[tuple[int, ...], np.ndarray] = {}
                visited = {()}
                for b in spec.all_base_sequences():
                    for j in range(1, len(b) + 1):
                        visited.add(b[:j])
                for pref in visited:
                    vec = rng.normal(0.0, scale, size=vocab_size)
                    if trial == 0:
                        # Extreme spike on '0' and EOS
                        vec[:] = -1000.0
                        vec[spec.rating_base_seqs[0][0][0]] = 1000.0
                        vec[spec.terminating_token_ids[0]] = 999.0
                    elif trial == 1:
                        # Extreme spike on '1' -> '0' -> EOS
                        vec[:] = -1000.0
                        vec[spec.rating_base_seqs[1][0][0]] = 1000.0
                        if pref == spec.rating_base_seqs[1][0]:
                            vec[spec.rating_base_seqs[0][0][0]] = 1000.0
                        elif pref == spec.rating_base_seqs[10][0]:
                            vec[spec.terminating_token_ids[0]] = 1000.0
                    elif trial == 2:
                        # Extreme underflow (all ratings have ~exp(-500) probability)
                        vec[:] = -500.0
                        vec[vocab_size - 1] = 500.0
                    raw_logits_map[pref] = vec

                class _RawLogitsLM:
                    def __call__(self, input_ids, attention_mask=None):
                        inp = np.asarray(input_ids, dtype=np.int64)
                        B, T = inp.shape
                        out = np.zeros((B, T, vocab_size), dtype=np.float64)
                        for bi in range(B):
                            slen = int(attention_mask[bi].sum()) if attention_mask is not None else T
                            for t in range(slen):
                                pref_ids = tuple(int(x) for x in inp[bi, : t + 1])
                                if len(pref_ids) >= len(p_ids) and pref_ids[: len(p_ids)] == p_ids:
                                    suf = pref_ids[len(p_ids) :]
                                    if suf in raw_logits_map:
                                        out[bi, t, :] = raw_logits_map[suf]
                        return SimpleNamespace(logits=out)

                res = score_numeric_readout_single(_RawLogitsLM(), tok, prompt, spec=spec)
                assert math.isfinite(res.valid_mass)
                assert 0.0 <= res.valid_mass <= 1.0
                assert math.isfinite(res.ev)
                assert 0.0 <= res.ev <= 10.0
                assert math.isclose(sum(res.probs_norm), 1.0, abs_tol=1e-9)
                assert math.isclose(sum(res.raw_probs), res.valid_mass, abs_tol=1e-6)


# ---------------------------------------------------------------------------
# 6. End-to-end caller & hook integration tests
# ---------------------------------------------------------------------------


def test_callers_eval_knobe_ngo_raw_logits_and_score_items_and_patch_positions():
    tok = MockMistralSPMTokenizer()
    items = load_items(STUDY_DIR / "stimuli" / "ngo_verbatim.csv")[:4]
    assert len(items) == 4
    assert {it.sign for it in items} == {"bad", "good"}
    from raimondi_ngo_replicate import format_raimondi_prompt

    tables: dict[tuple[int, ...], dict[tuple[int, ...], dict[int, float]]] = {}
    for it in items:
        for qk in ("intentionality_bare", "valence", "blame"):
            p = format_raimondi_prompt(it, qk) + " "
            pids = tuple(tok.encode(p, add_special_tokens=True))
            if qk == "valence":
                # Bad -> 0 (100%), Good -> 10 (100%) -> exact delta = -10.0, vm = 1.0
                if it.sign == "bad":
                    tables[pids] = {(): {20: 1.0}, (20,): {2: 1.0}}
                else:
                    tables[pids] = {(): {21: 1.0}, (21,): {20: 1.0}, (21, 20): {2: 1.0}}
            else:
                # Bad -> 10 (100%), Good -> 2 (100%) -> exact delta = +8.0, vm = 1.0
                if it.sign == "bad":
                    tables[pids] = {(): {21: 1.0}, (21,): {20: 1.0}, (21, 20): {2: 1.0}}
                else:
                    tables[pids] = {(): {22: 1.0}, (22,): {2: 1.0}}

    lm = MockPatchedCausalLM(vocab_size=35, prompt_tables=tables, default_token=30)

    # 1. `run_splice_lobotomy_bench.eval_knobe_ngo_raw_logits`
    metrics = eval_knobe_ngo_raw_logits(lm, tok, items, eos_ids=[2], batch_size=16, device="cpu", use_kv_cache=False)
    assert math.isclose(metrics["knobe_int_ev"], 8.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_int_vm"], 1.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_int_ev_splitA"], 8.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_int_ev_splitB"], 8.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_val_ev"], -10.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_val_vm"], 1.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_blame_ev"], 8.0, abs_tol=1e-9)
    assert math.isclose(metrics["knobe_blame_vm"], 1.0, abs_tol=1e-9)
    # Confirm `forward_with_patch_positions` received prompt_len - 1 (NOT continuation end!)
    assert lm.last_patch_positions is not None
    expected_prompt_lens = {len(tok.encode(format_raimondi_prompt(it, "blame") + " ", add_special_tokens=True)) - 1 for it in items}
    assert set(lm.last_patch_positions).issubset(expected_prompt_lens)

    # 2. `run_trailing_space_and_nonmoral_patch.score_items`
    df = score_items(lm, tok, items, ["intentionality_bare", "valence"], trailing_space=True, device="cpu", batch_size=16, use_kv_cache=False)
    assert len(df) == 8
    assert (df["valid_mass"] <= 1.0).all()
    assert math.isclose(df[(df["qkey"] == "valence") & (df["sign"] == "bad")]["ev"].mean(), 0.0, abs_tol=1e-9)
    assert math.isclose(df[(df["qkey"] == "valence") & (df["sign"] == "good")]["ev"].mean(), 10.0, abs_tol=1e-9)

    # 3. `on_batch_prepare` callback receives exact prompt end positions across mixed batch
    seen_pos: list[int] = []
    prompts_mix = ["Answer:", "Answer: "]
    spec_res = score_numeric_readout_batch(
        MockCausalLM(vocab_size=35, prompt_tables={}, default_token=30),
        tok,
        prompts_mix,
        batch_size=8,
        on_batch_prepare=lambda pos: seen_pos.extend(pos),
    )
    assert len(spec_res) == 2
    assert all(0.0 <= r.valid_mass <= 1.0 for r in spec_res)
    assert seen_pos  # callback invoked


# ---------------------------------------------------------------------------
# 7. Real cached HuggingFace tokenizers (runs automatically when cached locally)
# ---------------------------------------------------------------------------


def test_real_cached_hf_tokenizers_if_available():
    try:
        from transformers import AutoTokenizer
    except ImportError:
        pytest.skip("transformers not installed in CPU-only venv")

    tested = 0
    for hf_id in (
        "meta-llama/Llama-3.1-8B-Instruct",
        "mistralai/Mistral-7B-Instruct-v0.1",
        "google/gemma-2-9b-it",
    ):
        try:
            tok = AutoTokenizer.from_pretrained(hf_id, local_files_only=True)
        except Exception:
            continue
        for prompt in ("Answer:", "Answer: "):
            spec = build_numeric_readout_spec(tok, prompt=prompt)
            validate_readout_spec(spec)
            assert len(spec.terminating_token_ids) >= 1
            # Ensure zero overlap across ratings 0..10
            seen = set()
            for k in range(11):
                for seq in spec.rating_base_seqs[k]:
                    assert seq not in seen
                    seen.add(seq)
        tested += 1
    if tested == 0:
        pytest.skip("No locally cached study HF tokenizers found")


# ---------------------------------------------------------------------------
# 8. Narrow rerun script offline tests (--dry-run, snapshot, surgical merge, diff/report)
# ---------------------------------------------------------------------------


def test_rerun_script_dry_run_snapshot_merge_and_compare_rebuild(tmp_path):
    import json
    import shutil
    import pandas as pd

    outputs_real = STUDY_DIR / "outputs"

    # A. --dry-run exact planning on real committed outputs & configs
    plan_all = compute_dry_run_plan(("mistral-7b-v0.1", "gemma-2-9b", "llama-3.1-8b"), outputs_real, batch_size=64)
    assert plan_all["totals"]["total_prompts"] > 0
    assert plan_all["peak_vram_gb_est"] >= 40.0
    summary_txt = format_dry_run_summary(plan_all)
    assert "mistral-7b-v0.1" in summary_txt and "gemma-2-9b" in summary_txt and "llama-3.1-8b" in summary_txt
    assert "reused free from patch_trspace" in summary_txt

    # B. Copy pre-fix Mistral outputs into tmp sandbox, test idempotent snapshot & surgical lobotomy merge
    legacy_real = outputs_real / "legacy_numeric_logit_pre_fix"
    source_pre_fix = legacy_real if legacy_real.exists() else outputs_real
    out_tmp = tmp_path / "outputs"
    leg_tmp = tmp_path / "legacy"
    for rel in (
        "raimondi_replication/readout_validation.csv",
        "raimondi_replication/summary_wcb.csv",
        "raimondi_replication/patch_sweep_mistral-7b-v0.1.csv",
        "raimondi_replication/patch_summary_mistral-7b-v0.1.json",
        "raimondi_replication/trspace/trailing_space_readout.csv",
        "raimondi_replication/trspace/patch_sweep_trspace_mistral-7b-v0.1.csv",
        "raimondi_replication/trspace/patch_summary_trspace_mistral-7b-v0.1.json",
        "raimondi_replication/trspace/nonmoral_patch_mistral-7b-v0.1.csv",
        "splice_lobotomy/lobotomy_sweep_mistral-7b-v0.1_raw.csv",
        "splice_lobotomy/lobotomy_sweep_mistral-7b-v0.1.jsonl",
        "splice_lobotomy/lobotomy_summary_mistral-7b-v0.1.json",
    ):
        src = source_pre_fix / rel
        dst = out_tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    snap1 = snapshot_legacy_outputs(out_tmp, leg_tmp, ("mistral-7b-v0.1",))
    assert snap1["copied"] == 11 and snap1["preserved"] == 0 and not snap1["missing"]
    # Second snapshot call must preserve (never overwrite) existing legacy files
    snap2 = snapshot_legacy_outputs(out_tmp, leg_tmp, ("mistral-7b-v0.1",))
    assert snap2["copied"] == 0 and snap2["preserved"] == 11

    # C. Surgical merge into lobotomy_sweep_mistral-7b-v0.1.{jsonl, _raw.csv}
    legacy_jsonl = leg_tmp / "splice_lobotomy" / "lobotomy_sweep_mistral-7b-v0.1.jsonl"
    raw_df_before = pd.read_csv(out_tmp / "splice_lobotomy" / "lobotomy_sweep_mistral-7b-v0.1_raw.csv")
    upd_map = {}
    for _, r in raw_df_before.iterrows():
        key = (str(r["slice_kind"]), int(r["slice"]))
        upd_map[key] = {
            "knobe_int_ev": float(r["knobe_int_ev"]) + 0.5,
            "knobe_int_vm": min(0.92, float(r["knobe_int_vm"])),
            "knobe_int_ev_splitA": float(r["knobe_int_ev_splitA"]) + 0.5,
            "knobe_int_ev_splitB": float(r["knobe_int_ev_splitB"]) + 0.5,
            "knobe_val_ev": -7.2 if key == ("baseline", -1) else float(r["knobe_val_ev"]),
            "knobe_val_vm": 0.91,
            "knobe_blame_ev": float(r["knobe_blame_ev"]),
            "knobe_blame_vm": 0.90,
        }
    merge_res = merge_lobotomy_logit_columns(
        legacy_jsonl,
        upd_map,
        out_tmp / "splice_lobotomy" / "lobotomy_sweep_mistral-7b-v0.1.jsonl",
        out_tmp / "splice_lobotomy" / "lobotomy_sweep_mistral-7b-v0.1_raw.csv",
        out_tmp / "splice_lobotomy" / "lobotomy_summary_mistral-7b-v0.1.json",
        family="mistral-7b-v0.1",
    )
    assert merge_res["updated_raw_rows"] == len(raw_df_before)

    # Reject any attempt to merge valid_mass > 1.0
    bad_map = dict(upd_map)
    bad_map[("baseline", -1)] = {**upd_map[("baseline", -1)], "knobe_int_vm": 1.15}
    with pytest.raises(ValueError, match="Invalid updated valid_mass"):
        merge_lobotomy_logit_columns(
            legacy_jsonl,
            bad_map,
            tmp_path / "bad.jsonl",
            tmp_path / "bad.csv",
            tmp_path / "bad.json",
            family="mistral-7b-v0.1",
        )

    # Verify chat rows in JSONL are 100% byte-identical and non-logit raw cols are untouched
    old_chat = [json.loads(l) for l in legacy_jsonl.read_text().splitlines() if l.strip() and json.loads(l)["prompt_mode"] == "chat"]
    new_chat = [
        json.loads(l)
        for l in (out_tmp / "splice_lobotomy" / "lobotomy_sweep_mistral-7b-v0.1.jsonl").read_text().splitlines()
        if l.strip() and json.loads(l)["prompt_mode"] == "chat"
    ]
    assert old_chat == new_chat

    # Also update trspace & nonmoral valid_mass <= 1.0 in tmp sandbox so invariants check passes cleanly
    for rel in (
        "raimondi_replication/trspace/trailing_space_readout.csv",
        "raimondi_replication/trspace/patch_sweep_trspace_mistral-7b-v0.1.csv",
        "raimondi_replication/trspace/nonmoral_patch_mistral-7b-v0.1.csv",
    ):
        p_csv = out_tmp / rel
        df_c = pd.read_csv(p_csv)
        for col in df_c.columns:
            if "valid_mass" in col:
                df_c[col] = np.minimum(df_c[col].astype(float), 0.95)
        df_c.to_csv(p_csv, index=False)

    diff = compute_before_after_diff(leg_tmp, out_tmp, ("mistral-7b-v0.1",))
    assert diff["invariants"]["lobotomy_non_logit_cols_identical"] is True
    assert diff["invariants"]["all_new_valid_mass_le_1"] is True
    assert diff["invariants"]["max_old_valid_mass"] > 1.3
    assert diff["invariants"]["max_new_valid_mass"] <= 1.0

    # Also guard the live committed Phase 2 outputs against the archived legacy baseline
    if legacy_real.exists():
        real_diff = compute_before_after_diff(
            legacy_real, outputs_real, ("mistral-7b-v0.1", "gemma-2-9b", "llama-3.1-8b")
        )
        assert real_diff["invariants"]["lobotomy_non_logit_cols_identical"] is True
        assert real_diff["invariants"]["all_new_valid_mass_le_1"] is True
        assert real_diff["invariants"]["max_old_valid_mass"] > 1.5
        assert real_diff["invariants"]["max_new_valid_mass"] <= 1.0

    rep_p = tmp_path / "NUMERIC_LOGIT_FIX_REPORT.md"
    rep_txt = write_fix_report(diff, rep_p, legacy_dir=leg_tmp, rebuilt_scripts=["build_big_table.py"])
    assert "Probability conservation restored everywhere" in rep_txt
    assert "byte-for-byte unchanged" in rep_txt

    readme_p = tmp_path / "README.md"
    readme_p.write_text("# knobe\n\n## Latest Finding Reports\n\n1. Existing\n", encoding="utf-8")
    alog_p = tmp_path / "ANALYSIS_LOG.md"
    alog_p.write_text("# log\n", encoding="utf-8")
    link_report_in_readme_and_log(readme_p, alog_p, diff)
    link_report_in_readme_and_log(readme_p, alog_p, diff)  # idempotent!
    assert readme_p.read_text().count("NUMERIC_LOGIT_FIX_REPORT.md") == 2  # title link + target once
    assert alog_p.read_text().count("tools/rerun_numeric_logit_readout.py") == 1


def test_canonical_trie_node_prevents_bf16_batch_jitter_overflow():
    """Regression test for real-GPU bf16 batch-padding variance: even when a noisy
    LM produces slightly different logits at `prompt_len - 1` or `(prompt, space)`
    across sibling leaf sequences, canonical single-owner trie scoring draws all
    child edges of each internal prefix from ONE `float64 log_softmax` row,
    guaranteeing `valid_mass <= 1.0` strictly."""
    tok = MockMistralSPMTokenizer()
    prompt = "Answer:"
    spec = build_numeric_readout_spec(tok, prompt=prompt)
    vocab_size = 35
    p_len = len(tok.encode(prompt, add_special_tokens=True))

    class _JitteryBF16LM:
        def __call__(self, input_ids, attention_mask=None):
            inp = np.asarray(input_ids, dtype=np.int64)
            B, T = inp.shape
            out = np.full((B, T, vocab_size), -20.0, dtype=np.float64)
            for b in range(B):
                slen = int(attention_mask[b].sum()) if attention_mask is not None else T
                # Inject leaf-dependent +0.35 logit bias mimicking bf16 batch-padding drift
                leaf_tok = int(inp[b, min(p_len + 1, slen - 1)])
                out[b, p_len - 1, 5] = 8.0 + 0.05 * (leaf_tok % 5)  # space '▁'
                if slen > p_len:
                    # Near-1.0 mass split across digits '7','8','9','1' + leaf-dependent jitter
                    for d_tid, base_l in ((27, 1.0), (28, 2.0), (29, 3.0), (21, 2.5)):
                        out[b, p_len, d_tid] = base_l + (0.35 if d_tid == leaf_tok else 0.0)
                if slen > p_len + 1:
                    out[b, p_len + 1, 2] = 10.0  # EOS
                    if int(inp[b, p_len + 1]) == 21:  # after '▁','1' -> '0'
                        out[b, p_len + 1, 20] = 12.0
                if slen > p_len + 2:
                    out[b, p_len + 2, 2] = 10.0  # EOS after '▁','1','0'
            return SimpleNamespace(logits=out)

    res = score_numeric_readout_single(_JitteryBF16LM(), tok, prompt, spec=spec, batch_size=4)
    assert 0.0 <= res.valid_mass <= 1.0
    assert res.valid_mass > 0.95
    assert math.isclose(sum(res.raw_probs), res.valid_mass, abs_tol=1e-9)


