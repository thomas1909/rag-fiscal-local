"""Shared pytest fixtures.

Settings are cached via lru_cache, so tests that tweak the environment must
clear that cache. The `clear_settings_cache` fixture handles this automatically.

`FakeEmbedder` is a deterministic, offline stand-in for Ollama — NO network
calls happen in the test suite.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pytest

from rag.config import Settings, get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache():
    """Ensure each test sees fresh settings."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    return get_settings()


class FakeEmbedder:
    """Deterministic offline embedder. Same text -> same unit vector.

    Implements the `Embedder` protocol (`.embed(list[str]) -> list[list[float]]`)
    so it can be injected anywhere the real OllamaEmbedder is used.
    """

    def __init__(self, dim: int = 32) -> None:
        self.dim = dim
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)

    def _vec(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "little")
        rng = np.random.default_rng(seed)
        v = rng.standard_normal(self.dim)
        v /= np.linalg.norm(v) or 1.0
        return v.astype(float).tolist()


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()
