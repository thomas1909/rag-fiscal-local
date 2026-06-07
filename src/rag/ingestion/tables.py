"""Layout-aware table extraction for PDFs (pdfplumber).

The DGFiP brochure encodes key figures (the quotient-familial cap, micro-BIC limits,
the meublé-de-tourisme grids) in dense numeric tables. pypdf's plain-text extraction
flattens these row by row and loses the column headers, so a figure like `1 807 €`
ends up detached from its label/year — it embeds poorly and is hard to ground.

`linearize_table` turns an extracted table (rows of cells) into one self-describing
line per data row: each cell is paired with its column header, prefixed by the row
label, under the table caption — so the figure travels WITH its context and survives
chunk splitting. `extract_pdf_tables` runs this over every page of a PDF.
"""

from __future__ import annotations

from pathlib import Path

from rag.ingestion.models import Section
from rag.logging_config import get_logger

logger = get_logger(__name__)

# A linearized table whose DATA ROWS (the caption / "Tableau (p. N)" header excluded)
# carry essentially no real content is noise — e.g. a dotted-leader region that
# pdfplumber misdetects as a table: `Tableau (p. 132) :\n.\n.\nU\n....................`.
# Such a chunk is worthless for retrieval AND makes bge-m3 emit a NaN embedding. These
# thresholds (overridable per call) reject it at the source. Genuine numeric tables —
# even short ones — clear them easily, since digits count as useful alphanumerics.
_MIN_USEFUL_ALNUM = 10  # min alphanumeric chars across the data rows
_MIN_ALNUM_RATIO = 0.20  # min share of alphanumerics among non-space chars


def _cell(value: object) -> str:
    """Normalize a cell to single-spaced text ('' for None/empty)."""
    return " ".join(str(value).split()) if value else ""


def _has_digit(text: str) -> bool:
    return any(ch.isdigit() for ch in text)


def _degenerate_reason(body: str, min_useful_alnum: int, min_alnum_ratio: float) -> str | None:
    """Return a reason string if `body` (the table's data rows, caption excluded) is
    essentially empty or punctuation/dotted-leader noise, else None.

    Two complementary checks: an absolute floor on useful characters, and a guard
    against content that is mostly punctuation (a run of '.' or isolated characters).
    """
    alnum = sum(ch.isalnum() for ch in body)
    if alnum < min_useful_alnum:
        return f"only {alnum} useful alphanumeric char(s) (< {min_useful_alnum})"
    nonspace = sum(1 for ch in body if not ch.isspace())
    ratio = alnum / nonspace if nonspace else 0.0
    if ratio < min_alnum_ratio:
        return (
            f"mostly punctuation/dotted-leaders (alnum ratio {ratio:.2f} < {min_alnum_ratio:.2f})"
        )
    return None


def linearize_table(
    rows: list[list[object]] | None,
    page_no: int | None = None,
    source: str | None = None,
    *,
    min_useful_alnum: int = _MIN_USEFUL_ALNUM,
    min_alnum_ratio: float = _MIN_ALNUM_RATIO,
) -> str | None:
    """Render a table as caption + one line per data row (header:value pairs).

    Returns None for tables that are too small (< 2 rows or < 2 columns), carry no
    figures (prose tables are already captured by the normal text extraction), or whose
    data rows are degenerate noise — a dotted-leader / mostly-punctuation region that
    pdfplumber misdetected as a table (see `_degenerate_reason`). Rejections of the last
    kind are logged with `source`/`page`/`reason`/`extract`. The degeneracy thresholds
    are overridable per call. `source` is used only for logging.
    """
    cleaned = [[_cell(c) for c in (row or [])] for row in (rows or [])]
    cleaned = [r for r in cleaned if any(r)]
    if len(cleaned) < 2:
        return None
    n_cols = max(len(r) for r in cleaned)
    if n_cols < 2:
        return None
    if not any(_has_digit(c) for r in cleaned for c in r):
        return None

    header = cleaned[0] + [""] * (n_cols - len(cleaned[0]))
    caption = header[0] if (header[0] and not _has_digit(header[0])) else ""

    lines: list[str] = []
    for row in cleaned[1:]:
        padded = row + [""] * (n_cols - len(row))
        label = padded[0]
        pairs = [
            (f"{col} : {val}" if col else val)
            for col, val in zip(header[1:], padded[1:], strict=True)
            if val
        ]
        if label and pairs:
            lines.append(f"{label} — " + " ; ".join(pairs))
        elif label or pairs:
            lines.append(label or " ; ".join(pairs))
    if not lines:
        return None

    # Reject degenerate tables (dotted leaders / isolated chars) at the source — judged
    # on the DATA ROWS only, so the auto-generated "Tableau (p. N)" caption (which carries
    # the page digits) can't mask an empty body.
    body = "\n".join(lines)
    reason = _degenerate_reason(body, min_useful_alnum, min_alnum_ratio)
    if reason:
        logger.warning(
            "skipping degenerate table",
            extra={"source": source, "page": page_no, "reason": reason, "extract": body[:120]},
        )
        return None

    head = f"Tableau (p. {page_no})" if page_no else "Tableau"
    if caption:
        head += f" — {caption}"
    return head + " :\n" + body


def extract_pdf_tables(path: Path) -> list[Section]:
    """Extract every numeric table from a PDF as a linearized, page-tagged `Section`.

    Best-effort: if pdfplumber is unavailable, or a page fails, that page is skipped
    rather than aborting the whole load.
    """
    try:
        import pdfplumber
    except ImportError:
        logger.warning("pdfplumber not installed; skipping table extraction")
        return []

    sections: list[Section] = []
    source = Path(path).name
    try:
        with pdfplumber.open(str(path)) as pdf:
            for page_no, page in enumerate(pdf.pages, start=1):
                try:
                    tables = page.extract_tables()
                except Exception as exc:  # noqa: BLE001 - one bad page must not abort the load
                    logger.warning(
                        "table extraction failed on page",
                        extra={"page": page_no, "error": str(exc)},
                    )
                    continue
                for rows in tables or []:
                    text = linearize_table(rows, page_no, source=source)
                    if text:
                        sections.append(
                            Section(text=text, heading=f"Tableau p.{page_no}", page_number=page_no)
                        )
    except Exception as exc:  # noqa: BLE001 - table extraction is strictly best-effort
        logger.warning(
            "table extraction skipped (could not open as table-PDF)",
            extra={"source": Path(path).name, "error": str(exc)},
        )
        return sections
    if sections:
        logger.info("extracted tables", extra={"source": Path(path).name, "tables": len(sections)})
    return sections
