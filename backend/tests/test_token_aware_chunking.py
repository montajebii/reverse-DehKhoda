"""v1.3.2 token-aware chunking: the dense model window is a hard bound.

The char-based chunk contract (chunk_chars=1200) cannot bound tokens:
vocalized Arabic harakat tokenize as separate XLM-R tokens (down to 0.71
chars/token), so 384 of 351,156 chunks exceeded e5's 512-token window and
sentence-transformers truncated them SILENTLY. These tests cover the pure
splitter, the embedder budget, and the loader composition, hermetically
(no model download, no analyzer).
"""

from __future__ import annotations

import re
from types import SimpleNamespace

from app.embeddings.provider import (
    E5Embedder,
    HashingEmbedder,
    model_token_budget,
    split_text_by_tokens,
)
from app.ingestion.dehkhoda_loader import DehkhodaLoader


class FakeTokenizer:
    """Whitespace tokenizer with the HF fast-tokenizer surface used here."""

    def encode(self, text, add_special_tokens=False):
        spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
        return SimpleNamespace(ids=list(range(len(spans))), offsets=spans)


class FakeEmbedder:
    """Only the chunker-facing capability; returns fixed pieces."""

    def __init__(self, pieces=None):
        self.pieces = pieces
        self.seen: list[tuple[str, int]] = []

    def split_to_model_tokens(self, text, overlap=0):
        self.seen.append((text, overlap))
        return list(self.pieces) if self.pieces is not None else [text]


def _loader(embedder, chunk_chars=300, chunk_overlap=50):
    settings = SimpleNamespace(chunk_chars=chunk_chars,
                               chunk_overlap=chunk_overlap)
    return DehkhodaLoader(settings, None, embedder, None, None)


def test_empty_and_short_text():
    tk = FakeTokenizer()
    assert split_text_by_tokens("", tk, 10) == []
    assert split_text_by_tokens("یک دو سه", tk, 10) == ["یک دو سه"]


def test_budget_must_be_positive():
    try:
        split_text_by_tokens("x", FakeTokenizer(), 0)
    except ValueError:
        return
    raise AssertionError("budget 0 must raise")


def test_every_piece_fits_the_budget():
    tk = FakeTokenizer()
    text = " ".join(f"w{i}" for i in range(23))
    pieces = split_text_by_tokens(text, tk, 5)
    assert len(pieces) > 1
    assert all(len(tk.encode(p).ids) <= 5 for p in pieces), pieces


def test_no_text_is_lost_without_overlap():
    tk = FakeTokenizer()
    text = " ".join(f"w{i}" for i in range(23))
    assert "".join(split_text_by_tokens(text, tk, 5, overlap=0)) == text


def test_overlap_rereads_context():
    tk = FakeTokenizer()
    text = " ".join(f"w{i}" for i in range(23))
    pieces = split_text_by_tokens(text, tk, 5, overlap=4)
    assert all(len(tk.encode(p).ids) <= 5 for p in pieces)
    for prev, nxt in zip(pieces, pieces[1:]):
        # the next piece starts exactly `overlap` chars before the cut
        assert nxt.startswith(prev[-4:]), (prev[-4:], nxt[:4])


def test_model_token_budget_accounts_for_prefix_and_margin():
    tk = FakeTokenizer()
    # "passage:" is one whitespace token; margin 2 is the boundary safety
    assert model_token_budget(tk, "passage: ", 512) == 512 - 1 - 2
    assert model_token_budget(tk, "passage: ", 3) == 1  # never below 1


def test_e5_wires_the_real_tokenizer_contract():
    emb = E5Embedder(model_id="stub")
    emb._model = SimpleNamespace(tokenizer=FakeTokenizer(), max_seq_length=20)
    text = " ".join(f"w{i}" for i in range(40))
    pieces = emb.split_to_model_tokens(text, overlap=0)
    assert len(pieces) > 1
    budget = 20 - 1 - 2
    assert all(len(FakeTokenizer().encode(p).ids) <= budget for p in pieces)


def test_model_load_failure_falls_back_to_char_contract():
    class Broken(E5Embedder):
        def _ensure_model(self):
            raise RuntimeError("no weights")

    assert Broken(model_id="stub").split_to_model_tokens("x y z") == ["x y z"]


def test_hash_embedder_never_touches_a_model():
    emb = HashingEmbedder()
    text = "слово " * 500
    assert emb.split_to_model_tokens(text) == [text]
    assert emb.loaded is False  # no sentence_transformers import/path


def test_loader_composes_the_embedder_split():
    emb = FakeEmbedder(pieces=["الف", "ب"])
    assert _loader(emb).chunk_definition("کوتاه") == ["الف", "ب"]
    assert emb.seen and emb.seen[0][1] == 50  # chunk_overlap forwarded


def test_loader_without_embedder_keeps_the_char_contract():
    giant = "کلمه " * 200
    parts = _loader(None).chunk_definition(giant)
    assert len(parts) > 1
    assert all(len(p) <= 300 for p in parts)
