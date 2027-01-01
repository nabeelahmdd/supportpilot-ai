import pytest

from supportpilot_ai.core.config import get_settings


@pytest.fixture(autouse=True)
def isolate_ai_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "langsmith_tracing", False)
    monkeypatch.setattr(settings, "redis_url", None)
    monkeypatch.setattr(settings, "stream_global_limit", 0)
    monkeypatch.setattr(settings, "llm_fallback_model", None)
    monkeypatch.setattr(settings, "ai_required", False)
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "classification_global_limit", 0)
    monkeypatch.setattr(settings, "langsmith_required", False)
    monkeypatch.setattr(settings, "google_api_key", None)
    monkeypatch.setattr(settings, "openai_api_key", None)
