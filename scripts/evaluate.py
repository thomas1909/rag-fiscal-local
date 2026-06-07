"""Phase 4 evaluation harness: retrieval metrics + grounded-answer quality.

Retrieval is reused unchanged (`Retriever`). For each labelled question we retrieve
once (top-k), score recall@k / MRR / nDCG@k against the labelled pages, and cache the
contexts. Grounded generation is then run on each backend (seed=0) over the SAME cached
contexts, so the only thing that varies between backends is the generation model.

**Two-process split (GPU memory).** On a 4 GB GPU the cross-encoder reranker (~2.2 GB)
and the generation model (qwen3 ~2.4 GB) do NOT co-fit in one process, so a single-process
eval offloads generation to CPU and times out. We therefore run retrieval and generation
in **separate OS processes**: the retrieval phase persists the cached contexts to disk and
then EXITS (freeing the in-process reranker's GPU memory); the generation phase reloads the
contexts WITHOUT ever constructing a `Retriever` (so the reranker never loads), leaving the
GPU free for qwen3. `--phase all` (default) orchestrates both as sequential subprocesses, so
it stays a single command. Retrieval, the reranker, the verifier and the dataset are unchanged.

Usage:
    python scripts/evaluate.py                 # orchestrates retrieval -> generation
    python scripts/evaluate.py --phase retrieval   # retrieval pass only (writes contexts cache)
    python scripts/evaluate.py --phase generation  # generation pass only (reads contexts cache)
    python scripts/evaluate.py --backends qwen3:1.7b-q4_K_M gpt-oss:120b-cloud --top-k 10
"""

from __future__ import annotations

import argparse
import contextlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import httpx  # noqa: E402

from rag.config import Settings  # noqa: E402
from rag.evaluation import load_eval_set  # noqa: E402
from rag.evaluation.metrics import (  # noqa: E402
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    relevance_flags,
)
from rag.generation.generator import GroundedGenerator  # noqa: E402
from rag.ingestion.embeddings import OllamaEmbedder  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402
from rag.retrieval.models import RetrievedChunk  # noqa: E402
from rag.retrieval.retriever import Retriever  # noqa: E402

RECALL_KS = (1, 3, 5, 10)
NDCG_KS = (5, 10)


class _CachedRetriever:
    """Returns precomputed contexts so generation reuses the SAME retrieval."""

    def __init__(self, cache: dict[str, list[RetrievedChunk]]) -> None:
        self._cache = cache

    def retrieve(self, query: str, top_k=None, enable_rerank=None) -> list[RetrievedChunk]:
        return self._cache[query]


def _unload(base_url: str, model: str) -> None:
    with contextlib.suppress(Exception):
        httpx.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=10.0,
        )


def _mean(xs) -> float:
    return statistics.mean(xs) if xs else 0.0


def _contexts_path(args) -> Path:
    """Intermediate cache shared between the retrieval and generation processes."""
    return Path(args.contexts) if args.contexts else Path(args.out).with_name("eval_contexts.json")


