from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm.exceptions import (
    LLMConfigurationError,
)


@lru_cache(maxsize=1)
def get_model() -> BaseChatModel:
    return _build_model(get_settings().llm_model)


@lru_cache(maxsize=1)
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
    if not name.startswith("google_genai:"):
        raise LLMConfigurationError()

    if (
        settings.google_api_key is None
        or not settings.google_api_key.get_secret_value().strip()
    ):
        raise LLMConfigurationError()

    return init_chat_model(
        model=name,
        api_key=settings.google_api_key.get_secret_value(),
        timeout=settings.llm_provider_timeout_seconds,
        # Gemini counts the first attempt. LangChain owns the retry budget.
        max_retries=1,
    )
