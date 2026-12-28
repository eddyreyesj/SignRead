"""Registro de jobs de generación en SQLite."""

import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "proxy.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            upstream_id TEXT,
            hash TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            video_url TEXT,
            error_msg TEXT,
            ip TEXT,
            key_hash TEXT,
            cached INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def create(
    *,
    status: str = "pending",
    upstream_id: str | None = None,
    hash_value: str | None = None,
    ip: str | None = None,
    cached: bool = False,
    video_url: str | None = None,
) -> str:
    """Crea un nuevo job y devuelve su job_id."""
    job_id = f"sr_{uuid.uuid4().hex[:16]}"
    now = time.time()
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO jobs
                (job_id, upstream_id, hash, status, video_url, error_msg,
                 ip, key_hash, cached, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                upstream_id,
                hash_value,
                status,
                video_url,
                ip,
                hash_value,
                1 if cached else 0,
                now,
                now,
            ),
        )
        conn.commit()
        return job_id
    finally:
        conn.close()


def get(job_id: str) -> dict | None:
    """Devuelve un job por su ID, o None si no existe."""
    conn = _connect()
    try:
        row = conn.execute(
            """
            SELECT job_id, upstream_id, hash, status, video_url, error_msg,
                   ip, key_hash, cached, created_at, updated_at
            FROM jobs WHERE job_id = ?
            """,
            (job_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "job_id": row[0],
            "upstream_id": row[1],
            "hash": row[2],
            "status": row[3],
            "video_url": row[4],
            "error_msg": row[5],
            "ip": row[6],
            "key_hash": row[7],
            "cached": bool(row[8]),
            "created_at": row[9],
            "updated_at": row[10],
        }
    finally:
        conn.close()


def update(
    job_id: str,
    *,
    status: str | None = None,
    video_url: str | None = None,
    error_msg: str | None = None,
) -> None:
    """Actualiza campos de un job existente."""
    now = time.time()
    conn = _connect()
    try:
        sets = []
        params: list = []
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if video_url is not None:
            sets.append("video_url = ?")
            params.append(video_url)
        if error_msg is not None:
            sets.append("error_msg = ?")
            params.append(error_msg)
        if not sets:
            return
        sets.append("updated_at = ?")
        params.append(now)
        params.append(job_id)
        conn.execute(
            f"UPDATE jobs SET {', '.join(sets)} WHERE job_id = ?",
            params,
        )
        conn.commit()
    finally:
        conn.close()


def mark_expired(seconds: int = 300) -> int:
    """Marca como 'expired' los jobs 'pending' cuya creado_at supera el timeout.

    Devuelve cuántos jobs expiró. Úsalo en una tarea de limpieza periódica para
    que no queden jobs pendientes eternos consumiendo cupo de upstream.
    """
    now = time.time()
    cutoff = now - seconds
    conn = _connect()
    try:
        cur = conn.execute(
            """
            UPDATE jobs SET status = 'expired', updated_at = ?
            WHERE status = 'pending' AND created_at < ?
            """,
            (now, cutoff),
        )
        conn.commit()
        return cur.rowcount or 0
    finally:
        conn.close()