def _dump_contexts(path: Path, contexts_by_q: dict[str, list[RetrievedChunk]]) -> None:
    payload = {
        q: [rc.model_dump(mode="json") for rc in chunks] for q, chunks in contexts_by_q.items()
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _load_contexts(path: Path) -> dict[str, list[RetrievedChunk]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {q: [RetrievedChunk.model_validate(d) for d in lst] for q, lst in raw.items()}


# --- phase 1: retrieval (loads the reranker; frees it by exiting) ------------
def run_retrieval(args) -> int:
    """Score retrieval once, persist the contexts cache, then exit (frees GPU)."""
    configure_logging()
    base = Settings()
    examples = load_eval_set()
    retriever = Retriever(settings=base)

    contexts_by_q: dict[str, list[RetrievedChunk]] = {}
    per_q = []
    for ex in examples:
        ctxs = retriever.retrieve(ex.question, top_k=args.top_k)
        contexts_by_q[ex.question] = ctxs
        ranked = [(c.source_file, c.page_number) for c in ctxs]
        rel = ex.relevant_set()
        flags = relevance_flags(ranked, rel)
        per_q.append(
            {
                "id": ex.id,
                "recall": {k: recall_at_k(ranked, rel, k) for k in RECALL_KS},
                "mrr": reciprocal_rank(flags),
                "ndcg": {k: ndcg_at_k(flags, k) for k in NDCG_KS},
                "hit": int(any(flags)),
            }
        )

    retrieval = {
        "recall": {k: _mean([r["recall"][k] for r in per_q]) for k in RECALL_KS},
        "mrr": _mean([r["mrr"] for r in per_q]),
        "ndcg": {k: _mean([r["ndcg"][k] for r in per_q]) for k in NDCG_KS},
        "hit_rate": _mean([r["hit"] for r in per_q]),
    }

    print(f"\n=== RETRIEVAL (n={len(examples)}, top_k={args.top_k}) ===")
    print("recall  " + "  ".join(f"@{k}={retrieval['recall'][k]:.2f}" for k in RECALL_KS))
    print(
        f"MRR={retrieval['mrr']:.3f}  "
        + "  ".join(f"nDCG@{k}={retrieval['ndcg'][k]:.3f}" for k in NDCG_KS)
        + f"  hit-rate={retrieval['hit_rate']:.2f}"
    )
    for r, ex in zip(per_q, examples, strict=True):
        if not r["hit"]:
            print(f"  MISS: {ex.id}")

    # Persist partial results (answers filled by the generation phase) + the contexts cache.
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "n": len(examples),
                "top_k": args.top_k,
                "retrieval": retrieval,
                "retrieval_per_q": per_q,
                "answers": {},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    contexts = _contexts_path(args)
    _dump_contexts(contexts, contexts_by_q)
    print(f"\nWrote retrieval metrics -> {out}")
    print(f"Cached contexts -> {contexts}  (reranker GPU memory frees when this process exits)")
    return 0


# --- phase 2: generation (no reranker loaded; GPU free for qwen3) ------------
def run_generation(args) -> int:
    """Reload the cached contexts and run each backend over them. No Retriever here."""
    configure_logging()
    out = Path(args.out)
    contexts = _contexts_path(args)
    if not out.exists() or not contexts.exists():
        print(
            f"ERROR: run the retrieval phase first (missing {out} or {contexts}).", file=sys.stderr
        )
        return 2

    base = Settings()
    examples = load_eval_set()
    embedder = OllamaEmbedder(base)
    contexts_by_q = _load_contexts(contexts)
    out_data = json.loads(out.read_text(encoding="utf-8"))

    answers = {}
    for backend in args.backends:
        is_local = "cloud" not in backend
        settings = Settings(llm_model=backend, llm_seed=0, llm_num_ctx=base.llm_num_ctx)
        gen = GroundedGenerator(
            retriever=_CachedRetriever(contexts_by_q), embedder=embedder, settings=settings
        )
        rows = []
        for ex in examples:
            if is_local:
                _unload(settings.ollama_base_url, settings.embedding_model)
            t0 = time.perf_counter()
            ans = gen.answer(ex.question)
            rows.append(
                {
                    "id": ex.id,
                    "score": ans.grounding_score,
                    "claims": ans.n_claims,
                    "supported": ans.n_supported,
                    "mis_cited": ans.n_mis_cited,
                    "halluc": ans.n_hallucinated,
                    "chars": len(ans.answer),
                    "time": round(time.perf_counter() - t0, 1),
                    "refused": int(ans.refused),
                }
            )
        answers[backend] = {
            "grounding": _mean([r["score"] for r in rows]),
            "claims": _mean([r["claims"] for r in rows]),
            "chars": _mean([r["chars"] for r in rows]),
            "mis_cited": sum(r["mis_cited"] for r in rows),
            "halluc": sum(r["halluc"] for r in rows),
            "refused": sum(r["refused"] for r in rows),
            "rows": rows,
        }
        s = answers[backend]
        print(f"\n=== ANSWERS [{backend}] ===")
        print(
            f"mean grounding={s['grounding']:.0%}  mean claims={s['claims']:.1f}  "
            f"mean chars={s['chars']:.0f}  mis-cited={s['mis_cited']}  "
            f"halluc={s['halluc']}  refused={s['refused']}"
        )

    out_data["answers"] = answers
    out.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWrote {out}")

    if not args.keep_contexts:
        contexts.unlink(missing_ok=True)
    return 0


# --- phase orchestrator: two sequential subprocesses (default) ---------------
def run_all(args) -> int:
    """Run retrieval then generation as SEPARATE processes so the reranker frees first."""
    script = str(Path(__file__).resolve())
    common = [
        "--top-k",
        str(args.top_k),
        "--out",
        args.out,
        "--contexts",
        str(_contexts_path(args)),
    ]
    if args.keep_contexts:
        common.append("--keep-contexts")

    print(">>> phase 1/2: retrieval (loads reranker)")
    rc = subprocess.run([sys.executable, script, "--phase", "retrieval", *common]).returncode
    if rc != 0:
        return rc

    print("\n>>> phase 2/2: generation (separate process; reranker GPU memory freed)")
    return subprocess.run(
        [sys.executable, script, "--phase", "generation", *common, "--backends", *args.backends]
    ).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="RAG evaluation (retrieval + answers).")
    parser.add_argument(
        "--phase",
        choices=["all", "retrieval", "generation"],
        default="all",
        help="all (default) runs retrieval then generation as two processes.",
    )
    parser.add_argument(
        "--backends", nargs="+", default=["qwen3:1.7b-q4_K_M", "gpt-oss:120b-cloud"]
    )
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--out", default="data/processed/eval_results.json")
    parser.add_argument(
        "--contexts",
        default=None,
        help="Intermediate contexts cache path (default: alongside --out).",
    )
    parser.add_argument(
        "--keep-contexts",
        action="store_true",
        help="Keep the contexts cache after the generation phase (debugging).",
    )
    args = parser.parse_args()

    if args.phase == "retrieval":
        return run_retrieval(args)
    if args.phase == "generation":
        return run_generation(args)
    return run_all(args)


if __name__ == "__main__":
    raise SystemExit(main())
