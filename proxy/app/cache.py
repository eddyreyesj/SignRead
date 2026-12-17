"""Caché persistente de generaciones de SignRead (SQLite).

La clave es SHA-256(texto_normalizado + "|" + plain).
Un hit de caché evita llamar a Sign-Speak y no consume rate limit.
"""

import hashlib
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "proxy.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sign_cache (
            hash TEXT PRIMARY KEY,
            video_url TEXT NOT NULL,
            created_at REAL NOT NULL,
            hits INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    return conn


def normalize(text: str) -> str:
    """Normalización determinista: strip, lowercase, colapsar espacios internos."""
    return " ".join(text.strip().lower().split())


def key_hash(text: str, plain: bool | None = False) -> str:
    """Calcula SHA-256 del texto normalizado más la bandera plain."""
    normalized = normalize(text)
    payload = f"{normalized}|{str(plain)}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def get(hash_value: str) -> str | None:
    """Devuelve video_url si existe en caché, None si no."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT video_url FROM sign_cache WHERE hash = ?",
            (hash_value,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE sign_cache SET hits = hits + 1 WHERE hash = ?",
                (hash_value,),
            )
            conn.commit()
            return row[0]
        return None
    finally:
        conn.close()


def put(hash_value: str, video_url: str) -> None:
    """Guarda (o actualiza) un video_url en caché."""
    import time

    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO sign_cache (hash, video_url, created_at, hits)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(hash) DO UPDATE SET
                video_url = excluded.video_url,
                created_at = excluded.created_at
            """,
            (hash_value, video_url, time.time()),
        )
        conn.commit()
    finally:
        conn.close()
