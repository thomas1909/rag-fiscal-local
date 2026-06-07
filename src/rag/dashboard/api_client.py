"""HTTP client for the RAG FastAPI service, used by the Streamlit dashboard.

Deliberately free of any Streamlit import so it can be unit-tested with
`httpx.MockTransport` (no network, no running server). It is a *pure* client: it
shapes requests and turns transport/HTTP failures into one `ApiError` carrying a
French, user-facing message; it adds no business logic. The dashboard (`app.py`)
is the only Streamlit code.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_API_URL = "http://localhost:8000"
# A *cold* /query loads the GPU reranker + the generation model, so the first
# call can take ~2 min on the 4 GB laptop GPU. Be generous by default.
DEFAULT_TIMEOUT_S = 300.0
# /health and /documents are cheap; fail fast so the sidebar stays responsive.
SHORT_TIMEOUT_S = 10.0


def default_api_url() -> str:
    """Base URL of the API; overridable via the RAG_API_URL environment variable."""
    return os.environ.get("RAG_API_URL", DEFAULT_API_URL)


class ApiError(Exception):
    """Any failure talking to the RAG API, with a UI-ready (French) message."""


class RagApiClient:
    """Minimal sync client for `/health`, `/documents` and `/query`.

    `transport` is injectable so tests can pass an `httpx.MockTransport` and run
    fully offline; in production it is left None and httpx uses the real network.
    """

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or default_api_url()).rstrip("/")
        self.timeout = timeout
        self._transport = transport

    def _request(self, method: str, path: str, *, json: dict | None = None) -> Any:
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=self.timeout, transport=self._transport
            ) as client:
                resp = client.request(method, path, json=json)
        except httpx.HTTPError as exc:
            raise ApiError(
                f"Impossible de joindre l'API RAG à {self.base_url} ({exc}). "
                "Le serveur uvicorn est-il démarré ?"
            ) from exc
        if resp.is_error:
            raise ApiError(_error_detail(resp))
        try:
            return resp.json()
        except ValueError as exc:  # non-JSON body
            raise ApiError(f"Réponse non-JSON de l'API ({resp.status_code}).") from exc

    def health(self) -> dict:
        """GET /health — liveness + the active models."""
        return self._request("GET", "/health")

    def documents(self) -> dict:
        """GET /documents — indexed source files with chunk/page/token counts."""
        return self._request("GET", "/documents")

    def query(
        self,
        question: str,
        *,
        backend: str | None = None,
        top_k: int | None = None,
        include_trace: bool = False,
    ) -> dict:
        """POST /query — grounded, cited answer + the verification report.

        Only sends the optional fields when set, so the server falls back to its
        own defaults (e.g. the local backend) when they are omitted.
        """
        payload: dict[str, Any] = {"question": question, "include_trace": include_trace}
        if backend:
            payload["backend"] = backend
        if top_k is not None:
            payload["top_k"] = top_k
        return self._request("POST", "/query", json=payload)


def _error_detail(resp: httpx.Response) -> str:
    """Turn a 4xx/5xx response into a readable French message for the UI."""
    try:
        body = resp.json()
        detail = body.get("detail", body) if isinstance(body, dict) else body
    except ValueError:
        detail = resp.text
    if resp.status_code == 503:
        return f"Backend de génération/retrieval indisponible (503) : {detail}"
    if resp.status_code == 422:
        return f"Requête invalide (422) : {detail}"
    return f"Erreur de l'API ({resp.status_code}) : {detail}"
