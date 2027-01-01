from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.resources import WorkerResource
from supportpilot_ai.modules.llm.exceptions import (
    LLMConfigurationError,
)
from supportpilot_ai.modules.llm.providers import provider_options


@WorkerResource
def get_model() -> BaseChatModel:
    return _build_model(get_settings().llm_model)


@WorkerResource
def get_fallback_model() -> BaseChatModel | None:
    settings = get_settings()
    name = (settings.llm_fallback_model or "").strip()
    if not name:
        return None
    if name == settings.llm_model:
        raise LLMConfigurationError()
    return _build_model(name)


def _build_model(name: str) -> BaseChatModel:
    settings = get_settings()
    return init_chat_model(
        model=name,
        timeout=settings.llm_provider_timeout_seconds,
        max_tokens=settings.llm_max_output_tokens,
        **provider_options(name, settings),
    )
