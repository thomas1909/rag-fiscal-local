# Case study — A local-first, citation-verified RAG over French tax documentation

**One line:** A retrieval-augmented QA system that answers French personal-income-tax questions
**with verified inline citations**, runs **fully offline** on a 4 GB-VRAM laptop, and **refuses
rather than hallucinates** — with a *deterministic* grounding verifier instead of an LLM judge.

---

## 1. Problem

French income-tax rules are scattered across long official sources — the DGFiP *brochure pratique*
(≈200 pages) and `service-public.fr`. Two things make a naïve chatbot dangerous here:

- **Numbers matter and are easy to fabricate.** A wrong quotient-familial ceiling, micro-foncier
  threshold, or form box (`case 4BA`) is not a stylistic slip — it's wrong advice.
- **Trust requires provenance.** A usable tax assistant must show *which page* each figure came
  from, and must say "I don't know" when the corpus doesn't cover the question.

Constraints set for the project up front:
- **Local & offline by default** — no cloud APIs, no keys (privacy + works behind a corporate TLS
  proxy that blocks model downloads). Must fit a **4 GB-VRAM** laptop GPU (RTX A2000).
- **Answers in French**, with a single fixed refusal string when unsupported.
- **Grounding must be checkable mechanically**, not graded by another LLM.

---

## 2. Approach

### 2.1 Pipeline

```
PDF / HTML / MD  →  layout-aware loaders (+ table extraction)
                 →  real-tokenizer chunking (bge-m3 tokenizer, ≤500 tokens, lossless split)
                 →  dedup (cosine > 0.95)
                 →  HybridStore: ChromaDB (dense 1024-d) + BM25, kept in sync

query → [ dense bge-m3 ‖ BM25 ]  → RRF fusion (k=60)
      → cross-encoder rerank (bge-reranker-v2-m3, GPU)  → top-5 passages
      → strict French "cite-or-refuse" prompt → local LLM (qwen3:1.7b)
      → DETERMINISTIC verifier → GroundedAnswer{answer, citations, grounding_score, per-sentence checks}
```

### 2.2 Why each piece

- **Hybrid retrieval (dense + sparse + RRF).** Dense `bge-m3` (multilingual, 1024-d) handles
  paraphrase and French morphology; BM25 anchors exact terms — form codes (`2042`, `4BA`), euro
  amounts, statute words — that embeddings blur. RRF fuses the two rank lists without score
  calibration. Switching the dense model from `mxbai` to `bge-m3` alone moved the dense top-hit
  from 0/3 → 2/3 on the smoke queries.
- **Cross-encoder rerank.** A `bge-reranker-v2-m3` cross-encoder re-scores the fused top-N jointly
  over (query, passage). On GPU this is **~5.6× faster** than CPU (6.2 s vs 34.9 s per 40-passage
  batch) and is what lifts the right page into the top-5.
