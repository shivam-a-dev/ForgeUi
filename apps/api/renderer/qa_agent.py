# renderer/qa_agent.py
"""
Layer 2 Critic — Full-Route Deterministic Playwright Crawler + axe-core + Geometry Engine.

Runs with $0 LLM cost (~8-14s) while streaming live CDP frames:
  1. Immediate render/runtime error detection
  2. Desktop 1280x800 audit: initial screenshot, DOM inspection, pixel WCAG contrast,
     vendored `axe-core` WCAG 2.1 AA check, and UI geometry audit (blank boxes, floating popovers, stubs)
  3. Auth-gate step-through if initial route opens on a login screen
  4. Full-Route Crawler: clicks ALL primary navigation links (up to 6) + verifies any remaining
     static blueprint routes, flagging DEAD NAV CLICKS (clicks that change neither hash nor heading),
     duplicate sidebars, broken assets, blank boxes, and sub-page WCAG contrast
  5. List -> Detail interaction probe: clicks 1 nested item card (`#/courses/:id`, etc.) to verify
     detail workspace navigation and single-shell integrity
  6. Mid-scroll (45%) screenshot & contrast audit for scrollable pages + Mobile (375x812) overflow check
"""

import re
import time
from .browser_agent import BrowserAgent


_SKIP_NAV_KEYWORDS = (
    "sign out",
    "log out",
    "logout",
    "sign in",
    "log in",
    "login",
    "sign up",
    "signup",
    "register",
    "get started",
    "start free",
    "try free",
    "upgrade",
    "delete",
    "remove",
    "close",
    "menu",
    "toggle",
    "theme",
    "dark mode",
    "light mode",
    "notifications",
    "back to",
)

_HOME_NAV_LABELS = {"overview", "dashboard", "home", "index"}


def _slugify(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (label or "view").lower()).strip("_")
    return slug[:28] or "view"


def _select_nav_targets(nav_links: list[dict], max_targets: int = 6) -> tuple[list[dict], dict | None]:
    """
    Collect ALL distinct top-level navigation links (up to `max_targets`) so Layer 2 crawls
    every real MVP screen rather than stopping at 2.
    """
    seen: set[str] = set()
    secondary: list[dict] = []
    home_link: dict | None = None

    for link in nav_links or []:
        text = (link.get("text") or "").strip()
        selector = (link.get("selector") or "").strip()
        if not text or not selector or len(text) > 32:
            continue
        low = text.lower()
        if low in seen:
            continue
        seen.add(low)

        if low in _HOME_NAV_LABELS:
            if home_link is None:
                home_link = {"text": text, "selector": selector}
            continue

        if any(kw in low for kw in _SKIP_NAV_KEYWORDS):
            continue

        secondary.append({"text": text, "selector": selector})
        if len(secondary) >= max_targets:
            break

    return secondary, home_link


_GENERIC_NAV_WORDS = {
    "page", "view", "list", "main", "panel", "screen", "section", "menu", "item", "tab", "workspace",
}


def _find_scoped_targets(
    nav_links: list[dict],
    user_request: str,
    repair_instructions: str = "",
    max_targets: int = 2,
) -> list[dict]:
    """
    For narrow 1-2 file patches, locate the specific nav link(s) matching the request,
    changed file paths (e.g. `src/pages/Settings.tsx`), or critic repair instructions.
    """
    search_text = f"{user_request or ''}\n{repair_instructions or ''}".lower()
    if not search_text.strip():
        return []

    scored: list[tuple[int, dict]] = []
    seen: set[str] = set()
    for link in nav_links or []:
        text = (link.get("text") or "").strip()
        selector = (link.get("selector") or "").strip()
        href = (link.get("href") or "").strip().lower()
        if not text or not selector or len(text) > 32:
            continue
        low = text.lower()
        if low in seen or low in _HOME_NAV_LABELS or any(kw in low for kw in _SKIP_NAV_KEYWORDS):
            continue
        seen.add(low)

        score = 0
        # 1. Exact full label match (highest priority)
        if len(low) >= 4 and low in search_text:
            score = max(score, 3)
        # 2. Route/href segment match (e.g., href="#/settings" -> "settings" in "src/pages/settings.tsx")
        if href:
            href_seg = re.sub(r"^[#/]+", "", href).split("/")[0].split("?")[0].strip()
            if len(href_seg) >= 4 and href_seg in search_text:
                score = max(score, 2)
        # 3. Meaningful word match for multi-word labels (e.g., "Workspace Settings" -> "settings")
        if score == 0:
            words = [w for w in re.findall(r"[a-z0-9]+", low) if len(w) >= 4 and w not in _GENERIC_NAV_WORDS]
            if any(w in search_text for w in words):
                score = 1

        if score > 0:
            scored.append((score, {"text": text, "selector": selector}))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:max_targets]]


