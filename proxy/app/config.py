"""Configuración del proxy vía variables de entorno."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SIGN_SPEAK_API_KEY: str
    LLM_API_KEY: str = ""
    PORT: int = 8000
    ALLOWED_ORIGINS: str = ""
    RATE_LIMIT_PER_HOUR: int = 30

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()


def get_allowed_origins() -> list[str]:
    """Parse ALLOWED_ORIGINS en lista de strings."""
    raw = settings.ALLOWED_ORIGINS.strip()
    if not raw:
        return []
    return [o.strip() for o in raw.split(",") if o.strip()]
