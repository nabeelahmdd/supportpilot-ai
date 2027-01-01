from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_core.runnables import Runnable

from supportpilot_ai.api.dependencies import (
    RuntimeDependency,
    get_chat_chain,
    get_chat_fallback,
)
from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.modules.chat import (
    ChatRequest,
    stream_chat,
    stream_slot,
)

router = APIRouter(prefix="/chat", tags=["Chat"])
ChatChain = Annotated[Runnable[dict[str, object], str], Depends(get_chat_chain)]


async def chat_batches(
    request: Request,
    payload: ChatRequest,
    chain: ChatChain,
    runtime: RuntimeDependency,
    fallback: Annotated[
        Runnable[dict[str, object], str] | None, Depends(get_chat_fallback)
    ],
) -> AsyncIterator[AsyncIterator[str]]:
    # The request owns the producer even if FastAPI stops pulling SSE events.
    async with (
        stream_slot(request.app.state.stream_slots, runtime.redis),
        stream_chat(payload.query, chain, fallback, tracing=runtime.tracing) as batches,
    ):
        yield batches


@router.post("/stream", response_class=EventSourceResponse)
async def chat_stream(
    request: Request, batches: Annotated[AsyncIterator[str], Depends(chat_batches)]
) -> AsyncIterator[ServerSentEvent]:
    request_id = request.state.request_id
    try:
        async for text in batches:
            yield ServerSentEvent(event="token", data={"text": text})
    except ApplicationError as exc:
        # HTTP headers have already been sent. Terminate with an SSE error.
        yield ServerSentEvent(
            event="error", data={"code": exc.code, "request_id": request_id}
        )
        return
    yield ServerSentEvent(event="done", data={"request_id": request_id})
