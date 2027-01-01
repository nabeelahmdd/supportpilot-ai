from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.api.dependencies import get_chat_chain, get_chat_fallback
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability.metrics import registry
from supportpilot_ai.main import create_app


def test_metrics_require_opt_in_and_count_sends(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "stream_metrics_enabled", False)
    with TestClient(create_app()) as client:
        assert client.get("/metrics").status_code == 404
    monkeypatch.setattr(settings, "stream_metrics_enabled", True)
    app = create_app()
    app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(
        lambda _: "secret-text"
    )
    app.dependency_overrides[get_chat_fallback] = lambda: None

    def samples():
        return [
            registry.get_sample_value("supportpilot_stream_" + metric, labels) or 0
            for metric, labels in [
                ("first_text_seconds_count", {}),
                ("chunks_total", {}),
                ("outcomes_total", {"outcome": "completed"}),
            ]
        ]

    with TestClient(app) as client:
        before = samples()
        reply = client.post("/api/v1/chat/stream", json={"query": "secret-query"})
        assert "event: done" in reply.text
        assert samples() == [n + 1 for n in before]
        assert registry.get_sample_value("supportpilot_stream_active") == 0
        text = client.get("/metrics").text
        assert "supportpilot_stream_send_seconds_count" in text
        assert "secret-" not in text
        assert reply.headers["X-Request-ID"] not in text
