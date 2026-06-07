"""Reciprocal Rank Fusion (RRF).

Why RRF instead of weighted averaging of the dense and sparse scores?

    Dense similarity (cosine, ~[-1, 1] but effectively [0, 1] here) and BM25
    scores (unbounded, corpus- and query-length dependent) live on completely
    different, incomparable scales. To average them you must first normalize —
    min-max, z-score, etc. — and every normalization choice is fragile: it
    depends on the score distribution of THIS query's result set, so one
    outlier BM25 score silently rescales everything, and the "right" weight
    between the two systems has to be re-tuned per corpus.

    RRF sidesteps all of that by throwing away the magnitudes and fusing on
    RANK alone:

        score(d) = sum over lists L of  1 / (k + rank_L(d))

    A document's contribution depends only on where it placed in each list, not
    by how much. The constant k (default 60, from Cormack et al. 2009) dampens
    the influence of very top ranks so a single list can't dominate. The result
    is robust, parameter-light, and needs no per-corpus tuning — which is why
    it's the standard fusion method for hybrid search.

`rrf_scores` is the pure, deterministic core (operates on id lists only) and is
unit-tested without any network or model.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from rag.ingestion.models import Chunk
from rag.retrieval.models import ScoredChunk


@dataclass(frozen=True)
class FusedCandidate:
    """A chunk after fusion, carrying its RRF score and per-list provenance."""

    chunk: Chunk
    rrf_score: float
    dense_rank: int | None
    dense_score: float | None
    sparse_rank: int | None
    sparse_score: float | None


def rrf_scores(ranked_lists: Sequence[Sequence[str]], k: int) -> dict[str, float]:
    """Pure RRF: map each id to sum(1 / (k + rank)) across all ranked lists.

    `ranked_lists` is a sequence of id lists, each already ordered best-first
    (position 0 == rank 1). Ids may appear in some lists and not others.
    """
    if k <= 0:
        raise ValueError("RRF k must be positive")
    scores: dict[str, float] = defaultdict(float)
    for ids in ranked_lists:
        for rank, cid in enumerate(ids, start=1):
            scores[cid] += 1.0 / (k + rank)
    return dict(scores)


def fuse(dense: list[ScoredChunk], sparse: list[ScoredChunk], k: int) -> list[FusedCandidate]:
    """Fuse dense + sparse result lists into candidates sorted by RRF score desc.

    Ties are broken deterministically by chunk id so output ordering is stable.
    A chunk present in only one list still gets fused (it simply contributes from
    that one list).
    """
    dense_by_id = {sc.chunk.id: sc for sc in dense}
    sparse_by_id = {sc.chunk.id: sc for sc in sparse}

    scores = rrf_scores([[sc.chunk.id for sc in dense], [sc.chunk.id for sc in sparse]], k)

    candidates: list[FusedCandidate] = []
    for cid, rrf in scores.items():
        d = dense_by_id.get(cid)
        s = sparse_by_id.get(cid)
        source = d or s  # at least one is non-None by construction
        candidates.append(
            FusedCandidate(
                chunk=source.chunk,
                rrf_score=rrf,
                dense_rank=d.rank if d else None,
                dense_score=d.score if d else None,
                sparse_rank=s.rank if s else None,
                sparse_score=s.score if s else None,
            )
        )

    candidates.sort(key=lambda c: (-c.rrf_score, c.chunk.id))
    return candidates
