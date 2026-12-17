"""Tests unitarios del módulo de caché."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import cache  # noqa: E402


def test_clave_is_deterministic():
    h1 = cache.clave("Hola mundo", False)
    h2 = cache.clave("Hola mundo", False)
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_clave_changes_with_plain():
    h_plain = cache.clave("Hola mundo", True)
    h_no_plain = cache.clave("Hola mundo", False)
    assert h_plain != h_no_plain


def test_clave_normalizes_whitespace_and_case():
    h1 = cache.clave("  Hola   Mundo  ", False)
    h2 = cache.clave("hola mundo", False)
    assert h1 == h2


def test_get_put_roundtrip():
    original_db = cache._DB_PATH
    try:
        cache._DB_PATH = Path(tempfile.mktemp(suffix=".db"))
        cache.put("abc123", "https://example.com/video.mp4")
        url = cache.get("abc123")
        assert url == "https://example.com/video.mp4"

        # Overwrite
        cache.put("abc123", "https://example.com/video2.mp4")
        url = cache.get("abc123")
        assert url == "https://example.com/video2.mp4"
    finally:
        cache._DB_PATH = original_db