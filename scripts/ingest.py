"""Ingest a folder of documents end to end (load -> chunk -> embed -> dedup -> store).

Usage:
    python scripts/ingest.py                      # ingest data/raw with config strategy
    python scripts/ingest.py --path data/raw
    python scripts/ingest.py --strategy semantic  # override strategy for this run
    python scripts/ingest.py --reset              # wipe the store before ingesting
    python scripts/ingest.py --all-strategies     # report counts for every strategy (dry run)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running as a plain script without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag.config import ChunkStrategy, get_settings  # noqa: E402
from rag.ingestion.chunking import chunk_documents  # noqa: E402
from rag.ingestion.embeddings import OllamaEmbedder  # noqa: E402
from rag.ingestion.loaders import load_dir  # noqa: E402
from rag.ingestion.pipeline import ingest_path  # noqa: E402
from rag.ingestion.store import HybridStore  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402


def _print_report(title: str, rows: list[tuple[str, object]]) -> None:
    print(f"\n{title}")
    print("-" * len(title))
    width = max(len(k) for k, _ in rows)
    for k, v in rows:
        print(f"  {k:<{width}} : {v}")


def _dry_run_all_strategies(path: Path, settings) -> None:
    """Chunk with each strategy and report counts + max tokens (no embedding/storage
    for fixed/recursive; semantic needs the embedder for sentence similarity)."""
    docs = load_dir(path)
    print(f"\nLoaded {len(docs)} document(s) from {path}")
    cap = settings.max_chunk_tokens
    embedder = OllamaEmbedder(settings)

    print(f"\n{'strategy':<12}{'chunks':>8}{'max_tokens':>14}{'cap_ok':>9}")
    print("-" * 43)
    for strategy in ChunkStrategy:
        chunks = chunk_documents(docs, settings, embedder=embedder, strategy=strategy)
        max_tok = max((c.token_count for c in chunks), default=0)
        ok = "yes" if max_tok <= cap else "NO!"
        print(f"{strategy.value:<12}{len(chunks):>8}{max_tok:>14}{ok:>9}")
    print(f"\nToken cap (MAX_CHUNK_TOKENS) = {cap}  (embedding window = 512)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest documents into the RAG store.")
    parser.add_argument(
        "--path", type=Path, default=None, help="Folder to ingest (default: RAW_DATA_DIR)."
    )
    parser.add_argument(
        "--strategy",
        choices=[s.value for s in ChunkStrategy],
        default=None,
        help="Override the chunking strategy for this run.",
    )
    parser.add_argument("--reset", action="store_true", help="Wipe the store before ingesting.")
    parser.add_argument(
        "--all-strategies",
        action="store_true",
        help="Dry-run: report chunk counts per strategy without storing.",
    )
    args = parser.parse_args()

    configure_logging()
    settings = get_settings()
    path = args.path or settings.raw_data_dir

    if not path.exists():
        print(f"ERROR: path does not exist: {path}", file=sys.stderr)
        return 2

    if args.all_strategies:
        _dry_run_all_strategies(path, settings)
        return 0

    strategy = ChunkStrategy(args.strategy) if args.strategy else settings.chunk_strategy
    store = HybridStore(settings)
    if args.reset:
        store.reset()

    report = ingest_path(path, settings=settings, store=store, strategy=strategy)

    _print_report(
        "Ingestion report",
        [
            ("path", path),
            ("strategy", report.strategy.value),
            ("documents", report.documents),
            ("chunks produced", report.chunks_produced),
            ("context re-splits", report.context_resplits),
            ("duplicates skipped", report.duplicates_skipped),
            ("chunks stored", report.chunks_stored),
            ("max token count", f"{report.max_token_count} (cap {settings.max_chunk_tokens})"),
            ("chunks per strategy", report.chunks_per_strategy),
            ("store total", store.count()),
        ],
    )
    if report.max_token_count > settings.max_chunk_tokens:
        print("\nERROR: a chunk exceeded the token cap!", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
