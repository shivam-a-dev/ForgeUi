from langchain.agents import create_agent
from langchain_groq import ChatGroq

from config import get_settings
from schemas import ProjectContext
from tools import DOCUMENT_TOOLS


settings = get_settings()


model = ChatGroq(
    model="openai/gpt-oss-120b",
    api_key=settings.groq_api_key.get_secret_value(),
    temperature=0,
)


agent = create_agent(
    model=model,
    tools=DOCUMENT_TOOLS,
    context_schema=ProjectContext,
    system_prompt="""
You are testing project document tools.

List the available project documents.

If a PDF exists, open it and briefly tell me what
the document contains.
""",
)


result = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content":
                    "What documents are available in this project?",
            }
        ]
    },
    context=ProjectContext(
        project_id="test-project"
    ),
)


print(
    result["messages"][-1].content
)


