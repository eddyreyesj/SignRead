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
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    async def create_generation(
        self,
        text: str,
        model: str = "iris-5",
        avatar: str = "default",
        plain: bool = False,
    ) -> dict[str, Any]:
        """Crea una nueva generación de avatar en Sign-Speak."""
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