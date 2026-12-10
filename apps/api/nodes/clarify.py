# nodes/clarify.py
"""
Clarification & Dynamic Human-in-the-Loop Nodes for ForgeUI.

Evaluates user prompt completeness and ambiguity across product concept,
visual styling, and key features. Conducts an intelligent multi-turn dialogue
using LangGraph `interrupt()` until the scope is sufficiently clear to build
a distinct, high-fidelity UI prototype without guessing.
"""

from langgraph.types import Command, interrupt
from langchain_core.messages import HumanMessage, SystemMessage
from models import gemini_primary, fast_model
from prompts import SCOPE_EVALUATION_PROMPT
from schemas import ForgeState, ScopeEvaluation

scope_evaluator = gemini_primary.with_structured_output(ScopeEvaluation).with_fallbacks([
    fast_model.with_structured_output(ScopeEvaluation)
])

MAX_CLARIFICATION_ROUNDS = 1


def clarify_node(state: ForgeState) -> Command:
    """
    Evaluates requirements clarity dynamically.
    If scope is ambiguous and under MAX_CLARIFICATION_ROUNDS:
        Routes to 'clarify_input' with clarification_data to suspend for human answer.
    If scope is clear or max rounds reached:
        Enriches user request with answered clarifications and routes to 'router'.
    """
    user_request = state.get("user_request") or state.get("sanitized_request", "")
    existing_bp = state.get("blueprint")
    existing_code = state.get("react_code")
    existing_files = state.get("generated_files")

    # Direct Build mode: start building immediately without interrupting the user
    if state.get("mode") == "build":
        print("[clarify_node] Build mode active — handing off.")
        return _handoff_next(user_request, list(state.get("clarifications") or []), state=state)

    has_existing_app = bool(
        existing_code
        or existing_files
        or (existing_bp and isinstance(existing_bp, dict) and (existing_bp.get("product_summary") or existing_bp.get("pages") or existing_bp.get("mvp_pages")))
        or state.get("last_completed_stage") in ("planned", "assets_ready", "built", "verified")
    )

    # Never interrupt follow-up edits on an existing app or requests with visual/URL references
    attached_images = state.get("attached_images") or []
    has_ref_url = False
    try:
        from services.url_reference import extract_reference_urls
        has_ref_url = bool(extract_reference_urls(user_request))
    except Exception:
        has_ref_url = False
    if has_existing_app or attached_images or has_ref_url:
        print("[clarify_node] Existing app/stage or visual/URL reference attached — handing off.")
        return _handoff_next(user_request, list(state.get("clarifications") or []), state=state)

    clarifications = list(state.get("clarifications") or [])
    round_count = len(clarifications)

    # 1. Check if maximum rounds reached
    if round_count >= MAX_CLARIFICATION_ROUNDS:
        print(f"[clarify_node] Reached max clarification rounds ({MAX_CLARIFICATION_ROUNDS}). Handing off.")
        return _handoff_next(user_request, clarifications, state=state)

    # 2. Build evaluation context
    history_text = "\n".join([
        f"- Round {c.get('round', i+1)} ({c.get('category', 'general')}): "
        f"Question: \"{c.get('question')}\" -> User chose/wrote: \"{c.get('answer')}\""
        for i, c in enumerate(clarifications)
    ]) if clarifications else "None (initial request)"

    app_context = "None. This is a new app."
    if has_existing_app:
        bp_dict = existing_bp if isinstance(existing_bp, dict) else {}
        pages = ", ".join(bp_dict.get("pages") or []) or "unspecified"
        app_context = (
            f"Existing app: {bp_dict.get('app_name') or 'Application'}. "
            f"{bp_dict.get('product_summary') or ''}. "
            f"Theme: {bp_dict.get('palette_theme') or 'unspecified'}. "
            f"Screens: {pages}."
        )

    attached_images = state.get("attached_images") or []
    eval_input = (
        f"User request: {user_request}\n"
        f"App context: {app_context}\n"
        f"Attached images count: {len(attached_images)}\n"
        f"Clarifications answered so far:\n{history_text}"
    )

    try:
        if clarifications:
            print(f"[clarify_node] Dynamically re-evaluating scope with {len(clarifications)} answered clarification(s)...")
        else:
            print(f"[clarify_node] Evaluating initial scope clarity...")

        if attached_images:
            content_parts = [{"type": "text", "text": eval_input}]
            for img in attached_images:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                    },
                })
            evaluation: ScopeEvaluation = scope_evaluator.invoke([
                SystemMessage(content=SCOPE_EVALUATION_PROMPT),
                HumanMessage(content=content_parts),
            ])
        else:
            evaluation: ScopeEvaluation = scope_evaluator.invoke([
                {"role": "system", "content": SCOPE_EVALUATION_PROMPT},
                {"role": "user", "content": eval_input},
            ])
    except Exception as eval_err:
        print(f"[clarify_node] Warning: Scope evaluation failed ({eval_err}), handing off.")
        return _handoff_next(user_request, clarifications, state=state)

    # If scope is now clear or no question was returned, proceed to builder
    if evaluation.is_scope_clear or not evaluation.clarification_round:
        print(f"[clarify_node] Scope is clear. Handing off.")
        return _handoff_next(user_request, clarifications, state=state)

    # Quick pre-build design card (1 round max): hand off to clarify_input
    c_round = evaluation.clarification_round
    c_round.round = round_count + 1
    c_round.total_estimated_rounds = MAX_CLARIFICATION_ROUNDS
    interrupt_payload = c_round.model_dump()

    print(f"[clarify_node] Scope needs clarification (Round {c_round.round}). Handing off to clarify_input: {c_round.question}")
    return Command(
        goto="clarify_input",
        update={
            "clarification_data": interrupt_payload,
            "status": "clarifying",
        }
    )


