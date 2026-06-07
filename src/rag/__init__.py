"""rag — fully-local Retrieval-Augmented Generation over internal documentation.

Pipeline (implemented incrementally in later steps):
    ingestion  -> chunk + embed documents into ChromaDB and a BM25 index
    retrieval  -> dense + sparse search, fused with Reciprocal Rank Fusion,
                  then reranked by a local cross-encoder
    generation -> grounded answers with verified inline citations
    evaluation -> retrieval + answer-quality metrics
    api        -> FastAPI surface
"""

__version__ = "0.1.0"
