"""Modelos Pydantic para la API del proxy SignRead."""

from typing import Optional
from pydantic import BaseModel, Field


class SignRequest(BaseModel):
    """Cuerpo de la peticion POST /api/sign."""

    text: str = Field(..., min_length=1, description="Texto a convertir en seña")
    plain: bool = Field(False, description="Si es texto plano (sin glosas)")


class JobResponse(BaseModel):
    """Respuesta de POST /api-sign."""

    job_id: str = Field(..., description="Identificador del trabajo")
    cached: bool = Field(..., description="True si vino de caché")
    video_url: Optional[str] = Field(None, description="URL del video si ya esta listo")


class JobStatus(BaseModel):
    """Respuesta de GET /api/sign/{job_id}."""

    status: str = Field(..., description="Estado del trabajo: pending, ready, error")
    video_url: Optional[str] = Field(None, description="URL del video si esta listo")