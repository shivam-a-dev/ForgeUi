# renderer/qa_agent.py
"""
LLM-in-the-Loop QA Browser Agent for ForgeUI.

Empowers an LLM with browser tools to autonomously inspect, click, and verify
rendered prototypes, reporting findings naturally without brittle regexes or manual math formulas.
"""

import json
import time
from typing import Any

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from models import reasoning_model
from prompts import QA_AGENT_PROMPT
from .browser_agent import BrowserAgent

# Maximum tool-call iterations and wall-clock budget to keep QA fast and crisp
MAX_QA_ITERATIONS = 6
MAX_QA_WALL_SECONDS = 45.0


def _build_qa_tools(agent: BrowserAgent) -> list:
    """
    Build LangChain tools that wrap BrowserAgent methods.
    Each tool gives the LLM one browser capability.
    """

    @tool
    def take_screenshot(name: str = "screenshot") -> str:
        """Capture a screenshot of the current page state. Use descriptive names
        like 'initial_state', 'after_click_analytics', 'mobile_view'."""
        try:
            agent.screenshot(name)
            return f"Screenshot '{name}' captured successfully. ({len(agent.screenshots)} total screenshots)"
        except Exception as e:
            return f"Screenshot failed: {e}"

    @tool
    def click_element(selector_or_text: str) -> str:
        """Click an element on the page using a CSS selector or visible text (e.g. 'text=Analytics')."""
        try:
            result = agent.click(selector_or_text, wait_ms=600)
            render_err = agent.get_render_error()
            if render_err:
                agent.screenshot("error_after_click")
                return f"CRITICAL RUNTIME ERROR occurred after clicking '{selector_or_text}': {render_err}"
            return result
        except Exception as e:
            return f"Click failed on '{selector_or_text}': {e}"

    @tool
    def type_text(selector: str, text: str) -> str:
        """Type text into an input field (e.g. 'input[placeholder*=Search]')."""
        try:
            return agent.type_text(selector, text, label=f"Typing into {selector[:20]}")
        except Exception as e:
            return f"Type failed: {e}"


    @tool
    def inspect_page() -> str:
        """Inspect the current page DOM structure: visible headings, nav links, broken images, and overflow issues."""
        try:
            dom = agent.inspect_dom()
            summary = {
                "headings": dom.get("visible_headings", [])[:10],
                "nav_links": [
                    {"text": l["text"], "selector": l["selector"]}
                    for l in dom.get("nav_links", [])[:15]
                ],
                "theme_toggles": dom.get("theme_toggles", []),
                "broken_images": dom.get("broken_images", []),
                "broken_logos": dom.get("broken_logos", []),
                "awkward_nav_wraps": dom.get("awkward_nav_wraps", []),
                "empty_containers": dom.get("empty_containers", 0),
                "overflow_issues": dom.get("overflow_issues", 0),
            }
            return json.dumps(summary, indent=2)
        except Exception as e:
            return f"DOM inspection failed: {e}"

    @tool
    def get_visual_state() -> str:
        """Get the current visual/theme state of the page (computed background colors, dark mode class)."""
        target = agent.get_target_frame()
        try:
            snapshot = target.evaluate(
                """() => {
                    const body = document.body;
                    const root = document.getElementById('root') || body;
                    const appWrapper = root.firstElementChild || root;
                    const sidebar = document.querySelector('aside, nav, [class*="sidebar"], [class*="Sidebar"]');
                    const appBg = window.getComputedStyle(appWrapper).backgroundColor || window.getComputedStyle(body).backgroundColor;

                    return {
                        appBackground: appBg,
                        bodyColor: window.getComputedStyle(appWrapper).color || window.getComputedStyle(body).color,
                        sidebarBackground: sidebar ? window.getComputedStyle(sidebar).backgroundColor : null,
                        hasDarkClass: document.documentElement.classList.contains('dark') || Boolean(document.querySelector('.dark')),
                        title: document.title,
                    };
                }"""
            )
            return json.dumps(snapshot, indent=2)
        except Exception as e:
            return f"Visual state check failed: {e}"

    @tool
    def check_responsive(width: int = 375) -> str:
        """Resize the viewport to test responsive behavior (375=mobile, 768=tablet, 1280=desktop). Default is 375 for mobile inspection."""
        try:
            height = 812 if width <= 450 else 800
            agent.page.set_viewport_size({"width": width, "height": height})
            agent.page.wait_for_timeout(500)
            return f"Viewport resized to {width}x{height}. You can now inspect_page() or take_screenshot('mobile_view')."
        except Exception as e:
            return f"Resize failed: {e}"

    @tool
    def scroll_page(percent: int = 45) -> str:
        """Scroll the page to a percentage of its scrollable height (0=top, 45=mid-page, 85=bottom) to test scroll-linked animations and below-the-fold sections."""
        info = agent.scroll_page(percent=percent, wait_ms=550)
        return json.dumps(info, indent=2)

    @tool
    def finish_qa(
        issues_found: list[str],
        test_summary: str,
    ) -> str:
        """Call this when you have completed testing.
        Provide a list of issues found (empty if none) and a concise summary."""
        return f"QA_COMPLETE|{json.dumps({'issues': issues_found, 'summary': test_summary})}"

    return [
        take_screenshot,
        click_element,
        type_text,
        scroll_page,
        inspect_page,
        get_visual_state,
        check_responsive,
        finish_qa,
    ]


