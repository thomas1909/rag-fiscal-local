# CLAUDE.md — project guide (auto-read on startup)

## Goal
Production-grade **RAG over French tax documentation** (DGFiP "brochure pratique",
service-public.fr), **fully local & offline via Ollama** — no cloud APIs, no keys.
Hybrid retrieval → cross-encoder rerank → grounded French generation with **verified
inline citations**. Corpus lives in `data/raw/` (French tax PDFs).

## Stack (all local)
Python 3.11 · `uv` · Ollama · ChromaDB (file-based) · `rank_bm25` ·
`sentence-transformers` (reranker) · `transformers` (tokenizer) · FastAPI · pydantic-settings.

Ollama models that MUST be pulled:
- `bge-m3` — dense embeddings (multilingual, 1024-d, 8192 window)
- `qwen3:1.7b-q4_K_M` — **DEFAULT** generation LLM (1.7B; fits 100% on a 4GB GPU, ~6s/query)
- `qwen3.5:4b-q4_K_M` — optional richer local LLM (≤4B; ~48% CPU offload on 4GB VRAM, ~56s)
Optional **cloud** generation backend (NOT default; explicit benchmarking-only exception to
the offline rule — requires `ollama signin`): `gpt-oss:120b-cloud`. See `LLM_MODEL` + Hard rules.
HF models auto-downloaded on first use (cached): `BAAI/bge-m3` (tokenizer),
`BAAI/bge-reranker-v2-m3` (cross-encoder, ~2 GB).

## Architecture & key modules (`src/rag/`)
- **ingestion/** — `loaders.py` (md/txt/html/pdf via pypdf+bs4) · `tokenizer.py`
  (counts/splits with the REAL bge-m3 tokenizer, offset-based **lossless** split) ·
  `chunking.py` (fixed/recursive/semantic; **recursive** default; O(n) token-merge) ·
  `embeddings.py` (Ollama `/api/embed`, batched, retries, `ContextLengthError`) ·
  `dedup.py` (cosine > 0.95) · `store.py` (`HybridStore`: Chroma + BM25 kept in sync,
  `reset()`) · `pipeline.py` (orchestration + **resilient embed**: re-split any chunk
  Ollama rejects for context length) · `models.py` (Document/Section/Chunk).
- **retrieval/** (Phase 2 — DO NOT change without approval) — `dense.py` (bge-m3 query
  embed + Chroma cosine) · `sparse.py` (BM25) · `fusion.py` (RRF, rank-based, k=60) ·
  `reranker.py` (`bge-reranker-v2-m3`, lazy singleton) · `retriever.py`
  (`Retriever.retrieve()`: parallel dense+sparse → RRF → rerank → `RetrievedChunk` with
  full per-stage trace) · `models.py`.
- **generation/** (Phase 3) — `llm.py` (`OllamaLLM` via native `/api/chat`; `think`
  toggle; optional `seed`) · `prompt.py` (+ `prompts/grounded_qa_fr.md`, system rules) ·
  `verify.py` (**deterministic** grounding check) · `generator.py`
  (retrieve→prompt→LLM→verify → `GroundedAnswer`) · `models.py`
  (GroundedAnswer/Citation/SentenceCheck/FigureFinding).
- **api/** (Phase 5) — `main.py` (FastAPI: `/health`, `POST /query`, `GET /documents`) ·
  `schemas.py` (request/response DTOs, OpenAPI) · `service.py` (runtime wiring; `backend` swaps
  ONLY the generation model, retrieval+verifier stay local) · `deps.py` (lazy singletons,
  overridable in tests). Reuses Retriever/GroundedGenerator/HybridStore UNCHANGED. `POST /ingest`
  intentionally NOT exposed (mutates the shared index; CLI only).
- **scripts/** — `check_ollama.py` (preflight) · `ingest.py` · `search.py` (retrieval
  trace) · `ask.py` (grounded answer + verification report).

## Verifier (the key deliverable) — how grounding is checked
Per claim-sentence, deterministically (NEVER an LLM-judge):
1. **Figure gate (hard):** every figure (€/%/year/box-code) must appear in the *cited*
   chunk; French thousands-spacing normalized (`1 807 €` == `1807€`). A missing figure is
   classified **`mal cité`** if it appears in another retrieved chunk, else **`hallucination`**.
2. **Claim check:** content-word overlap with cited chunk, with a high-threshold bge-m3
   similarity *rescue* for paraphrase (similarity NEVER rescues a wrong number).
3. Uncited / invalid-marker claims fail. `grounding_score = supported / total claim-sentences`.

## Config that matters (defaults; see `.env.example`)
- `OLLAMA_BASE_URL=http://localhost:11434` (Docker: `host.docker.internal`)
- `LLM_MODEL=qwen3:1.7b-q4_K_M` · `ENABLE_THINKING=false` · `LLM_TEMPERATURE=0.1` · `LLM_NUM_CTX=8192` · `LLM_SEED=`(empty→nondeterministic)
  - Default is the local 1.7B (100% GPU on 4GB). Switch via `LLM_MODEL` to `qwen3.5:4b-q4_K_M`
    (richer, ~48% CPU) or the cloud `gpt-oss:120b-cloud` (benchmarking only — see Hard rules).
  - `LLM_NUM_CTX` caps the generation context. A model's native default can be huge
    (qwen3.5 = 262144), inflating the KV cache to ~15GB and forcing **100% CPU** on a 4GB
    GPU. 8192 fits our few-K-token prompts with headroom.
- `EMBEDDING_MODEL=bge-m3` · `EMBEDDING_DIM=1024` · `EMBEDDING_TOKENIZER=BAAI/bge-m3`
- `MAX_CHUNK_TOKENS=500` (real-token cap; `EMBEDDING_CONTEXT_WINDOW=8192`) · `QUERY_PROMPT_PREFIX=`(empty — bge-m3 is symmetric)
- `CHUNK_STRATEGY=recursive` · `DEDUP_SIMILARITY_THRESHOLD=0.95`
- `RERANKER_MODEL=BAAI/bge-reranker-v2-m3` · `ENABLE_RERANK=true`
- `DENSE_TOP_K=20` · `BM25_TOP_K=20` · `RRF_K=60` · `RERANK_TOP_K=5`
- `REFUSAL_MESSAGE=Information non trouvée dans les documents fournis.`
- `GROUNDING_LEXICAL_THRESHOLD=0.5` · `GROUNDING_EMBEDDING_THRESHOLD=0.70`
- `CHROMA_PERSIST_DIR=data/processed/chroma` · `CHROMA_COLLECTION=internal_docs`
  (name kept from Phase 1; the data is the tax corpus)

## Index state (current)
✅ **Chroma == BM25 == 1884** · dim **1024** (bge-m3) · max chunk **500**/500 · in sync. Rebuilt
with layout-aware table extraction (text + brochure tables; was 1641 text-only). The degenerate
dotted-leader tables (incl. Brochure p132) are now rejected **at the source** in `tables.py`
(option 2), so the ingest drops **0** chunks at embed time. The NaN-skip resilience in
`embeddings.py`/`pipeline.py` (option 1) remains as a safety net. See `HANDOFF.md` for the
before/AFTER1/AFTER2 evals (retrieval + local-answer metrics identical AFTER1↔AFTER2).

