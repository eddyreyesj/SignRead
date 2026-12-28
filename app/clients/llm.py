"""Optional OpenAI-compatible LLM for plain language and page Q&A.

Configured purely by environment, so any compatible provider works
without code changes:

    LLM_BASE_URL   e.g. https://api.openai.com/v1
    LLM_API_KEY    provider key (server-side only, never in the extension)
    LLM_MODEL      model name at that provider
    LLM_TIMEOUT_SECONDS  optional, default 20

When any of the three is missing, or the call fails for any reason,
``complete`` returns None and the caller falls back to the local
heuristic. The proxy therefore keeps working with no LLM configured,
which is also the safe state for the judge deployment until a key is
chosen.
"""

import hashlib
import os
import re

import httpx


def llm_configured() -> bool:
    return bool(
        os.getenv("LLM_BASE_URL", "").strip()
        and os.getenv("LLM_API_KEY", "").strip()
        and os.getenv("LLM_MODEL", "").strip()
    )


def cache_namespace() -> str:
    """Cache key part that changes with provider AND model.

    Without this, switching the .env from Dulus to NVIDIA NIM (or from
    one NIM model to another) kept serving the previous model's cached
    Explain/Ask/simplify answers, so a comparison in the extension
    would silently measure the old model. The API key is never part
    of the namespace.
    """
    if not llm_configured():
        return "local"
    identity = (
        os.getenv("LLM_BASE_URL", "").strip().rstrip("/").lower()
        + "\n"
        + os.getenv("LLM_MODEL", "").strip()
    )
    return "llm-" + hashlib.sha256(identity.encode()).hexdigest()[:12]


async def complete(system: str, user: str, max_chars: int = 4000) -> str | None:
    """Return the model's reply, or None to signal "use the fallback"."""
    if not llm_configured():
        return None
    base = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
    except ValueError:
        timeout = 20.0
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {os.getenv('LLM_API_KEY', '').strip()}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": os.getenv("LLM_MODEL", "").strip(),
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001 - any failure means heuristic fallback
        return None
    if not isinstance(content, str):
        return None
    # Reasoning models (Kimi, Nemotron) may inline a <think> block in
    # content; it must never reach the signer.
    content = re.sub(r"<think>.*?</think>", " ", content, flags=re.DOTALL | re.IGNORECASE)
    content = " ".join(content.split()).strip()
    if not content:
        return None
    return content[:max_chars].strip()


async def complete_stream(system: str, user: str, max_chars: int = 4000):
    """Yield reply text deltas as the provider streams them.

    Same config/fallback contract as complete(), but failures raise
    instead of returning None: the caller may already have emitted
    sentences, so it decides whether a fallback is still possible.
    Raises RuntimeError when no LLM is configured.
    """
    if not llm_configured():
        raise RuntimeError("LLM not configured")
    base = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
    except ValueError:
        timeout = 20.0
    sent = 0
    # Reasoning models may stream a <think> block first; suppress it
    # with a tiny state machine so it never reaches the signer.
    think_state = "maybe"  # maybe -> in -> out
    pending = ""
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST",
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {os.getenv('LLM_API_KEY', '').strip()}",
                "Content-Type": "application/json",
            },
            json={
                "model": os.getenv("LLM_MODEL", "").strip(),
                "temperature": 0.2,
                "stream": True,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    import json as _json
                    delta = _json.loads(payload)["choices"][0]["delta"]
                    text = delta.get("content") or ""
                except Exception:  # noqa: BLE001 - skip malformed chunk
                    continue
                if not text:
                    continue
                if think_state == "maybe":
                    pending += text
                    stripped = pending.lstrip()
                    if stripped.lower().startswith("<think>"):
                        think_state = "in"
                        pending = stripped[7:]
                        text = ""
                    elif len(stripped) < 7 and "<think>".startswith(stripped.lower()):
                        continue
                    else:
                        think_state = "out"
                        text, pending = pending, ""
                if think_state == "in":
                    pending += text if text else ""
                    end = pending.lower().find("</think>")
                    if end == -1:
                        pending = pending[-8:]
                        continue
                    text = pending[end + 8:]
                    pending = ""
                    think_state = "out"
                    if not text:
                        continue
                if sent + len(text) > max_chars:
                    text = text[: max_chars - sent]
                if text:
                    sent += len(text)
                    yield text
                if sent >= max_chars:
                    break