def run_qa_agent(
    agent: BrowserAgent,
    server_url: str,
    user_request: str = "",
    blueprint: dict | None = None,
    repair_instructions: str = "",
    is_revision: bool = False,
) -> dict:
    """
    Run the LLM QA agent against the live preview in the browser.
    The agent observes the interface, reasons about what to test, interacts, and reports findings.
    """
    agent.start_screencast()
    try:
        return _execute_qa_agent(
            agent=agent,
            server_url=server_url,
            user_request=user_request,
            blueprint=blueprint,
            repair_instructions=repair_instructions,
            is_revision=is_revision,
        )
    finally:
        agent.stop_screencast()


def _execute_qa_agent(
    agent: BrowserAgent,
    server_url: str,
    user_request: str = "",
    blueprint: dict | None = None,
    repair_instructions: str = "",
    is_revision: bool = False,
) -> dict:
    # Step 1: Navigate to the preview
    agent.navigate(server_url)
    agent.inject_visual_cursor()
    render_error = agent.get_render_error()

    if render_error:
        agent.screenshot("error_state")
        return {
            "render_error": render_error,
            "screenshots": agent.screenshots,
            "dom_reports": [],
            "console_errors": agent.console_errors,
            "nav_links_found": 0,
            "qa_summary": f"Render error: {render_error}",
        }


    # A follow-up screenshots the changed screen after the agent opens it.
    # A first build captures the new app on desktop, mid-scroll (if vertically scrollable), and mobile.
    scoped_follow_up = "FOLLOW_UP_SCOPE:" in (user_request or "")
    wants_scroll_check = any(
        kw in (user_request or "").lower()
        for kw in ("scroll", "dive", "parallax", "sticky", "float", "swim", "section")
    )
    dom_reports = []
    if not scoped_follow_up or wants_scroll_check:
        initial_shot = agent.screenshot("initial_state")
        # Deterministic pixel-sampling WCAG contrast audit on initial desktop viewport ($0 LLM cost)
        try:
            initial_contrast = agent.audit_pixel_contrast(initial_shot.get("b64", ""))
            if initial_contrast.get("checked_count", 0) > 0:
                dom_reports.append({
                    "state": "baseline_desktop_contrast",
                    "contrast_audit": initial_contrast,
                })
                if initial_contrast.get("severe_count", 0) > 0:
                    print(f"[QAAgent] Desktop WCAG contrast audit flagged {initial_contrast['severe_count']} low-contrast element(s).")
        except Exception as c_err:
            print(f"[QAAgent] Desktop contrast audit note: {c_err}")

        # Capture a real mid-scroll state when the page has vertical scroll depth
        try:
            scroll_info = agent.scroll_page(percent=45, wait_ms=650)
            if scroll_info.get("maxScroll", 0) >= 250 and scroll_info.get("scrollY", 0) > 50:
                mid_shot = agent.screenshot("scroll_mid_page")
                mid_contrast = agent.audit_pixel_contrast(mid_shot.get("b64", ""))
                dom_reports.append({
                    "state": "baseline_scroll_45pct",
                    "scroll_audit": scroll_info,
                    "contrast_audit": mid_contrast,
                })
                if mid_contrast.get("severe_count", 0) > 0:
                    print(f"[QAAgent] Mid-scroll WCAG contrast audit flagged {mid_contrast['severe_count']} low-contrast element(s).")
            agent.scroll_page(percent=0, wait_ms=300)
        except Exception as scroll_err:
            print(f"[QAAgent] Baseline scroll capture note: {scroll_err}")
    if not scoped_follow_up:
        try:
            agent.page.set_viewport_size({"width": 375, "height": 812})
            agent.page.wait_for_timeout(400)
            agent.screenshot("mobile_viewport")
            mobile_dom = agent.inspect_dom()
            dom_reports.append({
                "state": "baseline_mobile_375x812",
                "mobile_audit": {
                    "viewport": "375x812",
                    "overflow_issues": mobile_dom.get("overflow_issues", 0),
                    "has_horizontal_page_overflow": mobile_dom.get("has_horizontal_page_overflow", False),
                },
                **mobile_dom,
            })
        except Exception as mobile_err:
            print(f"[QAAgent] Baseline mobile capture note: {mobile_err}")
        finally:
            try:
                agent.page.set_viewport_size({"width": 1280, "height": 800})
                agent.page.wait_for_timeout(300)
            except Exception:
                pass

    # Step 2: Build tools and context
    tools = _build_qa_tools(agent)
    qa_model = reasoning_model.bind_tools(tools)

    bp_summary = ""
    if blueprint:
        bp_summary = (
            f"App Name: {blueprint.get('app_name', 'Unknown')}\n"
            f"Theme: {blueprint.get('palette_theme', 'Unknown')}\n"
            f"Features: {blueprint.get('core_features', [])[:5]}"
        )

    mode_guidance = (
        "You are checking one follow-up change.\n"
        "Open only the screen that change affects, take one screenshot of it, and finish.\n"
        "Do not open other pages."
    ) if scoped_follow_up else (
        f"You are testing a newly generated UI prototype.\n"
        f"Verify the user's requested features ('{user_request}'), test key interactive controls, and verify desktop and mobile responsive layout."
    )

    system_msg = SystemMessage(content=QA_AGENT_PROMPT)
    context_parts = [
        "You are now testing a live rendered UI in the browser.",
        "",
        mode_guidance,
        "",
        f"USER REQUEST: {user_request}" if user_request else "",
        f"\nBLUEPRINT:\n{bp_summary}" if bp_summary else "",
        f"\nREPAIR INSTRUCTIONS:\n{repair_instructions}" if repair_instructions else "",
        "",
        "Instructions:",
        *(
            [
                "1. Open only the screen named in FOLLOW_UP_SCOPE.",
                "2. Call `take_screenshot` once for that screen.",
                "3. Call `finish_qa()` with what you saw on that screen.",
            ]
            if scoped_follow_up
            else [
                "1. Desktop (1280x800) and Mobile (375x812) baseline screenshots have already been captured.",
                "2. Start by calling `inspect_page()` to understand the structure.",
                "3. Test relevant interactions based on the user request (e.g. click_element, type_text, or check_responsive).",
                "4. Check for any broken layout, overlapping elements, unstacked mobile columns, or errors.",
                "5. Call `finish_qa()` with any issues found and your summary.",
            ]
        ),
    ]
    user_msg = HumanMessage(content="\n".join(context_parts))
    messages = [system_msg, user_msg]

    # Step 3: Tool-calling loop
    qa_issues = []
    qa_summary = "QA completed"
    iterations = 0
    qa_finished = False

    print(f"[QAAgent] Starting QA audit for: '{user_request[:50]}' (max {MAX_QA_ITERATIONS} iterations)...")

    iteration_cap = 4 if scoped_follow_up else MAX_QA_ITERATIONS
    qa_started_at = time.time()
    while iterations < iteration_cap and not qa_finished:
        if time.time() - qa_started_at > MAX_QA_WALL_SECONDS:
            print(f"[QAAgent] Wall-clock budget ({MAX_QA_WALL_SECONDS:.0f}s) reached at iteration {iterations}. Ending audit.")
            break
        iterations += 1

        try:
            response = qa_model.invoke(messages)
        except Exception as e:
            print(f"[QAAgent] LLM call failed at iteration {iterations}: {e}")
            break

        messages.append(response)

        if not response.tool_calls:
            print(f"[QAAgent] No tool calls returned at iteration {iterations}. Ending audit.")
            break

        for tc in response.tool_calls:
            tool_name = tc["name"]
            tool_args = tc["args"]
            selected_tool = next((t for t in tools if t.name == tool_name), None)

            if not selected_tool:
                continue

            try:
                result = selected_tool.invoke(tool_args)
            except Exception as e:
                result = f"Tool execution error: {e}"

            messages.append(ToolMessage(content=str(result), tool_call_id=tc["id"]))

            if tool_name == "finish_qa" and isinstance(result, str) and result.startswith("QA_COMPLETE|"):
                try:
                    payload = json.loads(result.split("|", 1)[1])
                    qa_issues = payload.get("issues", [])
                    qa_summary = payload.get("summary", "QA completed")
                except Exception:
                    pass
                print(f"[QAAgent] QA finished at iteration {iterations}: {qa_summary} (issues: {len(qa_issues)})")
                qa_finished = True
                break

            if tool_name == "inspect_page" and isinstance(result, str):
                try:
                    dom_data = json.loads(result)
                    dom_reports.append({
                        "state": f"qa_inspect_{iterations}",
                        **{k: dom_data[k] for k in dom_data if k in (
                            "headings", "broken_images", "broken_logos", "awkward_nav_wraps",
                            "empty_containers", "overflow_issues", "theme_toggles"
                        )},
                    })
                except Exception:
                    pass

    # Reset viewport to desktop standard
    try:
        agent.page.set_viewport_size({"width": 1280, "height": 800})
    except Exception:
        pass

    # Fallback initial screenshot if none were taken
    if not agent.screenshots:
        try:
            agent.screenshot("default_state")
        except Exception:
            pass

    return {
        "render_error": agent.get_render_error(),
        "screenshots": agent.screenshots,
        "dom_reports": dom_reports,
        "console_errors": agent.console_errors,
        "nav_links_found": len(dom_reports[-1].get("nav_links", [])) if dom_reports else 0,
        "qa_summary": qa_summary,
        "qa_issues": qa_issues,
    }
