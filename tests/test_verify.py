"""Grounding verifier tests — the key deliverable. Fully offline & deterministic.

Covers figure extraction/normalization, the hard figure gate (hallucinated numbers),
uncited/invalid-citation claims, lexical grounding, the embedding paraphrase rescue,
refusal detection, and the grounding score.
"""

from __future__ import annotations

from rag.config import ChunkStrategy, get_settings
from rag.generation.verify import (
    GroundingVerifier,
    extract_figures,
    figure_in_text,
    normalize_figures,
)
from rag.ingestion.models import Chunk
from rag.retrieval.models import RetrievalTrace, RetrievedChunk

from .conftest import FakeEmbedder


def _ctx(text: str, marker: int, source: str = "Brochure.pdf", page: int = 1) -> RetrievedChunk:
    chunk = Chunk(
        id=f"c{marker}",
        text=text,
        source_file=source,
        chunk_index=marker - 1,
        strategy=ChunkStrategy.RECURSIVE,
        token_count=max(1, len(text.split())),
    )
    return RetrievedChunk(chunk=chunk, trace=RetrievalTrace(rrf_score=0.1, final_rank=marker))


def _verifier(embedder=None) -> GroundingVerifier:
    return GroundingVerifier(embedder or FakeEmbedder(), get_settings())


class _ConstEmbedder:
    """Returns one constant vector for everything -> cosine similarity 1.0 (forces rescue)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


# --- figure normalization / extraction ---------------------------------------
def test_normalize_joins_french_thousands_and_units():
    assert normalize_figures("1 807 €") == "1807€"
    assert normalize_figures("180 294 €") == "180294€"
    assert normalize_figures("30 %") == "30%"


def test_extract_figures():
    figs = set(extract_figures("1 807 € et 30 % en 2025, case 2042, ligne 4BA"))
    assert figs == {"1807€", "30%", "2025", "2042", "4BA"}


def test_extract_figures_skips_bare_single_digit():
    assert extract_figures("pour 2 enfants") == []  # low-value, prone to '2'/'deux' mismatch


def test_figure_in_text_is_digit_boundary_safe():
    assert figure_in_text("2042", "cochez la case 2042 svp")
    assert not figure_in_text("2042", "le total 20420 euros")  # not a substring match


# --- per-sentence verdicts ----------------------------------------------------
def test_supported_figure_and_claim():
    ctx = [_ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1)]
    checks = _verifier().verify("Le plafond est de 1 807 € par demi-part [1].", ctx)
    assert len(checks) == 1
    assert checks[0].is_claim and checks[0].supported
    assert checks[0].missing_figures == []


def test_hallucinated_figure_is_flagged():
    ctx = [_ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1)]
    checks = _verifier().verify("Le plafond est de 2 500 € par demi-part [1].", ctx)
    assert checks[0].is_claim and not checks[0].supported
    assert "2500€" in checks[0].missing_figures


def test_thousands_spacing_does_not_cause_false_hallucination():
    # chunk stores the figure WITHOUT spaces; answer uses French spacing — must still match.
    ctx = [_ctx("Au-delà de 180294 € le taux marginal atteint 45 %.", 1)]
    checks = _verifier().verify("Au-delà de 180 294 € le taux est de 45 % [1].", ctx)
    assert checks[0].supported and checks[0].missing_figures == []


def test_factual_sentence_without_citation_fails():
    ctx = [_ctx("Le taux marginal est de 30 %.", 1)]
    checks = _verifier().verify("Le taux applicable est de 30 %.", ctx)
    assert checks[0].is_claim and not checks[0].supported
    assert "sans citation" in checks[0].reason


def test_invalid_citation_marker_fails():
    ctx = [_ctx("Le taux marginal est de 30 %.", 1)]
    checks = _verifier().verify("Le taux est de 30 % [9].", ctx)
    assert not checks[0].supported and "invalide" in checks[0].reason


def test_non_factual_sentence_not_counted():
    ctx = [_ctx("contenu", 1)]
    checks = _verifier().verify("Voici les éléments :", ctx)
    assert checks[0].is_claim is False and checks[0].supported is True


def test_unrelated_claim_not_rescued_is_unsupported():
    ctx = [_ctx("Les revenus fonciers relèvent de la déclaration 2044 spéciale.", 1)]
    # cites [1] but talks about something absent; FakeEmbedder sim is ~orthogonal (no rescue)
    checks = _verifier().verify(
        "Les véhicules électriques bénéficient parfois aujourd hui certaines réductions [1].", ctx
    )
    assert checks[0].is_claim and not checks[0].supported


def test_embedding_rescue_for_paraphrase():
    ctx = [_ctx("Les modalités de calcul figurent dans la notice annexe jointe.", 1)]
    # low lexical overlap, no figures, but ConstEmbedder forces similarity 1.0 -> rescued
    checks = _verifier(_ConstEmbedder()).verify(
        "Le mécanisme de détermination est expliqué dans le document complémentaire [1].", ctx
    )
    assert checks[0].supported
    assert checks[0].embedding_similarity >= 0.99


def test_refusal_detection():
    v = _verifier()
    assert v.is_refusal("Information non trouvée dans les documents fournis.")
    assert not v.is_refusal("Le barème est progressif [1].")


# --- mis-citation vs hallucination labelling ---------------------------------
def test_mis_cited_figure_found_in_another_retrieved_chunk():
    ctx = [
        _ctx("Le barème comporte un taux marginal de 45 %.", 1),  # cited; lacks 1807
        _ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 2),  # contains it
    ]
    checks = _verifier().verify("Le plafond est de 1 807 € par demi-part [1].", ctx)
    c = checks[0]
    assert not c.supported  # still fails — the CITED chunk lacks the figure
    assert c.missing_figures == ["1807€"]
    assert len(c.figure_findings) == 1
    assert c.figure_findings[0].found_in == [2]
    assert c.figure_findings[0].status == "mal cité"
    assert "mal cité" in c.reason


def test_hallucinated_figure_found_in_no_chunk():
    ctx = [_ctx("Le plafond du quotient familial est de 1 807 € par demi-part.", 1)]
    checks = _verifier().verify("Le plafond est de 9 999 € par demi-part [1].", ctx)
    c = checks[0]
    assert not c.supported
    assert c.figure_findings[0].found_in == []
    assert c.figure_findings[0].status == "hallucination"
    assert "hallucination" in c.reason
