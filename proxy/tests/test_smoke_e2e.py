"""Tests smoke end-to-end para el proxy de SignRead.

Usan TestClient con mock de Sign-Speak. Verifican el flujo completo:
POST /api/sign → GET /api/sign/{job_id} → caché → rate limit → 404 → 422.
"""

import importlib
import os
import sys
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

proxy_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app_dir = os.path.join(proxy_dir, "app")


def _reset_imports():
    if app_dir in sys.path:
        sys.path.remove(app_dir)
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
def _reset_state(tmp_path):
    """Fixture que limpia imports, usa DB temporal, crea client fresco."""
    _reset_imports()

    tmp_db = tmp_path / "proxy.db"

    from app import jobs as jobs_module
    jobs_module.DB_PATH = tmp_db

    from cache import store as cache_module  # noqa: E402
    cache_module._DB_PATH = tmp_db

    from rate_limit.limiter import limiter  # noqa: E402
    limiter._ventanas.clear()

    import importlib

    importlib.reload(sys.modules["app.main"])
    from app.main import app as _app  # noqa: E402

    client = TestClient(_app)

    _reset_state.client = client
    _reset_state.cache_module = cache_module
    _reset_state.jobs_module = jobs_module


def _mock_sign_speak():
    p = patch("app.clients.sign_speak.SignSpeakClient")
    mock_client = p.start()
    mock_instance = AsyncMock()
    mock_instance.create_generation.return_value = {
        "id": "gen_smoke_123",
        "status": "completed",
        "output": {"video_url": "https://example.com/video_smoke.mp4"},
    }
    mock_instance.check_job.return_value = {
        "status": "completed",
        "output": {"video_url": "https://example.com/video_smoke.mp4"},
    }
    mock_instance.close = AsyncMock()
    mock_client.return_value = mock_instance
    return p


def test_flujo_completo_post_y_get(_reset_state):
    """POST /api/sign crea job y GET /api/sign/{job_id} lo resuelve."""
    p = _mock_sign_speak()
    try:
        resp = _reset_state.client.post(
            "/api/sign", json={"text": "hola mundo smoke", "plain": False}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "job_id" in data
        assert data["cached"] is False

        get_resp = _reset_state.client.get(f"/api/sign/{data['job_id']}")
        assert get_resp.status_code == 200
        get_data = get_resp.json()
        assert get_data["status"] == "ready"
        assert get_data["video_url"] is not None
    finally:
        p.stop()


def test_camino_cache_hit(_reset_state):
    """Segundo POST con mismo texto devuelve caché (hit)."""
    # Primera creación
    p = _mock_sign_speak()
    try:
        resp1 = _reset_state.client.post(
            "/api/sign", json={"text": "texto para cache hit", "plain": False}
        )
        assert resp1.status_code == 200

        # Segundo POST con el mismo texto → debe venir de caché
        resp2 = _reset_state.client.post(
            "/api/sign", json={"text": "texto para cache hit", "plain": False}
        )
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["cached"] is True
        assert data2["video_url"] is not None
    finally:
        p.stop()


def test_rate_limit_429_con_retry_after(_reset_state):
    """Tras agotar el límite (30/hr) se recibe 429 con cabecera Retry-After."""
    p = _mock_sign_speak()
    try:
        saw_429 = False
        for i in range(40):
            resp = _reset_state.client.post(
                "/api/sign", json={"text": f"rate limit prueba unica {i}", "plain": False}
            )
            if resp.status_code == 429:
                saw_429 = True
                assert "Retry-After" in resp.headers
                break
        assert saw_429, "Esperaba un 429 tras agotar el rate limit"
    finally:
        p.stop()


def test_job_inexistente_404(_reset_state):
    """GET /api/sign/{job_id} con job inexistente devuelve 404."""
    resp = _reset_state.client.get("/api/sign/no_existe")
    assert resp.status_code == 404


def test_cuerpo_invalido_422():
    """Body inválido (texto vacío) → 422 por validación de Pydantic."""
    _reset_imports()
    from app.main import app
    client = TestClient(app)
    resp = client.post("/api/sign", json={"text": ""})
    assert resp.status_code == 422