"""Deduplication tests — near-duplicate skipping by cosine similarity."""

from __future__ import annotations

import pytest

from rag.config import ChunkStrategy
from rag.ingestion.dedup import cosine_similarity, deduplicate
from rag.ingestion.models import Chunk


def _chunk(idx: int, embedding: list[float], text: str = "t") -> Chunk:
    return Chunk(
        id=f"c{idx}",
        text=text,
        source_file="f.md",
        chunk_index=idx,
        strategy=ChunkStrategy.FIXED,
        token_count=1,
        embedding=embedding,
    )


def test_cosine_similarity_basics():
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine_similarity([0, 0], [1, 1]) == 0.0  # zero-vector guard


def test_identical_chunks_deduplicated():
    chunks = [_chunk(0, [1.0, 0.0]), _chunk(1, [1.0, 0.0]), _chunk(2, [0.0, 1.0])]
    kept, skipped = deduplicate(chunks, threshold=0.95)
    assert [c.id for c in kept] == ["c0", "c2"]
    assert [c.id for c in skipped] == ["c1"]


def test_near_duplicate_above_threshold_skipped():
    # cos ~ 0.9999 > 0.95 -> duplicate
    chunks = [_chunk(0, [1.0, 0.0]), _chunk(1, [1.0, 0.01])]
    kept, skipped = deduplicate(chunks, threshold=0.95)
    assert len(kept) == 1 and len(skipped) == 1


def test_below_threshold_kept():
    # cos ~ 0.707 < 0.95 -> distinct
    chunks = [_chunk(0, [1.0, 0.0]), _chunk(1, [1.0, 1.0])]
    kept, skipped = deduplicate(chunks, threshold=0.95)
    assert len(kept) == 2 and not skipped


def test_dedup_against_existing_store_embeddings():
    chunks = [_chunk(0, [1.0, 0.0])]
    kept, skipped = deduplicate(chunks, threshold=0.95, existing_embeddings=[[1.0, 0.0]])
    assert not kept and len(skipped) == 1


def test_missing_embedding_raises():
    with pytest.raises(ValueError, match="no embedding"):
        deduplicate([_chunk(0, None)], threshold=0.95)  # type: ignore[arg-type]
