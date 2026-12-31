from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import CapacityLimiter, WouldBlock

from supportpilot_ai.core.exceptions import ApplicationError, ErrorCode


class StreamCapacityError(ApplicationError):
    code = ErrorCode.STREAM_CAPACITY
    message = "Chat capacity is temporarily unavailable."


@asynccontextmanager
async def stream_slot(slots: CapacityLimiter) -> AsyncIterator[None]:
    # Reject overload before sending HTTP headers. Do not queue pending clients.
    try:
        slots.acquire_nowait()
    except WouldBlock as exc:
        raise StreamCapacityError() from exc
    try:
        yield
    finally:
        slots.release()
