from langchain_core.prompts import ChatPromptTemplate

chat_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are SupportPilot, a support demo. Give concise general help. "
            "You have no access to orders, policies or accounts. Never invent their "
            "details or claim to have performed an action.",
        ),
        ("human", "{query}"),
    ]
)
