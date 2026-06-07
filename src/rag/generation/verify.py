"""Automated grounding verification — the faithfulness gate.

For every claim-sentence of a generated answer we check, deterministically, that
it is actually supported by the chunk(s) it cites:

  1. FIGURE check (hard gate): every figure in the sentence — euro amounts, %,
     years, box codes (2042, 4BA), article numbers — must appear in a cited chunk.
     French thousands-spacing is normalized (`1 807 €` == `1807€`). A figure that
     is NOT in the cited chunk is a hallucinated number; similarity can never
     rescue it. This is the most important check for tax content.
  2. CLAIM check: a minimum fraction of the sentence's content words must appear
     in the cited chunk(s) (lexical overlap), OR — for paraphrase — the sentence's
     bge-m3 embedding must be highly similar to a cited chunk.
  3. A factual sentence with NO citation, or an invalid citation marker, fails.

This is intentionally NOT an LLM-as-judge (an LLM grading an LLM can rubber-stamp
hallucinations). Everything here is exact string / set / vector math.

grounding_score = supported claim-sentences / total claim-sentences.
"""

from __future__ import annotations

import re
import unicodedata

from rag.config import Settings, get_settings
from rag.generation.models import FigureFinding, SentenceCheck
from rag.ingestion.dedup import cosine_similarity
from rag.ingestion.embeddings import Embedder
from rag.retrieval.models import RetrievedChunk

_CLAIM_MIN_CONTENT_TOKENS = 4

# In Python 3, `\s` already matches Unicode whitespace (NBSP  , narrow NBSP
#  , thin space  ); listed explicitly here for clarity/safety.
_WS = r"[\s   ]"
_THOUSAND_SEP = re.compile(rf"(?<=\d){_WS}(?=\d)")
_UNIT_SPACE = re.compile(rf"{_WS}+(?=[%€])")
_FIGURE_RE = re.compile(r"\d[\d.,]*%|\d[\d.,]*€|\d+[A-Za-z]{1,3}|\d[\d.,]*")
_MARKER_RE = re.compile(r"\[(\d+)\]")

# Minimal French stoplist for content-word overlap.
_STOP = {
    "les",
    "des",
    "une",
    "votre",
    "vous",
    "pour",
    "par",
    "sur",
    "dans",
    "aux",
    "avec",
    "que",
    "qui",
    "est",
    "sont",
    "ces",
    "cette",
    "cet",
    "son",
    "ses",
    "leur",
    "leurs",
    "the",
    "and",
    "ou",
    "au",
    "du",
    "de",
    "la",
    "le",
    "un",
    "en",
    "et",
    "ne",
    "pas",
    "plus",
    "moins",
    "selon",
    "lorsque",
    "comme",
    "mais",
    "donc",
    "ainsi",
    "entre",
    "tout",
    "tous",
    "toute",
    "toutes",
    "peut",
    "peuvent",
    "doit",
    "doivent",
    "etre",
    "avoir",
    "fait",
    "faire",
    "cas",
    "lors",
    "afin",
    "dont",
    "elle",
    "ils",
    "nous",
}


