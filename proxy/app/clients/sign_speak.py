"""Cliente HTTP para la API de Sign-Speak (generaciones de avatar)."""

import os
from typing import Any

import httpx

API_BASE = os.environ.get("SIGN_SPEAK_API_BASE", "https://api.sign-speak.com/v1")
API_KEY = os.environ.get("SIGN_SPEAK_API_KEY", "")


class SignSpeakError(Exception):
    """Error levantado por el cliente de Sign-Speak."""


class SignSpeakClient:
    """Cliente asíncrono para crear y consultar generaciones de Sign-Speak."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        self.api_key = api_key or API_KEY
        self.base_url = (base_url or API_BASE).rstrip("/")
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if not self.api_key:
            raise SignSpeakError(
                "SIGN_SPEAK_API_KEY no configurada. Revisa tu archivo .env."
            )
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=30.0,
            )
        return self._client

    async def create_generation(
        self,
        text: str,
        *,
        model: str = "slg.3.md",
        avatar: str = "default-female",
    ) -> dict[str, Any]:
        """Crea una generación y devuelve la respuesta inicial (202 queued)."""
        client = await self._get_client()
        resp = await client.post(
            "/sign/generations",
            json={"model": model, "input": {"text": text}, "avatar": avatar},
        )
        if resp.status_code >= 400:
            raise SignSpeakError(
                f"Sign-Speak {resp.status_code}: {resp.text[:500]}"
            )
        return resp.json()

    async def check_job(self, generation_id: str) -> dict[str, Any]:
        """Consulta el estado de una generación existente."""
        client = await self._get_client()
        resp = await client.get(f"/sign/generations/{generation_id}")
        if resp.status_code >= 400:
            raise SignSpeakError(
                f"Sign-Speak {resp.status_code}: {resp.text[:500]}"
            )
        return resp.json()

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()