from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from supportpilot_ai.main import create_app


def test_outage_does_not_break_liveness() -> None:
    probe = AsyncMock(side_effect=TimeoutError("private connection info"))
    with (
        patch("supportpilot_ai.api.health.ping_database", probe),
        TestClient(create_app()) as client,
    ):
        live = client.get("/api/v1/health")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}
        probe.assert_not_called()
        ready = client.get("/api/v1/ready")
        assert ready.status_code == 503
        assert ready.json() == {"detail": "Database unavailable"}
        assert live.headers["X-Request-ID"] != ready.headers["X-Request-ID"]
        probe.assert_awaited_once()


def test_engine_disposed_on_shutdown() -> None:
    with patch("supportpilot_ai.main.build_engine") as build:
        dispose = AsyncMock()
        build.return_value.dispose = dispose
        with TestClient(create_app()):
            dispose.assert_not_awaited()
        dispose.assert_awaited_once()


def test_required_dependencies_gate_traffic_without_inference(monkeypatch):
    from supportpilot_ai.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "stream_global_limit", 1)
    with (
        patch("supportpilot_ai.api.health.ping_database", AsyncMock()),
        patch("supportpilot_ai.runtime.build_redis", return_value=AsyncMock()) as redis,
        TestClient(create_app()) as client,
    ):
        redis.return_value.ping.return_value = False
        assert client.get("/api/v1/ready").status_code == 503
        assert client.get("/api/v1/health").status_code == 200
        redis.return_value.ping.return_value = True
        assert client.get("/api/v1/ready").status_code == 200
        monkeypatch.setattr(settings, "ai_required", True)
        assert client.get("/api/v1/ready").status_code == 503


def test_global_capacity_requires_redis_at_startup(monkeypatch):
    import pytest

    from supportpilot_ai.core import get_settings

    monkeypatch.setattr(get_settings(), "classification_global_limit", 1)
    with pytest.raises(ValueError, match="REDIS_URL"), TestClient(create_app()):
        pytest.fail("missing Redis configuration accepted")
