"""Pydantic models for retrieval results.

The whole point of `RetrievalTrace` is debuggability: for every chunk that
reaches the final answer you can see exactly how it got there — what rank it
held in dense search, in sparse (BM25) search, its fused RRF score, and its
cross-encoder rerank score. When retrieval misbehaves, the trace tells you
which stage to blame.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from rag.ingestion.models import Chunk


@dataclass(frozen=True)
class ScoredChunk:
    """Internal result from a single retriever (dense OR sparse), pre-fusion."""

    chunk: Chunk
    score: float  # cosine similarity (dense) or BM25 score (sparse)
    rank: int  # 1-based rank within that retriever's result list


class RetrievalTrace(BaseModel):
    """Per-chunk provenance across every retrieval stage. None == absent from that stage."""

    dense_rank: int | None = Field(default=None, description="1-based rank in dense search.")
    dense_score: float | None = Field(default=None, description="Cosine similarity.")
    sparse_rank: int | None = Field(default=None, description="1-based rank in BM25 search.")
    sparse_score: float | None = Field(default=None, description="BM25 score.")
    rrf_score: float = Field(description="Fused Reciprocal Rank Fusion score.")
    rerank_score: float | None = Field(
        default=None, description="Cross-encoder score (None if reranking disabled)."
    )
    final_rank: int = Field(description="1-based rank in the final returned list.")

    @property
    def contributor(self) -> str:
        """Which retriever surfaced this chunk highest (smaller rank wins)."""
        if self.dense_rank is not None and self.sparse_rank is not None:
            if self.dense_rank == self.sparse_rank:
                return "both"
            return "dense" if self.dense_rank < self.sparse_rank else "sparse"
        if self.dense_rank is not None:
            return "dense"
        if self.sparse_rank is not None:
            return "sparse"
        return "none"


class RetrievedChunk(BaseModel):
    """A chunk returned by the pipeline, with full metadata and its retrieval trace."""

    chunk: Chunk
    trace: RetrievalTrace

    # -- convenience pass-throughs (keep call sites readable) ---------------
    @property
    def id(self) -> str:
        return self.chunk.id

    @property
    def text(self) -> str:
        return self.chunk.text

    @property
    def source_file(self) -> str:
        return self.chunk.source_file

    @property
    def section_heading(self) -> str | None:
        return self.chunk.section_heading

    @property
    def page_number(self) -> int | None:
        return self.chunk.page_number
