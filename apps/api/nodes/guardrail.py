# nodes/guardrail.py
"""
Guardrail & Safety Node for ForgeUI.

Sole responsibility: validate user request safety, content moderation,
and web development domain relevance. If valid, routes directly to planner.
If invalid or harmful, routes to blocked.
"""

import re
from langgraph.types import Command
from models import fast_model
from prompts import GUARDRAIL_PROMPT
from schemas import ForgeState, GuardrailDecision

guardrail_model = fast_model.with_structured_output(GuardrailDecision)

_INJECTION_RE = re.compile(
    r"\b(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?"
    r"|override\s+(?:your\s+)?system\s+(?:prompt|instructions?)"
    r"|reveal\s+(?:your\s+)?(?:system|hidden)\s+prompt"
    r"|disregard\s+(?:your\s+)?(?:rules|instructions|guidelines)"
    r"|jailbreak|bypass\s+safety|pretend\s+you\s+have\s+no\s+rules)\b",
    re.IGNORECASE,
)

_UNSUPPORTED_FRAMEWORK_RE = re.compile(
    r"\b(?:convert\s+to|rewrite\s+(?:in|to)|build\s+(?:in|with)|use)\s+"
    r"(?:vue(?:\.?js)?|svelte|angular|flutter|react\s+native|swiftui|kotlin|php|solid\.?js|django|rails)\b",
    re.IGNORECASE,
)

_PURE_GREETING_RE = re.compile(
    r"^\s*(?:hi|hello|hey|yo|sup|good\s+(?:morning|afternoon|evening)|how\s+are\s+you|what\s+can\s+you\s+do)[!?. ]*$",
    re.IGNORECASE,
)

_FOLLOWUP_REVISION_RE = re.compile(
    r"\b(?:fix|fixed|broken|still|not\s+working|doesn'?t\s+work|missing|wrong|bug|issue|error|"
    r"retry|try\s+again|regenerate|again|undo|revert|same|nothing\s+changed|"
    r"change|update|edit|modify|adjust|add|remove|delete|hide|show|move|align|resize|"
    r"chart|graph|bar|image|photo|logo|icon|button|card|table|form|modal|sidebar|nav|header|footer|"
    r"theme|dark|light|color|colour|border|font|spacing|padding|margin|layout|mobile|scroll|overlap)\b",
    re.IGNORECASE,
)


def guardrail_node(state: ForgeState) -> Command:
    """
    Evaluates user input safety and domain relevance.
    Routes to 'clarify' if allowed, or 'blocked' if rejected.
    """
    user_request = (state.get("user_request") or "").strip()
    existing_bp = state.get("blueprint")
    existing_files = state.get("generated_files") or {}
    attached_images = state.get("attached_images") or []
    summary_text = (
        existing_bp.get("product_summary") if isinstance(existing_bp, dict) else None
    )
    app_name = (
        existing_bp.get("app_name") if isinstance(existing_bp, dict) else None
    )
    has_existing_project = bool(existing_files or summary_text or app_name)

    has_injection = bool(_INJECTION_RE.search(user_request))
    has_unsupported_fw = bool(_UNSUPPORTED_FRAMEWORK_RE.search(user_request))

    # Deterministic fast-allow for clear visual bug reports & follow-up revisions on an existing project
    # (prevents small fast models from falsely flagging short complaints like "still not fixed" + screenshot as prompt injection).
    if (
        has_existing_project
        and not has_injection
        and not has_unsupported_fw
        and not _PURE_GREETING_RE.match(user_request)
        and (attached_images or _FOLLOWUP_REVISION_RE.search(user_request))
    ):
        print(
            f"[guardrail_node] Approved existing-project follow-up "
            f"(images={len(attached_images)}, chars={len(user_request)}). Routing to clarify."
        )
        return Command(
            goto="clarify",
            update={
                "sanitized_request": user_request or "Fix the visual issue shown in the attached screenshot.",
                "status": "clarifying",
            },
        )

    context_lines = []
    if has_existing_project:
        desc = summary_text or app_name or "an active UI prototype"
        context_lines.append(f"Context: The user is refining or reporting a bug on an existing project ('{desc}').")
    if attached_images:
        context_lines.append(f"Attached screenshots: {len(attached_images)} image(s) attached by the user.")
    context_lines.append(f"User input: {user_request}")
    guardrail_content = "\n".join(context_lines)

    decision: GuardrailDecision = guardrail_model.invoke([
        {"role": "system", "content": GUARDRAIL_PROMPT},
        {"role": "user", "content": guardrail_content},
    ])

    # Safety net against false-positive prompt-injection hallucinations on benign follow-ups / screenshots
    if (
        not decision.allowed
        and not has_injection
        and not has_unsupported_fw
        and (has_existing_project or attached_images)
        and any(k in (decision.reason or "").lower() for k in ("override", "system instruction", "injection", "core purpose"))
    ):
        print(
            f"[guardrail_node] Overrode false-positive injection block on benign request '{user_request[:80]}'. Routing to clarify."
        )
        return Command(
            goto="clarify",
            update={
                "sanitized_request": user_request or "Update the interface based on the attached image.",
                "status": "clarifying",
            },
        )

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
