"""Retrieval: dense (ChromaDB) + sparse (BM25) search, Reciprocal Rank Fusion,
and local cross-encoder reranking, exposed through a single `Retriever`.
"""

from rag.retrieval.dense import DenseRetriever
from rag.retrieval.fusion import FusedCandidate, fuse, rrf_scores
from rag.retrieval.models import RetrievalTrace, RetrievedChunk, ScoredChunk
from rag.retrieval.reranker import (
    CrossEncoderReranker,
    Reranker,
    RerankerError,
    get_reranker,
)
from rag.retrieval.retriever import Retriever
from rag.retrieval.sparse import SparseRetriever

__all__ = [
    "DenseRetriever",
    "SparseRetriever",
    "fuse",
    "rrf_scores",
    "FusedCandidate",
    "RetrievedChunk",
    "RetrievalTrace",
    "ScoredChunk",
    "Reranker",
    "CrossEncoderReranker",
    "RerankerError",
    "get_reranker",
    "Retriever",
]
