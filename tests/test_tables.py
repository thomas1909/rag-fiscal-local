"""Tests for layout-aware table linearization (pure, offline — no PDF needed)."""

from __future__ import annotations

from rag.ingestion.tables import linearize_table


def test_pairs_column_headers_with_cells():
    rows = [
        ["Plafonnement des effets du quotient familial", "2024", "2025"],
        ["par demi-part supplémentaire", "1 791", "1 807"],
    ]
    out = linearize_table(rows, page_no=53)
    assert out is not None
    # caption + row label kept, and each figure paired with its column (year) header
    assert "Plafonnement des effets du quotient familial" in out
    assert "par demi-part supplémentaire" in out
    assert "2025 : 1 807" in out
    assert "2024 : 1 791" in out
    assert "p. 53" in out


def test_micro_bic_limit_row_is_self_describing():
    rows = [
        ["Limite d'application du régime micro", "2025"],
        ["Ventes", "188 700"],
        ["Services", None],
    ]
    out = linearize_table(rows, page_no=56)
    assert "Ventes — 2025 : 188 700" in out  # figure stays with label + header
    assert "Services" in out  # label kept even with a blank value


def test_skips_non_numeric_tables():
    # No figures -> prose, already captured by normal text extraction.
    assert linearize_table([["Nom", "Ville"], ["Alice", "Paris"]]) is None


def test_requires_two_rows_and_two_columns():
    assert linearize_table([["2025", "1 807"]]) is None  # single row
    assert linearize_table([["a"], ["1 807"]]) is None  # single column
    assert linearize_table([]) is None
    assert linearize_table(None) is None


def test_caption_omitted_when_first_header_is_numeric():
    rows = [["", "2025"], ["Plafond", "1 807"]]
    out = linearize_table(rows, page_no=1)
    assert out.startswith("Tableau (p. 1) :")  # no caption prefix
    assert "Plafond — 2025 : 1 807" in out


def test_rejects_dotted_leader_table():
    # Reproduces the real Brochure p.132 artefact: a dotted-leader region pdfplumber
    # misdetected as a table. A digit in the header passes the numeric gate, but the
    # DATA ROWS are just dots and a stray letter -> rejected at the source (this is the
    # chunk that made bge-m3 emit a NaN).
    rows = [
        ["", "132"],
        [".", ""],
        [".", ""],
        ["U", ""],
        [".....................", ""],
    ]
    assert linearize_table(rows, page_no=132, source="Brochure-IR-2026.pdf") is None


def test_rejects_table_mostly_dotted_leaders():
    # >= 10 useful chars but drowned in dotted leaders -> rejected by the ratio guard.
    rows = [["", "2025"], ["abattement", "." * 60]]
    assert linearize_table(rows, page_no=295) is None


def test_keeps_short_numeric_fiscal_table():
    # A short but real numeric table (label + figure) is kept.
    rows = [
        ["Plafond du quotient familial", "2025"],
        ["par demi-part supplémentaire", "1 807 €"],
    ]
    out = linearize_table(rows, page_no=53)
    assert out is not None
    assert "par demi-part supplémentaire — 2025 : 1 807 €" in out


def test_keeps_dense_numeric_grid():
    # A dense numeric tax grid (digits are useful alphanumerics) is kept.
    rows = [
        ["Revenu imposable", "1 part", "2 parts"],
        ["30 000", "1 234", "0"],
        ["40 000", "2 345", "456"],
    ]
    out = linearize_table(rows, page_no=375)
    assert out is not None
    assert "30 000 — 1 part : 1 234 ; 2 parts : 0" in out
    assert "40 000 — 1 part : 2 345 ; 2 parts : 456" in out
