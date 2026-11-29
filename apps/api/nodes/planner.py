# nodes/planner.py
"""
Greenfield Architecture Planner & Task Dispatcher for ForgeUI.

Sole responsibility:
Decomposes fresh projects (or total rebuilds) into parallel specialist tasks
(Product, Design, Research) and fans them out to worker nodes via dispatch_task.
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send
from models import reasoning_model
from prompts import PLANNER_PROMPT
from schemas import ForgeState, Plan

# Planner only decomposes specialist tasks; use free Gemini Flash Lite first (OpenRouter failover on 503/429)
planner_model = reasoning_model.with_structured_output(Plan)
multimodal_planner_model = reasoning_model.with_structured_output(Plan)


def planner_node(state: ForgeState) -> dict:
    """
    Formulates specialist research and design tasks for greenfield projects.
    """
    req = state.get("sanitized_request", "") or state.get("user_request", "")
    attached_images = state.get("attached_images") or []
    print(f"[planner_node] Generating execution plan for new project: {req[:60]}...")

    if attached_images:
        content_parts = [{
            "type": "text",
            "text": (
                f"{req}\n\n"
                f"Attached Reference Image(s): {len(attached_images)}. Inspect the attached image(s) and embed "
                f"the extracted domain details, copy/steps, and visual observations directly inside each specialist task's "
                f"description so downstream workers have complete context without re-processing the raw images."
            ),
        }]
        for img in attached_images:
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"}
            })
        plan: Plan = multimodal_planner_model.invoke([
            SystemMessage(content=PLANNER_PROMPT),
            HumanMessage(content=content_parts),
        ])
    else:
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


def dispatch_task(state: ForgeState) -> list[Send] | str:
    """
    Conditional edge dispatcher: maps planned tasks into parallel worker nodes,
    or routes directly to `synthesize` when the planner LLM decides specialist workers aren't needed.
    """
    tasks = state.get("plan", [])
    if not tasks:
        return "synthesize"

    attached_files = state.get("attached_files") or []

    return [
        Send(
            "worker",
            {
                "user_request": state.get("sanitized_request", state.get("user_request", "")),
                "task": task,
                "project_id": state.get("project_id", ""),
                "attached_files": attached_files,
            },
        )
        for task in tasks
    ]
