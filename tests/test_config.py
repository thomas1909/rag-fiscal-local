"""Tests for the configuration layer.

The critical case is the embedding-window guard (MAX_CHUNK_TOKENS must stay below
the model's context window): it is the one invariant the whole pipeline depends
on, so it gets an explicit regression test. Tests reference EMBEDDING_CONTEXT_WINDOW
symbolically so they hold regardless of which embedding model is configured.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from rag.config import EMBEDDING_CONTEXT_WINDOW, Settings


def test_defaults_are_sane():
    s = Settings()
    assert s.embedding_dim == 1024
    assert s.enable_thinking is False
    assert s.max_chunk_tokens < EMBEDDING_CONTEXT_WINDOW


def test_openai_endpoint_is_derived():
    s = Settings(ollama_base_url="http://host.docker.internal:11434/")
    assert s.ollama_openai_base_url == "http://host.docker.internal:11434/v1"


@pytest.mark.parametrize(
    "bad",
    [EMBEDDING_CONTEXT_WINDOW, EMBEDDING_CONTEXT_WINDOW + 1, EMBEDDING_CONTEXT_WINDOW + 1000],
)
def test_max_chunk_tokens_must_stay_below_window(bad):
    with pytest.raises(ValidationError):
        Settings(max_chunk_tokens=bad)


def test_max_chunk_tokens_just_below_window_ok():
    s = Settings(max_chunk_tokens=EMBEDDING_CONTEXT_WINDOW - 1)
    assert s.max_chunk_tokens == EMBEDDING_CONTEXT_WINDOW - 1


def test_invalid_log_level_rejected():
    with pytest.raises(ValidationError):
        Settings(log_level="VERBOSE")


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "qwen3.5:1.5b")
    monkeypatch.setenv("ENABLE_THINKING", "true")
    s = Settings()
    assert s.llm_model == "qwen3.5:1.5b"
    assert s.enable_thinking is True
