import asyncio
import os
from uuid import uuid4

import pytest
from anyio import CapacityLimiter
from pydantic import SecretStr

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.redis import build_redis
from supportpilot_ai.modules.ticket_classification.admission import (
    ClassificationCapacityError,
    classification_slot,
)


def test_shared_classification_limit(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL to test global classification admission")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "classification_global_limit", 1)

    async def scenario():
        client = build_redis()
        key = f"supportpilot:{settings.app_env}:classification:leases"
        release = asyncio.Event()
        entered = asyncio.Event()

        async def worker():
            async with classification_slot(CapacityLimiter(1), client):
                entered.set()
                await release.wait()

        try:
            await client.zadd(key, {"expired": 1})
            tasks = [asyncio.create_task(worker()) for _ in range(6)]
            await asyncio.wait_for(entered.wait(), 2)
            _, pending = await asyncio.wait(tasks, timeout=0.3)
            assert len(pending) == 1
            assert await client.zcard(key) == 1
            assert await client.pttl(key) > 0
            release.set()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            assert sum(isinstance(r, ClassificationCapacityError) for r in results) == 5
            assert await client.exists(key) == 0
            await worker()
        finally:
            release.set()
            await client.delete(key)
            await client.aclose()

    asyncio.run(scenario())


def test_api_and_evaluation_share_one_pool(monkeypatch, capsys):
    import runpy
    from pathlib import Path
    from unittest.mock import AsyncMock, Mock, patch

    from fastapi.testclient import TestClient
    from langchain_core.runnables import RunnableLambda

    from supportpilot_ai.main import create_app

    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for shared admission")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "classification_global_limit", 1)
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "llm_fallback_model", None)
    evaluate = runpy.run_path(
        str(Path(__file__).parents[2] / "scripts/evaluate_classification.py")
    )["evaluate"]
    infer = AsyncMock(return_value={"category": "order"})

    def provider():
        model = Mock()
        model.root_async_client.close = AsyncMock()
        model.with_structured_output.return_value = RunnableLambda(infer)
        return model

    async def scenario():
        redis = build_redis()
        try:
            with (
                patch(
                    "supportpilot_ai.ai.llm.lifecycle.build_primary_model",
                    side_effect=provider,
                ),
                TestClient(create_app()) as client,
            ):
                async with classification_slot(CapacityLimiter(1), redis):
                    response = client.post(
                        "/api/v1/tickets/classify", json={"query": "order?"}
                    )
                    assert response.status_code == 503
                    assert response.json()["error"]["code"] == "classification_capacity"
                    await evaluate()
                    assert (
                        '"actual": "classification_capacity"' in capsys.readouterr().out
                    )
                    infer.assert_not_awaited()
                assert (
                    client.post(
                        "/api/v1/tickets/classify", json={"query": "order?"}
                    ).status_code
                    == 200
                )
                infer.assert_awaited_once()
        finally:
            await redis.aclose()

    asyncio.run(scenario())
