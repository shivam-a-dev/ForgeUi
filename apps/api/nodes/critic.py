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
import re
import json
import base64
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from config import get_settings
from models import critic_vision_model
from prompts import CRITIC_PROMPT
from schemas import CriticEvaluation, ForgeState, RepairTicket
from services.content_inventory import find_missing_items, format_inventory, format_missing_items
from services.static_auditor import audit_static_codebase
from utils.contact_sheet import build_labeled_contact_sheet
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

    # 2. Primary clicked navigation view (verifies List -> Detail flows & single navigation shell)
    add_if_found(lambda name, s: name.lower().startswith("nav_") or "after_click" in name.lower())

    # 3. Generated 6-frame scroll filmstrip (highest priority for scroll choreography) or mid-scroll capture
    add_if_found(lambda name, s: name == "generated_scroll_filmstrip")
    add_if_found(lambda name, s: any(k in name.lower() for k in ("scroll_55", "scroll_mid", "scroll_25")) or "scroll" in name.lower())

    # 4. Mobile baseline (CRITICAL: guaranteed mobile perspective)
    add_if_found(lambda name, s: "mobile" in name.lower() and "drawer" not in name.lower())

    # 5. Secondary scroll depth (e.g. scroll_85pct / scroll_25pct) or state transition
    add_if_found(lambda name, s: "scroll_85" in name.lower() or "scroll_25" in name.lower() or "drawer" in name.lower() or "theme" in name.lower() or "contract" in name.lower() or "collapse" in name.lower())

    # 4. Fill remaining slots with navigation or interaction screenshots
    for s in screenshots:
        if len(selected) >= max_count:
            break
        name = s.get("name", "")
        if name not in selected_names:
            selected.append(s)
            selected_names.add(name)

    return selected


def select_change_screenshots(screenshots: list[dict], max_count: int = 3) -> list[dict]:
    """Shots of the screen the follow-up modified or inspected, not a random tour."""
    if not screenshots:
        return screenshots
    # 1. Prefer contract interaction steps, scroll captures, or targeted nav views if present
    targeted = [
        s for s in screenshots
        if any(k in s.get("name", "").lower() for k in ("scroll_mid", "contract", "after_click", "nav_"))
    ]
    if targeted:
        desktop = [s for s in screenshots if s.get("name") == "initial_state"]
        pool = desktop + [s for s in targeted if s not in desktop]
        return pool[:max_count]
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
        # Infer active surface mode accurately from src/index.css :root luminance first, then JSX fallback
        from utils.theme_utils import detect_css_theme_mode
        files = state.get("generated_files") or {}
        css_mode = detect_css_theme_mode(files.get("src/index.css"))
        if css_mode == "light":
            updated_bp["palette_theme"] = "Light Surface Theme (Synced from latest revision)"
        elif css_mode == "dark":
            updated_bp["palette_theme"] = "Dark Surface Theme (Synced from latest revision)"
        else:
            combined = " ".join(c for c in files.values() if isinstance(c, str))
            has_light_root = any(t in combined for t in ["bg-white", "bg-slate-50", "bg-gray-50", "bg-[#f", "bg-[#F", "bg-[#e", "bg-[#E"])
            has_dark_root = any(t in combined for t in ["bg-slate-950", "bg-zinc-950", "bg-[#0", "bg-[#1"])
            if has_light_root and not has_dark_root:
                updated_bp["palette_theme"] = "Light Surface Theme (Synced from latest revision)"
            elif has_dark_root and not has_light_root:
                updated_bp["palette_theme"] = "Dark Surface Theme (Synced from latest revision)"
    return {"blueprint": updated_bp}


def _build_code_manifest(files: dict[str, str], blueprint: dict) -> str:
    """Fast, zero-LLM structural manifest of generated code so the critic can verify depth, interactivity, and motion beyond the first viewport fold."""
    if not files:
        return "No generated source files."

    file_lines = []
    total_lines = 0
    total_chars = 0
    state_hooks = 0
    event_handlers = 0
    uses_framer_motion = False
    uses_scroll_motion = False
    svg_count = 0
    svg_path_count = 0
    forgeui_leak = False

    for path in sorted(files.keys()):
        code = files.get(path)
        if not isinstance(code, str):
            continue
        lines = code.count("\n") + 1
        total_lines += lines
        total_chars += len(code)
        file_lines.append(f"  - {path} ({lines} lines, {len(code)} chars)")
        state_hooks += len(re.findall(r"\buse(?:State|Reducer)\b", code))
        event_handlers += len(re.findall(r"\bon(?:Click|Change|Submit|Toggle|KeyDown)\s*=", code))
        if "framer-motion" in code:
            uses_framer_motion = True
        if any(k in code for k in ("useScroll", "useTransform", "whileInView")):
            uses_scroll_motion = True
        svg_count += len(re.findall(r"<svg\b", code, re.IGNORECASE))
        svg_path_count += len(re.findall(r"<(?:path|circle|ellipse|polygon|rect|line)\b", code, re.IGNORECASE))
        if re.search(r">\s*ForgeUI\s*<|[\"']ForgeUI[\"']", code):
            forgeui_leak = True

    bp_pages = blueprint.get("pages") or [] if isinstance(blueprint, dict) else []
    bp_sections = blueprint.get("sections_spec") or [] if isinstance(blueprint, dict) else []
    bp_metaphor = (blueprint.get("visual_metaphor") or "").strip() if isinstance(blueprint, dict) else ""

    css_src = files.get("src/index.css") or ""
    if ":root" in css_src and "--background" in css_src:
        is_default_slate_indigo = ("--background: 248 250 252" in css_src and "--primary: 79 70 229" in css_src)
        token_status = "sandbox defaults (slate/indigo)" if is_default_slate_indigo else "custom per-app tokens"
    else:
        token_status = "none defined"

    summary = [
        f"Files ({len(file_lines)} total, {total_lines} lines, {total_chars} chars):",
        *file_lines[:15],
        f"Design tokens (src/index.css): {token_status}.",
        f"Interactivity signals: {state_hooks} state hook(s), {event_handlers} event handler(s).",
        f"Motion & SVG signals: framer-motion={'yes' if uses_framer_motion else 'no'}, scroll/reveal_motion={'yes' if uses_scroll_motion else 'no'}, inline_svgs={svg_count} ({svg_path_count} vector primitives).",
        f"Blueprint scope: layout_strategy={'set' if (isinstance(blueprint, dict) and blueprint.get('layout_strategy')) else 'none'}, pages={len(bp_pages)}, sections_spec={len(bp_sections)}, visual_metaphor={'set' if bp_metaphor else 'none'}.",
    ]
    if forgeui_leak:
        summary.append("BRAND LEAK DETECTED: Forbidden string 'ForgeUI' appears in generated UI source!")
    return "\n".join(summary)


def _friendly_view_name(raw_text: str) -> str:
    """Extract a clean human-readable page name from internal audit view labels like 'nav_analytics_contrast'."""
    if not raw_text:
        return ""
    m = re.search(r"\bnav_([a-z0-9_]+?)(?:_contrast)?\b", raw_text.lower())
    if m:
        slug = m.group(1).strip("_")
        if slug and slug not in ("initial", "baseline", "desktop", "mobile", "default", "workspace"):
            return " ".join(w.capitalize() for w in slug.split("_") if w)
    m_file = re.search(r"src/pages/([A-Za-z0-9_]+)\.tsx", raw_text)
    if m_file:
        # Split PascalCase e.g. MyCourses -> My Courses
        name = re.sub(r"(?<!^)(?=[A-Z])", " ", m_file.group(1)).strip()
        if name:
            return name
    return ""


