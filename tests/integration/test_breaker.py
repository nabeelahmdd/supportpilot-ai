import asyncio
import os
from uuid import uuid4

import pytest
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from supportpilot_ai.ai.llm.breaker import (
    CircuitOpen,
    protect_primary,
)
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.redis import build_redis


def test_only_one_recovery_probe(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for the shared breaker test")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "llm_failure_threshold", 1)
    key = f"supportpilot:{settings.app_env}:classification:{settings.llm_model}"

    async def scenario():
        client = build_redis()
        calls = 0
        release = asyncio.Event()

        async def model(query):
            nonlocal calls
            calls += 1
            if calls <= 2:
                raise ModelTimeoutError("offline")
            await release.wait()
            return "ok"

        chain = protect_primary(
            RunnableLambda(model), operation="classification", client=client
        )
        try:
            with pytest.raises(ModelTimeoutError):
                await chain.ainvoke("open")
            with pytest.raises(CircuitOpen):
                await chain.ainvoke("reject")
            assert calls == 2
            await client.hset(key, "until", 0)
            probe = asyncio.create_task(chain.ainvoke("probe"))
            async with asyncio.timeout(3):
                while calls == 2:
                    await asyncio.sleep(0.01)
            results = await asyncio.gather(
                *(chain.ainvoke("compete") for _ in range(8)), return_exceptions=True
            )
            assert all(isinstance(result, CircuitOpen) for result in results)
            assert calls == 3
            release.set()
            assert await probe == "ok"
            assert await chain.ainvoke("closed") == "ok"
        finally:
            release.set()
            await client.delete(key)
            await client.aclose()

    asyncio.run(asyncio.wait_for(scenario(), timeout=10))


def test_provider_prefix_isolates_breaker_state(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for the shared breaker test")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "llm_model", "openai:shared-name")
    prefix = f"supportpilot:{settings.app_env}:classification:"
    first = prefix + "openai:shared-name"
    second = prefix + "google_genai:shared-name"

    async def scenario():
        client = build_redis()
        try:
            await client.hset(
                first, mapping={"generation": "open", "until": 9999999999}
            )
            chain = protect_primary(
                RunnableLambda(lambda query: "ok"),
                operation="classification",
                client=client,
            )
            with pytest.raises(CircuitOpen):
                await chain.ainvoke("same model suffix")
            monkeypatch.setattr(settings, "llm_model", "google_genai:shared-name")
            assert await chain.ainvoke("same model suffix") == "ok"
            assert await client.exists(second)
            assert await client.hget(first, "generation") == "open"
        finally:
            await client.delete(first, second)
            await client.aclose()

    asyncio.run(scenario())


def test_deadline_failure_opens_circuit(monkeypatch):
    from supportpilot_ai.ai.llm import execute_chain
    from supportpilot_ai.ai.llm.exceptions import LLMTimeoutError

    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for the shared breaker test")
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "llm_failure_threshold", 1)
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.5)
    key = f"supportpilot:{settings.app_env}:classification:{settings.llm_model}"

    async def slow(_):
        await asyncio.sleep(2)

    async def scenario():
        client = build_redis()
        chain = protect_primary(
            RunnableLambda(slow), operation="classification", client=client
        )
        try:
            with pytest.raises(LLMTimeoutError):
                await execute_chain(chain, "query")
            with pytest.raises(CircuitOpen):
                await chain.ainvoke("next")
        finally:
            await client.delete(key)
            await client.aclose()

    asyncio.run(scenario())


def test_same_provider_isolated_by_operation(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for the shared breaker test")
    settings = get_settings()
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    prefix = f"supportpilot:{settings.app_env}"
    first = f"{prefix}:classification:{settings.llm_model}"
    second = f"{prefix}:summary:{settings.llm_model}"

    async def scenario():
        client = build_redis()
        model = RunnableLambda(lambda _: "ok")
        try:
            await client.hset(
                first, mapping={"generation": "open", "until": 9999999999}
            )
            with pytest.raises(CircuitOpen):
                await protect_primary(
                    model, operation="classification", client=client
                ).ainvoke("test")
            other = protect_primary(model, operation="summary", client=client)
            assert await other.ainvoke("test") == "ok"
            assert await client.exists(second)
            assert await client.hget(first, "generation") == "open"
        finally:
            await client.delete(first, second)
            await client.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel", [True, False])
def test_cancel_or_stale_success_does_not_reset_failures(monkeypatch, cancel):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL")
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", uuid4().hex)
    monkeypatch.setattr(settings, "redis_url", SecretStr(url))
    key = f"supportpilot:{settings.app_env}:classification:{settings.llm_model}"

    async def scenario():
        redis = build_redis()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def slow(_):
            entered.set()
            await release.wait()
            return "ok"

        chain = protect_primary(
            RunnableLambda(slow), operation="classification", client=redis
        )
        await redis.hset(key, mapping={"generation": "original", "failures": 2})
        task = asyncio.create_task(chain.ainvoke("test"))
        try:
            await entered.wait()
            if cancel:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                await redis.hset(key, mapping={"generation": "new", "failures": 3})
                release.set()
                assert await task == "ok"
            assert await redis.hget(key, "failures") == ("2" if cancel else "3")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await redis.delete(key)
            await redis.aclose()

    asyncio.run(asyncio.wait_for(scenario(), 5))
