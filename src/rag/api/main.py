"""FastAPI application: the production HTTP surface for the local tax RAG.

Endpoints:
    GET  /health      liveness + the active models
    POST /query       grounded, cited French answer + the verification report
    GET  /documents   indexed source files with chunk / page / token counts

The heavy lifting — hybrid retrieval, cross-encoder rerank, grounded generation,
and the deterministic verifier — is REUSED unchanged from the `rag.*` packages.
This module only wires them to HTTP and shapes the JSON contract (see
`rag.api.schemas` / `rag.api.service`).

Ingestion is intentionally NOT exposed over HTTP: it mutates the shared index,
needs Ollama, and is long-running, so an unauthenticated POST /ingest would be
risky. It stays a CLI operation (`scripts/ingest.py`); see HANDOFF.md "future
work".

Run locally:
    uvicorn rag.api.main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rag.api.deps import get_document_service, get_query_service
from rag.api.schemas import (
    DocumentsResponse,
    QueryRequest,
    QueryResponse,
    build_query_response,
)
from rag.api.service import DocumentService, QueryService
from rag.config import get_settings
from rag.generation.llm import LLMError
from rag.ingestion.embeddings import EmbeddingError
from rag.logging_config import configure_logging, get_logger
from rag.retrieval.reranker import RerankerError

logger = get_logger(__name__)

# A failure in any of these means a local/cloud backend is unreachable, not a bug
# in the request — surface it as 503 rather than a 500 stack trace.
_BACKEND_ERRORS = (LLMError, EmbeddingError, RerankerError)

_TAGS_METADATA = [
    {"name": "ops", "description": "Operational / health endpoints."},
    {
        "name": "rag",
        "description": "Retrieval-augmented question answering over the French tax corpus.",
    },
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info(
        "starting api",
        extra={
            "llm_model": settings.llm_model,
            "embedding_model": settings.embedding_model,
            "ollama_base_url": settings.ollama_base_url,
        },
    )
    yield
    logger.info("shutting down api")


app = FastAPI(
    title="Local RAG — French tax documentation",
    version="0.2.0",
    summary="Hybrid retrieval + RRF + cross-encoder rerank + grounded, verified "
    "French generation. Fully local (optional cloud generation backend).",
    openapi_tags=_TAGS_METADATA,
    lifespan=lifespan,
)

# CORS — the HTTP API is browser-consumable. The allowed origins come from
# settings (env var CORS_ALLOWED_ORIGINS, comma-separated; default
# http://localhost:3000 — the Next.js dev server). Only the router-level
# CORS check is added; the API itself is unchanged. The pre-flight response
# sets `Access-Control-Allow-Origin: <origin>` and friends automatically.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class HealthResponse(BaseModel):
    status: str
    llm_model: str
    embedding_model: str


@app.get("/health", response_model=HealthResponse, tags=["ops"])
def health() -> HealthResponse:
    """Liveness probe. Does not verify Ollama connectivity (see scripts/check_ollama.py)."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
    )


@app.post("/query", response_model=QueryResponse, tags=["rag"])
def query(
    req: QueryRequest,
    service: Annotated[QueryService, Depends(get_query_service)],
) -> QueryResponse:
    """Answer a French question with inline [n] citations and a grounding report.

    Pipeline (all reused unchanged): hybrid retrieve -> cross-encoder rerank ->
    grounded generation -> deterministic verification. `backend` swaps only the
    generation model; retrieval and the verifier stay local.
    """
    try:
        answer, backend_used, total_ms = service.ask(
            question=req.question, backend=req.backend, top_k=req.top_k
        )
    except _BACKEND_ERRORS as exc:
        raise HTTPException(
            status_code=503, detail=f"Generation/retrieval backend unavailable: {exc}"
        ) from exc
    return build_query_response(answer, backend_used, total_ms, req.include_trace)


@app.get("/documents", response_model=DocumentsResponse, tags=["rag"])
def documents(
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentsResponse:
    """List the indexed source files with their chunk, page and token counts."""
    return service.list_documents()
