from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from supportpilot_ai.core.config import get_settings


@lru_cache(maxsize=1)
def get_model() -> BaseChatModel:
    settings = get_settings()

    if (
        settings.google_api_key is None
        or not settings.google_api_key.get_secret_value().strip()
    ):
        raise ValueError("Google API key is not configured")

    return init_chat_model(
        model=settings.llm_model,
        api_key=settings.google_api_key.get_secret_value(),
    )
