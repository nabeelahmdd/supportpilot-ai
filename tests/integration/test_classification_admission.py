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
