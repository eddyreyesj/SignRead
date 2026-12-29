"""Cliente HTTP para la API de Sign-Speak (generaciones de avatar).

Unificado (miembro D, tarea #43):
- Modelo por defecto: "slg.3" (contrato verificado contra API real).
- Una sola fuente de verdad para la base URL: SIGN_SPEAK_BASE_URL.
  (config.py lee SIGN_SPEAK_BASE_URL pero no la usa en el camino crítico;
   el cliente es quien construye la URL completa. SIGN_SPEAK_BASE_URL es la
   unica fuente de verdad para evitar defaults distintos entre modulos.)
- Soporte para Idempotency-Key: si se pasa idempotency_key, se envia como
  cabecera Idempotency-Key para no duplicar cobros en reintentos.
"""

import os
from typing import Any

import httpx

# Una sola fuente de verdad: base URL de la API de Sign-Speak.
# Lee la misma variable que app/config.py (SIGN_SPEAK_BASE_URL) para no tener
# dos defaults distintos entre modulos.
API_BASE = os.environ.get("SIGN_SPEAK_BASE_URL", "https://api.sign-speak.com/v1")
API_KEY = os.environ.get("SIGN_SPEAK_API_KEY", "")


class SignSpeakError(Exception):
    """Error levantado por el cliente de Sign-Speak."""


class SignSpeakClient:
    """Cliente asíncrono para crear y consultar generaciones de Sign-Speak."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        self.api_key = api_key or API_KEY
        self.base_url = (base_url or API_BASE).rstrip("/")
        if not self.base_url.endswith("/v1"):
            self.base_url += "/v1"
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
        model: str = "slg.3",
        avatar: str = "default-female",
        background: str = "original",
        background_color: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Crea una generación y devuelve la respuesta inicial (202 queued).

        Si se pasa idempotency_key, se envia como cabecera Idempotency-Key
        para que la API no duplique la generacion ni cobre dos veces.
        """
        client = await self._get_client()
        headers: dict[str, str] = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        resp = await client.post(
            "/sign/generations",
            json=self._payload(model, text, avatar, background,
                               background_color),
            headers=headers or None,
        )
        if resp.status_code >= 400:
            raise SignSpeakError(
                f"Sign-Speak {resp.status_code}: {resp.text[:500]}"
            )
        return resp.json()

    @staticmethod
    def _payload(model, text, avatar, background, background_color):
        payload = {"model": model, "input": {"text": text}, "avatar": avatar}
        if background and background != "original":
            payload["background"] = background
            if background == "solid" and background_color:
                payload["background_color"] = background_color
        return payload

    async def create_client_secret(self) -> dict[str, Any]:
        """Mints a one-call realtime client secret (Ask in ASL).

        Verified contract (docs.sign-speak.com/guides/realtime,
        2026-12-22): POST /realtime/client_secrets with the SECRET
        key; session config is locked in here. Returns the upstream
        body: client_secret {value, expires_at}, ice_servers, session.
        """
        client = await self._get_client()
        resp = await client.post(
            "/realtime/client_secrets",
            json={
                "session": {
                    "modalities": ["slr"],
                    "slr": {"model": "iris.5.glimpse"},
                },
                "expires_after_seconds": 120,
            },
        )
        if resp.status_code >= 400:
            # Keep the status machine-readable for the endpoint; never
            # echo the key (it is not in the body anyway).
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
