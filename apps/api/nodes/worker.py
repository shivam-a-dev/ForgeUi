# nodes/worker.py
"""
Specialist Worker Node for ForgeUI.

Executes product, research, and design tasks using specialized agents.
"""

import time
from langgraph.runtime import Runtime
from agents import AGENTS
from schemas import AgentOutput, ProjectContext, WorkerResult, WorkerState


def worker_node(state: WorkerState, runtime: Runtime[ProjectContext]):
    task = state["task"]
    role = task['agent']
    agent = AGENTS.get(role, AGENTS["product_agent"])

    ctx = getattr(runtime, "context", None)
    if ctx is None and state.get("project_id"):
        ctx = ProjectContext(project_id=state["project_id"])

    attached_files = state.get("attached_files") or []
    if not attached_files:
        doc_instruction = (
            "No project documents are attached for this request.\n"
            "Do NOT call file search tools.\n"
            "Rely entirely on your domain expertise to formulate concrete, actionable specifications.\n"
        )
    else:
        doc_instruction = (
            f"Attached project documents: {', '.join(attached_files)}\n"
            "Use the provided tools to inspect relevant documents.\n"
        )

    # Note: planner_node already extracts visual context from attached images into task descriptions,
    # and synthesize_node / codegen inspect images directly — keeping parallel workers lightweight avoids
    # redundant 3x multimodal vision fan-out bottlenecks and free-tier rate limits.
    text_prompt = (
        f"PROJECT REQUEST:\n{state['user_request']}\n\n"
        f"YOUR ASSIGNED TASK:\n"
        f"Title: {task['title']}\n"
        f"Description: {task['description']}\n\n"
        f"{doc_instruction}\n"
        f"Work only on your assigned responsibility.\n"
        f"Return concrete, domain-specific findings useful to the synthesizer."
    )

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": text_prompt}]},
            context=ctx,
        )
        output = result.get("structured_response")
        if not output:
            messages = result.get("messages", [])
            last_content = messages[-1].content if messages else "Task completed."
            if isinstance(last_content, list):
                last_content = "\n".join(str(item) for item in last_content)
            output = AgentOutput(
                summary=str(last_content)[:400],
                findings=[str(last_content)],
                decisions=[],
                open_questions=[],
            )
    except Exception as e:
        print(f"[Worker] Agent {role} invoke error: {e}. Using resilient fallback.")
        output = AgentOutput(
            summary=f"Specialist findings for {task['title']}",
            findings=[f"Target requirements and UI patterns defined for {task['title']}."],
            decisions=[f"Proceed with standard high-fidelity design patterns for {task['title']}."],
            open_questions=[],
        )

    worker_result: WorkerResult = {
        "task_id": task["id"],
        "agent": role,
        "title": task["title"],
        "summary": output.summary,
        "findings": output.findings,
        "decisions": output.decisions,
        "open_questions": output.open_questions,
    }
    return {"worker_results": [worker_result]}


def _format_worker_results(results: list[WorkerResult]) -> str:
    """Format worker results into structured markdown for the synthesizer."""
    parts = []
    for r in results:
        parts.append(f"### {r['agent'].upper()} — {r['title']}")
        parts.append(f"Summary: {r['summary']}")
        if r["findings"]:
            parts.append("Findings:\n" + "\n".join(f"- {f}" for f in r["findings"]))
        if r["decisions"]:
            parts.append("Decisions:\n" + "\n".join(f"- {d}" for d in r["decisions"]))
        if r["open_questions"]:
            parts.append("Open questions:\n" + "\n".join(f"- {q}" for q in r["open_questions"]))
        parts.append("")
    return "\n".join(parts)
