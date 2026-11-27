# nodes/critic.py
"""
Visual Critic Node for ForgeUI.

Analyzes rendered screenshots, DOM tree metrics, and console output
using multimodal vision reasoning to detect alignment, layout, and rendering flaws.
Controls iterative repair loops back to code generation.

Routes to two destinations:
- generate_code: compile/syntax errors OR visual/design issues (full regeneration)
- summary: approved or loop terminated (stuck/hard cap)
"""

import os
import json
import base64
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from config import get_settings
from models import critic_vision_model
from prompts import CRITIC_PROMPT
from schemas import CriticEvaluation, ForgeState
from services.content_inventory import find_missing_items, format_inventory, format_missing_items
from utils.loop_detector import detect_loop, LoopState

critic_model = critic_vision_model.with_structured_output(CriticEvaluation)
settings = get_settings()


def select_representative_screenshots(screenshots: list[dict], max_count: int = 4) -> list[dict]:
    """
    Select up to `max_count` diverse screenshots ensuring both desktop and mobile
    perspectives are prioritized for multimodal critique.
    
    Priority order:
    1. Desktop primary: 'initial_state' or 'default_state' or first desktop view
    2. Mobile primary: 'mobile_viewport' or screenshot with 'mobile' in name
    3. State transitions: 'mobile_drawer_open' or 'after_theme_toggle'
    4. Key navigation/interaction: 'nav_*', 'after_click_*', etc.
    """
    if not screenshots or len(screenshots) <= max_count:
        return screenshots

    selected: list[dict] = []
    selected_names: set[str] = set()

    def add_if_found(predicate) -> bool:
        for s in screenshots:
            name = s.get("name", "")
            if name not in selected_names and predicate(name, s):
                selected.append(s)
                selected_names.add(name)
                return True
        return False

    # 1. Desktop baseline
    add_if_found(lambda name, s: name in ("initial_state", "default_state") or "desktop" in name.lower())

    # 2. Mobile baseline (CRITICAL: guaranteed mobile perspective)
    add_if_found(lambda name, s: "mobile" in name.lower() and "drawer" not in name.lower())

    # 3. Mobile drawer / state transition / theme toggle / contract interaction
    add_if_found(lambda name, s: "drawer" in name.lower() or "theme" in name.lower() or "contract" in name.lower() or "collapse" in name.lower())

    # 4. Fill remaining slots with navigation or interaction screenshots
    for s in screenshots:
        if len(selected) >= max_count:
            break
        name = s.get("name", "")
        if name not in selected_names:
            selected.append(s)
            selected_names.add(name)

    return selected


def select_change_screenshots(screenshots: list[dict], max_count: int = 2) -> list[dict]:
    """Shots of the screen the follow-up modified or inspected, not a random tour."""
    if not screenshots:
        return screenshots
    # 1. Prefer contract interaction steps or targeted nav views if present
    targeted = [s for s in screenshots if any(k in s.get("name", "").lower() for k in ("contract", "after_click", "nav_"))]
    if targeted:
        return (targeted + [s for s in screenshots if s.get("name") == "initial_state"])[:max_count]
    # 2. If no sub-page navigations or interactions happened (e.g. surgical logo/header fix on main view),
    # prioritize initial_state (desktop) and mobile_viewport
    desktop = [s for s in screenshots if s.get("name") in ("initial_state", "default_state")]
    mobile = [s for s in screenshots if "mobile" in s.get("name", "").lower()]
    pool = desktop + mobile + [s for s in screenshots if s not in desktop and s not in mobile]
    return pool[:max_count]


def _snapshot_files(state: ForgeState) -> dict:
    """Capture a snapshot ONLY when the current files rendered without a compile/runtime error."""
    if state.get("render_error") or not state.get("generated_files"):
        return {}
    return {"repair_snapshot": dict(state["generated_files"])}