def _find_scoped_target(nav_links: list[dict], user_request: str, repair_instructions: str = "") -> dict | None:
    """Backward-compatible single-target helper."""
    matches = _find_scoped_targets(nav_links, user_request, repair_instructions, max_targets=1)
    return matches[0] if matches else None


def _return_to_initial_view(agent: BrowserAgent, initial_hash: str, home_link: dict | None) -> None:
    """Return to the initial route cleanly after crawling all sub-pages."""
    target = agent.get_target_frame()
    try:
        current_hash = target.evaluate("() => window.location.hash || ''")
        if current_hash != initial_hash:
            target_hash = initial_hash if initial_hash else "#/"
            target.evaluate("(h) => { window.location.hash = h; }", target_hash)
            agent.page.wait_for_timeout(350)
            return
    except Exception:
        pass

    if home_link:
        try:
            agent.click(home_link["selector"], wait_ms=350, label=f"Returning to {home_link['text']}")
        except Exception:
            pass


def _record_geometry_issues(label: str, geo: dict, qa_issues: list[str], is_initial: bool = False) -> None:
    blank_boxes = geo.get("blank_boxes") or []
    if len(blank_boxes) >= 2:
        qa_issues.append(
            f"Plain empty cover boxes on '{label}': {len(blank_boxes)} large colored/gradient container(s) have zero text, icon, or artwork inside."
        )
    if is_initial:
        popovers = geo.get("overlapping_popovers") or []
        if popovers:
            sample = popovers[0].get("text", "")[:50]
            qa_issues.append(
                f"Floating popover stuck open on initial load over content ('{sample}...'). Keep dropdowns/notifications closed by default."
            )
    if geo.get("is_thin_stub"):
        qa_issues.append(
            f"Page '{label}' looks like an empty or stub screen ({geo.get('word_count', 0)} words, {geo.get('interactive_controls', 0)} controls)."
        )


def _record_axe_issues(label: str, axe: dict, qa_issues: list[str]) -> None:
    crit = axe.get("critical_count", 0)
    if crit > 0:
        sample = "; ".join(f"{v['id']} ({v['nodes_count']}x)" for v in (axe.get("violations") or [])[:3])
        qa_issues.append(f"axe-core WCAG critical issue(s) on '{label}': {sample}")


def run_qa_agent(
    agent: BrowserAgent,
    server_url: str,
    user_request: str = "",
    blueprint: dict | None = None,
    repair_instructions: str = "",
    is_revision: bool = False,
    motion_ir: dict | None = None,
) -> dict:
    """
    Execute Layer 2 full-route deterministic Playwright audit under live CDP screencast.
    """
    agent.start_screencast()
    try:
        return _execute_full_route_audit(
            agent=agent,
            server_url=server_url,
            user_request=user_request,
            blueprint=blueprint,
            repair_instructions=repair_instructions,
            is_revision=is_revision,
            motion_ir=motion_ir,
        )
    finally:
        agent.stop_screencast()


