import pytest

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.redis import get_redis


@pytest.fixture(autouse=True)
def isolate_ai_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "langsmith_tracing", False)
    monkeypatch.setattr(settings, "redis_url", None)
    monkeypatch.setattr(settings, "stream_global_limit", 0)
    monkeypatch.setattr(settings, "llm_fallback_model", None)
    get_redis.cache_clear()
    yield
    get_redis.cache_clear()
