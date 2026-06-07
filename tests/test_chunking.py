"""Chunking tests — including the CRITICAL token-cap invariant.

The single most important guarantee in the whole system: no chunk fed to
mxbai-embed-large may exceed its 512-token window. Token counts here are measured
with the model's REAL WordPiece tokenizer (not tiktoken), so the assertions hold
against what Ollama actually enforces — including for dense French text, which is
what originally overflowed the window.
"""

from __future__ import annotations

import pytest

from rag.config import EMBEDDING_CONTEXT_WINDOW, ChunkStrategy, get_settings
from rag.ingestion.chunking import chunk_document
from rag.ingestion.models import Document, Section
from rag.ingestion.tokenizer import count_tokens, split_by_tokens

ALL_STRATEGIES = list(ChunkStrategy)

# A dense French passage of the kind that triggered the Ollama 400 ("input length
# exceeds the context length"): accent-heavy DGFiP prose that fragments into many
# WordPiece tokens. Repeated so it must be split.
FRENCH_DENSE = (
    "– les propriétaires d'immeubles classés monuments historiques ou d'immeubles "
    "détenus en nue-propriété. Cet imprimé est adressé aux personnes qui ont rempli "
    "cette déclaration sur papier en 2023 (revenus de l'année précédente). Les "
    "déficits fonciers imputables sur le revenu global sont plafonnés, et le surplus "
    "éventuel est reportable sur les revenus fonciers des dix années suivantes. "
) * 12


def _long_document() -> Document:
    """A document engineered to stress every strategy:

    - a large multi-paragraph section (forces fixed/recursive to split),
    - many short sentences (gives the semantic chunker real boundaries),
    - one separator-free mega-token-run (forces the token-split fallback).
    """
    para = (
        "The deployment service retries failed jobs three times before alerting. "
        "Each retry uses exponential backoff starting at two seconds. "
        "Operators can override the retry count via the RETRY_MAX environment variable. "
    )
    big_section = Section(heading="Operations", text=para * 40)
    sentences = Section(
        heading="Notes",
        text=" ".join(f"Fact number {i} concerns subsystem {i % 7}." for i in range(60)),
    )
    no_separators = Section(heading="Blob", text="x" * 6000)  # no spaces/punctuation
    return Document(
        source_file="stress.md",
        content_type="md",
        text="",
        sections=[big_section, sentences, no_separators],
    )


@pytest.mark.parametrize("strategy", ALL_STRATEGIES)
def test_no_chunk_exceeds_cap(strategy, fake_embedder):
    """THE invariant: every produced chunk is within the token cap."""
    settings = get_settings()
    cap = settings.max_chunk_tokens
    doc = _long_document()

    chunks = chunk_document(doc, settings=settings, embedder=fake_embedder, strategy=strategy)

    assert chunks, "expected at least one chunk"
    for c in chunks:
        # token_count metadata is correct AND a fresh measurement is within cap
        assert c.token_count == count_tokens(c.text)
        assert c.token_count <= cap, f"{strategy}: chunk {c.chunk_index} = {c.token_count} > {cap}"
        # and always under the hard model window
        assert c.token_count <= EMBEDDING_CONTEXT_WINDOW


@pytest.mark.parametrize("strategy", ALL_STRATEGIES)
def test_french_dense_passage_stays_under_window(strategy, fake_embedder):
    """Regression: dense French (real mxbai tokens) must never exceed 512.

    Before measuring with the real tokenizer, a chunk like this passed the tiktoken
    cap yet exceeded mxbai's 512-token window, causing Ollama to 400.
    """
    settings = get_settings()
    doc = Document(
        source_file="fonciers.pdf",
        content_type="pdf",
        text="",
        sections=[Section(text=FRENCH_DENSE, page_number=1)],
    )
    chunks = chunk_document(doc, settings=settings, embedder=fake_embedder, strategy=strategy)
    assert len(chunks) >= 2, "passage is long enough to require splitting"
    for c in chunks:
        assert c.token_count == count_tokens(c.text)
        assert c.token_count <= settings.max_chunk_tokens
        assert c.token_count <= EMBEDDING_CONTEXT_WINDOW


@pytest.mark.parametrize("strategy", ALL_STRATEGIES)
def test_strategy_is_recorded(strategy, fake_embedder):
    doc = _long_document()
    chunks = chunk_document(doc, embedder=fake_embedder, strategy=strategy)
    assert all(c.strategy == strategy for c in chunks)


def test_chunk_indices_are_sequential(fake_embedder):
    doc = _long_document()
    chunks = chunk_document(doc, strategy=ChunkStrategy.RECURSIVE)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_metadata_propagates_from_sections(fake_embedder):
    doc = Document(
        source_file="m.md",
        content_type="md",
        text="",
        sections=[Section(heading="Intro", text="Short intro sentence.")],
    )
    chunks = chunk_document(doc, strategy=ChunkStrategy.RECURSIVE)
    assert chunks[0].section_heading == "Intro"


def test_recursive_keeps_small_section_whole(fake_embedder):
    doc = Document(
        source_file="s.md",
        content_type="md",
        text="",
        sections=[Section(heading="A", text="One short paragraph that fits easily.")],
    )
    chunks = chunk_document(doc, strategy=ChunkStrategy.RECURSIVE)
    assert len(chunks) == 1


def test_ids_are_stable_across_runs(fake_embedder):
    doc = _long_document()
    a = chunk_document(doc, strategy=ChunkStrategy.FIXED)
    b = chunk_document(doc, strategy=ChunkStrategy.FIXED)
    assert [c.id for c in a] == [c.id for c in b]


# --- token splitter unit tests ------------------------------------------------
def test_split_by_tokens_respects_cap():
    text = "word " * 2000
    pieces = split_by_tokens(text, max_tokens=50, overlap=10)
    assert len(pieces) > 1
    assert all(count_tokens(p) <= 50 for p in pieces)


def test_split_by_tokens_rejects_bad_overlap():
    with pytest.raises(ValueError):
        split_by_tokens("hello world", max_tokens=10, overlap=10)


def test_split_by_tokens_short_text_single_piece():
    assert split_by_tokens("short text", max_tokens=100) == ["short text"]
