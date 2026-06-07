"""Near-duplicate detection via cosine similarity.

Chunks whose embedding is too similar (cosine > threshold) to one already
accepted are dropped before insertion, so the index doesn't fill up with
boilerplate (shared headers/footers, copy-pasted sections, etc.).
"""

from __future__ import annotations

import numpy as np

from rag.ingestion.models import Chunk
from rag.logging_config import get_logger

logger = get_logger(__name__)


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def cosine_similarity(a: list[float], b: list[float]) -> float:
    va, vb = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


def deduplicate(
    chunks: list[Chunk],
    threshold: float,
    existing_embeddings: list[list[float]] | None = None,
) -> tuple[list[Chunk], list[Chunk]]:
    """Split `chunks` into (kept, skipped).

    A chunk is skipped if its embedding has cosine similarity > `threshold` with
    any already-accepted chunk OR any vector in `existing_embeddings` (vectors
    already present in the store from a previous run). Order is preserved.

    Every chunk in `chunks` must have `.embedding` set.
    """
    kept: list[Chunk] = []
    skipped: list[Chunk] = []

    accepted = (
        _normalize(np.asarray(existing_embeddings, dtype=np.float32))
        if existing_embeddings
        else np.empty((0, 0), dtype=np.float32)
    )

    for chunk in chunks:
        if chunk.embedding is None:
            raise ValueError(f"Chunk {chunk.id} has no embedding; embed before dedup.")
        vec = _normalize(np.asarray([chunk.embedding], dtype=np.float32))  # (1, d)

        is_dup = False
        if accepted.size:
            sims = accepted @ vec[0]
            if float(sims.max()) > threshold:
                is_dup = True

        if is_dup:
            skipped.append(chunk)
            logger.debug("skipped near-duplicate", extra={"chunk_id": chunk.id})
        else:
            kept.append(chunk)
            accepted = vec if not accepted.size else np.vstack([accepted, vec])

    if skipped:
        logger.info(
            "deduplication complete",
            extra={"kept": len(kept), "skipped": len(skipped), "threshold": threshold},
        )
    return kept, skipped
