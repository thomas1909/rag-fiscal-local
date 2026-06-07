"""Cross-encoder reranking with a LOCAL sentence-transformers model
(BAAI/bge-reranker-v2-m3 by default).

A bi-encoder (dense retrieval) embeds query and document independently, so it's
fast but imprecise. A cross-encoder scores the (query, document) pair jointly,
which is far more accurate but too expensive to run over the whole corpus — so
we run it only on the small fused candidate set to pick the final top-k.

The model is loaded once and cached process-wide (lazy singleton): the first
call may download ~2 GB from Hugging Face and take a while, which we log clearly;
every subsequent call reuses the in-memory model.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from rag.config import Settings, get_settings
from rag.logging_config import get_logger

logger = get_logger(__name__)


class RerankerError(RuntimeError):
    """Raised when the cross-encoder model fails to load or score."""


@runtime_checkable
class Reranker(Protocol):
    """Scores how relevant each text is to the query. Higher == more relevant.

    Defined as a Protocol so tests can inject a fake reranker and stay offline.
    """

    def score(self, query: str, texts: list[str]) -> list[float]: ...


# Process-wide cache so the heavy model loads at most once per model name.
_MODEL_CACHE: dict[str, object] = {}


def _load_model(model_name: str):
    if model_name in _MODEL_CACHE:
        return _MODEL_CACHE[model_name]

    logger.info(
        "loading cross-encoder reranker (first load may download the model, ~2GB)",
        extra={"model": model_name},
    )
    try:
        from sentence_transformers import CrossEncoder

        model = CrossEncoder(model_name)
    except Exception as exc:  # noqa: BLE001 - surface any load/download failure clearly
        raise RerankerError(
            f"Failed to load reranker '{model_name}'. First load downloads from "
            f"Hugging Face — check connectivity and disk space. Original error: {exc}"
        ) from exc

    _MODEL_CACHE[model_name] = model
    logger.info("reranker ready", extra={"model": model_name})
    return model


class CrossEncoderReranker:
    """Reranker backed by a sentence-transformers CrossEncoder (loaded lazily)."""

    def __init__(self, model_name: str | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.reranker_model

    def warm_up(self) -> None:
        """Force the model to load now (e.g. at API startup) rather than on first query."""
        _load_model(self.model_name)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        model = _load_model(self.model_name)
        pairs = [[query, t] for t in texts]
        try:
            scores = model.predict(pairs)
        except Exception as exc:  # noqa: BLE001
            raise RerankerError(f"Reranker scoring failed: {exc}") from exc
        return [float(s) for s in scores]


def get_reranker(settings: Settings | None = None) -> CrossEncoderReranker:
    """Return a reranker handle (model loads lazily on first `score`)."""
    return CrossEncoderReranker(settings=settings or get_settings())
