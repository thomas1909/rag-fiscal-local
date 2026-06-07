"""The hybrid retrieval pipeline: dense + sparse (in parallel) -> RRF -> rerank.

`Retriever.retrieve(query)` is the single entrypoint. Every returned chunk
carries a `RetrievalTrace` (dense_rank, sparse_rank, rrf_score, rerank_score,
final_rank) so retrieval is fully auditable.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from rag.config import Settings, get_settings
from rag.ingestion.embeddings import Embedder
from rag.ingestion.store import HybridStore
from rag.logging_config import get_logger
from rag.retrieval.dense import DenseRetriever
from rag.retrieval.fusion import FusedCandidate, fuse
from rag.retrieval.models import RetrievalTrace, RetrievedChunk
from rag.retrieval.reranker import Reranker, get_reranker
from rag.retrieval.sparse import SparseRetriever

logger = get_logger(__name__)


class Retriever:
    def __init__(
        self,
        store: HybridStore | None = None,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.store = store or HybridStore(self.settings)
        self.dense = DenseRetriever(self.store, embedder, self.settings)
        self.sparse = SparseRetriever(self.store, self.settings)
        self._reranker = reranker  # lazily resolved to a CrossEncoderReranker if needed

    def _resolve_reranker(self) -> Reranker:
        if self._reranker is None:
            self._reranker = get_reranker(self.settings)
        return self._reranker

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        enable_rerank: bool | None = None,
    ) -> list[RetrievedChunk]:
        final_k = top_k or self.settings.rerank_top_k
        use_rerank = self.settings.enable_rerank if enable_rerank is None else enable_rerank

        # 1+2) Dense and sparse retrieval run concurrently.
        with ThreadPoolExecutor(max_workers=2) as pool:
            dense_future = pool.submit(self.dense.search, query, self.settings.dense_top_k)
            sparse_future = pool.submit(self.sparse.search, query, self.settings.bm25_top_k)
            dense_results = dense_future.result()
            sparse_results = sparse_future.result()

        # 3) Fuse by rank (RRF).
        fused = fuse(dense_results, sparse_results, self.settings.rrf_k)
        if not fused:
            logger.warning("no candidates retrieved", extra={"query_chars": len(query)})
            return []

        # 4) Optionally rerank the fused candidates with the cross-encoder.
        rerank_by_id: dict[str, float] = {}
        if use_rerank:
            reranker = self._resolve_reranker()
            scores = reranker.score(query, [c.chunk.text for c in fused])
            rerank_by_id = {c.chunk.id: s for c, s in zip(fused, scores, strict=True)}
            ordered = sorted(
                fused, key=lambda c: (-rerank_by_id[c.chunk.id], -c.rrf_score, c.chunk.id)
            )
        else:
            ordered = fused  # fuse() already sorts by RRF desc

        # 5) Take final_k and attach the per-chunk trace.
        final = ordered[:final_k]
        results = [
            self._to_retrieved(c, final_rank, rerank_by_id.get(c.chunk.id) if use_rerank else None)
            for final_rank, c in enumerate(final, start=1)
        ]

        logger.info(
            "retrieve complete",
            extra={
                "dense_hits": len(dense_results),
                "sparse_hits": len(sparse_results),
                "fused": len(fused),
                "reranked": use_rerank,
                "returned": len(results),
            },
        )
        return results

    @staticmethod
    def _to_retrieved(
        c: FusedCandidate, final_rank: int, rerank_score: float | None
    ) -> RetrievedChunk:
        return RetrievedChunk(
            chunk=c.chunk,
            trace=RetrievalTrace(
                dense_rank=c.dense_rank,
                dense_score=c.dense_score,
                sparse_rank=c.sparse_rank,
                sparse_score=c.sparse_score,
                rrf_score=c.rrf_score,
                rerank_score=rerank_score,
                final_rank=final_rank,
            ),
        )
