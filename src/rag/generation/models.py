"""Pydantic models for grounded generation + verification.

A `GroundedAnswer` bundles the French answer, the citations it used, and the
result of the automated grounding check — per sentence, whether the cited
figures/claims actually appear in the cited chunks, plus an overall grounding
score (supported claim-sentences / total claim-sentences).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from rag.retrieval.models import RetrievedChunk


class Citation(BaseModel):
    """An inline [marker] in the answer, resolved to the chunk it points to."""

    marker: int = Field(description="The number n used as [n] in the answer text.")
    chunk_id: str
    source_file: str
    page_number: int | None = None


class FigureFinding(BaseModel):
    """Classification of a figure that is absent from its cited chunk(s)."""

    figure: str
    found_in: list[int] = Field(
        default_factory=list,
        description="Other retrieved-chunk markers that DO contain the figure. "
        "Non-empty => mis-cited; empty => hallucinated (in no retrieved chunk).",
    )

    @property
    def status(self) -> str:
        return "mal cité" if self.found_in else "hallucination"


class SentenceCheck(BaseModel):
    """Verification verdict for one sentence of the answer."""

    sentence: str
    cited_markers: list[int] = Field(default_factory=list)
    is_claim: bool = Field(description="Whether the sentence makes a verifiable factual claim.")
    supported: bool = Field(description="Grounded in cited chunk(s)? (True for non-claims.)")
    lexical_overlap: float = 0.0
    embedding_similarity: float = 0.0
    missing_figures: list[str] = Field(
        default_factory=list, description="Figures in the sentence NOT found in cited chunk(s)."
    )
    figure_findings: list[FigureFinding] = Field(
        default_factory=list,
        description="Per-figure classification of each missing figure (mis-cited vs hallucinated).",
    )
    reason: str = ""


class GroundedAnswer(BaseModel):
    """Full result: answer + citations + verification."""

    query: str
    answer: str
    refused: bool = Field(default=False, description="True if the LLM declined (info not found).")
    citations: list[Citation] = Field(default_factory=list)
    sentences: list[SentenceCheck] = Field(default_factory=list)
    n_claims: int = 0
    n_supported: int = 0
    n_mis_cited: int = Field(
        default=0, description="Figures present in a retrieved chunk but not the one cited."
    )
    n_hallucinated: int = Field(
        default=0, description="Figures present in NO retrieved chunk (truly invented)."
    )
    grounding_score: float = Field(
        default=1.0, description="supported claim-sentences / total claim-sentences (1.0 if none)."
    )
    contexts: list[RetrievedChunk] = Field(default_factory=list)
    thinking: str | None = Field(default=None, repr=False)

    @property
    def fully_grounded(self) -> bool:
        return self.grounding_score >= 1.0
