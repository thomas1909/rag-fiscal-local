# syntax=docker/dockerfile:1
#
# Fully-local RAG over French tax docs. Ollama runs on the HOST (not in any image
# here); containers reach it via host.docker.internal (see docker-compose.yml).
#
# Multi-stage: the heavy core deps (torch CPU, chromadb, sentence-transformers,
# transformers, pdfplumber…) are installed ONCE in `base` and shared by the API
# and the Streamlit dashboard images, which only differ by their entrypoint.

FROM python:3.11-slim AS base

# uv for fast, reproducible installs.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_SYSTEM_PYTHON=1 \
    UV_COMPILE_BYTECODE=1 \
    # HF models (cross-encoder reranker + bge-m3 tokenizer) cache here. Mount a
    # volume at /app/hf_cache to persist them and avoid re-downloading the ~2GB
    # reranker on every fresh run (huggingface_hub looks under $HF_HOME/hub).
    HF_HOME=/app/hf_cache

WORKDIR /app

# Install core deps first for better layer caching (only re-runs when deps change).
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN uv pip install --system .

# Scripts are used by the seed one-off (ingest, check_ollama) and for debugging.
COPY scripts/ ./scripts/

# In-container defaults: reach Ollama on the host, persist Chroma under /app/data.
# NOTE: OLLAMA_KEEP_ALIVE is a HOST Ollama-server setting (this app does not send
# keep_alive per request), so set it on the host's `ollama serve` on a small GPU —
# putting it here would have no effect. See README "Docker".
ENV OLLAMA_BASE_URL=http://host.docker.internal:11434 \
    CHROMA_PERSIST_DIR=/app/data/processed/chroma

# --- API image -------------------------------------------------------------
FROM base AS api
EXPOSE 8000
# /health is cheap and does not touch Ollama, so it is a safe liveness probe.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')" || exit 1
CMD ["uvicorn", "rag.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# --- Dashboard image -------------------------------------------------------
FROM base AS dashboard
# Streamlit only — the core deps are already satisfied by `base`.
RUN uv pip install --system "streamlit>=1.36.0"
# Default target API on the compose network (overridable via RAG_API_URL).
ENV RAG_API_URL=http://api:8000
EXPOSE 8501
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')" || exit 1
CMD ["streamlit", "run", "src/rag/dashboard/app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
