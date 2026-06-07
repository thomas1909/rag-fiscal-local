"""FastAPI dependency providers.

Lazy, process-wide singletons so the heavy retrieval stack is built exactly
once (on first use), not per request. Tests swap these out through
`app.dependency_overrides`, so the real services (and Ollama/Chroma) are never
touched in the suite.
"""

from __future__ import annotations

from functools import lru_cache

from rag.api.service import DocumentService, QueryService


@lru_cache(maxsize=1)
def get_query_service() -> QueryService:
    return QueryService()


@lru_cache(maxsize=1)
def get_document_service() -> DocumentService:
    return DocumentService()