def clarify_input_node(state: ForgeState) -> Command:
    """
    Dedicated Human-in-the-Loop interruption node.
    Performs NO LLM calls: calls interrupt(payload) immediately to suspend execution.
    Upon resume, receives user response, appends it to clarifications, and routes
    back to clarify_node for dynamic re-evaluation.
    """
    user_request = state.get("user_request") or state.get("sanitized_request", "")
    clarification_data = state.get("clarification_data") or {}
    clarifications = list(state.get("clarifications") or [])

    print(f"[clarify_input_node] Suspending graph for human clarification: {clarification_data.get('question')}")
    user_response = interrupt(clarification_data)
    print(f"[clarify_input_node] Resumed from interrupt with user response: {user_response}")

    # Process user response
    is_skip = False
    if isinstance(user_response, dict):
        if user_response.get("action") == "skip":
            is_skip = True
        ans_text = user_response.get("answer") or user_response.get("prompt") or ""
    else:
        ans_text = str(user_response)

    if is_skip:
        suggestions = clarification_data.get("suggestions") or []
        top_opt = suggestions[0] if suggestions and isinstance(suggestions[0], dict) else None
        if top_opt:
            top_title = top_opt.get("title") or ""
            top_desc = top_opt.get("description") or ""
            top_answer = f"{top_title}: {top_desc}".strip(": ")
            if top_answer:
                clarifications.append({
                    "round": clarification_data.get("round", len(clarifications) + 1),
                    "category": clarification_data.get("category", "style"),
                    "question": clarification_data.get("question", ""),
                    "answer": top_answer,
                })
                print(f"[clarify_input_node] User skipped — automatically applying #1 recommended design direction: {top_title}")
        else:
            print("[clarify_input_node] User skipped clarification questions. Handing off.")
        return _handoff_next(user_request, clarifications, state=state)

    clarifications.append({
        "round": clarification_data.get("round", len(clarifications) + 1),
        "category": clarification_data.get("category", "general"),
        "question": clarification_data.get("question", ""),
        "answer": ans_text,
    })

    # Route back to clarify_node for dynamic re-evaluation with updated answers!
    return Command(
        goto="clarify",
        update={
            "clarifications": clarifications,
            "clarification_data": None,
            "status": "clarifying",
        }
    )


def _handoff_next(
    user_request: str,
    clarifications: list[dict],
    has_existing_files: bool = False,
    state: ForgeState | None = None,
) -> Command:
    import os
    if clarifications:
        clarifications_summary = "; ".join([
            f"{c.get('category', 'spec')}: {c.get('answer')}"
            for c in clarifications
        ])
        enriched_request = f"{user_request}. Clarifications: {clarifications_summary}"
    else:
        enriched_request = user_request

    st = state or {}
    existing_files = st.get("generated_files") or {}
    existing_bp = st.get("blueprint") if isinstance(st.get("blueprint"), dict) else {}
    has_files = bool(existing_files) or has_existing_files
    has_bp = bool(existing_bp and (existing_bp.get("app_name") or existing_bp.get("product_summary") or existing_bp.get("mvp_pages")))
    has_logo = bool(existing_bp.get("logo_url") or st.get("logo_url"))
    last_stage = (st.get("last_completed_stage") or "").strip().lower()
    failed_node = (st.get("failed_node") or "").strip().lower()

    use_unified_agent = (os.getenv("FORGE_AGENT_MODE", "true") or "true").strip().lower() not in ("0", "false", "no", "off")
    resolved_scope = "scaffold"
    if use_unified_agent:
        # Durable stage-cursor routing (resumes from exact failed stage instead of wiping completed artifacts):
        if has_files:
            if failed_node == "render_ui" and last_stage == "built":
                next_node = "render_ui"
                resolved_scope = "patch"
            else:
                next_node = "builder_agent"
                resolved_scope = "patch"
        elif (failed_node == "builder_agent" or last_stage == "assets_ready") and has_bp:
            # Blueprint + logo/assets already completed; resume directly at builder_agent without overwriting blueprint!
            next_node = "builder_agent"
            resolved_scope = "scaffold"
        elif (failed_node == "generate_logo" or last_stage == "planned") and has_bp:
            next_node = "generate_logo"
            resolved_scope = "scaffold"
        elif has_bp and has_logo:
            next_node = "builder_agent"
            resolved_scope = "scaffold"
        elif has_bp:
            next_node = "generate_logo"
            resolved_scope = "scaffold"
        else:
            next_node = "planner"
            resolved_scope = "scaffold"
    else:
        next_node = "router"

    print(
        f"[clarify_node] Handing off to {next_node} "
        f"(agent_mode={use_unified_agent}, scope={resolved_scope}, last_stage={last_stage or 'none'}, "
        f"failed_node={failed_node or 'none'}, has_files={has_files}, has_bp={has_bp}): {enriched_request[:120]}..."
    )
    update_payload = {
        "sanitized_request": enriched_request,
        "clarifications": clarifications,
        "clarification_data": None,
        "failed_node": None,
        "status": "planning",
    }
    if use_unified_agent:
        update_payload["scope"] = resolved_scope
    return Command(
        goto=next_node,
        update=update_payload,
    )
