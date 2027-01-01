"""Propagate a monotonic deadline across LangChain's child tasks."""

import asyncio
from contextvars import ContextVar

from supportpilot_ai.core.config import get_settings

deadline: ContextVar[float | None] = ContextVar("llm_deadline", default=None)


def remaining() -> float:
    end = deadline.get()
    if end is None:
        return get_settings().llm_timeout_seconds
    return max(0.0, end - asyncio.get_running_loop().time())


def primary_seconds(has_fallback: bool) -> float:
    available = remaining()
    # Keep time for bookkeeping and at most one fallback attempt.
    margin = min(0.25, available * 0.1)
    reserve = (
        min(get_settings().llm_provider_timeout_seconds, available * 0.4)
        if has_fallback
        else 0
    )
    return available - margin - reserve
