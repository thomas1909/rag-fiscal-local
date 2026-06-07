"""Time generation latency for ONE query at the configured num_ctx.

Retrieves context (reused as-is), evicts the embedding model so the GPU is free,
then times only the `OllamaLLM.chat()` call — isolating generation speed so the
effect of num_ctx / GPU-vs-CPU placement is visible. Retrieval is NOT modified.

Usage:
    python scripts/time_gen.py "plafond du quotient familial"
"""

from __future__ import annotations

import contextlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import httpx  # noqa: E402

from rag.config import get_settings  # noqa: E402
from rag.generation.llm import OllamaLLM  # noqa: E402
from rag.generation.prompt import build_user_prompt, load_system_prompt  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402
from rag.retrieval.retriever import Retriever  # noqa: E402


def _unload(base_url: str, model: str) -> None:
    """Best-effort: evict *model* from VRAM so the generation model can use the GPU."""
    with contextlib.suppress(Exception):
        httpx.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=10.0,
        )


def main() -> int:
    configure_logging()
    query = sys.argv[1] if len(sys.argv) > 1 else "plafond du quotient familial"
    s = get_settings()
    print(f"\nmodel={s.llm_model} | num_ctx={s.llm_num_ctx} | seed={s.llm_seed} | query={query!r}")

    contexts = Retriever(settings=s).retrieve(query)
    _unload(s.ollama_base_url, s.embedding_model)  # free the GPU for generation

    system, user = load_system_prompt(), build_user_prompt(query, contexts)
    llm = OllamaLLM(s)

    t0 = time.perf_counter()
    result = llm.chat(system, user)
    dt = time.perf_counter() - t0

    print(f"\nGeneration time : {dt:.1f} s")
    print(f"Answer chars    : {len(result.content)}")
    print(f"Answer preview  : {result.content[:160].replace(chr(10), ' ')} ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
