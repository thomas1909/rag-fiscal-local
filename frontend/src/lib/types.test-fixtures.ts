// Compile-time shape test for the API client. We instantiate a `QueryResponse`
// with the exact fields the FastAPI Pydantic schemas return, and let `tsc`
// check that it satisfies our TS mirror. If a field is renamed on the Python
// side, this file breaks first — exactly the safety net we want.
//
// Run: npx tsc --noEmit  (the project's own tsc pass picks this up).

import type {
  Citation,
  DocumentsResponse,
  FigureFinding,
  HealthResponse,
  QueryResponse,
  RetrievedSource,
  SentenceCheck,
} from "@/lib/types";

// Minimal smoke fixtures modelled on real /query output (cf. HANDOFF).
const _health: HealthResponse = {
  status: "ok",
  llm_model: "qwen3:1.7b-q4_K_M",
  embedding_model: "bge-m3",
};

const _doc: DocumentsResponse = {
  total_documents: 15,
  total_chunks: 1884,
  documents: [
    {
      source_file: "Brochure-IR-2026.pdf",
      chunk_count: 1658,
      page_count: 425,
      total_tokens: 585832,
    },
  ],
};

const _citation: Citation = {
  marker: 1,
  chunk_id: "brochure-ir-2026-p250-001",
  source_file: "Brochure-IR-2026.pdf",
  page_number: 250,
};

const _figure: FigureFinding = {
  figure: "1 807 €",
  found_in: [1, 4, 5],
  status: "mal cité",
};

const _sentence: SentenceCheck = {
  sentence: "Le plafond est de 1 807 €.",
  cited_markers: [1],
  is_claim: true,
  supported: false,
  lexical_overlap: 0.6,
  embedding_similarity: 0.82,
  missing_figures: ["1 807 €"],
  figure_findings: [_figure],
  reason: "mal cité: figure 1 807 € absente de [1]",
};

const _source: RetrievedSource = {
  marker: 1,
  chunk_id: "brochure-ir-2026-p250-001",
  source_file: "Brochure-IR-2026.pdf",
  page_number: 250,
  section_heading: "Quotient familial",
  rerank_score: 0.93,
  rrf_score: 0.0166,
  text: "Le plafond de l'avantage en impôt procuré par le quotient familial…",
};

const _query: QueryResponse = {
  question: "Quel est le plafond du quotient familial ?",
  answer: "Le plafond est de 1 807 € [1].",
  refused: false,
  backend: "qwen3:1.7b-q4_K_M",
  grounding_score: 0.5,
  n_claims: 2,
  n_supported: 1,
  n_mis_cited: 1,
  n_hallucinated: 0,
  citations: [_citation],
  sentence_checks: [_sentence],
  retrieved_sources: [_source],
  latency: { total_ms: 5_823 },
  thinking: null,
};

// Touch the variables so the file is not tree-shaken away.
export const fixtures = { _health, _doc, _citation, _figure, _sentence, _source, _query };
