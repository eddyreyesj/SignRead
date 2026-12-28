"""Logging estructurado: una línea JSON por job."""

import json
import logging
import os
from datetime import datetime, timezone


logger = logging.getLogger("signread.proxy")


def _safe_json(obj) -> str:
    """Serializa a JSON de forma segura: descarta claves no serializables."""
    try:
        return json.dumps(obj, ensure_ascii=False)
    except (TypeError, ValueError):
        safe: dict = {}
        for k, v in obj.items():
            try:
                json.dumps(v, ensure_ascii=False)
                safe[k] = v
            except (TypeError, ValueError):
                continue
        return json.dumps(safe, ensure_ascii=False)


def log_job(
    *,
    job_id: str,
    key_hash: str | None = None,
    cache: str | None = None,
    latency_ms: float | None = None,
    status: str | None = None,
    ip: str | None = None,
    error_msg: str | None = None,
    extra: dict | None = None,
) -> None:
    """Emite una línea JSON con los datos del job. Nunca lanza excepcion."""
    entry: dict = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "job_id": job_id,
    }
    if key_hash is not None:
        entry["hash"] = key_hash
    if cache is not None:
        entry["cache"] = cache
    if latency_ms is not None:
        try:
            entry["latency_ms"] = round(float(latency_ms), 2)
        except (TypeError, ValueError):
            pass
    if status is not None:
        entry["status"] = status
    if ip is not None:
        entry["ip"] = ip
    if error_msg is not None:
        entry["error_msg"] = error_msg
    if extra:
        entry.update(extra)
    logger.info(_safe_json(entry))


def setup_logging(level: str | None = None) -> None:
    """Configura logging básico: una línea JSON por job, sin formato extra.

    Llamar una vez en el punto de arranque (main.py o script de inicio).
    Respeta LOG_LEVEL del entorno; por defecto INFO.
    Idempotente: si ya hay handlers configurados, no los duplica.
    """
    lvl = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    if not logging.getLogger("signread.proxy").handlers:
        logging.basicConfig(
            level=getattr(logging, lvl, logging.INFO),
            format="%(message)s",
        )
