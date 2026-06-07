"""Models for the evaluation set: labelled French tax Q/A with expected sources."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RelevantPage(BaseModel):
    """A labelled relevant location: source document + (1-based) page number."""

    source_file: str
    page: int | None = None

    def as_tuple(self) -> tuple[str, int | None]:
        return (self.source_file, self.page)


class EvalExample(BaseModel):
    """One labelled question: the query, a reference answer, and relevant pages."""

    id: str
    question: str
    answer: str = Field(description="Human reference answer (NOT auto-scored; for inspection).")
    relevant: list[RelevantPage] = Field(
        min_length=1, description="Pages that actually contain the answer (the gold set)."
    )

    def relevant_set(self) -> set[tuple[str, int | None]]:
        return {r.as_tuple() for r in self.relevant}