def _summarize_issues_for_stepper(issues: list[str], target_route: str = "visual_refiner") -> str:
    """Produce concise, user-facing stepper copy when dispatching an automated repair pass."""
    if target_route == "syntax_fixer":
        return "Detected a build issue — applying surgical fix..."
    blob = " ".join(str(i).lower() for i in (issues or []))
    categories: list[str] = []
    if any(k in blob for k in ("chart", "recharts", "bar/funnel", "transparent bar", "invisible bar", "series shapes")):
        categories.append("chart rendering")
    if any(k in blob for k in ("missing mvp page", "stub", "missing requirement", "completeness score")):
        categories.append("missing sections")
    if any(k in blob for k in ("dead navigation", "dead link", "navigation sidebar", "nested layout", "duplicate navigation")):
        categories.append("navigation")
    if any(k in blob for k in ("contrast", "wcag", "theme residue", "theme token", "harsh dark")):
        categories.append("contrast & theme")
    if any(k in blob for k in ("mobile", "overflow", "visual craft", "layout", "spacing", "popover", "blank")):
        categories.append("layout")
    if any(k in blob for k in ("broken image", "broken brand logo", "duplicate card image")):
        categories.append("visual assets")
    if any(k in blob for k in ("interactivity", "motion", "animation")):
        categories.append("interactivity")

    if not categories:
        return "Refining visual layout and interactive details..."
    if len(categories) == 1:
        return f"Refining {categories[0]}..."
    return f"Refining {categories[0]} and {categories[1]}..."


def _build_polish_suggestion(issues: list[str], advisory_notes: list[str]) -> str | None:
    """Turn the top remaining visual issue or advisory polish item into a 1-click user follow-up chip."""
    candidates = [str(x) for x in (issues or []) if str(x).strip()] + [str(x) for x in (advisory_notes or []) if str(x).strip()]
    if not candidates:
        return None

    for item in candidates:
        low = item.lower()
        page_label = _friendly_view_name(item)
        if "theme residue" in low or "theme token" in low or "harsh dark" in low:
            return f"Clean up {page_label} theme styling" if page_label else "Polish theme colors and borders"
        if "contrast" in low or "wcag" in low:
            return f"Boost contrast on {page_label} controls" if page_label else "Boost contrast on muted controls"
        if "mobile" in low and "overflow" in low:
            return "Optimize mobile viewport spacing"
        if "missing mvp page" in low or "stub" in low:
            return f"Expand {page_label} page content" if page_label else "Expand remaining page sections"
        if "dead navigation" in low or "dead link" in low:
            return "Wire remaining navigation links"
        if "nested layout" in low or "duplicate navigation" in low:
            return f"Clean up {page_label} page header" if page_label else "Clean up nested page layout"
        if "broken" in low and ("image" in low or "logo" in low):
            return "Refresh broken visual assets"
        if "popover" in low:
            return "Keep notification menus closed on load"
        if "visual craft" in low or "spacing" in low or "layout" in low:
            return f"Polish {page_label} layout & spacing" if page_label else "Polish layout and visual spacing"
        if "interactivity" in low or "motion" in low:
            return "Add richer interactive transitions"
        if "axe-core" in low:
            return "Improve accessibility labels and contrast"

    if issues:
        return "Polish remaining visual details"
    return None


def _has_severe_unresolved_issue(blocking_issues: list[str]) -> bool:
    """Return True when a structural or severe visual defect survived the visual repair cap."""
    severe_tokens = (
        "missing mvp page",
        "stub mvp page",
        "stub/empty screen",
        "dead navigation",
        "dead link",
        "missing navigation sidebar",
        "nested layout",
        "duplicate navigation",
        "runtime console error",
        "broken brand logo",
        "horizontal page overflow",
        "wcag contrast failure",
        "theme token defect",
        "theme residue in",
        "harsh dark/black card borders",
    )
    return any(
        any(tok in str(iss).lower() for tok in severe_tokens)
        for iss in (blocking_issues or [])
    )


