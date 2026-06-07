<#
.SYNOPSIS
  Seed + launch the dockerised RAG stack (Windows) so a reviewer can test immediately.
.DESCRIPTION
  1. builds the API + dashboard images
  2. verifies the HOST Ollama is reachable with the required models
  3. ingests the corpus into the persisted Chroma volume (only if empty, or -Reset)
  4. starts the API (:8000) and the Streamlit dashboard (:8501)

  Prereqs: Docker Desktop (Compose v2), and `ollama serve` running on the HOST with
  bge-m3 + qwen3:1.7b-q4_K_M pulled. On a 4GB GPU run host Ollama with OLLAMA_KEEP_ALIVE=0.
.EXAMPLE
  pwsh scripts/seed.ps1
.EXAMPLE
  pwsh scripts/seed.ps1 -Reset
#>
param([switch]$Reset)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "docker not found on PATH." }

# A .env is optional (defaults match .env.example); create one for easy tweaking.
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Created .env from .env.example."
}

Write-Host "==> Building images..."
docker compose build

Write-Host "==> Checking the HOST Ollama + models (from inside a container)..."
docker compose run --rm api python scripts/check_ollama.py

if ($Reset -or -not (Test-Path data/processed/chroma/chroma.sqlite3)) {
    Write-Host "==> Ingesting the corpus into the Chroma volume (this needs the host Ollama)..."
    docker compose run --rm seed
} else {
    Write-Host "==> Existing Chroma index found - skipping ingest (pass -Reset to rebuild)."
}

Write-Host "==> Starting API + dashboard..."
docker compose up -d api dashboard

Write-Host ""
Write-Host "Stack is up:"
Write-Host "  - API       -> http://localhost:8000   (OpenAPI docs: http://localhost:8000/docs)"
Write-Host "  - Dashboard -> http://localhost:8501"
Write-Host ""
Write-Host "Tail logs:  docker compose logs -f"
Write-Host "Stop:       docker compose down"
