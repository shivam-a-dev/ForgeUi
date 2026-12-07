# nodes/render.py
"""
Render UI Node for ForgeUI.

Uses headless Playwright or Chromium to render React components, capture screenshots,
and extract DOM metrics/console logs for visual critique.

When QA context is available (user_request, blueprint, repair_instructions),
the renderer uses an LLM-driven QA agent for context-aware interactive testing
instead of a static Playwright script.
"""

import json
from langgraph.runtime import Runtime
from renderer import render_react_to_screenshot
from schemas import ForgeState, ProjectContext


def render_ui_node(state: ForgeState, runtime: Runtime[ProjectContext] = None) -> dict:
    react_code = state.get("react_code", "")
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) or state.get("project_id") or "default-project"
    generated_files = state.get("generated_files")
    generated_dependencies = state.get("generated_dependencies")

    # Extract QA context for the LLM-driven QA agent
    user_request = state.get("user_request", "")
    blueprint = state.get("blueprint") or {}
    critique = state.get("critique") or {}
    repair_instructions = ""
    if isinstance(critique, dict):
        repair_instructions = critique.get("repair_instructions", "")

    repair_attempts = state.get("repair_attempts", 0)
    mode = state.get("mode")
    is_revision = (
        (repair_attempts > 0)
        or bool(repair_instructions)
        or (mode == "iterate")
        or bool(state.get("previous_critique"))
        or bool(state.get("delta_plan"))
        or (state.get("scope") in ["patch", "evolve"])
    )

    verification_contract = state.get("verification_contract")
    affected_files = state.get("affected_files") or []
    change_req = state.get("change_request") or {}
    is_broad_follow_up = bool(
        state.get("scope") == "evolve"
        or state.get("delta_plan")
        or change_req.get("affects_theme")
        or change_req.get("architectural_change")
        or len(affected_files) > 2
    )
    scope_to_change = bool(
        (state.get("scope") == "patch" or mode == "iterate")
        and not is_broad_follow_up
    )
    qa_request = user_request
    if scope_to_change:
        changed = affected_files
        changed_text = ", ".join(changed) if changed else "the screen named in the request"
        qa_request = (
            f"{user_request}\n\n"
            "FOLLOW_UP_SCOPE: Open only the screen this change affects, screenshot that screen, and stop. "
            f"Changed files: {changed_text}. Do not open other pages."
        )

    try:
        render_result = render_react_to_screenshot(
            react_code,
            project_id,
            generated_files=generated_files,
            generated_dependencies=generated_dependencies,
            user_request=qa_request,
            blueprint=blueprint,
            repair_instructions=repair_instructions,
            is_revision=is_revision,
            verification_contract=verification_contract,
            motion_ir=state.get("motion_ir"),
        )
        evidence = render_result.get("visual_evidence") or {}
        active_render_error = evidence.get("render_error")
        return {
            "screenshot_path": render_result["local_path"],
            "screenshot_url": render_result["signed_url"],
            "visual_evidence": evidence,
            "render_error": active_render_error,
            "status": "rendering"
        }
    except Exception as e:
        print(f"Renderer failed: {e}")
        err_str = str(e)
        if "React component error:" in err_str:
            err_str = err_str.replace("React component error:", "").strip()
        return {
            "screenshot_path": None,
            "screenshot_url": None,
            "visual_evidence": None,
            "render_error": err_str,
            "status": "rendering"
        }

