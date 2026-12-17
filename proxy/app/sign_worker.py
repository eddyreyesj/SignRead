"""Worker asíncrono para procesar jobs pendientes de SignRead.

Responsabilidades:
- Consultar jobs pendientes en app.jobs (create/get/update ya existen).
- Descargar el video generado por Sign-Speak.
- Aplicar la firma (hash SHA-256 de integridad del contenido descargado).
- Actualizar el job a "ready" con video_url, o a "error" si falla.
- Loguear cada paso con app.job_logging.log_job.

Este módulo es intencionalmente independiente de main.py y jobs.py para no
solapar con la tarea #5 de C (regla 4: #5 < #6, C gana en main.py y jobs.py).
Se importa de los módulos de B: app.cache.store (caché) y
app.rate_limit.limiter (rate limit) — nunca de app/cache.py ni
app/rate_limit/limiter.py (duplicados locales de C).
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Optional

import httpx

from app import jobs as jobs_module
from cache import store as cache_store
from app.job_logging import log_job
from rate_limit import limiter as rate_limit_limiter

logger = logging.getLogger("signread.proxy.worker")


def _sha256_contenido(contenido: bytes) -> str:
    """Devuelve el hash SHA-256 del contenido (firma de integridad)."""
    return hashlib.sha256(contenido).hexdigest()


async def descargar_video(video_url: str, timeout: float = 30.0) -> bytes:
    """Descarga el contenido del video desde una URL. Lanza httpx.HTTPError si falla."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(video_url)
        resp.raise_for_status()
        return resp.content


def aplicar_firma(contenido: bytes) -> str:
    """Aplica la firma al contenido: devuelve el hash SHA-256 de integridad."""
    return _sha256_contenido(contenido)


async def procesar_job_pendiente(
    job_id: str,
    video_url: str,
    *,
    guardar_firma_en_cache: bool = False,
) -> bool:
    """Procesa un job pendiente: descarga, firma y actualiza a "ready".

    Returns True si se procesó con éxito, False si falló (el job queda en "error").
    """
    start = time.time()
    job = jobs_module.get(job_id)
    if not job:
        logger.warning("Worker: job %s no encontrado", job_id)
        return False

    try:
        contenido = await descargar_video(video_url)
        firma = aplicar_firma(contenido)

        # Opcional: registrar la firma en caché por si se necesita auditoría.
        if guardar_firma_en_cache and job.get("key_hash"):
            cache_store.put(job["key_hash"], f"firma:{firma}")

        latency_ms = (time.time() - start) * 1000
        jobs_module.update(job_id, status="ready", video_url=video_url)
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="miss",
            latency_ms=latency_ms,
            status="ready",
            ip=job.get("ip"),
            extra={"firma": firma, "accion": "worker_firma_aplicada"},
        )
        logger.info("Worker: job %s listo (firma=%s)", job_id, firma[:12])
        return True

    except Exception as exc:  # noqa: BLE001 - el worker nunca debe morir por un job
        latency_ms = (time.time() - start) * 1000
        jobs_module.update(job_id, status="error", error_msg=str(exc))
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="miss",
            latency_ms=latency_ms,
            status="error",
            ip=job.get("ip"),
            extra={"error": str(exc), "accion": "worker_error"},
        )
        logger.exception("Worker: job %s falló: %s", job_id, exc)
        return False


async def procesar_todos_los_pendientes(
    *,
    guardar_firma_en_cache: bool = False,
) -> int:
    """Recorre todos los jobs pendientes y los procesa uno a uno.

    Returns la cantidad de jobs procesados con éxito.
    """
    import sqlite3
    from pathlib import Path

    db_path = Path(__file__).resolve().parent.parent / "proxy.db"
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT job_id, video_url FROM jobs WHERE status = 'pending'"
        ).fetchall()
    finally:
        conn.close()

    exitos = 0
    for job_id, video_url in rows:
        if not video_url:
            continue
        ok = await procesar_job_pendiente(
            job_id, video_url, guardar_firma_en_cache=guardar_firma_en_cache
        )
        if ok:
            exitos += 1
    return exitos