def _execute_full_route_audit(
    agent: BrowserAgent,
    server_url: str,
    user_request: str = "",
    blueprint: dict | None = None,
    repair_instructions: str = "",
    is_revision: bool = False,
    motion_ir: dict | None = None,
) -> dict:
    started_at = time.time()
    dom_reports: list[dict] = []
    qa_issues: list[str] = []
    dead_nav_clicks: list[str] = []

    # 1. Navigate & immediate render-error check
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
            "dead_nav_clicks": [],
            "qa_summary": f"Render error: {render_error}",
            "qa_issues": [f"Runtime/render error: {render_error}"],
        }

    scoped_follow_up = "FOLLOW_UP_SCOPE:" in (user_request or "")
    wants_scroll_check = any(
        kw in (user_request or "").lower()
        for kw in ("scroll", "dive", "parallax", "sticky", "float", "swim", "section")
    )

    initial_hash = ""
    try:
        initial_hash = agent.get_target_frame().evaluate("() => window.location.hash || ''")
    except Exception:
        initial_hash = ""

    # 2. Desktop baseline (1280x800): DOM + Geometry + Pixel Contrast + axe-core
    initial_dom: dict = {}
    initial_geo: dict = {}
    try:
        initial_dom = agent.inspect_dom()
        initial_geo = agent.audit_ui_geometry()
        axe_initial = agent.run_axe_audit()
        dom_reports.append({
            "state": "initial_desktop",
            "geometry_audit": initial_geo,
            "axe_audit": axe_initial,
            **initial_dom,
        })
        for issue in initial_dom.get("duplicate_shell_issues", []):
            qa_issues.append(f"Duplicate navigation shell on initial view: {issue}")
        if initial_dom.get("broken_logos"):
            qa_issues.append(f"Broken logo images detected: {len(initial_dom['broken_logos'])}")
        if initial_dom.get("broken_images"):
            qa_issues.append(f"Broken images detected: {len(initial_dom['broken_images'])}")
        for d_iss in initial_dom.get("duplicate_image_issues", []):
            qa_issues.append(f"Duplicate card image detected: {d_iss}")
        for c_iss in initial_dom.get("chart_issues", []):
            qa_issues.append(f"Invisible/broken chart on initial view: {c_iss}")
        _record_geometry_issues("initial_state", initial_geo, qa_issues, is_initial=True)
        _record_axe_issues("initial_state", axe_initial, qa_issues)
    except Exception as dom_err:
        print(f"[QAAudit] Initial DOM/geometry audit note: {dom_err}")

    nav_links = initial_dom.get("nav_links", []) if isinstance(initial_dom, dict) else []

    if not scoped_follow_up or wants_scroll_check:
        initial_shot = agent.screenshot("initial_state")
        try:
            initial_contrast = agent.audit_pixel_contrast(initial_shot.get("b64", ""))
            if initial_contrast.get("checked_count", 0) > 0:
                dom_reports.append({
                    "state": "baseline_desktop_contrast",
                    "contrast_audit": initial_contrast,
                })
                if initial_contrast.get("severe_count", 0) > 0:
                    qa_issues.append(
                        f"Desktop WCAG contrast audit flagged {initial_contrast['severe_count']} low-contrast element(s)."
                    )
        except Exception as c_err:
            print(f"[QAAudit] Desktop contrast audit note: {c_err}")

    # 2b. Step through an auth gate if the preview opened on a login screen (0 nav links)
    if not scoped_follow_up and not nav_links:
        try:
            target = agent.get_target_frame()
            auth_sel = "button:has-text('Sign in'), button:has-text('Sign In'), button:has-text('Log in'), button:has-text('Log In')"
            auth_btn = target.locator(auth_sel).first
            if auth_btn.count() > 0 and auth_btn.is_visible():
                agent.click(auth_sel, wait_ms=650, label="Signing in to workspace")
                err_login = agent.get_render_error()
                if err_login:
                    agent.screenshot("error_after_login")
                    qa_issues.append(f"Render error after signing in: {err_login}")
                else:
                    ws_shot = agent.screenshot("nav_workspace")
                    ws_dom = agent.inspect_dom()
                    ws_geo = agent.audit_ui_geometry()
                    dom_reports.append({"state": "post_login_workspace", "geometry_audit": ws_geo, **ws_dom})
                    nav_links = ws_dom.get("nav_links", []) if isinstance(ws_dom, dict) else []
                    initial_hash = target.evaluate("() => window.location.hash || ''") or initial_hash
                    ws_contrast = agent.audit_pixel_contrast(ws_shot.get("b64", ""))
                    if ws_contrast.get("checked_count", 0) > 0:
                        dom_reports.append({"state": "post_login_contrast", "contrast_audit": ws_contrast})
        except Exception as auth_err:
            print(f"[QAAudit] Auth-gate step-through note: {auth_err}")

    # 3. Full-Route Navigation Crawler (up to 6 primary nav links + 1 nested detail route!)
    visited_views: list[str] = []
    visited_hashes: set[str] = {initial_hash or "#/"}
    detail_checked = False

    if scoped_follow_up:
        scoped_targets = _find_scoped_targets(nav_links, user_request, repair_instructions, max_targets=2)
        if scoped_targets:
            for scoped_target in scoped_targets:
                try:
                    agent.click(scoped_target["selector"], wait_ms=550, label=f"Inspecting {scoped_target['text']}")
                    err_after = agent.get_render_error()
                    if err_after:
                        agent.screenshot("error_after_click")
                        qa_issues.append(f"Render error after opening '{scoped_target['text']}': {err_after}")
                    else:
                        slug = _slugify(scoped_target["text"])
                        shot = agent.screenshot(f"nav_{slug}")
                        visited_views.append(scoped_target["text"])
                        sub_dom = agent.inspect_dom()
                        sub_geo = agent.audit_ui_geometry()
                        dom_reports.append({"state": f"nav_{slug}", "geometry_audit": sub_geo, **sub_dom})
                        _record_geometry_issues(scoped_target["text"], sub_geo, qa_issues)
                        for issue in sub_dom.get("duplicate_shell_issues", []):
                            qa_issues.append(f"Duplicate navigation shell on '{scoped_target['text']}': {issue}")
                        sub_contrast = agent.audit_pixel_contrast(shot.get("b64", ""))
                        if sub_contrast.get("checked_count", 0) > 0:
                            dom_reports.append({"state": f"nav_{slug}_contrast", "contrast_audit": sub_contrast})
                except Exception as nav_err:
                    print(f"[QAAudit] Scoped navigation note: {nav_err}")
        elif not agent.screenshots:
            shot = agent.screenshot("initial_state")
            try:
                c_res = agent.audit_pixel_contrast(shot.get("b64", ""))
                if c_res.get("checked_count", 0) > 0:
                    dom_reports.append({"state": "baseline_desktop_contrast", "contrast_audit": c_res})
            except Exception:
                pass
    else:
        targets, home_link = _select_nav_targets(nav_links, max_targets=6)
        for idx, target_link in enumerate(targets):
            label = target_link["text"]
            selector = target_link["selector"]
            try:
                before_geo = agent.audit_ui_geometry()
                before_hash = before_geo.get("hash", "")
                before_headings = tuple(before_geo.get("headings") or [])
                before_scroll = agent.get_target_frame().evaluate("() => window.scrollY || 0")

                agent.click(selector, wait_ms=500, label=f"Visiting {label}")
                err_after = agent.get_render_error()
                if err_after:
                    agent.screenshot("error_after_click")
                    qa_issues.append(f"Runtime crash after clicking '{label}': {err_after}")
                    break

                after_geo = agent.audit_ui_geometry()
                after_hash = after_geo.get("hash", "")
                after_headings = tuple(after_geo.get("headings") or [])
                after_scroll = agent.get_target_frame().evaluate("() => window.scrollY || 0")
                visited_hashes.add(after_hash)

                # Detect dead navigation click (neither hash, nor heading, nor scroll position changed!)
                same_hash = (after_hash == before_hash) or (
                    after_hash in ("", "#/") and before_hash in ("", "#/")
                )
                same_view = same_hash and (after_headings == before_headings) and abs(after_scroll - before_scroll) < 80
                if same_view:
                    msg = f"Dead navigation link: clicking '{label}' stayed on the same view ({after_hash or '/'}) with no route or section change."
                    dead_nav_clicks.append(label)
                    qa_issues.append(msg)
                    print(f"[QAAudit] {msg}")
                    continue

                slug = _slugify(label)
                nav_shot = agent.screenshot(f"nav_{slug}")
                visited_views.append(label)

                sub_dom = agent.inspect_dom()
                sub_axe = agent.run_axe_audit() if idx < 2 else None
                rep_entry: dict = {"state": f"nav_{slug}", "geometry_audit": after_geo, **sub_dom}
                if sub_axe:
                    rep_entry["axe_audit"] = sub_axe
                    _record_axe_issues(label, sub_axe, qa_issues)
                dom_reports.append(rep_entry)

                _record_geometry_issues(label, after_geo, qa_issues)
                for issue in sub_dom.get("duplicate_shell_issues", []):
                    qa_issues.append(f"Duplicate navigation shell on '{label}': {issue}")
                if sub_dom.get("broken_logos"):
                    qa_issues.append(f"Broken logo on '{label}'")
                if sub_dom.get("broken_images"):
                    qa_issues.append(f"Broken image(s) on '{label}'")

                # Contrast check on up to 3 sub-pages
                if idx < 3:
                    try:
                        sub_contrast = agent.audit_pixel_contrast(nav_shot.get("b64", ""))
                        if sub_contrast.get("checked_count", 0) > 0:
                            dom_reports.append({
                                "state": f"nav_{slug}_contrast",
                                "contrast_audit": sub_contrast,
                            })
                            if sub_contrast.get("severe_count", 0) > 0:
                                qa_issues.append(
                                    f"Low WCAG contrast on '{label}' ({sub_contrast['severe_count']} element(s))."
                                )
                    except Exception:
                        pass

                # 3b. List -> Detail probe: try clicking ONE nested detail link (e.g. #/courses/react-101)
                if not detail_checked:
                    try:
                        target_frame = agent.get_target_frame()
                        detail_href = target_frame.evaluate(
                            """() => {
                                const links = Array.from(document.querySelectorAll('main a[href^="#/"], a[href^="#/"]'));
                                for (const a of links) {
                                    const href = a.getAttribute('href') || '';
                                    const segs = href.replace(/^#\\//, '').split('/').filter(Boolean);
                                    if (segs.length >= 2 && !href.includes('login')) {
                                        const rect = a.getBoundingClientRect();
                                        if (rect.width > 40 && rect.height > 20) return href;
                                    }
                                }
                                return null;
                            }"""
                        )
                        if detail_href:
                            agent.click(f"a[href='{detail_href}']", wait_ms=550, label=f"Opening detail {detail_href}")
                            err_det = agent.get_render_error()
                            if err_det:
                                agent.screenshot("error_detail_view")
                                qa_issues.append(f"Runtime crash on nested detail route '{detail_href}': {err_det}")
                            else:
                                det_shot = agent.screenshot("nav_detail_view")
                                det_dom = agent.inspect_dom()
                                det_geo = agent.audit_ui_geometry()
                                dom_reports.append({
                                    "state": f"detail:{detail_href}",
                                    "geometry_audit": det_geo,
                                    **det_dom,
                                })
                                _record_geometry_issues(f"detail ({detail_href})", det_geo, qa_issues)
                                for issue in det_dom.get("duplicate_shell_issues", []):
                                    qa_issues.append(f"Duplicate navigation shell on nested detail '{detail_href}': {issue}")
                                visited_views.append(f"detail:{detail_href}")
                                detail_checked = True
                    except Exception as det_err:
                        print(f"[QAAudit] Detail route probe note: {det_err}")

            except Exception as click_err:
                print(f"[QAAudit] Nav click '{label}' note: {click_err}")

        # 3c. Also check any remaining static MVP routes from blueprint not yet visited (e.g. /login)
        bp_routes = (blueprint or {}).get("routes") or []
        for r in bp_routes:
            r_path = (r.get("path") or "").strip() if isinstance(r, dict) else ""
            if not r_path or r_path == "/" or ":" in r_path or "*" in r_path:
                continue
            r_hash = f"#{r_path}" if r_path.startswith("/") else f"#/{r_path}"
            if r_hash in visited_hashes or len(visited_views) >= 7:
                continue
            try:
                agent.get_target_frame().evaluate("(h) => { window.location.hash = h; }", r_hash)
                agent.page.wait_for_timeout(450)
                if agent.get_render_error():
                    qa_issues.append(f"Runtime crash on route '{r_path}': {agent.get_render_error()}")
                    break
                r_geo = agent.audit_ui_geometry()
                slug = _slugify(r.get("label") or r_path)
                agent.screenshot(f"nav_{slug}")
                visited_views.append(r.get("label") or r_path)
                visited_hashes.add(r_hash)
                dom_reports.append({"state": f"route_{slug}", "geometry_audit": r_geo, **agent.inspect_dom()})
                if r_path != "/login":
                    _record_geometry_issues(r_path, r_geo, qa_issues)
            except Exception:
                pass

        if visited_views:
            _return_to_initial_view(agent, initial_hash, home_link)

    # 4. Multi-Depth Scroll Choreography & Visibility Audit when vertically scrollable
    if not scoped_follow_up or wants_scroll_check:
        try:
            probe_scroll = agent.scroll_page(percent=0, wait_ms=100)
            max_scroll = int(probe_scroll.get("maxScroll", 0) or 0)
            # Tall landing/showcase pages (>= 1200px scroll runway) get 3 keyframe depths;
            # standard dashboard pages keep a single fast 45% check.
            scroll_targets = (
                [(25, "scroll_25pct"), (55, "scroll_55pct"), (85, "scroll_85pct")]
                if max_scroll >= 1200
                else [(45, "scroll_mid_page")]
            )

            if max_scroll >= 250:
                stuck_total = 0
                mid_overflow_depths: list[int] = []
                for pct, shot_name in scroll_targets:
                    scroll_info = agent.scroll_page(percent=pct, wait_ms=550)
                    if scroll_info.get("scrollY", 0) <= 40:
                        continue
                    s_shot = agent.screenshot(shot_name)

                    # Probe for stuck invisible (opacity: 0) sections & mid-scroll horizontal overflow
                    scroll_dom_check: dict = {}
                    try:
                        scroll_dom_check = agent.get_target_frame().evaluate(
                            """() => {
                                const vh = window.innerHeight || 800;
                                const vw = window.innerWidth || 1280;
                                const docW = document.documentElement ? document.documentElement.scrollWidth : vw;
                                const bodyW = document.body ? document.body.scrollWidth : vw;
                                const horizOverflow = (docW > vw + 8) || (bodyW > vw + 8);
                                let stickyActive = 0;
                                let transformedActive = 0;
                                const stuckInvisible = [];
                                const els = document.querySelectorAll('section, main > div, h1, h2, h3, article');
                                for (const el of els) {
                                    const r = el.getBoundingClientRect();
                                    const st = window.getComputedStyle(el);
                                    if (st.display === 'none' || st.visibility === 'hidden') continue;
                                    if (st.position === 'sticky' && r.height >= 120) stickyActive++;
                                    if (st.transform && st.transform !== 'none') transformedActive++;
                                    // Element squarely in middle of viewport yet stuck invisible (opacity < 0.15)
                                    const inCenter = r.top >= 40 && r.top <= vh - 120 && r.height >= 28 && r.width >= 80;
                                    const op = parseFloat(st.opacity || '1');
                                    const txt = (el.innerText || '').trim();
                                    if (inCenter && op < 0.15 && txt.length >= 12 && stuckInvisible.length < 4) {
                                        stuckInvisible.push(`${el.tagName.toLowerCase()} "${txt.slice(0, 42)}" (opacity=${op.toFixed(2)})`);
                                    }
                                }
                                return {
                                    horizOverflow,
                                    stickyActive,
                                    transformedActive,
                                    stuckInvisible,
                                };
                            }"""
                        ) or {}
                    except Exception:
                        scroll_dom_check = {}

                    entry: dict = {
                        "state": f"baseline_scroll_{pct}pct",
                        "scroll_audit": scroll_info,
                        "scroll_choreography_audit": scroll_dom_check,
                    }

                    # Run pixel contrast audit on primary mid-scroll keyframe
                    if shot_name in ("scroll_mid_page", "scroll_55pct"):
                        mid_contrast = agent.audit_pixel_contrast(s_shot.get("b64", ""))
                        entry["contrast_audit"] = mid_contrast
                        if mid_contrast.get("severe_count", 0) > 0:
                            qa_issues.append(
                                f"Mid-scroll ({pct}%) WCAG contrast flagged {mid_contrast['severe_count']} low-contrast element(s)."
                            )

                    dom_reports.append(entry)

                    if scroll_dom_check.get("horizOverflow"):
                        mid_overflow_depths.append(pct)
                    stuck_list = scroll_dom_check.get("stuckInvisible") or []
                    if stuck_list:
                        stuck_total += len(stuck_list)
                        qa_issues.append(
                            f"Scroll reveal stuck invisible at {pct}% scroll: {'; '.join(stuck_list[:2])}."
                        )

                if mid_overflow_depths:
                    qa_issues.append(
                        f"Horizontal page overflow detected during scroll at {mid_overflow_depths}% depth (check rotated/parallax elements and use overflow-x-clip)."
                    )
            agent.scroll_page(percent=0, wait_ms=250)
        except Exception as scroll_err:
            print(f"[QAAudit] Scroll audit note: {scroll_err}")

    # 4.5. Deterministic Motion-Contract Verifier + Generated Scroll Filmstrip
    motion_contract_report: dict | None = None
    if not scoped_follow_up:
        try:
            from .motion_verifier import verify_motion_contract

            motion_contract_report = verify_motion_contract(agent, motion_ir=motion_ir)
            if motion_contract_report.get("active"):
                dom_reports.append({
                    "state": "motion_contract_audit",
                    "motion_contract": motion_contract_report,
                })
                for m_issue in motion_contract_report.get("issues") or []:
                    qa_issues.append(m_issue)
        except Exception as mv_err:
            print(f"[QAAudit] Motion-contract verifier note: {mv_err}")

    # 5. Mobile responsive check (375x812)
    if not scoped_follow_up:
        try:
            agent.page.set_viewport_size({"width": 375, "height": 812})
            agent.page.wait_for_timeout(350)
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
            if mobile_dom.get("has_horizontal_page_overflow"):
                qa_issues.append("Mobile viewport (375x812) has horizontal page overflow.")
        except Exception as mobile_err:
            print(f"[QAAudit] Mobile viewport audit note: {mobile_err}")
        finally:
            try:
                agent.page.set_viewport_size({"width": 1280, "height": 800})
                agent.page.wait_for_timeout(200)
            except Exception:
                pass

    if not agent.screenshots:
        try:
            agent.screenshot("default_state")
        except Exception:
            pass

    elapsed = time.time() - started_at
    views_str = f", crawled {visited_views}" if visited_views else ""
    qa_summary = (
        f"Layer 2 full-route audit completed in {elapsed:.1f}s "
        f"({len(agent.screenshots)} screenshots{views_str}, {len(qa_issues)} issue(s))."
    )
    print(f"[QAAudit] {qa_summary}")

    return {
        "render_error": agent.get_render_error(),
        "screenshots": agent.screenshots,
        "dom_reports": dom_reports,
        "console_errors": agent.console_errors,
        "nav_links_found": len(nav_links),
        "dead_nav_clicks": dead_nav_clicks,
        "motion_contract": motion_contract_report,
        "qa_summary": qa_summary,
        "qa_issues": qa_issues,
    }
