"""Prompt construction for grounded generation.

The system prompt (the grounding rules) is loaded from `prompts/grounded_qa_fr.md`.
The user message numbers each retrieved chunk as `[n]` and labels it with its source
(document + page), so the model's `[n]` citations map directly back to chunks — which
is exactly what the verifier relies on.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rag.retrieval.models import RetrievedChunk

_PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"
_SYSTEM_PROMPT_FILE = _PROMPTS_DIR / "grounded_qa_fr.md"


@lru_cache
def load_system_prompt() -> str:
    return _SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()


def _source_label(chunk: RetrievedChunk) -> str:
    parts = [chunk.source_file]
    if chunk.page_number is not None:
        parts.append(f"page {chunk.page_number}")
    if chunk.section_heading:
        parts.append(f"§ {chunk.section_heading}")
    return ", ".join(parts)


def build_context_block(contexts: list[RetrievedChunk]) -> str:
    """Number chunks [1..k] with source labels. Marker n == contexts[n-1]."""
    blocks = []
    for marker, rc in enumerate(contexts, start=1):
        text = " ".join(rc.text.split())  # collapse whitespace for a compact passage
        blocks.append(f"[{marker}] (source : {_source_label(rc)})\n{text}")
    return "\n\n".join(blocks)


def build_user_prompt(query: str, contexts: list[RetrievedChunk]) -> str:
    context_block = build_context_block(contexts)
    return (
        f"Passages :\n\n{context_block}\n\n"
        f"Question : {query}\n\n"
        "Réponse (en français ; chaque phrase factuelle se termine par sa citation [n]) :"
    )
