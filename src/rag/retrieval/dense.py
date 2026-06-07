"""Dense (semantic) retrieval: embed the query with mxbai-embed-large and pull
the nearest chunks from ChromaDB by cosine similarity.

The query is prefixed with the model's retrieval instruction (config
`query_prompt_prefix`) because mxbai-embed-large is asymmetric — documents are
embedded bare at ingestion, queries get the prompt. Distances returned by Chroma
in cosine space are converted back to similarities (similarity = 1 - distance).
"""

from __future__ import annotations

from rag.config import Settings, get_settings
from rag.ingestion.embeddings import Embedder, OllamaEmbedder
from rag.ingestion.models import Chunk
from rag.ingestion.store import HybridStore
from rag.logging_config import get_logger
from rag.retrieval.models import ScoredChunk

logger = get_logger(__name__)


class DenseRetriever:
    def __init__(
        self,
        store: HybridStore | None = None,
        embedder: Embedder | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.store = store or HybridStore(self.settings)
        self.embedder = embedder or OllamaEmbedder(self.settings)

    def search(self, query: str, top_k: int | None = None) -> list[ScoredChunk]:
        top_k = top_k or self.settings.dense_top_k
        count = self.store.count()
        if count == 0:
            logger.warning("dense search on empty collection")
            return []

        prefixed = f"{self.settings.query_prompt_prefix}{query}"
        query_embedding = self.embedder.embed_query(prefixed)

        result = self.store.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )

        ids = result["ids"][0]
        documents = result["documents"][0]
        metadatas = result["metadatas"][0]
        distances = result["distances"][0]

        scored: list[ScoredChunk] = []
        for rank, (cid, text, meta, dist) in enumerate(
            zip(ids, documents, metadatas, distances, strict=True), start=1
        ):
            chunk = Chunk.from_store(cid, text, meta)
            similarity = 1.0 - float(dist)  # cosine space: distance = 1 - cosine_sim
            scored.append(ScoredChunk(chunk=chunk, score=similarity, rank=rank))

        logger.info("dense search", extra={"query_chars": len(query), "hits": len(scored)})
        return scored