- **Local generation, ≤4 B.** Default `qwen3:1.7b-q4_K_M` fits **100 % on the 4 GB GPU** (~2.4 GB,
  ~6 s/query). Capping the generation context (`num_ctx = 8192`, vs the model's native 262 144) was
  essential: the native default inflated the KV cache to ~15 GB and forced 100 % CPU offload.

### 2.3 The key deliverable — a deterministic verifier (no LLM-as-judge)

Every claim-sentence is checked mechanically against its *cited* chunk:

1. **Figure gate (hard).** Every figure in the sentence (€, %, year, box-code) must literally appear
   in the cited chunk. French thousands-spacing is normalised, so `1 807 €` == `1807€`. A figure that
   appears in a *different* retrieved chunk is **`mal cité`**; one in *no* retrieved chunk is a
   **`hallucination`**.
2. **Claim check.** Content-word overlap with the cited chunk, with a high-threshold bge-m3 similarity
   *rescue* for paraphrase — but **similarity never rescues a wrong number**.
3. Uncited or invalid-marker claims fail. `grounding_score = supported / total claim-sentences`.

This is the design centre of gravity: the score is **reproducible, explainable, and impossible to
game by prompting**. A mis-cited *but true* figure still fails its sentence — by rule.

---

## 3. Results (labelled eval, n = 18, top_k = 10, seed = 0)

Eval harness: `scripts/evaluate.py` over `src/rag/evaluation/datasets/fr_tax_eval.json` — 18 French
tax questions with corpus-verified `(source_file, page)` gold labels. Retrieval is scored once;
both generation backends then run over the *same* cached contexts (only the generator changes).

### 3.1 Retrieval quality

| Metric | Score |
|---|---|
| hit-rate@10 | **1.00** |
| recall@1 / @3 / @5 / @10 | 0.32 / 0.58 / **0.63** / 0.81 |
| MRR | **0.75** |
| nDCG@5 / @10 | 0.61 / 0.75 |

**Reading it:** a relevant passage is in the top-10 for **every** question (hit-rate 1.00), and the
first relevant hit is high on average (MRR 0.75). recall@5 0.63 is the honest ceiling: a few
**dense numeric tables** (e.g. the micro-BIC `188 700 €` limit p.56, the meublé-tourisme grid p.46)
are still missed at @5 even after layout-aware table extraction — the clearest place to improve next.
Adding table extraction lifted MRR +0.05 and recovered the quotient-familial ceiling (`1 807 €`,
p.53): recall@5 0.0 → 0.5, MRR 0.17 → 1.0 on that query.

### 3.2 Generation faithfulness & citation accuracy

Faithfulness = the verifier's grounding score (supported claim-sentences / total). "Mis-cited" and
"hallucinated" are per-figure verdicts aggregated over all 18 answers.

| Backend | Faithfulness (mean) | Claims/ans | Chars/ans | Mis-cited | Hallucinated | Refused |
|---|---|---|---|---|---|---|
| **Local `qwen3:1.7b-q4_K_M`** (default, 100 % offline) | **55 %** | 1.9 | 236 | **1** / 35 | 4 / 35 | 0 |
| Cloud `gpt-oss:120b` (benchmark only) | **67 %** | 2.2 | 362 | 2 / 40 | 3 / 40 | 0 |

**Citation accuracy:** of the local model's 35 figure-bearing claim-sentences, **1 was mis-attributed
to the wrong chunk (~97 % citation precision)**; its 4 remaining failures are genuine hallucinations,
not citation errors. The cloud model makes more claims (richer answers) and 2/40 mis-citations.

**The honest tension (and why it's a feature):**
- The local 1.7B's faithfulness (55 %) is *lower* than the cloud 120B's (67 %), and partly an
  artefact of **terseness** — a 1-sentence answer is trivially groundable, a 6-sentence one is not.
- When richer **table context** was added to the index, the **cloud** model used it to improve
  (66 % → 72 % in an earlier run) while the **terse local** model regressed (69 % → 55 %): more
  figures available → more imprecise citations from the small model.
- In **every** case the deterministic verifier flagged the miss. Scores moved because *citations
  changed*, **never** because the check was weakened. That is the hard rule of the project: never
  inflate grounding.

### 3.3 Reproduced end-to-end, not just unit-tested

On "plafond du quotient familial" the cloud model cited `1 807 €` to `[2]` though the figure lives in
`[1]/[4]/[5]`. The verifier scored it **75 %** and named the `mal cité` figure; the automatic
citation-repair pass **correctly declined** (3 candidate chunks ⇒ ambiguous, single-target rule) —
exactly what the `test_citation_repair_skips_ambiguous_multiple_candidates` unit test asserts, now
confirmed on live output.

---

## 4. Engineering decisions worth noting

- **4 GB-VRAM ceiling is a real constraint, designed around.** bge-m3 (~1.3 GB) + reranker (~2.2 GB)
  co-fit for retrieval; generation can't co-reside with the reranker, so end-to-end runs evict the
  embedder (`OLLAMA_KEEP_ALIVE=0`) before loading the generator. `num_ctx=8192` keeps qwen3:1.7b at
  100 % GPU.
- **Offline-first, with a documented escape hatch.** Cloud `gpt-oss:120b` is selectable
  (`LLM_MODEL=…`, needs `ollama signin`) **for quality benchmarking only**, behind a UI warning that
  it "leaves the machine." It is never the default; **retrieval and the verifier always stay local.**
- **Robust ingestion.** Degenerate dotted-leader "tables" are rejected at the source
  (`tables.py`); a NaN-embedding safety net in the embedder/pipeline isolates and drops any chunk
  bge-m3 can't serialise. Result: a clean, in-sync index (Chroma == BM25 == 1884) with 0 chunks
  dropped at embed time.
- **Shipped surfaces:** a FastAPI service (`/health`, `POST /query`, `GET /documents`; ingestion
  deliberately *not* exposed), a Streamlit dashboard over that HTTP API, and a Docker / docker-compose
  stack (API + dashboard; host Ollama via `host.docker.internal`).
- **Quality bar:** 120 tests green, `ruff` clean, deterministic eval with fixed seed.

---

## 5. What I'd do next

1. **Close the dense-table recall gap at @5** — the micro-BIC and meublé-tourisme grids are still
   missed; inspect whether pdfplumber even extracts them, else try different table settings / OCR.
2. **Convert the retrieval-ranking win into local grounding** — prompt the 1.7B to only cite figures
   present in a *single* chunk, or move to a slightly larger local model, and re-measure.
3. **Grow the eval set** beyond 18 and add an answer-relevance metric alongside faithfulness.
4. **Split the GPU eval** into retrieve-then-generate processes so the reranker's VRAM frees before
   the generator loads (lets the local generation pass complete within the Ollama timeout).

---

### Appendix — stack

Python 3.11 · `uv` · Ollama (`bge-m3`, `qwen3:1.7b-q4_K_M`) · ChromaDB · `rank_bm25` ·
`sentence-transformers` (`bge-reranker-v2-m3`) · `transformers` (real bge-m3 tokenizer) · FastAPI ·
Streamlit · pydantic-settings · Docker / docker-compose. Hardware: RTX A2000 Laptop, 4 GB VRAM.
