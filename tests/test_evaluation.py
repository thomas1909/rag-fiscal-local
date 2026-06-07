"""Tests for the evaluation harness: metric math (deterministic, offline) + the
labelled dataset's structural integrity. No retrieval / no network here."""

from __future__ import annotations

import pytest

from rag.evaluation import (
    load_eval_set,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    relevance_flags,
)
from rag.evaluation.metrics import dcg_at_k


def test_relevance_flags_marks_labelled_pages():
    ranked = [("a.pdf", 1), ("b.pdf", 2), ("c.pdf", 3)]
    relevant = {("a.pdf", 1), ("c.pdf", 3)}
    assert relevance_flags(ranked, relevant) == [1, 0, 1]


def test_recall_at_k_is_set_coverage():
    ranked = [("a.pdf", 1), ("b.pdf", 2), ("a.pdf", 1), ("z.pdf", 9)]
    relevant = {("a.pdf", 1), ("z.pdf", 9)}
    assert recall_at_k(ranked, relevant, k=1) == 0.5  # only (a,1) in top-1
    assert recall_at_k(ranked, relevant, k=4) == 1.0  # both pages by top-4
    # duplicate relevant hits count once
    assert recall_at_k(ranked, {("a.pdf", 1)}, k=4) == 1.0


def test_recall_at_k_no_relevant_is_zero():
    assert recall_at_k([("a.pdf", 1)], set(), k=5) == 0.0


def test_reciprocal_rank():
    assert reciprocal_rank([0, 0, 1, 0]) == pytest.approx(1 / 3)
    assert reciprocal_rank([1, 0]) == 1.0
    assert reciprocal_rank([0, 0, 0]) == 0.0


def test_ndcg_rewards_higher_ranking():
    # [0,1,1]: dcg = 1/log2(3) + 1/log2(4); ideal [1,1,0] = 1 + 1/log2(3)
    assert ndcg_at_k([0, 1, 1], k=3) == pytest.approx(0.6934, abs=1e-3)
    # a perfectly-ordered list scores 1.0
    assert ndcg_at_k([1, 1, 0], k=3) == pytest.approx(1.0)
    # no relevant item -> 0.0 (not a division error)
    assert ndcg_at_k([0, 0, 0], k=3) == 0.0


def test_dcg_respects_k_cutoff():
    assert dcg_at_k([1, 1, 1], k=1) == 1.0  # only the first position counts


# --- dataset integrity --------------------------------------------------------


def test_eval_set_is_well_formed():
    examples = load_eval_set()
    assert 15 <= len(examples) <= 25
    assert len({e.id for e in examples}) == len(examples)  # unique ids
    for e in examples:
        assert e.question.strip() and e.answer.strip()
        assert e.relevant, f"{e.id} has no relevant pages"
        for r in e.relevant:
            assert r.source_file.endswith(".pdf")
            assert r.page is not None and r.page >= 1


def test_eval_set_relevant_set_dedupes():
    examples = load_eval_set()
    e = next(x for x in examples if x.id == "plafond_quotient_familial")
    assert ("Brochure-IR-2026.pdf", 53) in e.relevant_set()
