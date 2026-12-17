"""Esquemas Pydantic para el proxy de SignRead."""

from pydantic import BaseModel


class SignRequest(BaseModel):
    """Cuerpo de POST /api/sign."""
    text: str
    plain: bool | None = False


class JobResponse(BaseModel):
    """Respuesta de POST /api/sign."""
    job_id: str
    cached: bool
    video_url: str | None = None


class JobStatus(BaseModel):
    """Respuesta de GET /api/sign/{job_id}."""
    status: str  # "pending" | "ready" | "error"
    video_url: str | None = None
