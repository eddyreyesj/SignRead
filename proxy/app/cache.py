"""Caché persistente SHA-256 sobre SQLite para el proxy de SignRead.

Fusión: diseño local (miembro B, store.py) + estructura app/ del proxy.

Tabla: sign_cache(hash TEXT PK, video_url TEXT, created_at TEXT, hits INTEGER)

Responsabilidades:
- normalize(texto): strip + colapsar espacios internos + lower.
- clave(texto, plain): SHA-256(normalizado + "|" + str(plain)).
- get(clave_hash) -> video_url | None   (hit de caché, no llama a Sign-Speak)
- put(clave_hash, video_url)            (almacena al listo el job GET)
- La clave es estable: cambiar normalize() invalida caché previa.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_DB_PATH = Path(os.getenv("SIGNREAD_CACHE_DB", "sign_cache.db"))
_NORMALIZE_WS = re.compile(r"\s+")


def normalize(texto: str) -> str:
    """Devuelve la forma canónica del texto para hashear."""
    return _NORMALIZE_WS.sub(" ", texto.strip()).lower()


def clave(texto: str, plain: bool | str | None = False) -> str:
    """SHA-256(texto normalizado + separador + representación de plain)."""
    payload = normalize(texto) + "|" + str(plain)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_DB_PATH))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sign_cache (
            hash       TEXT PRIMARY KEY,
            video_url  TEXT NOT NULL,
            created_at TEXT NOT NULL,
            hits       INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    return conn


def get(clave_hash: str) -> str | None:
    """Devuelve video_url si existe en caché, None si no. Incrementa hits."""
    conn = _conectar()
    try:
        row = conn.execute(
            "SELECT video_url FROM sign_cache WHERE hash = ?", (clave_hash,)
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE sign_cache SET hits = hits + 1 WHERE hash = ?",
                (clave_hash,),
            )
            conn.commit()
        return row[0] if row else None
    finally:
        conn.close()


def put(clave_hash: str, video_url: str) -> None:
    """Inserta o reemplaza la entrada de caché."""
    ahora = datetime.now(timezone.utc).isoformat()
    conn = _conectar()
    try:
        conn.execute(
            """
            INSERT INTO sign_cache (hash, video_url, created_at, hits)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(hash) DO UPDATE SET
                video_url = excluded.video_url,
                created_at = excluded.created_at,
                hits = 0
            """,
            (clave_hash, video_url, ahora),
        )
        conn.commit()
    finally:
        conn.close()