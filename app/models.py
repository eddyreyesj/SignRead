import re
"""Modelos Pydantic para la API del proxy SignRead."""

from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator


AVATARS = ("default-female", "default-male", "v2-subject-1",
           "v2-subject-2", "v2-subject-3")
VIDEO_BACKGROUNDS = ("original", "solid", "transparent")


class AvatarOptions(BaseModel):
    """Avatar/background choice for signing (v0.9.0).

    Whitelists mirror the verified Sign-Speak catalog. solid and
    transparent backgrounds exist only for v2-subject-* avatars;
    asking for them with a default-* avatar is a 422 here instead
    of a 502 from upstream (the extension also forces Original).
    """

    avatar: str = Field("default-female", description="Sign-Speak avatar id")
    background: str = Field("original", description="original|solid|transparent")
    background_color: Optional[str] = Field(
        None, description="Hex color for solid background, e.g. #112233")

    @field_validator("avatar")
    @classmethod
    def _avatar_whitelist(cls, v: str) -> str:
        if v not in AVATARS:
            raise ValueError(f"avatar must be one of {', '.join(AVATARS)}")
        return v

    @field_validator("background")
    @classmethod
    def _background_whitelist(cls, v: str) -> str:
        if v not in VIDEO_BACKGROUNDS:
            raise ValueError(
                f"background must be one of {', '.join(VIDEO_BACKGROUNDS)}")
        return v

    @field_validator("background_color")
    @classmethod
    def _background_color_hex(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("background_color must be a hex color like #112233")
        return v.lower()

    @model_validator(mode="after")
    def _background_needs_v2(self):
        if self.background != "original" and not self.avatar.startswith("v2-"):
            raise ValueError(
                "solid/transparent background requires a v2-subject avatar")
        if self.background == "solid" and not self.background_color:
            raise ValueError("solid background requires background_color")
        return self

    def cache_suffix(self) -> str:
        """Cache-key part; empty for the historical default so old
        cached videos keep hitting when nothing was chosen."""
        if self.avatar == "default-female" and self.background == "original":
            return ""
        color = self.background_color if self.background == "solid" else ""
        return f"|{self.avatar}|{self.background}|{color or ''}"


class SignRequest(AvatarOptions):
    """Cuerpo de la peticion POST /api/sign."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="Texto a convertir en seña (max 10.000 caracteres)",
    )
    plain: bool = Field(False, description="Si es texto plano (sin glosas)")

    @field_validator("text")
    @classmethod
    def _text_no_vacio_despues_de_strip(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("text no puede estar vacio tras eliminar espacios")
        return v.strip()


class SimplifyRequest(AvatarOptions):
    """Cuerpo de la peticion POST /api/simplify."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="Texto a simplificar a lenguaje sencillo (max 10.000 caracteres)",
    )
    plain: bool = Field(False, description="Si es texto plano (sin glosas)")

    @field_validator("text")
    @classmethod
    def _text_no_vacio_despues_de_strip(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("text no puede estar vacio tras eliminar espacios")
        return v.strip()


class JobResponse(BaseModel):
    """Respuesta de POST /api-sign."""

    job_id: str = Field(..., description="Identificador del trabajo")
    cached: bool = Field(..., description="True si vino de caché")
    video_url: Optional[str] = Field(None, description="URL del video si ya esta listo")


class SimplifyResponse(BaseModel):
    """Respuesta de POST /api/simplify."""

    job_id: str = Field(..., description="Identificador del trabajo de firma")
    simplified_text: str = Field(..., description="Texto simplificado a lenguaje sencillo")
    cached: bool = Field(..., description="True si el job vino de caché")
    video_url: Optional[str] = Field(None, description="URL del video si ya esta listo")


class SimplifyTextResponse(BaseModel):
    """Respuesta de POST /api/simplify/text (solo texto, sin firma)."""

    simplified_text: str


class AskRequest(BaseModel):
    """Cuerpo de la peticion POST /api/ask.

    Pregunta sobre el contenido de una página, con el texto de la página
    como contexto. Devuelve una respuesta corta basada en el texto.
    """

    question: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Pregunta sobre el contenido de la pagina (max 1.000 caracteres)",
    )
    page_text: str = Field(
        ...,
        min_length=1,
        max_length=50000,
        description="Texto de la pagina como contexto para responder (max 50.000 caracteres)",
    )

    @field_validator("question", "page_text")
    @classmethod
    def _no_vacio_despues_de_strip(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("no puede estar vacio tras eliminar espacios")
        return v.strip()


class AskResponse(BaseModel):
    """Respuesta de POST /api/ask."""

    answer: str = Field(..., description="Respuesta corta basada en el texto de la pagina")


class JobStatus(BaseModel):
    """Respuesta de GET /api/sign/{job_id}."""

    status: str = Field(..., description="Estado del trabajo: pending, ready, error")
    video_url: Optional[str] = Field(None, description="URL del video si esta listo")


class ExplainRequest(BaseModel):
    """Cuerpo de POST /api/explain: explicar que es la pagina."""

    title: str = Field("", max_length=500)
    url: str = Field("", max_length=2000)
    page_text: str = Field(..., min_length=1, max_length=50000)

    @field_validator("page_text")
    @classmethod
    def _page_text_no_vacio(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("page_text no puede estar vacio")
        return v.strip()


class ExplainResponse(BaseModel):
    """Respuesta de POST /api/explain."""

    explanation: str = Field(..., description="Explicacion en lenguaje simple, lista para signar")
