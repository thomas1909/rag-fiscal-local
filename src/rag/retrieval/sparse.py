"""Sparse (lexical) retrieval over the rank_bm25 index built at ingestion.

BM25 catches exact tokens that dense embeddings blur over — identifiers, error
codes, env var names, statute numbers. The query is tokenized with the SAME
tokenizer used to build the index (`bm25_tokenize`) so scoring is consistent.

Only chunks with a positive score (at least one query term overlap) are
returned; zero-overlap chunks are pure noise and would otherwise pollute the
RRF fusion with spurious ranks.
"""

from __future__ import annotations

import numpy as np

from rag.config import Settings, get_settings
from rag.ingestion.models import Chunk
from rag.ingestion.store import HybridStore, bm25_tokenize
from rag.logging_config import get_logger
from rag.retrieval.models import ScoredChunk

logger = get_logger(__name__)


class SparseRetriever:
    def __init__(self, store: HybridStore | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.store = store or HybridStore(self.settings)
        self._loaded = False
        self._bm25 = None
        self._ids: list[str] = []
        self._texts: list[str] = []
        self._metadatas: list[dict] = []

    def _ensure_loaded(self) -> None:
        """Lazily load + cache the persisted BM25 artifact (a point-in-time snapshot)."""
        if self._loaded:
            return
        from rank_bm25 import BM25Okapi

        payload = self.store.load_bm25_payload()
        self._bm25 = BM25Okapi(payload["tokenized"])
        self._ids = payload["ids"]
        self._texts = payload["texts"]
        self._metadatas = payload["metadatas"]
        self._loaded = True
        logger.info("loaded BM25 index", extra={"n_docs": len(self._ids)})

    def search(self, query: str, top_k: int | None = None) -> list[ScoredChunk]:
        top_k = top_k or self.settings.bm25_top_k
        self._ensure_loaded()
        if not self._ids:
            return []

        tokens = bm25_tokenize(query)
        if not tokens:
            return []

        scores = self._bm25.get_scores(tokens)
        # Rank by score desc; keep only positive (term-overlapping) hits.
        order = np.argsort(scores)[::-1][:top_k]
        scored: list[ScoredChunk] = []
        for rank, idx in enumerate(order, start=1):
            score = float(scores[idx])
            if score <= 0.0:
                break  # argsort is descending, so the rest are zero too
            chunk = Chunk.from_store(self._ids[idx], self._texts[idx], self._metadatas[idx])
            scored.append(ScoredChunk(chunk=chunk, score=score, rank=rank))

        logger.info("sparse search", extra={"tokens": len(tokens), "hits": len(scored)})
        return scored
