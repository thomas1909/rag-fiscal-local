"""Preflight check for the local Ollama stack.

Verifies that:
  1. The Ollama server is reachable at OLLAMA_BASE_URL.
  2. The required models (generation LLM + embedding model) are pulled.

If anything is missing, prints the exact remediation command and exits non-zero,
so this can gate `docker compose up`, CI, or a Makefile target.

Usage:
    python scripts/check_ollama.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

# Allow running as a plain script (`python scripts/check_ollama.py`) without install.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag.config import get_settings  # noqa: E402

OK = "\033[32m✓\033[0m"
FAIL = "\033[31m✗\033[0m"


def _normalize(model: str) -> str:
    """Ollama reports tags as `name:tag`; treat a bare `name` as `name:latest`."""
    return model if ":" in model else f"{model}:latest"


def list_local_models(base_url: str) -> list[str]:
    resp = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=10.0)
    resp.raise_for_status()
    return [m["name"] for m in resp.json().get("models", [])]


def main() -> int:
    settings = get_settings()
    base_url = settings.ollama_base_url
    required = {settings.llm_model, settings.embedding_model}

    print(f"Checking Ollama at {base_url} ...")

    # 1) Reachability
    try:
        installed = list_local_models(base_url)
    except (httpx.HTTPError, OSError) as exc:
        print(f"{FAIL} Cannot reach Ollama at {base_url}: {exc}")
        print("\n  Is the server running?  ->  ollama serve")
        print("  Install Ollama:           https://ollama.com/download")
        return 1
    print(f"{OK} Ollama server reachable ({len(installed)} model(s) installed)")

    # 2) Required models present
    installed_norm = {_normalize(m) for m in installed}
    missing = [m for m in sorted(required) if _normalize(m) not in installed_norm]

    for model in sorted(required):
        present = _normalize(model) in installed_norm
        print(f"  {OK if present else FAIL} {model}")

    if missing:
        print("\nMissing models. Pull them with:")
        for model in missing:
            print(f"    ollama pull {model}")
        return 1

    print(f"\n{OK} All required models are available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
