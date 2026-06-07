"""Pydantic models for the ingestion pipeline.

Flow of data:
    raw file  --loader-->  Document (normalized plaintext + Sections)
    Document  --chunker--> list[Chunk]  (each <= MAX_CHUNK_TOKENS)
    Chunk     --embedder-> Chunk.embedding
    Chunk     --store----> ChromaDB + BM25

`ChunkStrategy` is defined in `rag.config` (it is also a configurable setting),
and re-exported here for convenience.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt

from rag.config import ChunkStrategy

__all__ = ["ChunkStrategy", "Section", "Document", "Chunk"]


class Section(BaseModel):
    """A contiguous span of a document under a single heading / page.

    Sections are the unit the chunkers operate on, so heading and page metadata
    propagate naturally to every chunk derived from them.
    """

    text: str
    heading: str | None = None
    page_number: int | None = None  # 1-based; set for PDFs, None otherwise

    def is_empty(self) -> bool:
        return not self.text.strip()


class Document(BaseModel):
    """A loaded, normalized source document."""

    source_file: str = Field(description="Source path, relative to the raw dir when possible.")
    content_type: str = Field(description="Normalized extension: md | txt | html | pdf.")
    text: str = Field(description="Full normalized plaintext (sections joined).")
    sections: list[Section] = Field(default_factory=list)
    metadata: dict[str, str | int] = Field(default_factory=dict)

    @property
    def doc_id(self) -> str:
        """Stable id derived from the source path."""
        return hashlib.sha1(self.source_file.encode("utf-8")).hexdigest()[:16]

    @property
    def stem(self) -> str:
        return Path(self.source_file).stem


class Chunk(BaseModel):
    """A retrieval unit. Guaranteed <= MAX_CHUNK_TOKENS by the chunking layer."""

    id: str = Field(description="Deterministic, content-addressed id (stable across re-ingest).")
    text: str
    source_file: str
    chunk_index: NonNegativeInt
    strategy: ChunkStrategy
    token_count: PositiveInt
    section_heading: str | None = None
    page_number: int | None = None
    embedding: list[float] | None = Field(default=None, repr=False)

    @staticmethod
    def make_id(source_file: str, chunk_index: int, text: str) -> str:
        """Content-addressed id: same (file, index, text) => same id across runs."""
        h = hashlib.sha1(f"{source_file}::{chunk_index}::{text}".encode()).hexdigest()
        return f"{Path(source_file).stem}-{chunk_index}-{h[:10]}"

    @classmethod
    def from_store(cls, id: str, text: str, metadata: dict[str, object]) -> Chunk:
        """Reconstruct a Chunk from what the store persists (inverse of
        `to_chroma_metadata`). Used by the retrieval layer; embedding is omitted."""
        return cls(
            id=id,
            text=text,
            source_file=str(metadata["source_file"]),
            chunk_index=int(metadata["chunk_index"]),  # type: ignore[arg-type]
            strategy=ChunkStrategy(metadata["strategy"]),
            token_count=int(metadata["token_count"]),  # type: ignore[arg-type]
            section_heading=metadata.get("section_heading"),  # type: ignore[arg-type]
            page_number=metadata.get("page_number"),  # type: ignore[arg-type]
        )

    def to_chroma_metadata(self) -> dict[str, str | int]:
        """Flatten to Chroma-compatible metadata (scalars only, no None)."""
        meta: dict[str, str | int] = {
            "source_file": self.source_file,
            "chunk_index": self.chunk_index,
            "strategy": self.strategy.value,
            "token_count": self.token_count,
        }
        if self.section_heading is not None:
            meta["section_heading"] = self.section_heading
        if self.page_number is not None:
            meta["page_number"] = self.page_number
        return meta
