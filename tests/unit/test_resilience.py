import asyncio
from unittest.mock import AsyncMock

import pytest
from langchain_core.exceptions import ModelInvalidRequestError, ModelTimeoutError
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.modules.llm import execute_chain
from supportpilot_ai.modules.llm.exceptions import LLMTimeoutError
from supportpilot_ai.modules.llm.resilience import with_retry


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
