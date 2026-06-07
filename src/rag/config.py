"""Central configuration for the RAG system.

All settings are read from environment variables / a local `.env` file via
pydantic-settings. Nothing here reaches out to the network — this module only
*describes* where the (local) services live and how the pipeline should behave.

The single most important invariant lives here: the embedding model
(`mxbai-embed-large`) has a HARD 512-token context window. Any chunk longer
than that is silently truncated by the model, which corrupts retrieval quality
without raising an error. `MAX_CHUNK_TOKENS` is validated to stay safely below
that ceiling so the rest of the codebase can rely on it.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Hard ceiling imposed by the embedding model's context window. bge-m3 supports
# 8192 tokens (vs mxbai-embed-large's 512). It is a property of the model, not a
# tunable — MAX_CHUNK_TOKENS must stay under it.
EMBEDDING_CONTEXT_WINDOW: int = 8192


class ChunkStrategy(StrEnum):
    """Switchable chunking strategies. All respect MAX_CHUNK_TOKENS."""

    FIXED = "fixed"  # token-based fixed-size windows with overlap
    RECURSIVE = "recursive"  # split by section headers, sub-split if over cap
    SEMANTIC = "semantic"  # group sentences on topic boundaries (embed similarity)


class Settings(BaseSettings):
    """Typed, validated application settings.

    Environment variable names are the UPPER_CASE form of each field
    (e.g. `OLLAMA_BASE_URL` -> `ollama_base_url`).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Ollama (local inference server) ------------------------------------
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL of the local Ollama server. In Docker, set to "
        "http://host.docker.internal:11434 to reach the host.",
    )

    # --- Generation LLM -----------------------------------------------------
    llm_model: str = Field(
        default="qwen3:1.7b-q4_K_M",
        description="Ollama generation model (<= 4B params). Default is the 1.7B Q4_K_M "
        "build: it fits ENTIRELY on a 4GB GPU (100% offload, ~6s/query) and stays grounded. "
        "qwen3.5:4b(-q4_K_M) gives richer/longer answers but its ~3.4GB weights force ~48% "
        "CPU offload on 4GB VRAM (~56s/query). Override with LLM_MODEL.",
    )
    enable_thinking: bool = Field(
        default=False,
        description="Toggle qwen3.5 'thinking' mode so the model reasons over "
        "retrieved context before producing a cited answer.",
    )
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=1024, gt=0)
    llm_num_ctx: int = Field(
        default=8192,
        gt=0,
        description="Context window (Ollama `num_ctx`) for the generation model. RAG "
        "prompts here are a few thousand tokens (5 chunks <= 500 tok + system rules + "
        "<=1024 generated), so 8192 fits with headroom. CRITICAL on small GPUs: qwen3.5's "
        "own default is 262144, which inflates the KV cache to ~15GB and forces 100% CPU "
        "on 4GB VRAM. Keep this >= expected prompt+output to avoid silent prompt truncation.",
    )
    llm_seed: int | None = Field(
        default=None,
        description="Fixed sampling seed for reproducible generation (None = nondeterministic). "
        "Set it to make answers deterministic / A-B comparisons fair.",
    )

    # --- Embeddings ---------------------------------------------------------
    # bge-m3: multilingual (strong French), native 1024-dim dense vectors, 8192-token
    # window. Symmetric — needs NO query instruction prefix (see query_prompt_prefix).
    embedding_model: str = Field(default="bge-m3")
    embedding_dim: int = Field(
        default=1024,
        description="Output dimension of the embedding model. Must match the "
        "ChromaDB collection dimension.",
    )
    max_chunk_tokens: int = Field(
        default=500,
        gt=0,
        description="Cap on tokens per chunk, measured with the model's REAL tokenizer. "
        f"bge-m3's window is {EMBEDDING_CONTEXT_WINDOW}, so this is a RETRIEVAL-GRANULARITY "
        "choice (smaller chunks = more precise retrieval), not a hard model limit. Kept "
        "at 500 for parity with the prior mxbai setup so dense quality is comparable.",
    )
    # The model's own tokenizer COUNTS tokens for the cap. bge-m3 uses an XLM-RoBERTa
    # (SentencePiece) tokenizer; counting with it (not tiktoken) keeps chunking accurate
    # for any language. Loaded lazily (downloaded once, then cached).
    embedding_tokenizer: str = Field(default="BAAI/bge-m3")
    # bge-m3 is symmetric for dense retrieval and needs NO query instruction (unlike
    # mxbai, which wanted "Represent this sentence for searching relevant passages: ").
    # Empty by default; applied at query time only (documents are always embedded bare).
    query_prompt_prefix: str = Field(
        default="",
        description="Optional instruction prepended to queries before embedding. "
        "Empty for bge-m3 (symmetric). Set for asymmetric models that require it.",
    )

    # --- Chunking -----------------------------------------------------------
    chunk_strategy: ChunkStrategy = Field(
        default=ChunkStrategy.RECURSIVE,
        description="Active chunking strategy used by the ingestion pipeline.",
    )
    chunk_overlap_tokens: int = Field(
        default=60,
        ge=0,
        description="Token overlap between adjacent chunks (fixed/recursive sub-split).",
    )
    semantic_breakpoint_threshold: float = Field(
        default=0.55,
        ge=0.0,
        le=1.0,
        description="Cosine-similarity floor below which the semantic chunker starts "
        "a new chunk (lower = larger chunks).",
    )

    # --- Embeddings runtime -------------------------------------------------
    embedding_batch_size: int = Field(default=16, gt=0)
    ollama_timeout_s: float = Field(default=120.0, gt=0)
    ollama_max_retries: int = Field(default=3, ge=0)
    ollama_retry_backoff_s: float = Field(default=1.5, ge=0)

    # --- Deduplication ------------------------------------------------------
    dedup_similarity_threshold: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
        description="Cosine similarity above which a chunk is treated as a near-duplicate "
        "and skipped before insertion.",
    )

    # --- Data directories ---------------------------------------------------
    raw_data_dir: Path = Field(default=Path("data/raw"))
    processed_data_dir: Path = Field(default=Path("data/processed"))

    # --- Reranker (local cross-encoder) -------------------------------------
    reranker_model: str = Field(default="BAAI/bge-reranker-v2-m3")
    enable_rerank: bool = Field(
        default=True,
        description="If false, skip cross-encoder reranking and rank the final "
        "results by RRF score alone (faster; lower precision).",
    )

    # --- Generation grounding / verification --------------------------------
    refusal_message: str = Field(
        default="Information non trouvée dans les documents fournis.",
        description="Exact answer the LLM must return when the context lacks the answer.",
    )
    grounding_lexical_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Min fraction of a sentence's content words that must appear in its "
        "cited chunk(s) for the claim to count as grounded.",
    )
    grounding_embedding_threshold: float = Field(
        default=0.70,
        ge=0.0,
        le=1.0,
        description="bge-m3 cosine similarity that can rescue a paraphrased sentence whose "
        "lexical overlap is below threshold (figures must still match — similarity never "
        "rescues a wrong number).",
    )

    # --- Vector store (ChromaDB, file-based) --------------------------------
    chroma_persist_dir: Path = Field(default=Path("data/processed/chroma"))
    chroma_collection: str = Field(default="internal_docs")

    # --- Retrieval parameters -----------------------------------------------
    dense_top_k: int = Field(default=20, gt=0, description="Candidates from dense search.")
    bm25_top_k: int = Field(default=20, gt=0, description="Candidates from BM25 search.")
    rrf_k: int = Field(
        default=60,
        gt=0,
        description="Reciprocal Rank Fusion constant (standard default is 60).",
    )
    rerank_top_k: int = Field(
        default=5,
        gt=0,
        description="Documents kept after cross-encoder reranking and passed to the LLM.",
    )

    # --- Logging ------------------------------------------------------------
    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=True, description="Emit structured JSON logs.")

    # --- CORS ---------------------------------------------------------------
    # Comma-separated list of browser origins allowed to call the HTTP API
    # (FastAPI's CORSMiddleware). Default is the local Next.js dev server
    # (port 3000) so the portfolio front can consume the API without extra
    # config. Override with CORS_ALLOWED_ORIGINS — e.g.
    #   CORS_ALLOWED_ORIGINS=http://localhost:3000,https://my-front.example
    # Wildcards are NOT supported when allow_credentials=True, which is the
    # safe default for our API (no cookies, but we keep the option open for
    # future auth).
    cors_allowed_origins: list[str] = Field(
        # Both `localhost` and `127.0.0.1` are listed: browsers treat them as
        # DIFFERENT origins for CORS even when they resolve to the same loopback
        # IP, so we cover both spellings the dev server can be reached at.
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        description="Comma-separated list of allowed browser origins (CORS).",
    )

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, v):
        """Accept either a real list or a comma-separated string from .env."""
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # ------------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------------
    @field_validator("max_chunk_tokens")
    @classmethod
    def _enforce_embedding_window(cls, v: int) -> int:
        if v >= EMBEDDING_CONTEXT_WINDOW:
            raise ValueError(
                f"MAX_CHUNK_TOKENS={v} must stay below the embedding model's "
                f"context window of {EMBEDDING_CONTEXT_WINDOW} tokens, otherwise "
                "input is rejected/truncated by the embedder."
            )
        return v

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, v: str) -> str:
        level = v.upper()
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if level not in valid:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(valid)}, got {v!r}")
        return level

    @model_validator(mode="after")
    def _overlap_below_cap(self) -> Settings:
        if self.chunk_overlap_tokens >= self.max_chunk_tokens:
            raise ValueError(
                f"CHUNK_OVERLAP_TOKENS={self.chunk_overlap_tokens} must be smaller "
                f"than MAX_CHUNK_TOKENS={self.max_chunk_tokens}, otherwise the token "
                "splitter cannot advance."
            )
        return self

    # ------------------------------------------------------------------------
    # Derived values
    # ------------------------------------------------------------------------
    @computed_field  # type: ignore[prop-decorator]
    @property
    def ollama_openai_base_url(self) -> str:
        """OpenAI-compatible endpoint exposed by Ollama (`/v1`)."""
        return f"{self.ollama_base_url.rstrip('/')}/v1"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (single source of truth)."""
    return Settings()
