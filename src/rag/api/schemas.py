"""Pydantic request/response schemas for the RAG HTTP API.

These are thin DTOs over the existing domain models (`GroundedAnswer`,
`Citation`, `SentenceCheck`, `RetrievalTrace`). They add NO business logic —
they only shape the JSON contract and keep the OpenAPI schema clean. Retrieval,
the reranker, the verifier and the generator are reused unchanged; this module
just serialises their output.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from rag.generation.models import Citation, GroundedAnswer, SentenceCheck
from rag.retrieval.models import RetrievalTrace, RetrievedChunk


# --- request -----------------------------------------------------------------
class QueryRequest(BaseModel):
    """A grounded-QA request over the French tax corpus."""

    question: str = Field(
        min_length=1,
        description="French question to answer over the indexed tax documentation.",
        examples=["Quel est le plafond du quotient familial ?"],
    )
    backend: str | None = Field(
        default=None,
        description="Ollama generation model id for THIS request, e.g. 'qwen3:1.7b-q4_K_M' "
        "(local, default) or 'gpt-oss:120b-cloud' (leaves the machine — benchmarking only). "
        "Omit to use the server default (LLM_MODEL). Retrieval + verifier ALWAYS stay local.",
    )
    top_k: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="Number of context passages to ground the answer on (default: RERANK_TOP_K).",
    )
    include_trace: bool = Field(
        default=False,
        description="Include the full per-stage retrieval trace and the model's thinking.",
    )


# --- response ----------------------------------------------------------------
class RetrievedSource(BaseModel):
    """A passage that was retrieved and offered to the LLM as context [marker]."""

    marker: int = Field(description="1-based [n] used to cite this passage in the answer.")
    chunk_id: str
    source_file: str
    page_number: int | None = None
    section_heading: str | None = None
    rerank_score: float | None = Field(
        default=None, description="Cross-encoder score (None if reranking was disabled)."
    )
    rrf_score: float = Field(description="Reciprocal Rank Fusion score.")
    text: str
    trace: RetrievalTrace | None = Field(
        default=None, description="Full per-stage trace — only populated when include_trace=true."
    )

    @classmethod
    def from_chunk(cls, marker: int, rc: RetrievedChunk, include_trace: bool) -> RetrievedSource:
        return cls(
            marker=marker,
            chunk_id=rc.id,
            source_file=rc.source_file,
            page_number=rc.page_number,
            section_heading=rc.section_heading,
            rerank_score=rc.trace.rerank_score,
            rrf_score=rc.trace.rrf_score,
            text=rc.text,
            trace=rc.trace if include_trace else None,
        )


class LatencyBreakdown(BaseModel):
    """Latency report. Only the end-to-end wall-clock is measured at the API boundary;
    per-stage timings are not separated so the generation logic stays unchanged."""

    total_ms: float = Field(description="End-to-end wall-clock for retrieve + generate + verify.")


class QueryResponse(BaseModel):
    """Grounded answer + citations + the deterministic verification report."""

    question: str
    answer: str
    refused: bool = Field(
        description="True if the context lacked the answer (answer is the exact refusal message)."
    )
    backend: str = Field(description="Generation model actually used for this answer.")
    grounding_score: float = Field(
        description="Supported claim-sentences / total claim-sentences (1.0 if none)."
    )
    n_claims: int
    n_supported: int
    n_mis_cited: int = Field(
        description="Figures present in a retrieved chunk but not the cited one."
    )
    n_hallucinated: int = Field(description="Figures present in NO retrieved chunk (invented).")
    citations: list[Citation] = Field(default_factory=list)
    sentence_checks: list[SentenceCheck] = Field(default_factory=list)
    retrieved_sources: list[RetrievedSource] = Field(default_factory=list)
    latency: LatencyBreakdown
    thinking: str | None = Field(
        default=None,
        description="Model reasoning — only when include_trace=true and the model produced it.",
    )


def build_query_response(
    answer: GroundedAnswer, backend: str, total_ms: float, include_trace: bool
) -> QueryResponse:
    """Project a domain `GroundedAnswer` onto the HTTP response schema (no logic)."""
    return QueryResponse(
        question=answer.query,
        answer=answer.answer,
        refused=answer.refused,
        backend=backend,
        grounding_score=answer.grounding_score,
        n_claims=answer.n_claims,
        n_supported=answer.n_supported,
        n_mis_cited=answer.n_mis_cited,
        n_hallucinated=answer.n_hallucinated,
        citations=answer.citations,
        sentence_checks=answer.sentences,
        retrieved_sources=[
            RetrievedSource.from_chunk(i, rc, include_trace)
            for i, rc in enumerate(answer.contexts, start=1)
        ],
        latency=LatencyBreakdown(total_ms=round(total_ms, 1)),
        thinking=answer.thinking if include_trace else None,
    )


# --- documents ---------------------------------------------------------------
class DocumentInfo(BaseModel):
    """One indexed source file and how much of the index it occupies."""

    source_file: str
    chunk_count: int
    page_count: int | None = Field(
        default=None, description="Distinct pages represented (None for non-paginated sources)."
    )
    total_tokens: int


class DocumentsResponse(BaseModel):
    """The corpus currently indexed in Chroma/BM25."""

    total_documents: int
    total_chunks: int
    documents: list[DocumentInfo] = Field(default_factory=list)
