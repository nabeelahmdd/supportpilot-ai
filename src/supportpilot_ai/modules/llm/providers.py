"""Resolve deployment-owned credentials and SDK retry settings."""

from typing import TypedDict

from supportpilot_ai.core.config import Settings
from supportpilot_ai.modules.llm.exceptions import LLMConfigurationError


class ProviderOptions(TypedDict):
    api_key: str
    max_retries: int


def provider_options(name: str, settings: Settings) -> ProviderOptions:
    provider, _, model = name.partition(":")
    if not model or any(char.isspace() for char in name):
        raise LLMConfigurationError()

    # Google counts attempts, OpenAI counts retries after the initial call.
    # Both configurations leave all retries to the LangChain runnable.
    providers = {
        "google_genai": (settings.google_api_key, 1),
        "openai": (settings.openai_api_key, 0),
    }
    if provider not in providers:
        raise LLMConfigurationError()
    secret, retries = providers[provider]
    if secret is None or not secret.get_secret_value().strip():
        raise LLMConfigurationError()
    return {"api_key": secret.get_secret_value().strip(), "max_retries": retries}
