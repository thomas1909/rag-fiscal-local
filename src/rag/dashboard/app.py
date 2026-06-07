"""Streamlit dashboard over the live RAG FastAPI service.

Run it (the API must be up — see below):

    # 1) start the API in one terminal:
    uvicorn rag.api.main:app
    # 2) start the dashboard in another:
    streamlit run src/rag/dashboard/app.py

The dashboard talks to the API over HTTP only (`RagApiClient`); it imports
NOTHING from the retrieval / generation / verifier layers, so those stay
untouched. Point it at a non-default API with the RAG_API_URL env var or the
sidebar field.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow `streamlit run src/rag/dashboard/app.py` (which runs the file as a plain
# script, with no package context) to import the installed `rag` package.
_SRC = Path(__file__).resolve().parents[2]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st  # noqa: E402

from rag.dashboard.api_client import (  # noqa: E402
    SHORT_TIMEOUT_S,
    ApiError,
    RagApiClient,
    default_api_url,
)

LOCAL_BACKEND = "qwen3:1.7b-q4_K_M"
CLOUD_BACKEND = "gpt-oss:120b-cloud"
BACKENDS = {
    f"Local — {LOCAL_BACKEND} (hors-ligne, défaut)": LOCAL_BACKEND,
    f"Cloud — {CLOUD_BACKEND} (quitte la machine ⚠)": CLOUD_BACKEND,
}

st.set_page_config(page_title="RAG fiscal — démo", page_icon="📄", layout="wide")


# --- cached network helpers --------------------------------------------------
# Cached so moving a slider doesn't re-hit the API; the query call is NOT cached.
@st.cache_data(ttl=30, show_spinner=False)
def _fetch_health(base_url: str) -> dict:
    return RagApiClient(base_url=base_url, timeout=SHORT_TIMEOUT_S).health()


@st.cache_data(ttl=30, show_spinner=False)
def _fetch_documents(base_url: str) -> dict:
    return RagApiClient(base_url=base_url, timeout=SHORT_TIMEOUT_S).documents()


def _grounding_view(score: float) -> tuple[str, str]:
    """(emoji, label) for a grounding score in [0, 1]."""
    if score >= 0.999:
        return "🟢", "Bien étayée"
    if score >= 0.5:
        return "🟡", "Partiellement étayée"
    return "🔴", "Faiblement étayée"


# --- sidebar -----------------------------------------------------------------
def render_sidebar() -> dict:
    st.sidebar.title("📄 RAG fiscal")
    st.sidebar.caption(
        "Questions-réponses **citées et vérifiées** sur la doc fiscale française. "
        "Retrieval hybride + reranker + génération locale + vérifieur déterministe."
    )

    base_url = st.sidebar.text_input("URL de l'API", value=default_api_url()).rstrip("/")

    try:
        health = _fetch_health(base_url)
        st.sidebar.success(
            f"API en ligne · génération `{health.get('llm_model', '?')}` · "
            f"embeddings `{health.get('embedding_model', '?')}`"
        )
    except ApiError as exc:
        st.sidebar.error(str(exc))

    st.sidebar.divider()
    backend_label = st.sidebar.selectbox("Modèle de génération", list(BACKENDS))
    backend = BACKENDS[backend_label]
    if backend == CLOUD_BACKEND:
        st.sidebar.warning(
            "Le backend cloud **envoie la question et le contexte hors de la machine** "
            "(benchmark uniquement). Le retrieval et le vérifieur restent locaux."
        )
    top_k = st.sidebar.slider("Passages de contexte (top_k)", 1, 20, 5)
    include_trace = st.sidebar.checkbox("Inclure la trace de retrieval + le raisonnement", False)

    return {
        "base_url": base_url,
        "backend": backend,
        "top_k": top_k,
        "include_trace": include_trace,
    }


# --- answer rendering --------------------------------------------------------
def render_answer(r: dict) -> None:
    cols = st.columns(2)
    cols[0].caption(f"Modèle : `{r.get('backend', '?')}`")
    latency = (r.get("latency") or {}).get("total_ms")
    if latency is not None:
        cols[1].caption(f"Latence : {latency / 1000:.1f} s")

    if r.get("refused"):
        st.warning(r.get("answer", ""))
        st.caption("Le contexte récupéré ne permettait pas de répondre : refus volontaire.")
        return

    st.markdown("### Réponse")
    st.markdown(r.get("answer", ""))

    score = float(r.get("grounding_score", 0.0))
    emoji, label = _grounding_view(score)
    m = st.columns(5)
    m[0].metric(f"{emoji} Étayage", f"{score * 100:.0f} %", help=label)
    m[1].metric("Phrases étayées", f"{r.get('n_supported', 0)}/{r.get('n_claims', 0)}")
    m[2].metric("Mal citées", r.get("n_mis_cited", 0))
    m[3].metric("Hallucinations", r.get("n_hallucinated", 0))
    m[4].metric("Citations", len(r.get("citations") or []))

    _render_verification(r.get("sentence_checks") or [])
    _render_citations(r.get("citations") or [])
    _render_sources(r.get("retrieved_sources") or [])

    thinking = r.get("thinking")
    if thinking:
        with st.expander("🧠 Raisonnement du modèle"):
            st.markdown(thinking)


def _render_verification(checks: list[dict]) -> None:
    if not checks:
        return
    st.markdown("### Vérification (par phrase)")
    for sc in checks:
        if not sc.get("is_claim"):
            icon = "💬"  # non-factual sentence: auto-OK, nothing to ground
        elif sc.get("supported"):
            icon = "✅"
        else:
            icon = "❌"
        st.markdown(f"{icon} {sc.get('sentence', '')}")
        for ff in sc.get("figure_findings") or []:
            found_in = ff.get("found_in") or []
            if found_in:
                markers = ", ".join(f"[{m}]" for m in found_in)
                st.caption(f"   ⚠ `{ff.get('figure')}` **mal cité** — présent dans {markers}.")
            else:
                st.caption(f"   ⚠ `{ff.get('figure')}` **hallucination** — dans aucun passage.")
        reason = sc.get("reason")
        if reason and sc.get("is_claim") and not sc.get("supported"):
            st.caption(f"   ↳ {reason}")


def _render_citations(citations: list[dict]) -> None:
    if not citations:
        return
    st.markdown("### Citations")
    for c in citations:
        page = c.get("page_number")
        page_str = f", p.{page}" if page is not None else ""
        st.markdown(f"- **[{c.get('marker')}]** {c.get('source_file')}{page_str}")


def _render_sources(sources: list[dict]) -> None:
    if not sources:
        return
    st.markdown("### Passages récupérés")
    for s in sources:
        page = s.get("page_number")
        page_str = f" · p.{page}" if page is not None else ""
        rerank = s.get("rerank_score")
        rerank_str = f" · rerank {rerank:.3f}" if rerank is not None else ""
        title = f"[{s.get('marker')}] {s.get('source_file')}{page_str}{rerank_str}"
        with st.expander(title):
            heading = s.get("section_heading")
            if heading:
                st.caption(heading)
            st.write(s.get("text", ""))
            trace = s.get("trace")
            if trace:
                st.caption("Trace de retrieval :")
                st.json(trace)


# --- corpus tab --------------------------------------------------------------
def render_corpus(base_url: str) -> None:
    try:
        docs = _fetch_documents(base_url)
    except ApiError as exc:
        st.error(str(exc))
        return
    c1, c2 = st.columns(2)
    c1.metric("Documents indexés", docs.get("total_documents", 0))
    c2.metric("Chunks totaux", docs.get("total_chunks", 0))
    rows = docs.get("documents") or []
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)


# --- main --------------------------------------------------------------------
def main() -> None:
    cfg = render_sidebar()
    tab_q, tab_corpus = st.tabs(["❓ Question", "📚 Corpus indexé"])

    with tab_q:
        question = st.text_area(
            "Votre question (en français)",
            value="Quel est le plafond du quotient familial ?",
            height=80,
        )
        if st.button("Poser la question", type="primary"):
            if not question.strip():
                st.warning("Saisissez une question.")
            else:
                try:
                    with st.spinner("Retrieval → reranking → génération → vérification…"):
                        client = RagApiClient(base_url=cfg["base_url"])
                        st.session_state["result"] = client.query(
                            question.strip(),
                            backend=cfg["backend"],
                            top_k=cfg["top_k"],
                            include_trace=cfg["include_trace"],
                        )
                except ApiError as exc:
                    st.session_state.pop("result", None)
                    st.error(str(exc))

        if "result" in st.session_state:
            render_answer(st.session_state["result"])

    with tab_corpus:
        render_corpus(cfg["base_url"])


main()
