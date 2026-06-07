"""Prompt builder tests — numbering + source labels that the verifier relies on."""

from __future__ import annotations

from rag.config import ChunkStrategy
from rag.generation.prompt import build_context_block, build_user_prompt, load_system_prompt
from rag.ingestion.models import Chunk
from rag.retrieval.models import RetrievalTrace, RetrievedChunk


def _ctx(text, marker, source="f.pdf", page=1):
    chunk = Chunk(
        id=f"c{marker}",
        text=text,
        source_file=source,
        chunk_index=marker - 1,
        strategy=ChunkStrategy.RECURSIVE,
        token_count=2,
        page_number=page,
    )
    return RetrievedChunk(chunk=chunk, trace=RetrievalTrace(rrf_score=0.1, final_rank=marker))


def test_context_block_numbers_and_labels():
    block = build_context_block([_ctx("alpha", 1, "A.pdf", 3), _ctx("beta", 2, "B.pdf", 7)])
    assert "[1] (source : A.pdf, page 3)" in block
    assert "[2] (source : B.pdf, page 7)" in block
    assert "alpha" in block and "beta" in block


def test_user_prompt_contains_question_and_context():
    prompt = build_user_prompt("Quel est le barème ?", [_ctx("le barème est progressif", 1)])
    assert "Quel est le barème ?" in prompt
    assert "[1]" in prompt and "Passages" in prompt


def test_system_prompt_is_french_and_strict():
    sys = load_system_prompt()
    assert "Information non trouvée dans les documents fournis" in sys
    assert "[1]" in sys  # citation format instruction
    assert "chiffre exact" in sys  # citation-precision rule (cite the passage with the figure)
