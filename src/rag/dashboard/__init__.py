"""Streamlit dashboard over the live RAG HTTP API.

`api_client` is a thin, Streamlit-free HTTP client (so it can be unit-tested with
`httpx.MockTransport`); `app` is the Streamlit UI. The dashboard talks to the
FastAPI service over HTTP only — it imports nothing from the retrieval,
generation or verifier layers, which therefore stay untouched.
"""
