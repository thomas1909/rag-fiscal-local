"""Chunking strategies — all hard-capped at MAX_CHUNK_TOKENS.

Three switchable strategies (selected via `Settings.chunk_strategy`):

  fixed      Token-based fixed-size windows with overlap (ignores structure).
  recursive  Split by section headers; if a section exceeds the cap, recursively
             split it on paragraph/sentence/word boundaries, then token-split as
             a last resort.
  semantic   Group consecutive sentences while they stay on-topic (cosine
             similarity of adjacent sentence embeddings >= threshold) and under
             the cap.

Whatever a strategy produces, `_finalize()` runs a final token-cap pass so the
512-token embedding window can NEVER be exceeded — this is the safety net the
invariant test relies on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from rag.config import ChunkStrategy, Settings, get_settings
from rag.ingestion.embeddings import Embedder, OllamaEmbedder
from rag.ingestion.models import Chunk, Document
from rag.ingestion.tokenizer import count_tokens, split_by_tokens
from rag.logging_config import get_logger

logger = get_logger(__name__)

# Separators tried in order by the recursive splitter (coarse -> fine).
_RECURSIVE_SEPARATORS = ["\n\n", "\n", ". ", " "]
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass
class _Piece:
    """Intermediate chunk text plus the section metadata it inherits."""

    text: str
    heading: str | None
    page_number: int | None


# ---------------------------------------------------------------------------
# Strategy: fixed-size with overlap
# ---------------------------------------------------------------------------
def _fixed_pieces(doc: Document, cap: int, overlap: int) -> list[_Piece]:
    pieces: list[_Piece] = []
    for section in doc.sections:
        for text in split_by_tokens(section.text, cap, overlap):
            pieces.append(_Piece(text, section.heading, section.page_number))
    return pieces


# ---------------------------------------------------------------------------
# Strategy: recursive split by structure
# ---------------------------------------------------------------------------
def _recursive_split(text: str, cap: int, overlap: int, separators: list[str]) -> list[str]:
    if count_tokens(text) <= cap:
        return [text]
    if not separators:
        return split_by_tokens(text, cap, overlap)

    sep, *rest = separators
    parts = [p for p in text.split(sep) if p.strip()]
    if len(parts) == 1:  # separator absent -> go finer
        return _recursive_split(text, cap, overlap, rest)

    # Resolve any oversize part with finer separators, carrying each piece's token
    # count so the merge never re-tokenizes the growing candidate (that was O(n^2)
    # tokenizer calls — pathologically slow with the real WordPiece tokenizer).
    resolved: list[tuple[str, int]] = []
    for part in parts:
        pt = count_tokens(part)
        if pt <= cap:
            resolved.append((part, pt))
        else:
            resolved.extend(
                (sub, count_tokens(sub)) for sub in _recursive_split(part, cap, overlap, rest)
            )

    # Greedy merge using additive token counts (+1 per separator as a safe upper
    # bound). This is approximate, but the exact cap is re-enforced losslessly in
    # _finalize(), so no chunk can slip over the real window.
    merged: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for piece, pt in resolved:
        added = pt + (1 if current else 0)
        if current and current_tokens + added > cap:
            merged.append(sep.join(current))
            current, current_tokens = [piece], pt
        else:
            current.append(piece)
            current_tokens += added
    if current:
        merged.append(sep.join(current))
    return merged


def _recursive_pieces(doc: Document, cap: int, overlap: int) -> list[_Piece]:
    pieces: list[_Piece] = []
    for section in doc.sections:
        for text in _recursive_split(section.text, cap, overlap, _RECURSIVE_SEPARATORS):
            pieces.append(_Piece(text, section.heading, section.page_number))
    return pieces


# ---------------------------------------------------------------------------
# Strategy: semantic (topic boundaries via embedding similarity)
# ---------------------------------------------------------------------------
def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text) if s.strip()]


def _semantic_pieces(doc: Document, cap: int, threshold: float, embedder: Embedder) -> list[_Piece]:
    pieces: list[_Piece] = []
    for section in doc.sections:
        sentences = _split_sentences(section.text)
        if len(sentences) <= 1:
            pieces.append(_Piece(section.text, section.heading, section.page_number))
            continue

        vectors = embedder.embed(sentences)
        norms = [np.asarray(v, dtype=np.float32) for v in vectors]

        group = [sentences[0]]
        for i in range(1, len(sentences)):
            sim = _cosine(norms[i - 1], norms[i])
            candidate = " ".join(group + [sentences[i]])
            # Break on a topic shift OR when the cap would be exceeded.
            if sim < threshold or count_tokens(candidate) > cap:
                pieces.append(_Piece(" ".join(group), section.heading, section.page_number))
                group = [sentences[i]]
            else:
                group.append(sentences[i])
        if group:
            pieces.append(_Piece(" ".join(group), section.heading, section.page_number))
    return pieces


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


# ---------------------------------------------------------------------------
# Finalize: enforce the token cap and build Chunk models
# ---------------------------------------------------------------------------
def _finalize(
    pieces: list[_Piece], doc: Document, strategy: ChunkStrategy, cap: int, overlap: int
) -> list[Chunk]:
    chunks: list[Chunk] = []
    idx = 0
    for piece in pieces:
        # Safety net: guarantees token_count <= cap regardless of strategy.
        for text in split_by_tokens(piece.text, cap, overlap):
            tc = count_tokens(text)
            if tc > cap:  # should be impossible; assert the invariant loudly
                raise AssertionError(f"chunk exceeded cap after finalize: {tc} > {cap}")
            chunks.append(
                Chunk(
                    id=Chunk.make_id(doc.source_file, idx, text),
                    text=text,
                    source_file=doc.source_file,
                    chunk_index=idx,
                    strategy=strategy,
                    token_count=tc,
                    section_heading=piece.heading,
                    page_number=piece.page_number,
                )
            )
            idx += 1
    return chunks


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def chunk_document(
    doc: Document,
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    strategy: ChunkStrategy | None = None,
) -> list[Chunk]:
    """Chunk a single document with the configured (or overridden) strategy."""
    settings = settings or get_settings()
    strategy = strategy or settings.chunk_strategy
    cap = settings.max_chunk_tokens
    overlap = settings.chunk_overlap_tokens

    if strategy == ChunkStrategy.FIXED:
        pieces = _fixed_pieces(doc, cap, overlap)
    elif strategy == ChunkStrategy.RECURSIVE:
        pieces = _recursive_pieces(doc, cap, overlap)
    elif strategy == ChunkStrategy.SEMANTIC:
        embedder = embedder or OllamaEmbedder(settings)
        pieces = _semantic_pieces(doc, cap, settings.semantic_breakpoint_threshold, embedder)
    else:  # pragma: no cover - enum is exhaustive
        raise ValueError(f"Unknown chunk strategy: {strategy}")

    chunks = _finalize(pieces, doc, strategy, cap, overlap)
    logger.info(
        "chunked document",
        extra={
            "source_file": doc.source_file,
            "strategy": strategy.value,
            "n_chunks": len(chunks),
            "max_token_count": max((c.token_count for c in chunks), default=0),
        },
    )
    return chunks


def chunk_documents(
    docs: list[Document],
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    strategy: ChunkStrategy | None = None,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        chunks.extend(chunk_document(doc, settings, embedder, strategy))
    return chunks
