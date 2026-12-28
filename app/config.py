"""Configuracion del proxy SignRead.

Centraliza los ajustes de entorno y las utilidades de CORS.

Carga automáticamente el archivo `.env` situado junto al paquete `app/`
(signread/proxy/.env) si existe, para que las variables de entorno estén
disponibles sin necesidad de exportarlas a mano antes de lanzar uvicorn.
"""

import os
from pathlib import Path
from typing import List

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def _cargar_env() -> None:
    """Lee .env de forma manual (sin dependencia externa) y asigna variables
    de entorno que aún no estén definidas."""
    if not _ENV_PATH.exists():
        return
    for linea in _ENV_PATH.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        valor = valor.strip().strip('"').strip("'")
        if clave and clave not in os.environ:
            os.environ[clave] = valor


# Cargar .env al importar este módulo
_cargar_env()

# --- Ajustes globales -------------------------------------------------------

def _getenv_int(name: str, default: str) -> int:
    """Lee una variable de entorno como entero. Valor por defecto si no es numerica."""
    raw = os.getenv(name, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return int(default)


def _getenv_bool(name: str, default: str = "false") -> bool:
    """Lee una variable de entorno como booleano. Solo 'true' (case-insensitive) es True."""
    return os.getenv(name, default).strip().lower() == "true"


class Settings:
    """Ajustes leídos de variables de entorno con valores por defecto seguros."""

    def __init__(self) -> None:
        self.app_name = os.getenv("SIGNREAD_APP_NAME", "SignRead Proxy")
        self.app_version = os.getenv("SIGNREAD_APP_VERSION", "0.1.0")
        # SIGN_SPEAK_BASE_URL es la única fuente de verdad para la URL base
        # de Sign-Speak. clients/sign_speak.py debe leer esta misma variable
        # (no una distinta como SIGN_SPEAK_API_BASE) para evitar defaults
        # desalineados (uno con /v1, otro sin).
        self.sign_speak_base_url = os.getenv(
            "SIGN_SPEAK_BASE_URL", "https://api.sign-speak.com/v1"
        )
        self.sign_speak_api_key = os.getenv("SIGN_SPEAK_API_KEY", "")
        # Optional secret key (s8k_sk_) used ONLY to mint realtime
        # client secrets for Ask in ASL. The publishable key used for
        # generations cannot mint them. Falls back to the API key.
        self.sign_speak_secret_key = os.getenv("SIGN_SPEAK_SECRET_KEY", "")
        self.rate_limit_per_hour = _getenv_int("RATE_LIMIT_PER_HOUR", "30")
        self.cache_db_path = os.getenv("SIGNREAD_CACHE_DB", "proxy.db")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        self.debug = _getenv_bool("DEBUG", "false")


settings = Settings()


def get_allowed_origins() -> List[str]:
    """Devuelve la lista de orígenes permitidos para CORS.

    Por defecto permite cualquier origen (*): necesario para desarrollo y
    extensiones de Chrome (origen chrome-extension://[id] dinámico).
    En producción, restringir con SIGNREAD_ALLOWED_ORIGINS (lista separada
    por comas, p. ej. https://miapp.com,https://admin.miapp.com).
    """
    raw = os.getenv("SIGNREAD_ALLOWED_ORIGINS", "")
    if raw.strip():
        return [o.strip() for o in raw.split(",") if o.strip()]
    # Por defecto permite cualquier origen: útil para desarrollo y extensiones
    # de Chrome. En producción, configurar SIGNREAD_ALLOWED_ORIGINS.
    return ["*"]
