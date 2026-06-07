# Demo script — RAG fiscal (≤ 4 min)

A timed, scene-by-scene script for a screen-capture demo of the local-first French-tax RAG.
Target length **3:45**. Everything shown runs **100 % offline** on a 4 GB-VRAM laptop.

> All numbers below are real (seed-fixed eval, n=18, index = 1884 chunks / 15 documents).
> The exact answer text from the local 1.7B varies run-to-run (`LLM_SEED` empty by default),
> so this script keys on the **structure** the viewer sees — answer → citations → verification
> verdict — not on a memorised sentence.

---

## Pre-flight (do this BEFORE recording — not on camera)

```powershell
# 1. Host Ollama up, eviction on (4 GB GPU can't hold embed + gen at once)
$env:OLLAMA_KEEP_ALIVE = 0
ollama serve            # leave running in its own window

# 2. Confirm models + index are green
uv run --no-sync python scripts/check_ollama.py     # bge-m3 + qwen3:1.7b-q4_K_M ✓
uv run --no-sync pytest -p no:faulthandler -q        # 120 passed
# index: Chroma 1884 == BM25 1884, in sync

# 3. Start the API, then the dashboard (two terminals)
$env:PYTHONPATH = "src"; uv run --no-sync uvicorn rag.api.main:app
uv run --no-sync streamlit run src/rag/dashboard/app.py
```

Open `http://localhost:8501` (dashboard) and `http://localhost:8000/docs` (OpenAPI) in two tabs.
Warm the model once with a throwaway query so the on-camera latency is the steady-state ~6 s, not
the cold-load. Keep the sidebar **API en ligne** badge visible.

---

## Scene 0 — The problem (0:00 → 0:25)

**On screen:** the dashboard landing page (sidebar caption visible).

> "French tax rules live in 200-page DGFiP brochures. A generic chatbot will *confidently invent*
> a ceiling or a form box. This is a RAG that answers French tax questions **with verified inline
> citations**, runs **fully offline** on a 4 GB laptop GPU — no cloud, no API keys — and **refuses
> rather than guess**."

Point at the sidebar one-liner: *Retrieval hybride + reranker + génération locale + vérifieur déterministe.*

---

## Scene 1 — It's genuinely local (0:25 → 0:55)

**On screen:** the **API en ligne** badge — `génération qwen3:1.7b-q4_K_M · embeddings bge-m3`.
Flick to the **📚 Corpus indexé** tab.

> "Embeddings and generation are both local Ollama models. The corpus is 15 French tax documents,
> 1 884 chunks, indexed once. Nothing here calls out to the internet."

Point at the document table (source files + chunk/page counts).

---

## Scene 2 — A grounded, cited answer (0:55 → 2:05)

**On screen:** **❓ Question** tab. Leave backend = local `qwen3:1.7b`, top_k = 5.
Type: **`Quel est le plafond du quotient familial ?`** → click **Poser la question**.

While it runs (~6 s gen, retrieval-bound):

> "Under the hood: the query is embedded with bge-m3 and searched two ways — dense vectors in
> ChromaDB **and** BM25 keyword. The two rankings are fused with Reciprocal Rank Fusion, then a
> cross-encoder reranker re-scores the top candidates on the GPU. The best 5 passages go to the
> local LLM with a strict 'cite or refuse' French prompt."

When the answer renders, walk the three sections top-to-bottom:
1. **### Réponse** — the French answer + the `Latence` caption (~6 s).
2. **### Citations** — `[1] Brochure-IR-2026.pdf (p. …)` — *"every figure is traceable to a page."*
3. **### Vérification (par phrase)** — the ✅/🟢 per-sentence verdict.

> "This verdict is **not** an LLM grading itself. It's a **deterministic** check: every euro amount
> in the answer must literally appear in the cited passage — French thousands-spacing normalised, so
> `1 807 €` equals `1807€`. A number in the wrong citation is **mal cité**; a number in *no* retrieved
> passage is a **hallucination**."

---

## Scene 3 — The verifier catches the model honestly (2:05 → 3:00)

**On screen:** ask a query the terse 1.7B tends to fumble, e.g.
**`Quel est le seuil de la décote pour une personne seule ?`** (or re-run "plafond" — at the default
non-deterministic seed the small model sometimes states a figure absent from its cited chunk).

If a sentence comes back ❌ with a 🔴/🟡 grounding badge:

> "Here the small local model stated a figure that isn't in the passage it cited. The verifier flags
> it `hallucination` / `mal cité` and the grounding score drops. **This is the product working** — we
> never inflate the score to make the model look good. A mis-cited *but-true* number still fails."

Then toggle the sidebar **Modèle de génération → Cloud gpt-oss:120b** (note the *"quitte la machine ⚠"*
warning) and re-ask:

> "Same retrieval, same deterministic verifier — only the generator swaps. The 120B cloud model is
> richer (longer, more claims) but **it stays offline by default**; cloud is an explicit,
> warning-gated benchmarking exception. Retrieval and verification never leave the machine."

*(If short on time, skip the cloud toggle — Scene 3's deterministic-catch is the key beat.)*

---

## Scene 4 — Refusal + the numbers (3:00 → 3:45)

**On screen:** ask something off-corpus, e.g. **`Quel est le taux de TVA au Japon ?`**

> "Out of scope → it returns the exact refusal string, *Information non trouvée dans les documents
> fournis.* It would rather say nothing than guess."

Close on the eval headline (voice-over, or cut to the case study):

> "On an 18-question labelled French-tax set: **hit-rate@10 is 100 %**, **MRR 0.75**, recall@10 0.81.
> Generation faithfulness is measured, not assumed — and the deterministic verifier reports every
> miss honestly. Local-first, citation-grounded, and **it refuses rather than hallucinates**."

**End card:** `Local-first RAG · hybrid retrieval + cross-encoder rerank · deterministic citation verifier · 100 % offline`

---

## Timing summary

| Scene | Window | Beat |
|---|---|---|
| 0 | 0:00–0:25 | Problem: tax docs + hallucination risk |
| 1 | 0:25–0:55 | Proof it's local (badge + corpus) |
| 2 | 0:55–2:05 | Grounded cited answer, walk the 3 panels |
| 3 | 2:05–3:00 | Deterministic verifier catches a miss (+ optional cloud toggle) |
| 4 | 3:00–3:45 | Refusal + eval headline + end card |

## Recording tips
- 1920×1080, dashboard zoomed so the verification panel is legible.
- Pre-warm the model; trim the cold-start load from the final cut.
- If the steady-state answer is too terse to fill Scene 2, raise top_k or ask
  `case 2042 revenus fonciers` (multi-claim, 100 % grounded in eval) for a fuller panel.
