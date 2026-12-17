"""Tests de integración para los endpoints /api/sign.

Aislamiento: test_cache.py (miembro B) inserta app/ en sys.path e importa
`app/cache.py` como módulo `cache`, rompiendo `from cache.store import ...`.
Este test limpia sys.path/sys.modules antes de cada test para que `cache`
resuelva al paquete raíz de B (fuente de verdad #2), igual que main.py.
"""

import importlib
import os
import sys
import tempfile
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

# --- Aislamiento de sys.path y sys.modules (ejecutado antes de cada test) ---
proxy_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app_dir = os.path.join(proxy_dir, "app")


def _reset_imports():
    """Limpia sys.path y sys.modules para evitar colisiones entre app/cache y cache."""
    # Quitar app/ de sys.path si está
    if app_dir in sys.path:
        sys.path.remove(app_dir)
    # Quitar módulos cacheados que puedan interferir
    for mod in list(sys.modules.keys()):
        if mod == "cache" or mod.startswith("cache."):
            del sys.modules[mod]
        if mod == "app.main" or mod.startswith("app.main."):
            del sys.modules[mod]
        if mod == "app.jobs" or mod.startswith("app.jobs."):
            del sys.modules[mod]
        if mod == "rate_limit" or mod.startswith("rate_limit."):
            del sys.modules[mod]


@pytest.fixture
def _isolate(tmp_path):
    """Fixture que limpia imports, usa DB temporal, crea client fresco."""
    _reset_imports()

    # DB temporal por test
    tmp_db = tmp_path / "proxy.db"

    from app import jobs as jobs_module
    jobs_module.DB_PATH = tmp_db

    from cache import store as cache_module  # noqa: E402  (paquete raíz de B)
    cache_module._DB_PATH = tmp_db

    # Rate limiter limpio
    from rate_limit.limiter import limiter  # noqa: E402
    limiter._ventanas.clear()

    # Client fresco con la app recién importada
    import importlib

    importlib.reload(sys.modules["app.main"])
    from app.main import app as _app  # noqa: E402

    client = TestClient(_app)

    # Hacer disponible client y mocks al test
    _isolate.client = client
    _isolate.cache_module = cache_module
    _isolate.jobs_module = jobs_module


def _mock_sign_speak():
    """Mock de SignSpeakClient: retorna ids y estados completados."""
    p = patch("app.clients.sign_speak.SignSpeakClient")
    mock_client = p.start()
    mock_instance = AsyncMock()
    mock_instance.create_generation.return_value = {
        "id": "gen_test_123",
        "status": "completed",
        "output": {"video_url": "https://example.com/video_test.mp4"},
    }
    mock_instance.check_job.return_value = {
        "status": "completed",
        "output": {"video_url": "https://example.com/video_test.mp4"},
    }
    mock_instance.close = AsyncMock()
    mock_client.return_value = mock_instance
    return p


def test_create_sign_returns_job_id(_isolate):
    """POST /api/sign con texto válido devuelve 200 y job_id."""
    p = _mock_sign_speak()
    try:
        resp = _isolate.client.post(
            "/api/sign", json={"text": "Hola mundo", "plain": False}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "job_id" in data
        assert data["cached"] is False
        assert data["video_url"] is None
    finally:
        p.stop()


def test_create_sign_cached_path(_isolate):
    """POST /api/sign con texto ya en caché devuelve cached=True y video_url."""
    # Insertar directamente en caché
    _isolate.cache_module.put("hash_cached", "https://example.com/video_cached.mp4")
    p = _mock_sign_speak()
    try:
        resp = _isolate.client.post(
            "/api/sign", json={"text": "texto cacheado", "plain": False}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["cached"] is True
        assert data["video_url"] == "https://example.com/video_cached.mp4"
    finally:
        p.stop()


def test_get_sign_returns_ready(_isolate):
    """GET /api/sign/{job_id} devuelve status ready con video_url."""
    p = _mock_sign_speak()
    try:
        # Crear job primero
        resp = _isolate.client.post(
            "/api/sign", json={"text": "texto para get", "plain": False}
        )
        assert resp.status_code == 200
        job_id = resp.json()["job_id"]

        # Consultar estado
        get_resp = _isolate.client.get(f"/api/sign/{job_id}")
        assert get_resp.status_code == 200
        get_data = get_resp.json()
        assert get_data["status"] == "ready"
        assert get_data["video_url"] is not None
    finally:
        p.stop()


def test_get_sign_nonexistent_job():
    """GET /api/sign/{job_id} con job inexistente devuelve 404."""
    _reset_imports()
    from app.main import app
    client = TestClient(app)
    resp = client.get("/api/sign/no_existe")
    assert resp.status_code == 404


def test_rate_limit_429_after_many_requests(_isolate):
    """Tras agotar el límite (30/hr) se recibe 429 con cabecera Retry-After."""
    p = _mock_sign_speak()
    try:
        # Agotar el límite (default 30) con requests no-cacheados
        saw_429 = False
        for i in range(35):
            resp = _isolate.client.post(
                "/api/sign",
                json={"text": f"frase unica numero {i} para rate limit"},
            )
            if resp.status_code == 429:
                saw_429 = True
                assert "Retry-After" in resp.headers
                break
        assert saw_429, "Esperaba un 429 tras agotar el rate limit"
    finally:
        p.stop()


def test_create_sign_invalid_body(_isolate):
    """Body inválido (texto vacío) → 422 por validación de Pydantic."""
    resp = _isolate.client.post("/api/sign", json={"text": ""})
    assert resp.status_code == 422  # Pydantic validation: minLength 1