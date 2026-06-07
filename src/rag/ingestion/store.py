"""Persistence: ChromaDB (dense, 1024-d) + rank_bm25 (sparse), kept in sync.

Both indexes are built over the SAME set of chunks. Chunks are added to Chroma
first; the BM25 index is then rebuilt from Chroma's full document set and
pickled to disk, so the two can never drift apart (the BM25 corpus is always
exactly what Chroma holds).
"""

from __future__ import annotations

import pickle
import re
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaClientSettings
from rank_bm25 import BM25Okapi

from rag.config import Settings, get_settings
from rag.ingestion.models import Chunk
from rag.logging_config import get_logger

logger = get_logger(__name__)

_WORD_RE = re.compile(r"\w+", re.UNICODE)


def bm25_tokenize(text: str) -> list[str]:
    """Lowercased word tokens for BM25. Shared by indexing and querying."""
    return _WORD_RE.findall(text.lower())


class HybridStore:
    """ChromaDB dense store + a persisted BM25 sparse index over the same chunks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        persist_dir = Path(self.settings.chroma_persist_dir)
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(persist_dir),
            settings=ChromaClientSettings(anonymized_telemetry=False),
        )
        # Cosine space matches our dedup metric and the embedding model.
        self.collection = self._client.get_or_create_collection(
            name=self.settings.chroma_collection,
            metadata={"hnsw:space": "cosine", "embedding_dim": self.settings.embedding_dim},
        )
        self._bm25_path = persist_dir / "bm25_index.pkl"

    # -- reads --------------------------------------------------------------
    def count(self) -> int:
        return self.collection.count()

    def existing_embeddings(self) -> list[list[float]]:
        """All embeddings currently in the collection (for cross-run dedup)."""
        if self.collection.count() == 0:
            return []
        got = self.collection.get(include=["embeddings"])
        return [list(e) for e in got["embeddings"]]

    # -- writes -------------------------------------------------------------
    def add_chunks(self, chunks: list[Chunk]) -> int:
        """Add chunks to Chroma, then rebuild + persist BM25 from the full corpus."""
        if not chunks:
            return 0
        missing = [c.id for c in chunks if c.embedding is None]
        if missing:
            raise ValueError(f"{len(missing)} chunk(s) have no embedding; embed first.")

        self.collection.add(
            ids=[c.id for c in chunks],
            embeddings=[c.embedding for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[c.to_chroma_metadata() for c in chunks],
        )
        self._rebuild_bm25()
        logger.info(
            "added chunks to store", extra={"added": len(chunks), "total": self.collection.count()}
        )
        return len(chunks)

    def _rebuild_bm25(self) -> None:
        """Rebuild the BM25 index from everything in Chroma and persist it."""
        got = self.collection.get(include=["documents", "metadatas"])
        ids = got["ids"]
        texts = got["documents"]
        metadatas = got["metadatas"]
        tokenized = [bm25_tokenize(t) for t in texts]

        payload = {
            "ids": ids,
            "texts": texts,
            "metadatas": metadatas,
            "tokenized": tokenized,
        }
        with self._bm25_path.open("wb") as fh:
            pickle.dump(payload, fh)
        logger.info("rebuilt BM25 index", extra={"n_docs": len(ids), "path": str(self._bm25_path)})

    def load_bm25_payload(self) -> dict:
        """Load the raw persisted BM25 payload: ids, texts, metadatas, tokenized.

        The retrieval layer uses this so the sparse index is fully self-contained
        (chunk text + metadata travel with the index, no Chroma round-trip needed).
        """
        if not self._bm25_path.exists():
            raise FileNotFoundError(f"No BM25 index at {self._bm25_path}. Run ingestion first.")
        with self._bm25_path.open("rb") as fh:
            return pickle.load(fh)

    def load_bm25(self) -> tuple[BM25Okapi, list[str]]:
        """Load the persisted BM25 index. Returns (index, parallel chunk ids)."""
        payload = self.load_bm25_payload()
        return BM25Okapi(payload["tokenized"]), payload["ids"]

    def reset(self) -> None:
        """Drop the collection and BM25 index (used by `ingest.py --reset`)."""
        self._client.delete_collection(self.settings.chroma_collection)
        self.collection = self._client.get_or_create_collection(
            name=self.settings.chroma_collection,
            metadata={"hnsw:space": "cosine", "embedding_dim": self.settings.embedding_dim},
        )
        self._bm25_path.unlink(missing_ok=True)
        logger.info("store reset")
