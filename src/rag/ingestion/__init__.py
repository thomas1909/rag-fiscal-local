"""Document ingestion: loading, token-aware chunking (<= MAX_CHUNK_TOKENS),
embedding via Ollama, deduplication, and indexing into ChromaDB + BM25.
"""

from rag.ingestion.chunking import chunk_document, chunk_documents
from rag.ingestion.dedup import cosine_similarity, deduplicate
from rag.ingestion.embeddings import (
    ContextLengthError,
    Embedder,
    EmbeddingError,
    OllamaEmbedder,
)
from rag.ingestion.loaders import load_dir, load_file, load_processed, save_processed
from rag.ingestion.models import Chunk, ChunkStrategy, Document, Section
from rag.ingestion.pipeline import IngestReport, ingest_path
from rag.ingestion.store import HybridStore, bm25_tokenize

__all__ = [
    "chunk_document",
    "chunk_documents",
    "cosine_similarity",
    "deduplicate",
    "Embedder",
    "EmbeddingError",
    "ContextLengthError",
    "OllamaEmbedder",
    "load_dir",
    "load_file",
    "load_processed",
    "save_processed",
    "Chunk",
    "ChunkStrategy",
    "Document",
    "Section",
    "IngestReport",
    "ingest_path",
    "HybridStore",
    "bm25_tokenize",
]