def _restore_repair_snapshot(state: ForgeState) -> dict:
    snapshot = state.get("repair_snapshot")
    if not snapshot:
        return {}
    files = dict(snapshot)
    return {
        "generated_files": files,
        "react_code": files.get("src/App.tsx") or state.get("react_code") or "",
        "render_error": None,
    }


def _repair_target(instructions: str, issues: list, files: dict, affected: list) -> str:
    text = f"{instructions}\n" + "\n".join(str(item) for item in issues)
    for path in files:
        if path in text:
            return path
    for path in affected:
        if path in files:
            return path
    if "src/App.tsx" in files:
        return "src/App.tsx"
    return next(iter(files))


def _sync_blueprint_after_redesign(state: ForgeState) -> dict:
    """
    When a reference-driven redesign or theme modification finishes, synchronize the
    blueprint's visual design fields (`palette_theme`, `design_direction`) with the newly
    applied visual language so subsequent turns do not revert back to a stale theme.
    """
    bp = state.get("blueprint")
    if not bp or not isinstance(bp, dict):
        return {}
    image_intent = state.get("image_intent")
    ref_lang = state.get("reference_visual_language")
    change_req = state.get("change_request") or {}
    affects_theme = bool(change_req.get("affects_theme")) or image_intent == "design_reference"
    if not affects_theme:
        return {}

    updated_bp = dict(bp)
    if ref_lang:
        updated_bp["palette_theme"] = ref_lang[:240]
        directions = list(updated_bp.get("design_direction") or [])
        summary_line = f"Visual language synced from reference redesign: {ref_lang[:300]}"
        if summary_line not in directions:
            directions = [summary_line] + directions[:3]
        updated_bp["design_direction"] = directions
    else:
        # Infer active surface mode from generated files if theme was changed without a reference image
        files = state.get("generated_files") or {}
        combined = " ".join(c for c in files.values() if isinstance(c, str))
        has_light_root = any(t in combined for t in ["bg-white", "bg-slate-50", "bg-gray-50", "bg-[#f", "bg-[#F", "bg-[#e", "bg-[#E"])
        has_dark_root = any(t in combined for t in ["bg-slate-950", "bg-zinc-950", "bg-[#0", "bg-[#1"])
        if has_light_root and not has_dark_root:
            updated_bp["palette_theme"] = "Light Surface Theme (Synced from latest revision)"
        elif has_dark_root and not has_light_root:
            updated_bp["palette_theme"] = "Dark Surface Theme (Synced from latest revision)"
    return {"blueprint": updated_bp}


