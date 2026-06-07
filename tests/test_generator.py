"""GroundedGenerator end-to-end, fully offline (fake retriever + fake LLM + fake
embedder). Verifies citation extraction, the verification pass, and the score."""

from __future__ import annotations

from rag.config import ChunkStrategy, get_settings
from rag.generation.generator import GroundedGenerator
from rag.generation.llm import ChatResult
from rag.ingestion.models import Chunk
from rag.retrieval.models import RetrievalTrace, RetrievedChunk

from .conftest import FakeEmbedder


def _ctx(text: str, marker: int, source: str = "doc.pdf", page: int = 1) -> RetrievedChunk:
    chunk = Chunk(
        id=f"c{marker}",
        text=text,
        source_file=source,
        chunk_index=marker - 1,
        strategy=ChunkStrategy.RECURSIVE,
        token_count=max(1, len(text.split())),
    )
    return RetrievedChunk(chunk=chunk, trace=RetrievalTrace(rrf_score=0.1, final_rank=marker))


class _FakeRetriever:
    def __init__(self, contexts):
        self.contexts = contexts

    def retrieve(self, query, top_k=None, enable_rerank=None):
        return self.contexts


class _FakeLLM:
    def __init__(self, content, thinking=None):
        self.content, self.thinking = content, thinking

    def chat(self, system, user, think=None):
        return ChatResult(self.content, self.thinking)


def _gen(contexts, answer) -> GroundedGenerator:
    return GroundedGenerator(
        retriever=_FakeRetriever(contexts),
        llm=_FakeLLM(answer),
        embedder=FakeEmbedder(),
        settings=get_settings(),
    )


def test_end_to_end_grounding_score_and_citations():
    ctx = [
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1),
        _ctx("Les revenus fonciers se déclarent sur le formulaire 2044.", 2),
    ]
    # sentence 1 grounded in [1]; sentence 2 cites [2] but is unrelated -> unsupported
    answer = (
        "Le plafond est de 1 807 € par demi-part [1]. "
        "Les véhicules électriques sont rouges absolument partout aujourd hui [2]."
    )
    result = _gen(ctx, answer).answer("plafond du quotient familial")

    assert not result.refused
    assert result.n_claims == 2
    assert result.n_supported == 1
    assert result.grounding_score == 0.5
    assert {c.marker for c in result.citations} == {1, 2}
    assert result.citations[0].chunk_id == "c1"


def test_hallucinated_number_drags_score_down():
    ctx = [_ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1)]
    result = _gen(ctx, "Le plafond est de 2 500 € par demi-part [1].").answer("q")
    assert result.grounding_score == 0.0
    assert result.sentences[0].missing_figures == ["2500€"]


def test_refusal_is_passthrough_no_claims():
    ctx = [_ctx("contenu sans rapport", 1)]
    result = _gen(ctx, "Information non trouvée dans les documents fournis.").answer("q")
    assert result.refused
    assert result.grounding_score == 1.0
    assert result.citations == []


def test_empty_retrieval_refuses():
    result = _gen([], "peu importe").answer("q")
    assert result.refused and result.n_claims == 0


def test_mis_cited_and_hallucinated_counts():
    ctx = [
        _ctx("Le plafond est de 1 807 € par demi-part.", 1),  # contains 1807
        _ctx("Le taux marginal atteint 45 %.", 2),
    ]
    # both sentences cite [2]: 1807 is mis-cited (it's in [1]); 9999 is a true hallucination.
    # The repair pass fixes the first sentence (rewrites [2] -> [1]).
    answer = "Le plafond est de 1 807 € par demi-part [2]. Le seuil applicable est de 9 999 € [2]."
    result = _gen(ctx, answer).answer("q")
    # After repair: first sentence is supported (cites [1]), second still hallucinated.
    assert result.n_mis_cited == 0
    assert result.n_hallucinated == 1
    assert result.grounding_score == 0.5
    assert "[1]" in result.answer
    assert result.answer.count("[2]") == 1  # only the hallucinated sentence keeps [2]


# --- citation-repair pass tests -----------------------------------------------


def test_citation_repair_fixes_mis_cited_figure():
    ctx = [
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1),
        _ctx("Le taux marginal atteint 45 %.", 2),
    ]
    # 1807 € is in [1] but cited to [2]; repair should rewrite [2] -> [1]
    answer = "Le plafond est de 1 807 € par demi-part [2]."
    result = _gen(ctx, answer).answer("q")
    assert result.grounding_score == 1.0
    assert result.n_mis_cited == 0
    assert result.n_hallucinated == 0
    assert "[1]" in result.answer
    assert "[2]" not in result.answer


def test_citation_repair_does_not_touch_hallucination():
    ctx = [
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1),
        _ctx("Le taux marginal atteint 45 %.", 2),
    ]
    # 9999 € is nowhere — hallucination, not mis-citation; no repair possible
    answer = "Le plafond est de 9 999 € par demi-part [2]."
    result = _gen(ctx, answer).answer("q")
    assert result.grounding_score == 0.0
    assert result.n_mis_cited == 0
    assert result.n_hallucinated == 1
    assert result.answer == answer  # unchanged


def test_citation_repair_skips_ambiguous_multiple_candidates():
    ctx = [
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1),
        _ctx("Le plafond du quotient familial est aussi de 1 807 € par demi-part.", 2),
        _ctx("Le taux marginal atteint 45 %.", 3),
    ]
    # 1807 € exists in BOTH [1] and [2]; no unique candidate — skip repair
    answer = "Le plafond est de 1 807 € par demi-part [3]."
    result = _gen(ctx, answer).answer("q")
    assert result.grounding_score == 0.0
    assert result.n_mis_cited == 1
    assert result.answer == answer  # unchanged


def test_citation_repair_skips_multi_marker_sentence():
    ctx = [
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1),
        _ctx("Le taux marginal atteint 45 %.", 2),
        _ctx("La décote s'applique aux revenus modestes.", 3),
    ]
    # 1807 € lives in [1] but the sentence cites TWO markers ([2] and [3]) — it is
    # ambiguous which one to rewrite, so the repair pass must leave it untouched.
    answer = "Le plafond est de 1 807 € par demi-part [2][3]."
    result = _gen(ctx, answer).answer("q")
    assert result.grounding_score == 0.0
    assert result.n_mis_cited == 1
    assert result.answer == answer  # unchanged — repair only handles single-marker sentences
