"""End-to-end ingestion wiring test using a temp Chroma store + FakeEmbedder.

No Ollama, no network. Verifies that Chroma and BM25 stay in sync, that the
processed copy is written, and that dedup integrates with storage.
"""

from __future__ import annotations

import pytest

from rag.config import ChunkStrategy, get_settings
from rag.ingestion.embeddings import ContextLengthError
from rag.ingestion.pipeline import ingest_path
from rag.ingestion.store import HybridStore
from rag.ingestion.tokenizer import count_tokens

from .conftest import FakeEmbedder


@pytest.fixture
def env(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setenv("RAW_DATA_DIR", str(raw))
    monkeypatch.setenv("PROCESSED_DATA_DIR", str(tmp_path / "processed"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "processed" / "chroma"))
    get_settings.cache_clear()
    return raw


def test_ingest_end_to_end_and_index_sync(env, fake_embedder):
    (env / "a.md").write_text("# Alpha\n\nThe alpha service handles ingestion.", encoding="utf-8")
    (env / "b.txt").write_text("Beta notes: the beta worker drains the queue.", encoding="utf-8")
    # exact duplicate of a.md -> identical chunk text -> should be deduplicated
    dup = "# Alpha\n\nThe alpha service handles ingestion."
    (env / "a_copy.md").write_text(dup, encoding="utf-8")

    settings = get_settings()
    store = HybridStore(settings)
    report = ingest_path(
        env,
        settings=settings,
        embedder=fake_embedder,
        store=store,
        strategy=ChunkStrategy.RECURSIVE,
    )

    assert report.documents == 3
    assert report.duplicates_skipped >= 1
    assert report.chunks_stored == store.count()
    assert report.max_token_count <= settings.max_chunk_tokens

    # Chroma and BM25 hold the same number of records (in sync).
    _bm25, bm25_ids = store.load_bm25()
    assert len(bm25_ids) == store.count()

    # Processed copies were written for re-indexing without re-upload.
    processed_docs = settings.processed_data_dir / "documents"
    assert len(list(processed_docs.glob("*.json"))) == 3


def test_reingest_is_idempotent(env, fake_embedder):
    (env / "a.md").write_text("# Alpha\n\nThe alpha service handles ingestion.", encoding="utf-8")
    settings = get_settings()
    store = HybridStore(settings)

    first = ingest_path(env, settings=settings, embedder=fake_embedder, store=store)
    count_after_first = store.count()
    # Re-ingesting the same corpus adds nothing new (all dropped as duplicates).
    second = ingest_path(env, settings=settings, embedder=fake_embedder, store=store)

    assert first.chunks_stored == count_after_first
    assert second.chunks_stored == 0
    assert store.count() == count_after_first


class _LimitedEmbedder(FakeEmbedder):
    """Mimics Ollama: rejects a batch (ContextLengthError) if ANY input exceeds a
    real-token limit — exactly the residual case where HF counting and Ollama's
    tokenizer disagree."""

    def __init__(self, limit_tokens: int, dim: int = 32) -> None:
        super().__init__(dim=dim)
        self.limit = limit_tokens
        self.rejections = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        if any(count_tokens(t) > self.limit for t in texts):
            self.rejections += 1
            raise ContextLengthError("the input length exceeds the context length")
        return super().embed(texts)


def test_resilient_embed_resplits_over_context_chunks(env):
    # A long section produces chunks up to MAX_CHUNK_TOKENS (500); an embedder that
    # rejects anything over 200 tokens forces the pipeline to re-split and recover.
    para = (
        "The deployment pipeline validates every change before promotion. "
        "Operators monitor health probes and roll back on regressions. "
    )
    (env / "big.md").write_text("# Ops\n\n" + para * 60, encoding="utf-8")

    settings = get_settings()
    store = HybridStore(settings)
    embedder = _LimitedEmbedder(limit_tokens=200)

    report = ingest_path(
        env, settings=settings, embedder=embedder, store=store, strategy=ChunkStrategy.RECURSIVE
    )

    assert embedder.rejections > 0, "embedder should have hit the limit at least once"
    assert report.context_resplits > 0, "pipeline should have re-split over-context chunks"
    assert report.chunks_stored == store.count() > 0
    # Every STORED chunk was accepted by the embedder => all within the 200-token limit.
    got = store.collection.get(include=["documents"])
    assert all(count_tokens(t) <= 200 for t in got["documents"])
    # Chroma and BM25 stay in sync after re-splitting.
    _bm25, ids = store.load_bm25()
    assert len(ids) == store.count()
