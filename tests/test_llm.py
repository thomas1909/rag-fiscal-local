"""Unit tests for OllamaLLM payload construction. Fully offline — httpx.post is
monkeypatched, so no Ollama server is contacted."""

from __future__ import annotations

import httpx

from rag.config import Settings
from rag.generation.llm import OllamaLLM


class _FakeResponse:
    def __init__(self, message: dict) -> None:
        self._message = message
        self.status_code = 200
        self.text = ""

    def raise_for_status(self) -> None:  # noqa: D401 - mimics httpx.Response
        return None

    def json(self) -> dict:
        return {"message": self._message}


def test_chat_payload_includes_num_ctx(monkeypatch):
    # num_ctx must reach Ollama's options so the model loads with a small context
    # window (keeps qwen3.5:4b on GPU instead of its 262144-token CPU default).
    settings = Settings(llm_num_ctx=4096, llm_seed=0)
    captured: dict = {}

    def fake_post(url, json, timeout):
        captured["payload"] = json
        return _FakeResponse({"content": "Le plafond est de 1 807 € [1].", "thinking": None})

    monkeypatch.setattr(httpx, "post", fake_post)
    result = OllamaLLM(settings).chat("system rules", "context + question")

    assert result.content == "Le plafond est de 1 807 € [1]."
    opts = captured["payload"]["options"]
    assert opts["num_ctx"] == 4096
    assert opts["seed"] == 0
    assert opts["num_predict"] == settings.llm_max_tokens
    assert opts["temperature"] == settings.llm_temperature


def test_chat_payload_uses_configured_default_num_ctx(monkeypatch):
    # With no explicit override the field default (8192) flows through.
    settings = Settings()
    captured: dict = {}

    def fake_post(url, json, timeout):
        captured["payload"] = json
        return _FakeResponse({"content": "Réponse [1].", "thinking": None})

    monkeypatch.setattr(httpx, "post", fake_post)
    OllamaLLM(settings).chat("system", "user")

    assert captured["payload"]["options"]["num_ctx"] == settings.llm_num_ctx
