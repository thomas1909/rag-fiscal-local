"""Offline integration: real ChromaDB + BM25 paths seeded via the Phase 1
pipeline with FakeEmbedder, retrieved with a fake reranker. No network.

Covers DenseRetriever (Chroma cosine + Chunk.from_store), SparseRetriever
(BM25 + positive-score filtering), and the full Retriever trace.
"""

from __future__ import annotations

import pytest

from rag.config import ChunkStrategy, get_settings
from rag.ingestion.pipeline import ingest_path
from rag.ingestion.store import HybridStore
from rag.retrieval.dense import DenseRetriever
from rag.retrieval.models import ScoredChunk
from rag.retrieval.retriever import Retriever
from rag.retrieval.sparse import SparseRetriever


class _ZeroReranker:
    def score(self, query: str, texts: list[str]) -> list[float]:
        return [0.0 for _ in texts]


@pytest.fixture
def populated(tmp_path, monkeypatch, fake_embedder):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "alpha.md").write_text(
        "# Alpha\n\nThe alpha service handles ingestion and chunking.", encoding="utf-8"
    )
    (raw / "beta.md").write_text(
        "# Beta\n\nThe beta worker drains the queue and retries failed jobs.", encoding="utf-8"
    )
    (raw / "gamma.txt").write_text(
        "Gamma notes: the gateway handles authentication and rate limiting.", encoding="utf-8"
    )
    monkeypatch.setenv("RAW_DATA_DIR", str(raw))
    monkeypatch.setenv("PROCESSED_DATA_DIR", str(tmp_path / "processed"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "processed" / "chroma"))
    get_settings.cache_clear()

    settings = get_settings()
    store = HybridStore(settings)
    ingest_path(
        raw,
        settings=settings,
        embedder=fake_embedder,
        store=store,
        strategy=ChunkStrategy.RECURSIVE,
    )
    return settings, store


def test_dense_path_returns_ranked_scored_chunks(populated, fake_embedder):
    settings, store = populated
    dense = DenseRetriever(store, fake_embedder, settings)
    hits = dense.search("draining the work queue", top_k=3)
    assert hits and all(isinstance(h, ScoredChunk) for h in hits)
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))


def test_sparse_path_matches_keywords_with_positive_scores(populated):
    settings, store = populated
    sparse = SparseRetriever(store, settings)
    hits = sparse.search("queue worker", top_k=5)
    assert hits, "expected BM25 to match 'queue'/'worker'"
    assert all(h.score > 0 for h in hits)
    assert any("worker" in h.chunk.text for h in hits)


def test_sparse_no_overlap_returns_empty(populated):
    settings, store = populated
    sparse = SparseRetriever(store, settings)
    assert sparse.search("zzzznonexistenttoken", top_k=5) == []


def test_retriever_end_to_end_trace(populated, fake_embedder):
    settings, store = populated
    r = Retriever(store=store, embedder=fake_embedder, reranker=_ZeroReranker(), settings=settings)
    results = r.retrieve("how does the gateway authenticate users", top_k=3)

    assert results
    assert [rc.trace.final_rank for rc in results] == list(range(1, len(results) + 1))
    assert all(rc.trace.rrf_score > 0 for rc in results)
    assert all(rc.trace.rerank_score == 0.0 for rc in results)
    # dense contributed to the fused set
    assert any(rc.trace.dense_rank is not None for rc in results)
    # reconstructed chunks carry full metadata
    assert all(rc.source_file for rc in results)