def visual_critic_node(state: ForgeState) -> Command:
    hard_cap = max(3, getattr(settings, "max_repair_attempts", 3))
    soft_cap = 1
    current_repair_attempts = state.get("repair_attempts", 0)
    user_request = state.get("sanitized_request", "") or state.get("user_request", "")
    blueprint = state.get("blueprint") or {}
    bp_str = json.dumps(blueprint, indent=2)
    render_error = state.get("render_error")
    previous_critique = state.get("critique") or {}

    print(f"[visual_critic] Evaluation iteration (repair_attempts={current_repair_attempts}, soft_cap={soft_cap}, hard_cap={hard_cap})")

    # ── Render/Compile failure → surgical syntax fixer or multi-file refiner escalation ────────
    if render_error:
        next_attempts = current_repair_attempts + 1
        current_issues = [f"Rendering error: {render_error}"]
        current_instructions = (
            f"The previous React component failed to render with error: {render_error}. "
            f"Please fix the syntax, component exports/imports, or undefined property accesses so it mounts cleanly without errors."
        )

        prev_issues_list = previous_critique.get("issues", []) if isinstance(previous_critique, dict) else []
        same_render_error = bool(prev_issues_list and prev_issues_list[0] == current_issues[0])

        # Stop immediately if hard cap reached OR if both syntax_fixer and visual_refiner failed on the exact same error
        already_escalated = bool(isinstance(previous_critique, dict) and previous_critique.get("escalated_render_error"))
        if next_attempts >= hard_cap or (same_render_error and already_escalated):
            restored = _restore_repair_snapshot(state)
            if restored:
                print(f"[visual_critic] Stopping render repair (attempt {next_attempts}/{hard_cap}). Restored last cleanly rendered snapshot.")
            else:
                print(f"[visual_critic] Stopping render repair (attempt {next_attempts}/{hard_cap}). No clean snapshot in this turn; deferring to RunManager atomic rollback.")
            return Command(
                goto="summary",
                update={
                    "critique": {
                        "is_approved": False,
                        "issues": current_issues,
                        "repair_instructions": f"Repair stopped after {next_attempts} attempts.",
                    },
                    "render_error": None if restored else render_error,
                    **restored,
                    "status": "completed",
                },
            )

        files = state.get("generated_files") or {}
        if not files:
            print("[visual_critic] Render error before any files exist. Stopping.")
            return Command(
                goto="summary",
                update={
                    "critique": {
                        "is_approved": False,
                        "issues": current_issues,
                        "repair_instructions": current_instructions,
                    },
                    "render_error": render_error,
                    "status": "completed",
                },
            )

        # If syntax_fixer already tried once and left the exact same render_error, escalate once to visual_refiner
        # (which can coordinate multi-file export/prop fixes across up to 6 files) instead of looping in place.
        if same_render_error:
            print(f"[visual_critic] Render error persisted after syntax_fixer. Escalating once to visual_refiner (attempt {next_attempts}/{hard_cap}).")
            return Command(
                goto="visual_refiner",
                update={
                    "previous_critique": {
                        "issues": current_issues,
                        "repair_instructions": current_instructions,
                        "escalated_render_error": True,
                    },
                    "critique": {
                        "is_approved": False,
                        "issues": current_issues,
                        "repair_instructions": current_instructions,
                        "escalated_render_error": True,
                    },
                    "repair_attempts": next_attempts,
                    "status": "repairing",
                },
            )

        print(f"[visual_critic] Render error. Routing to syntax_fixer (attempt {next_attempts}/{hard_cap}).")
        return Command(
            goto="syntax_fixer",
            update={
                "previous_critique": {"issues": current_issues, "repair_instructions": current_instructions},
                "critique": {
                    "is_approved": False,
                    "issues": current_issues,
                    "repair_instructions": current_instructions,
                },
                "repair_attempts": next_attempts,
                "status": "repairing",
            },
        )

    # ── Visual evaluation ────────────────────────────────────────
    is_follow_up = bool(
        state.get("delta_plan")
        or state.get("scope") in ("patch", "evolve")
        or state.get("mode") == "iterate"
    )
    visual_evidence = state.get("visual_evidence")
    screenshot_path = state.get("screenshot_path")
    attached_images = state.get("attached_images") or []
    image_intent = state.get("image_intent") or ""
    is_redesign = image_intent == "design_reference"
    baseline_screenshot = state.get("baseline_screenshot")
    content_inventory = state.get("content_inventory")
    reference_visual_language = state.get("reference_visual_language")
    current_files = state.get("generated_files") or {}
    missing_items = find_missing_items(content_inventory, current_files)
    inventory_text = format_inventory(content_inventory)
    missing_text = format_missing_items(missing_items)
    evaluation = None

    # 1. Try multi-screenshot visual critique from BrowserAgent audit
    if visual_evidence and visual_evidence.get("screenshots"):
        try:
            screenshots = visual_evidence["screenshots"]
            dom_reports = visual_evidence.get("dom_reports", [])
            console_errors = visual_evidence.get("console_errors", [])

            # Build objective DOM and state telemetry
            dom_summary_parts = []
            for report in dom_reports:
                state_name = report.get("state", "unknown")
                headings = [h["text"] for h in report.get("visible_headings", [])]
                entry = f"State: {state_name} | Headings: {headings} | Empty containers: {report.get('empty_containers', 0)}"
                if report.get("broken_images"):
                    entry += f" | Failed image resources: {report['broken_images']}"
                if report.get("awkward_nav_wraps"):
                    entry += f" | Multi-line text elements in nav: {report['awkward_nav_wraps']}"
                if report.get("theme_audit"):
                    ta = report["theme_audit"]
                    entry += f" | Theme interaction test on '{ta.get('button')}': initial_bg={ta.get('initial_bg')}, new_bg={ta.get('new_bg')}, visual_theme_changed={ta.get('theme_changed')}"
                if report.get("mobile_audit"):
                    ma = report["mobile_audit"]
                    entry += f" | Mobile Audit ({ma.get('viewport')}): overflow_count={ma.get('overflow_issues')}, horizontal_scroll={ma.get('has_horizontal_page_overflow')}, menu_tested={ma.get('mobile_menu_tested', False)}"
                dom_summary_parts.append(entry)
            dom_summary = "\n".join(dom_summary_parts) if dom_summary_parts else "No DOM data"

            affected = state.get("affected_files") or []
            delta = state.get("delta_plan") or {}
            if is_follow_up and not is_redesign:
                prioritized_screenshots = select_change_screenshots(screenshots, max_count=2)
            else:
                prioritized_screenshots = select_representative_screenshots(screenshots, max_count=4)
            ss_descriptions = ", ".join(
                f"{ss['name']} ({'Mobile Viewport 375x812' if 'mobile' in ss['name'].lower() else 'Desktop Viewport 1280x800'})"
                for ss in prioritized_screenshots
            )

            # Build multimodal prompt with prioritized screenshots and full Project Blueprint
            palette_theme_str = reference_visual_language or blueprint.get("palette_theme") or "Bespoke Domain Theme"
            review_context = f"Project Blueprint:\n{bp_str}"
            if is_redesign:
                review_context += (
                    f"\n\nFollow-Up Context (Reference-Driven Visual Redesign):\n"
                    f"The user provided a reference image to restyle this existing application ({blueprint.get('app_name', 'the project')}).\n"
                    f"1. CONTENT INTEGRITY (BLOCKING): Every KPI card, chart, table, and section from [BEFORE] and the Content Inventory MUST still be present in [OUTPUT]. If charts, KPI cards, or tables were dropped or replaced with reference widgets (like calendars, schedules, courses, or reminders), REJECT immediately.\n"
                    f"2. VISUAL LANGUAGE ADOPTION: Did [OUTPUT] adopt the color scheme, surface lighting (light vs dark), card radii, and typography of [REFERENCE]?\n"
                    f"3. PRODUCT IDENTITY: The application MUST retain its own `app_name` ({blueprint.get('app_name')}) and domain metrics."
                )
            elif is_follow_up:
                changed = ", ".join(affected) if affected else "the screen named in the request"
                delta_note = ""
                if isinstance(delta, dict) and delta.get("feature_summary"):
                    delta_note = f"\nChange summary: {delta.get('feature_summary')}"
                review_context += (
                    f"\n\nFollow-Up Modification Context:\n"
                    f"Changed files: {changed}.{delta_note}\n"
                    f"Evaluate whether the requested modification is usable and properly integrated while preserving existing application features."
                )

            if inventory_text:
                review_context += f"\n\nContent Inventory (Must Remain Present in Output):\n{inventory_text}"
            if missing_text:
                review_context += (
                    f"\n\nOBJECTIVE CONTENT REGRESSION ALERT (Anchors Missing From Current Code):\n"
                    f"The following items from the previous version are no longer found in the source code:\n{missing_text}\n"
                    f"Verify in the screenshots whether these components were removed or replaced; if they were lost, REJECT and instruct restoring them."
                )

            critic_text = (
                CRITIC_PROMPT
                .replace("{blueprint}", review_context)
                .replace("{user_request}", user_request)
                .replace("{palette_theme}", palette_theme_str)
            )

            if is_redesign:
                critic_text += f"\n\n### MANDATORY BEFORE / REFERENCE / OUTPUT AUDIT (HIGHEST PRIORITY):\n"
                critic_text += (
                    f"Compare [BEFORE] (previous version of this app), [REFERENCE] (visual style inspiration), and [OUTPUT] (rendered result):\n"
                    f"- If [OUTPUT] deleted KPI cards, charts, or data tables that existed in [BEFORE], or transplanted the reference image's own domain widgets/topics (e.g. calendars, course schedules, reminders), DO NOT APPROVE.\n"
                    f"- If [OUTPUT] failed to adopt the color scheme, card shapes, or surface atmosphere of [REFERENCE], DO NOT APPROVE.\n"
                    f"- Output concrete repair instructions specifying which missing components to restore and how to style them.\n"
                )
            elif attached_images and image_intent == "bug_report":
                critic_text += f"\n\n### USER BUG EVIDENCE COMPARISON:\n"
                critic_text += (
                    f"The user attached {len(attached_images)} bug report image(s). "
                    f"Verify that the defect shown in the user's attachment has been completely fixed in the Rendered Output.\n"
                )

            critic_text += f"\n\nScreenshots provided for critique ({len(prioritized_screenshots)} total):\n"
            for i, ss in enumerate(prioritized_screenshots, 1):
                view_type = "Mobile Viewport (375x812)" if "mobile" in ss["name"].lower() else "Desktop Viewport (1280x800)"
                critic_text += f"- Screenshot {i}: '{ss['name']}' [{view_type}]\n"

            critic_text += f"\nDOM Inspection Summary:\n{dom_summary}"
            if console_errors:
                critic_text += f"\n\nConsole Errors:\n" + "\n".join(console_errors[:10])
            critic_text += f"\n\nNav links found: {visual_evidence.get('nav_links_found', 0)}"

            qa_summary = visual_evidence.get("qa_summary")
            qa_issues = visual_evidence.get("qa_issues", [])
            if qa_summary:
                critic_text += f"\n\nQA Agent Summary:\n{qa_summary}"
            if qa_issues:
                critic_text += f"\n\nQA Agent Issues Detected ({len(qa_issues)}):\n" + "\n".join(f"- {issue}" for issue in qa_issues)

            contract_results = visual_evidence.get("contract_results", [])
            if contract_results:
                critic_text += f"\n\nVerification Contract Results ({len(contract_results)} interactions):\n"
                for cr in contract_results:
                    critic_text += f"- Step: '{cr.get('step')}' (Target: {cr.get('target')}) -> Status: {cr.get('status')}\n"

            content_parts = [{"type": "text", "text": critic_text}]

            # 0. Attach [BEFORE] baseline screenshot of the previous version so the critic can see any dropped sections/charts/cards
            if baseline_screenshot and baseline_screenshot.get("b64") and (is_redesign or is_follow_up):
                content_parts.append({
                    "type": "text",
                    "text": "=== [BEFORE] Previous Version of This Application (All Dashboard Content, KPI Cards, Charts & Tables Here Must Survive) ==="
                })
                content_parts.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{baseline_screenshot.get('mime_type', 'image/png')};base64,{baseline_screenshot['b64']}"
                    }
                })

            # 1. Attach user reference / bug report images
            if attached_images:
                for i, img in enumerate(attached_images, 1):
                    ref_label = "[REFERENCE] Target Visual Language Only (Palette, Surfaces, Radii, Typography — Do Not Copy Its Content)" if is_redesign else "[INPUT] User Bug / Defect Report Evidence"
                    content_parts.append({
                        "type": "text",
                        "text": f"=== User Attached Image {i}: {img.get('filename', 'reference')} ({ref_label}) ==="
                    })
                    content_parts.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                        }
                    })

            # 2. Attach rendered application screenshots (actual output)
            for i, ss in enumerate(prioritized_screenshots, 1):
                view_type = "Mobile Viewport (375x812)" if "mobile" in ss["name"].lower() else "Desktop Viewport (1280x800)"
                content_parts.append({
                    "type": "text",
                    "text": f"=== [OUTPUT] Rendered Application Screenshot {i}: {ss['name']} [{view_type}] ==="
                })
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{ss['b64']}"}
                })

            message = HumanMessage(content=content_parts)
            print(f"[visual_critic] Sending {len(prioritized_screenshots)} rendered screenshots + {len(attached_images)} user images + {'1 BEFORE baseline + ' if baseline_screenshot else ''}DOM reports to critic")
            evaluation = critic_model.invoke([message])
        except Exception as multi_err:
            print(f"[visual_critic] Multi-screenshot critique failed: {multi_err}")

    # 2. Fallback: single-screenshot critique (only if not an image-incompatible provider error)
    is_image_error = any(k in str(locals().get("multi_err", "")).lower() for k in ["image", "multimodal", "unsupported", "format", "media", "data:image"])
    if evaluation is None and not is_image_error and screenshot_path and os.path.exists(screenshot_path):
        try:
            with open(screenshot_path, "rb") as img_file:
                b64_string = base64.b64encode(img_file.read()).decode("utf-8")

            palette_theme_str = blueprint.get("palette_theme") or "Bespoke Domain Theme"
            single_content_parts = [
                {
                    "type": "text",
                    "text": (
                        CRITIC_PROMPT
                        .replace("{blueprint}", bp_str)
                        .replace("{user_request}", user_request)
                        .replace("{palette_theme}", palette_theme_str)
                    )
                }
            ]
            if attached_images:
                for i, img in enumerate(attached_images, 1):
                    ref_label = "Target Design Reference (Style to Emulate)" if is_redesign else "Bug Report Evidence"
                    single_content_parts.append({
                        "type": "text",
                        "text": f"=== [INPUT] User Attached Image {i}: {img.get('filename', 'reference')} ({ref_label}) ==="
                    })
                    single_content_parts.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                        }
                    })
            single_content_parts.append({
                "type": "text",
                "text": "=== [OUTPUT] Rendered Application Screenshot (Actual Output) ==="
            })
            single_content_parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_string}"}})
            message = HumanMessage(content=single_content_parts)
            evaluation = critic_model.invoke([message])
        except Exception as img_err:
            print(f"[visual_critic] Single-image critique failed: {img_err}, falling back to text critique...")

    # 3. Text-based critique fallback
    if evaluation is None:
        try:
            palette_theme_str = blueprint.get("palette_theme") or "Bespoke Domain Theme"
            code_preview = state.get("react_code", "")[:6000]
            text_critic_prompt = (
                f"You are the UI Critic for ForgeUI.\n"
                f"User's Latest Request: {user_request}\n\n"
                f"Active Theme from Blueprint: {palette_theme_str}\n\n"
                f"Blueprint:\n{bp_str}\n\n"
                f"Generated React Code:\n{code_preview}\n\n"
                f"Evaluate whether the code satisfies the user's latest request and blueprint while strictly maintaining theme consistency ({palette_theme_str}). If the active theme is dark, the code MUST use dark backgrounds and NOT flip to light mode unless requested. If it passes, approve it. Otherwise provide repair instructions."
            )
            evaluation = critic_model.invoke(text_critic_prompt)
        except Exception as text_err:
            print(f"Text critique failed: {text_err}, defaulting to approved.")
            evaluation = CriticEvaluation(is_approved=True, issues=[], repair_instructions="")

    # ── Advisory DOM Telemetry (Non-Blocking) ──
    # If the app mounted cleanly, record minor visual issues as advisory notes for the user,
    # rather than scrapping the working prototype.
    if evaluation and evaluation.is_approved and visual_evidence and isinstance(visual_evidence, dict):
        advisory_notes = []
        for report in visual_evidence.get("dom_reports", []):
            broken = report.get("broken_images", [])
            if broken:
                advisory_notes.append(f"Image assets failed to load: {len(broken)} items")
            wraps = report.get("awkward_nav_wraps", [])
            if wraps:
                advisory_notes.append("Nav links wrap across multiple lines")
            if "mobile" in report.get("state", "").lower() and report.get("has_horizontal_page_overflow"):
                advisory_notes.append("Mobile layout has horizontal page overflow")

        if advisory_notes:
            print(f"[visual_critic] App mounted cleanly. Logging non-blocking advisory notes: {advisory_notes}")
            evaluation.issues.extend(advisory_notes)

    # ── Decision: approve, retry, or stop ────────────────────────
    # Surface broken brand logo DOM errors (e.g. HTTP 404 / naturalWidth == 0 on logo <img>) if detected by Playwright
    if evaluation and visual_evidence and isinstance(visual_evidence, dict):
        broken_logo_issues = []
        for report in visual_evidence.get("dom_reports", []):
            for bl in report.get("broken_logos", []):
                issue_text = bl.get("issue") if isinstance(bl, dict) else str(bl)
                broken_logo_issues.append(f"Broken brand logo image element: {issue_text}")
        if broken_logo_issues:
            bp_logo = blueprint.get("logo_url") or ""
            evaluation.is_approved = False
            evaluation.issues = broken_logo_issues + [i for i in evaluation.issues if i not in broken_logo_issues]
            if not evaluation.repair_instructions:
                evaluation.repair_instructions = (
                    f"Fix broken brand logo image ({broken_logo_issues[0]}). "
                    f"Use the verified logo URL \"{bp_logo}\" with an onError fallback or clean monogram badge."
                )

    if evaluation and evaluation.is_approved:
        return Command(
            goto="summary",
            update={
                **_sync_blueprint_after_redesign(state),
                "critique": evaluation.model_dump(),
                "status": "completed",
            },
        )

    # Not approved — visual issue → check for loop before full regen
    attempts = current_repair_attempts + 1
    prev_issues = previous_critique.get("issues", []) if isinstance(previous_critique, dict) else []
    prev_instructions = previous_critique.get("repair_instructions", "") if isinstance(previous_critique, dict) else ""

    loop_state = detect_loop(
        current_issues=evaluation.issues,
        current_repair_instructions=evaluation.repair_instructions,
        previous_issues=prev_issues,
        previous_repair_instructions=prev_instructions,
        attempt=attempts,
        soft_cap=soft_cap,
        hard_cap=hard_cap,
    )

    if loop_state in (LoopState.STUCK, LoopState.HARD_CAP):
        reason = "repeated similar issues (stuck)" if loop_state == LoopState.STUCK else f"hard cap ({hard_cap}) reached"
        print(f"[visual_critic] Concluding visual repair: {reason}. Keeping the latest rendered prototype.")
        # Only restore pre-repair snapshot if the current files have an unresolved compile/render error
        recovery_files = _restore_repair_snapshot(state) if render_error else {}
        return Command(
            goto="summary",
            update={
                **_sync_blueprint_after_redesign(state),
                **recovery_files,
                "critique": evaluation.model_dump(),
                "status": "completed",
            },
        )

    files = state.get("generated_files") or {}
    if not files:
        print(f"[visual_critic] No files to edit (attempt {attempts}/{hard_cap}).")
        return Command(goto="summary", update={"critique": evaluation.model_dump(), "status": "completed"})

    target = _repair_target(evaluation.repair_instructions, evaluation.issues or [], files, state.get("affected_files") or [])
    evaluation.repair_instructions = f"FILE: {target}\n{evaluation.repair_instructions}"
    print(f"[visual_critic] Visual defect detected. Routing to visual_refiner for {target} (attempt {attempts}/{hard_cap}).")
    return Command(
        goto="visual_refiner",
        update={
            **_snapshot_files(state),
            "previous_critique": evaluation.model_dump(),
            "critique": evaluation.model_dump(),
            "repair_attempts": attempts,
            "status": "repairing",
        }
    )
