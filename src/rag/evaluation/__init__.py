"""Phase 4 — evaluation harness.

Retrieval metrics (recall@k, MRR, nDCG@k) over a labelled French tax Q/A set, plus
grounded-answer scoring. Retrieval and the verifier are reused unchanged; this
package only measures them.
"""

from __future__ import annotations

from rag.evaluation.dataset import DEFAULT_DATASET, load_eval_set
from rag.evaluation.metrics import (
    dcg_at_k,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    relevance_flags,
)
from rag.evaluation.models import EvalExample, RelevantPage

__all__ = [
    "DEFAULT_DATASET",
    "EvalExample",
    "RelevantPage",
    "dcg_at_k",
    "load_eval_set",
    "ndcg_at_k",
    "recall_at_k",
    "reciprocal_rank",
    "relevance_flags",
]
