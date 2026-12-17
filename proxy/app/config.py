"""Configuracion del proxy SignRead.

Centraliza los ajustes de entorno y las utilidades de CORS.
"""

import os
from typing import List

# --- Ajustes globales -------------------------------------------------------

class Settings:
    """Ajustes leídos de variables de entorno con valores por defecto seguros."""

    def __init__(self) -> None:
        self.app_name = os.getenv("SIGNREAD_APP_NAME", "SignRead Proxy")
        self.app_version = os.getenv("SIGNREAD_APP_VERSION", "0.1.0")
        self.sign_speak_base_url = os.getenv(
            "SIGN_SPEAK_BASE_URL", "https://api.sign-speak.com"
        )
        self.sign_speak_api_key = os.getenv("SIGN_SPEAK_API_KEY", "")
        self.rate_limit_per_minute = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
        self.cache_db_path = os.getenv("SIGNREAD_CACHE_DB", "proxy.db")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        self.debug = os.getenv("DEBUG", "false").lower() == "true"


settings = Settings()


def get_allowed_origins() -> List[str]:
    """Devuelve la lista de orígenes permitidos para CORS.

    Por defecto solo permite el mismo origen.  Se puede ampliar mediante
    la variable de entorno SIGNREAD_ALLOWED_ORIGINS (lista separada por comas).
    """
    raw = os.getenv("SIGNREAD_ALLOWED_ORIGINS", "")
    if raw.strip():
        return [o.strip() for o in raw.split(",") if o.strip()]
    # Por defecto no se permite ningún origen: CORS acotado, nunca "*".
    # Configurar SIGNREAD_ALLOWED_ORIGINS con los orígenes permitidos.
    return []