from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable

from supportpilot_ai.core.resources import WorkerResource
from supportpilot_ai.modules.chat.prompts import chat_prompt
from supportpilot_ai.modules.llm import get_fallback_model, get_model


@WorkerResource
def get_chat_chain() -> Runnable[dict[str, object], str]:
    return chat_prompt | get_model() | StrOutputParser()


@WorkerResource
def get_chat_fallback() -> Runnable[dict[str, object], str] | None:
    model = get_fallback_model()
    if model is None:
        return None
    return chat_prompt | model | StrOutputParser()
