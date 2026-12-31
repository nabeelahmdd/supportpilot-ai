from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_core.runnables import Runnable

from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.modules.chat import ChatRequest, get_chat_chain, stream_chat

router = APIRouter(prefix="/chat", tags=["Chat"])
ChatChain = Annotated[Runnable[dict[str, object], str], Depends(get_chat_chain)]


@router.post("/stream", response_class=EventSourceResponse)
async def chat_stream(
    request: Request, payload: ChatRequest, chain: ChatChain
) -> AsyncIterator[ServerSentEvent]:
    request_id = request.state.request_id
    try:
        async for text in stream_chat(payload.query, chain):
            yield ServerSentEvent(event="token", data={"text": text})
    except ApplicationError as exc:
        # HTTP headers have already been sent. Terminate with an SSE error.
        yield ServerSentEvent(
            event="error", data={"code": exc.code, "request_id": request_id}
        )
        return
    yield ServerSentEvent(event="done", data={"request_id": request_id})
