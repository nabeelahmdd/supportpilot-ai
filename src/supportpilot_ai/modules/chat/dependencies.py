from functools import lru_cache

from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.chat.prompts import chat_prompt
from supportpilot_ai.modules.llm import get_model


@lru_cache(maxsize=1)
def get_chat_chain() -> Runnable[dict[str, object], str]:
    return chat_prompt | get_model() | StrOutputParser()
