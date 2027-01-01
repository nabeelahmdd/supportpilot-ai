from contextlib import AsyncExitStack

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.chat import get_chat_chain, get_chat_fallback
from supportpilot_ai.modules.llm import get_fallback_model, get_model
from supportpilot_ai.modules.ticket_classification import get_classification_chain


def prepare_ai() -> None:
    settings = get_settings()
    if settings.ai_required or settings.app_env.lower() in {"prod", "production"}:
        get_classification_chain()
        get_chat_chain()
        get_chat_fallback()


async def close_ai() -> None:
    get_chat_chain.cache_clear()
    get_chat_fallback.cache_clear()
    get_classification_chain.cache_clear()
    async with AsyncExitStack() as stack:
        for model in (get_model.detach(), get_fallback_model.detach()):
            if model is None:
                continue
            # OpenAI's synchronous transport is shared by LangChain.
            root = getattr(model, "root_async_client", None)
            if root is not None:
                stack.push_async_callback(root.close)
            elif (client := getattr(model, "client", None)) is not None and hasattr(
                client, "aio"
            ):
                stack.callback(client.close)
                stack.push_async_callback(client.aio.aclose)
