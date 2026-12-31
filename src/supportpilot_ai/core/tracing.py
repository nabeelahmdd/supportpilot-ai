from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langsmith import Client, tracing_context

from supportpilot_ai.core.config import get_settings

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


@lru_cache(maxsize=1)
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
    with tracing_context(
        enabled=settings.langsmith_tracing,
        project_name=settings.langsmith_project,
        client=_client() if settings.langsmith_tracing else None,
    ):
        yield config
