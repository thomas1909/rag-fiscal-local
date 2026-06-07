"""HTTP API tests — fully offline.

The heavy retrieval/generation stack is replaced via FastAPI
`dependency_overrides`, so no Ollama, no model download and no Chroma I/O happen
here. The tests still exercise the REAL request/response schema mapping and the
REAL document aggregation — only the I/O boundaries are faked.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rag.api.deps import get_document_service, get_query_service
from rag.api.main import app
from rag.api.service import DocumentService
from rag.config import ChunkStrategy, get_settings
from rag.generation.models import Citation, GroundedAnswer, SentenceCheck
from rag.ingestion.models import Chunk
from rag.retrieval.models import RetrievalTrace, RetrievedChunk


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --- fakes -------------------------------------------------------------------
def _ctx(text: str, marker: int, source: str = "Brochure-IR-2026.pdf", page: int = 53):
    chunk = Chunk(
        id=f"c{marker}",
        text=text,
        source_file=source,
        chunk_index=marker - 1,
        strategy=ChunkStrategy.RECURSIVE,
        token_count=max(1, len(text.split())),
        section_heading="Plafonnement du quotient familial",
        page_number=page,
    )
    trace = RetrievalTrace(
        rrf_score=0.5, rerank_score=8.2, final_rank=marker, dense_rank=marker, sparse_rank=marker
    )
    return RetrievedChunk(chunk=chunk, trace=trace)


class _FakeQueryService:
    """Duck-typed stand-in for QueryService.ask()."""

    def __init__(self, answer: GroundedAnswer, default_backend: str = "qwen3:1.7b-q4_K_M") -> None:
        self._answer = answer
        self._default_backend = default_backend
        self.calls: list[tuple] = []

    def ask(self, question, backend=None, top_k=None):
        self.calls.append((question, backend, top_k))
        return self._answer, (backend or self._default_backend), 12.3


class _FakeCollection:
    def __init__(self, metas):
        self._metas = metas

    def get(self, include=None):
        return {"metadatas": self._metas, "ids": [str(i) for i in range(len(self._metas))]}


class _FakeStore:
    def __init__(self, metas):
        self.collection = _FakeCollection(metas)

    def count(self):
        return len(self.collection._metas)


def _grounded_answer() -> GroundedAnswer:
    ctx = [_ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1)]
    return GroundedAnswer(
        query="Quel est le plafond du quotient familial ?",
        answer="Le plafond est de 1 807 € par demi-part [1].",
        refused=False,
        citations=[
            Citation(marker=1, chunk_id="c1", source_file="Brochure-IR-2026.pdf", page_number=53)
        ],
        sentences=[
            SentenceCheck(
                sentence="Le plafond est de 1 807 € par demi-part [1].",
                cited_markers=[1],
                is_claim=True,
                supported=True,
            )
        ],
        n_claims=1,
        n_supported=1,
        grounding_score=1.0,
        contexts=ctx,
    )


# --- /health -----------------------------------------------------------------
def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_model"] == get_settings().llm_model
    assert body["embedding_model"] == get_settings().embedding_model


# --- /query ------------------------------------------------------------------
def test_query_happy_path(client):
    fake = _FakeQueryService(_grounded_answer())
    app.dependency_overrides[get_query_service] = lambda: fake

    resp = client.post("/query", json={"question": "Quel est le plafond du quotient familial ?"})
    assert resp.status_code == 200
    body = resp.json()

    assert "1 807" in body["answer"]
    assert body["refused"] is False
    assert body["grounding_score"] == 1.0
    assert body["n_claims"] == 1 and body["n_supported"] == 1
    assert body["backend"] == "qwen3:1.7b-q4_K_M"

    assert body["citations"][0]["source_file"] == "Brochure-IR-2026.pdf"
    assert body["citations"][0]["page_number"] == 53
    assert body["sentence_checks"][0]["supported"] is True

    src = body["retrieved_sources"][0]
    assert src["marker"] == 1
    assert src["source_file"] == "Brochure-IR-2026.pdf"
    assert src["rerank_score"] == 8.2
    assert src["trace"] is None  # omitted unless include_trace
    assert "1 807" in src["text"]

    assert body["latency"]["total_ms"] == 12.3
    assert body["thinking"] is None
    # the request was forwarded unchanged
    assert fake.calls == [("Quel est le plafond du quotient familial ?", None, None)]


def test_query_include_trace_and_backend_override(client):
    fake = _FakeQueryService(_grounded_answer())
    app.dependency_overrides[get_query_service] = lambda: fake

    resp = client.post(
        "/query",
        json={
            "question": "plafond",
            "backend": "gpt-oss:120b-cloud",
            "top_k": 3,
            "include_trace": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["backend"] == "gpt-oss:120b-cloud"
    trace = body["retrieved_sources"][0]["trace"]
    assert trace is not None
    assert trace["final_rank"] == 1
    assert trace["rerank_score"] == 8.2
    assert fake.calls == [("plafond", "gpt-oss:120b-cloud", 3)]


def test_query_refusal_passthrough(client):
    refusal = get_settings().refusal_message
    answer = GroundedAnswer(query="question hors-sujet", answer=refusal, refused=True)
    app.dependency_overrides[get_query_service] = lambda: _FakeQueryService(answer)

    resp = client.post("/query", json={"question": "question hors-sujet"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["refused"] is True
    assert body["answer"] == refusal
    assert body["citations"] == []
    assert body["retrieved_sources"] == []
    assert body["grounding_score"] == 1.0


def test_query_rejects_empty_question(client):
    # validation should fire before any service call
    app.dependency_overrides[get_query_service] = lambda: _FakeQueryService(_grounded_answer())
    resp = client.post("/query", json={"question": ""})
    assert resp.status_code == 422


def test_query_backend_unavailable_returns_503(client):
    from rag.generation.llm import LLMError

    class _BrokenService:
        def ask(self, question, backend=None, top_k=None):
            raise LLMError("Ollama unreachable")

    app.dependency_overrides[get_query_service] = lambda: _BrokenService()
    resp = client.post("/query", json={"question": "plafond"})
    assert resp.status_code == 503
    assert "unavailable" in resp.json()["detail"].lower()


# --- /documents --------------------------------------------------------------
def test_documents_aggregates_metadata(client):
    metas = [
        {"source_file": "Brochure-IR-2026.pdf", "token_count": 100, "page_number": 53},
        {"source_file": "Brochure-IR-2026.pdf", "token_count": 120, "page_number": 54},
        {"source_file": "Brochure-IR-2026.pdf", "token_count": 80, "page_number": 53},
        {"source_file": "particuliers_vosdroits_F1419.pdf", "token_count": 60},
    ]
    app.dependency_overrides[get_document_service] = lambda: DocumentService(
        store=_FakeStore(metas)
    )

    resp = client.get("/documents")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_chunks"] == 4
    assert body["total_documents"] == 2

    by_src = {d["source_file"]: d for d in body["documents"]}
    bro = by_src["Brochure-IR-2026.pdf"]
    assert bro["chunk_count"] == 3
    assert bro["page_count"] == 2  # pages 53 and 54 are distinct
    assert bro["total_tokens"] == 300

    fiche = by_src["particuliers_vosdroits_F1419.pdf"]
    assert fiche["chunk_count"] == 1
    assert fiche["page_count"] is None  # no page metadata


def test_documents_empty_index(client):
    app.dependency_overrides[get_document_service] = lambda: DocumentService(store=_FakeStore([]))
    resp = client.get("/documents")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"total_documents": 0, "total_chunks": 0, "documents": []}


# --- CORS --------------------------------------------------------------------
# The HTTP API is browser-consumable; the Next.js front (or any browser app)
# must be able to call it cross-origin. We assert that the standard CORS
# pre-flight + a real cross-origin request both come back with the right
# `Access-Control-Allow-Origin` header echoing the request Origin.
#
# The default allowed origins cover BOTH `localhost` and `127.0.0.1` (see
# `.env.example` and `rag.config.Settings.cors_allowed_origins`): browsers
# treat them as different origins for CORS even when they resolve to the
# same loopback IP, and the dev server can be reached at either.
@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
def test_cors_preflight_echoes_allowed_origin(client, origin):
    resp = client.options(
        "/query",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    # Starlette's CORS middleware answers preflights with 200 and the headers
    # the browser needs to proceed with the real request.
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    # The methods/headers we asked about must be allowed.
    allowed_methods = resp.headers.get("access-control-allow-methods", "").upper()
    assert "POST" in allowed_methods
    allowed_headers = resp.headers.get("access-control-allow-headers", "").lower()
    assert "content-type" in allowed_headers


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
def test_cors_simple_request_sets_allow_origin_header(client, origin):
    resp = client.get("/health", headers={"Origin": origin})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    # Sanity: the liveness body is still there.
    assert resp.json()["status"] == "ok"


def test_cors_rejects_unknown_origin(client):
    """Allow-list is strict: an origin not in `CORS_ALLOWED_ORIGINS` is
    refused by Starlette's CORSMiddleware even on a simple cross-origin
    request (no ACAO echoed)."""
    resp = client.get("/health", headers={"Origin": "http://evil.example"})
    assert resp.status_code == 200  # the route still works server-side
    assert resp.headers.get("access-control-allow-origin") is None
