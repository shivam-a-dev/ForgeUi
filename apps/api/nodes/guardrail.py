# nodes/guardrail.py
"""
Guardrail & Safety Node for ForgeUI.

Sole responsibility: validate user request safety, content moderation,
and web development domain relevance. If valid, routes directly to planner.
If invalid or harmful, routes to blocked.
"""

from langgraph.types import Command
from models import fast_model
from prompts import GUARDRAIL_PROMPT
from schemas import ForgeState, GuardrailDecision

guardrail_model = fast_model.with_structured_output(GuardrailDecision)


def guardrail_node(state: ForgeState) -> Command:
    """
    Evaluates user input safety and domain relevance.
    Routes to 'planner' if allowed, or 'blocked' if rejected.
    """
    user_request = state.get("user_request", "")
    existing_bp = state.get("blueprint")
    summary_text = (
        existing_bp.get("product_summary") if isinstance(existing_bp, dict) else None
    )

    guardrail_content = user_request
    if summary_text:
        guardrail_content = (
            f"Context: The user is refining or modifying an existing project ('{summary_text}').\n"
            f"User input: {user_request}"
        )

    decision: GuardrailDecision = guardrail_model.invoke([
        {"role": "system", "content": GUARDRAIL_PROMPT},
        {"role": "user", "content": guardrail_content},
    ])

    if not decision.allowed:
        print(f"[guardrail_node] Request blocked by safety guidelines: {decision.reason}")
        return Command(
            goto="blocked",
            update={
                "blocked_reason": decision.reason,
                "status": "blocked",
            }
        )

    print(f"[guardrail_node] Request approved. Routing to clarify.")
    return Command(
        goto="clarify",
        update={
            "sanitized_request": decision.sanitized_request,
            "status": "clarifying",
        }
    )


def blocked_node(state: ForgeState):
    reason = state.get("blocked_reason") or "This request could not be processed due to safety guidelines."
    return {"status": "blocked", "blocked_reason": reason}
