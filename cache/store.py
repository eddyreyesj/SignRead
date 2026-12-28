"""Caché persistente SHA-256 sobre SQLite para el proxy de SignRead.

Tabla: sign_cache(hash TEXT PK, upstream_id TEXT, video_url TEXT, created_at TEXT, hits INTEGER)

Responsabilidades (miembro B, tarea #2):
- normalize(texto): strip + lowercase + colapsar espacios internos.
- clave(texto, plain): SHA-256(normalizado + "|" + str(plain)).
- get(clave) -> (upstream_id | None, video_url | None)  (hit de caché, no llama a Sign-Speak)
- put(clave, upstream_id, video_url)                    (almacena al listo el job GET)
- video_url es de vida corta (~1h): se guarda con su expiración
  (url_expires_at, epoch). En hit, si faltan >5 min para caducar se
  sirve sin llamar a Sign-Speak; si caducó o está por caducar (o la
  entrada es vieja y no tiene expiración), se renueva con upstream_id.
- La clave es estable: cambiar normalize() invalida caché previa (versionar si se toca).
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "proxy.db"
_DB_PATH = Path(os.getenv("SIGNREAD_CACHE_DB", str(_DEFAULT_DB_PATH)))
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
            upstream_id TEXT,
            video_url  TEXT,
            created_at TEXT NOT NULL,
            hits       INTEGER NOT NULL DEFAULT 0,
            url_expires_at REAL
        )
        """
    )
    # Migración: añadir columna upstream_id a tablas existentes (compatibilidad).
    cols = [row[1] for row in conn.execute("PRAGMA table_info(sign_cache)").fetchall()]
    if "upstream_id" not in cols:
        conn.execute("ALTER TABLE sign_cache ADD COLUMN upstream_id TEXT")
    if "video_url" not in cols:
        conn.execute("ALTER TABLE sign_cache ADD COLUMN video_url TEXT")
    if "url_expires_at" not in cols:
        # Entradas viejas quedan con NULL = caducadas: renuevan una vez
        # y quedan con expiración (2026-12-23).
        conn.execute("ALTER TABLE sign_cache ADD COLUMN url_expires_at REAL")
    conn.commit()
    return conn


def get(clave_hash: str) -> tuple[str | None, str | None]:
    """Devuelve (upstream_id, video_url) si existe en caché, (None, None) si no."""
    conn = _conectar()
    try:
        row = conn.execute(
            "SELECT upstream_id, video_url FROM sign_cache WHERE hash = ?", (clave_hash,)
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE sign_cache SET hits = hits + 1 WHERE hash = ?",
                (clave_hash,),
            )
            conn.commit()
        return (row[0], row[1]) if row else (None, None)
    finally:
        conn.close()


def get_with_expiry(
    clave_hash: str,
) -> tuple[str | None, str | None, float | None]:
    """Como get(), pero también devuelve url_expires_at (epoch o None).

    None en la expiración = entrada vieja sin dato: tratar como caducada.
    """
    conn = _conectar()
    try:
        row = conn.execute(
            "SELECT upstream_id, video_url, url_expires_at "
            "FROM sign_cache WHERE hash = ?",
            (clave_hash,),
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE sign_cache SET hits = hits + 1 WHERE hash = ?",
                (clave_hash,),
            )
            conn.commit()
        return (row[0], row[1], row[2]) if row else (None, None, None)
    finally:
        conn.close()


def update_url(clave_hash: str, video_url: str, expires_at: float) -> None:
    """Renueva solo la URL firmada y su expiración, sin tocar hits."""
    conn = _conectar()
    try:
        conn.execute(
            "UPDATE sign_cache SET video_url = ?, url_expires_at = ? "
            "WHERE hash = ?",
            (video_url, expires_at, clave_hash),
        )
        conn.commit()
    finally:
        conn.close()


def put(
    clave_hash: str,
    upstream_id: str | None,
    video_url: str | None,
    expires_at: float | None = None,
) -> None:
    """Inserta o reemplaza la entrada de caché.

    expires_at (epoch) es la caducidad de la URL firmada; sin él, la
    entrada se trata como caducada y renueva en el próximo hit. Para
    entradas de texto (upstream_id None) no aplica.
    """
    ahora = datetime.now(timezone.utc).isoformat()
    conn = _conectar()
    try:
        conn.execute(
            """
            INSERT INTO sign_cache
                (hash, upstream_id, video_url, created_at, hits, url_expires_at)
            VALUES (?, ?, ?, ?, 0, ?)
            ON CONFLICT(hash) DO UPDATE SET
                upstream_id = excluded.upstream_id,
                video_url = excluded.video_url,
                created_at = excluded.created_at,
                hits = 0,
                url_expires_at = excluded.url_expires_at
            """,
            (clave_hash, upstream_id, video_url, ahora, expires_at),
        )
        conn.commit()
    finally:
        conn.close()
