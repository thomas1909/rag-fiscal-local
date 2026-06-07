"""Side-by-side comparison of generation backends on the 3 French demo queries.

Swaps ONLY the generation model (`LLM_MODEL`). Retrieval (bge-m3 + reranker) and the
deterministic verifier are identical and stay 100% local for every backend. A backend
whose name contains "cloud" runs generation on Ollama's cloud (prompt + retrieved context
leave the machine); all others run locally. Seed is pinned to 0.

Usage:
    python scripts/compare_backends.py
    python scripts/compare_backends.py --backends qwen3:1.7b-q4_K_M gpt-oss:120b-cloud
"""

from __future__ import annotations

import argparse
import contextlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import httpx  # noqa: E402

from rag.config import Settings  # noqa: E402
from rag.generation.generator import GroundedGenerator  # noqa: E402
from rag.ingestion.embeddings import OllamaEmbedder  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402
from rag.retrieval.retriever import Retriever  # noqa: E402

QUERIES = [
    "barème de l'impôt sur le revenu",
    "case 2042 revenus fonciers",
    "plafond du quotient familial",
]


def _unload(base_url: str, model: str) -> None:
    """Best-effort evict (free the GPU before a LOCAL generation)."""
    with contextlib.suppress(Exception):
        httpx.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=10.0,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare generation backends (seed=0).")
    parser.add_argument(
        "--backends", nargs="+", default=["qwen3:1.7b-q4_K_M", "gpt-oss:120b-cloud"]
    )
    args = parser.parse_args()

    configure_logging()
    base = Settings()  # one shared, fully-local retrieval stack for every backend
    retriever = Retriever(settings=base)
    embedder = OllamaEmbedder(base)

    rows: list[tuple[str, str, object, float]] = []
    for backend in args.backends:
        is_local = "cloud" not in backend
        settings = Settings(llm_model=backend, llm_seed=0, llm_num_ctx=base.llm_num_ctx)
        gen = GroundedGenerator(retriever=retriever, embedder=embedder, settings=settings)
        tag = "LOCAL" if is_local else "CLOUD"
        print(f"\n{'#' * 72}\n# BACKEND: {backend}  ({tag})\n{'#' * 72}")
        for q in QUERIES:
            if is_local:
                _unload(settings.ollama_base_url, settings.embedding_model)
            t0 = time.perf_counter()
            ans = gen.answer(q)
            dt = time.perf_counter() - t0
            rows.append((backend, q, ans, dt))
            print(f"\n--- {q} ---")
            print(
                f"score={ans.grounding_score:.0%} ({ans.n_supported}/{ans.n_claims})  "
                f"mis-cited={ans.n_mis_cited}  halluc={ans.n_hallucinated}  "
                f"chars={len(ans.answer)}  time={dt:.1f}s"
            )
            print(ans.answer)
            for s in ans.sentences:
                if s.is_claim and not s.supported:
                    print(f"  FAIL: {s.reason}")

    print(f"\n\n{'=' * 72}\nSUMMARY (seed=0) — grounding + answer richness\n{'=' * 72}")
    header = f"{'backend':<20}{'query':<22}{'grounding':<14}{'claims':<8}{'chars':<7}{'time'}"
    print(header)
    for backend, q, ans, dt in rows:
        score = f"{ans.n_supported}/{ans.n_claims} ({ans.grounding_score:.0%})"
        print(f"{backend:<20}{q[:20]:<22}{score:<14}{ans.n_claims:<8}{len(ans.answer):<7}{dt:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
