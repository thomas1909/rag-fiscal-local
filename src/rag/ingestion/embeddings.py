"""Embeddings via LOCAL Ollama `mxbai-embed-large` (1024-dim). No cloud calls.

Requests are batched and retried with exponential backoff. If Ollama is
unreachable or returns a wrong-dimension vector, a clear, typed error is raised
so callers (and the CLI) can report something actionable.
"""

from __future__ import annotations

import time
from typing import Protocol, runtime_checkable

import httpx

from rag.config import Settings, get_settings
from rag.logging_config import get_logger

logger = get_logger(__name__)


class EmbeddingError(RuntimeError):
    """Raised when embedding fails (unreachable server, bad response, wrong dim)."""


class ContextLengthError(EmbeddingError):
    """Raised when Ollama rejects an input for exceeding the model context window.

    This is NOT retried (retrying identical input can't help) — the caller is
    expected to split the offending text smaller and re-embed. It exists because
    no external tokenizer (HF or tiktoken) perfectly predicts llama.cpp's GGUF
    tokenizer, so the only ground truth for "too long" is Ollama itself.
    """


class UnembeddableInputError(EmbeddingError):
    """Raised when Ollama persistently returns HTTP 5xx for a batch AFTER all
    retries have been exhausted.

    Transient 5xx are absorbed by the normal retry loop; this is raised only once
    retries are spent, so it signals a *deterministic* server-side failure for the
    given input(s). For a single input it means bge-m3 itself cannot embed that
    text — e.g. it produces a NaN vector that Ollama cannot serialize to JSON and
    returns a 500. The caller is expected to bisect to isolate the culprit(s) and
    DROP them (they carry no embedding), rather than abort the whole ingest.
    """


@runtime_checkable
class Embedder(Protocol):
    """Anything that turns texts into vectors. Lets tests inject a fake."""

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    """Calls Ollama's native `/api/embed` endpoint in batches."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._url = f"{self.settings.ollama_base_url.rstrip('/')}/api/embed"

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed `texts`, preserving order. Returns one 1024-d vector per text."""
        if not texts:
            return []
        vectors: list[list[float]] = []
        batch_size = self.settings.embedding_batch_size
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            vectors.extend(self._embed_batch(batch))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]

    # -- internals ----------------------------------------------------------
    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        payload = {"model": self.settings.embedding_model, "input": batch}
        last_exc: Exception | None = None

        for attempt in range(self.settings.ollama_max_retries + 1):
            try:
                resp = httpx.post(self._url, json=payload, timeout=self.settings.ollama_timeout_s)
                # Context-length rejection is deterministic — don't retry it; signal
                # the caller to split the input smaller instead.
                if resp.status_code == 400 and "context length" in resp.text.lower():
                    raise ContextLengthError(resp.text.strip())
                resp.raise_for_status()
                embeddings = resp.json().get("embeddings")
                if not embeddings or len(embeddings) != len(batch):
                    raise EmbeddingError(
                        f"Ollama returned {len(embeddings or [])} embeddings for "
                        f"{len(batch)} inputs."
                    )
                self._validate_dim(embeddings)
                return embeddings
            except ContextLengthError:
                raise  # deterministic; caller must split the input, not retry
            except (httpx.HTTPError, OSError, EmbeddingError) as exc:
                last_exc = exc
                if attempt < self.settings.ollama_max_retries:
                    delay = self.settings.ollama_retry_backoff_s * (2**attempt)
                    logger.warning(
                        "embedding attempt failed; retrying",
                        extra={"attempt": attempt + 1, "delay_s": delay, "error": str(exc)},
                    )
                    time.sleep(delay)

        # A 5xx that survived every retry is deterministic, not transient load.
        # Signal the caller to bisect + drop the offending input(s) instead of
        # aborting (e.g. bge-m3 emits a NaN vector Ollama can't serialize -> 500).
        if isinstance(last_exc, httpx.HTTPStatusError) and last_exc.response.status_code >= 500:
            raise UnembeddableInputError(
                f"Ollama persistently returned HTTP {last_exc.response.status_code} for a batch of "
                f"{len(batch)} input(s) after {self.settings.ollama_max_retries + 1} attempt(s) at "
                f"{self._url}. Last error: {last_exc}"
            ) from last_exc

        raise EmbeddingError(
            f"Failed to embed batch via Ollama at {self._url} after "
            f"{self.settings.ollama_max_retries + 1} attempt(s). "
            f"Is Ollama running and is '{self.settings.embedding_model}' pulled? "
            f"Last error: {last_exc}"
        ) from last_exc

    def _validate_dim(self, embeddings: list[list[float]]) -> None:
        expected = self.settings.embedding_dim
        got = len(embeddings[0])
        if got != expected:
            raise EmbeddingError(
                f"Embedding dimension mismatch: model returned {got}-d vectors but "
                f"EMBEDDING_DIM={expected}. Check EMBEDDING_MODEL / EMBEDDING_DIM."
            )
