import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

from supportpilot_ai.modules.llm import get_model


def test_concurrent_first_requests_construct_one_client(monkeypatch):
    start = Barrier(4)

    def build(_):
        time.sleep(0.05)
        return object()

    factory = Mock(side_effect=build)
    monkeypatch.setattr("supportpilot_ai.modules.llm.model._build_model", factory)

    def first_request(_):
        start.wait(timeout=3)
        return get_model()

    get_model.cache_clear()
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            models = list(pool.map(first_request, range(4)))
        assert factory.call_count == 1
        assert all(model is models[0] for model in models)
    finally:
        get_model.cache_clear()


def test_failed_startup_closes_primary(monkeypatch):
    from unittest.mock import AsyncMock

    import pytest
    from fastapi.testclient import TestClient

    from supportpilot_ai.core.config import get_settings
    from supportpilot_ai.main import create_app
    from supportpilot_ai.modules.llm import get_fallback_model
    from supportpilot_ai.modules.llm.exceptions import LLMConfigurationError

    settings = get_settings()
    monkeypatch.setattr(settings, "ai_required", True)
    monkeypatch.setattr(settings, "llm_fallback_model", settings.llm_model)
    primary = Mock()
    primary.root_async_client.close = AsyncMock()
    get_model.cache_clear()
    get_fallback_model.cache_clear()
    monkeypatch.setattr(
        "supportpilot_ai.modules.llm.model._build_model", Mock(return_value=primary)
    )
    with pytest.raises(LLMConfigurationError), TestClient(create_app()):
        pytest.fail("invalid fallback accepted")
    primary.root_async_client.close.assert_awaited_once()
    assert get_model.cache_info().currsize == 0
