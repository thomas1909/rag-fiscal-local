"""End-to-end ingestion orchestration.

    load -> save processed copy -> chunk -> embed -> dedup -> store (Chroma + BM25)

Each stage is a separately-tested unit; this module just wires them together
and produces an `IngestReport` for the CLI to print.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from rag.config import ChunkStrategy, Settings, get_settings
from rag.ingestion.chunking import chunk_documents
from rag.ingestion.dedup import deduplicate
from rag.ingestion.embeddings import (
    ContextLengthError,
    Embedder,
    OllamaEmbedder,
    UnembeddableInputError,
)
from rag.ingestion.loaders import load_dir, save_processed
from rag.ingestion.models import Chunk
from rag.ingestion.store import HybridStore
from rag.ingestion.tokenizer import count_tokens, split_by_tokens
from rag.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class IngestReport:
    strategy: ChunkStrategy
    documents: int = 0
    chunks_produced: int = 0
    duplicates_skipped: int = 0
    chunks_stored: int = 0
    max_token_count: int = 0
    context_resplits: int = 0  # extra chunks created when Ollama rejected an over-context chunk
    dropped_unembeddable: int = 0  # chunks bge-m3 could not embed (persistent 500 / NaN), dropped
    dropped_chunks: list[dict] = field(default_factory=list)  # identifiers of the dropped chunks
    chunks_per_strategy: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "strategy": self.strategy.value,
            "documents": self.documents,
            "chunks_produced": self.chunks_produced,
            "duplicates_skipped": self.duplicates_skipped,
            "chunks_stored": self.chunks_stored,
            "max_token_count": self.max_token_count,
            "context_resplits": self.context_resplits,
            "dropped_unembeddable": self.dropped_unembeddable,
            "dropped_chunks": self.dropped_chunks,
            "chunks_per_strategy": self.chunks_per_strategy,
        }


def _embed_chunks(
    chunks: list[Chunk], embedder: Embedder, settings: Settings, dropped: list[Chunk]
) -> list[Chunk]:
    """Embed every chunk, resiliently handling two failure modes by bisecting the
    offending batch: (1) a context-length rejection -> split the chunk smaller;
    (2) a persistent 5xx (bge-m3 can't embed the text, e.g. a NaN vector) -> DROP
    the chunk and append it to `dropped`. Returns the surviving chunks with
    `.embedding` set. Batching is preserved for speed; only failing batches are
    bisected."""
    result: list[Chunk] = []
    bs = settings.embedding_batch_size
    for start in range(0, len(chunks), bs):
        result.extend(_embed_group(chunks[start : start + bs], embedder, settings, dropped))
    return result


def _embed_group(
    group: list[Chunk], embedder: Embedder, settings: Settings, dropped: list[Chunk]
) -> list[Chunk]:
    """Embed a group; on a context-length rejection split the offending chunk
    smaller, and on a persistent server 5xx bisect to isolate then DROP the
    chunk(s) bge-m3 cannot embed (recorded in `dropped`)."""
    if not group:
        return []
    try:
        vectors = embedder.embed([c.text for c in group])
    except ContextLengthError:
        if len(group) == 1:
            return _split_and_embed(group[0], embedder, settings, dropped)
        mid = len(group) // 2
        return _embed_group(group[:mid], embedder, settings, dropped) + _embed_group(
            group[mid:], embedder, settings, dropped
        )
    except UnembeddableInputError:
        # Persistent 5xx survived all retries => deterministic. Bisect to pin the
        # single culprit, then drop it: it has no vector and can't be indexed.
        if len(group) == 1:
            chunk = group[0]
            logger.warning(
                "dropping unembeddable chunk",
                extra={
                    "reason": "NaN embedding from bge-m3 (persistent /api/embed 500)",
                    "chunk_index": chunk.chunk_index,
                    "source_file": chunk.source_file,
                    "page_number": chunk.page_number,
                    "section_heading": chunk.section_heading,
                    "chunk_id": chunk.id,
                    "token_count": chunk.token_count,
                },
            )
            dropped.append(chunk)
            return []
        mid = len(group) // 2
        return _embed_group(group[:mid], embedder, settings, dropped) + _embed_group(
            group[mid:], embedder, settings, dropped
        )
    for chunk, vec in zip(group, vectors, strict=True):
        chunk.embedding = vec
    return group


def _split_and_embed(
    chunk: Chunk, embedder: Embedder, settings: Settings, dropped: list[Chunk]
) -> list[Chunk]:
    """Halve an over-context chunk by REAL tokens into sub-chunks and embed them.

    Reacts to Ollama's ground-truth verdict: no external tokenizer perfectly
    predicts llama.cpp's, so when Ollama says a ~cap-sized chunk is still too long
    (dense/numeric French tables), we split it smaller and retry, recursively.
    """
    budget = max(1, chunk.token_count // 2)
    pieces = split_by_tokens(chunk.text, budget)
    if len(pieces) <= 1:
        raise ContextLengthError(f"Chunk {chunk.id} cannot be split below Ollama's context window.")
    logger.warning(
        "re-splitting over-context chunk",
        extra={
            "chunk_id": chunk.id,
            "source_file": chunk.source_file,
            "from_tokens": chunk.token_count,
            "into_pieces": len(pieces),
        },
    )
    subchunks = [
        Chunk(
            id=Chunk.make_id(chunk.source_file, chunk.chunk_index, text),
            text=text,
            source_file=chunk.source_file,
            chunk_index=chunk.chunk_index,
            strategy=chunk.strategy,
            token_count=count_tokens(text),
            section_heading=chunk.section_heading,
            page_number=chunk.page_number,
        )
        for text in pieces
    ]
    return _embed_group(subchunks, embedder, settings, dropped)


def ingest_path(
    root: Path,
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    store: HybridStore | None = None,
    strategy: ChunkStrategy | None = None,
    persist_processed: bool = True,
) -> IngestReport:
    """Ingest every supported file under `root`. Returns an IngestReport."""
    settings = settings or get_settings()
    embedder = embedder or OllamaEmbedder(settings)
    store = store or HybridStore(settings)
    strategy = strategy or settings.chunk_strategy

    # 1) Load + keep a processed copy for re-indexing without re-upload.
    docs = load_dir(Path(root))
    if persist_processed:
        for doc in docs:
            save_processed(doc)

    report = IngestReport(strategy=strategy, documents=len(docs))
    if not docs:
        logger.warning("no supported documents found", extra={"root": str(root)})
        return report

    # 2) Chunk (cap-enforced inside the chunker).
    chunks = chunk_documents(docs, settings, embedder, strategy)
    if not chunks:
        return report

    # 3) Embed (resilient: splits over-context chunks; drops any chunk bge-m3
    #    cannot embed, e.g. a NaN-producing degenerate table, without aborting).
    n_before = len(chunks)
    dropped: list[Chunk] = []
    chunks = _embed_chunks(chunks, embedder, settings, dropped)
    # final = original + resplit_additions - dropped, so resplits is recovered as:
    report.context_resplits = len(chunks) + len(dropped) - n_before
    report.dropped_unembeddable = len(dropped)
    report.dropped_chunks = [
        {
            "chunk_index": c.chunk_index,
            "source_file": c.source_file,
            "page_number": c.page_number,
            "section_heading": c.section_heading,
            "chunk_id": c.id,
        }
        for c in dropped
    ]
    if dropped:
        logger.warning(
            "ingest dropped unembeddable chunks (bge-m3 NaN / persistent 500)",
            extra={"dropped_unembeddable": len(dropped), "dropped_chunks": report.dropped_chunks},
        )
    report.chunks_produced = len(chunks)
    report.max_token_count = max((c.token_count for c in chunks), default=0)

    # 4) Deduplicate (against this run AND anything already in the store).
    kept, skipped = deduplicate(
        chunks,
        threshold=settings.dedup_similarity_threshold,
        existing_embeddings=store.existing_embeddings(),
    )
    report.duplicates_skipped = len(skipped)

    # 5) Store in Chroma + BM25 (kept in sync).
    report.chunks_stored = store.add_chunks(kept)
    report.chunks_per_strategy = dict(Counter(c.strategy.value for c in kept))

    logger.info("ingestion complete", extra=report.as_dict())
    return report