## Hard rules
- **Do NOT modify the retrieval layer without explicit approval.**
- **Offline-first, ≤4B local generation is the rule.** The DEFAULT generation LLM is local
  (`qwen3:1.7b-q4_K_M`) and the system runs fully offline. `gpt-oss:120b-cloud` is an
  EXPLICIT, documented EXCEPTION for quality benchmarking only (set `LLM_MODEL`, needs
  `ollama signin`); it sends prompt+context to Ollama's cloud. **Retrieval + verifier ALWAYS
  stay local.** Do not make cloud the default.
- **Verifier stays deterministic — no LLM-as-judge.** Never weaken it to raise scores.
- **Never inflate grounding scores**: a mis-cited (but true) figure still FAILS its sentence.
- Answers in **French**; refusal is the EXACT string above.
- Token cap is measured with the model's REAL tokenizer; the resilient embedder is the
  safety net for the residual HF↔Ollama (llama.cpp) tokenizer mismatch.

## Commands
> **Windows + OneDrive gotcha:** `uv sync` can fail with hardlink/"access denied" errors.
> Use `uv sync --extra dev --link-mode=copy`, then run everything with `uv run --no-sync …`
> to avoid per-invocation reinstall churn. Long ingests may auto-background.

```bash
uv sync --extra dev --link-mode=copy           # set up env
uv run --no-sync python scripts/check_ollama.py # verify Ollama + models pulled
uv run --no-sync python scripts/ingest.py --reset            # clean ingest of data/raw/
uv run --no-sync python scripts/ingest.py --all-strategies   # dry-run chunk counts/strategy
uv run --no-sync python scripts/search.py "..." --k 5        # retrieval + trace
uv run --no-sync python scripts/ask.py "..." [--k N] [--think]  # grounded answer + verification
uv run --no-sync pytest                         # tests (84 currently)
uv run --no-sync ruff check .                   # lint (must stay clean)
```

## Notes
- `data/samples_engineering/` holds the old Phase-1 English sample docs (moved out of
  `data/raw/` so they are NOT ingested). `data/raw/` = tax corpus only.
- See `HANDOFF.md` for current status, latest results, and next steps.
