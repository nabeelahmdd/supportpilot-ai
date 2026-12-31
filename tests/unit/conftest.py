import pytest

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm.breaker import get_redis


@pytest.fixture(autouse=True)
def isolate_ai_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "langsmith_tracing", False)
    monkeypatch.setattr(settings, "redis_url", None)
    get_redis.cache_clear()
    yield
    get_redis.cache_clear()
