"""Logging estructurado: una línea JSON por job."""

import json
import logging
import os
from datetime import datetime, timezone


logger = logging.getLogger("signread.proxy")


def log_job(
    *,
    job_id: str,
    key_hash: str | None = None,
    cache: str | None = None,
    latency_ms: float | None = None,
    status: str | None = None,
    ip: str | None = None,
    extra: dict | None = None,
) -> None:
    """Emite una línea JSON con los datos del job."""
    entry: dict = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "job_id": job_id,
    }
    if key_hash is not None:
        entry["hash"] = key_hash
    if cache is not None:
        entry["cache"] = cache
    if latency_ms is not None:
        entry["latency_ms"] = round(latency_ms, 2)
    if status is not None:
        entry["status"] = status
    if ip is not None:
        entry["ip"] = ip
    if extra:
        entry.update(extra)
    logger.info(json.dumps(entry, ensure_ascii=False))


def setup_logging(level: str | None = None) -> None:
    """Configura logging básico: una línea JSON por job, sin formato extra.

    Llamar una vez en el punto de arranque (main.py o script de inicio).
    Respeta LOG_LEVEL del entorno; por defecto INFO.
    """
    lvl = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    logging.basicConfig(
        level=getattr(logging, lvl, logging.INFO),
        format="%(message)s",
    )