"""Local generation LLM via Ollama's native chat endpoint. No cloud calls.

We use `/api/chat` (not the OpenAI-compatible `/v1`) because it cleanly supports
qwen3's thinking toggle: with `think=true` the model's reasoning comes back in a
separate `message.thinking` field, so the answer text we parse for citations is
never polluted by chain-of-thought. (`/api/embed` was likewise used for embeddings.)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import httpx

from rag.config import Settings, get_settings
from rag.logging_config import get_logger

logger = get_logger(__name__)


class LLMError(RuntimeError):
    """Raised when generation fails (server unreachable, bad response)."""


@dataclass
class ChatResult:
    content: str
    thinking: str | None = None


@runtime_checkable
class LLM(Protocol):
    """A chat LLM. Defined as a Protocol so tests can inject a fake."""

    def chat(self, system: str, user: str, think: bool | None = None) -> ChatResult: ...


class OllamaLLM:
    """Calls Ollama `/api/chat` with retries; supports the qwen3 thinking toggle."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"

    def chat(self, system: str, user: str, think: bool | None = None) -> ChatResult:
        think = self.settings.enable_thinking if think is None else think
        payload: dict = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "think": think,
            "options": {
                "temperature": self.settings.llm_temperature,
                "num_predict": self.settings.llm_max_tokens,
                # Cap the context window: the model's huge native default (262144 for
                # qwen3.5) blows up the KV cache and evicts the model to CPU on small GPUs.
                "num_ctx": self.settings.llm_num_ctx,
            },
        }
        if self.settings.llm_seed is not None:
            payload["options"]["seed"] = self.settings.llm_seed
        message = self._post(payload, allow_think_retry=True)
        content = (message.get("content") or "").strip()
        thinking = message.get("thinking")
        # Safety net: if a model inlines reasoning in <think> tags, strip it out.
        content, inline_think = _strip_think_tags(content)
        return ChatResult(content=content, thinking=thinking or inline_think)

    def _post(self, payload: dict, allow_think_retry: bool) -> dict:
        last_exc: Exception | None = None
        for attempt in range(self.settings.ollama_max_retries + 1):
            try:
                resp = httpx.post(self._url, json=payload, timeout=self.settings.ollama_timeout_s)
                # Some models reject the `think` field; retry once without it.
                if resp.status_code == 400 and "think" in resp.text.lower() and allow_think_retry:
                    logger.warning("model rejected think param; retrying without it")
                    payload = {k: v for k, v in payload.items() if k != "think"}
                    allow_think_retry = False
                    continue
                resp.raise_for_status()
                message = resp.json().get("message")
                if not message:
                    raise LLMError(f"Ollama chat returned no message: {resp.text[:200]}")
                return message
            except (httpx.HTTPError, OSError) as exc:
                last_exc = exc
                if attempt < self.settings.ollama_max_retries:
                    delay = self.settings.ollama_retry_backoff_s * (2**attempt)
                    logger.warning(
                        "chat attempt failed; retrying",
                        extra={"attempt": attempt + 1, "delay_s": delay, "error": str(exc)},
                    )
                    time.sleep(delay)
        raise LLMError(
            f"Failed to reach Ollama chat at {self._url} after "
            f"{self.settings.ollama_max_retries + 1} attempt(s). "
            f"Is Ollama running and is '{self.settings.llm_model}' pulled? Last error: {last_exc}"
        ) from last_exc


def _strip_think_tags(text: str) -> tuple[str, str | None]:
    """Remove a leading <think>...</think> block if a model inlines reasoning."""
    import re

    m = re.match(r"\s*<think>(.*?)</think>\s*", text, flags=re.DOTALL)
    if not m:
        return text, None
    return text[m.end() :].strip(), m.group(1).strip()
