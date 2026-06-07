"""Multi-format document loaders.

Supported: Markdown (.md/.markdown), plain text (.txt), HTML (.html/.htm),
and PDF (.pdf). Each loader normalizes its input to clean plaintext organized
into `Section`s carrying `section_heading` and (for PDFs) `page_number`.

Processed copies are written as JSON to `<processed_data_dir>/documents/` so the
corpus can be re-indexed (e.g. to try another chunking strategy) without
re-parsing or re-uploading the original files.
"""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

from rag.config import get_settings
from rag.ingestion.models import Document, Section
from rag.logging_config import get_logger

logger = get_logger(__name__)

SUPPORTED_SUFFIXES = {
    ".md": "md",
    ".markdown": "md",
    ".txt": "txt",
    ".text": "txt",
    ".html": "html",
    ".htm": "html",
    ".pdf": "pdf",
}

_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCK_TAGS = ["p", "li", "pre", "blockquote", "td", "th", "figcaption"]


def _clean(text: str) -> str:
    """Normalize whitespace: trim line trailing space, collapse blank runs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _drop_empty(sections: list[Section]) -> list[Section]:
    return [s for s in sections if not s.is_empty()]


# ---------------------------------------------------------------------------
# Per-format parsers
# ---------------------------------------------------------------------------
def _parse_txt(raw: str) -> list[Section]:
    return _drop_empty([Section(text=_clean(raw))])


def _parse_markdown(raw: str) -> list[Section]:
    sections: list[Section] = []
    heading: str | None = None
    buf: list[str] = []
    in_fence = False

    def flush() -> None:
        if buf:
            sections.append(Section(heading=heading, text=_clean("\n".join(buf))))

    for line in raw.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            buf.append(line)
            continue
        m = re.match(r"^(#{1,6})\s+(.*\S)\s*$", line) if not in_fence else None
        if m:
            flush()
            buf = []
            heading = m.group(2).strip()
        else:
            buf.append(line)
    flush()
    return _drop_empty(sections)


def _parse_html(raw: str) -> list[Section]:
    soup = BeautifulSoup(raw, "lxml")
    for tag in soup(["script", "style", "noscript", "head"]):
        tag.decompose()

    sections: list[Section] = []
    heading: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if buf:
            sections.append(Section(heading=heading, text=_clean("\n\n".join(buf))))

    for el in soup.find_all(list(_HEADING_TAGS) + _BLOCK_TAGS):
        if el.name in _HEADING_TAGS:
            flush()
            buf = []
            heading = el.get_text(" ", strip=True) or None
        else:
            chunk = el.get_text(" ", strip=True)
            if chunk:
                buf.append(chunk)
    flush()

    if not sections:  # fall back to a flat text extraction
        sections = _drop_empty([Section(text=_clean(soup.get_text("\n")))])
    return _drop_empty(sections)


def _parse_pdf(path: Path) -> list[Section]:
    from pypdf import PdfReader  # local import keeps pypdf optional at import time

    from rag.ingestion.tables import extract_pdf_tables

    reader = PdfReader(str(path))
    sections: list[Section] = []
    for page_no, page in enumerate(reader.pages, start=1):
        text = _clean(page.extract_text() or "")
        if text:
            sections.append(Section(text=text, page_number=page_no))
    # Layout-aware numeric tables (figures kept WITH their headers) as EXTRA sections,
    # in addition to the flat text above. Best-effort; never aborts the load.
    sections.extend(
        Section(text=_clean(s.text), heading=s.heading, page_number=s.page_number)
        for s in extract_pdf_tables(path)
    )
    return sections


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def load_file(path: Path, raw_root: Path | None = None) -> Document:
    """Load a single file into a normalized `Document`. Raises on unsupported type."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(
            f"Unsupported file type {suffix!r} for {path.name}. "
            f"Supported: {sorted(SUPPORTED_SUFFIXES)}"
        )
    content_type = SUPPORTED_SUFFIXES[suffix]

    if content_type == "pdf":
        sections = _parse_pdf(path)
    else:
        raw = path.read_text(encoding="utf-8", errors="replace")
        sections = {
            "txt": _parse_txt,
            "md": _parse_markdown,
            "html": _parse_html,
        }[content_type](raw)

    try:
        source_file = str(path.relative_to(raw_root)) if raw_root else str(path)
    except ValueError:
        source_file = str(path)

    text = "\n\n".join(s.text for s in sections)
    doc = Document(
        source_file=source_file,
        content_type=content_type,
        text=text,
        sections=sections,
        metadata={"n_sections": len(sections), "n_chars": len(text)},
    )
    logger.info(
        "loaded document",
        extra={
            "source_file": source_file,
            "content_type": content_type,
            "n_sections": len(sections),
            "n_chars": len(text),
        },
    )
    return doc


def discover_files(root: Path) -> list[Path]:
    """Recursively find all supported files under `root` (sorted, stable order)."""
    root = Path(root)
    return sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    )


def load_dir(root: Path) -> list[Document]:
    """Load every supported file under `root`. Skips files that fail to parse."""
    docs: list[Document] = []
    for path in discover_files(root):
        try:
            docs.append(load_file(path, raw_root=root))
        except Exception as exc:  # noqa: BLE001 - we want to continue past one bad file
            logger.error("failed to load file", extra={"path": str(path), "error": str(exc)})
    return docs


# ---------------------------------------------------------------------------
# Processed copies (re-index without re-uploading)
# ---------------------------------------------------------------------------
def _processed_docs_dir() -> Path:
    return get_settings().processed_data_dir / "documents"


def save_processed(doc: Document) -> Path:
    """Persist a loaded Document as JSON under the processed dir. Returns the path."""
    out_dir = _processed_docs_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{doc.doc_id}.json"
    out_path.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
    return out_path


def load_processed() -> list[Document]:
    """Reload all previously-saved processed Documents (no re-parsing of raw files)."""
    out_dir = _processed_docs_dir()
    if not out_dir.exists():
        return []
    return [
        Document.model_validate_json(p.read_text(encoding="utf-8"))
        for p in sorted(out_dir.glob("*.json"))
    ]
