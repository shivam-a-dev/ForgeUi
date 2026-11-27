# agents.py
from langchain.agents import create_agent
from langchain_core.prompts import ChatPromptTemplate
from models import worker_model # <-- Import from models.py
from schemas import AgentOutput, ProjectContext
from tools import DOCUMENT_TOOLS
from prompts import PRODUCT_PROMPT, RESEARCH_PROMPT, DESIGN_PROMPT

def _make_agent(name: str, system_prompt: str):
    return create_agent(
        model=worker_model,
        tools=DOCUMENT_TOOLS,
        system_prompt=system_prompt,
        response_format=AgentOutput,
        context_schema=ProjectContext,
        name=name,
    )

agents_list = [
    ["product_agent", PRODUCT_PROMPT],
    ["research_agent", RESEARCH_PROMPT],
    ["design_agent", DESIGN_PROMPT],
]

AGENTS = {
    name: _make_agent(name, sys_prompt) for name, sys_prompt in agents_list
}