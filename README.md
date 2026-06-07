# RAG Fiscal — grounded, verified, **100 % local** RAG over French tax law

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![Tailwind](https://img.shields.io/badge/Tailwind-v4-06B6D4?logo=tailwindcss&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-000000?logo=ollama&logoColor=white)
![ChromaDB](https://img.shields.io/badge/ChromaDB-vector%20store-FF6F61)
![100% local](https://img.shields.io/badge/100%25-local%20%26%20offline-success)
![No cloud keys](https://img.shields.io/badge/cloud%20API%20keys-none-informational)

> A retrieval-augmented Q&A system over French tax documentation (DGFiP *brochure
> pratique*, service-public.fr) that answers in French **with inline `[n]` citations
> whose every figure is machine-verified against the cited passage** — and refuses
> when the corpus doesn't support an answer. It runs **fully offline** on a 4 GB
> laptop GPU via Ollama: no cloud APIs, no API keys, no data leaving the machine.

**Why it's non-trivial:** anyone can wire an LLM to a vector store. The hard part is
*trust*. This system pairs hybrid retrieval + a cross-encoder reranker with a
**deterministic, no-LLM-as-judge verifier** that checks every euro amount, %, year and
form-box code in the answer against the exact chunk it cites — so a confidently-worded
wrong number is **caught, not rubber-stamped**.

---

## Highlights (real eval numbers, n = 18 labelled French tax Q/A)

| Retrieval | Faithfulness (verifier) |
|---|---|
| **hit-rate@10 = 1.00** (answer page always retrieved) | **97 % citation precision** (1 mis-cited figure / 35) |
| **MRR = 0.75** · recall@5 = 0.63 | **55 % mean grounding** on the terse local 1.7 B model |
| nDCG@10 = 0.75 | **0 hallucinated refusals** — refuses cleanly when unsupported |

Measured by `scripts/evaluate.py` over `src/rag/evaluation/datasets/fr_tax_eval.json`
(seed = 0). Retrieval + the verifier are **identical** across generation backends; only
the LLM changes. Full breakdown ↓ and in the **[case study](docs/CASE_STUDY.md)**.

---

## Architecture

```
  French tax PDFs (DGFiP / service-public.fr)
          │
          ▼
   ┌──────────────┐   real bge-m3 tokenizer, offset-based lossless split,
   │   ingest +   │   recursive chunking (≤ 500 tok), dedup (cosine > 0.95),
   │    chunk     │   layout-aware table extraction
   └──────┬───────┘
          ▼
   ┌──────────────┐   Ollama /api/embed · bge-m3 (multilingual, 1024-d, 8192 window)
   │    embed     │   resilient: re-splits any chunk Ollama rejects for context length
   └──────┬───────┘
          ▼
   ┌─────────────────────────────┐
   │   HybridStore (kept in sync) │
   │   ┌────────────┐ ┌─────────┐ │
   │   │  ChromaDB  │ │  BM25   │ │   dense semantic  +  sparse keyword
   │   │  (dense)   │ │(sparse) │ │
   │   └─────┬──────┘ └────┬────┘ │
   └─────────┼─────────────┼──────┘
             └──── RRF ─────┘          Reciprocal Rank Fusion (k=60, rank-based)
                   │
                   ▼
   ┌──────────────────────────┐
   │  cross-encoder reranker  │       bge-reranker-v2-m3 (local, GPU) → keep top-5
   └──────────┬───────────────┘
              ▼
   ┌──────────────────────────┐
   │   grounded generation    │       qwen3:1.7b-q4_K_M via Ollama /api/chat
   │   (French, [n] cites)    │       strict prompt: cite the chunk holding the figure
   └──────────┬───────────────┘
              ▼
   ┌──────────────────────────┐       per claim-sentence, NO LLM judge:
   │  DETERMINISTIC VERIFIER   │       • every figure must appear in the cited chunk
   │  (the key deliverable)    │       • mis-cited → flagged · absent → hallucination
   └──────────┬───────────────┘       • similarity never rescues a wrong number
              ▼
        FastAPI  POST /query  ──►  Next.js front (citations · per-sentence verdict)
```

---

## Stack

| Concern | Tool | Why this choice |
|---|---|---|
| Dense embeddings | **bge-m3** (Ollama) | Multilingual, strong **French** recall, native 1024-d, 8192-token window. An English-centric model badly under-retrieves French. |
| Sparse retrieval | **rank_bm25** | Catches exact tokens dense search misses — form codes, box numbers, `2042`, `1 807 €`. |
| Fusion | **RRF (k = 60)** | Rank-based, so it fuses dense + BM25 **without** calibrating a cosine against a BM25 score. |
| Reranking | **bge-reranker-v2-m3** (cross-encoder) | A precision stage run only on the small fused candidate set; ~5.6× faster on GPU (cu126). |
| Generation | **qwen3:1.7b-q4_K_M** (Ollama) | ≤ 4 B fits **100 % on a 4 GB GPU** (~6 s/query) and stays grounded. Cloud `gpt-oss:120b` is an opt-in benchmark only. |
| Verifier | **hand-written, deterministic** | No LLM-as-judge: an LLM grading an LLM rubber-stamps hallucinations. Figures are checked literally. |
| Vector store | **ChromaDB** (file-based) | Local, zero-infra, persisted on disk; kept in lockstep with the BM25 index. |
| API | **FastAPI** + pydantic | Typed request/response, OpenAPI, CORS for the browser front; backend errors surface as 503. |
| Front | **Next.js 16 · React 19 · Tailwind v4 · shadcn/ui** | Portfolio UI: animated health badge, citation hover-cards, per-sentence verdicts, dark mode. Strict HTTP client of the API. |
| Tooling | **uv** · ruff · pytest | Fast, reproducible Python env; lint + 125 tests green. |

---

## Quickstart (3 commands)

**Prerequisites:** [Ollama](https://ollama.com/download) running, and [`uv`](https://docs.astral.sh/uv/).

```bash
ollama pull bge-m3 && ollama pull qwen3:1.7b-q4_K_M   # 1. pull the local models
uv sync --extra dev --link-mode=copy                  # 2. set up the Python env
uv run --no-sync uvicorn rag.api.main:app --app-dir src --reload   # 3. serve → http://localhost:8000/docs
```

Then ask a question from the CLI or over HTTP:

```bash
uv run --no-sync python scripts/ask.py "Quel est le plafond du quotient familial ?"

curl -s http://localhost:8000/query -H 'Content-Type: application/json' \
  -d '{"question":"Quel est le plafond du quotient familial ?","top_k":5}'
```

> First run downloads the ~2 GB cross-encoder reranker from Hugging Face (cached after).
> On a 4 GB GPU, start Ollama with `OLLAMA_KEEP_ALIVE=0` so it evicts the embedder before
> loading the generator. The corpus PDFs are not in the repo — drop French tax PDFs in
> `data/raw/` and run `uv run --no-sync python scripts/ingest.py --reset`.

---

## Frontend (Next.js)

A premium portfolio UI under [`frontend/`](frontend/) that talks to the API over HTTP only
(no shared code, no direct Chroma/Ollama access). Animated `/health` badge, citation
**hover-cards** linked to the source passages, a per-sentence **verification panel**
(✅ étayée / ❌ *mal cité* / ❌ *hallucination*), reranked-passage cards with relevance
bars, elegant 503/refusal states, and a polished light/dark theme.

```bash
cd frontend
npm install
npm run dev        # → http://localhost:3000   (API expected at NEXT_PUBLIC_API_URL)
```

Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` (default `http://127.0.0.1:8001`).
The API's CORS allow-list covers both `localhost:3000` and `127.0.0.1:3000` out of the box.

---

## Key engineering decisions

- **4 GB-VRAM ceiling, treated as a constraint, not an afterthought.** The default
  generation model (`qwen3:1.7b-q4_K_M`) is chosen to fit **100 % on GPU** (~2.4 GB,
  ~6 s/query). `LLM_NUM_CTX` is capped at 8192 because the model's native default (262 k)
  inflates the KV cache to ~15 GB and forces 100 % CPU. The reranker (~2.2 GB) + generator
  don't co-fit, so the eval harness runs retrieval and generation as **two processes**.
- **Offline-first, with one honest, documented exception.** Everything runs on Ollama with
  no keys. A cloud backend (`gpt-oss:120b-cloud`) exists **only** for quality benchmarking
  and is never the default — and even then, **retrieval + the verifier always stay local**.
- **The verifier is deterministic on purpose.** Each claim-sentence is checked against its
  cited chunk(s): every figure (€/%/year/box code) must appear there — French
  thousands-spacing normalized (`1 807 €` == `1807€`) — plus content-word overlap with a
  high-threshold bge-m3 similarity *rescue* for paraphrase. **Similarity never rescues a
  wrong number.** A mis-cited-but-true figure still **fails** its sentence; scores are never
  inflated to look better.
- **Hybrid RRF + cross-encoder rerank over a single retriever.** Dense misses exact tokens;
  BM25 misses paraphrase; RRF fuses both by rank; the cross-encoder adds a final precision
  pass on the cheap candidate set.
- **Token cap measured with the model's REAL tokenizer**, not tiktoken (which mis-counts
  French badly enough to overflow the real window). The splitter cuts on true token offsets,
  losslessly. A **resilient embedder** re-splits any chunk Ollama still rejects — reacting to
  the model's ground truth rather than guessing.

More — including the table-extraction trade-off and the local-vs-cloud grounding tension — in
the **[case study](docs/CASE_STUDY.md)**.

---

## Evaluation (n = 18, seed = 0)

`scripts/evaluate.py` scores each question against the real `(source_file, page)` holding the
answer. Retrieval + verifier are unchanged; only the generation model varies.

**Retrieval (top-k = 10):** recall@1/3/5/10 = 0.32 / 0.58 / 0.63 / 0.81 · **MRR 0.75** ·
nDCG@5/10 = 0.61 / 0.75 · **hit-rate@10 = 1.00**.

**Grounded answers (local default vs optional cloud):**

| Backend | Mean grounding | Claims | Mis-cited | Hallucinated | Refused |
|---|---|---|---|---|---|
| `qwen3:1.7b-q4_K_M` (local) | **55 %** | 1.9 | 1 / 35 | 4 | 0 |
| `gpt-oss:120b-cloud` (opt-in) | 72 % | 2.4 | 3 | 3 | 0 |

The terser local model is *more groundable* per claim (97 % citation precision); the richer
cloud model says more and earns a higher mean grounding. The verifier flags every miss in
both — **scores move because citations change, never because the check was weakened.**

---

## Docker

The full stack (FastAPI **API** + Streamlit **dashboard**) is containerised with a multi-stage
`Dockerfile` + `docker-compose.yml`; **Ollama stays on the host** (`host.docker.internal`) so
containers share your local models and GPU, and the Chroma store is a bind-mounted volume.

> ⚠️ **Status: assets written, full smoke-test pending a Docker host** (none was available in
> the dev environment). The compose YAML is validated; first real `docker compose up` may need
> minor fixes (torch CPU wheel in the slim image, `host.docker.internal` on Linux). See
> `HANDOFF.md`.

```bash
./scripts/seed.sh                 # build → check host Ollama → ingest if empty → up
docker compose up -d              # API :8000 · dashboard :8501
```

---

## Project docs

- **[Case study](docs/CASE_STUDY.md)** — problem → approach → eval numbers → engineering decisions.
- **[Demo script](docs/DEMO_SCRIPT.md)** — a timed ≤ 4 min walkthrough (answer → citations → verdict).
- `CLAUDE.md` / `HANDOFF.md` — architecture reference and the running engineering log.

## Development

```bash
uv run --no-sync pytest -p no:faulthandler   # 125 tests
uv run --no-sync ruff check .                # lint
cd frontend && npx tsc --noEmit && npm run lint && npm run build
```

## Repository layout

```
src/rag/
  config.py          pydantic-settings (embedding-window guard, CORS, …)
  ingestion/         load · tokenizer · chunk · embed · dedup · table extraction · store
  retrieval/         dense (bge-m3) · sparse (BM25) · RRF · cross-encoder rerank
  generation/        grounded LLM answer · prompt · DETERMINISTIC verifier
  evaluation/        recall@k / MRR / nDCG metrics + labelled French tax set
  api/               FastAPI: /health · /query · /documents
  dashboard/         Streamlit UI over the live API (optional extra)
frontend/            Next.js 16 portfolio UI (HTTP client of the API)
scripts/             check_ollama · ingest · search · ask · evaluate
data/raw, data/processed   corpus PDFs / Chroma store (git-ignored)
```

---

*Corpus: public French tax documentation (DGFiP, service-public.fr). Built as a portfolio
project to demonstrate trustworthy, offline RAG under real hardware constraints.*
