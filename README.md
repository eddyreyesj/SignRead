# SignRead

<p align="center"><img src="https://signread.onrender.com/assets/readme-hero.jpg?v=8" alt="SignRead panel with its signing avatar" width="900"></p>

**Any web page, in ASL.** SignRead is a Chrome extension that translates,
explains and answers questions about any web page in American Sign Language,
sentence by sentence, with a signing avatar.

- 🤟 **Translate** the whole page, or select any text and sign just that.
- 💡 **Explain this page** in plain language, signed.
- **Ask** about the page by text, or sign your question with your camera.
- Plain language, signing speed, avatar and panel settings built in.

Built for the Sign-Speak IRIS 5 hackathon. Try it:
https://signread.onrender.com — download the extension there, no account
or keys needed.

## This repository

FastAPI proxy for the SignRead Chrome extension. Holds the Sign-Speak and
LLM keys server-side so judges need no account or key. The extension itself
ships in the judges ZIP served by the website.

Deploy: Render free web service, Docker runtime, this repo root.
Set secrets in the Render dashboard only (see `.env.example`, Render
section). Render injects `PORT`; the Dockerfile reads it (local: 8003).
