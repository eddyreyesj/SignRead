# SignRead proxy (judges demo)

FastAPI proxy for the SignRead Chrome extension. Holds the Sign-Speak and
LLM keys server-side so judges need no account or key.

Deploy: Render free web service, Docker runtime, this repo root.
Set secrets in the Render dashboard only (see `.env.example`, Render
section). Render injects `PORT`; the Dockerfile reads it (local: 8003).
