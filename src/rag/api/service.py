"""Runtime wiring for the HTTP API.

Builds and holds the heavy objects (retrieval stack, embedder, per-backend
generators, store) so they are constructed once and reused across requests. All
the real work is delegated to the reused `Retriever` / `GroundedGenerator` /
`HybridStore` — this layer only orchestrates, swaps the generation backend, and
times the call. Retrieval, the reranker and the verifier are never modified and
always run locally; only the generation model can change per request.
"""

from __future__ import annotations

import time
from collections import defaultdict

from rag.api.schemas import DocumentInfo, DocumentsResponse
from rag.config import Settings, get_settings
from rag.generation.generator import GroundedGenerator
from rag.generation.models import GroundedAnswer
from rag.ingestion.embeddings import Embedder, OllamaEmbedder
from rag.ingestion.store import HybridStore
from rag.logging_config import get_logger
from rag.retrieval.retriever import Retriever

logger = get_logger(__name__)


class QueryService:
    """Answers questions over ONE shared local retrieval+verifier stack, with a
    per-backend `GroundedGenerator` cached by model name. Choosing a `backend`
    swaps only the generation model (cf. scripts/compare_backends.py)."""

    def __init__(
        self,
        settings: Settings | None = None,
        retriever: Retriever | None = None,
        embedder: Embedder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        # Shared, backend-independent and fully local.
        self.retriever = retriever or Retriever(settings=self.settings)
        self.embedder = embedder or OllamaEmbedder(self.settings)
        self._generators: dict[str, GroundedGenerator] = {}

    def _generator_for(self, model: str) -> GroundedGenerator:
        gen = self._generators.get(model)
        if gen is None:
            settings = (
                self.settings
                if model == self.settings.llm_model
                else self.settings.model_copy(update={"llm_model": model})
            )
            gen = GroundedGenerator(
                retriever=self.retriever, embedder=self.embedder, settings=settings
            )
            self._generators[model] = gen
        return gen

    def ask(
        self, question: str, backend: str | None = None, top_k: int | None = None
    ) -> tuple[GroundedAnswer, str, float]:
        """Run retrieve -> generate -> verify. Returns (answer, model_used, total_ms)."""
        model = backend or self.settings.llm_model
        gen = self._generator_for(model)
        t0 = time.perf_counter()
        answer = gen.answer(question, top_k=top_k)
        total_ms = (time.perf_counter() - t0) * 1000.0
        logger.info(
            "api query answered",
            extra={
                "backend": model,
                "top_k": top_k,
                "grounding_score": round(answer.grounding_score, 3),
                "refused": answer.refused,
                "total_ms": round(total_ms, 1),
            },
        )
        return answer, model, total_ms


class DocumentService:
    """Reports what is currently indexed, straight from the store's metadata."""

    def __init__(self, store: HybridStore | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.store = store if store is not None else HybridStore(self.settings)

    def list_documents(self) -> DocumentsResponse:
        total = self.store.count()
        if total == 0:
            return DocumentsResponse(total_documents=0, total_chunks=0, documents=[])
        got = self.store.collection.get(include=["metadatas"])
        metadatas = got.get("metadatas") or []
        docs = aggregate_documents(metadatas)
        return DocumentsResponse(total_documents=len(docs), total_chunks=total, documents=docs)


def aggregate_documents(metadatas: list[dict]) -> list[DocumentInfo]:
    """Group flat chunk metadata by source file into per-document counts."""
    chunk_counts: dict[str, int] = defaultdict(int)
    token_totals: dict[str, int] = defaultdict(int)
    pages: dict[str, set[int]] = defaultdict(set)
    for meta in metadatas:
        src = str(meta.get("source_file", "unknown"))
        chunk_counts[src] += 1
        token_totals[src] += int(meta.get("token_count", 0) or 0)
        page = meta.get("page_number")
        if page is not None:
            pages[src].add(int(page))
    return [
        DocumentInfo(
            source_file=src,
            chunk_count=chunk_counts[src],
            total_tokens=token_totals[src],
            page_count=(len(pages[src]) if pages[src] else None),
        )
        for src in sorted(chunk_counts)
    ]
