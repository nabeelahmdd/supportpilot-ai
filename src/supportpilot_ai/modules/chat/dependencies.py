from langchain_core.runnables import Runnable

from supportpilot_ai.core.resources import WorkerResource
from supportpilot_ai.modules.chat.chain import build_chat_chain
from supportpilot_ai.modules.llm import get_fallback_model, get_model


@WorkerResource
def get_chat_chain() -> Runnable[dict[str, object], str]:
    return build_chat_chain(get_model())


@WorkerResource
def get_chat_fallback() -> Runnable[dict[str, object], str] | None:
    model = get_fallback_model()
    if model is None:
        return None
    return build_chat_chain(model)
