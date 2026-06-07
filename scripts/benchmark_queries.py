"""Benchmark the 3 French demo queries with optional citation repair.

Usage:
    python scripts/benchmark_queries.py [--no-repair]
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import httpx  # noqa: E402

from rag.config import get_settings  # noqa: E402
from rag.generation.generator import GroundedGenerator  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402

QUERIES = [
    "barème de l'impôt sur le revenu",
    "case 2042 revenus fonciers",
    "plafond du quotient familial",
]


def _unload_ollama_model(base_url: str, model: str) -> None:
    """Ask Ollama to evict *model* from VRAM immediately."""
    # Best-effort; ignore if Ollama is busy/unreachable.
    with contextlib.suppress(Exception):
        httpx.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=10.0,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark demo queries.")
    parser.add_argument(
        "--no-repair",
        action="store_true",
        help="Disable citation-repair pass (get 'before' scores).",
    )
    args = parser.parse_args()

    configure_logging()
    settings = get_settings()
    gen = GroundedGenerator(settings=settings)

    # Temporarily monkey-patch repair if --no-repair is requested
    if args.no_repair:
        import rag.generation.generator as gen_mod

        original_repair = gen_mod._repair_citations
        gen_mod._repair_citations = lambda answer, sentences, contexts: None

    print(f"\n{'=' * 60}")
    print(f"LLM_SEED={settings.llm_seed} | repair={'OFF' if args.no_repair else 'ON'}")
    print(f"{'=' * 60}")

    for q in QUERIES:
        # Evict bge-m3 so qwen3.5:4b can load on the 4 GB GPU.
        _unload_ollama_model(settings.ollama_base_url, settings.embedding_model)
        result = gen.answer(q)
        print(f"\nQuery : {q}")
        print(f"Score : {result.n_supported}/{result.n_claims} = {result.grounding_score:.0%}")
        print(f"Mis-cited: {result.n_mis_cited} | Hallucinated: {result.n_hallucinated}")
        if result.sentences:
            for s in result.sentences:
                if s.is_claim and not s.supported:
                    print(f"  FAIL: {s.reason}")

    if args.no_repair:
        gen_mod._repair_citations = original_repair

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
