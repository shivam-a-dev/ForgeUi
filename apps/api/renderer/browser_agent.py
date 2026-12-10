# renderer/browser_agent.py
"""
Playwright-based browser agent for the ForgeUI visual critic.

Provides methods to navigate, click, screenshot, and inspect the DOM
inside the sandbox or frontend Sandpack preview. The `run_full_audit()` method
automates the full multi-state testing workflow:

    Open / → Wait for Ready → Screenshot → Inspect DOM
        ↓
    Discover nav links
        ↓
    Click each → Screenshot → Inspect → Detect visual problems
"""

import base64
import os
import time
from typing import Any
from playwright.sync_api import Frame, Page



class BrowserAgent:
    """Interactive Playwright agent that collects visual evidence."""

    def __init__(self, page: Page, output_dir: str = "output", project_id: str | None = None):
        self.page = page
        self.output_dir = output_dir
        self.project_id = project_id
        self.screenshots: list[dict] = []
        self.console_errors: list[str] = []
        self.console_logs: list[str] = []
        self.page_errors: list[str] = []
        self.cdp_session = None
        self.current_action: str = "Ready"
        self._last_frame_time: float = 0.0

        # Wire up console and page error listeners
        page.on("console", self._on_console)
        page.on("pageerror", self._on_page_error)

    def _on_page_error(self, exc) -> None:
        text = str(exc)
        stack = getattr(exc, "stack", None) or ""
        if stack:
            stack_lines = [ln.strip() for ln in str(stack).splitlines() if ln.strip()][:3]
            if stack_lines:
                joined = " | ".join(stack_lines)
                if joined not in text:
                    text = f"{text} ({joined[:260]})"
        self.page_errors.append(text)
        self.console_errors.append(f"[PageError] {text}")

    def _on_console(self, msg) -> None:
        text = msg.text
        if msg.type == "error":
            # Filter harmless external image/CDN resource loading timeouts from blocking app critique
            if any(term in text.lower() for term in [
                "failed to load resource", "net::err", "resource loading timeout",
                "favicon", "images.unsplash.com"
            ]):
                self.console_logs.append(f"[Resource Warning] {text}")
                return
            self.console_errors.append(text)
        else:
            self.console_logs.append(text)

    # ── Live Visual Cursor & CDP Screencast ────────────────────────

    def inject_visual_cursor(self) -> None:
        """Inject an animated agent pointer, text badge, and click ripple into main and child frames."""
        js_code = """(() => {
            if (document.getElementById('__agent_cursor__')) return;
            const style = document.createElement('style');
            style.id = '__agent_cursor_styles__';
            style.textContent = `
                @keyframes __agent_ripple_anim {
                    0% { transform: scale(0.3); opacity: 1; }
                    100% { transform: scale(2.4); opacity: 0; }
                }
                #__agent_cursor__ {
                    position: fixed;
                    top: 0;
                    left: 0;
                    width: 24px;
                    height: 24px;
                    pointer-events: none !important;
                    z-index: 2147483647;
                    transform: translate(-100px, -100px);
                    transition: transform 0.16s cubic-bezier(0.2, 0.9, 0.4, 1);
                    filter: drop-shadow(0 2px 8px rgba(6, 182, 212, 0.7));
                }
                #__agent_cursor_badge__ {
                    position: absolute;
                    left: 22px;
                    top: -6px;
                    background: rgba(10, 13, 21, 0.92);
                    color: #38bdf8;
                    border: 1px solid rgba(56, 189, 248, 0.4);
                    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.6);
                    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
                    font-size: 11px;
                    font-weight: 500;
                    padding: 2px 7px;
                    border-radius: 6px;
                    white-space: nowrap;
                    pointer-events: none !important;
                    opacity: 0;
                    transform: scale(0.9);
                    transition: opacity 0.15s ease, transform 0.15s ease;
                }
                #__agent_cursor_badge__.visible {
                    opacity: 1;
                    transform: scale(1);
                }
            `;
            (document.head || document.documentElement).appendChild(style);

            const cursor = document.createElement('div');
            cursor.id = '__agent_cursor__';
            cursor.innerHTML = `
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <path d="M5.65376 12.3673H5.46026L5.31717 12.4976L0.500002 16.8829L0.500002 1.19841L11.7841 12.3673H5.65376Z" fill="#06B6D4" stroke="#FFFFFF" stroke-width="1.5"/>
                </svg>
                <div id="__agent_cursor_badge__"></div>
            `;
            document.documentElement.appendChild(cursor);

            window.__agent_move_cursor = (x, y, label) => {
                const c = document.getElementById('__agent_cursor__');
                const b = document.getElementById('__agent_cursor_badge__');
                if (c) c.style.transform = 'translate(' + Math.round(x) + 'px, ' + Math.round(y) + 'px)';
                if (b) {
                    if (label) {
                        b.innerText = label;
                        b.classList.add('visible');
                    } else {
                        b.classList.remove('visible');
                    }
                }
            };

            window.__agent_click_ripple = (x, y) => {
                const r = document.createElement('div');
                r.style.position = 'fixed';
                r.style.left = (Math.round(x) - 15) + 'px';
                r.style.top = (Math.round(y) - 15) + 'px';
                r.style.width = '30px';
                r.style.height = '30px';
                r.style.borderRadius = '50%';
                r.style.border = '2px solid #06b6d4';
                r.style.backgroundColor = 'rgba(6, 182, 212, 0.4)';
                r.style.pointerEvents = 'none';
                r.style.zIndex = '2147483647';
                r.style.animation = '__agent_ripple_anim 0.45s ease-out forwards';
                document.documentElement.appendChild(r);
                setTimeout(() => r.remove(), 500);
            };
        })();"""
        try:
            self.page.evaluate(js_code)
        except Exception:
            pass

        # Also inject into child preview frames if available
        for frame in self.page.frames:
            if frame != self.page.main_frame:
                try:
                    frame.evaluate(js_code)
                except Exception:
                    pass

    def start_screencast(self, project_id: str | None = None) -> None:
        """Initialize CDP Page.startScreencast and stream base64 frames to run_manager."""
        if self.cdp_session:
            return
        target_pid = project_id or self.project_id
        if not target_pid:
            return
        try:
            self.cdp_session = self.page.context.new_cdp_session(self.page)

            def _on_screencast_frame(event: dict) -> None:
                try:
                    session_id = event.get("sessionId")
                    if session_id and self.cdp_session:
                        self.cdp_session.send("Page.screencastFrameAck", {"sessionId": session_id})

                    now = time.time()
                    if now - self._last_frame_time < 0.05:
                        return
                    self._last_frame_time = now

                    b64_data = event.get("data")
                    if b64_data:
                        from services.run_manager import run_manager
                        run_manager.broadcast_browser_frame(target_pid, b64_data, self.current_action)
                except Exception:
                    pass

            self.cdp_session.on("Page.screencastFrame", _on_screencast_frame)
            self.cdp_session.send("Page.startScreencast", {
                "format": "jpeg",
                "quality": 75,
                "maxWidth": 1280,
                "maxHeight": 800,
                "everyNthFrame": 1
            })
            print(f"[BrowserAgent] Live CDP Screencast stream started for project: {target_pid}")
        except Exception as e:
            print(f"[BrowserAgent] Note: CDP screencast unavailable: {e}")

    def stop_screencast(self) -> None:
        """Stop and tear down the active CDP screencast session."""
        if self.cdp_session:
            try:
                self.cdp_session.send("Page.stopScreencast")
                self.cdp_session.detach()
            except Exception:
                pass
            self.cdp_session = None

    # ── Frame Detection ───────────────────────────────────────────

    def get_target_frame(self) -> Frame | Page:

        """
        Return the frame containing the rendered component.
        If rendered in Next.js Sandpack preview, the real DOM lives inside an iframe.
        If rendered in the standalone HTML sandbox, it lives in the main frame.
        """
        # 1. Prefer known Sandpack / CodeSandbox iframes
        for frame in self.page.frames:
            if frame == self.page.main_frame:
                continue
            if "sandpack" in frame.url or "codesandbox" in frame.url:
                return frame

        # 2. Query selector check
        try:
            iframe_el = self.page.query_selector("iframe.sp-preview-iframe, iframe[title='Sandpack Preview'], iframe")
            if iframe_el:
                content_frame = iframe_el.content_frame()
                if content_frame:
                    return content_frame
        except Exception:
            pass

        # 3. Check child frames for #root or meaningful content
        for frame in self.page.frames:
            if frame == self.page.main_frame:
                continue
            try:
                has_content = frame.evaluate(
                    """() => {
                        const root = document.getElementById('root');
                        if (root && root.childElementCount > 0) return true;
                        const text = (document.body ? document.body.innerText.trim() : '').toLowerCase();
                        if (text && !text.includes('starting') && !text.includes('bundling') && text.length > 5) return true;
                        return false;
                    }"""
                )
                if has_content:
                    return frame
            except Exception:
                continue

        child_frames = [f for f in self.page.frames if f != self.page.main_frame]
        if child_frames:
            return child_frames[0]

        return self.page.main_frame

    # ── Core Actions ──────────────────────────────────────────────

    def wait_for_ready(self, timeout_ms: int = 15000) -> bool:
        """
        Deterministic wait for preview readiness.
        - Next.js Sandpack preview: Waits for the state machine window.__PREVIEW_STATUS__
          to transition to 'READY' or 'ERROR'.
        - Local HTML sandbox: Waits for document.getElementById('root') to mount children.
        """
        is_preview_render = "/preview-render/" in self.page.url or "/preview" in self.page.url

        if is_preview_render:
            try:
                # 1. Deterministic wait for state machine transition (READY or ERROR)
                self.page.wait_for_function(
                    """() => {
                        const status = window.__PREVIEW_STATUS__;
                        if (status === 'READY' || status === 'ERROR') return true;
                        if (window.__PREVIEW_READY__ === true || window.__RENDER_ERROR__) return true;
                        return false;
                    }""",
                    timeout=timeout_ms,
                )
            except Exception:
                # Secondary fallback: wait for #root children via frame_locator
                try:
                    fl = self.page.frame_locator("iframe.sp-preview-iframe, iframe").first
                    fl.locator("#root > *").first.wait_for(state="visible", timeout=3000)
                except Exception:
                    pass

            # Check if an error was reported
            err = self.get_render_error()
            if err:
                return True

            # Settling delay for CSS transitions, fonts, and layout reflow
            self.page.wait_for_timeout(400)
            return True

        else:
            # Unified Vite bundle or standalone HTML sandbox
            try:
                self.page.wait_for_function(
                    """() => {
                        const status = window.__PREVIEW_STATUS__;
                        if (status === 'READY' || status === 'ERROR') return true;
                        const root = document.getElementById('root');
                        if (root && root.childElementCount > 0) return true;
                        if (window.__RENDER_ERROR__) return true;
                        return false;
                    }""",
                    timeout=timeout_ms,
                )
                self.page.wait_for_timeout(350)
            except Exception:
                pass
            return True

    def _hide_host_dev_overlays(self) -> None:
        """Remove or hide host framework dev indicators (Next.js 'N' portal, Sandpack action buttons, ghost cursor)
        so they never pollute Playwright screenshots or DOM inspections."""
        cleanup_js = """() => {
            const selectors = [
                'nextjs-portal',
                '#__next-build-watcher',
                '[data-nextjs-toast]',
                '[data-nextjs-dialog-overlay]',
                '[data-nextjs-dev-tools-button]',
                '.sp-preview-actions'
            ];
            for (const sel of selectors) {
                document.querySelectorAll(sel).forEach(el => {
                    try { el.remove(); } catch (_) {
                        el.style.setProperty('display', 'none', 'important');
                        el.style.setProperty('visibility', 'hidden', 'important');
                    }
                });
            }
            if (window.__agent_move_cursor) {
                try { window.__agent_move_cursor(-100, -100, null); } catch (_) {}
            }
        }"""
        try:
            self.page.evaluate(cleanup_js)
        except Exception:
            pass
        for frame in self.page.frames:
            if frame != self.page.main_frame:
                try:
                    frame.evaluate(cleanup_js)
                except Exception:
                    pass

    def navigate(self, url: str, wait_ms: int = 500) -> None:
        """Navigate to a URL and wait for the page to signal readiness."""
        self.page.goto(url, wait_until="domcontentloaded")
        self.wait_for_ready()
        self._hide_host_dev_overlays()
        if wait_ms > 0:
            self.page.wait_for_timeout(wait_ms)

    def screenshot(self, name: str = "screenshot", full_page: bool = False) -> dict:
        """Capture a screenshot, store the base64, return metadata."""
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, f"{name}.png")
        self._hide_host_dev_overlays()
        self.page.screenshot(path=path, full_page=full_page)

        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")

        entry = {"name": name, "path": path, "b64": b64}
        self.screenshots.append(entry)
        return entry

    def scroll_page(self, percent: float = 45.0, wait_ms: int = 550) -> dict:
        """Scroll the rendered app window to `percent`% of scrollable height and return scroll telemetry."""
        target = self.get_target_frame()
        clamped = max(0.0, min(100.0, float(percent)))
        self.current_action = f"Scrolling to {int(clamped)}%"
        try:
            info = target.evaluate(
                """(pct) => {
                    const doc = document.documentElement;
                    const maxScroll = Math.max(0, (doc.scrollHeight || 0) - (window.innerHeight || 0));
                    const targetY = Math.round((maxScroll * pct) / 100);
                    window.scrollTo({ top: targetY, behavior: 'instant' });
                    return {
                        scrollY: Math.round(window.scrollY || doc.scrollTop || 0),
                        maxScroll: Math.round(maxScroll),
                        viewportHeight: window.innerHeight || 0,
                        scrollHeight: doc.scrollHeight || 0,
                    };
                }""",
                clamped,
            )
            if wait_ms > 0:
                self.page.wait_for_timeout(wait_ms)
            # Re-read actual scrollY after settle
            settled_y = target.evaluate("() => Math.round(window.scrollY || document.documentElement.scrollTop || 0)")
            info["scrollY"] = settled_y
            info["percent"] = clamped
            return info
        except Exception as e:
            return {"error": str(e), "scrollY": 0, "maxScroll": 0, "percent": clamped}

    def audit_pixel_contrast(self, screenshot_b64: str) -> dict:
        """
        Deterministic pixel-sampling WCAG 2.1 contrast audit.
        Samples actual rendered pixels from the captured PNG behind every visible heading,
        paragraph, link, and button (accurately capturing CSS gradients, fixed backdrop layers,
        and glassmorphic overlays where computed backgroundColor is transparent).
        """
        if not screenshot_b64:
            return {"checked_count": 0, "severe_count": 0, "failures": []}
        try:
            target = self.get_target_frame()
            offset_x = 0.0
            offset_y = 0.0
            if target != self.page.main_frame:
                try:
                    fe = target.frame_element()
                    box = fe.bounding_box() if fe else None
                    if box:
                        offset_x = float(box.get("x", 0.0))
                        offset_y = float(box.get("y", 0.0))
                except Exception:
                    pass

            # 1. Collect visible text elements & computed text colors inside the rendered frame
            candidates = target.evaluate(
                """() => {
                    const vh = window.innerHeight || 800;
                    const vw = window.innerWidth || 1280;
                    // Include leaf span/td/th so status pills (e.g. "+12.4%"), badges, and table cells are always audited
                    const selectors = 'h1, h2, h3, h4, p, button, a, li, label, span, td, th';
                    const out = [];
                    const seen = new Set();
                    for (const el of document.querySelectorAll(selectors)) {
                        if (out.length >= 65) break;
                        const style = window.getComputedStyle(el);
                        if (style.display === 'none' || style.visibility === 'hidden') continue;
                        const opacity = parseFloat(style.opacity || '1');
                        if (opacity < 0.25) continue;

                        // For span/td/th, skip outer wrappers that contain child text/badge elements
                        if ((el.tagName === 'SPAN' || el.tagName === 'TD' || el.tagName === 'TH') &&
                            el.querySelector('div, p, h1, h2, h3, h4, button, a, span')) {
                            continue;
                        }

                        // Skip gradient-clipped transparent text (`bg-clip-text text-transparent`)
                        const bgClip = (style.webkitBackgroundClip || style.backgroundClip || '').toLowerCase();
                        const colorMatch = (style.color || '').match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
                        if (!colorMatch) continue;
                        const fgA = colorMatch[4] !== undefined ? parseFloat(colorMatch[4]) : 1.0;
                        if (fgA < 0.25 || (bgClip === 'text' && fgA < 0.5)) continue;

                        const rawText = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                        if (!rawText || rawText.length < 2) continue;
                        const dedupeKey = el.tagName + ':' + rawText.slice(0, 40);
                        if (seen.has(dedupeKey)) continue;

                        const rect = el.getBoundingClientRect();
                        if (rect.width < 16 || rect.height < 10) continue;
                        if (rect.bottom < 8 || rect.top > vh - 8 || rect.right < 8 || rect.left > vw - 8) continue;

                        // Skip elements occluded by a fixed/sticky header or overlay at their center
                        const midX = Math.max(0, Math.min(vw - 1, rect.left + rect.width / 2));
                        const midY = Math.max(0, Math.min(vh - 1, rect.top + rect.height / 2));
                        const topEl = document.elementFromPoint(midX, midY);
                        if (topEl && topEl !== el && !el.contains(topEl) && !topEl.contains(el)) {
                            continue;
                        }

                        // Skip ancestors whose children already carry all the text (avoid duplicate wrapper boxes)
                        if (el.tagName === 'LI' && el.querySelector('a, button, p, h3, h4')) continue;

                        seen.add(dedupeKey);
                        const fontSize = parseFloat(style.fontSize || '14');
                        const fontWeight = parseInt(style.fontWeight || '400', 10) || 400;
                        out.push({
                            tag: el.tagName.toLowerCase(),
                            text: rawText.slice(0, 70),
                            fg: [parseInt(colorMatch[1], 10), parseInt(colorMatch[2], 10), parseInt(colorMatch[3], 10)],
                            fgAlpha: fgA * opacity,
                            fontSize,
                            fontWeight,
                            rect: {
                                x: Math.max(0, rect.left),
                                y: Math.max(0, rect.top),
                                w: Math.min(vw - Math.max(0, rect.left), rect.width),
                                h: Math.min(vh - Math.max(0, rect.top), rect.height),
                            },
                        });
                    }
                    return out;
                }"""
            )

            if not candidates:
                return {"checked_count": 0, "severe_count": 0, "failures": []}

            # 2. Sample rendered pixels behind each candidate using an offscreen canvas on main page
            audit = self.page.evaluate(
                """async ({ b64, items, ox, oy }) => {
                    const img = new Image();
                    img.src = 'data:image/png;base64,' + b64;
                    await new Promise((res, rej) => { img.onload = res; img.onerror = rej; });

                    const canvas = document.createElement('canvas');
                    canvas.width = img.naturalWidth;
                    canvas.height = img.naturalHeight;
                    const ctx = canvas.getContext('2d', { willReadFrequently: true });
                    ctx.drawImage(img, 0, 0);

                    const scaleX = img.naturalWidth / (window.innerWidth || 1280);
                    const scaleY = img.naturalHeight / (window.innerHeight || 800);

                    const toLin = (c) => {
                        const s = c / 255;
                        return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
                    };
                    const lum = (r, g, b) => 0.2126 * toLin(r) + 0.7152 * toLin(g) + 0.0722 * toLin(b);
                    const contrast = (c1, c2) => {
                        const l1 = lum(c1[0], c1[1], c1[2]);
                        const l2 = lum(c2[0], c2[1], c2[2]);
                        return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
                    };

                    const failures = [];
                    const advisoryFailures = [];
                    let severeCount = 0;
                    let advisoryCount = 0;

                    for (const item of items) {
                        const x0 = Math.round((item.rect.x + ox) * scaleX);
                        const y0 = Math.round((item.rect.y + oy) * scaleY);
                        const w = Math.max(4, Math.round(item.rect.w * scaleX));
                        const h = Math.max(4, Math.round(item.rect.h * scaleY));

                        // Sample perimeter points (2px inside edges + corners) to capture actual background behind text
                        const pts = [
                            [x0 + 2, y0 + 2],
                            [x0 + w - 3, y0 + 2],
                            [x0 + 2, y0 + h - 3],
                            [x0 + w - 3, y0 + h - 3],
                            [x0 + Math.round(w * 0.25), y0 + 2],
                            [x0 + Math.round(w * 0.5), y0 + 2],
                            [x0 + Math.round(w * 0.75), y0 + 2],
                            [x0 + Math.round(w * 0.25), y0 + h - 3],
                            [x0 + Math.round(w * 0.5), y0 + h - 3],
                            [x0 + Math.round(w * 0.75), y0 + h - 3],
                            [x0 + 2, y0 + Math.round(h * 0.5)],
                            [x0 + w - 3, y0 + Math.round(h * 0.5)],
                        ];

                        const bgSamples = [];
                        for (const [px, py] of pts) {
                            const cx = Math.max(0, Math.min(canvas.width - 1, px));
                            const cy = Math.max(0, Math.min(canvas.height - 1, py));
                            const data = ctx.getImageData(cx, cy, 1, 1).data;
                            // Skip pixels that match text glyph ink closely (stroke hit)
                            const distToFg = Math.abs(data[0] - item.fg[0]) + Math.abs(data[1] - item.fg[1]) + Math.abs(data[2] - item.fg[2]);
                            if (distToFg > 25) {
                                bgSamples.push([data[0], data[1], data[2]]);
                            }
                        }

                        // If every sample matched fg (e.g. text almost invisible against identical bg), include raw center-edge pixels
                        if (bgSamples.length < 3) {
                            for (const [px, py] of pts.slice(0, 6)) {
                                const cx = Math.max(0, Math.min(canvas.width - 1, px));
                                const cy = Math.max(0, Math.min(canvas.height - 1, py));
                                const data = ctx.getImageData(cx, cy, 1, 1).data;
                                bgSamples.push([data[0], data[1], data[2]]);
                            }
                        }

                        // Median background RGB across perimeter samples
                        const med = (idx) => {
                            const arr = bgSamples.map(s => s[idx]).sort((a, b) => a - b);
                            return arr[Math.floor(arr.length / 2)];
                        };
                        const bg = [med(0), med(1), med(2)];

                        // Alpha-composite fg over bg if semi-transparent
                        const a = Math.max(0, Math.min(1, item.fgAlpha || 1));
                        const effFg = [
                            Math.round(item.fg[0] * a + bg[0] * (1 - a)),
                            Math.round(item.fg[1] * a + bg[1] * (1 - a)),
                            Math.round(item.fg[2] * a + bg[2] * (1 - a)),
                        ];

                        const ratio = contrast(effFg, bg);
                        const isLarge = item.fontSize >= 24 || (item.fontSize >= 18.5 && item.fontWeight >= 700);
                        const wcagRequired = isLarge ? 3.0 : 4.5;
                        // Hard-block genuinely unreadable text/controls (<3.0:1 regular, <2.5:1 large);
                        // surface 3.0-4.5:1 muted pills/labels as non-blocking advisory polish notes.
                        const severeThreshold = isLarge ? 2.5 : 3.0;

                        if (ratio < severeThreshold) {
                            severeCount++;
                            failures.push({
                                tag: item.tag,
                                text: item.text,
                                ratio: Math.round(ratio * 100) / 100,
                                required: wcagRequired,
                                severe: true,
                                fg: `rgb(${effFg[0]},${effFg[1]},${effFg[2]})`,
                                bg: `rgb(${bg[0]},${bg[1]},${bg[2]})`,
                                fontSize: Math.round(item.fontSize),
                            });
                        } else if (ratio < wcagRequired) {
                            advisoryCount++;
                            advisoryFailures.push({
                                tag: item.tag,
                                text: item.text,
                                ratio: Math.round(ratio * 100) / 100,
                                required: wcagRequired,
                                severe: false,
                                fg: `rgb(${effFg[0]},${effFg[1]},${effFg[2]})`,
                                bg: `rgb(${bg[0]},${bg[1]},${bg[2]})`,
                                fontSize: Math.round(item.fontSize),
                            });
                        }
                    }

                    // Sort worst contrast first
                    failures.sort((a, b) => a.ratio - b.ratio);
                    advisoryFailures.sort((a, b) => a.ratio - b.ratio);
                    return {
                        checked_count: items.length,
                        severe_count: severeCount,
                        failures: failures.slice(0, 8),
                        advisory_count: advisoryCount,
                        advisory_failures: advisoryFailures.slice(0, 6),
                    };
                }""",
                {"b64": screenshot_b64, "items": candidates, "ox": offset_x, "oy": offset_y},
            )
            return audit if isinstance(audit, dict) else {"checked_count": 0, "severe_count": 0, "failures": [], "advisory_count": 0, "advisory_failures": []}
        except Exception as e:
            print(f"[BrowserAgent] Pixel contrast audit note: {e}")
            return {"checked_count": 0, "severe_count": 0, "failures": [], "advisory_count": 0, "advisory_failures": []}

    def click(self, selector: str, wait_ms: int = 500, label: str | None = None) -> str:
        """Click an element in the target frame with visual ghost cursor movement and ripple."""
        target = self.get_target_frame()
        self.inject_visual_cursor()
        action_label = label or f"Clicking {selector[:25]}"
        self.current_action = action_label

        try:
            # 1. Animate visual cursor to element bounding box
            locator = target.locator(selector).first
            if locator.count() > 0:
                try:
                    box = locator.bounding_box(timeout=1000)
                    if box:
                        cx = box["x"] + box["width"] / 2
                        cy = box["y"] + box["height"] / 2
                        target.evaluate(f"() => window.__agent_move_cursor && window.__agent_move_cursor({cx}, {cy}, '{action_label}')")
                        self.page.wait_for_timeout(140)
                        target.evaluate(f"() => window.__agent_click_ripple && window.__agent_click_ripple({cx}, {cy})")
                        self.page.wait_for_timeout(60)
                except Exception:
                    pass

            target.click(selector, timeout=3000)
            self.page.wait_for_timeout(wait_ms)
            # Clear badge
            try:
                target.evaluate("() => window.__agent_move_cursor && window.__agent_move_cursor(-100, -100, null)")
            except Exception:
                pass
            return f"Clicked {selector}"
        except Exception as e:
            # Fallback: try via frame_locator if target.click failed
            try:
                fl = self.page.frame_locator("iframe.sp-preview-iframe, iframe").first
                fl.locator(selector).first.click(timeout=3000)
                self.page.wait_for_timeout(wait_ms)
                return f"Clicked {selector} via frame_locator"
            except Exception as e2:
                return f"Failed to click {selector}: {e}; {e2}"

    def type_text(self, selector: str, text: str, wait_ms: int = 400, label: str | None = None) -> str:
        """Type text into an input field character-by-character with visual cursor movement."""
        target = self.get_target_frame()
        self.inject_visual_cursor()
        action_label = label or f"Typing '{text[:15]}...'"
        self.current_action = action_label

        try:
            locator = target.locator(selector).first
            if locator.count() > 0:
                try:
                    box = locator.bounding_box(timeout=1000)
                    if box:
                        cx = box["x"] + box["width"] / 2
                        cy = box["y"] + box["height"] / 2
                        target.evaluate(f"() => window.__agent_move_cursor && window.__agent_move_cursor({cx}, {cy}, '{action_label}')")
                        self.page.wait_for_timeout(120)
                except Exception:
                    pass

            locator.fill("")
            locator.type(text, delay=35)
            self.page.wait_for_timeout(wait_ms)
            try:
                target.evaluate("() => window.__agent_move_cursor && window.__agent_move_cursor(-100, -100, null)")
            except Exception:
                pass
            return f"Typed '{text}' into {selector}"
        except Exception as e:
            try:
                target.fill(selector, text, timeout=2000)
                self.page.wait_for_timeout(wait_ms)
                return f"Filled '{text}' into {selector}"
            except Exception as e2:
                return f"Failed to type into {selector}: {e}; {e2}"


    def get_render_error(self) -> str | None:
        """Check window.__PREVIEW_ERROR__, Sandpack overlays, React ErrorBoundary, page errors, and console errors."""
        # 1. Check top page explicit state machine error
        try:
            top_err = self.page.evaluate("() => window.__PREVIEW_ERROR__ || window.__RENDER_ERROR__ || null")
            if top_err:
                return str(top_err).strip()
        except Exception:
            pass

        # 2. Check for Sandpack error overlay element on top page or frames
        try:
            sp_error = self.page.locator(".sp-error, .sp-error-message, .sp-overlay, [class*='error-overlay']").first
            if sp_error.is_visible(timeout=200):
                text = sp_error.inner_text().strip()
                if any(k in text.lower() for k in ["error", "wrong", "exception", "failed"]):
                    return text
        except Exception:
            pass

        # 3. Check inside target frame (works for BOTH ViteSandbox main_frame AND Sandpack iframe!)
        target = self.get_target_frame()
        if target != self.page.main_frame:
            try:
                frame_err = target.evaluate("() => window.__PREVIEW_ERROR__ || window.__RENDER_ERROR__ || null")
                if frame_err:
                    return str(frame_err).strip()
            except Exception:
                pass

        try:
            dom_err = target.evaluate("""() => {
                const sp = document.querySelector('.sp-error, .sp-error-message, .sp-overlay, [class*="error-overlay"], [class*="error-boundary"]');
                if (sp && sp.innerText && sp.innerText.trim().length > 0) {
                    return sp.innerText.trim();
                }
                const bodyText = (document.body ? document.body.innerText : '').trim();
                const lowerBody = bodyText.toLowerCase();
                // Detect React ErrorBoundary fallback screens even when the app caught the exception internally
                const hasBoundaryScreen = (
                    (lowerBody.includes('something went wrong') && (lowerBody.includes('reload') || lowerBody.includes('unexpected error') || bodyText.length < 360)) ||
                    lowerBody.includes('hit an unexpected error while rendering') ||
                    lowerBody.includes('unexpected application error') ||
                    lowerBody.includes('must be used inside') ||
                    lowerBody.includes('must be used within')
                );
                if (hasBoundaryScreen) {
                    return bodyText.substring(0, 400);
                }
                const errorHeadings = Array.from(document.querySelectorAll('h1, h2, h3, pre'));
                for (const el of errorHeadings) {
                    const txt = (el.innerText || '').trim();
                    if (
                        txt.includes('is not a function') ||
                        txt.includes('Cannot read properties of undefined') ||
                        txt.includes('Cannot read properties of null')
                    ) {
                        return txt.substring(0, 400);
                    }
                }
                return null;
            }""")
            if dom_err:
                # Enrich generic "Something went wrong" screen with the exact JS error from console if available
                if "something went wrong" in str(dom_err).lower() and self.console_errors:
                    for c_err in reversed(self.console_errors):
                        if any(k in c_err.lower() for k in ("error:", "must be used", "render error", "typeerror", "referenceerror")):
                            return f"{c_err[:350]}"
                return str(dom_err).strip()
        except Exception:
            pass

        # 4. Check for uncaught Playwright page errors
        if getattr(self, "page_errors", None):
            for p_err in reversed(self.page_errors):
                if any(ign in p_err.lower() for ign in ["failed to load resource", "net::err", "favicon"]):
                    continue
                return p_err

        # 5. Check console errors for fatal JavaScript / React Context / ErrorBoundary runtime exceptions
        if self.console_errors:
            for c_err in reversed(self.console_errors):
                lower_c = c_err.lower()
                if any(ign in lower_c for ign in ["failed to load resource", "net::err", "favicon"]):
                    continue
                if any(k in lower_c for k in [
                    "is not a function",
                    "typeerror:",
                    "referenceerror:",
                    "syntaxerror:",
                    "rangeerror:",
                    "uncaught",
                    "something went wrong",
                    "must be used inside",
                    "must be used within",
                    "render error",
                    "invalid hook call",
                    "minified react error",
                    "maximum update depth exceeded",
                    "error: ",
                ]):
                    return c_err

        return None

    # ── DOM Inspection ────────────────────────────────────────────

    def inspect_dom(self) -> dict:
        """Extract structural information from the rendered component."""
        self._hide_host_dev_overlays()
        target = self.get_target_frame()
        return target.evaluate(r"""() => {
            const result = {
                title: document.title,
                render_error: window.__RENDER_ERROR__ || null,
                body_text_length: document.body ? document.body.innerText.length : 0,
                visible_headings: [],
                nav_links: [],
                empty_containers: 0,
                overflow_issues: 0,
            };

            // Collect headings
            document.querySelectorAll('h1, h2, h3').forEach(h => {
                result.visible_headings.push({
                    tag: h.tagName,
                    text: h.innerText.trim().substring(0, 100)
                });
            });

            // Collect nav/sidebar links — look in common nav containers
            const navAreas = document.querySelectorAll(
                'nav, aside, [class*="sidebar"], [class*="Sidebar"], [class*="nav"], [class*="Nav"], [role="navigation"]'
            );
            navAreas.forEach(nav => {
                nav.querySelectorAll('a, button, [role="button"], [role="tab"], li > span, li > div').forEach(el => {
                    const text = el.innerText.trim();
                    const title = el.getAttribute('title') || '';
                    const aria = el.getAttribute('aria-label') || '';
                    const label = text || title || aria;
                    if (label && label.length > 0 && label.length < 60) {
                        result.nav_links.push({
                            tag: el.tagName.toLowerCase(),
                            text: label,
                            selector: _buildSelector(el)
                        });
                    }
                });
            });

            // Check for empty containers (potential rendering failures)
            document.querySelectorAll('div, section, main, article').forEach(el => {
                const rect = el.getBoundingClientRect();
                if (el.children.length === 0 && el.innerText.trim() === '' &&
                    rect.height > 50 && rect.width > 50) {
                    result.empty_containers++;
                }
            });

            // Check for broken images
            const brokenImages = [];
            const brokenLogos = [];
            document.querySelectorAll('img').forEach(img => {
                if (img.complete && (img.naturalWidth === 0 || img.naturalHeight === 0)) {
                    const srcStr = img.src ? img.src.substring(0, 100) : (img.alt || 'unknown image');
                    brokenImages.push(srcStr);

                    // Check if this is a brand logo in header, nav, sidebar, or with logo in alt/class
                    const alt = (img.alt || '').toLowerCase();
                    const cls = (img.className || '').toLowerCase();
                    const inBrandContainer = img.closest('header, nav, aside, [class*="sidebar"], [class*="Sidebar"], [class*="brand"], [class*="Brand"]');
                    if (alt.includes('logo') || cls.includes('logo') || inBrandContainer) {
                        brokenLogos.push({
                            selector: _buildSelector(img),
                            issue: `Brand logo image failed to load (HTTP error or broken asset): ${srcStr}`
                        });
                    }
                }
            });
            result.broken_images = brokenImages;

            // Check for duplicate non-avatar card/feature images (e.g. same photo pasted across 3-4 sibling cards)
            const duplicateImageIssues = [];
            const largeImgEntries = [];
            document.querySelectorAll('img').forEach(img => {
                if (!img.complete || img.naturalWidth === 0 || !img.src) return;
                const st = window.getComputedStyle(img);
                if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') < 0.15) return;
                const r = img.getBoundingClientRect();
                // Exclude small avatars, icons, and nav/header brand logos
                if (r.width < 110 || r.height < 70) return;
                const alt = (img.alt || '').toLowerCase();
                const cls = (typeof img.className === 'string' ? img.className : '').toLowerCase();
                if (alt.includes('logo') || cls.includes('logo') || img.closest('header, nav')) return;
                if (cls.includes('rounded-full') && r.width <= 120 && r.height <= 120) return;
                const normSrc = img.src.split('?')[0];
                if (!normSrc || normSrc.startsWith('data:image/svg')) return;
                largeImgEntries.push({ el: img, normSrc, alt: (img.alt || '').trim().slice(0, 40) });
            });
            const srcGroups = new Map();
            for (const entry of largeImgEntries) {
                if (!srcGroups.has(entry.normSrc)) srcGroups.set(entry.normSrc, []);
                srcGroups.get(entry.normSrc).push(entry);
            }
            for (const [normSrc, group] of srcGroups.entries()) {
                if (group.length >= 3) {
                    const alts = group.map(g => g.alt || 'card').slice(0, 4).join(', ');
                    duplicateImageIssues.push(
                        `Exact same card/feature image repeated ${group.length}x across page (${alts}) — assign a unique manifest visual per card`
                    );
                } else if (group.length === 2) {
                    // Check if the 2 identical images live in sibling cards of the same grid/flex row
                    const a = group[0].el;
                    const b = group[1].el;
                    let sharedClose = false;
                    let pa = a.parentElement;
                    for (let depth = 0; depth < 4 && pa; depth++) {
                        if (pa.contains(b)) {
                            sharedClose = true;
                            break;
                        }
                        pa = pa.parentElement;
                    }
                    if (sharedClose) {
                        const alts = group.map(g => g.alt || 'card').join(', ');
                        duplicateImageIssues.push(
                            `Sibling cards reuse the exact same image (${alts}) — give each card its own unique manifest image`
                        );
                    }
                }
            }
            result.duplicate_image_issues = duplicateImageIssues.slice(0, 4);

            // Check for broken or invisible brand logo emblems
            const brandSVGs = document.querySelectorAll(
                'header svg, aside svg, nav svg, [class*="sidebar"] svg, [class*="Sidebar"] svg, [class*="brand"] svg'
            );
            brandSVGs.forEach(svg => {
                const rect = svg.getBoundingClientRect();
                const isVisibleContainer = svg.offsetParent !== null || (window.getComputedStyle(svg).display !== 'none');
                if (!isVisibleContainer) return;

                if (rect.width > 0 && rect.height > 0 && rect.width < 100 && rect.height < 100) {
                    const gradientRefs = svg.querySelectorAll('[fill*="url("], [stroke*="url("]');
                    let hasBrokenRef = false;
                    gradientRefs.forEach(el => {
                        const fill = el.getAttribute('fill') || '';
                        const match = fill.match(/url\(#([^)]+)\)/);
                        if (match) {
                            const gradId = match[1];
                            const def = document.getElementById(gradId);
                            if (!def) {
                                hasBrokenRef = true;
                            } else {
                                const hiddenParent = def.closest('[style*="display: none"], .hidden');
                                if (hiddenParent && !hiddenParent.contains(svg)) {
                                    hasBrokenRef = true;
                                }
                            }
                        }
                    });

                    const shapes = Array.from(svg.querySelectorAll('path, rect, circle, polygon'));
                    const hasVisibleShape = shapes.some(s => {
                        const style = window.getComputedStyle(s);
                        const fill = style.fill;
                        const stroke = style.stroke;
                        const isFillVisible = fill && fill !== 'none' && fill !== 'rgba(0, 0, 0, 0)' && fill !== 'transparent';
                        const isStrokeVisible = stroke && stroke !== 'none' && stroke !== 'rgba(0, 0, 0, 0)' && stroke !== 'transparent';
                        return isFillVisible || isStrokeVisible;
                    });

                    if (hasBrokenRef || (!hasVisibleShape && shapes.length > 0)) {
                        brokenLogos.push({
                            selector: _buildSelector(svg),
                            issue: hasBrokenRef ? 'SVG logo references gradient in hidden container (display:none)' : 'SVG logo has no visible fill or stroke'
                        });
                    }
                }
            });
            result.broken_logos = brokenLogos;

            // Check for awkward multi-line text wrapping in nav/sidebar buttons
            const awkwardWraps = [];
            document.querySelectorAll('aside button, nav button, aside a, nav a').forEach(el => {
                const spans = el.querySelectorAll('span, p, div');
                spans.forEach(s => {
                    if (s.children.length === 0 && s.innerText.trim().length > 0) {
                        const lines = Math.round(s.offsetHeight / (parseFloat(window.getComputedStyle(s).lineHeight) || 20));
                        if (lines > 1) {
                            awkwardWraps.push(s.innerText.trim());
                        }
                    }
                });
            });
            result.awkward_nav_wraps = awkwardWraps;

            // Discover theme toggle buttons (handles text, aria-labels, titles, testids, and icon SVGs)
            const themeToggles = [];
            document.querySelectorAll('button, [role="button"]').forEach(btn => {
                const txt = (btn.innerText || '').toLowerCase().trim();
                const aria = (btn.getAttribute('aria-label') || '').toLowerCase();
                const title = (btn.getAttribute('title') || '').toLowerCase();
                const testId = (btn.getAttribute('data-testid') || '').toLowerCase();
                const btnId = (btn.getAttribute('id') || '').toLowerCase();
                const html = (btn.innerHTML || '').toLowerCase();
                const isTheme = (
                    txt === 'light' || txt === 'dark' || txt === 'dark mode' || txt === 'light mode' || txt === 'theme' ||
                    aria.includes('theme') || aria.includes('dark mode') || aria.includes('light mode') ||
                    title.includes('theme') || title.includes('dark mode') || title.includes('light mode') ||
                    testId.includes('theme') || btnId.includes('theme') ||
                    html.includes('lucide-sun') || html.includes('lucide-moon') ||
                    html.includes('lucide-sun-medium') || html.includes('lucide-moon-star')
                );
                if (isTheme) {
                    const label = btn.innerText.trim() || title || aria || (html.includes('moon') ? 'Dark Mode' : 'Light Mode');
                    themeToggles.push({
                        text: label,
                        selector: _buildSelector(btn)
                    });
                }
            });
            result.theme_toggles = themeToggles;

            // Discover collapse / expand / sidebar toggle buttons
            const collapseToggles = [];
            document.querySelectorAll('button, [role="button"]').forEach(btn => {
                const title = (btn.getAttribute('title') || '').toLowerCase();
                const aria = (btn.getAttribute('aria-label') || '').toLowerCase();
                const cls = (btn.className || '').toLowerCase();
                const html = (btn.innerHTML || '').toLowerCase();
                const isCollapseBtn = (
                    title.includes('collapse') || title.includes('expand') || title.includes('toggle sidebar') ||
                    aria.includes('collapse') || aria.includes('expand') || aria.includes('toggle sidebar') ||
                    ((html.includes('chevron-left') || html.includes('chevron-right')) && (title || aria || cls.includes('sidebar') || btn.closest('aside, nav, [class*="sidebar"], [class*="Sidebar"]'))) ||
                    (html.includes('panel-left') || html.includes('panel-right'))
                );
                if (isCollapseBtn) {
                    collapseToggles.push({
                        text: btn.getAttribute('title') || btn.getAttribute('aria-label') || 'Toggle Sidebar',
                        selector: _buildSelector(btn)
                    });
                }
            });
            result.collapse_toggles = collapseToggles;

            // Check for content overflow
            document.querySelectorAll('div, section, main, article').forEach(el => {
                if (el.scrollWidth > el.clientWidth + 20 && el.clientWidth > 100) {
                    result.overflow_issues++;
                }
            });

            // Check for page-level horizontal overflow (critical for mobile viewport audit)
            const docWidth = document.documentElement ? document.documentElement.scrollWidth : 0;
            const bodyWidth = document.body ? document.body.scrollWidth : 0;
            const winWidth = window.innerWidth || (document.documentElement ? document.documentElement.clientWidth : 0);
            result.has_horizontal_page_overflow = (docWidth > winWidth + 5) || (bodyWidth > winWidth + 5);
            result.viewport_width = winWidth;

            // Check for duplicate outer navigation shells (e.g. two full-height sidebars or duplicate brand logos)
            const dupShellIssues = [];
            if (winWidth >= 900) {
                const visibleSidebars = Array.from(document.querySelectorAll('aside, nav[class*="sidebar" i], div[class*="sidebar" i]'))
                    .filter(el => {
                        const st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') < 0.2) return false;
                        const r = el.getBoundingClientRect();
                        return r.width >= 150 && r.width <= 380 && r.height >= 420 && r.left < 520;
                    });
                // Filter out parent/child nested duplicates of the same DOM element
                const distinctSidebars = visibleSidebars.filter(el => !visibleSidebars.some(other => other !== el && other.contains(el)));
                if (distinctSidebars.length >= 2) {
                    const lefts = distinctSidebars.map(el => Math.round(el.getBoundingClientRect().left)).sort((a, b) => a - b);
                    if (lefts[1] - lefts[0] >= 120) {
                        dupShellIssues.push(`Detected ${distinctSidebars.length} side-by-side full-height sidebars at x=${lefts.join(', ')}px (duplicate navigation shell).`);
                    }
                }
            }
            result.duplicate_shell_issues = dupShellIssues;

            // Deterministic Chart & Bar Visibility Audit:
            // Catches (1) collapsed/transparent Recharts series, (2) invalid bare CSS var(--*) colors
            // that resolved to transparent, and (3) custom HTML/CSS bar/funnel charts whose sized bars
            // all rendered with rgba(0, 0, 0, 0) (completely invisible).
            const chartIssues = [];
            const isTransparentColor = (c) => {
                if (!c) return true;
                const low = c.trim().toLowerCase();
                return low === 'none' || low === 'transparent' || low === 'rgba(0, 0, 0, 0)' || low === 'rgba(0,0,0,0)';
            };

            // (1) Recharts surfaces
            document.querySelectorAll('.recharts-wrapper').forEach((wrap) => {
                const st = window.getComputedStyle(wrap);
                if (st.display === 'none' || st.visibility === 'hidden') return;
                const r = wrap.getBoundingClientRect();
                if (r.width < 10 || r.height < 10) {
                    chartIssues.push(`Recharts container collapsed to ${Math.round(r.width)}x${Math.round(r.height)}px (set explicit numeric height on ResponsiveContainer)`);
                    return;
                }
                const seriesNodes = Array.from(wrap.querySelectorAll(
                    '.recharts-bar-rectangle path, .recharts-area-curve, .recharts-area-area, ' +
                    '.recharts-line-curve, .recharts-pie-sector path, .recharts-funnel-trapezoid path, ' +
                    '.recharts-scatter-symbol path, .recharts-radar-polygon path'
                ));
                if (seriesNodes.length > 0) {
                    const anyVisible = seriesNodes.some((node) => {
                        const nr = node.getBoundingClientRect();
                        if (nr.width < 1 && nr.height < 1) return false;
                        const ns = window.getComputedStyle(node);
                        return !isTransparentColor(ns.fill) || !isTransparentColor(ns.stroke);
                    });
                    if (!anyVisible) {
                        chartIssues.push(`Recharts chart (${seriesNodes.length} series shapes) rendered completely transparent/invisible — wrap RGB triplet CSS variables in rgb(var(--chart-1)) instead of bare var(--chart-1)`);
                    }
                }
            });

            // (2) Invalid bare `var(--...)` inline styles/fills that evaluated to transparent
            const invalidBareVarTokens = new Set();
            let invalidBareVarCount = 0;
            const bareBgVarRe = /background(?:-color)?\s*:\s*var\(\s*(--[a-z0-9_-]+)\s*\)/i;
            const bareSvgVarRe = /^(?:var\(\s*(--[a-z0-9_-]+)\s*\))$/i;
            document.querySelectorAll('[style*="var(--"], svg [fill*="var(--"], svg [stroke*="var(--"]').forEach((el) => {
                const r = el.getBoundingClientRect();
                if (r.width < 6 || r.height < 6) return;
                const cs = window.getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden') return;

                const inlineStyle = el.getAttribute('style') || '';
                const bgMatch = inlineStyle.match(bareBgVarRe);
                if (bgMatch && isTransparentColor(cs.backgroundColor) && (!cs.backgroundImage || cs.backgroundImage === 'none')) {
                    invalidBareVarCount++;
                    invalidBareVarTokens.add(bgMatch[1]);
                }

                const fillAttr = (el.getAttribute('fill') || '').trim();
                const fillMatch = fillAttr.match(bareSvgVarRe);
                if (fillMatch && isTransparentColor(cs.fill)) {
                    invalidBareVarCount++;
                    invalidBareVarTokens.add(fillMatch[1]);
                }
                const strokeAttr = (el.getAttribute('stroke') || '').trim();
                const strokeMatch = strokeAttr.match(bareSvgVarRe);
                if (strokeMatch && isTransparentColor(cs.stroke)) {
                    invalidBareVarCount++;
                    invalidBareVarTokens.add(strokeMatch[1]);
                }
            });
            if (invalidBareVarCount > 0) {
                const tokenList = Array.from(invalidBareVarTokens).slice(0, 5).join(', ');
                chartIssues.push(
                    `${invalidBareVarCount} visible element(s) used invalid bare CSS var color (${tokenList}) that resolved to transparent — wrap RGB triplets as rgb(var(--...))`
                );
            }

            // (3) Custom HTML/CSS bar & funnel charts whose sized bars all rendered transparent
            const checkedGroups = new Set();
            document.querySelectorAll('div').forEach((container) => {
                if (container.children.length < 3 || container.children.length > 16) return;
                if (checkedGroups.has(container)) return;
                const barLeaves = [];
                for (const child of Array.from(container.children)) {
                    const candidates = Array.from(child.querySelectorAll('div')).filter((d) => {
                        if (d.children.length > 0 || (d.innerText || '').trim().length > 0) return false;
                        const s = (d.getAttribute('style') || '').toLowerCase();
                        if (!s.includes('height')) return false;
                        const dr = d.getBoundingClientRect();
                        return dr.width >= 8 && dr.height >= 10 && dr.height <= 420;
                    });
                    if (candidates.length === 1) {
                        barLeaves.push(candidates[0]);
                    }
                }
                if (barLeaves.length >= 3) {
                    const heights = barLeaves.map((b) => Math.round(b.getBoundingClientRect().height));
                    const minH = Math.min(...heights);
                    const maxH = Math.max(...heights);
                    if (maxH - minH >= 6) {
                        checkedGroups.add(container);
                        const allInvisible = barLeaves.every((b) => {
                            const bs = window.getComputedStyle(b);
                            const bw = Math.max(
                                parseFloat(bs.borderTopWidth || '0'),
                                parseFloat(bs.borderBottomWidth || '0'),
                                parseFloat(bs.borderLeftWidth || '0'),
                                parseFloat(bs.borderRightWidth || '0')
                            );
                            const hasBorder = bw >= 1.5 && !isTransparentColor(bs.borderTopColor);
                            return isTransparentColor(bs.backgroundColor) && (!bs.backgroundImage || bs.backgroundImage === 'none') && !hasBorder;
                        });
                        if (allInvisible) {
                            chartIssues.push(
                                `Bar/funnel chart has ${barLeaves.length} data-sized bars (heights ${minH}px..${maxH}px) that ALL rendered completely transparent — bars are invisible (check backgroundColor / rgb(var(--chart-*)))`
                            );
                        }
                    }
                }
            });
            result.chart_issues = chartIssues.slice(0, 6);

            // Build a reasonably unique CSS selector for an element
            function _buildSelector(el, depth) {
                depth = depth || 0;
                if (depth > 4) return el.tagName.toLowerCase();
                if (el.id) return '#' + CSS.escape(el.id);
                const tag = el.tagName.toLowerCase();
                const parent = el.parentElement;
                if (!parent || parent === document.body) return tag;
                const siblings = Array.from(parent.children);
                const sameTag = siblings.filter(s => s.tagName === el.tagName);
                const idx = sameTag.indexOf(el);
                const suffix = sameTag.length > 1
                    ? tag + ':nth-of-type(' + (idx + 1) + ')'
                    : tag;
                return _buildSelector(parent, depth + 1) + ' > ' + suffix;
            }

            return result;
        }""")

    def discover_nav_links(self) -> list[dict]:
        """Find clickable navigation elements in the current page."""
        dom = self.inspect_dom()
        return dom.get("nav_links", [])

    # ── Automated Audit ───────────────────────────────────────────

    def run_full_audit(
        self,
        server_url: str,
        max_clicks: int = 5,
        verification_contract: dict | None = None,
        is_revision: bool = False,
    ) -> dict:
        """
        Automated multi-state visual audit:

        1. Navigate to target URL → wait for ready → screenshot → inspect DOM
        2. Discover sidebar/nav links
        3. Click each (up to max_clicks) → screenshot → inspect
        4. Collect all evidence for the visual critic

        Returns a dict with screenshots, dom_reports, console_errors,
        and render_error (if any).
        """
        self.start_screencast()
        try:
            return self._execute_audit(
                server_url,
                max_clicks=max_clicks,
                verification_contract=verification_contract,
                is_revision=is_revision,
            )
        finally:
            self.stop_screencast()

    def _execute_audit(
        self,
        server_url: str,
        max_clicks: int = 5,
        verification_contract: dict | None = None,
        is_revision: bool = False,
    ) -> dict:
        # Step 1: Initial render
        self.current_action = "Loading prototype..."
        self.navigate(server_url)
        self.inject_visual_cursor()
        render_error = self.get_render_error()

        if render_error:
            self.screenshot("error_state")
            return {
                "render_error": render_error,
                "screenshots": self.screenshots,
                "dom_reports": [],
                "console_errors": self.console_errors,
                "nav_links_found": 0,
            }


        self.screenshot("initial_state")
        initial_dom = self.inspect_dom()
        dom_reports = [{"state": "initial_desktop_1280x800", **initial_dom}]

        # Step 1.5: Mobile Viewport Audit (375x812 - modern mobile standard)
        # On surgical revisions, only run mobile audit if the verification contract specifically targets mobile/responsive/overflow.
        contract_blob = str(verification_contract or "").lower()
        should_run_mobile_audit = (not is_revision) or any(
            k in contract_blob for k in ("mobile", "responsive", "overflow", "375", "drawer")
        )
        if should_run_mobile_audit:
            try:
                self.page.set_viewport_size({"width": 375, "height": 812})
                self.page.wait_for_timeout(400)
                self.screenshot("mobile_viewport")
                mobile_dom = self.inspect_dom()

                # Test mobile drawer/hamburger if present
                mobile_menu_clicked = False
                target = self.get_target_frame()
                try:
                    menu_selectors = [
                        "button[aria-label*='menu' i]",
                        "button[aria-label*='sidebar' i]",
                        "button[aria-label*='nav' i]",
                        "button[aria-label*='drawer' i]",
                        "button:has(svg.lucide-menu)",
                        "button:has(svg[class*='menu'])",
                        "[data-testid*='mobile-menu']",
                        "[data-testid*='hamburger']",
                        "header button",
                    ]
                    for sel in menu_selectors:
                        try:
                            btn = target.locator(sel).first
                            if btn.is_visible(timeout=200):
                                btn_text = (btn.inner_text() or "").lower()
                                btn_aria = (btn.get_attribute("aria-label") or "").lower()
                                if any(k in btn_text or k in btn_aria for k in ["theme", "light", "dark", "mode"]):
                                    continue
                                btn.click(timeout=1500)
                                self.page.wait_for_timeout(400)
                                self.screenshot("mobile_drawer_open")
                                mobile_menu_clicked = True
                                break
                        except Exception:
                            continue
                except Exception as drawer_err:
                    print(f"[BrowserAgent] Mobile drawer test note: {drawer_err}")

                dom_reports.append({
                    "state": "mobile_viewport_375x812" + ("_with_drawer" if mobile_menu_clicked else ""),
                    "mobile_audit": {
                        "viewport": "375x812",
                        "overflow_issues": mobile_dom.get("overflow_issues", 0),
                        "has_horizontal_page_overflow": mobile_dom.get("has_horizontal_page_overflow", False),
                        "mobile_menu_tested": mobile_menu_clicked,
                    },
                    **mobile_dom,
                })
            except Exception as mobile_err:
                print(f"[BrowserAgent] Mobile audit warning: {mobile_err}")
            finally:
                # Safely restore standard desktop viewport
                try:
                    self.page.set_viewport_size({"width": 1280, "height": 800})
                    self.page.wait_for_timeout(300)
                except Exception:
                    pass

        # Step 2: Discover navigation links
        nav_links = initial_dom.get("nav_links", [])
        unique_links: list[dict] = []
        seen_texts: set[str] = set()
        for link in nav_links:
            text = link["text"]
            if text not in seen_texts:
                seen_texts.add(text)
                unique_links.append(link)

        # Step 2.5: Test theme toggle if present
        theme_toggles = initial_dom.get("theme_toggles", [])
        if theme_toggles:
            target = self.get_target_frame()
            try:
                # Capture a rich visual fingerprint of the BEFORE state
                initial_snapshot = target.evaluate(
                    """() => {
                        const body = document.body;
                        const root = document.getElementById('root') || body;
                        const appWrapper = root.firstElementChild || root;
                        const bodyBg = window.getComputedStyle(body).backgroundColor;
                        const rootBg = window.getComputedStyle(root).backgroundColor;
                        const appWrapperBg = window.getComputedStyle(appWrapper).backgroundColor;
                        // Also sample the first card/panel and sidebar for broader signal
                        const card = document.querySelector('[class*="bg-white"], [class*="bg-slate"], [class*="bg-\\\\["], main > div > div, .card, [class*="Card"]');
                        const sidebar = document.querySelector('aside, nav, [class*="sidebar"], [class*="Sidebar"]');
                        return {
                            bodyBg: bodyBg,
                            rootBg: rootBg,
                            appWrapperBg: appWrapperBg,
                            cardBg: card ? window.getComputedStyle(card).backgroundColor : null,
                            sidebarBg: sidebar ? window.getComputedStyle(sidebar).backgroundColor : null,
                            hasDarkClass: document.documentElement.classList.contains('dark') || Boolean(document.querySelector('.dark')),
                            bodyText: (body.innerText || '').substring(0, 200),
                        };
                    }"""
                )

                # Prefer clicking the opposite theme
                toggle_btn = None
                for t in theme_toggles:
                    txt = t.get("text", "").lower()
                    if initial_snapshot.get("hasDarkClass") and "light" in txt:
                        toggle_btn = t
                        break
                    elif not initial_snapshot.get("hasDarkClass") and "dark" in txt:
                        toggle_btn = t
                        break
                if not toggle_btn:
                    toggle_btn = theme_toggles[0]

                click_res = self.click(toggle_btn["selector"], wait_ms=600)
                if "Failed" not in click_res:
                    self.screenshot("after_theme_toggle")

                    # Capture the AFTER snapshot using the same fingerprint
                    after_snapshot = target.evaluate(
                        """() => {
                            const body = document.body;
                            const root = document.getElementById('root') || body;
                            const appWrapper = root.firstElementChild || root;
                            const bodyBg = window.getComputedStyle(body).backgroundColor;
                            const rootBg = window.getComputedStyle(root).backgroundColor;
                            const appWrapperBg = window.getComputedStyle(appWrapper).backgroundColor;
                            const card = document.querySelector('[class*="bg-white"], [class*="bg-slate"], [class*="bg-\\\\["], main > div > div, .card, [class*="Card"]');
                            const sidebar = document.querySelector('aside, nav, [class*="sidebar"], [class*="Sidebar"]');
                            return {
                                bodyBg: bodyBg,
                                rootBg: rootBg,
                                appWrapperBg: appWrapperBg,
                                cardBg: card ? window.getComputedStyle(card).backgroundColor : null,
                                sidebarBg: sidebar ? window.getComputedStyle(sidebar).backgroundColor : null,
                                hasDarkClass: document.documentElement.classList.contains('dark') || Boolean(document.querySelector('.dark')),
                            };
                        }"""
                    )

                    # Determine if theme actually changed by comparing multiple signals
                    bg_changed = (
                        initial_snapshot.get("bodyBg") != after_snapshot.get("bodyBg") or
                        initial_snapshot.get("rootBg") != after_snapshot.get("rootBg") or
                        (
                            initial_snapshot.get("appWrapperBg") and
                            after_snapshot.get("appWrapperBg") and
                            initial_snapshot.get("appWrapperBg") != after_snapshot.get("appWrapperBg")
                        )
                    )
                    card_changed = (
                        initial_snapshot.get("cardBg") is not None and
                        after_snapshot.get("cardBg") is not None and
                        initial_snapshot.get("cardBg") != after_snapshot.get("cardBg")
                    )
                    class_changed = initial_snapshot.get("hasDarkClass") != after_snapshot.get("hasDarkClass")
                    theme_changed = bg_changed or card_changed or class_changed

                    theme_dom = self.inspect_dom()
                    dom_reports.append({
                        "state": f"after_theme_toggle ({toggle_btn.get('text')})",
                        "theme_audit": {
                            "button": toggle_btn.get("text"),
                            "initial_bg": initial_snapshot.get("bodyBg"),
                            "new_bg": after_snapshot.get("bodyBg"),
                            "initial_root_bg": initial_snapshot.get("rootBg"),
                            "new_root_bg": after_snapshot.get("rootBg"),
                            "initial_card_bg": initial_snapshot.get("cardBg"),
                            "new_card_bg": after_snapshot.get("cardBg"),
                            "initial_dark_class": initial_snapshot.get("hasDarkClass"),
                            "new_dark_class": after_snapshot.get("hasDarkClass"),
                            "bg_changed": bg_changed,
                            "card_changed": card_changed,
                            "class_changed": class_changed,
                            "theme_changed": theme_changed,
                        },
                        **theme_dom,
                    })

                    # Immediate post-interaction health check
                    render_err = self.get_render_error()
                    if render_err:
                        self.screenshot("error_after_theme_toggle")
                        return {
                            "render_error": render_err,
                            "screenshots": self.screenshots,
                            "dom_reports": dom_reports,
                            "console_errors": self.console_errors,
                            "nav_links_found": len(unique_links),
                        }
            except Exception as theme_err:
                print(f"[BrowserAgent] Theme toggle audit failed: {theme_err}")

        # Step 2.6: Test sidebar collapse/expand toggle if present
        collapse_toggles = initial_dom.get("collapse_toggles", [])
        if collapse_toggles:
            col_btn = collapse_toggles[0]
            try:
                click_res = self.click(col_btn["selector"], wait_ms=500)
                if "Failed" not in click_res:
                    render_err = self.get_render_error()
                    if render_err:
                        self.screenshot("error_sidebar_collapse")
                        return {
                            "render_error": render_err,
                            "screenshots": self.screenshots,
                            "dom_reports": dom_reports,
                            "console_errors": self.console_errors,
                            "nav_links_found": len(unique_links),
                        }
                    self.screenshot("after_sidebar_collapse")
                    col_dom = self.inspect_dom()
                    dom_reports.append({
                        "state": f"after_sidebar_collapse ({col_btn.get('text', 'collapse')})",
                        **col_dom,
                    })
                    # Re-click to verify smooth restore/expansion
                    self.click(col_btn["selector"], wait_ms=400)
                    render_err = self.get_render_error()
                    if render_err:
                        self.screenshot("error_sidebar_expand")
                        return {
                            "render_error": render_err,
                            "screenshots": self.screenshots,
                            "dom_reports": dom_reports,
                            "console_errors": self.console_errors,
                            "nav_links_found": len(unique_links),
                        }
            except Exception as col_err:
                print(f"[BrowserAgent] Sidebar collapse audit failed: {col_err}")

        # Step 2.8: Target Page Navigation (Navigate to sub-page before executing page-specific interactions)
        target_pages: list[str] = []
        if verification_contract and isinstance(verification_contract, dict):
            target_pages = verification_contract.get("target_pages") or []

        if target_pages:
            target_pages_lower = [tp.strip().lower() for tp in target_pages if tp.strip()]
            for link in unique_links:
                lt = (link.get("text") or "").strip().lower()
                if any(tp in lt or lt in tp for tp in target_pages_lower):
                    click_res = self.click(link["selector"])
                    if "Failed" not in click_res:
                        render_err = self.get_render_error()
                        if render_err:
                            self.screenshot("error_after_target_nav")
                            return {
                                "render_error": render_err,
                                "screenshots": self.screenshots,
                                "dom_reports": dom_reports,
                                "console_errors": self.console_errors,
                                "contract_results": [],
                                "nav_links_found": len(unique_links),
                            }
                        safe_name = link["text"].lower().replace(" ", "_")[:20]
                        name = f"nav_target_{safe_name}"
                        self.screenshot(name)
                        nav_dom = self.inspect_dom()
                        dom_reports.append({
                            "state": f"after_nav_to_target: {link['text']}",
                            **nav_dom,
                        })

        # Step 2.9: Execute Verification Contract interactions on the active page
        contract_results = []
        if verification_contract and verification_contract.get("interactions"):
            target = self.get_target_frame()
            for idx, inter in enumerate(verification_contract["interactions"]):
                step_desc = inter.get("description", f"Interaction {idx + 1}")
                sel = inter.get("target", "")
                action = inter.get("action", "click")
                val = inter.get("value")

                try:
                    if action == "click":
                        click_res = self.click(sel, wait_ms=500, label=step_desc)
                    elif action == "type" and val:
                        click_res = self.type_text(sel, val, wait_ms=400, label=step_desc)
                    else:
                        click_res = self.click(sel, wait_ms=400, label=step_desc)

                    render_err = self.get_render_error()
                    if render_err:
                        self.screenshot(f"error_contract_step_{idx}")
                        return {
                            "render_error": render_err,
                            "screenshots": self.screenshots,
                            "dom_reports": dom_reports,
                            "console_errors": self.console_errors,
                            "contract_results": contract_results,
                            "nav_links_found": len(unique_links),
                        }

                    self.screenshot(f"contract_step_{idx}")
                    step_dom = self.inspect_dom()
                    contract_results.append({
                        "step": step_desc,
                        "target": sel,
                        "action": action,
                        "status": "passed",
                        "screenshot": f"contract_step_{idx}",
                    })
                    dom_reports.append({
                        "state": f"contract_step_{idx}: {step_desc}",
                        **step_dom,
                    })
                except Exception as step_err:
                    contract_results.append({
                        "step": step_desc,
                        "target": sel,
                        "action": action,
                        "status": f"failed: {step_err}",
                    })

        # Step 3: Greenfield multi-page exploration (Turn 1 only)
        if not is_revision and not target_pages:
            for i, link in enumerate(unique_links[:max_clicks]):
                click_result = self.click(link["selector"])
                if "Failed" not in click_result:
                    render_err = self.get_render_error()
                    if render_err:
                        self.screenshot("error_after_nav_click")
                        return {
                            "render_error": render_err,
                            "screenshots": self.screenshots,
                            "dom_reports": dom_reports,
                            "console_errors": self.console_errors,
                            "contract_results": contract_results,
                            "nav_links_found": len(unique_links),
                        }
                    safe_name = link["text"].lower().replace(" ", "_")[:20]
                    name = f"nav_{i}_{safe_name}"
                    self.screenshot(name)
                    nav_dom = self.inspect_dom()
                    dom_reports.append({
                        "state": f"after_click: {link['text']}",
                        **nav_dom,
                    })

        return {
            "render_error": self.get_render_error(),
            "screenshots": self.screenshots,
            "dom_reports": dom_reports,
            "console_errors": self.console_errors,
            "contract_results": contract_results,
            "nav_links_found": len(unique_links),
        }

    # ── Layer 2: axe-core Accessibility & Geometry Auditors ───────

    _AXE_SOURCE_CACHE: str | None = None

    @classmethod
    def _load_axe_source(cls) -> str | None:
        if cls._AXE_SOURCE_CACHE is not None:
            return cls._AXE_SOURCE_CACHE or None
        from pathlib import Path
        here = Path(__file__).resolve()
        candidates = [
            here.parents[3] / "node_modules" / "axe-core" / "axe.min.js",
            here.parents[3] / "apps" / "web" / "node_modules" / "axe-core" / "axe.min.js",
            here.parents[2] / "node_modules" / "axe-core" / "axe.min.js",
        ]
        for c in candidates:
            if c.exists():
                cls._AXE_SOURCE_CACHE = c.read_text(encoding="utf-8")
                return cls._AXE_SOURCE_CACHE
        cls._AXE_SOURCE_CACHE = ""
        return None

    def run_axe_audit(self) -> dict:
        """
        Inject local vendored `axe-core` into the preview frame and run WCAG 2.1 A/AA checks.
        Zero external network calls, ~180-250ms per page.
        """
        axe_src = self._load_axe_source()
        if not axe_src:
            return {"available": False, "critical_count": 0, "serious_count": 0, "violations": []}

        target = self.get_target_frame()
        try:
            has_axe = target.evaluate("() => Boolean(window.axe && typeof window.axe.run === 'function')")
            if not has_axe:
                target.evaluate(axe_src)

            res = target.evaluate(
                """async () => {
                    if (!window.axe || typeof window.axe.run !== 'function') {
                        return { available: false, critical_count: 0, serious_count: 0, violations: [] };
                    }
                    const ignoredIds = new Set([
                        'document-title', 'html-has-lang', 'landmark-one-main',
                        'page-has-heading-one', 'region', 'bypass'
                    ]);
                    const raw = await window.axe.run(document, {
                        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] }
                    });
                    const violations = [];
                    let critical = 0;
                    let serious = 0;
                    for (const v of (raw.violations || [])) {
                        if (ignoredIds.has(v.id)) continue;
                        if (v.impact === 'critical') critical++;
                        else if (v.impact === 'serious') serious++;
                        else continue;
                        const firstNode = (v.nodes && v.nodes[0]) || {};
                        violations.push({
                            id: v.id,
                            impact: v.impact,
                            help: v.help,
                            nodes_count: (v.nodes || []).length,
                            sample: (firstNode.html || '').slice(0, 120),
                        });
                    }
                    return {
                        available: true,
                        critical_count: critical,
                        serious_count: serious,
                        violations: violations.slice(0, 8),
                    };
                }"""
            )
            return res if isinstance(res, dict) else {"available": False, "critical_count": 0, "serious_count": 0, "violations": []}
        except Exception as axe_err:
            print(f"[BrowserAgent] axe-core audit note: {axe_err}")
            return {"available": False, "critical_count": 0, "serious_count": 0, "violations": []}

    def audit_ui_geometry(self) -> dict:
        """
        Fast (~20ms) deterministic geometry & visual-craft probe inside the rendered DOM:
          - Blank cover boxes (large colored/gradient containers with 0 text, 0 SVG, 0 img)
          - Auto-opened floating popovers overlapping main content on initial load
          - Page richness / stub metrics (word count, interactive controls, card count, heading, hash)
        """
        target = self.get_target_frame()
        try:
            return target.evaluate(
                """() => {
                    const root = document.getElementById('root') || document.body;
                    const vw = window.innerWidth || 1280;
                    const vh = window.innerHeight || 800;

                    // 1. Detect blank colored/gradient cover boxes (plain empty rectangles)
                    const blankBoxes = [];
                    const divs = Array.from(root.querySelectorAll('div, section, figure, header'));
                    for (const el of divs) {
                        const rect = el.getBoundingClientRect();
                        if (rect.width < 160 || rect.height < 75 || rect.width > vw * 0.92 || rect.height > vh * 0.85) continue;
                        if (rect.bottom < 0 || rect.top > vh) continue;
                        const style = window.getComputedStyle(el);
                        if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) < 0.15) continue;
                        const hasGradient = style.backgroundImage && style.backgroundImage !== 'none';
                        const bg = style.backgroundColor || '';
                        const hasSolidBg = bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent';
                        if (!hasGradient && !hasSolidBg) continue;
                        const textLen = (el.innerText || '').trim().length;
                        const hasMedia = Boolean(el.querySelector('svg, img, canvas, video, iframe, input, button'));
                        if (textLen === 0 && !hasMedia && el.children.length === 0) {
                            // Ignore subtle decorative blurred glows and absolute photo scrim overlays
                            if (style.pointerEvents === 'none' || (style.filter && style.filter.includes('blur'))) continue;
                            if (style.position === 'absolute' || style.position === 'fixed') {
                                const parent = el.parentElement;
                                if (parent && ((parent.innerText || '').trim().length > 0 || parent.querySelector('img, svg, canvas, video'))) {
                                    continue;
                                }
                            }
                            blankBoxes.push({
                                w: Math.round(rect.width),
                                h: Math.round(rect.height),
                                bg: hasGradient ? 'gradient' : bg,
                                className: (typeof el.className === 'string' ? el.className : '').slice(0, 80),
                            });
                        }
                    }

                    // 2. Detect floating popovers/dropdowns stuck open over main content on initial render
                    const overlappingPopovers = [];
                    const mainEl = root.querySelector('main') || root;
                    const mainCards = Array.from(mainEl.querySelectorAll('section, article, [class*="card"], [class*="rounded-"]'))
                        .map(el => el.getBoundingClientRect())
                        .filter(r => r.width >= 140 && r.height >= 60 && r.top >= 40 && r.top < vh);

                    for (const el of divs) {
                        const style = window.getComputedStyle(el);
                        if (style.position !== 'absolute' && style.position !== 'fixed') continue;
                        if (style.pointerEvents === 'none' || style.display === 'none' || style.visibility === 'hidden') continue;
                        const z = parseInt(style.zIndex || '0', 10);
                        if (isNaN(z) || z < 10) continue;
                        const rect = el.getBoundingClientRect();
                        // Exclude full-width headers/navbars, sidebars, bottom navs, and small pills
                        if (rect.width < 160 || rect.height < 80) continue;
                        if (rect.width > vw * 0.7 || rect.height > vh * 0.7) continue;
                        if (rect.left <= 5 && rect.height > vh * 0.5) continue; // sidebar
                        if (rect.bottom >= vh - 5 && rect.width > vw * 0.5) continue; // bottom bar
                        const txt = (el.innerText || '').trim();
                        if (txt.length < 10) continue;
                        const overlaps = mainCards.some(c =>
                            rect.left < c.right - 12 && rect.right > c.left + 12 &&
                            rect.top < c.bottom - 12 && rect.bottom > c.top + 12
                        );
                        if (overlaps) {
                            overlappingPopovers.push({
                                text: txt.slice(0, 70),
                                w: Math.round(rect.width),
                                h: Math.round(rect.height),
                            });
                        }
                    }

                    // 3. Detect harsh dark/black wireframe borders on a light page (e.g. broken light-mode --border token)
                    const parseRgb = (str) => {
                        const m = (str || '').match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
                        if (!m) return null;
                        return {
                            r: parseInt(m[1], 10),
                            g: parseInt(m[2], 10),
                            b: parseInt(m[3], 10),
                            a: m[4] !== undefined ? parseFloat(m[4]) : 1.0,
                        };
                    };
                    const relLum = (c) => {
                        const lin = (v) => {
                            const s = v / 255;
                            return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
                        };
                        return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
                    };
                    const bodyBg = parseRgb(window.getComputedStyle(document.body).backgroundColor)
                        || parseRgb(window.getComputedStyle(root).backgroundColor);
                    const isLightCanvas = bodyBg && bodyBg.a > 0.5 && relLum(bodyBg) > 0.72;
                    let harshBordersCount = 0;
                    if (isLightCanvas) {
                        const bordered = Array.from(root.querySelectorAll('div, section, article, table, tr, aside, header'));
                        for (const el of bordered) {
                            const rect = el.getBoundingClientRect();
                            if (rect.width < 120 || rect.height < 36) continue;
                            const st = window.getComputedStyle(el);
                            const bw = parseFloat(st.borderTopWidth || '0') || parseFloat(st.borderBottomWidth || '0');
                            if (bw < 0.8) continue;
                            const bc = parseRgb(st.borderTopColor) || parseRgb(st.borderBottomColor);
                            if (bc && bc.a >= 0.75 && relLum(bc) < 0.08) {
                                harshBordersCount++;
                            }
                        }
                    }

                    // 4. Page richness / stub metrics
                    const rawText = (root.innerText || '').trim();
                    const words = rawText ? rawText.split(/\\s+/).length : 0;
                    const interactiveCount = root.querySelectorAll('button, a, input, select, textarea, [role="button"], [role="tab"]').length;
                    const headings = Array.from(root.querySelectorAll('h1, h2'))
                        .map(h => (h.innerText || '').trim())
                        .filter(Boolean)
                        .slice(0, 5);
                    const hasChartOrSvg = root.querySelectorAll('svg').length > 3 || Boolean(root.querySelector('.recharts-wrapper, canvas'));

                    return {
                        hash: window.location.hash || '',
                        pathname: window.location.pathname || '/',
                        headings,
                        word_count: words,
                        interactive_controls: interactiveCount,
                        has_chart_or_svg: hasChartOrSvg,
                        blank_boxes: blankBoxes.slice(0, 6),
                        overlapping_popovers: overlappingPopovers.slice(0, 4),
                        harsh_borders_count: harshBordersCount,
                        is_thin_stub: words < 18 || interactiveCount < 2,
                    };
                }"""
            )
        except Exception as geo_err:
            print(f"[BrowserAgent] UI geometry audit note: {geo_err}")
            return {"hash": "", "headings": [], "word_count": 0, "interactive_controls": 0, "blank_boxes": [], "overlapping_popovers": [], "is_thin_stub": False}
