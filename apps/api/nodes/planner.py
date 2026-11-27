# nodes/planner.py
"""
Greenfield Architecture Planner & Task Dispatcher for ForgeUI.

Sole responsibility:
Decomposes fresh projects (or total rebuilds) into parallel specialist tasks
(Product, Design, Research) and fans them out to worker nodes via dispatch_task.
"""

from langgraph.types import Send
from models import reasoning_model
from prompts import PLANNER_PROMPT
from schemas import ForgeState, Plan

planner_model = reasoning_model.with_structured_output(Plan)


def planner_node(state: ForgeState) -> dict:
    """
    Formulates specialist research and design tasks for greenfield projects.
    """
    req = state.get("sanitized_request", "") or state.get("user_request", "")
    print(f"[planner_node] Generating execution plan for new project: {req[:60]}...")
    plan: Plan = planner_model.invoke([
        {"role": "system", "content": PLANNER_PROMPT},
        {"role": "user",   "content": req},
    ])

    # Cap to at most 3 tasks to keep execution focused and respect rate limits
    tasks = plan.tasks[:3] if len(plan.tasks) > 3 else plan.tasks
    print(f"[planner_node] Generated {len(tasks)} specialist tasks: {[t.title for t in tasks]} (should_create_logo={plan.should_create_logo})")

    return {
        "scope": "scaffold",
        "plan": [task.model_dump() for task in tasks],
        "should_create_logo": plan.should_create_logo,
        "status": "working",
    }


def dispatch_task(state: ForgeState) -> list[Send]:
    """
    Conditional edge dispatcher: maps planned tasks into parallel worker nodes.
    Only dispatches when tasks are present in state['plan'].
    """
    tasks = state.get("plan", [])
    if not tasks:
        return []

    return [
        Send(
            "worker",
            {
                "user_request": state.get("sanitized_request", state.get("user_request", "")),
                "task": task,
                "project_id": state.get("project_id", ""),
            },
        )
        for task in tasks
    ]
