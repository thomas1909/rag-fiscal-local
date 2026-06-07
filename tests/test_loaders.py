"""Loader tests — one per supported format, plus discovery + error handling."""

from __future__ import annotations

import pytest

from rag.ingestion.loaders import discover_files, load_dir, load_file


def test_load_txt(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("line one\n\n\n\nline two   \n", encoding="utf-8")
    doc = load_file(p)
    assert doc.content_type == "txt"
    assert len(doc.sections) == 1
    assert doc.sections[0].heading is None
    # whitespace normalized (no 3+ blank lines, no trailing spaces)
    assert "\n\n\n" not in doc.text
    assert "line two" in doc.text


def test_load_markdown_splits_on_headings(tmp_path):
    p = tmp_path / "guide.md"
    p.write_text(
        "# Title\n\nIntro paragraph.\n\n"
        "## Setup\n\nRun the installer.\n\n"
        "## Usage\n\nStart the service.\n",
        encoding="utf-8",
    )
    doc = load_file(p)
    headings = [s.heading for s in doc.sections]
    assert headings == ["Title", "Setup", "Usage"]
    setup = next(s for s in doc.sections if s.heading == "Setup")
    assert "installer" in setup.text


def test_markdown_code_fence_not_treated_as_heading(tmp_path):
    p = tmp_path / "code.md"
    p.write_text("# Heading\n\n```\n# not a heading\nprint(1)\n```\n", encoding="utf-8")
    doc = load_file(p)
    assert [s.heading for s in doc.sections] == ["Heading"]
    assert "# not a heading" in doc.text


def test_load_html_sections_and_strips_scripts(tmp_path):
    p = tmp_path / "page.html"
    p.write_text(
        "<html><head><style>.x{}</style></head><body>"
        "<h1>Overview</h1><p>First para.</p>"
        "<script>alert('x')</script>"
        "<h2>Details</h2><p>Second para.</p>"
        "</body></html>",
        encoding="utf-8",
    )
    doc = load_file(p)
    assert doc.content_type == "html"
    assert [s.heading for s in doc.sections] == ["Overview", "Details"]
    assert "alert" not in doc.text  # script stripped
    assert "First para." in doc.text


def test_load_pdf_pages(tmp_path, monkeypatch):
    """PDF parsing is tested with a fake PdfReader so no binary fixture is needed."""
    import pypdf

    class FakePage:
        def __init__(self, text):
            self._text = text

        def extract_text(self):
            return self._text

    class FakeReader:
        def __init__(self, _path):
            self.pages = [FakePage("Page one text."), FakePage("Page two text.")]

    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)

    p = tmp_path / "doc.pdf"
    p.write_bytes(b"%PDF-1.4 fake")
    doc = load_file(p)
    assert doc.content_type == "pdf"
    assert [s.page_number for s in doc.sections] == [1, 2]
    assert "Page two text." in doc.text


def test_unsupported_type_raises(tmp_path):
    p = tmp_path / "data.xlsx"
    p.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported"):
        load_file(p)


def test_discover_and_load_dir(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\ntext", encoding="utf-8")
    (tmp_path / "b.txt").write_text("text b", encoding="utf-8")
    (tmp_path / "ignore.bin").write_bytes(b"\x00\x01")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "c.txt").write_text("text c", encoding="utf-8")

    found = discover_files(tmp_path)
    assert {p.name for p in found} == {"a.md", "b.txt", "c.txt"}

    docs = load_dir(tmp_path)
    assert len(docs) == 3
    # source_file is relative to the root
    assert any(d.source_file.replace("\\", "/") == "sub/c.txt" for d in docs)
