from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from supportpilot_ai.api.dependencies import get_classification_chain
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability.tracing import request_id, trace_run
from supportpilot_ai.main import create_app


def test_metadata_is_scoped_to_server_request(monkeypatch):
    monkeypatch.setattr(get_settings(), "langsmith_tracing", False)
    seen = []

    async def fake(payload, config):
        seen.append(config["metadata"])
        return {"category": "order"}

    app = create_app()
    app.dependency_overrides[get_classification_chain] = lambda: RunnableLambda(fake)
    with TestClient(app) as client:
        for _ in range(2):
            response = client.post(
                "/api/v1/tickets/classify",
                headers={"X-Tenant-ID": "spoof", "X-Request-ID": "spoof"},
                json={"query": "Order 123?"},
            )
            assert response.status_code == 200
            assert seen[-1]["request_id"] == response.headers["X-Request-ID"]
            assert seen[-1]["tenant_id"] == get_settings().tenant_id
    assert seen[0]["request_id"] != seen[1]["request_id"]
    assert request_id.get() is None


def test_tracing_opt_in(monkeypatch):
    monkeypatch.setattr(get_settings(), "langsmith_tracing", True)
    monkeypatch.setattr(get_settings(), "langsmith_api_key", SecretStr("offline"))
    with (
        patch("supportpilot_ai.infrastructure.observability.tracing.Client") as client,
        patch(
            "supportpilot_ai.infrastructure.observability.tracing.tracing_context"
        ) as context,
        TestClient(create_app()) as api,
    ):
        with trace_run("example", api.app.state.runtime.tracing) as config:
            assert config["run_name"] == "example"
        assert context.call_args.kwargs["client"] == client.return_value
        assert context.call_args.kwargs["enabled"] is True


def test_optional_trace_failure_preserves_result_and_errors(monkeypatch, caplog):
    import pytest

    monkeypatch.setattr(get_settings(), "langsmith_tracing", True)
    monkeypatch.setattr(get_settings(), "langsmith_api_key", SecretStr("offline"))
    with (
        patch(
            "supportpilot_ai.infrastructure.observability.tracing.Client",
            side_effect=RuntimeError("private"),
        ),
        TestClient(create_app()) as api,
    ):
        assert api.app.state.runtime.tracing is None
        with trace_run("success") as config:
            assert config["metadata"]["request_id"]
        with pytest.raises(KeyError), trace_run("failure"):
            raise KeyError("original")
    assert "private" not in caplog.text


def test_required_trace_configuration_checked_at_startup(monkeypatch):
    import pytest

    settings = get_settings()
    monkeypatch.setattr(settings, "langsmith_tracing", True)
    monkeypatch.setattr(settings, "langsmith_required", True)
    monkeypatch.setattr(settings, "langsmith_api_key", None)
    with pytest.raises(ValueError, match="LANGSMITH_API_KEY"), TestClient(create_app()):
        pytest.fail("missing required key accepted")
