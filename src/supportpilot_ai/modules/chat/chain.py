from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.chat.prompts import chat_prompt


def build_chat_chain(model: BaseChatModel) -> Runnable[dict[str, object], str]:
    return chat_prompt | model | StrOutputParser()
