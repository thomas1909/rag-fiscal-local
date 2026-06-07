"""Dashboard tests — fully offline.

The HTTP client is exercised against an `httpx.MockTransport` (no network, no
running API). The Streamlit app is smoke-tested with Streamlit's own `AppTest`
runtime, with the client monkeypatched to a fake — so it renders a full answer
without any I/O. The whole RAG stack is untouched.
"""

from __future__ import annotations

import json

import httpx
import pytest

from rag.dashboard.api_client import (
    DEFAULT_API_URL,
    ApiError,
    RagApiClient,
    default_api_url,
)


def _client(handler) -> RagApiClient:
    return RagApiClient(base_url="http://test", transport=httpx.MockTransport(handler))


# --- happy paths -------------------------------------------------------------
def test_health_returns_json():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/health"
        return httpx.Response(
            200,
            json={"status": "ok", "llm_model": "qwen3:1.7b-q4_K_M", "embedding_model": "bge-m3"},
        )

    body = _client(handler).health()
    assert body["status"] == "ok"
    assert body["llm_model"] == "qwen3:1.7b-q4_K_M"


def test_documents_returns_json():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/documents"
        return httpx.Response(200, json={"total_documents": 15, "total_chunks": 1884})

    body = _client(handler).documents()
    assert body["total_chunks"] == 1884


def test_query_sends_all_optional_fields():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"answer": "ok"})

    _client(handler).query("plafond", backend="gpt-oss:120b-cloud", top_k=3, include_trace=True)
    assert seen["path"] == "/query"
    assert seen["body"] == {
        "question": "plafond",
        "include_trace": True,
        "backend": "gpt-oss:120b-cloud",
        "top_k": 3,
    }


def test_query_omits_unset_optional_fields():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={})

    _client(handler).query("q")
    # backend / top_k omitted so the server uses its own defaults.
    assert seen["body"] == {"question": "q", "include_trace": False}


# --- error mapping -----------------------------------------------------------
def test_503_raises_apierror_with_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "backend unavailable: boom"})

    with pytest.raises(ApiError) as exc:
        _client(handler).query("q")
    assert "503" in str(exc.value)


def test_422_raises_apierror():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"detail": [{"msg": "field required"}]})

    with pytest.raises(ApiError) as exc:
        _client(handler).documents()
    assert "422" in str(exc.value)


def test_connection_error_raises_apierror():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    with pytest.raises(ApiError) as exc:
        _client(handler).health()
    assert "API RAG" in str(exc.value)


def test_non_json_body_raises_apierror():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(ApiError):
        _client(handler).health()


# --- config ------------------------------------------------------------------
def test_default_api_url_from_env(monkeypatch):
    monkeypatch.delenv("RAG_API_URL", raising=False)
    assert default_api_url() == DEFAULT_API_URL
    monkeypatch.setenv("RAG_API_URL", "http://example:9000")
    assert default_api_url() == "http://example:9000"


def test_base_url_trailing_slash_stripped():
    client = RagApiClient(base_url="http://test:8000/")
    assert client.base_url == "http://test:8000"


# --- Streamlit app smoke test (skipped if streamlit not installed) -----------
def _fake_query_response() -> dict:
    return {
        "question": "Quel est le plafond du quotient familial ?",
        "answer": "Le plafond du quotient familial est de 1 807 € par demi-part [1].",
        "refused": False,
        "backend": "qwen3:1.7b-q4_K_M",
        "grounding_score": 1.0,
        "n_claims": 1,
        "n_supported": 1,
        "n_mis_cited": 0,
        "n_hallucinated": 0,
        "citations": [
            {
                "marker": 1,
                "chunk_id": "c1",
                "source_file": "Brochure-IR-2026.pdf",
                "page_number": 53,
            }
        ],
        "sentence_checks": [
            {
                "sentence": "Le plafond du quotient familial est de 1 807 € par demi-part [1].",
                "cited_markers": [1],
                "is_claim": True,
                "supported": True,
                "missing_figures": [],
                "figure_findings": [],
                "reason": "",
            }
        ],
        "retrieved_sources": [
            {
                "marker": 1,
                "chunk_id": "c1",
                "source_file": "Brochure-IR-2026.pdf",
                "page_number": 53,
                "section_heading": "Plafonnement du quotient familial",
                "rerank_score": 0.92,
                "rrf_score": 0.5,
                "text": "Le plafond du quotient familial est de 1 807 € par demi-part.",
                "trace": None,
            }
        ],
        "latency": {"total_ms": 6123.4},
        "thinking": None,
    }


def test_app_renders_without_exception(monkeypatch):
    pytest.importorskip("streamlit")
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import rag.dashboard.api_client as api_client

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def health(self):
            return {
                "status": "ok",
                "llm_model": "qwen3:1.7b-q4_K_M",
                "embedding_model": "bge-m3",
            }

        def documents(self):
            return {
                "total_documents": 1,
                "total_chunks": 1884,
                "documents": [
                    {
                        "source_file": "Brochure-IR-2026.pdf",
                        "chunk_count": 1658,
                        "page_count": 425,
                        "total_tokens": 585832,
                    }
                ],
            }

        def query(self, *args, **kwargs):
            return _fake_query_response()

    # Patch the class on the module the app imports it from; the app re-execs its
    # imports on every AppTest run, so it picks up the fake.
    monkeypatch.setattr(api_client, "RagApiClient", _FakeClient)

    app_path = Path(api_client.__file__).with_name("app.py")
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception

    # Click "Poser la question" and confirm the answer renders without error.
    at.button[0].click().run()
    assert not at.exception
    assert any("1 807" in md.value for md in at.markdown)
