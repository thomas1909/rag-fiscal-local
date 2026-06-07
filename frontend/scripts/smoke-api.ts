// Quick smoke test for the typed API client — no test runner needed, just
// runs against the live FastAPI server. Useful during dev; not a unit test
// (the real unit tests would use a mock fetch).
//
// Run: node --import tsx scripts/smoke-api.ts   (after installing tsx)
// For now, this file is documentation only; see README for the curl recipe.

import { api } from "../src/lib/api";

async function main(): Promise<void> {
  const h = await api.health();
  console.log("/health:", h);

  const docs = await api.documents();
  console.log(`/documents: ${docs.total_documents} docs / ${docs.total_chunks} chunks`);

  // The first /query is cold (~2 min) — set OLLAMA_KEEP_ALIVE=0 on the host.
  const r = await api.query({
    question: "Quel est le plafond du quotient familial ?",
    top_k: 5,
    include_trace: false,
  });
  console.log(
    `/query: grounding=${r.grounding_score.toFixed(2)} n_claims=${r.n_claims} ` +
      `supported=${r.n_supported} mis=${r.n_mis_cited} halluc=${r.n_hallucinated} ` +
      `latency=${r.latency.total_ms.toFixed(0)}ms backend=${r.backend}`,
  );
  console.log(`answer (first 120ch): ${r.answer.slice(0, 120)}…`);
  console.log(`sources: ${r.retrieved_sources.length} chunks; citations: ${r.citations.length}`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