def _fold(text: str) -> str:
    """Lowercase + strip accents (for robust French content-word matching)."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def normalize_figures(text: str) -> str:
    """Join thousands-separated digits and attach %/€ so `1 807 €` == `1807€`."""
    text = unicodedata.normalize("NFC", text)
    text = _THOUSAND_SEP.sub("", text)
    return _UNIT_SPACE.sub("", text)


def content_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", _fold(text)) if len(t) >= 3 and t not in _STOP}


def extract_figures(text: str) -> list[str]:
    """Checkable figures (>=2 digits, or carrying %/€/letters). Bare single digits
    are skipped — low-value and prone to spelled-out mismatches ('2' vs 'deux')."""
    norm = normalize_figures(text)
    figures: list[str] = []
    for raw in _FIGURE_RE.findall(norm):
        fig = raw.strip(".,")
        if not fig:
            continue
        has_unit = bool(re.search(r"[%€A-Za-z]", fig))
        n_digits = sum(c.isdigit() for c in fig)
        if has_unit or n_digits >= 2:
            figures.append(fig)
    return figures


def figure_in_text(figure: str, normalized_text: str) -> bool:
    """Whether a normalized figure appears in normalized chunk text (digit-boundary
    safe so 2042 doesn't match inside 20420)."""
    if re.fullmatch(r"\d[\d.,]*", figure):  # plain number
        return re.search(rf"(?<!\d){re.escape(figure)}(?!\d)", normalized_text) is not None
    return figure in normalized_text  # carries %/€/letters -> distinctive


class GroundingVerifier:
    def __init__(self, embedder: Embedder, settings: Settings | None = None) -> None:
        self.embedder = embedder
        self.settings = settings or get_settings()

    def is_refusal(self, answer: str) -> bool:
        a = _fold(answer).strip().strip(".").strip()
        r = _fold(self.settings.refusal_message).strip().strip(".").strip()
        return bool(a) and (a == r or a.startswith(r))

    def verify(self, answer: str, contexts: list[RetrievedChunk]) -> list[SentenceCheck]:
        """Return a per-sentence verdict list for the answer."""
        chunk_by_marker = {i + 1: rc for i, rc in enumerate(contexts)}
        norm_text = {m: normalize_figures(rc.text) for m, rc in chunk_by_marker.items()}
        toks = {m: content_tokens(rc.text) for m, rc in chunk_by_marker.items()}
        chunk_emb: dict[int, list[float]] = {}  # lazy cache

        checks: list[SentenceCheck] = []
        for sentence in _split_sentences(answer):
            markers = [int(m) for m in _MARKER_RE.findall(sentence)]
            clean = _MARKER_RE.sub("", sentence).strip()
            figures = extract_figures(clean)
            ctoks = content_tokens(clean)
            is_claim = bool(figures) or len(ctoks) >= _CLAIM_MIN_CONTENT_TOKENS

            if not is_claim:
                checks.append(
                    SentenceCheck(
                        sentence=sentence,
                        cited_markers=markers,
                        is_claim=False,
                        supported=True,
                        reason="non-factuelle (non comptée)",
                    )
                )
                continue

            invalid = [m for m in markers if m not in chunk_by_marker]
            if not markers:
                checks.append(
                    SentenceCheck(
                        sentence=sentence,
                        cited_markers=[],
                        is_claim=True,
                        supported=False,
                        reason="phrase factuelle sans citation",
                    )
                )
                continue
            if invalid:
                checks.append(
                    SentenceCheck(
                        sentence=sentence,
                        cited_markers=markers,
                        is_claim=True,
                        supported=False,
                        reason=f"citation(s) invalide(s) : {invalid}",
                    )
                )
                continue

            cited_norm = " ".join(norm_text[m] for m in markers)
            cited_tok: set[str] = set().union(*(toks[m] for m in markers))
            missing = [f for f in figures if not figure_in_text(f, cited_norm)]

            # Classify each missing figure: present elsewhere in the retrieved set
            # (mis-cited) vs present nowhere (hallucinated). Diagnostic only — a
            # mis-cited figure still fails the sentence (the CITED chunk lacks it).
            findings = [
                FigureFinding(
                    figure=f,
                    found_in=[
                        m
                        for m in chunk_by_marker
                        if m not in markers and figure_in_text(f, norm_text[m])
                    ],
                )
                for f in missing
            ]

            overlap = len(ctoks & cited_tok) / len(ctoks) if ctoks else 1.0
            emb_sim = 0.0
            claim_ok = overlap >= self.settings.grounding_lexical_threshold
            if not claim_ok:  # paraphrase rescue via embedding similarity
                emb_sim = self._max_sim(clean, markers, chunk_by_marker, chunk_emb)
                claim_ok = emb_sim >= self.settings.grounding_embedding_threshold

            supported = (not missing) and claim_ok
            reason = _build_reason(findings, overlap, emb_sim, claim_ok)
            checks.append(
                SentenceCheck(
                    sentence=sentence,
                    cited_markers=markers,
                    is_claim=True,
                    supported=supported,
                    lexical_overlap=round(overlap, 3),
                    embedding_similarity=round(emb_sim, 3),
                    missing_figures=missing,
                    figure_findings=findings,
                    reason=reason,
                )
            )
        return checks

    def _max_sim(
        self,
        sentence: str,
        markers: list[int],
        chunk_by_marker: dict,
        cache: dict[int, list[float]],
    ) -> float:
        sent_vec = self.embedder.embed([sentence])[0]
        best = 0.0
        for m in markers:
            if m not in cache:
                cache[m] = self.embedder.embed([chunk_by_marker[m].text])[0]
            best = max(best, cosine_similarity(sent_vec, cache[m]))
        return best


def _split_sentences(text: str) -> list[str]:
    """Split into sentences conservatively: on line breaks, and on .!? followed by a
    capital/quote (so dates like 1.10.2006 and decimals stay intact)."""
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip().lstrip("-•*").strip()
        if not line:
            continue
        out.extend(
            s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[«\"“(A-ZÀ-ÖØ-Ý])", line) if s.strip()
        )
    return out


def _build_reason(
    findings: list[FigureFinding], overlap: float, emb_sim: float, claim_ok: bool
) -> str:
    if findings:
        parts = [
            (
                f"{f.figure} mal cité (présent dans {f.found_in})"
                if f.found_in
                else f"{f.figure} introuvable (hallucination)"
            )
            for f in findings
        ]
        return "chiffre(s) : " + " ; ".join(parts)
    if not claim_ok:
        return f"affirmation peu étayée (recouvrement={overlap:.2f}, similarité={emb_sim:.2f})"
    return f"étayée (recouvrement={overlap:.2f})"
