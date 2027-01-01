"""Keep request context active through the last ASGI response write."""

import asyncio
from uuid import uuid4

from anyio import BrokenResourceError
from starlette.datastructures import MutableHeaders
from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability import metrics
from supportpilot_ai.infrastructure.observability.tracing import request_id
from supportpilot_ai.modules.chat.admission import StreamExpired


class RequestTransport:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        identifier = str(uuid4())
        scope.setdefault("state", {})["request_id"] = identifier
        token = request_id.set(identifier)
        streaming = False
        disconnected = False
        started = asyncio.get_running_loop().time()
        sent_text = False
        outcome = "interrupted"

        async def read() -> Message:
            nonlocal disconnected
            message = await receive()
            if message["type"] == "http.disconnect":
                disconnected = True
            return message

        async def write(message: Message) -> None:
            nonlocal streaming, disconnected, sent_text, outcome
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = identifier
                streaming = headers.get("content-type", "").startswith(
                    "text/event-stream"
                )
                if streaming:
                    metrics.active.inc()
            if not streaming:
                await send(message)
                return
            before = asyncio.get_running_loop().time()
            try:
                async with asyncio.timeout(get_settings().stream_send_seconds):
                    await send(message)
            except OSError as exc:
                outcome = (
                    "send_timeout" if isinstance(exc, TimeoutError) else "disconnect"
                )
                disconnected = True
                # TimeoutError is an OSError. A blocked socket cannot carry an
                # additional error event. Unwind the request and its producer.
                raise ClientDisconnect() from exc
            finally:
                metrics.send_time.observe(asyncio.get_running_loop().time() - before)
            body = message.get("body", b"")
            if body.startswith(b"event: token"):
                metrics.chunks.inc()
                if not sent_text:
                    metrics.first_text.observe(
                        asyncio.get_running_loop().time() - started
                    )
                    sent_text = True
            elif body.startswith(b"event: done"):
                outcome = "completed"
            elif body.startswith(b"event: error"):
                outcome = "error"
                if sent_text:
                    metrics.partial_failures.inc()

        try:
            await self.app(scope, read, write)
        except* BrokenResourceError:
            # FastAPI may close its keepalive channel while a send is pending.
            if not (streaming and disconnected):
                raise
        except* (ClientDisconnect, StreamExpired):
            if not streaming:
                raise
        finally:
            request_id.reset(token)
            if streaming:
                if disconnected and outcome == "interrupted":
                    outcome = "disconnect"
                metrics.active.dec()
                metrics.duration.observe(asyncio.get_running_loop().time() - started)
                metrics.outcomes.labels(outcome).inc()
