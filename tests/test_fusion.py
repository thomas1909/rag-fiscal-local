"""RRF fusion tests — pure rank math, deterministic, no network or models."""

from __future__ import annotations

import pytest

from rag.config import ChunkStrategy
from rag.ingestion.models import Chunk
from rag.retrieval.fusion import fuse, rrf_scores
from rag.retrieval.models import ScoredChunk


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


# --- pure RRF math ------------------------------------------------------------
def test_rrf_scores_exact_values():
    lists = [["a", "b", "c"], ["b", "c", "d"]]
    scores = rrf_scores(lists, k=60)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["c"] == pytest.approx(1 / 63 + 1 / 62)
    assert scores["d"] == pytest.approx(1 / 63)
    # b appears high in both lists -> must outrank everything
    assert max(scores, key=scores.get) == "b"


def test_rrf_k_changes_dampening():
    lists = [["a", "b"]]
    low_k = rrf_scores(lists, k=1)
    high_k = rrf_scores(lists, k=1000)
    # smaller k => larger gap between rank 1 and rank 2
    assert (low_k["a"] - low_k["b"]) > (high_k["a"] - high_k["b"])


def test_rrf_rejects_nonpositive_k():
    with pytest.raises(ValueError):
        rrf_scores([["a"]], k=0)


# --- fuse() over ScoredChunk lists --------------------------------------------
def test_fuse_orders_by_rrf_and_attaches_provenance():
    dense = [_scored("d1", 1, 0.9), _scored("d2", 2, 0.8), _scored("d3", 3, 0.7)]
    sparse = [_scored("d2", 1, 12.0), _scored("d4", 2, 8.0)]

    fused = fuse(dense, sparse, k=60)
    order = [c.chunk.id for c in fused]
    # d2 (rank2 dense + rank1 sparse) wins; then d1, d4, d3 by RRF
    assert order == ["d2", "d1", "d4", "d3"]

    by_id = {c.chunk.id: c for c in fused}
    assert by_id["d2"].dense_rank == 2 and by_id["d2"].sparse_rank == 1
    assert by_id["d2"].dense_score == 0.8 and by_id["d2"].sparse_score == 12.0


def test_fuse_chunk_in_only_one_list():
    dense = [_scored("only_dense", 1, 0.5)]
    sparse = [_scored("only_sparse", 1, 3.0)]
    fused = fuse(dense, sparse, k=60)

    by_id = {c.chunk.id: c for c in fused}
    assert by_id["only_dense"].dense_rank == 1
    assert by_id["only_dense"].sparse_rank is None
    assert by_id["only_dense"].sparse_score is None
    assert by_id["only_sparse"].sparse_rank == 1
    assert by_id["only_sparse"].dense_rank is None
    # equal RRF (both rank 1) -> deterministic tie-break by id
    assert [c.chunk.id for c in fused] == ["only_dense", "only_sparse"]


def test_fuse_empty_inputs():
    assert fuse([], [], k=60) == []
