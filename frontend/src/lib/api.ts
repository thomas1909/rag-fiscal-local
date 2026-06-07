// Typed HTTP client for the FastAPI RAG service.
//
// The front-end has NO direct access to Chroma / Ollama / the reranker — every
// retrieval+generation goes through this thin fetch wrapper. Mirrors the
// Streamlit dashboard's `RagApiClient` in spirit, but:
//   - no `httpx` (browser fetch is enough)
//   - one French `ApiError` for the UI to render
//   - generous timeout because a cold /query on a 4 GB GPU can take ~2 min
//
// Configuration:
//   NEXT_PUBLIC_API_URL  — public env var exposed to the browser. Defaults to
//                          http://localhost:8000 (the FastAPI uvicorn default).
//   CORS: the API does not currently allow browser origins, so any direct
//   browser call will be rejected with a CORS error. Tracked as a TODO; for
//   now the front is a UI-only mock of the consumer.

import type {
  DocumentsResponse,
  HealthResponse,
  QueryRequest,
  QueryResponse,
} from "@/lib/types";

const DEFAULT_API_URL = "http://127.0.0.1:8001";
// /query on a cold GPU can take ~2 min (reranker load + gen); be generous.
const DEFAULT_TIMEOUT_MS = 300_000;
// /health and /documents are cheap; keep the header badge responsive.
const SHORT_TIMEOUT_MS = 10_000;

export const API_BASE_URL: string =
  (typeof process !== "undefined" && process.env.NEXT_PUBLIC_API_URL) ||
  DEFAULT_API_URL;

export class ApiError extends Error {
  /** UI-ready French message; the dashboard/streamlit use the same pattern. */
  constructor(
    message: string,
    public readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface RequestOpts {
  timeoutMs: number;
  signal?: AbortSignal;
}

async function request<T>(
  method: "GET" | "POST",
  path: string,
  body: unknown,
  opts: RequestOpts,
): Promise<T> {
  const url = `${API_BASE_URL.replace(/\/+$/, "")}${path}`;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs);
  // Chain any caller-supplied signal (e.g. React 19's <form action> aborts).
  if (opts.signal) {
    if (opts.signal.aborted) ctrl.abort();
    else opts.signal.addEventListener("abort", () => ctrl.abort());
  }
  let resp: Response;
  try {
    resp = await fetch(url, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        `Délai dépassé (${Math.round(opts.timeoutMs / 1000)} s) — l'API RAG à ${API_BASE_URL} ne répond pas. Le serveur uvicorn est-il démarré ?`,
      );
    }
    throw new ApiError(
      `Impossible de joindre l'API RAG à ${API_BASE_URL} (${err instanceof Error ? err.message : String(err)}).`,
    );
  } finally {
    clearTimeout(timer);
  }
  if (!resp.ok) {
    throw new ApiError(await formatError(resp), resp.status);
  }
  // 204 / empty body: return null and let callers branch.
  const text = await resp.text();
  if (!text) return null as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError(`Réponse non-JSON de l'API (HTTP ${resp.status}).`);
  }
}

async function formatError(resp: Response): Promise<string> {
  let detail: unknown;
  // `resp.text()` is the safe common path — JSON bodies are valid UTF-8 text
  // and `resp.json()` after a `text()` read would throw "Body already used".
  const raw = await resp.text();
  try {
    const body = JSON.parse(raw);
    detail =
      body && typeof body === "object" && "detail" in body
        ? (body as { detail: unknown }).detail
        : body;
  } catch {
    detail = raw;
  }
  const detailStr =
    typeof detail === "string" ? detail : JSON.stringify(detail);
  if (resp.status === 503) {
    return `Backend de génération/retrieval indisponible (503) : ${detailStr}`;
  }
  if (resp.status === 422) {
    return `Requête invalide (422) : ${detailStr}`;
  }
  return `Erreur de l'API (${resp.status}) : ${detailStr}`;
}

function buildQueryBody(req: QueryRequest): Record<string, unknown> {
  // Only send optional fields when the caller set them — same logic as the
  // Streamlit client, so the server falls back to its own defaults.
  const payload: Record<string, unknown> = {
    question: req.question,
    include_trace: req.include_trace ?? false,
  };
  if (req.backend) payload.backend = req.backend;
  if (req.top_k != null) payload.top_k = req.top_k;
  return payload;
}

export const api = {
  health(signal?: AbortSignal): Promise<HealthResponse> {
    return request("GET", "/health", null, {
      timeoutMs: SHORT_TIMEOUT_MS,
      signal,
    });
  },
  documents(signal?: AbortSignal): Promise<DocumentsResponse> {
    return request("GET", "/documents", null, {
      timeoutMs: SHORT_TIMEOUT_MS,
      signal,
    });
  },
  query(req: QueryRequest, signal?: AbortSignal): Promise<QueryResponse> {
    return request("POST", "/query", buildQueryBody(req), {
      timeoutMs: DEFAULT_TIMEOUT_MS,
      signal,
    });
  },
};
