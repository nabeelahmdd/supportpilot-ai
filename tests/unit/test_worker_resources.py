import asyncio
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.ai.llm.exceptions import LLMConfigurationError
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app
from supportpilot_ai.runtime import create_runtime

PATH = "/api/v1/tickets/classify"


def test_concurrent_requests_and_overlapping_lifespans(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_required", True)

    def model():
        provider = Mock()
        provider.root_async_client.close = AsyncMock()

        async def infer(_):
            assert not provider.root_async_client.close.called
            return {"category": "order"}

        provider.with_structured_output.return_value = RunnableLambda(infer)
        return provider

    a, b = model(), model()
    redis_a, redis_b = AsyncMock(), AsyncMock()
    for redis in (redis_a, redis_b):
        redis.eval.return_value = "token"
    trace_a, trace_b = Mock(), Mock()
    first = create_app()
    second = create_app()
    with (
        patch(
            "supportpilot_ai.ai.llm.lifecycle.build_primary_model", side_effect=[a, b]
        ) as build,
        patch("supportpilot_ai.runtime.build_redis", side_effect=[redis_a, redis_b]),
        patch(
            "supportpilot_ai.runtime.build_tracing_client",
            side_effect=[trace_a, trace_b],
        ),
        patch("supportpilot_ai.infrastructure.observability.tracing.tracing_context"),
        TestClient(first) as client,
    ):
        assert build.call_count == 1

        def classify(_):
            return client.post(PATH, json={"query": "Order?"}).json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert list(pool.map(classify, range(4))) == [{"category": "order"}] * 4
        assert build.call_count == 1
        with TestClient(second):
            assert first.state.runtime.ai is not second.state.runtime.ai
        b.root_async_client.close.assert_awaited_once()
        redis_b.aclose.assert_awaited_once()
        trace_b.close.assert_called_once()
        redis_a.aclose.assert_not_awaited()
        trace_a.close.assert_not_called()
        assert classify(None) == {"category": "order"}
        assert build.call_count == 2
    a.root_async_client.close.assert_awaited_once()
    redis_a.aclose.assert_awaited_once()
    trace_a.close.assert_called_once()
    assert not hasattr(first.state, "runtime")


@pytest.mark.parametrize("required", [True, False])
def test_partial_startup_releases_primary(monkeypatch, required):
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_required", required)
    monkeypatch.setattr(settings, "llm_fallback_model", settings.llm_model)
    primary = Mock()
    primary.root_async_client.close = AsyncMock()
    with patch(
        "supportpilot_ai.ai.llm.lifecycle.build_primary_model", return_value=primary
    ):
        if required:
            with pytest.raises(LLMConfigurationError), TestClient(create_app()):
                pytest.fail("invalid fallback accepted")
        else:
            with TestClient(create_app()) as client:
                primary.root_async_client.close.assert_awaited_once()
                assert client.get("/api/v1/health").status_code == 200
                response = client.post(PATH, json={"query": "hello"})
                assert response.json()["error"]["code"] == "llm_configuration_error"
    primary.root_async_client.close.assert_awaited_once()


def test_cli_requires_model_even_in_development():
    async def scenario():
        async with create_runtime(require_ai=True):
            pytest.fail("missing model key accepted")

    with pytest.raises(LLMConfigurationError):
        asyncio.run(scenario())


def test_google_model_closes_both_owned_clients():
    from contextlib import AsyncExitStack

    from supportpilot_ai.ai.llm import build_models

    model = Mock(spec=["client"])
    model.client.aio.aclose = AsyncMock()

    async def scenario():
        async with AsyncExitStack() as stack:
            assert build_models(stack) == (model, None)
            model.client.close.assert_not_called()

    with patch(
        "supportpilot_ai.ai.llm.lifecycle.build_primary_model", return_value=model
    ):
        asyncio.run(scenario())
    model.client.aio.aclose.assert_awaited_once()
    model.client.close.assert_called_once()
