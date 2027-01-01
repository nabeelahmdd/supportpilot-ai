"""Register each model immediately so partial startup releases owned clients."""

from contextlib import AsyncExitStack

from langchain_core.language_models import BaseChatModel

from supportpilot_ai.ai.llm.factory import build_fallback_model, build_primary_model


def _register_model(stack: AsyncExitStack, model: BaseChatModel) -> None:
    # LangChain shares the synchronous OpenAI transport across instances.
    root = getattr(model, "root_async_client", None)
    if root is not None:
        stack.push_async_callback(root.close)
    elif (client := getattr(model, "client", None)) is not None and hasattr(
        client, "aio"
    ):
        stack.callback(client.close)
        stack.push_async_callback(client.aio.aclose)


def build_models(stack: AsyncExitStack) -> tuple[BaseChatModel, BaseChatModel | None]:
    primary = build_primary_model()
    _register_model(stack, primary)
    fallback = build_fallback_model()
    if fallback is not None:
        _register_model(stack, fallback)
    return primary, fallback
