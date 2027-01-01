from typing import Annotated, cast

from fastapi import Depends, Request
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.ticket_classification import TicketClassification
from supportpilot_ai.runtime import Runtime


async def get_runtime(request: Request) -> Runtime:
    return cast(Runtime, request.app.state.runtime)


RuntimeDependency = Annotated[Runtime, Depends(get_runtime)]


async def get_classification_chain(
    runtime: RuntimeDependency,
) -> Runnable[dict[str, object], TicketClassification]:
    return runtime.require_ai().classification


async def get_chat_chain(
    runtime: RuntimeDependency,
) -> Runnable[dict[str, object], str]:
    return runtime.require_ai().chat


async def get_chat_fallback(
    runtime: RuntimeDependency,
) -> Runnable[dict[str, object], str] | None:
    return runtime.ai.fallback if runtime.ai else None
