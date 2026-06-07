"""Retrieval evaluation metrics — pure functions, no I/O, fully unit-testable.

A query's retrieved list is reduced to a binary relevance vector (1 if a result
matches a labelled relevant item, else 0), ordered by rank. From that we compute
recall@k, MRR and nDCG@k.

Relevance is **page-level**: a retrieved chunk is relevant iff its
`(source_file, page_number)` is in the query's labelled set. `recall@k` is
set-coverage (distinct labelled pages found in the top-k / total labelled pages),
so a query whose answer lives on several pages is not penalised for surfacing only
one — but a query that surfaces none scores 0.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Page = tuple[str, int | None]


def relevance_flags(ranked: Sequence[Page], relevant: set[Page]) -> list[int]:
    """Binary relevance per ranked position (1 if the page is labelled relevant)."""
    return [1 if p in relevant else 0 for p in ranked]


def recall_at_k(ranked: Sequence[Page], relevant: set[Page], k: int) -> float:
    """Distinct labelled pages found in the top-k divided by total labelled pages."""
    if not relevant:
        return 0.0
    found = {p for p in ranked[:k] if p in relevant}
    return len(found) / len(relevant)


def reciprocal_rank(flags: Sequence[int]) -> float:
    """1 / rank of the first relevant item (0 if none)."""
    for rank, rel in enumerate(flags, start=1):
        if rel:
            return 1.0 / rank
    return 0.0


def dcg_at_k(flags: Sequence[int], k: int) -> float:
    """Discounted cumulative gain over the first k positions (binary gains)."""
    return sum(rel / math.log2(rank + 1) for rank, rel in enumerate(flags[:k], start=1))


def ndcg_at_k(flags: Sequence[int], k: int) -> float:
    """Normalised DCG@k: dcg / ideal-dcg (0 when there is no relevant item)."""
    idcg = dcg_at_k(sorted(flags, reverse=True), k)
    return dcg_at_k(flags, k) / idcg if idcg > 0 else 0.0
