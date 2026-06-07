"""Grounded generation orchestration.

    retrieve (hybrid + rerank, reused as-is) -> build prompt -> LLM answer
    -> automated grounding verification -> GroundedAnswer

Retrieval is NOT modified here — we depend on the Phase 2 `Retriever`.
"""

from __future__ import annotations

import re

from rag.config import Settings, get_settings
from rag.generation.llm import LLM, OllamaLLM
from rag.generation.models import Citation, GroundedAnswer
from rag.generation.prompt import build_user_prompt, load_system_prompt
from rag.generation.verify import (
    GroundingVerifier,
    extract_figures,
    figure_in_text,
    normalize_figures,
)
from rag.ingestion.embeddings import Embedder, OllamaEmbedder
from rag.logging_config import get_logger
from rag.retrieval.models import RetrievedChunk
from rag.retrieval.retriever import Retriever

logger = get_logger(__name__)

_MARKER_RE = re.compile(r"\[(\d+)\]")


class GroundedGenerator:
    def __init__(
        self,
        retriever: Retriever | None = None,
        llm: LLM | None = None,
        embedder: Embedder | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or Retriever(settings=self.settings)
        self.llm = llm or OllamaLLM(self.settings)
        # bge-m3, same model as retrieval — used for the verifier's paraphrase rescue.
        self.embedder = embedder or OllamaEmbedder(self.settings)
        self.verifier = GroundingVerifier(self.embedder, self.settings)

    def answer(
        self, query: str, top_k: int | None = None, enable_thinking: bool | None = None
    ) -> GroundedAnswer:
        contexts = self.retriever.retrieve(query, top_k=top_k)
        if not contexts:
            return GroundedAnswer(query=query, answer=self.settings.refusal_message, refused=True)

        result = self.llm.chat(
            load_system_prompt(), build_user_prompt(query, contexts), think=enable_thinking
        )
        answer_text = result.content.strip()

        if self.verifier.is_refusal(answer_text):
            return GroundedAnswer(
                query=query,
                answer=answer_text,
                refused=True,
                contexts=contexts,
                thinking=result.thinking,
            )

        sentences = self.verifier.verify(answer_text, contexts)
        n_claims = sum(1 for s in sentences if s.is_claim)
        n_supported = sum(1 for s in sentences if s.is_claim and s.supported)
        score = (n_supported / n_claims) if n_claims else 1.0
        # Figure-level breakdown of grounding failures.
        n_mis_cited = sum(1 for s in sentences for f in s.figure_findings if f.found_in)
        n_hallucinated = sum(1 for s in sentences for f in s.figure_findings if not f.found_in)

        # --- Citation-repair pass for mis-cited figures --------------------------
        repaired = _repair_citations(answer_text, sentences, contexts)
        if repaired is not None:
            logger.info("citation repair pass applied", extra={"query_chars": len(query)})
            answer_text = repaired
            sentences = self.verifier.verify(answer_text, contexts)
            n_claims = sum(1 for s in sentences if s.is_claim)
            n_supported = sum(1 for s in sentences if s.is_claim and s.supported)
            score = (n_supported / n_claims) if n_claims else 1.0
            n_mis_cited = sum(1 for s in sentences for f in s.figure_findings if f.found_in)
            n_hallucinated = sum(1 for s in sentences for f in s.figure_findings if not f.found_in)

        answer = GroundedAnswer(
            query=query,
            answer=answer_text,
            refused=False,
            citations=_citations(answer_text, contexts),
            sentences=sentences,
            n_claims=n_claims,
            n_supported=n_supported,
            n_mis_cited=n_mis_cited,
            n_hallucinated=n_hallucinated,
            grounding_score=score,
            contexts=contexts,
            thinking=result.thinking,
        )
        logger.info(
            "generated grounded answer",
            extra={
                "query_chars": len(query),
                "n_claims": n_claims,
                "n_supported": n_supported,
                "grounding_score": round(score, 3),
                "n_mis_cited": n_mis_cited,
                "n_hallucinated": n_hallucinated,
            },
        )
        return answer


def _repair_citations(answer: str, sentences: list, contexts: list[RetrievedChunk]) -> str | None:
    """Attempt to repair mis-cited markers.

    For each unsupported sentence that cites exactly one marker and whose
    figures are all present in exactly one alternative chunk, rewrite the
    citation to the correct chunk. Returns the repaired answer, or None if no
    repairs were possible.
    """
    chunk_by_marker = {i + 1: rc for i, rc in enumerate(contexts)}
    repairs: list[tuple[str, str]] = []  # (old_sentence, new_sentence)

    for check in sentences:
        if check.supported:
            continue
        if not check.figure_findings:
            continue  # Not a figure issue — can't repair deterministically

        cited = check.cited_markers
        if len(cited) != 1:
            continue  # Ambiguous which marker to replace

        current_marker = cited[0]

        # Gather all figures in the sentence (not just missing ones)
        sentence_clean = _MARKER_RE.sub("", check.sentence).strip()
        sentence_figures = set(extract_figures(sentence_clean))
        if not sentence_figures:
            continue

        # Find chunks that contain ALL figures from the sentence
        candidates = []
        for m, rc in chunk_by_marker.items():
            if m == current_marker:
                continue
            chunk_norm = normalize_figures(rc.text)
            if all(figure_in_text(f, chunk_norm) for f in sentence_figures):
                candidates.append(m)

        if len(candidates) != 1:
            continue  # Ambiguous or no single candidate

        target = candidates[0]
        new_sentence = check.sentence.replace(f"[{current_marker}]", f"[{target}]")
        repairs.append((check.sentence, new_sentence))

    if not repairs:
        return None

    repaired = answer
    for old, new in repairs:
        repaired = repaired.replace(old, new, 1)
    return repaired


def _citations(answer: str, contexts: list[RetrievedChunk]) -> list[Citation]:
    markers = sorted({int(m) for m in _MARKER_RE.findall(answer)})
    out: list[Citation] = []
    for m in markers:
        if 1 <= m <= len(contexts):
            rc = contexts[m - 1]
            out.append(
                Citation(
                    marker=m, chunk_id=rc.id, source_file=rc.source_file, page_number=rc.page_number
                )
            )
    return out
