# nodes/summary.py
"""
Summary Node for ForgeUI.

Synthesizes generation outcome, presents user suggestions,
and cleans up temporary disk artifacts.
"""

import os
import shutil
from models import fast_model
from prompts import SUMMARY_PROMPT, DELTA_SUMMARY_PROMPT
from schemas import ForgeState, SummaryOutput

summary_model = fast_model.with_structured_output(SummaryOutput)


def summary_node(state: ForgeState) -> dict:
    user_request = state.get("user_request", "")
    bp = state.get("blueprint", {})
    bp_summary = bp.get("product_summary", "") if isinstance(bp, dict) else ""
    palette_theme = bp.get("palette_theme", "Crisp Modern Light") if isinstance(bp, dict) else "Crisp Modern Light"
    critique = state.get("critique", {})
    is_approved = critique.get("is_approved", False) if isinstance(critique, dict) else False
    issues = critique.get("issues", []) if isinstance(critique, dict) else []
    unresolved_issues = (
        critique.get("unresolved_issues")
        if isinstance(critique, dict) and critique.get("unresolved_issues") is not None
        else (issues if not is_approved else [])
    )
    render_error = state.get("render_error")
    has_empty_build = not bool(state.get("generated_files") or state.get("react_code"))
    has_render_error = bool(render_error) or has_empty_build or any(
        term in str(iss).lower() for iss in issues for term in ["rendering error", "syntaxerror", "unexpected token", "unterminated", "compilation error"]
    )

    is_dark = "dark" in palette_theme.lower() or any(w in user_request.lower() for w in ["dark", "night"])

    scope = state.get("scope", "new")
    mode = state.get("mode")
    affected_files = state.get("affected_files") or []
    delta_plan = state.get("delta_plan") or {}
    change_strategy = state.get("change_strategy") or {}
    repair_attempts = state.get("repair_attempts", 0)

    is_revision = (
        scope in ["patch", "evolve"]
        or bool(delta_plan)
        or mode == "iterate"
    )

    if has_render_error:
        if has_empty_build and not render_error:
            summary_dict = {
                "message": "The blueprint and brand assets were completed, but code generation did not finish saving source files. Click Retry or ask me to continue and I will resume directly from the build step.",
                "suggestions": ["Retry generation", "Continue building from blueprint"]
            }
        else:
            first_err = render_error or (issues[0] if issues else "React syntax error")
            summary_dict = {
                "message": f"I attempted to update the application, but encountered a syntax or rendering issue during compilation: {first_err[:200]}. You can ask me to fix it or retry.",
                "suggestions": ["Fix syntax error", "Retry generation", "Revert changes"]
            }
    else:
        try:
            if is_revision:
                delta_summary_parts = []
                if delta_plan:
                    if isinstance(delta_plan, dict):
                        if delta_plan.get("summary"):
                            delta_summary_parts.append(str(delta_plan["summary"]))
                        if delta_plan.get("changes"):
                            delta_summary_parts.extend([str(c) for c in delta_plan["changes"][:3]])
                    elif isinstance(delta_plan, list):
                        delta_summary_parts.extend([str(c) for c in delta_plan[:3]])
                if change_strategy and change_strategy.get("summary"):
                    delta_summary_parts.append(str(change_strategy["summary"]))
                if not delta_summary_parts:
                    delta_summary_parts.append(f"Updated {', '.join(affected_files) if affected_files else 'components'} based on: {user_request}")

                delta_summary_text = "\n".join(delta_summary_parts)
                issues_for_summary = (
                    ", ".join(str(x)[:200] for x in unresolved_issues[:3])
                    if (not is_approved and unresolved_issues)
                    else "None"
                )
                prompt = DELTA_SUMMARY_PROMPT.format(
                    user_request=user_request,
                    scope=scope,
                    affected_files=", ".join(affected_files) if affected_files else "src/App.tsx",
                    delta_summary=delta_summary_text,
                    palette_theme=palette_theme,
                    is_approved=is_approved,
                    issues=issues_for_summary,
                )
            else:
                issues_for_summary = (
                    ", ".join(str(x)[:200] for x in unresolved_issues[:3])
                    if (not is_approved and unresolved_issues)
                    else "None"
                )
                prompt = SUMMARY_PROMPT.format(
                    user_request=user_request,
                    blueprint_summary=bp_summary,
                    palette_theme=palette_theme,
                    is_approved=is_approved,
                    issues=issues_for_summary,
                )
            summary_res: SummaryOutput = summary_model.invoke(prompt)
            summary_dict = summary_res.model_dump()
        except Exception as e:
            print(f"Summary node fallback due to: {e}")
            fallback_suggestions = (
                ["Add search functionality", "Enhance navigation flow", "Add interactive filters", "Switch to light theme"]
                if is_dark
                else ["Add search functionality", "Enhance navigation flow", "Add interactive filters", "Switch to dark theme"]
            )
            if is_revision:
                if is_approved or not unresolved_issues:
                    summary_dict = {
                        "message": f"I've updated the interface to address: {user_request}. The changes have been verified in the live preview.",
                        "suggestions": ["Refine spacing", "Test responsiveness", "Add secondary action"]
                    }
                else:
                    first_unres = str(unresolved_issues[0])[:160]
                    summary_dict = {
                        "message": f"I applied an update for '{user_request}', but couldn't visually confirm it resolved cleanly yet ({first_unres}). Please inspect the preview or ask me to retry with a different approach.",
                        "suggestions": ["Retry the fix", "Adjust chart styling", "Inspect layout"]
                    }
            elif is_approved:
                summary_dict = {
                    "message": "I've generated the UI prototype based on your specifications and the Visual Critic approved it! You can test and inspect the layout in the preview on the right.",
                    "suggestions": fallback_suggestions
                }
            else:
                summary_dict = {
                    "message": "I've generated the prototype with your requested layout. Feel free to refine or click below to adjust any elements.",
                    "suggestions": ["Fix layout spacing", "Add search filter", "Add interactive tabs", "Refine color contrast"]
                }

    # Dynamic Suggestion Sanitizer: Eliminate Contradictory Suggestions
    if not has_render_error:
        raw_suggestions = summary_dict.get("suggestions") or []
        cleaned_suggestions = []
        user_req_lower = user_request.lower()
        is_recent_theme_request = any(w in user_req_lower for w in ["dark", "light", "theme", "toggle", "mode"])

        # Prepend 1 crisp, human-readable polish chip if Critic noted an optional/remaining visual refinement
        polish_suggestion = (critique.get("polish_suggestion") or "").strip() if isinstance(critique, dict) else ""
        if polish_suggestion:
            cleaned_suggestions.append(polish_suggestion)

        for s in raw_suggestions:
            s_lower = s.lower()
            # Never suggest switching to dark if app is already dark or user just asked for dark mode
            if is_dark and "dark" in s_lower:
                continue
            # Never suggest switching to light if app is already light or user just asked for light mode
            if (not is_dark) and "light" in s_lower and not any(w in user_req_lower for w in ["dark", "night"]):
                continue
            # If user just completed a theme prompt, avoid redundant theme toggling
            if is_recent_theme_request and ("theme" in s_lower or "mode" in s_lower):
                continue
            if any(s_lower == existing.lower() for existing in cleaned_suggestions):
                continue
            cleaned_suggestions.append(s)

        # Ensure at least 3 high-value suggestions
        domain_fallbacks = [
            "Add user authentication",
            "Enhance navigation flow",
            "Add search functionality",
            "Implement data export",
            "Create interactive filters"
        ]
        for df in domain_fallbacks:
            if len(cleaned_suggestions) >= 4:
                break
            if not any(df.lower() == existing.lower() for existing in cleaned_suggestions):
                cleaned_suggestions.append(df)

        summary_dict["suggestions"] = cleaned_suggestions[:4]

    # Note: Never delete a shared global 'output/' directory here (multi-user race condition).
    # Per-run temp directories are cleaned up automatically by their owning context managers.

    # Surface any unreadable reference URL warnings (e.g., login wall, CAPTCHA, timeout) clearly in the chat reply
    url_warnings = [str(w).strip() for w in (state.get("url_reference_warnings") or []) if str(w).strip()]
    if url_warnings:
        warning_prefix = "\n".join(f"⚠️ {w}" for w in url_warnings)
        existing_msg = str(summary_dict.get("message") or "").strip()
        summary_dict["message"] = f"{warning_prefix}\n\n{existing_msg}" if existing_msg else warning_prefix

    return {
        "summary": summary_dict,
        "status": "completed"
    }
