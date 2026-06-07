"""Retriever orchestration tests with FAKE dense/sparse/reranker — fully offline.

Verifies fusion -> rerank ordering, trace population, single-list handling, the
rerank on/off switch, and final-k truncation, without touching Ollama, Chroma,
or the cross-encoder.
"""

from __future__ import annotations

from rag.config import ChunkStrategy, get_settings
from rag.ingestion.models import Chunk
from rag.retrieval.models import ScoredChunk
from rag.retrieval.retriever import Retriever


def _chunk(cid: str) -> Chunk:
    return Chunk(
        id=cid,
        text=f"text {cid}",
        source_file="f.md",
        chunk_index=0,
        strategy=ChunkStrategy.FIXED,
        token_count=1,
    )


def _scored(cid: str, rank: int, score: float) -> ScoredChunk:
    return ScoredChunk(chunk=_chunk(cid), score=score, rank=rank)


class _FakeRetriever:
    def __init__(self, results: list[ScoredChunk]) -> None:
        self.results = results

    def search(self, query: str, top_k: int | None = None) -> list[ScoredChunk]:
        return self.results


class _FakeReranker:
    """Scores by a text->score map (default 0). Records calls for assertions."""

    def __init__(self, scores_by_text: dict[str, float]) -> None:
        self.scores_by_text = scores_by_text
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls.append((query, texts))
        return [self.scores_by_text.get(t, 0.0) for t in texts]


def _build(dense, sparse, reranker=None) -> Retriever:
    r = Retriever(store=object(), reranker=reranker, settings=get_settings())  # type: ignore[arg-type]
    r.dense = _FakeRetriever(dense)
    r.sparse = _FakeRetriever(sparse)
    return r


DENSE = [_scored("d1", 1, 0.9), _scored("d2", 2, 0.8), _scored("d3", 3, 0.7)]
SPARSE = [_scored("d2", 1, 12.0), _scored("d4", 2, 8.0)]


def test_rerank_reorders_and_populates_trace():
    # cross-encoder prefers d4, then d1, then d2, then d3 (overriding RRF order)
    reranker = _FakeReranker({"text d4": 10.0, "text d1": 5.0, "text d2": 1.0, "text d3": 0.0})
    r = _build(DENSE, SPARSE, reranker)

    results = r.retrieve("q", enable_rerank=True)
    assert [rc.id for rc in results] == ["d4", "d1", "d2", "d3"]

    top = results[0]
    assert top.id == "d4"
    assert top.trace.final_rank == 1
    assert top.trace.rerank_score == 10.0
    assert top.trace.sparse_rank == 2 and top.trace.dense_rank is None  # d4 sparse-only
    assert top.trace.rrf_score > 0

    d2 = next(rc for rc in results if rc.id == "d2")
    assert d2.trace.dense_rank == 2 and d2.trace.sparse_rank == 1  # present in both


def test_rerank_disabled_uses_rrf_order_and_null_rerank_score():
    r = _build(DENSE, SPARSE)
    results = r.retrieve("q", enable_rerank=False)
    # RRF order: d2 (both) > d1 > d4 > d3
    assert [rc.id for rc in results] == ["d2", "d1", "d4", "d3"]
    assert all(rc.trace.rerank_score is None for rc in results)
    assert [rc.trace.final_rank for rc in results] == [1, 2, 3, 4]


def test_top_k_truncates_final_results():
    reranker = _FakeReranker({})
    r = _build(DENSE, SPARSE, reranker)
    results = r.retrieve("q", top_k=2, enable_rerank=True)
    assert len(results) == 2
    assert [rc.trace.final_rank for rc in results] == [1, 2]


def test_empty_retrieval_returns_empty():
    r = _build([], [])
    assert r.retrieve("q", enable_rerank=True) == []


def test_contributor_helper_reports_winning_retriever():
    r = _build(DENSE, SPARSE)
    results = r.retrieve("q", enable_rerank=False)
    by_id = {rc.id: rc for rc in results}
    assert by_id["d1"].trace.contributor == "dense"  # dense-only
    assert by_id["d4"].trace.contributor == "sparse"  # sparse-only
    assert by_id["d2"].trace.contributor == "sparse"  # both, but sparse rank 1 < dense rank 2
