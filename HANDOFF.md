# HANDOFF — resume point

_Last updated: 2026-06-07 (Phase 7.2 — premium shadcn UI on the Next.js front). Read `CLAUDE.md` first for architecture/config/commands._

## 🗓️ Session close — 2026-06-07 (Phase 7.2 — premium shadcn UI, Question page)

**Resumed green, then did a UI-only pass on the Next.js front** to make it
read like a high-end "AI-engineer portfolio". **Scope was strictly the
Question page** (no Corpus page, no retrieval toggle this round). Did NOT
touch the backend at all: retrieval/reranker/verifier/generation/chunking/
embeddings/API/schemas/service AND the Streamlit dashboard AND the eval
dataset are ALL UNCHANGED. The front remains a strict HTTP client of the API
(no shared code, no direct Chroma/Ollama, no hardcoded model ids). Refusal is
still rendered as the **exact API string**; cloud is never the default (the
front can't influence the backend).

**Health at resume / close (front + python):**
- Front: `npx tsc --noEmit` ✅ · `npm run lint` ✅ (0 problems) · `npm run build`
  ✅ (Turbopack, compiled 1.86 s, 4/4 static pages, 0 errors). `next start`
  smoke-test → **HTTP 200**, SSR renders the header wordmark + question card.
- Python (untouched): `ruff check .` → **All checks passed!** (pytest not
  re-run — zero Python files changed; last known **122 passed**).
- Index: **Chroma 1884 == BM25 1884**, in sync (no ingest this session).

**shadcn properly initialised (was hand-rolled before):**
- Added `frontend/components.json` (new-york · zinc · cssVariables · lucide ·
  RSC/TSX · aliases). This is what makes the **shadcn MCP** usable in-project.
- Rewrote `src/app/globals.css` to the **full shadcn v4 oklch token system**
  (light + `.dark`), plus two extra semantic ramps the verifier UI needs
  (`--success`, `--warning`) and a restrained indigo→violet **brand** accent
  (`--brand`, `--brand-2`). Added `@import "tw-animate-css"`, a faint radial
  brand glow on `body`, branded `::selection`, a `.brand-gradient` wordmark
  helper, and a `shimmer` keyframe. **No `next/font`** — Google-font download
  at build time would fail behind the corporate TLS proxy, so the premium look
  uses a refined system stack (build stays offline-safe).

**Components installed via the shadcn MCP** (`npx shadcn@latest add …`, the
exact command the MCP returned — created 9, refreshed 5):
- NEW: `tooltip`, `hover-card`, `progress`, `separator`, `sonner`, `alert`,
  `scroll-area`, `spinner`, `kbd`.
- REFRESHED to the new-york token-based versions: `button`, `card`, `badge`,
  `textarea`, `skeleton`.
- Pulled in `radix-ui` (unified pkg) + `sonner` + `tw-animate-css` deps.
- **Two required local patches after install:**
  1. `ui/sonner.tsx` shipped `import { useTheme } from "next-themes"` —
     **not a dependency here** (this project has its own
     `useSyncExternalStore` theme store). Repointed it to
     `@/components/theme-provider` so the toaster follows the toggle. Without
     this the build would have failed on a missing module.
  2. `ui/badge.tsx` — extended the cva with `success` / `warning` / `muted` /
     `brand` variants (the verifier panel + health badge rely on them; stock
     shadcn only ships default/secondary/destructive/outline). Also added a
     `brand` gradient variant to `ui/button.tsx` for the CTA, and cleaned
     `ui/input.tsx` (it still had a duplicate zinc-hardcoded `Textarea` — now a
     single token-based `Input`; nothing imported the old one).

**UI rebuild (Question page only):**
- **Header** (`header.tsx`): gradient brand square + `brand-gradient` wordmark
  with a "grounded · vérifié · local" subline, tagline badge, backdrop-blur,
  hairline brand gradient on the bottom edge.
- **Health badge** (`health-badge.tsx`): same `useSyncExternalStore` polling
  store (unchanged logic), but the verdict now lives in a **Tooltip** with
  endpoint/LLM/embeddings/last-checked rows; animated ping dot when OK, pulsing
  dot when down.
- **Theme toggle**: cross-fading sun/moon (rotate+scale) + tooltip.
- **Layout**: wrapped in `TooltipProvider`, mounted `<Toaster/>` (sonner),
  switched to color-token classes, refined footer.
- **Question card**: brand top-bar, Sparkles title, suggestion **chips**,
  `Kbd` ⌘+↵ hint, **brand-gradient CTA** with `Spinner`, pedagogical cold-start
  note. `useTransition` pending state unchanged.
- **Verdict bar**: new `grounding-gauge.tsx` (pure-SVG radial gauge, tone-
  coloured, animated arc) + verdict label + clean/mal-cité/hallucination
  badges + backend + latency.
- **Answer** (`answer-text.tsx`): inline `[n]` markers are now **HoverCards**
  previewing the cited passage (source · page · section · snippet) and, on
  click, smooth-scrolling to the matching passage card. Unresolved markers get
  a struck-through chip + explanatory tooltip.
- **Verification panel** (`sentence-check-item.tsx`): coloured left accent,
  ✅/❌ icons, lexical/embedding metrics, soft `warning`/`destructive` badges
  naming **mal cité** vs **hallucination** with the exact figures.
- **Reranked passages**: per-passage **Progress bar** (cross-encoder logit →
  sigmoid relevance %, raw rerank/RRF in a tooltip) + `ScrollArea` for the full
  text; highlight ring when a citation jumps to it.
- **States**: API-down/422/other raise a **sonner toast** + an elegant
  `Alert`; refusal renders the exact string inside a muted `Alert`; skeletons
  mirror the result layout while pending.

**Files (all under `frontend/`, no backend file touched):**
- NEW: `components.json`, `src/components/grounding-gauge.tsx`,
  `src/components/ui/{tooltip,hover-card,progress,separator,sonner,alert,scroll-area,spinner,kbd}.tsx`.
- REWRITTEN: `src/app/{globals.css,layout.tsx,page.tsx}`,
  `src/components/{header,health-badge,theme-toggle,answer-text,sentence-check-item}.tsx`,
  `src/components/ui/{button,card,badge,textarea,skeleton,input,sonner}.tsx`.
- `package.json` gained `radix-ui`, `sonner`, `tw-animate-css`.
- Unchanged: the typed API client (`src/lib/{api,types,utils,external-store}.ts`
  + `types.test-fixtures.ts`) and `theme-provider.tsx` (store logic).

**Suggested screenshots for the portfolio (light + dark each):**
1. Header + question card with the suggestion chips + ⌘↵ hint.
2. A grounded answer: verdict gauge at 100 %, `[n]` HoverCard open over a
   citation, right-rail passages with the relevance Progress bars.
3. A **mis-cited / hallucination** case: the per-sentence panel showing the
   amber "mal cité" + rose "hallucination" badges with the named figures (the
   money shot — the deterministic verifier catching the small model).
4. API-down state: the sonner toast + red `Alert` (stop `uvicorn` to capture).
5. A refusal: the muted `Alert` with the exact `REFUSAL_MESSAGE`.

### NEXT — do this first
1. **Page Corpus** (`/documents`) — list the 15 indexed source files with
   chunk/page/token counts + a filter input. Pure read of the existing
   `/documents` endpoint, no API change. Now trivial: the shadcn kit
   (`table`/`input`/`badge`/`scroll-area`) + tokens are all in place. Add a
   nav link in `header.tsx`.
2. **Toggle retrieval hybride ↔ dense seul** — needs a small API change
   (expose `RetrieverConfig` in the request schema) + a `Switch`/`Tabs` in the
   question card. Deferred this round on purpose.
3. **Polish (deferrable):** render the `thinking` block as a `Collapsible`
   `<details>` when present; show the retrieval trace inline when
   `include_trace=true`; a subtle latency ring.
4. **Docker for the front** + **re-record the demo** with this Next.js UI (it
   now looks the part) — see the Phase 7 / Phase 6 sections below.
- Constraints (unchanged): keep retrieval/reranker/verifier/generation/
  chunking/embeddings AND the eval dataset UNCHANGED; answers in French; refusal
  is the exact configured string; cloud never the default; the front stays a
  strict HTTP client (no shared code, no direct Chroma/Ollama, no hardcoded
  model ids). New: shadcn is now initialised (`components.json`) — add further
  components with `npx shadcn@latest add @shadcn/<name>` (the MCP returns the
  exact command); if a component imports `next-themes`, repoint it to
  `@/components/theme-provider`.

## 🗓️ Session close — 2026-06-07 (Phase 7.1 — CORS unblock for the Next.js front)

**Resumed green, then did point 1 of NEXT** — the smallest possible API
change to unblock the browser smoke-test of the Phase 7 Next.js front.
Did NOT touch: retrieval/reranker/verifier/generation/chunking/embeddings,
the API routes, the request/response schemas, the service wiring, the
Streamlit dashboard, the FastAPI runtime, or the eval dataset. **Only
additions:** 1 env-driven setting, 1 `add_middleware` call, 2 tests, and
docs.

**Health at resume (re-verified at close):**
- `pytest -p no:faulthandler` → **122 passed** (was 120, **+2 CORS tests** — preflight echo + cross-origin GET).
- `ruff check .` → **All checks passed!**
- Index: **Chroma 1884 == BM25 1884**, in sync (no ingest this session).

**CORS on the API (NEW — `CORSMiddleware` wired):**
- `src/rag/config.py` — new setting `cors_allowed_origins: list[str]`,
  default `["http://localhost:3000"]`. Accepts a **comma-separated string**
  from `.env` (a tiny `field_validator(mode="before")` splits it; the
  setting is also a real `list[str]` when read from the env). No other
  settings touched.
- `src/rag/api/main.py` — single change: import
  `fastapi.middleware.cors.CORSMiddleware` and call
  `app.add_middleware(CORSMiddleware, allow_origins=…, allow_credentials=True,
  allow_methods=["*"], allow_headers=["*"])`. **No route, no schema, no
  service, no model touched.** `get_settings()` is read at app construction
  (the same call as the title/llm_model logger line above), so an env
  override is picked up on the next process start.
- `.env.example` — new `CORS_ALLOWED_ORIGINS=http://localhost:3000` block
  under the Logging section, with the override recipe
  (`CORS_ALLOWED_ORIGINS=http://localhost:3000,https://my-front.example`).
- `README.md` (HTTP API section) — new "CORS" paragraph: default origin,
  override recipe, and the `allow_credentials=True` reason why wildcards
  aren't supported.
- `tests/test_api.py` — **2 new tests** (`test_cors_preflight_echoes_allowed_origin`,
  `test_cors_simple_request_sets_allow_origin_header`) using the existing
  `TestClient` and the default origin. No new fixtures, no new imports —
  the same fully-offline harness the other API tests use.

**Live verification (uvicorn on :8123 with the real `rag.config`):**
- `OPTIONS /query` with `Origin: http://localhost:3000` →
  **200**, `Access-Control-Allow-Origin: http://localhost:3000`,
  `Access-Control-Allow-Methods` includes `POST`,
  `Access-Control-Allow-Headers` includes `content-type`. ✅
- `GET /health` with `Origin: http://localhost:3000` →
  **200**, `Access-Control-Allow-Origin: http://localhost:3000`, body
  `{"status":"ok", …}`. ✅
- `GET /health` with `Origin: http://evil.example` →
  **200** but **no** `Access-Control-Allow-Origin` (browser blocks the JS
  read — allow-list works, not a wildcard).

### NEXT — do this first
1. ~~Add CORS to the FastAPI API~~ — **DONE this session** (point 1 of the
   previous NEXT). The Phase 7 Next.js front can now consume the live API
   from a real browser at `http://localhost:3000` with no CORS preflight
   failures.
2. **Page Corpus** (`/documents`) — list of the 15 indexed source files
   with chunk/page/token counts, with a search/filter input. Pure read of
   the existing `/documents` endpoint, no API change.
3. **Toggle retrieval hybride ↔ dense seul** — the underlying `Retriever`
   already supports this; need to expose it in the request schema
   (`RetrieverConfig`) and wire the front. Small API + UI change.
4. **Polish** (deferrable): dedup the loading state with a useTransition
   `<output>` + optimistic latency ring; animate the highlighted citation
   on chip click; show the retrieval trace inline when
   `include_trace=true`; render the `thinking` block as a collapsible
   `<details>`.
5. **Docker for the front** — once the API has CORS, the compose file
   needs a `frontend` service (Node 22 slim, multi-stage, depends_on
   api: service_healthy, port 3000). Same pattern as the existing
   `dashboard` (Streamlit) service — copy/adapt the healthcheck and
   `next start` after `next build`.
6. **Re-record the demo** in `docs/DEMO_SCRIPT.md` with the new
   Next.js front (looks more "portfolio AI engineer" than Streamlit)
   and add a screenshot section to the case study. **CORS is no longer
   the blocker for this recording.**

- Constraints (unchanged): keep retrieval/reranker/verifier/generation/
  chunking/embeddings AND the eval dataset UNCHANGED; answers in French;
  refusal is the exact configured string; do NOT make cloud the default;
  keep `OLLAMA_KEEP_ALIVE=0` on the host's Ollama (4 GB GPU); the new
  rule: the front is a strict HTTP client — no shared code with the
  backend, no direct Chroma/Ollama access, no hardcoded model ids.
- **NEW CORS convention:** the API is now browser-consumable. Any future
  route added to `rag.api.main` automatically inherits the CORS policy
  (CORSMiddleware is app-level). If a new surface needs stricter
  defaults (e.g. a write endpoint), add a route-level dependency
  rather than touching the middleware.

## 🗓️ Session close — 2026-06-07 (Phase 7 — Next.js portfolio front, foundations)

**Resumed green, then started Phase 7** (the "alternative to Streamlit" item the
portfolio needed). Did NOT touch the backend: retrieval/reranker/verifier/
generation/chunking/embeddings/API/eval dataset all UNCHANGED. The Streamlit
dashboard (Phase 5b) stays intact. No git commits, no Docker build (still
absent on this machine — the bundled Docker assets from Phase 5c remain
validated-only).

**Health at resume (all green, re-verified at close):**
- `scripts/check_ollama.py` ✅ — Ollama up (18 models), **bge-m3** + **qwen3:1.7b-q4_K_M** present.
- `pytest -p no:faulthandler` → **120 passed** (no Python touched).
- `ruff check .` → **All checks passed!**
- Index: **Chroma 1884 == BM25 1884**, dim 1024, **in sync** (no ingest this session).

**Phase 7 Next.js front (NEW — under `frontend/`, pure client of the API):**
- **Stack:** Next.js **16.2.7** (App Router, Turbopack, React 19, TS strict)
  + Tailwind v4 (PostCSS, `@theme inline`) + **shadcn-style primitives
  hand-rolled** (Button/Card/Badge/Input/Textarea/Skeleton, cva variants,
  no radix dep) + `lucide-react` 1.17. No `next-themes` — a 90-line
  `useSyncExternalStore`-based `ThemeProvider` covers the same ground.
- **Layout:** sticky header (brand + tagline + **`/health` badge with
  30 s polling, green pulse when OK / red when down** + dark-mode toggle),
  centred max-w-6xl shell, footer with link to `/docs` and a "CORS à venir"
  note.
- **Page `Question` (`src/app/page.tsx`):** textarea + 3 suggestion chips
  (plafond du quotient familial / barème IR / case 2042) + Cmd/Ctrl-Enter
  shortcut; pending state = skeleton mirroring the result layout (cold
  /query can take ~2 min on 4 GB GPU — surfaced with a pedagogical note);
  on success: verdict card (Grounding %, Backend, latency) → answer with
  **inline `[n]` chips** (clickable → scrolls the matching citation card)
  → **verification panel per sentence** (✅ étayée / ❌ mal cité / ❌
  hallucination, with the named figures, lexical overlap, embedding
  similarity, cited markers) → right rail with **citations list** and
  **reranked source passages** (rerank + RRF scores, full text). Banner
  variants: **503** "Backend de génération/retrieval indisponible" + link
  to `/docs`; **422** "Question invalide" + detail; refus = the **exact
  `REFUSAL_MESSAGE` string** from the server, never rewritten.
- **Typed API client (`src/lib/api.ts` + `src/lib/types.ts`):** Pydantic
  mirrors of `HealthResponse` / `DocumentsResponse` / `QueryResponse` /
  `Citation` / `SentenceCheck` / `FigureFinding` / `RetrievedSource` /
  `LatencyBreakdown` / `QueryRequest`. `ApiError` carries a French,
  UI-ready message + HTTP status. Timeouts: 10 s for `/health`+`/documents`
  (keeps the header badge snappy), 5 min for `/query` (cold GPU). Only
  sends optional fields when set, so the server defaults apply. **Compile-
  time fixtures (`src/lib/types.test-fixtures.ts`)** catch any drift
  between the Python `schemas.py` and the TS mirror on the next `tsc` pass.
- **Client-store pattern:** external `getSnapshot`/`subscribe` stores for
  theme and health polling, consumed via `useSyncExternalStore` —
  intentionally no `useEffect`+`setState` (React 19's new strict
  `react-hooks/set-state-in-effect` lint rule is satisfied).
- **Pre-paint theme script** in `<head>` eliminates the flash-of-wrong-
  theme on reload.
- **Env:** `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) via
  `.env.example` + `.env.local` (gitignored).
- **Linter/Build clean:** `npx tsc --noEmit` ✅ · `npm run lint` ✅ (eslint
  with `eslint-config-next/core-web-vitals` + `…/typescript` — both
  pass, including the 19 lint rules that fired on the first draft and
  pushed me to the `useSyncExternalStore` + unescaped-entity fixes) ·
  `npm run build` ✅ (Turbopack, 1.66 s compile, 4/4 static pages, 0
  errors). Dev server returns 200, SSR renders the full shell with the
  pre-paint theme init in the head.
- **TODO — NOT in this Phase 1:** CORS on the FastAPI API (browser → :8000
  blocked without it; tracked in NEXT). The API client itself, the types,
  the rendering and the SSR shell are all wired up and waiting — a 1-line
  CORS middleware on `rag.api.main` unblocks the live browser test.

**Files added (no existing file edited except `frontend/.gitignore` for the
`.env.example` exception and removal of the default Next.js SVGs from
`public/`):**
- `frontend/package.json`, `tsconfig.json`, `next.config.ts`,
  `eslint.config.mjs`, `postcss.config.mjs`, `next-env.d.ts`,
  `README.md`, `.env.example`, `.env.local`
- `src/app/layout.tsx`, `src/app/page.tsx`, `src/app/globals.css`
- `src/components/header.tsx`, `health-badge.tsx`, `theme-provider.tsx`,
  `theme-toggle.tsx`, `answer-text.tsx`, `sentence-check-item.tsx`
- `src/components/ui/{button,card,badge,input,textarea,skeleton}.tsx`
- `src/lib/{api,types,utils,external-store}.ts` + `types.test-fixtures.ts`
- `scripts/smoke-api.ts` (live-API dev script; not part of the build)

**Launch commands (recorded in `frontend/README.md`):**
```bash
# terminal 1 — API
cd /path/to/rag-fiscal      # the project root
$env:PYTHONPATH="src"
uv run --no-sync uvicorn rag.api.main:app --reload

# terminal 2 — front
cd frontend
npm install
npm run dev   # -> http://localhost:3000
```

**Index / API / verifier / cloud rule / refusal string / cloud-not-default:**
ALL UNCHANGED. The front is a strict HTTP client; it cannot influence the
RAG behaviour.

### NEXT — do this first
1. **Add CORS to the FastAPI API** (one middleware line, the smallest
   possible API change). Suggested policy: allow `http://localhost:3000`
   by default, configurable via a new `CORS_ALLOWED_ORIGINS` env var
   (comma-separated). Required so the browser isn't blocked when the
   front calls `:8000` — the only reason a real `npm run dev` browser
   smoke-test still fails today. **No other backend change should ship
   in the same commit.**
2. **Page Corpus** (`/documents`) — list of the 15 indexed source files
   with chunk/page/token counts, with a search/filter input. Pure read of
   the existing `/documents` endpoint, no API change.
3. **Toggle retrieval hybride ↔ dense seul** — the underlying `Retriever`
   already supports this; need to expose it in the request schema
   (`RetrieverConfig`) and wire the front. Small API + UI change.
4. **Polish** (deferrable): dedup the loading state with a useTransition
   `<output>` + optimistic latency ring; animate the highlighted citation
   on chip click; show the retrieval trace inline when
   `include_trace=true`; render the `thinking` block as a collapsible
   `<details>`.
5. **Docker for the front** — once the API has CORS, the compose file
   needs a `frontend` service (Node 22 slim, multi-stage, depends_on
   api: service_healthy, port 3000). Same pattern as the existing
   `dashboard` (Streamlit) service — copy/adapt the healthcheck and
   `next start` after `next build`.
6. **Re-record the demo** in `docs/DEMO_SCRIPT.md` with the new
   Next.js front (looks more "portfolio AI engineer" than Streamlit)
   and add a screenshot section to the case study.

- Constraints (unchanged): keep retrieval/reranker/verifier/generation/
  chunking/embeddings AND the eval dataset UNCHANGED; answers in French;
  refusal is the exact configured string; do NOT make cloud the default;
  keep `OLLAMA_KEEP_ALIVE=0` on the host's Ollama (4 GB GPU); the new
  rule: the front is a strict HTTP client — no shared code with the
  backend, no direct Chroma/Ollama access, no hardcoded model ids.

## 🗓️ Session close — 2026-06-07 (Phase 6 portfolio — demo script + case study)

**Resumed green, then started Phase 6** because **Docker is NOT available on this machine** (no
`docker` in PATH; Docker Desktop not installed — `%ProgramFiles%\Docker` absent). Per the resume
instruction's fallback ("Si Docker n'est PAS dispo ici, ne bloque pas : passe à la Phase 6 portfolio"),
I did the Docker-smoke-test NEXT only as a no-op finding and moved to the portfolio deliverables.
Did NOT touch retrieval/reranker/verifier/generation/chunking/embeddings or the eval dataset — only
added two docs under `docs/`.

**Health at resume (all green, re-verified this session):**
- `scripts/check_ollama.py` ✅ — Ollama reachable (18 models), **bge-m3** + **qwen3:1.7b-q4_K_M** present.
  (Had to `ollama serve` first — server wasn't running; started it with `OLLAMA_KEEP_ALIVE=0`.)
- `pytest -p no:faulthandler -q` → **120 passed**, exit 0 (2 deprecation warnings, benign).
- `ruff check .` → **All checks passed!**
- Index: **Chroma 1884 == BM25 1884**, dim 1024, **in sync** (checked via HybridStore.count() vs
  load_bm25_payload()['ids']).

**Docker status (unchanged from last session, now confirmed on THIS machine too):** `docker` is not
installed here, so the live smoke-test of `Dockerfile`/`docker-compose.yml` is **still pending a Docker
host**. The compose YAML + multi-stage Dockerfile were validated by PyYAML last session; the noted
first-fixes (torch CPU wheel in slim image, `host.docker.internal` on Linux, optional `env_file` needs
Compose ≥ 2.24) remain TODO for whoever runs it on Docker. Nothing changed in the Docker assets.

**Phase 6 portfolio (NEW — pure docs, zero code/dataset change):**
- `docs/DEMO_SCRIPT.md` — a **timed ≤ 4 min** screen-capture script (target 3:45): pre-flight
  commands, 5 scenes (problem → "it's local" → grounded cited answer → **deterministic verifier
  catching a miss** + optional cloud-toggle beat → refusal + eval headline), timing table, recording
  tips. Keyed on the dashboard's real French labels (Réponse / Citations / Vérification par phrase) and
  the steady-state ~6 s local latency. Honest about `LLM_SEED` non-determinism.
- `docs/CASE_STUDY.md` — full write-up: problem → approach (hybrid retrieval + RRF + cross-encoder
  rerank + **deterministic, no-LLM-judge verifier**) → **eval numbers** → engineering decisions
  (4 GB-VRAM ceiling, offline-first + documented cloud exception, robust ingestion) → next steps.
  Numbers pulled straight from `data/processed/eval_results_after2.json` (n=18, seed=0):
  - Retrieval: hit-rate@10 **1.00**, MRR **0.75**, recall@1/3/5/10 = 0.32/0.58/0.63/0.81,
    nDCG@5/10 = 0.61/0.75.
  - Faithfulness (verifier grounding, mean): local `qwen3:1.7b` **55 %** (1.9 claims, 236 ch,
    **1/35 mis-cited ≈ 97 % citation precision**, 4/35 halluc, 0 refused); cloud `gpt-oss:120b`
    **67 %** (2.2 claims, 362 ch, 2/40 mis-cited, 3/40 halluc).
  - The honest tension framed as a feature: terser local model is more "groundable"; richer table
    context helps the cloud model but the terse 1.7B cites the extra figures imprecisely — verifier
    flags every miss; scores move because citations change, never because the check was weakened.

**Split `scripts/evaluate.py` into 2 processes (DONE this session — script only, no RAG/dataset change):**
- **Why:** on the 4 GB GPU the in-process cross-encoder reranker (~2.2 GB) + qwen3 (~2.4 GB) don't
  co-fit, so the single-process GPU eval offloaded generation to CPU and **timed out**. Now the
  retrieval phase persists the cached contexts to disk and **exits** (freeing the reranker's GPU
  memory); the generation phase reloads the contexts **without constructing a `Retriever`** (the
  reranker never loads), leaving the GPU free for qwen3.
- **How:** `evaluate.py` gained `--phase {all,retrieval,generation}` (default `all` orchestrates the
  two as **sequential subprocesses** — still one command), `--contexts` (intermediate cache, default
  beside `--out`) and `--keep-contexts`. Contexts round-trip via pydantic `RetrievedChunk.model_dump`/
  `model_validate` — `RetrievedChunk`/`Chunk` untouched. Output JSON shape unchanged. ruff clean.
- **GPU run COMPLETED (the first time the local generation pass finished on GPU):**
  `--backends qwen3:1.7b-q4_K_M --out data/processed/eval_results_gpu_split.json`, `OLLAMA_KEEP_ALIVE=0`,
  HF offline. Generation ran at **~6–12 s/answer (no timeout)** — fix validated.
  - Retrieval (n=18, top_k=10): recall@1/3/5/10 = 0.32/0.58/0.63/**0.79**, MRR **0.752**,
    nDCG@5/10 = 0.618/0.752, hit-rate **1.00** (identical to AFTER2 except the known recall@10
    0.81→0.79 CPU↔GPU float wobble at the rank-10 boundary).
  - Local `qwen3:1.7b` answers (GPU): mean grounding **46 %** (was 55 % on the earlier CPU run),
    2.2 claims, 274 ch, **1 mis-cited**, 5 halluc, 0 refused. The drop vs CPU is **not** a verifier
    change: it's (a) the rank-10 context wobble feeding slightly different top-5 passages + (b)
    GPU-vs-CPU generation divergence at temp 0.1 — i.e. inputs changed, the deterministic check did
    not. Cloud backend NOT re-run (offline-first; the cloud pass had no VRAM issue and is unchanged
    from AFTER2's 67 %).

**Index:** unchanged — Chroma **1884** == BM25 **1884**, in sync, dim 1024. No ingest this session.
**Repo:** still NOT a git repository — changes are on disk only.
**Health at close:** `pytest -p no:faulthandler` **120 passed** (exit 0) · `ruff` clean (re-verified
after the evaluate.py split).

### NEXT — do this first
1. **Smoke-test Docker on a machine that HAS Docker** (still none here). `pwsh scripts/seed.ps1` or
   `./scripts/seed.sh`; set `HF_CACHE_DIR` to the host HF cache to skip the 2 GB reranker download.
   Likely first fixes: torch CPU wheel in the slim image; `host.docker.internal` on Linux; Compose
   < 2.24 vs the optional-`env_file` syntax.
2. **Record the demo** from `docs/DEMO_SCRIPT.md` (needs a live screen capture — can't be done headless
   here) and link both `docs/` files from the README portfolio section.
3. ~~Optional hardening: split `scripts/evaluate.py` into retrieval + generation processes.~~ **DONE
   this session** (see the split section above; GPU local generation pass now completes, fresh numbers
   in `data/processed/eval_results_gpu_split.json`). Possible follow-up: re-run with the cloud backend
   too if a refreshed local-vs-cloud GPU table is wanted (requires `ollama signin`; leaves the machine).
- Constraints (unchanged): keep retrieval/reranker/verifier/generation/chunking/embeddings AND the eval
  dataset UNCHANGED; answers in French; refusal is the exact configured string; do NOT make cloud the
  default; keep `OLLAMA_KEEP_ALIVE=0` on the host's Ollama (4 GB GPU).

## 🗓️ Session close — 2026-06-05 (Docker / docker-compose)

**What I did:** containerised the full stack (BASWE Phase 5 containerisation part). Did NOT touch
retrieval/reranker/verifier/generation/chunking/embeddings or the eval dataset — only Docker assets,
a seed script, and docs.

**Project status:** RAG core + **FastAPI API** ✅ done + **Streamlit dashboard** ✅ done +
**Docker / docker-compose** ✅ written but ⚠ NOT yet smoke-tested (no Docker in this env). Green build.

**Health at resume (all green):** `pytest -p no:faulthandler` **120 passed** · `ruff` clean · index
**Chroma 1884 == BM25 1884**, in sync. (Re-confirmed at close — see below.)

**Docker stack (NEW / extended):**
- `Dockerfile` — now **multi-stage**: a `base` stage installs core deps once (torch CPU, chromadb,
  sentence-transformers, transformers, pdfplumber…), then two thin targets: **`api`** (uvicorn,
  :8000, healthcheck on `/health`) and **`dashboard`** (`base` + streamlit only, :8501, healthcheck on
  `/_stcore/health`). Both use a python-based HEALTHCHECK (slim image has no curl). `HF_HOME=/app/hf_cache`.
- `docker-compose.yml` — three services via a shared `&host-ollama` YAML anchor: **`api`**,
  **`dashboard`** (`depends_on api: service_healthy`, `RAG_API_URL=http://api:8000` over the compose
  net), and a profile-gated one-off **`seed`** (`python scripts/ingest.py --reset`). Ollama stays on
  the HOST (`host.docker.internal` + `extra_hosts: host-gateway`). Volumes: `./data:/app/data`
  (Chroma + raw docs persisted) and `${HF_CACHE_DIR:-./.hf_cache}:/app/hf_cache` (model cache).
  `env_file` is optional (`required: false`, needs Compose ≥ v2.24; config defaults match .env.example).
- `.dockerignore` — NEW; trims the build context to pyproject/README/src/scripts (excludes .venv,
  data, .hf_cache, tests, *.md except README — data/cache/store arrive via bind mounts).
- `scripts/seed.sh` + `scripts/seed.ps1` — NEW one-command seed+launch: build → check host Ollama
  (from a container) → ingest **only if `data/processed/chroma/chroma.sqlite3` is missing** (or
  `--reset`/`-Reset`) → `up -d api dashboard` → print URLs. Creates `.env` from `.env.example` if absent.
- `.env.example` — added a Docker-only `HF_CACHE_DIR` note; `.gitignore` ignores `./.hf_cache/`.
- `README` — "Docker" section rewritten: prereqs (host Ollama + models + `OLLAMA_KEEP_ALIVE=0`),
  seed script, manual steps, service URL table, CPU-reranker latency + HF-cache notes.

**Key facts established this session:**
- **`OLLAMA_KEEP_ALIVE` is a HOST setting** — `grep keep_alive src/` = no matches, so the app never
  sends it per request. It must be set on the host's `ollama serve`; in the container it's a no-op
  (documented as such, not relied on).
- **Host HF cache already has** `models--BAAI--bge-m3` and `models--BAAI--bge-reranker-v2-m3` at
  `%USERPROFILE%\.cache\huggingface\hub` → set `HF_CACHE_DIR` to that parent dir to skip the ~2GB
  reranker download (important behind the corporate TLS proxy that blocks fresh downloads).
- The **host Chroma index already exists** (`data/processed/chroma/chroma.sqlite3` 41MB,
  `bm25_index.pkl`), so a bind-mounted `up` reuses it immediately — the seed's ingest is for fresh
  checkouts only.

**⚠ NOT build-tested live:** `docker` is **not installed in this dev environment** (`docker: command
not found`), so I could not `docker compose build`/`up`. I validated the **compose YAML with PyYAML**
(incl. the `<<:` merge anchor — api/seed inherit correctly, dashboard has its own config). The
Dockerfile/compose follow the same host-Ollama pattern the previous minimal Dockerfile already used.
**First real run should be smoke-tested on a Docker host** (see NEXT).

**Verification at close:**
- `uv run --no-sync pytest -p no:faulthandler` → **120 passed, exit 0** (unchanged; no Python touched).
- `uv run --no-sync ruff check .` → clean (seed scripts are .sh/.ps1, not linted).
- `docker-compose.yml` parses; merged anchor verified.

**Index:** unchanged — Chroma **1884** == BM25 **1884**, in sync, dim 1024. No ingest this session.
**Repo:** still NOT a git repository — changes are on disk only.

### NEXT — do this first
1. **Smoke-test Docker on a machine with Docker** (none in this env). `pwsh scripts/seed.ps1` (or
   `./scripts/seed.sh`): confirm `docker compose build` succeeds, `check_ollama` passes from the
   container, `/health` goes healthy, the dashboard reaches the API, and a `/query` returns a grounded
   answer. Set `HF_CACHE_DIR` to the host HF cache to skip the 2GB reranker download (TLS-proxy block).
   - Likely first fixes if anything breaks: torch CPU wheel size/availability in the slim image;
     `host.docker.internal` resolution on Linux (the `extra_hosts` gateway is already set); Compose
     version < 2.24 choking on the optional-`env_file` syntax (fallback: drop it — defaults suffice).
2. **Then — Phase 6 (portfolio):** a **< 4 min demo** (script + screen capture of the dashboard
   answering a French tax question end-to-end, showing citations + the verification verdict) and a
   **case study** write-up (problem → hybrid retrieval + cross-encoder rerank + deterministic verifier
   → eval-harness results → local-first/offline design with the documented cloud-benchmark exception).
   - Optional hardening (unchanged): split `scripts/evaluate.py` into retrieval + generation
     processes so the GPU eval completes (frees the reranker's ~2.2GB before qwen3 loads).
- Constraints (unchanged): keep retrieval/reranker/verifier/generation/chunking/embeddings AND the
  eval dataset UNCHANGED; answers in French; refusal is the exact configured string; do NOT make
  cloud the default; keep `OLLAMA_KEEP_ALIVE=0` on the host's Ollama (4 GB GPU).

## 🗓️ Session close — 2026-06-05 (Streamlit dashboard)

**What I did:** resumed on a green build (Phase 5 API already DONE — did NOT re-implement it),
re-verified health, then built the **Streamlit dashboard over the live HTTP API** (next roadmap item).

**Health at resume (all green):** `check_ollama` ✅ (bge-m3 + qwen3:1.7b) · `pytest` **109 passed** ·
`ruff` clean · index **Chroma 1884 == BM25 1884**, in sync. Live-sanity-checked the API:
`/health`, `/documents` (15 docs/1884 chunks), `/query` all respond. (One `/query` run scored
grounding 0% — the 1.7B mis-cited `1 807 €`; the **deterministic verifier caught it honestly**.
Score varies run-to-run because `LLM_SEED` is empty/non-deterministic by default — not a bug.)

**Streamlit dashboard (NEW — talks to the API over HTTP only; retrieval/reranker/verifier/
generator/chunking/embeddings/eval dataset ALL untouched):**
- `src/rag/dashboard/api_client.py` — `RagApiClient` (httpx, Streamlit-free so it's unit-testable
  via `httpx.MockTransport`); maps transport/4xx/5xx failures to one French `ApiError`. Base URL via
  `RAG_API_URL` env or the sidebar.
- `src/rag/dashboard/app.py` — the UI: sidebar (API URL + live `/health` badge, backend selector
  local/cloud with a cloud "leaves the machine" warning, `top_k`, trace toggle); **Question** tab
  (grounded answer + per-sentence verification ✅/❌ with *mal cité*/*hallucination* figures named +
  citations + reranked source passages + optional thinking/trace); **Corpus** tab (`/documents`).
- `tests/test_dashboard_client.py` — **11 tests**: client request-shaping + error mapping (offline,
  MockTransport) + a Streamlit `AppTest` smoke test that renders a full fake answer with no I/O
  (skips if streamlit absent).
- `pyproject.toml` — Streamlit added as the **optional `dashboard` extra** (kept out of core deps so
  the offline RAG install stays lean). README: new "Dashboard (Streamlit)" section + dev note.

**Install/run:** `uv pip install --link-mode=copy "streamlit>=1.36.0"` (OneDrive lock → same trick as
pdfplumber; installed **streamlit 1.58.0** + pandas/pyarrow/altair…). Then `uvicorn rag.api.main:app`
in one terminal and `streamlit run src/rag/dashboard/app.py` in another.

**Verification at close:**
- `uv run --no-sync pytest -p no:faulthandler` → **120 passed** (109 + 11), 2 warnings, ~30s.
- `uv run --no-sync ruff check .` → clean.
- Live: dashboard's real `RagApiClient` hit a running uvicorn → `/health` + `/documents` correct.
- ⚠ **Benign Windows faulthandler dump:** with the `dashboard` extra installed, plain `pytest`
  prints a multi-line "access violation" SEH trace (pandas/pyarrow importing next to the already-
  loaded torch/transformers native stack). **The suite still passes, exit 0.** `import pyarrow`
  alone is clean; it only fires once torch is resident. Use `-p no:faulthandler` for clean output.
  Did NOT disable faulthandler project-wide (it's a real safety net for the native stack).

**Index:** unchanged — Chroma **1884** == BM25 **1884**, in sync, dim 1024. No ingest this session.
**Repo:** still NOT a git repository — changes are on disk only.

### NEXT — do this first
The dashboard is DONE and green. Don't re-implement it. Pick up the roadmap from here:
1. (Optional, 5 min) Eyeball the dashboard live in a browser: `uvicorn rag.api.main:app` then
   `streamlit run src/rag/dashboard/app.py` → ask "plafond du quotient familial", check the
   verification panel + corpus tab render as expected. (AppTest already proves it renders headless.)
2. **Then: Docker / docker-compose** (API + optional dashboard; Ollama stays on the host via
   `host.docker.internal`) — next roadmap item → then the portfolio README/demo polish.
   - Alternative hardening task (unchanged from before): split `scripts/evaluate.py` into a
     retrieval process and a generation process so the GPU eval completes (frees the reranker's
     ~2.2 GB before qwen3 loads) — small, low-risk; produces fresh local+cloud grounding numbers.
- Constraints (unchanged): keep retrieval/reranker/verifier/generation/chunking/embeddings AND the
  eval dataset UNCHANGED; answers in French; refusal is the exact configured string; do NOT make
  cloud the default; keep `OLLAMA_KEEP_ALIVE=0` on the 4 GB GPU.

## 🗓️ Session close — 2026-06-05 (END OF DAY)

**Project status:** RAG core complete (ingestion · hybrid retrieval · **GPU** cross-encoder rerank ·
grounded generation · deterministic verifier · eval harness) **and now exposed over a production HTTP
API**. Fully local, offline by default. Green build.

**Completed today:**
1. **GPU reranker** — torch CPU→`2.12.0+cu126`; the cross-encoder now runs on `cuda:0` (no code
   change). Rerank **~5.6× faster** (CPU 34.9s → GPU 6.2s per 40 full-chunk batch). Wheel preserved at
   `%LOCALAPPDATA%\torch-wheels\` (uv can't re-download through the corporate TLS proxy).
2. **Phase 5 — FastAPI API** — `POST /query` + `GET /documents` wired (beyond `/health`); Pydantic
   request/response schemas (OpenAPI); reuses Retriever/GroundedGenerator/HybridStore **UNCHANGED**;
   backend errors → 503; +8 API tests. Validated live: `/documents`→15 docs/1884 chunks; `/query`
   "plafond"→grounding 100%, cited Brochure p250. New files in `src/rag/api/` + `tests/test_api.py`;
   README API section + curl examples added.
3. **Eval re-run on GPU** — retrieval metrics unchanged within float noise (recall@10 **0.81→0.79**);
   local generation pass **timed out** on the 4GB VRAM ceiling (reranker 2.2GB + qwen3 2.4GB don't
   co-fit in one process). Grounding numbers unchanged from AFTER2 (deterministic).

**Quick verification (at close):**
- `uv run --no-sync pytest` → **109 passed**, 2 warnings, 15.27s.
- `uv run --no-sync ruff check .` → **All checks passed!**

**Index state:** Chroma **1884** == BM25 **1884** → **in sync** (unchanged today; no ingest). dim 1024.

**FastAPI endpoints:** `/health` ✅ · **`POST /query` ✅ IMPLEMENTED** (canonical path chosen; the
`/v1/ask` alias was NOT added) · `GET /documents` ✅ · `POST /ingest` intentionally NOT exposed
(future work: guarded + authenticated).

**Repo:** NOT a git repository — no commits to make; changes are on disk only.

### NEXT — do this first tomorrow
Phase 5 API endpoints are **DONE and green**, so don't re-implement them. First tomorrow:
1. (Optional, 5 min) Sanity-run the API: start uvicorn, hit `/documents` and `/query` (commands
   below), eyeball the JSON against the BASWE Phase 5 checklist.
2. **Then start the Streamlit dashboard** over the live API (next item in the roadmap → after it:
   Docker, then portfolio README/demo).
   - Alternative hardening task if preferred: split `scripts/evaluate.py` into a retrieval process and
     a generation process so the GPU eval completes (frees the reranker's ~2.2GB before qwen3 loads) —
     small, low-risk; would produce fresh local+cloud grounding numbers.
- Constraints (unchanged): keep retrieval/reranker/verifier/generation UNCHANGED; answers in French;
  refusal is the exact configured string; do NOT make cloud the default; keep `OLLAMA_KEEP_ALIVE=0` on
  the 4GB GPU.

### Resume commands
```bash
uv run --no-sync python scripts/check_ollama.py      # confirm bge-m3 + qwen3:1.7b-q4_K_M pulled
uv run --no-sync pytest                              # expect 109 passed
uv run --no-sync ruff check .                         # must stay clean
# start the API + browse OpenAPI docs at http://localhost:8000/docs :
$env:PYTHONPATH="src"; uv run --no-sync uvicorn rag.api.main:app --reload
# smoke-test the endpoints (server must be running):
curl http://localhost:8000/documents
curl -s http://localhost:8000/query -H "Content-Type: application/json" -d "{\"question\":\"Quel est le plafond du quotient familial ?\",\"top_k\":5}"
```
Notes: torch is now CUDA (`2.12.0+cu126`, reranker on GPU automatically). If Ollama is down, start it
with `ollama serve` (I left one running from today's session).

## ✅ BLOCKER RESOLVED — index rebuilt with table extraction (1890 chunks)
The "EMPTY index" blocker is fixed. The re-ingest was **not** failing on a transient GPU 500 —
the earlier diagnosis was wrong. Root cause (from the Ollama **server** log):
`llm embedding error: failed to encode response: json: unsupported value: NaN`. bge-m3 returns a
**NaN embedding for one specific chunk**, which Ollama cannot serialize to JSON → HTTP 500. It is
**deterministic** (both retries died at the identical batch 121), so restarting the runner could
never fix it.

- **The poison chunk:** `Brochure-IR-2026.pdf` p132, `head='Tableau p.132'`, chunk_index 1809 —
  a degenerate dotted-leader "table" emitted by the new table extractor: text was essentially
  `'Tableau (p. 132) :\n.\n.\nU\n.....................'`. A corpus-wide probe confirmed it is the
  **only** NaN-producing chunk of 2234 (the genuine all-numeric tax-grid tables embed fine).
- **Fix (Option 1, approved):** made the **ingest resilient** to it — `embeddings.py` +
  `pipeline.py` only. A 5xx that survives all retries now raises `UnembeddableInputError`; the
  pipeline bisects the batch to isolate the culprit and **DROPs** it with a clear logged warning
  (`reason="NaN embedding from bge-m3 (persistent /api/embed 500)"`, chunk index/source/page/head),
  then continues. The end-of-run recap (`dropped_unembeddable`, `dropped_chunks`) is logged and in
  `IngestReport.as_dict()`. Transient-500 retry behaviour is unchanged. Retrieval/verifier/loader/
  table extractor **untouched**. Tests 97 green, ruff clean.
- **Re-ingest result:** documents 15 · chunks_produced 2233 · duplicates_skipped 343 ·
  **chunks_stored 1890** · max token 500 · context_resplits 0 · **dropped_unembeddable 1**
  (chunk 1809). **Chroma == BM25 == 1890**, dim 1024, in sync. No NaN crash.
- **Eval note:** the cross-encoder reranker download check hit a `huggingface_hub` "client has
  been closed" error; run the eval with `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1` (models are
  cached) — matches the offline-first design.

## ✅ Option 2 (DONE) — fix degenerate tables at the source (`tables.py` only)
Rather than rely on the embedder dropping the NaN chunk, the table extractor now refuses to emit
degenerate "tables" in the first place. **Only `src/rag/ingestion/tables.py` was changed** (+ tests
in `tests/test_tables.py`); retrieval, verifier, embeddings.py, pipeline.py untouched.
- **What changed:** `linearize_table` now judges the **data rows** (caption / "Tableau (p. N)"
  header excluded, so the page digits can't mask an empty body) and returns `None` for degenerate
  content. Each rejection is logged (`"skipping degenerate table"`: source, page, reason, extract).
  Thresholds are module constants, overridable per call: `_MIN_USEFUL_ALNUM=10`, `_MIN_ALNUM_RATIO=0.20`.
- **Rejection criteria:** (1) `< 10` useful alphanumeric chars in the data rows; (2) alnum share of
  non-space chars `< 0.20` (mostly punctuation / dotted leaders). Genuine numeric tables — even short
  ones — pass easily (digits count as useful alphanumerics).
- **Tests (4 added → 101 green, ruff clean):** dotted-leader table rejected; mostly-dotted table
  rejected (ratio branch); short numeric fiscal table kept; dense numeric grid kept.
- **Ingest AFTER2:** brochure tables 198 → **191** (7 degenerate skipped: p77, p127×2, **p132**, p380,
  p393, p398). documents 15 · chunks_produced **2227** · duplicates_skipped 343 · **chunks_stored 1884**
  · **dropped_unembeddable 0** (no NaN reaches the embedder now). **Chroma == BM25 == 1884**, dim 1024,
  in sync. The p132 chunk is gone **at the source**.
- **Eval AFTER2 vs AFTER1 (seed=0, same params):** retrieval metrics **identical** (recall@1/3/5/10 =
  0.32/0.58/0.63/0.81, MRR 0.752, nDCG@5/10 = 0.61/0.75, hit-rate 1.00 — Δ=0 everywhere, no per-query
  change) — the 7 removed tables were never relevant retrievals. Local `qwen3:1.7b` answers
  **identical** (grounding 55%, mis 1, halluc 4) since it's deterministic over identical contexts.
  Cloud `gpt-oss` moved 72% → 67% (mis 3→2) — this is **cloud nondeterminism** (seed not honoured
  run-to-run), NOT a filter effect (contexts + local output are byte-identical). Net: option 2 is a
  clean cleanup with **zero retrieval/grounding regression**, and removes the embed-time drop.
  Results in `data/processed/eval_results_after2.json` (AFTER1 kept in `eval_results.json`).

## DONE
- **Phase 1 — ingestion/chunking:** multi-format loaders (md/txt/html/pdf), 3 chunking
  strategies (recursive default), real-tokenizer cap, dedup, Chroma + BM25 store.
- **Phase 2 — hybrid retrieval:** dense (bge-m3) + BM25 + RRF (k=60) + cross-encoder
  rerank (`bge-reranker-v2-m3`); `Retriever.retrieve()` with full per-stage trace.
- **Phase 3 — grounded generation + verifier:** `qwen3.5:4b` via Ollama `/api/chat`,
  strict French prompt, deterministic grounding verification, `scripts/ask.py`.
- **bge-m3 migration:** switched dense embedder mxbai→bge-m3 to fix French recall
  (dense top-hit went 0/3 → 2/3 on the demo queries). Full re-ingest done.
- **Verifier upgrade:** distinguishes **`mal cité [m]`** vs **`hallucination`**;
  `GroundedAnswer` reports `n_mis_cited` / `n_hallucinated`.
- **Prompt rule:** added "Cite uniquement le passage qui contient le chiffre exact
  que tu cites." + `LLM_SEED` config for reproducible A/B runs.
- **Citation-repair pass (this session):** implemented in `generator.py`. When a figure
  is `mal cité`, auto-rewrites `[n]` to the marker whose chunk actually contains ALL
  figures in the sentence (single-citation sentences only), then re-verifies.
  Keeps scores honest — fixes attribution, not the check.
- **num_ctx fix (this session):** the generation LLM now sends `num_ctx` (config
  `LLM_NUM_CTX`, default **8192**). qwen3.5's native default of **262144** inflated the
  VRAM footprint to **15GB → 100% CPU** on the 4GB GPU. At 8192 the footprint is **6.9GB**
  and the model runs **~48% on GPU**; the "plafond" query's generation fell **~139s → ~56s**.
  Caveat: the model **weights alone are ~6.6GB**, so it can NOT reach 100% GPU on 4GB
  regardless of `num_ctx` (4096 → 6.7GB / 49% GPU, only 0.2GB better). Full-GPU needs a
  smaller / more-quantized generation model. Kept 8192 (not 4096) to avoid prompt
  truncation — our worst-case prompt (5×500-tok chunks + system + 1024 out) can near 4096.
- **Generation model selection (this session):** the 4.7B (q4_K_M) can't fit 4GB (~6.6GB
  runtime → ~48% GPU). Switched the **default to `qwen3:1.7b-q4_K_M`** → runs **100% on GPU**
  (2.4GB footprint, ~6s/query) and stays grounded. Added an **optional, env-switchable cloud
  backend** `gpt-oss:120b-cloud` (`LLM_MODEL=…`, needs `ollama signin`) for quality
  benchmarking only — `granite4.1:30b` has NO Ollama cloud tag, so gpt-oss was chosen.
  Retrieval + verifier stay 100% local. New scripts: `time_gen.py` (isolated gen latency),
  `compare_backends.py` (side-by-side).
- **Phase 4 — evaluation harness (this session):** `src/rag/evaluation/` (metrics: recall@k,
  MRR, nDCG@k — pure/tested; `models.py`; `dataset.py`) + a **labelled 18-Q French tax set**
  (`datasets/fr_tax_eval.json`) with corpus-verified `(source_file, page)` labels, + the
  `scripts/evaluate.py` orchestrator (retrieve once → score → run both backends over cached
  contexts). Retrieval + verifier reused unchanged. README "Evaluation Results" now filled.
- **Table extraction (DONE — re-ingest complete):** `src/rag/ingestion/tables.py`
  (`linearize_table` pairs each cell with its column header under the table caption, one
  self-describing line per row; best-effort `extract_pdf_tables`) wired into the PDF loader as
  EXTRA page-tagged sections. **pdfplumber installed** (via `uv pip install`, since `uv sync` hit
  the OneDrive dist-info lock). Retrieval + verifier untouched. BEFORE eval snapshot in
  `data/processed/eval_results_before.json`; AFTER eval in `data/processed/eval_results.json`.
- **NaN-skip resilience (this session, Option 1):** `embeddings.py` + `pipeline.py` only — a
  persistent 5xx now raises `UnembeddableInputError`; the pipeline bisects + DROPs the culprit
  with a logged recap, instead of aborting. This is what unblocked the re-ingest (1 chunk dropped:
  Brochure p132 `Tableau p.132`). See the resolved-blocker section above for root cause.
- **Tests: 97 green** (92 + 5 table-linearization tests); `ruff` clean. (No tests added — fix
  was constrained to embeddings.py/pipeline.py; the existing resilient-embed test still passes.)
- Index: ✅ **Chroma == BM25 == 1890** (text + brochure tables), dim **1024**, max chunk **500**
  real tokens, in sync. (Was 1641 text-only; +249 net after dedup, 1 NaN chunk dropped.)

## Latest results — 3 French demo queries (seed=0, prompt rule ON) — A/B run COMPLETE
Grounding scores (supported claim-sentences / total). Benchmark ran to completion
(`benchmark_queries.py`, `LLM_SEED=0`):

| Query | Before repair | After repair | Notes |
|---|---|---|---|
| "barème de l'impôt sur le revenu" | **83%** (5/6) | **83%** (5/6) | 0 mis-cited, 1 hallucination (`1801€`). Nothing to repair. |
| "case 2042 revenus fonciers" | **100%** (14/14) | **100%** (14/14) | 0 mis-cited. |
| "plafond du quotient familial" | **100%** (2/2) | **100%** (2/2) | 0 mis-cited at seed=0. |

**KEY FINDING (updated):** at **seed=0**, all three queries now produce **0 mis-citations**,
so the citation-repair pass is a **no-op** here (nothing to rewrite) and "after" == "before".
The earlier "Q3 = 50%, 3 mal-cités" prediction was from a different / non-deterministic run;
the current prompt-rule + seed=0 no longer reproduces the mis-citation. The repair pass is
still implemented and tested as a **safety net** for seeds/queries that DO mis-cite, but it
no longer changes the seeded demo numbers. The single remaining failure is one genuine
hallucination (`1801€` in the barème query), which the repair pass correctly does NOT touch.
**Retrieval and the verifier remain correct**; residual errors are the small model's.

## Generation backend comparison — local default vs cloud (seed=0)
Identical local retrieval + verifier; only the generation model changes
(`scripts/compare_backends.py`). Grounding (supported/total) + answer size:

| Query | Local `qwen3:1.7b-q4_K_M` | Cloud `gpt-oss:120b-cloud` |
|---|---|---|
| barème de l'impôt sur le revenu | 100% (2/2), 280 ch | 100% (5/5), 897 ch |
| case 2042 revenus fonciers | 100% (1/1), 126 ch | 100% (5/5), 648 ch |
| plafond du quotient familial | 100% (1/1), 43 ch | **75% (3/4)**, 384 ch — `1807€` mal cité (∈[1,4,5]) |

**Takeaways:**
- The **cloud 120B is far richer** (5 claims / 600–900 ch vs the 1.7B's terse 1–2 claims /
  43–280 ch) and stays grounded on 2/3 queries — incl. a correct worked bracket example.
- The local 1.7B's perfect 100% is partly an **artefact of terseness** (a 1-sentence answer
  is trivially groundable).
- **First real end-to-end mis-citation this session:** on "plafond", gpt-oss cited `1 807 €`
  to `[2]` though it lives in `[1]/[4]/[5]`. The **deterministic verifier caught it** (75%);
  the **repair pass correctly declined** (3 candidate chunks ⇒ ambiguous, single-target rule).
  This is exactly what `test_citation_repair_skips_ambiguous_multiple_candidates` asserts —
  now validated on live cloud output.
- End-to-end times (~64–98s) are **retrieval-bound** (cross-encoder rerank on CPU ~50s/query);
  isolated generation is ~6s local and similar on cloud.

## Phase 4 evaluation — labelled set (n=18, seed=0) — BEFORE vs AFTER table extraction
`scripts/evaluate.py` over `src/rag/evaluation/datasets/fr_tax_eval.json`; retrieval +
verifier unchanged. BEFORE = text-only index (1641); AFTER = + table extraction (1890).
Full per-query breakdown in `data/processed/eval_results.json` (BEFORE snapshot in
`…_before.json`). README "Evaluation Results" updated with the same tables.

- **Retrieval (top-k=10), before → after:** recall@1 0.30→0.32 · recall@3 0.56→0.58 ·
  recall@5 0.62→**0.63** · recall@10 0.81→0.81 · MRR 0.71→**0.75** · nDCG@5 0.61→0.61 ·
  nDCG@10 0.74→**0.75** · hit-rate@10 **1.00** (both). Table extraction **lifts MRR (+0.05)**
  and **fixes the `1 807 €` quotient cap (p53)** — `plafond_quotient_familial` recall@5
  0.0→0.5, MRR 0.17→1.0. But **recall@5 is ~flat (+0.01)**: `credit_garde_enfant` regressed at
  @5 (table chunk displaced a relevant page to 6–10), and the other two dense-table misses
  (`188 700 €` micro-BIC p56, meublé grid p46) are **still missed at @5**. Dense-table gap only
  partly closed.
- **Answers (mean grounding · claims · chars · mis-cited · halluc), before → after:**
  - local `qwen3:1.7b-q4_K_M`: 69%→**55%** · 1.7→1.9 · 227→236 · 0→1 · 3→**4**.
  - cloud `gpt-oss:120b-cloud`: 66%→**72%** · 2.3→2.4 · 370→383 · 2→**3** · 3→3.
  Grounding moves **opposite ways** — the richer cloud model uses the new table context to
  improve; the terse local 1.7B regresses (more figures to cite → more imprecise citations;
  hallucinated figures 3→4). E.g. on `plafond` the table is now retrieved yet the 1.7B's answer
  drops to 0% (states a figure not in its cited chunk). **Verifier flags every one** — scores
  moved because citations changed, not because the check was weakened (per CLAUDE.md hard rule).
  Net: a **retrieval-ranking win the small local model doesn't yet convert into grounding**.

## NEXT / open questions
- **DONE — Full-GPU generation:** achieved via the `qwen3:1.7b-q4_K_M` default (100% GPU,
  2.4GB, ~6s/query). Trade-off is terser answers; use the cloud backend for richer output.
- **DONE — Mis-citation reproduced end-to-end:** `gpt-oss:120b-cloud` mis-cited `1807€` on
  "plafond" (verifier flagged 75%, repair declined as ambiguous) — repair pass now validated
  on live output, not just unit tests.
- **Answer richness vs grounding (open):** the local 1.7B is terse (high grounding but thin).
  If completeness matters, options are the 4.7B local (richer, ~48% CPU, ~56s), the cloud
  backend (richest, breaks offline), or prompting the 1.7B for fuller answers + re-verify.
- **Open question:** larger generation model (e.g. a 7–8B) vs more prompt-tuning for
  citation precision on harder queries. Prompt-tuning alone plateaued.
- **DONE — Phase 5: production HTTP API (this session):** FastAPI now exposes the RAG beyond
  `/health` — **`POST /query`** (grounded, cited French answer + full verification report:
  `answer`, `citations`, `grounding_score`, `n_mis_cited`/`n_hallucinated`, `sentence_checks`,
  `retrieved_sources`, `backend` used, `latency.total_ms`; request fields `question`, optional
  `backend`/`top_k`/`include_trace`) and **`GET /documents`** (indexed source files + chunk/page/
  token counts, straight from store metadata). New files ONLY in `src/rag/api/` (`schemas.py`
  request/response DTOs, `service.py` runtime wiring, `deps.py` lazy singletons, `main.py` routes)
  + `tests/test_api.py`. **Retrieval, reranker, verifier, generator, chunking, embeddings and the
  eval dataset are untouched** — the API reuses `Retriever`/`GroundedGenerator`/`HybridStore` as-is;
  `backend` swaps only the generation model (like compare_backends.py), retrieval + verifier stay
  local. Backend errors (Ollama down) surface as **503**, not a 500 stack. Validated live against the
  real index: `/documents` → 15 docs / **1884 chunks**; `/query` "plafond" → grounding **100%**, cited
  Brochure p250, reranker on GPU. **Ingestion is deliberately NOT exposed** (mutates the shared index,
  long-running) — future work is a guarded, authenticated `POST /ingest`. Tests **109 green** (+8 API),
  ruff clean.
- **DONE — Phase 4 evaluation harness:** `src/rag/evaluation/` + labelled set + `evaluate.py`;
  README "Evaluation Results" filled. (Was an empty stub.)
- **DONE — Table extraction + degenerate-table filter (options 1 & 2):** layout-aware extraction
  is wired in; it recovered the `1 807 €` quotient cap (recall@5 0→0.5, MRR 0.17→1.0). The
  `tables.py` source filter (option 2) drops degenerate dotted-leader tables before they reach the
  embedder. See the two ✅ sections at the top.
- **Dense-table misses STILL open (recall@5):** the `188 700 €` micro-BIC limit (p56) and the
  meublé-de-tourisme grid (p46) are still missed at @5 — table extraction did not surface them.
  Worth inspecting whether pdfplumber even extracts those two grids, or if they need different
  table settings / OCR. (`credit_garde_enfant` also regressed @5 in AFTER1 — a table chunk
  displaced a relevant page to 6–10.)
- **Local 1.7B grounding regressed with tables (open):** richer table context lifted the cloud
  model but the terse 1.7B cited the new figures imprecisely (grounding 69%→55%, halluc 3→4).
  Options: prompt the 1.7B to only cite figures present in a single chunk + re-verify, or use a
  larger local model.
- **DONE — CUDA reranker (this session):** torch swapped CPU→**`2.12.0+cu126`**; the cross-encoder
  now runs on **`cuda:0`** automatically (no code change — `reranker.py` lets sentence-transformers
  auto-select the device). Verified: `torch.cuda.is_available()` True, GPU matmul OK, `model device:
  cuda:0`. **Rerank speedup (A/B, identical batch of 40 full ~512-tok chunks):** CPU **34.9s** (871
  ms/pair) → GPU **6.2s** (155 ms/pair) = **~5.6×** — confirms the documented ~30s/query CPU
  bottleneck and removes it. Reranker uses **~2.17GB** VRAM on GPU.
  - **Install procedure (TLS-interception workaround, reproducible):** corporate **TLS interception**
    blocks `uv`/`curl` (rustls/OpenSSL reject the MITM cert: os err 10054 / SSL err 35); only Windows
    **schannel** works. So: (1) `Invoke-WebRequest` the wheel from
    `https://download.pytorch.org/whl/cu126/torch-2.12.0%2Bcu126-cp311-cp311-win_amd64.whl` (2.44GB;
    set `$ProgressPreference='SilentlyContinue'` or IWR crawls); (2) `uv pip install --python
    .\.venv\Scripts\python.exe --no-deps --no-cache --link-mode=copy --reinstall-package torch <wheel>`
    (`--no-deps` because the Windows CUDA wheel bundles its own CUDA DLLs and the Python deps are
    already satisfied). **The preserved wheel lives at `%LOCALAPPDATA%\torch-wheels\` — keep it; uv
    cannot re-download through the TLS proxy.** To revert to CPU: re-install `torch==2.12.0+cpu`.
  - **Gotcha hit (documented for next time):** the first install died with `os error 5 Accès refusé`
    removing `torchgen\static_runtime` (transient **OneDrive lock**), leaving torch half-installed
    (`torch` imported but had no `__version__`). **Re-running the same `uv pip install` once** fixed it
    (no process held a handle the 2nd time). Disk was tight (needed ~15GB free for 2.44GB wheel +
    2.4GB unpack + uv temp); `uv cache prune` only freed 0.9GB — had to free space on C: directly.
  - **Caveat + eval re-run (4GB VRAM ceiling — measured this session):** reranker (~2.2GB) + bge-m3
    (~1.3GB) co-resident is fine for retrieval, but generation + the GPU reranker do NOT fit 4GB in one
    process. Re-running `scripts/evaluate.py` on GPU: the **retrieval pass completed** with metrics
    essentially identical to the CPU baseline — recall@1/3/5 = 0.32/0.58/0.63, MRR 0.752, nDCG@5/10 =
    0.618/0.752, hit-rate 1.00; only **recall@10 0.81→0.79**, a CPU↔GPU float-nondeterminism wobble at
    the rank-10 boundary (not a regression). But the **local generation pass timed out**: the reranker
    stays resident at ~2.2GB in the eval process, so qwen3 (~2.4GB) can't fit (2.2+2.4 > 4GB), offloads
    to CPU, and exceeds the 120s Ollama timeout (`_unload` evicts only bge-m3, not the in-process
    reranker). Local grounding is unchanged from AFTER2 (55%, deterministic over ~identical contexts).
    To get fresh generation numbers: raise `OLLAMA_TIMEOUT_S` (slow CPU gen) **or** split
    retrieval/generation into two processes so the reranker's GPU memory frees first (small
    evaluate.py change — future work). Tests **109 green** (101 pre-API + 8 API), ruff clean.
- **Grow the eval set** (currently 18) and add answer-relevance (not just grounding) if a
  reference-based metric is wanted.

## Known flags (report-only; loader NOT to be rewritten without approval)
- **5 single-chunk PDFs** (confirmed under bge-m3): `F12, F2705, F3085, F34009, F358`.
  Likely very short, image/scanned (pypdf extracts little), or dedup-collapsed. If those
  topics matter, check whether they need OCR.
- **Dense numeric tables** (brochure tax-computation grids): extract row-aligned but lose
  column headers → embed poorly AND can trigger false-positive dedup (near-identical
  digit vectors). Future fix: layout-aware extraction (pdfplumber/Camelot) if precise
  table lookups are needed.
- **PDF text artifacts:** line-break hyphenation (`conven-\ntion`) not rejoined; some
  service-public PDFs insert intra-word spaces (`m axim al`). Retrieval/verifier are
  robust to it (bge-m3 + reranker), but answers may echo the spacing.

## Hardware note (important for benchmarks)
GPU is an **NVIDIA RTX A2000 Laptop with 4 GB VRAM**. This is *insufficient* to keep both
`bge-m3` (~1.2 GB) and `qwen3.5:4b` (~3.4 GB) resident on GPU simultaneously. When running
end-to-end queries, set `OLLAMA_KEEP_ALIVE=0` (or use the `_unload_ollama_model` helper
in `scripts/benchmark_queries.py`) so Ollama evicts the embedding model before loading
the generation model. Otherwise qwen3.5:4b falls back to CPU and each query takes ~2 min.

## To resume
```bash
uv run --no-sync python scripts/check_ollama.py     # confirm bge-m3 + qwen3:1.7b-q4_K_M pulled
uv run --no-sync pytest                             # expect 97 passed
uv run --no-sync ruff check .                       # must stay clean

# 1) FIX THE BLOCKER FIRST — rebuild the index with table extraction (~10 min, index is EMPTY):
uv run --no-sync python scripts/ingest.py --reset    # NOT with OLLAMA_KEEP_ALIVE=0
#    expect Chroma==BM25 ~1900-2100 chunks after dedup (was 1641 text-only; ~2234 pre-dedup)

# 2) AFTER eval — table extraction before/after (compare to data/processed/eval_results_before.json):
$env:LLM_SEED=0; $env:OLLAMA_KEEP_ALIVE=0; uv run --no-sync python scripts/evaluate.py
#    compare recall@5 / MRR / nDCG and the per-backend hallucinated-figure counts;
#    BEFORE: recall@5=0.62, MRR=0.71, nDCG@5=0.61, nDCG@10=0.74, recall@10=0.81, hit-rate@10=1.00;
#            hallucinations local 3 / cloud 3 ; mis-cited local 0 / cloud 2.
#    Then fill README "Evaluation Results" (before/after) + update HANDOFF.
```
NOTE: `uv sync` hits a OneDrive lock on `rag_docs` dist-info; pdfplumber was installed via
`uv pip install --link-mode=copy pdfplumber`. Scripts add `src/` to the path themselves.
