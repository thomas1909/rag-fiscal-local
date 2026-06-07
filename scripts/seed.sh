#!/usr/bin/env bash
# Seed + launch the dockerised RAG stack so a reviewer can test immediately.
#   1. builds the API + dashboard images
#   2. verifies the HOST Ollama is reachable with the required models
#   3. ingests the corpus into the persisted Chroma volume (only if empty, or --reset)
#   4. starts the API (:8000) and the Streamlit dashboard (:8501)
#
# Prereqs: Docker (Compose v2), and `ollama serve` running on the HOST with
# `bge-m3` and `qwen3:1.7b-q4_K_M` pulled. On a 4GB GPU, run the host Ollama with
# OLLAMA_KEEP_ALIVE=0. Usage: ./scripts/seed.sh [--reset]
set -euo pipefail
cd "$(dirname "$0")/.."

RESET=0
[[ "${1:-}" == "--reset" ]] && RESET=1

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found on PATH."; exit 1; }

# A .env is optional (defaults match .env.example); create one for easy tweaking.
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example."
fi

echo "==> Building images…"
docker compose build

echo "==> Checking the HOST Ollama + models (from inside a container)…"
docker compose run --rm api python scripts/check_ollama.py

if [[ "$RESET" == "1" || ! -f data/processed/chroma/chroma.sqlite3 ]]; then
  echo "==> Ingesting the corpus into the Chroma volume (this needs the host Ollama)…"
  docker compose run --rm seed
else
  echo "==> Existing Chroma index found — skipping ingest (pass --reset to rebuild)."
fi

echo "==> Starting API + dashboard…"
docker compose up -d api dashboard

cat <<'EOF'

Stack is up:
  • API       → http://localhost:8000   (OpenAPI docs: http://localhost:8000/docs)
  • Dashboard → http://localhost:8501

Tail logs:  docker compose logs -f
Stop:       docker compose down
EOF