def visual_critic_node(state: ForgeState) -> Command:
    render_hard_cap = 3   # Up to 2 syntax/compile repair passes (independent counter!)
    visual_hard_cap = 3   # Up to 2 visual/completeness repair passes for real blockers (independent counter!)
    soft_cap = 1
    current_syntax_attempts = state.get("syntax_attempts", 0)
    current_visual_attempts = state.get("visual_attempts", 0)
    current_repair_attempts = state.get("repair_attempts", 0)
    user_request = state.get("sanitized_request", "") or state.get("user_request", "")
    blueprint = state.get("blueprint") or {}
    bp_str = json.dumps(blueprint, indent=2)
    render_error = state.get("render_error")
    previous_critique = state.get("critique") or {}
    hard_cap = render_hard_cap if render_error else visual_hard_cap

    print(
        f"[visual_critic] Evaluation iteration "
        f"(syntax_attempts={current_syntax_attempts}/{render_hard_cap - 1}, "
        f"visual_attempts={current_visual_attempts}/{visual_hard_cap - 1}, render_error={bool(render_error)})"
    )

    # ── Render/Compile failure → surgical syntax fixer or multi-file refiner escalation ────────
    if render_error:
        next_syntax = current_syntax_attempts + 1
        next_attempts = current_repair_attempts + 1
        current_issues = [f"Rendering error: {render_error}"]
        current_instructions = (
            f"The previous React component failed to render with error: {render_error}. "
            f"Please fix the syntax, component exports/imports, or undefined property accesses so it mounts cleanly without errors."
        )

        prev_issues_list = previous_critique.get("issues", []) if isinstance(previous_critique, dict) else []
        same_render_error = bool(prev_issues_list and prev_issues_list[0] == current_issues[0])

        # Stop immediately if syntax hard cap reached OR if both syntax_fixer and visual_refiner failed on the exact same error
        already_escalated = bool(isinstance(previous_critique, dict) and previous_critique.get("escalated_render_error"))
        if next_syntax >= render_hard_cap or (same_render_error and already_escalated):
            restored = _restore_repair_snapshot(state)
            if restored:
                print(f"[visual_critic] Stopping render repair (syntax attempt {next_syntax}/{render_hard_cap}). Restored last cleanly rendered snapshot.")
            else:
                print(f"[visual_critic] Stopping render repair (syntax attempt {next_syntax}/{render_hard_cap}). No clean snapshot in this turn; deferring to RunManager atomic rollback.")
            return Command(
                goto="summary",
                update={
                    "critique": {
                        "is_approved": False,
                        "issues": current_issues,
                        "repair_instructions": f"Repair stopped after {next_syntax} syntax attempts.",
                        "stepper_message": (
                            "Restored last verified build cleanly."
                            if restored
                            else "Build check detected a compile issue — see options below."
                        ),
                        "stepper_status": "warning",
                        "polish_suggestion": None,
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
                        "stepper_message": "Build check could not complete — retry to regenerate.",
                        "stepper_status": "warning",
                        "polish_suggestion": None,
                    },
                    "render_error": render_error,
                    "status": "completed",
                },
            )

        # If syntax_fixer already tried once and left the exact same render_error, escalate once to visual_refiner
        if same_render_error:
            use_agent_esc = (os.getenv("FORGE_AGENT_MODE", "true") or "true").strip().lower() not in ("0", "false", "no", "off")
            esc_node = "builder_agent" if use_agent_esc else "visual_refiner"
            print(f"[visual_critic] Render error persisted. Escalating once to {esc_node} (syntax attempt {next_syntax}/{render_hard_cap}).")
            return Command(
                goto=esc_node,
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
                        "stepper_message": "Resolving build issue across affected files...",
                        "stepper_status": "repairing",
                    },
                    "syntax_attempts": next_syntax,
                    "repair_attempts": next_attempts,
                    "status": "repairing",
                },
            )

        use_agent_repair = (os.getenv("FORGE_AGENT_MODE", "true") or "true").strip().lower() not in ("0", "false", "no", "off")
        repair_target_node = "builder_agent" if use_agent_repair else "syntax_fixer"
        print(f"[visual_critic] Render error. Routing to {repair_target_node} (syntax attempt {next_syntax}/{render_hard_cap}).")
        return Command(
            goto=repair_target_node,
            update={
                "previous_critique": {"issues": current_issues, "repair_instructions": current_instructions},
                "critique": {
                    "is_approved": False,
                    "issues": current_issues,
                    "repair_instructions": current_instructions,
                    "stepper_message": _summarize_issues_for_stepper(current_issues, "syntax_fixer"),
                    "stepper_status": "repairing",
                },
                "syntax_attempts": next_syntax,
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
    is_redesign = bool(is_follow_up and image_intent == "design_reference")
    is_greenfield_reference = bool(not is_follow_up and attached_images and image_intent == "design_reference")
    baseline_screenshot = state.get("baseline_screenshot")
    content_inventory = state.get("content_inventory")
    reference_visual_language = state.get("reference_visual_language")
    current_files = state.get("generated_files") or {}
    _cr = state.get("change_request") or {}
    is_theme_change_turn = bool(
        is_redesign
        or _cr.get("affects_theme")
        or _cr.get("intent_domain") == "theme_styling"
    )
    _req_lower = (user_request or "").lower()
    is_surgical_patch = bool(
        state.get("scope") == "patch"
        and current_files
        and not is_redesign
        and not is_theme_change_turn
    )
    user_asked_mobile = any(
        k in _req_lower for k in ("mobile", "responsive", "overflow", "375", "phone", "small screen", "horizontal scroll")
    )
    user_asked_theme_or_contrast = bool(
        is_theme_change_turn
        or any(k in _req_lower for k in ("theme", "contrast", "dark mode", "light mode", "color", "colour", "readable", "visibility", "border", "palette"))
    )
    user_asked_nav_or_pages = any(
        k in _req_lower for k in ("page", "route", "sidebar", "nav", "navigation", "link", "menu", "tab")
    )
    from utils.theme_utils import infer_target_theme_mode
    expected_theme_mode = infer_target_theme_mode(user_request) if is_theme_change_turn else None
    if expected_theme_mode == "unknown":
        expected_theme_mode = None
    # Always compute Layer 1 static audit fresh (~35ms) so post-syntax_fixer files never use stale errors!
    static_audit = audit_static_codebase(current_files, blueprint, expected_theme_mode=expected_theme_mode)
    code_manifest = _build_code_manifest(current_files, blueprint)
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
                if report.get("duplicate_image_issues"):
                    entry += f" | DUPLICATE CARD IMAGES: {report['duplicate_image_issues']}"
                if report.get("chart_issues"):
                    entry += f" | CHART VISIBILITY DEFECTS: {report['chart_issues']}"
                if report.get("awkward_nav_wraps"):
                    entry += f" | Multi-line text elements in nav: {report['awkward_nav_wraps']}"
                if report.get("theme_audit"):
                    ta = report["theme_audit"]
                    entry += f" | Theme interaction test on '{ta.get('button')}': initial_bg={ta.get('initial_bg')}, new_bg={ta.get('new_bg')}, visual_theme_changed={ta.get('theme_changed')}"
                if report.get("mobile_audit"):
                    ma = report["mobile_audit"]
                    entry += f" | Mobile Audit ({ma.get('viewport')}): overflow_count={ma.get('overflow_issues')}, horizontal_scroll={ma.get('has_horizontal_page_overflow')}, menu_tested={ma.get('mobile_menu_tested', False)}"
                if report.get("geometry_audit"):
                    ga = report["geometry_audit"]
                    entry += f" | Geometry: words={ga.get('word_count')}, controls={ga.get('interactive_controls')}, blank_boxes={len(ga.get('blank_boxes') or [])}, open_popovers={len(ga.get('overlapping_popovers') or [])}, thin_stub={ga.get('is_thin_stub')}"
                if report.get("axe_audit") and report["axe_audit"].get("available"):
                    ax = report["axe_audit"]
                    entry += f" | axe-core WCAG: critical={ax.get('critical_count', 0)}, serious={ax.get('serious_count', 0)}"
                dom_summary_parts.append(entry)
            dom_summary = "\n".join(dom_summary_parts) if dom_summary_parts else "No DOM data"

            affected = state.get("affected_files") or []
            delta = state.get("delta_plan") or {}
            change_req = state.get("change_request") or {}
            is_broad_follow_up = bool(
                state.get("scope") == "evolve"
                or delta
                or change_req.get("affects_theme")
                or change_req.get("architectural_change")
                or len(affected) > 2
            )
            # Layer 3 Contact Sheet Strategy:
            # Keep crisp full-res desktop `initial_state` as Image #1, and stitch ALL secondary route/detail/scroll/mobile
            # screenshots (up to 8 tiles!) into 1 labeled high-res Pillow Contact Sheet so Critic sees EVERY page.
            contact_sheet = None
            if is_follow_up and not is_redesign and not is_broad_follow_up and len(screenshots) <= 2:
                prioritized_screenshots = select_change_screenshots(screenshots, max_count=2)
            elif len(screenshots) > 2:
                primary_shot = next(
                    (s for s in screenshots if s.get("name") in ("initial_state", "default_state")),
                    screenshots[0],
                )
                secondary_shots = [s for s in screenshots if s is not primary_shot][:8]
                safe_pid = re.sub(r"[^a-zA-Z0-9_-]+", "", str(state.get("project_id") or "default"))[:24] or "default"
                contact_sheet = build_labeled_contact_sheet(
                    secondary_shots,
                    output_path=os.path.join("output", safe_pid, "critic_contact_sheet.png"),
                )
                if contact_sheet:
                    prioritized_screenshots = [primary_shot, contact_sheet]
                else:
                    prioritized_screenshots = select_representative_screenshots(screenshots, max_count=4)
            else:
                prioritized_screenshots = screenshots
            ss_descriptions = ", ".join(
                f"{ss['name']} ({'Mobile Viewport 375x812' if 'mobile' in ss['name'].lower() else 'Desktop Viewport 1280x800'})"
                for ss in prioritized_screenshots
            )

            # Build multimodal prompt with prioritized screenshots and full Project Blueprint
            palette_theme_str = reference_visual_language or blueprint.get("palette_theme") or "Bespoke Domain Theme"
            review_context = f"Project Blueprint:\n{bp_str}\n\nCodebase Structural Manifest:\n{code_manifest}"
            if is_redesign:
                review_context += (
                    f"\n\nFollow-Up Context (Reference-Driven Visual Redesign):\n"
                    f"The user provided a reference image to restyle this existing application ({blueprint.get('app_name', 'the project')}).\n"
                    f"1. CONTENT INTEGRITY (BLOCKING): Every KPI card, chart, table, and section from [BEFORE] and the Content Inventory MUST still be present in [OUTPUT]. If charts, KPI cards, or tables were dropped or replaced with reference widgets (like calendars, schedules, courses, or reminders), REJECT immediately.\n"
                    f"2. VISUAL LANGUAGE ADOPTION: Did [OUTPUT] adopt the color scheme, surface lighting (light vs dark), card radii, and typography of [REFERENCE]?\n"
                    f"3. PRODUCT IDENTITY: The application MUST retain its own `app_name` ({blueprint.get('app_name')}) and domain metrics."
                )
            elif is_greenfield_reference:
                review_context += (
                    f"\n\nGreenfield Reference Context (Brand-New Project Inspired by Reference Image):\n"
                    f"The user attached reference image(s) as domain content / starting inspiration and requested a richer, interactive, or reimagined experience.\n"
                    f"1. FULFILLMENT & DEPTH (BLOCKING): Verify the output covers BOTH the real domain content from the image(s) AND the user's requested expansion, interactivity, and visual/motion direction. REJECT if the output is a bare, static, or minimal stub.\n"
                    f"2. BRAND vs METAPHOR SEPARATION: Keep the company name/logo grounded in the product domain rather than lazily naming the brand after a requested animation motif."
                )
            elif is_surgical_patch:
                changed = ", ".join(affected) if affected else "the target component named in the request"
                review_context += (
                    f"\n\nSURGICAL PATCH AUDIT MODE (STRICTLY SCOPED TO USER REQUEST):\n"
                    f"Changed files: {changed}.\n"
                    f"1. PRIMARY REQUEST VERIFICATION (BLOCKING): Verify ONLY whether the user's specific request (`{user_request}`) is visibly, unmistakably fixed in the rendered screenshot(s). "
                    f"For example, if the user reported missing charts/bars/visuals, confirm actual rendered chart bars/lines/series are clearly visible with solid color (NOT just floating numbers or axis labels!). "
                    f"If the requested fix is STILL missing or broken, list it in `missing_requirements`, set `is_approved = False`, and emit concrete `repair_tickets` targeting ONLY the file(s) responsible for this fix.\n"
                    f"2. ZERO SCOPE CREEP (CRITICAL): Do NOT fail, penalize scores, or emit repair tickets for pre-existing unrelated areas the user did NOT ask to change (such as unrelated mobile spacing, global theme/border polish, untouched sections, or other routes). "
                    f"Only flag regressions, runtime errors, broken charts/assets, or failures directly tied to `{user_request}`."
                )
            elif is_follow_up:
                changed = ", ".join(affected) if affected else "the screen named in the request"
                delta_note = ""
                if isinstance(delta, dict) and delta.get("feature_summary"):
                    delta_note = f"\nChange summary: {delta.get('feature_summary')}"
                theme_audit_note = (
                    "\nTHEME CONSISTENCY AUDIT (BLOCKING): Inspect BOTH `initial_state` and `scroll_mid_page` / sub-pages for ANY residue from the previous theme — "
                    "harsh solid-black card/table borders on light surfaces, washed-out pastel status badges (like pale green/pink % pills on white), "
                    "dark-mode cards/tooltips left behind on light canvases (or white blocks left behind on dark canvases). Reject if any residual theme defect appears."
                    if is_theme_change_turn
                    else ""
                )
                review_context += (
                    f"\n\nFollow-Up Modification Context:\n"
                    f"Changed files: {changed}.{delta_note}\n"
                    f"CHECKLIST AUDIT (BLOCKING): Break down EVERY distinct item the user asked for in `{user_request}` "
                    f"(new sections, new views, gamification, palette/gradient upgrades, animations, interactivity). "
                    f"Verify each item actually exists in the rendered screenshots AND Codebase Structural Manifest (not just untouched previous code). "
                    f"If ANY requested section, feature, gradient/palette upgrade, or animation is missing or still looks bare/plain, "
                    f"list every missing item in `missing_requirements` and set `is_approved = False` with exact file-level `repair_instructions`."
                    f"{theme_audit_note}"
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

            motion_contract = visual_evidence.get("motion_contract") if isinstance(visual_evidence, dict) else None
            if isinstance(motion_contract, dict) and motion_contract.get("active"):
                mc_passed = motion_contract.get("passed", True)
                mc_issues = motion_contract.get("issues") or []
                mc_verified = motion_contract.get("stages_verified") or []
                stage_lines = [
                    f"  - {s.get('pattern')}: animated={s.get('animated')} deltas={s.get('deltas')} overflow={s.get('horiz_overflow')} stuck={s.get('stuck_hidden')}"
                    for s in mc_verified
                ]
                critic_text += (
                    f"\n\n### DETERMINISTIC MOTION-CONTRACT VERIFICATION (Playwright 0%->50%->100% Stage Sweep):\n"
                    f"- Smooth Scroll Mode: {motion_contract.get('smooth_scroll_mode')}\n"
                    f"- Expected MotionIR Patterns: {motion_contract.get('expected_patterns')}\n"
                    f"- Mounted Patterns: {motion_contract.get('mounted_patterns')}\n"
                    f"- Missing Planned Patterns: {motion_contract.get('missing_patterns')}\n"
                    f"- Stage Probe Results:\n" + ("\n".join(stage_lines) if stage_lines else "  (none mounted)") + "\n"
                )
                if not mc_passed and mc_issues:
                    critic_text += (
                        f"- BLOCKING MOTION DEFECTS:\n  "
                        + "\n  ".join(mc_issues)
                        + "\nIf planned MotionIR stages are missing or failed to animate, set `is_approved = False` and issue concrete `repair_tickets` instructing `visual_refiner` to import & compose the missing primitives from `@/lib/motion-primitives`!\n"
                    )

            critic_text += f"\n\nScreenshots provided for critique ({len(prioritized_screenshots)} total):\n"
            for i, ss in enumerate(prioritized_screenshots, 1):
                if ss.get("name") == "all_routes_contact_sheet":
                    tiles_str = ", ".join(ss.get("included") or [])
                    critic_text += f"- Image {i}: 'all_routes_contact_sheet' [Labeled Multi-Page Contact Sheet containing: {tiles_str}]\n"
                else:
                    view_type = "Mobile Viewport (375x812)" if "mobile" in ss["name"].lower() else "Desktop Viewport (1280x800)"
                    critic_text += f"- Image {i}: '{ss['name']}' [{view_type}]\n"

            # Layer 1 Static Audit summary (scoped on surgical patches so unrelated pre-existing notes don't bait critic)
            l1_issues = (static_audit or {}).get("blocking_issues") or []
            l1_routes = ((static_audit or {}).get("route_graph") or {}).get("defined_routes") or []
            if is_surgical_patch:
                critic_text += f"\nLayer 1 Static Audit: Surgical patch mode active — evaluate ONLY whether `{user_request}` is fixed (ignore pre-existing unrelated routes/theme notes).\n"
            else:
                critic_text += f"\nLayer 1 Static Audit (esbuild + MVP coverage + route graph):\n"
                critic_text += f"- Mounted routes in App.tsx: {l1_routes}\n"
                if l1_issues:
                    critic_text += "- Layer 1 Blocking Defects:\n" + "\n".join(f"  * {x}" for x in l1_issues[:8]) + "\n"
                else:
                    critic_text += "- Layer 1 Status: PASSED (0 esbuild errors, 0 dead links, 100% MVP routes wired).\n"

            critic_text += f"\nDOM Inspection & Layer 2 Telemetry Summary:\n{dom_summary}"
            if console_errors:
                critic_text += f"\n\nConsole Errors:\n" + "\n".join(console_errors[:10])
            critic_text += f"\n\nNav links found: {visual_evidence.get('nav_links_found', 0)}"
            dead_clicks = visual_evidence.get("dead_nav_clicks") or []
            if dead_clicks:
                critic_text += f"\nDEAD NAV CLICKS DETECTED (clicking stayed on same view): {dead_clicks}"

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
                    if is_redesign:
                        ref_label = "[REFERENCE] Target Visual Language Only (Palette, Surfaces, Radii, Typography — Do Not Copy Its Content)"
                    elif is_greenfield_reference:
                        ref_label = "[INSPIRATION / DOMAIN SOURCE] Greenfield Reference Image (Extract Domain Content & Expand Per User Prompt)"
                    elif image_intent == "vision_clone":
                        ref_label = "[TARGET] Reference Screenshot for 1:1 Visual Replication"
                    else:
                        ref_label = "[INPUT] User Bug / Defect Report Evidence"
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
            single_context = f"Project Blueprint:\n{bp_str}\n\nCodebase Structural Manifest:\n{code_manifest}"
            single_content_parts = [
                {
                    "type": "text",
                    "text": (
                        CRITIC_PROMPT
                        .replace("{blueprint}", single_context)
                        .replace("{user_request}", user_request)
                        .replace("{palette_theme}", palette_theme_str)
                    )
                }
            ]
            if attached_images:
                for i, img in enumerate(attached_images, 1):
                    if is_redesign:
                        ref_label = "Target Design Reference (Visual Style Only)"
                    elif is_greenfield_reference:
                        ref_label = "Greenfield Reference Image (Domain Content & Inspiration)"
                    else:
                        ref_label = "User Attached Image"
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
                f"You are the Principal UI Critic for ForgeUI.\n"
                f"User's Latest Request: {user_request}\n\n"
                f"Active Theme from Blueprint: {palette_theme_str}\n\n"
                f"Blueprint:\n{bp_str}\n\n"
                f"Codebase Structural Manifest:\n{code_manifest}\n\n"
                f"Generated React Code:\n{code_preview}\n\n"
                f"Score completeness, visual craft, and interactivity/motion honestly (1-10) and list any missing_requirements. "
                f"REJECT if half-baked, stubbed, missing requested features/motion, or violating theme consistency ({palette_theme_str})."
            )
            evaluation = critic_model.invoke(text_critic_prompt)
        except Exception as text_err:
            print(f"Text critique failed: {text_err}, defaulting to approved.")
            evaluation = CriticEvaluation(is_approved=True, issues=[], repair_instructions="")

    # ── Deterministic Quality Floor & Objective DOM Telemetry Gate ──
    # Prevent rubber-stamping half-baked UIs, broken assets, overflow, or runtime console errors
    # while still respecting hard_cap / loop_detector so repairs never loop indefinitely.
    # On surgical `patch` turns, scope blocking gates strictly to the user's request + runtime/chart/asset regressions
    # so unrelated global audits (mobile overflow, pre-existing theme residue, untouched pages) stay advisory only.
    blocking_issues: list[str] = []
    advisory_notes: list[str] = []
    if evaluation:
        blocking_repairs: list[str] = []
        auto_tickets: list[RepairTicket] = []

        # 0. Layer 1 Deterministic Static Audit Gate (esbuild, missing MVP pages, dead links)
        if static_audit and isinstance(static_audit, dict):
            mvp_cov = static_audit.get("mvp_coverage") or {}
            enforce_global_pages = (not is_surgical_patch) or user_asked_nav_or_pages
            for mp in mvp_cov.get("missing_pages") or []:
                fpath = mp.get("file_path") or "src/pages/MissingPage.tsx"
                msg = f"Missing MVP page: {mp.get('component_name')} ({mp.get('path')}) at {fpath}"
                if enforce_global_pages:
                    blocking_issues.append(msg)
                    blocking_repairs.append(f"Create missing MVP page {fpath} for route {mp.get('path')} and mount it in src/App.tsx.")
                    auto_tickets.append(RepairTicket(
                        file_path=fpath,
                        ticket_type="missing_page",
                        severity="blocking",
                        description=f"Planned MVP page '{mp.get('component_name')}' ({mp.get('path')}) was not generated.",
                        exact_fix=f"Build complete page {fpath} implementing {mp.get('required_sections') or mp.get('purpose')} and wire route '{mp.get('path')}' in src/App.tsx.",
                    ))
                else:
                    advisory_notes.append(msg)
            for sp in mvp_cov.get("stub_pages") or []:
                fpath = sp.get("file_path") or "src/App.tsx"
                msg = f"Stub MVP page: {fpath} ({sp.get('path')}) has only {sp.get('lines')} lines"
                if enforce_global_pages:
                    blocking_issues.append(msg)
                    blocking_repairs.append(f"Expand stub page {fpath} into a full interactive view with rich domain content.")
                    auto_tickets.append(RepairTicket(
                        file_path=fpath,
                        ticket_type="missing_page",
                        severity="blocking",
                        description=f"Page {fpath} is a bare stub ({sp.get('lines')} lines).",
                        exact_fix=f"Rewrite {fpath} with full studio-grade UI, real domain cards/widgets, and working state.",
                    ))
                else:
                    advisory_notes.append(msg)
            for dl in (static_audit.get("route_graph") or {}).get("dead_links") or []:
                fpath = dl.get("file") or "src/App.tsx"
                target_path = dl.get("target") or "/"
                msg = f"Dead navigation link in {fpath} -> '{target_path}' (no matching <Route> in src/App.tsx)"
                if enforce_global_pages:
                    blocking_issues.append(msg)
                    blocking_repairs.append(f"Fix dead link '{target_path}' in {fpath}: either mount a real page at '{target_path}' in src/App.tsx or point the link to an existing mounted route.")
                    auto_tickets.append(RepairTicket(
                        file_path=fpath,
                        ticket_type="dead_link",
                        severity="blocking",
                        description=f"Navigation link to '{target_path}' has no matching <Route> in src/App.tsx.",
                        exact_fix=f"Build/mount route '{target_path}' in src/App.tsx or align the link in {fpath} to the exact mounted route path.",
                    ))
                else:
                    advisory_notes.append(msg)

            for nl in (static_audit.get("nested_layouts") or []):
                fpath = nl.get("file") or "src/pages/Settings.tsx"
                msg = f"Nested Layout defect in {fpath}: {nl.get('reason')}"
                if enforce_global_pages:
                    blocking_issues.append(msg)
                    blocking_repairs.append(
                        f"Remove the inner <Layout>/<TopBar>/<Sidebar> wrapper from {fpath} — src/App.tsx already wraps workspace routes inside <Layout />. Return only the page's own inner content so the page is not empty or double-headed."
                    )
                    auto_tickets.append(RepairTicket(
                        file_path=fpath,
                        ticket_type="layout",
                        severity="blocking",
                        description=nl.get("reason") or f"{fpath} wraps itself in <Layout> causing duplicate headers and empty content.",
                        exact_fix=f"Remove <Layout> import and wrapper JSX from {fpath}; return only the inner page content container.",
                    ))
                else:
                    advisory_notes.append(msg)

            # Layer 1 Theme Consistency Gate (token math + off-theme TSX residue)
            theme_audit = static_audit.get("theme_audit") or {}
            detected_mode = theme_audit.get("detected_mode") or "active"
            enforce_theme_gate = (not is_surgical_patch) or user_asked_theme_or_contrast
            for c_iss in (theme_audit.get("css_issues") or []):
                msg = f"Theme token defect: {c_iss}"
                if enforce_theme_gate:
                    blocking_issues.append(msg)
                    blocking_repairs.append(f"Fix CSS token in src/index.css: {c_iss}")
                    auto_tickets.append(RepairTicket(
                        file_path="src/index.css",
                        ticket_type="contrast",
                        severity="blocking",
                        description=c_iss,
                        exact_fix="Update `:root` space-separated RGB triplets in src/index.css with soft calibrated `--border` and WCAG AA `--foreground`/`--muted-foreground`.",
                    ))
                else:
                    advisory_notes.append(msg)
            for r_file, r_hits in list((theme_audit.get("residue_files") or {}).items())[:6]:
                hits_str = "; ".join(r_hits[:2])
                msg = f"Theme residue in {r_file} ({detected_mode} mode): {hits_str}"
                if enforce_theme_gate:
                    blocking_issues.append(msg)
                    blocking_repairs.append(
                        f"Clean off-theme residue in {r_file} for {detected_mode} mode ({hits_str}). "
                        f"Replace hardcoded dark/light classes with semantic tokens (`bg-card`, `text-foreground`, `text-muted-foreground`, `border-border`, `bg-success/15 text-success`, `bg-danger/15 text-danger`) and CSS-variable Recharts colors."
                    )
                    auto_tickets.append(RepairTicket(
                        file_path=r_file,
                        ticket_type="contrast",
                        severity="blocking",
                        description=f"Off-theme residue in {r_file} ({detected_mode} mode): {hits_str}",
                        exact_fix=f"Migrate hardcoded theme classes in {r_file} to semantic tokens (`bg-card`, `border-border`, `text-foreground`, `bg-success/15 text-success`, `bg-danger/15 text-danger`) matching {detected_mode} mode.",
                    ))
                else:
                    advisory_notes.append(msg)

        # 1. Enforce structured rubric floor (completeness / craft / interactivity / missing requirements)
        missing_reqs = [m for m in (getattr(evaluation, "missing_requirements", None) or []) if str(m).strip()]
        comp_score = getattr(evaluation, "completeness_score", 8)
        craft_score = getattr(evaluation, "visual_craft_score", 8)
        motion_score = getattr(evaluation, "interactivity_and_motion_score", 8)

        if missing_reqs:
            blocking_issues.extend([f"Missing requirement: {m}" for m in missing_reqs])
            blocking_repairs.append("Implement all missing requirements completely: " + "; ".join(missing_reqs))
        if not is_surgical_patch:
            if comp_score < 7:
                blocking_issues.append(f"Completeness score below bar ({comp_score}/10): UI appears incomplete or stubbed.")
                blocking_repairs.append("Expand sparse/stub sections with complete domain content and working UI matching the blueprint and user request.")
            if craft_score < 7:
                blocking_issues.append(f"Visual craft score below bar ({craft_score}/10): layout, contrast, or spacing needs polish.")
                blocking_repairs.append("Fix layout alignment, visual hierarchy, color contrast, and responsive spacing across desktop and mobile viewports.")
            if motion_score < 7:
                blocking_issues.append(f"Interactivity/motion score below bar ({motion_score}/10): controls or requested animations are under-implemented.")
                blocking_repairs.append("Wire interactive states/handlers and implement requested framer-motion transitions or custom SVG visuals.")

        # 2. Check forbidden 'ForgeUI' brand leak in generated UI
        if "BRAND LEAK DETECTED" in code_manifest:
            app_name = blueprint.get("app_name") or "the product"
            blocking_issues.append("Brand leak: internal platform name 'ForgeUI' appears in generated UI.")
            blocking_repairs.append(f"Replace every occurrence of 'ForgeUI' in visible UI text/titles with '{app_name}'.")

        # 3. Objective DOM & runtime telemetry checks
        if visual_evidence and isinstance(visual_evidence, dict):
            console_errs = [
                str(err) for err in (visual_evidence.get("console_errors") or [])
                if any(
                    tok in str(err)
                    for tok in (
                        "TypeError",
                        "ReferenceError",
                        "SyntaxError",
                        "Uncaught",
                        "RangeError",
                        "Error:",
                        "must be used inside",
                        "must be used within",
                        "render error",
                        "Minified React error",
                        "Maximum update depth",
                    )
                )
            ]
            if console_errs:
                blocking_issues.append(f"Runtime console error(s): {console_errs[0][:180]}")
                blocking_repairs.append(f"Fix runtime console error in source code: {console_errs[0][:220]}")

            for report in visual_evidence.get("dom_reports", []):
                # Deterministic Chart & Bar Visibility Gate (ALWAYS BLOCKING — even on surgical patches!)
                chart_issues = report.get("chart_issues") or []
                if chart_issues:
                    view_label = report.get("state", "viewport")
                    top_chart = chart_issues[:3]
                    blocking_issues.append(
                        f"Invisible/broken chart visualization ({view_label}): " + "; ".join(str(c) for c in top_chart)
                    )
                    blocking_repairs.append(
                        f"CRITICAL CHART VISIBILITY FIX ({view_label}): "
                        + "; ".join(str(c) for c in top_chart)
                        + ". NEVER pass bare `var(--chart-1)` as an inline style or Recharts fill/stroke when tokens in `src/index.css` are space-separated RGB triplets — ALWAYS wrap as `rgb(var(--chart-1))` or solid hex colors, and ensure `<ResponsiveContainer>` has an explicit numeric height."
                    )
                    chart_target = next(
                        (fp for fp in (state.get("affected_files") or []) if fp in current_files),
                        None,
                    ) or next(
                        (fp for fp in current_files if any(k in fp.lower() for k in ("chart", "dashboard", "mockup", "funnel", "analytics", "data.ts"))),
                        "src/App.tsx",
                    )
                    auto_tickets.append(RepairTicket(
                        file_path=chart_target,
                        ticket_type="visual_defect",
                        severity="blocking",
                        description=f"Chart bars/series rendered invisible/transparent: {top_chart[0]}",
                        exact_fix="Wrap all RGB-triplet CSS variables in `rgb(var(--chart-*))` (never bare `var(--chart-*)`), replace broken `${color}33` suffixes with `color-mix(...)` or valid rgba, and verify chart bars/series render with opaque visible colors.",
                    ))

                for bl in report.get("broken_logos", []):
                    issue_text = bl.get("issue") if isinstance(bl, dict) else str(bl)
                    bp_logo = blueprint.get("logo_url") or ""
                    blocking_issues.append(f"Broken brand logo image element: {issue_text}")
                    blocking_repairs.append(
                        f"Fix broken brand logo image ({issue_text}). Use verified logo URL \"{bp_logo}\" with an onError fallback or monogram badge."
                    )

                broken = report.get("broken_images", [])
                if broken:
                    if current_visual_attempts < 2:
                        blocking_issues.append(f"Broken image assets ({len(broken)} failed to load)")
                        blocking_repairs.append("Replace broken <img> sources with verified URLs, inline SVG illustrations, or styled monogram fallbacks with onError handlers.")
                    else:
                        advisory_notes.append(f"Image assets failed to load: {len(broken)} items")

                dup_imgs = report.get("duplicate_image_issues") or []
                if dup_imgs:
                    user_asked_images = any(k in _req_lower for k in ("image", "photo", "picture", "visual", "card", "illustration"))
                    if (not is_surgical_patch or user_asked_images) and current_visual_attempts < 2:
                        blocking_issues.append(f"Duplicate card imagery: {dup_imgs[0]}")
                        blocking_repairs.append(
                            f"Fix duplicate card images ({dup_imgs[0]}). Map EVERY distinct feature/case-study card to its own UNIQUE URL from the VERIFIED VISUAL ASSET MANIFEST (never reuse one image across sibling cards; if there are more cards than photos, use structured UI/metric cards for extras)."
                        )
                        dup_target = next(
                            (fp for fp in current_files if fp.endswith("src/lib/data.ts")),
                            None,
                        ) or next(
                            (fp for fp in current_files if "landing" in fp.lower() or "feature" in fp.lower()),
                            "src/App.tsx",
                        )
                        auto_tickets.append(RepairTicket(
                            file_path=dup_target,
                            ticket_type="visual_defect",
                            severity="blocking",
                            description=dup_imgs[0],
                            exact_fix="Assign each card a distinct unused URL from the VERIFIED VISUAL ASSET MANIFEST matching its label; never repeat the same photo across sibling cards.",
                        ))
                    else:
                        advisory_notes.append(f"Duplicate card image note: {dup_imgs[0]}")

                if "mobile" in report.get("state", "").lower() and report.get("has_horizontal_page_overflow"):
                    if (not is_surgical_patch or user_asked_mobile) and current_visual_attempts < 2:
                        blocking_issues.append("Mobile viewport (375px) has horizontal page overflow")
                        blocking_repairs.append("Use overflow-x-clip on root/sections and fix wide fixed-width elements or grids so 375px mobile has zero horizontal overflow.")
                    else:
                        advisory_notes.append("Mobile layout has horizontal page overflow")

                dup_shells = report.get("duplicate_shell_issues") or []
                if dup_shells:
                    blocking_issues.append(f"Duplicate navigation shell: {dup_shells[0]}")
                    blocking_repairs.append(
                        f"Remove duplicate nested outer sidebar/brand header ({dup_shells[0]}). Render child/detail views directly inside the app's single outer layout shell with breadcrumbs and a Back button."
                    )

                # Deterministic pixel-sampled WCAG contrast audit gate ($0 extra LLM cost)
                # Severe (<3.0:1 regular, <2.5:1 large) blocks & triggers repair; 3.0-4.5:1 muted controls stay advisory.
                # On surgical patches unrelated to theme/contrast, demote to advisory so we don't rewrite untouched UI.
                contrast_audit = report.get("contrast_audit") or {}
                contrast_failures = [
                    f for f in (contrast_audit.get("failures") or [])
                    if isinstance(f, dict) and f.get("severe")
                ]
                if contrast_failures:
                    view_label = report.get("state", "viewport")
                    top_fails = contrast_failures[:4]
                    summary_items = [
                        f"<{f.get('tag')}> \"{f.get('text', '')[:40]}\" has {f.get('ratio')}:1 contrast (needs >={f.get('required')}:1; text {f.get('fg')} over rendered bg {f.get('bg')})"
                        for f in top_fails
                    ]
                    if (not is_surgical_patch) or user_asked_theme_or_contrast:
                        blocking_issues.append(
                            f"WCAG Contrast Failure ({view_label}, {len(contrast_failures)} element(s)): " + "; ".join(summary_items)
                        )
                        blocking_repairs.append(
                            f"CRITICAL VISIBILITY FIX ({view_label}): Fix low-contrast text measured directly from rendered pixels — "
                            + "; ".join(summary_items)
                            + ". Ensure dark text sits ONLY on light surfaces (e.g. pale backgrounds or high-opacity light cards), and light/white text sits ONLY on dark surfaces so every text element achieves >=4.5:1 WCAG contrast."
                        )
                    else:
                        advisory_notes.append(f"Pre-existing contrast note ({view_label}): {summary_items[0]}")
                advisory_contrast = [
                    f for f in (contrast_audit.get("advisory_failures") or [])
                    if isinstance(f, dict)
                ]
                if advisory_contrast:
                    view_label = report.get("state", "viewport")
                    top_adv = advisory_contrast[0]
                    advisory_notes.append(
                        f"Optional contrast polish ({view_label}): <{top_adv.get('tag')}> \"{top_adv.get('text', '')[:32]}\" ({top_adv.get('ratio')}:1)"
                    )

                wraps = report.get("awkward_nav_wraps", [])
                if wraps:
                    advisory_notes.append("Nav links wrap across multiple lines")

                # Layer 2 Geometry & axe-core Gates (global layout quality; advisory on surgical patches)
                geo = report.get("geometry_audit") or {}
                if geo and not is_surgical_patch:
                    view_label = report.get("state", "view")
                    blank_boxes = geo.get("blank_boxes") or []
                    if len(blank_boxes) >= 2:
                        blocking_issues.append(
                            f"Plain empty cover boxes on {view_label}: {len(blank_boxes)} large colored/gradient rectangle(s) contain zero text, icons, or artwork."
                        )
                        blocking_repairs.append(
                            f"Enrich empty cover rectangles on {view_label} with category badges, icons, structured SVG patterns, or metadata overlays so cards never look like blank colored blocks."
                        )
                    if view_label == "initial_desktop" and (geo.get("overlapping_popovers") or []):
                        pop = geo["overlapping_popovers"][0]
                        blocking_issues.append(
                            f"Floating popover stuck open on initial load over page content ('{pop.get('text', '')[:50]}')."
                        )
                        blocking_repairs.append(
                            "Initialize notification/dropdown/menu popover states to `false` (closed by default) so they never float open over dashboard content on initial load."
                        )
                        auto_tickets.append(RepairTicket(
                            file_path="src/components/Layout.tsx",
                            ticket_type="layout",
                            severity="blocking",
                            description="Notification/dropdown popover opens by default and overlaps content.",
                            exact_fix="Ensure dropdown/notification popover state initializes to false (`useState(false)`) and toggles cleanly on click.",
                        ))
                    if geo.get("is_thin_stub") and "login" not in view_label.lower():
                        blocking_issues.append(
                            f"Stub/empty screen on {view_label} ({geo.get('word_count', 0)} words, {geo.get('interactive_controls', 0)} controls)."
                        )
                        blocking_repairs.append(f"Build full interactive domain content on {view_label} instead of an empty stub.")
                    if (geo.get("harsh_borders_count") or 0) >= 3:
                        blocking_issues.append(
                            f"Harsh dark/black card borders on light surface ({view_label}: {geo['harsh_borders_count']} container(s))."
                        )
                        blocking_repairs.append(
                            "Replace harsh dark/black borders on light cards and tables with soft subtle borders (`--border: 226 232 240` in `src/index.css` and `border-border` in TSX)."
                        )
                        auto_tickets.append(RepairTicket(
                            file_path="src/index.css",
                            ticket_type="visual_defect",
                            severity="blocking",
                            description=f"Harsh dark/black wireframe borders rendered on {geo['harsh_borders_count']} light-mode containers.",
                            exact_fix="Set `--border: 226 232 240;` in `src/index.css` and replace any `border-black`/`border-slate-900` classes with `border-border`.",
                        ))

                axe = report.get("axe_audit") or {}
                if axe.get("critical_count", 0) > 0:
                    sample = "; ".join(f"{v['id']} ({v['nodes_count']}x)" for v in (axe.get("violations") or [])[:3])
                    advisory_notes.append(f"axe-core critical accessibility check on {report.get('state')}: {sample}")

            if (not is_surgical_patch) or user_asked_nav_or_pages:
                for dead_label in (visual_evidence.get("dead_nav_clicks") or []):
                    blocking_issues.append(f"Dead navigation click: clicking '{dead_label}' did not change route or view.")
                    blocking_repairs.append(
                        f"Wire '{dead_label}' navigation link to a real page and matching `<Route>` in src/App.tsx so clicking it opens a dedicated working screen."
                    )
                    auto_tickets.append(RepairTicket(
                        file_path="src/App.tsx",
                        ticket_type="dead_link",
                        severity="blocking",
                        description=f"Clicking nav item '{dead_label}' had no effect.",
                        exact_fix=f"Create and mount a dedicated route/page for '{dead_label}' in src/App.tsx and match its `to` path in the sidebar/navbar.",
                    ))

                # Multi-page app must actually render its navigation shell (never 0 nav links!)
                mvp_nav_expected = [p for p in (blueprint.get("mvp_pages") or []) if isinstance(p, dict) and p.get("nav_label")]
                if len(mvp_nav_expected) >= 3 and visual_evidence.get("nav_links_found", 0) == 0:
                    blocking_issues.append(
                        f"Missing navigation sidebar/header: 0 navigation links rendered for a {len(mvp_nav_expected)}-page app."
                    )
                    blocking_repairs.append(
                        "Ensure src/components/Layout.tsx renders all top-level `<NavLink>` items and is mounted in src/App.tsx wrapping workspace routes."
                    )
                    auto_tickets.append(RepairTicket(
                        file_path="src/components/Layout.tsx",
                        ticket_type="layout",
                        severity="blocking",
                        description="App has 0 rendered navigation links despite multiple MVP pages.",
                        exact_fix="Add/mount src/components/Layout.tsx with <NavLink> items for all top-level routes and <Outlet />.",
                    ))

        if auto_tickets:
            existing_tickets = list(getattr(evaluation, "repair_tickets", None) or [])
            seen_t = {(t.file_path, t.ticket_type, t.description[:40]) for t in existing_tickets}
            for t in auto_tickets:
                key = (t.file_path, t.ticket_type, t.description[:40])
                if key not in seen_t:
                    existing_tickets.append(t)
                    seen_t.add(key)
            evaluation.repair_tickets = existing_tickets

        if blocking_issues:
            print(
                f"[visual_critic] Quality gate rejected output "
                f"(scores: completeness={comp_score}, craft={craft_score}, motion={motion_score}, "
                f"blocking={len(blocking_issues)}): {blocking_issues[:3]}"
            )
            evaluation.is_approved = False
            existing_set = set(evaluation.issues)
            evaluation.issues = [i for i in blocking_issues if i not in existing_set] + list(evaluation.issues)
            extra_repairs = "\n".join(r for r in blocking_repairs if r not in (evaluation.repair_instructions or ""))
            if extra_repairs:
                evaluation.repair_instructions = (
                    f"{evaluation.repair_instructions}\n{extra_repairs}".strip()
                    if evaluation.repair_instructions
                    else extra_repairs
                )
        elif evaluation.is_approved and advisory_notes:
            print(f"[visual_critic] App passed quality gate (scores: {comp_score}/{craft_score}/{motion_score}). Advisory notes: {advisory_notes}")
        elif evaluation.is_approved:
            print(f"[visual_critic] Approved (scores: completeness={comp_score}, craft={craft_score}, motion={motion_score}).")

    if evaluation and evaluation.is_approved:
        critique_payload = evaluation.model_dump()
        critique_payload["advisory_notes"] = advisory_notes
        critique_payload["unresolved_issues"] = []
        critique_payload["polish_suggestion"] = _build_polish_suggestion([], advisory_notes)
        critique_payload["stepper_message"] = (
            "Requested update verified in live preview."
            if is_surgical_patch
            else "Design verified across all routes and viewports."
        )
        critique_payload["stepper_status"] = "completed"
        return Command(
            goto="summary",
            update={
                **_sync_blueprint_after_redesign(state),
                "critique": critique_payload,
                "status": "completed",
            },
        )

    # Not approved — visual/completeness issue → uses dedicated `visual_attempts` (independent of syntax_attempts!)
    next_visual = current_visual_attempts + 1
    attempts = current_repair_attempts + 1
    prev_issues = previous_critique.get("issues", []) if isinstance(previous_critique, dict) else []
    prev_instructions = previous_critique.get("repair_instructions", "") if isinstance(previous_critique, dict) else ""

    loop_state = detect_loop(
        current_issues=evaluation.issues,
        current_repair_instructions=evaluation.repair_instructions,
        previous_issues=prev_issues,
        previous_repair_instructions=prev_instructions,
        attempt=next_visual,
        soft_cap=soft_cap,
        hard_cap=visual_hard_cap,
    )

    if loop_state in (LoopState.STUCK, LoopState.HARD_CAP):
        reason = "repeated similar issues (stuck)" if loop_state == LoopState.STUCK else f"visual hard cap ({visual_hard_cap}) reached"
        print(f"[visual_critic] Concluding visual repair: {reason}. Keeping the latest rendered prototype.")
        recovery_files = _restore_repair_snapshot(state) if render_error else {}
        critique_payload = evaluation.model_dump()
        critique_payload["advisory_notes"] = advisory_notes
        unresolved = list(blocking_issues) if blocking_issues else list(evaluation.issues or [])
        critique_payload["unresolved_issues"] = unresolved
        polish_chip = _build_polish_suggestion(evaluation.issues or [], advisory_notes)
        critique_payload["polish_suggestion"] = polish_chip
        if is_surgical_patch and unresolved:
            critique_payload["stepper_message"] = "Verification paused — requested fix could not be fully confirmed."
            critique_payload["stepper_status"] = "warning"
        elif _has_severe_unresolved_issue(blocking_issues) or any("chart" in str(x).lower() for x in unresolved):
            critique_payload["stepper_message"] = "Preview ready — 1 optional polish action available below."
            critique_payload["stepper_status"] = "warning"
        else:
            critique_payload["stepper_message"] = "Visual verification complete — prototype ready for preview."
            critique_payload["stepper_status"] = "completed"
        return Command(
            goto="summary",
            update={
                **_sync_blueprint_after_redesign(state),
                **recovery_files,
                "static_audit": static_audit,
                "critique": critique_payload,
                "status": "completed",
            },
        )

    files = state.get("generated_files") or {}
    if not files:
        print(f"[visual_critic] No files to edit (visual attempt {next_visual}/{visual_hard_cap}).")
        critique_payload = evaluation.model_dump()
        critique_payload["stepper_message"] = "Visual verification complete — prototype ready for preview."
        critique_payload["stepper_status"] = "completed"
        return Command(goto="summary", update={"critique": critique_payload, "status": "completed"})

    target = _repair_target(evaluation.repair_instructions, evaluation.issues or [], files, state.get("affected_files") or [])
    evaluation.repair_instructions = f"FILE: {target}\n{evaluation.repair_instructions}"
    critique_payload = evaluation.model_dump()
    critique_payload["advisory_notes"] = advisory_notes
    critique_payload["stepper_message"] = _summarize_issues_for_stepper(evaluation.issues or [], "visual_refiner")
    critique_payload["stepper_status"] = "repairing"
    use_agent_repair = (os.getenv("FORGE_AGENT_MODE", "true") or "true").strip().lower() not in ("0", "false", "no", "off")
    visual_repair_node = "builder_agent" if use_agent_repair else "visual_refiner"
    print(f"[visual_critic] Visual defect detected. Routing to {visual_repair_node} for {target} (visual attempt {next_visual}/{visual_hard_cap - 1}).")
    return Command(
        goto=visual_repair_node,
        update={
            **_snapshot_files(state),
            "previous_critique": critique_payload,
            "critique": critique_payload,
            "static_audit": static_audit,
            "visual_attempts": next_visual,
            "repair_attempts": attempts,
            "status": "repairing",
        }
    )
