import asyncio
from unittest.mock import AsyncMock

import pytest
from langchain_core.exceptions import ModelInvalidRequestError, ModelTimeoutError
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.ai.llm import execute_chain
from supportpilot_ai.ai.llm.exceptions import LLMTimeoutError
from supportpilot_ai.ai.llm.resilience import with_retry


def test_transient_failure_recovers():
    call = AsyncMock(side_effect=[ModelTimeoutError("slow"), "ok"])
    chain = with_retry(RunnableLambda(call))
    assert asyncio.run(execute_chain(chain, "query")) == "ok"
    assert call.await_count == 2


def test_attempts_are_bounded():
    call = AsyncMock(side_effect=ModelTimeoutError("slow"))
    with pytest.raises(LLMTimeoutError):
        asyncio.run(execute_chain(with_retry(RunnableLambda(call)), "query"))
    assert call.await_count == 2


def test_invalid_request_is_never_retried():
    call = AsyncMock(side_effect=ModelInvalidRequestError("invalid"))
    with pytest.raises(ModelInvalidRequestError):
        asyncio.run(with_retry(RunnableLambda(call)).ainvoke("query"))
    assert call.await_count == 1


def test_fallback_uses_same_contract_once():
    from unittest.mock import Mock

    from supportpilot_ai.modules.ticket_classification.chain import (
        build_classification_chain,
    )
    from supportpilot_ai.modules.ticket_classification.schemas import (
        TicketClassification,
    )

    primary, fallback = Mock(), Mock()
    fail = AsyncMock(side_effect=ModelTimeoutError("slow"))
    recover = AsyncMock(return_value=TicketClassification(category="order"))
    primary.with_structured_output.return_value = RunnableLambda(fail)
    fallback.with_structured_output.return_value = RunnableLambda(recover)
    chain = build_classification_chain(primary, fallback)
    payload = {"query": "Where is order 123?", "company_name": "SupportPilot"}
    assert asyncio.run(execute_chain(chain, payload)).category == "order"
    assert fail.await_count == 2
    assert recover.await_count == 1
    assert primary.with_structured_output.call_args == (
        fallback.with_structured_output.call_args
    )


def test_slow_primary_leaves_time_for_fallback(monkeypatch):
    from supportpilot_ai.ai.llm.breaker import protect_primary
    from supportpilot_ai.ai.llm.budget import deadline
    from supportpilot_ai.core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 0.4)

    async def slow(_):
        await asyncio.sleep(2)

    secondary = AsyncMock(return_value="recovered")
    chain = protect_primary(
        RunnableLambda(slow), operation="classification", has_fallback=True
    ).with_fallbacks(
        [RunnableLambda(secondary)], exceptions_to_handle=(ModelTimeoutError,)
    )

    async def scenario():
        assert await execute_chain(chain, "query") == "recovered"
        assert deadline.get() is None

    asyncio.run(scenario())
    secondary.assert_awaited_once()


def test_slow_breaker_write_preserves_success(monkeypatch):
    from supportpilot_ai.ai.llm.breaker import protect_primary
    from supportpilot_ai.core.config import get_settings

    async def evaluate(script, *args):
        if "HSETNX" in script:
            return "token"
        await asyncio.sleep(2)

    redis = AsyncMock()
    redis.eval.side_effect = evaluate
    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 0.4)
    chain = protect_primary(
        RunnableLambda(lambda _: "ok"), operation="classification", client=redis
    )
    assert asyncio.run(execute_chain(chain, "query")) == "ok"
    assert redis.eval.await_count == 2


def test_skip_retry_when_budget_cannot_fit_two_calls(monkeypatch):
    from supportpilot_ai.ai.llm import protect_primary
    from supportpilot_ai.core import get_settings

    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 2)
    primary = AsyncMock(side_effect=ModelTimeoutError("timeout"))
    secondary = AsyncMock(return_value="ok")
    chain = protect_primary(
        RunnableLambda(primary), operation="classification", has_fallback=True
    ).with_fallbacks(
        [RunnableLambda(secondary)], exceptions_to_handle=(ModelTimeoutError,)
    )
    assert asyncio.run(execute_chain(chain, "query")) == "ok"
    primary.assert_awaited_once()
    secondary.assert_awaited_once()
