// TypeScript mirrors of the FastAPI Pydantic schemas in src/rag/api/schemas.py
// and src/rag/generation/models.py / src/rag/retrieval/models.py.
//
// The front-end speaks ONLY to the API over HTTP — these types are the contract.
// Keep field names in lockstep with the Python side; if the API evolves, change
// both together. No business logic lives here: just shapes + (de)serialisation.

export interface HealthResponse {
  status: string;
  llm_model: string;
  embedding_model: string;
}

export interface DocumentInfo {
  source_file: string;
  chunk_count: number;
  page_count: number | null;
  total_tokens: number;
}

export interface DocumentsResponse {
  total_documents: number;
  total_chunks: number;
  documents: DocumentInfo[];
}

export interface Citation {
  marker: number;
  chunk_id: string;
  source_file: string;
  page_number: number | null;
}

export interface FigureFinding {
  figure: string;
  found_in: number[]; // other retrieved-chunk markers
  status: "mal cité" | "hallucination";
}

export interface SentenceCheck {
  sentence: string;
  cited_markers: number[];
  is_claim: boolean;
  supported: boolean;
  lexical_overlap: number;
  embedding_similarity: number;
  missing_figures: string[];
  figure_findings: FigureFinding[];
  reason: string;
}

export interface RetrievedSource {
  marker: number;
  chunk_id: string;
  source_file: string;
  page_number: number | null;
  section_heading: string | null;
  rerank_score: number | null;
  rrf_score: number;
  text: string;
  // trace is only populated when include_trace=true — we never request it
  // from the Question page, so leave it untyped on the client.
  trace?: unknown;
}

export interface LatencyBreakdown {
  total_ms: number;
}

export interface QueryRequest {
  question: string;
  backend?: string | null;
  top_k?: number | null;
  include_trace?: boolean;
}

export interface QueryResponse {
  question: string;
  answer: string;
  refused: boolean;
  backend: string;
  grounding_score: number;
  n_claims: number;
  n_supported: number;
  n_mis_cited: number;
  n_hallucinated: number;
  citations: Citation[];
  sentence_checks: SentenceCheck[];
  retrieved_sources: RetrievedSource[];
  latency: LatencyBreakdown;
  thinking?: string | null;
}
