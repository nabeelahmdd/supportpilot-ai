import asyncio
import os
from uuid import uuid4

import pytest
from anyio import CapacityLimiter
from pydantic import SecretStr

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.redis import build_redis
from supportpilot_ai.modules.chat.admission import StreamCapacityError, stream_slot


def test_shared_stream_limit(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL to test global stream admission")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "stream_global_limit", 1)

    async def scenario():
        client = build_redis()
        key = f"supportpilot:{settings.app_env}:chat:leases"
        release = asyncio.Event()
        entered = asyncio.Event()

        async def worker():
            async with stream_slot(CapacityLimiter(1), client):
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
            assert sum(isinstance(r, StreamCapacityError) for r in results) == 5
            assert await client.exists(key) == 0
            await worker()
        finally:
            release.set()
            await client.delete(key)
            await client.aclose()

    asyncio.run(scenario())


def test_orphaned_lease_expires_without_release(monkeypatch):
    from supportpilot_ai.infrastructure.admission import _CLAIM

    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    key = f"supportpilot:{uuid4().hex}:chat:leases"

    async def scenario():
        client = build_redis()
        try:
            # Simulate a process dying immediately after the atomic claim.
            assert await client.eval(_CLAIM, 1, key, 1, 300, "lost") == 1
            assert await client.eval(_CLAIM, 1, key, 1, 300, "next") == 0
            async with asyncio.timeout(3):
                while await client.exists(key):
                    await asyncio.sleep(0.02)
            assert await client.eval(_CLAIM, 1, key, 1, 300, "next") == 1
        finally:
            await client.delete(key)
            await client.aclose()

    asyncio.run(scenario())
