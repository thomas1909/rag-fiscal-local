"""Run the hybrid retrieval pipeline on a query and print the ranked results
with their full per-chunk trace (dense_rank, sparse_rank, rrf_score, rerank_score).

Usage:
    python scripts/search.py "how do I roll back a bad deploy?"
    python scripts/search.py "production access" --k 8
    python scripts/search.py "readiness probe" --no-rerank
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running as a plain script without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag.config import get_settings  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402
from rag.retrieval.retriever import Retriever  # noqa: E402


def _fmt(x: float | int | None, width: int, prec: int = 4) -> str:
    if x is None:
        return "-".rjust(width)
    if isinstance(x, int):
        return str(x).rjust(width)
    return f"{x:.{prec}f}".rjust(width)


def main() -> int:
    parser = argparse.ArgumentParser(description="Query the hybrid retrieval engine.")
    parser.add_argument("query", help="The search query.")
    parser.add_argument(
        "--k", type=int, default=None, help="Number of final results (default: RERANK_TOP_K)."
    )
    parser.add_argument(
        "--no-rerank", action="store_true", help="Skip cross-encoder reranking (RRF order only)."
    )
    args = parser.parse_args()

    configure_logging()
    settings = get_settings()
    use_rerank = not args.no_rerank

    retriever = Retriever(settings=settings)
    results = retriever.retrieve(args.query, top_k=args.k, enable_rerank=use_rerank)

    rerank_label = f"on ({settings.reranker_model})" if use_rerank else "off"
    print(f'\nQuery: "{args.query}"')
    print(
        f"Rerank: {rerank_label}   | RRF_K={settings.rrf_k} | "
        f"dense_k={settings.dense_top_k} | bm25_k={settings.bm25_top_k}"
    )

    if not results:
        print("\nNo results. Has the corpus been ingested? (python scripts/ingest.py)")
        return 0

    # Trace table
    header = (
        f"{'#':>2}  {'dense':>5} {'sparse':>6} {'rrf':>8} {'rerank':>8}  {'contrib':>7}  source"
    )
    print("\n" + header)
    print("-" * len(header))
    for rc in results:
        t = rc.trace
        print(
            f"{t.final_rank:>2}  "
            f"{_fmt(t.dense_rank, 5)} {_fmt(t.sparse_rank, 6)} "
            f"{_fmt(t.rrf_score, 8)} {_fmt(t.rerank_score, 8)}  "
            f"{t.contributor:>7}  {rc.source_file}"
            + (f"  §{rc.section_heading}" if rc.section_heading else "")
            + (f"  p{rc.page_number}" if rc.page_number else "")
        )

    # Snippets
    print("\nTop snippets:")
    for rc in results:
        snippet = " ".join(rc.text.split())
        if len(snippet) > 240:
            snippet = snippet[:240] + "…"
        print(
            f"\n  [{rc.trace.final_rank}] {rc.source_file}"
            + (f" · {rc.section_heading}" if rc.section_heading else "")
        )
        print(f"      {snippet}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
