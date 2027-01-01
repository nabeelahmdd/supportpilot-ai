import logging
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langsmith import Client, tracing_context

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.resources import WorkerResource

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


@WorkerResource
def _client() -> Client:
    settings = get_settings()
    key = settings.langsmith_api_key
    if not key or not key.get_secret_value().strip():
        raise ValueError("LANGSMITH_API_KEY is required when tracing is enabled")
    return Client(api_key=key.get_secret_value(), hide_inputs=True, hide_outputs=True)


@contextmanager
def trace_run(name: str) -> Iterator[RunnableConfig]:
    settings = get_settings()
    config: RunnableConfig = {
        "run_name": name,
        "metadata": {
            "request_id": request_id.get() or str(uuid4()),
            "tenant_id": settings.tenant_id,
            "environment": settings.app_env,
        },
    }
    stack = ExitStack()
    try:
        try:
            stack.enter_context(
                tracing_context(
                    enabled=settings.langsmith_tracing,
                    project_name=settings.langsmith_project,
                    client=_client() if settings.langsmith_tracing else None,
                )
            )
        except Exception:
            if settings.langsmith_required:
                raise
            logger.warning("Optional tracing unavailable")
            # Explicitly override automatic tracing from the process environment.
            stack.enter_context(tracing_context(enabled=False))
        yield config
    finally:
        try:
            stack.close()
        except Exception:
            logger.warning("Trace cleanup failed")


logger = logging.getLogger(__name__)


def prepare_tracing() -> None:
    settings = get_settings()
    if settings.langsmith_required:
        if not settings.langsmith_tracing:
            raise ValueError("Required tracing must be enabled")
        _client()


def close_tracing() -> None:
    if (client := _client.detach()) is not None:
        try:
            client.close()
        except Exception:
            logger.warning("Trace client shutdown failed")
