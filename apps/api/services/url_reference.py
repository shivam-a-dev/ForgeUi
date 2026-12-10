# services/url_reference.py
"""
URL Design Reference Capture Service for ForgeUI.

Visits a user-supplied public webpage in headless Playwright Chromium to capture:
1. A clean desktop (1280x800) screenshot for multimodal vision reference.
2. Live computed DOM design tokens (palette hex colors, font families, button radii,
   surface mode, and navigation grammar) — strictly visual language, never domain copy.

Explicitly detects and reports unreadable pages (login walls, HTTP 401/403/404,
CAPTCHA / anti-bot gates, private/SSRF addresses, timeouts) so the user receives a
clear message explaining why the URL could not be read and inviting a screenshot fallback.
"""

import ipaddress
import io
import re
import socket
from urllib.parse import urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

_URL_RE = re.compile(r"https?://[^\s<>'\"()\[\]{}]+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}'\""

_BLOCKED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "host.docker.internal",
}

_LOGIN_PATH_HINTS = (
    "/login",
    "/log-in",
    "/signin",
    "/sign-in",
    "/auth/",
    "/oauth",
    "/sso",
    "/accounts/login",
    "/session/new",
    "/users/sign_in",
)

_BOT_CHALLENGE_PATTERNS = (
    "just a moment...",
    "verify you are human",
    "checking your browser before accessing",
    "attention required! | cloudflare",
    "cf-turnstile",
    "challenges.cloudflare.com",
    "please verify you are a human",
    "access to this page has been denied",
    "pardon our interruption",
    "enable javascript and cookies to continue",
    "g-recaptcha",
    "h-captcha",
    "arkoselabs",
    "datadome",
)


def _is_private_or_disallowed_host(hostname: str) -> tuple[bool, str | None]:
    host = (hostname or "").strip().lower().rstrip(".")
    if not host:
        return True, "Invalid URL hostname."
    if host in _BLOCKED_HOSTS or host.endswith((".local", ".internal", ".localhost")):
        return True, "Local or internal URLs cannot be fetched as external design references."
    if "supabase.co" in host:
        return True, "Internal storage URL skipped."

    # Direct IP literal check
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return True, "Private network IP addresses cannot be fetched."
        return False, None
    except ValueError:
        pass

    # DNS resolution SSRF guard
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0]
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return True, f"'{host}' resolves to a private/internal network address and cannot be fetched."
    except socket.gaierror:
        # Let navigation report clean DNS error if unreachable
        return False, None
    except Exception:
        return False, None

    return False, None


def extract_reference_urls(text: str, max_urls: int = 2) -> list[str]:
    """Extracts unique public http(s) URLs from a user prompt (excluding localhost/internal links)."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in _URL_RE.findall(text):
        cleaned = match.rstrip(_TRAILING_PUNCT)
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        host = (parsed.hostname or "").lower()
        if host in _BLOCKED_HOSTS or host.endswith((".local", ".internal", ".localhost")) or "supabase.co" in host:
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            found.append(cleaned)
        if len(found) >= max_urls:
            break
    return found


def _build_scroll_storyboard(frames: list[tuple[str, bytes]]) -> bytes | None:
    """
    Stitches up to 4 scroll-depth screenshots (e.g. 0%, 25%, 55%, 85%) into a single
    compact labeled 2x2 JPEG storyboard (1280x840) so multimodal models can visually
    inspect scroll choreography at ~1 image's token cost.
    """
    if len(frames) < 2:
        return None
    try:
        from PIL import Image, ImageDraw

        tile_w, tile_h = 640, 400
        banner_h = 26
        cell_h = tile_h + banner_h
        cols = 2
        rows = 2 if len(frames) > 2 else 1
        canvas = Image.new("RGB", (cols * tile_w, rows * cell_h), (12, 15, 23))
        draw = ImageDraw.Draw(canvas)

        for idx, (label, png_bytes) in enumerate(frames[:4]):
            r = idx // cols
            c = idx % cols
            x0 = c * tile_w
            y0 = r * cell_h
            # Top label bar
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + banner_h - 1], fill=(20, 25, 38))
            draw.text((x0 + 10, y0 + 6), label, fill=(148, 226, 255))
            with Image.open(io.BytesIO(png_bytes)) as im:
                rgb = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
                canvas.paste(rgb, (x0, y0 + banner_h))
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + cell_h - 1], outline=(45, 55, 78), width=1)

        out = io.BytesIO()
        canvas.save(out, format="JPEG", quality=82, optimize=True)
        return out.getvalue()
    except Exception as sb_err:
        print(f"[url_reference] Storyboard stitch skipped: {sb_err}")
        return None


def _format_motion_profile_summary(domain: str, motion: dict) -> str:
    """Formats live scroll-choreography telemetry into actionable engineering guidance."""
    if not motion or not motion.get("has_scroll_choreography"):
        return ""

    parts = [f"\nScroll & Motion Choreography Observed on {domain} (IMPLEMENT EQUIVALENT MOTION MECHANICS):"]
    libs = motion.get("detected_libraries") or []
    if libs:
        parts.append(f"- Animation Stack Detected on Reference: {', '.join(libs)}")
    scroll_ratio = motion.get("page_height_ratio")
    if scroll_ratio:
        parts.append(f"- Page Scroll Runway: ~{scroll_ratio}x viewport height ({motion.get('scroll_height')}px total)")
    if motion.get("navbar_morphs"):
        parts.append(f"- Morphing Header/Navbar: {motion.get('navbar_morph_detail', 'Morphs into compact floating pill/blurred bar on scroll')}")
    pinned_count = motion.get("pinned_stage_count", 0)
    if pinned_count > 0:
        parts.append(
            f"- Pinned / Sticky Scroll Stages: {pinned_count} sticky or ScrollTrigger-pinned stage(s) detected "
            f"(build equivalent tall runway `min-h-[200vh]`..`min-h-[260vh]` + `sticky top-0 h-screen` pinned stages)"
        )
    deltas = motion.get("observed_transform_behaviors") or []
    if deltas:
        parts.append(f"- Scrubbed Transform Mechanics Observed Across 0%→25%→55%→85% Scroll: {', '.join(deltas)}")
    if motion.get("has_split_text_reveal"):
        parts.append("- Kinetic Typography: Split word/character scrubbed reveal detected in display headlines")
    parts.append(
        "- Implementation Guidance: Use `gsap` + `ScrollTrigger` (inside `gsap.context()` with `ctx.revert()` cleanup) "
        "or `framer-motion` `useScroll` + `useTransform` + `useSpring`. Use `overflow-x-clip` (never `overflow-hidden`) "
        "on sticky ancestors, and ensure all scrolled sections reach `opacity: 1` reliably."
    )
    return "\n".join(parts)


def _format_design_tokens_summary(domain: str, tokens: dict, motion: dict | None = None) -> str:
    """Formats extracted DOM computed styles into concise visual-language guidance (style only, no domain copy)."""
    parts = [f"Live Design Tokens Extracted from {domain} (VISUAL STYLE ONLY — DO NOT COPY SITE CONTENT):"]
    mode = tokens.get("surface_mode")
    if mode:
        parts.append(f"- Surface Mode: {mode}")
    if tokens.get("bg_hex"):
        parts.append(f"- Page Background: {tokens['bg_hex']}")
    if tokens.get("card_hex"):
        parts.append(f"- Card / Elevated Surface: {tokens['card_hex']}")
    if tokens.get("text_hex"):
        parts.append(f"- Primary Text Color: {tokens['text_hex']}")
    if tokens.get("muted_text_hex"):
        parts.append(f"- Secondary / Muted Text: {tokens['muted_text_hex']}")
    if tokens.get("primary_btn_bg"):
        btn_desc = f"{tokens['primary_btn_bg']}"
        if tokens.get("primary_btn_text"):
            btn_desc += f" (text {tokens['primary_btn_text']})"
        if tokens.get("primary_btn_radius"):
            btn_desc += f", radius {tokens['primary_btn_radius']}"
        parts.append(f"- Primary CTA Button: {btn_desc}")
    if tokens.get("border_hex"):
        parts.append(f"- Border / Divider Tone: {tokens['border_hex']}")
    if tokens.get("heading_font") or tokens.get("body_font"):
        parts.append(
            f"- Typography: heading `{tokens.get('heading_font') or 'sans-serif'}` "
            f"({tokens.get('h1_size') or 'large'}, weight {tokens.get('h1_weight') or '700'}), "
            f"body `{tokens.get('body_font') or 'sans-serif'}`"
        )
    if tokens.get("card_radius"):
        parts.append(f"- Card Corner Radius: {tokens['card_radius']}")
    if tokens.get("nav_style"):
        parts.append(f"- Navigation Grammar: {tokens['nav_style']}")
    motion_block = _format_motion_profile_summary(domain, motion or {})
    if motion_block:
        parts.append(motion_block)
    return "\n".join(parts)


def extract_dom_visual_language(page) -> dict:
    """
    Extracts live computed visual tokens, scroll/sticky telemetry, detected animation
    libraries, and a compact sample of visible interactive selectors from a Playwright page.
    Strictly visual/structural metadata — never scrapes full domain copy.
    """
    return page.evaluate(
        """() => {
            const rgbToHex = (raw) => {
                if (!raw) return null;
                const m = raw.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
                if (!m) return null;
                if (m[4] !== undefined && parseFloat(m[4]) < 0.15) return null;
                return '#' + [1, 2, 3]
                    .map(i => parseInt(m[i], 10).toString(16).padStart(2, '0'))
                    .join('')
                    .toUpperCase();
            };
            const isDarkHex = (hex) => {
                if (!hex) return false;
                const r = parseInt(hex.slice(1, 3), 16);
                const g = parseInt(hex.slice(3, 5), 16);
                const b = parseInt(hex.slice(5, 7), 16);
                return (0.299 * r + 0.587 * g + 0.114 * b) < 130;
            };

            const bodyStyle = window.getComputedStyle(document.body);
            const htmlStyle = window.getComputedStyle(document.documentElement);
            const bgHex = rgbToHex(bodyStyle.backgroundColor) || rgbToHex(htmlStyle.backgroundColor) || '#FFFFFF';
            const textHex = rgbToHex(bodyStyle.color);
            const bodyFont = (bodyStyle.fontFamily || '').split(',')[0].replace(/['"]/g, '').trim();

            const h1 = document.querySelector('h1, h2');
            const h1Style = h1 ? window.getComputedStyle(h1) : null;
            const headingFont = h1Style ? (h1Style.fontFamily || '').split(',')[0].replace(/['"]/g, '').trim() : bodyFont;
            const h1Size = h1Style ? h1Style.fontSize : null;
            const h1Weight = h1Style ? h1Style.fontWeight : null;
            const h1LetterSpacing = h1Style ? h1Style.letterSpacing : null;
            const h1LineHeight = h1Style ? h1Style.lineHeight : null;

            // Sample primary CTA button (visible button/link with saturated/filled background)
            let primaryBtnBg = null, primaryBtnText = null, primaryBtnRadius = null;
            for (const btn of document.querySelectorAll('button, a[class*="btn"], a[class*="button"], header a, main a')) {
                const rect = btn.getBoundingClientRect();
                if (rect.width < 60 || rect.height < 26 || rect.top > 900) continue;
                const st = window.getComputedStyle(btn);
                const bHex = rgbToHex(st.backgroundColor);
                if (bHex && bHex !== bgHex) {
                    primaryBtnBg = bHex;
                    primaryBtnText = rgbToHex(st.color);
                    primaryBtnRadius = st.borderRadius;
                    break;
                }
            }

            // Sample an elevated card surface & border
            let cardHex = null, cardRadius = null, borderHex = null;
            for (const el of document.querySelectorAll('section div, main article, main section > div > div')) {
                const rect = el.getBoundingClientRect();
                if (rect.width < 180 || rect.height < 90 || rect.width > 1100 || rect.top > 1400) continue;
                const st = window.getComputedStyle(el);
                const cHex = rgbToHex(st.backgroundColor);
                const bdHex = rgbToHex(st.borderColor);
                const hasBorder = parseFloat(st.borderWidth || '0') > 0 && bdHex;
                const hasRadius = parseFloat(st.borderRadius || '0') >= 6;
                if ((cHex && cHex !== bgHex) || (hasBorder && hasRadius)) {
                    cardHex = cHex || cardHex;
                    cardRadius = hasRadius ? st.borderRadius : cardRadius;
                    borderHex = hasBorder ? bdHex : borderHex;
                    if (cardHex && borderHex) break;
                }
            }

            // Sample muted paragraph color
            let mutedHex = null;
            for (const p of document.querySelectorAll('main p, section p')) {
                const rect = p.getBoundingClientRect();
                if (rect.width < 120 || rect.top > 1000) continue;
                const pHex = rgbToHex(window.getComputedStyle(p).color);
                if (pHex && pHex !== textHex) {
                    mutedHex = pHex;
                    break;
                }
            }

            const hasAside = Boolean(document.querySelector('aside, [class*="sidebar"]'));
            const hasHeader = Boolean(document.querySelector('header, nav'));
            const navStyle = hasAside ? 'Left sidebar navigation shell' : (hasHeader ? 'Top horizontal navigation bar' : 'Minimal frameless layout');

            // Scroll runway & sticky/animation diagnostics
            const vh = window.innerHeight || 800;
            const sh = Math.max(document.documentElement.scrollHeight || 0, document.body.scrollHeight || 0);
            let stickyCount = 0;
            for (const el of Array.from(document.querySelectorAll('section, div, header, aside')).slice(0, 450)) {
                const pos = window.getComputedStyle(el).position;
                if (pos === 'sticky') stickyCount++;
            }
            const detectedLibs = [];
            if (window.gsap || document.querySelector('.pin-spacer')) detectedLibs.push('GSAP/ScrollTrigger');
            if (document.documentElement.classList.contains('lenis') || window.Lenis) detectedLibs.push('Lenis');
            if (document.querySelector('[data-framer-appear-id], [style*="will-change: transform"]')) detectedLibs.push('Framer/Transform');
            if (document.querySelector('canvas')) detectedLibs.push('Canvas/WebGL');

            // Top visible interactive controls (helps agent know clickable selectors)
            const interactive = [];
            const seenTxt = new Set();
            for (const el of document.querySelectorAll('header a, header button, nav a, nav button, main button, [role="tab"]')) {
                const r = el.getBoundingClientRect();
                if (r.width < 20 || r.height < 16 || r.top < -20 || r.top > 1200) continue;
                const label = (el.innerText || el.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim().slice(0, 36);
                if (!label || seenTxt.has(label.toLowerCase())) continue;
                seenTxt.add(label.toLowerCase());
                interactive.push({ tag: el.tagName.toLowerCase(), text: label });
                if (interactive.length >= 12) break;
            }

            return {
                surface_mode: isDarkHex(bgHex) ? 'Dark theme' : 'Light theme',
                bg_hex: bgHex,
                card_hex: cardHex,
                text_hex: textHex,
                muted_text_hex: mutedHex,
                primary_btn_bg: primaryBtnBg,
                primary_btn_text: primaryBtnText,
                primary_btn_radius: primaryBtnRadius,
                card_radius: cardRadius,
                border_hex: borderHex,
                heading_font: headingFont,
                body_font: bodyFont,
                h1_size: h1Size,
                h1_weight: h1Weight,
                h1_letter_spacing: h1LetterSpacing,
                h1_line_height: h1LineHeight,
                nav_style: navStyle,
                scroll_height: sh,
                viewport_height: vh,
                page_height_ratio: Number((sh / Math.max(1, vh)).toFixed(2)),
                sticky_count: stickyCount,
                detected_animation_libs: detectedLibs,
                interactive_sample: interactive,
            };
        }"""
    )


_extract_dom_visual_language = extract_dom_visual_language


def check_page_access_gate(page, http_status: int, orig_was_login: bool, domain: str, url: str) -> dict | None:
    """
    Returns an error/blocked dict if the navigated page hit an HTTP auth/error status,
    an anti-bot/CAPTCHA challenge, a login wall, or rendered empty. Returns None if readable.
    Never attempts to bypass any gate.
    """
    final_url = page.url or url
    final_path = (urlparse(final_url).path or "").lower()

    if http_status in (401, 403):
        return {
            "status": "blocked",
            "url": url,
            "domain": domain,
            "reason_code": "http_auth",
            "user_message": (
                f"Couldn't read the design from {domain} because the site requires login or blocked automated access (HTTP {http_status}). "
                f"Please attach a screenshot of the page instead."
            ),
        }
    if http_status >= 400:
        return {
            "status": "error",
            "url": url,
            "domain": domain,
            "reason_code": f"http_{http_status}",
            "user_message": (
                f"Couldn't read the design from {domain} (HTTP {http_status}). "
                f"Please check the link or attach a screenshot of the page instead."
            ),
        }

    gate_check = page.evaluate(
        """() => {
            const title = (document.title || '').trim();
            const bodyText = (document.body ? document.body.innerText : '') || '';
            const trimmed = bodyText.replace(/\\s+/g, ' ').trim();
            const htmlSnippet = (document.documentElement ? document.documentElement.innerHTML : '').slice(0, 6000).toLowerCase();
            const passwordInputs = document.querySelectorAll('input[type="password"]').length;
            const visibleHeadings = Array.from(document.querySelectorAll('h1, h2'))
                .slice(0, 5)
                .map(h => (h.innerText || '').trim().toLowerCase());
            return {
                title,
                textLen: trimmed.length,
                textLower: trimmed.slice(0, 2000).toLowerCase(),
                htmlSnippet,
                passwordInputs,
                visibleHeadings,
            };
        }"""
    )

    combined_gate_str = (
        f"{gate_check.get('title', '').lower()} "
        f"{gate_check.get('textLower', '')} "
        f"{gate_check.get('htmlSnippet', '')}"
    )

    if any(pat in combined_gate_str for pat in _BOT_CHALLENGE_PATTERNS):
        return {
            "status": "blocked",
            "url": url,
            "domain": domain,
            "reason_code": "bot_protection",
            "user_message": (
                f"Couldn't read the design from {domain} because it is protected by a human-verification / anti-bot check. "
                f"Please attach a screenshot of the page instead."
            ),
        }

    redirected_to_login = (not orig_was_login) and any(h in final_path for h in _LOGIN_PATH_HINTS)
    headings_str = " ".join(gate_check.get("visibleHeadings") or [])
    auth_heading = any(k in headings_str for k in ("sign in", "log in", "login", "welcome back", "enter your password"))
    password_gate = (gate_check.get("passwordInputs", 0) > 0) and (
        gate_check.get("textLen", 0) < 1200 or auth_heading
    )
    if redirected_to_login or password_gate:
        return {
            "status": "blocked",
            "url": url,
            "domain": domain,
            "reason_code": "login_required",
            "user_message": (
                f"Couldn't read the design from {domain} because the page requires logging in. "
                f"Please attach a screenshot of the page instead."
            ),
        }

    if gate_check.get("textLen", 0) < 30:
        return {
            "status": "error",
            "url": url,
            "domain": domain,
            "reason_code": "empty_page",
            "user_message": (
                f"Couldn't read a visible design from {domain} (the page rendered empty or requires login/scripts). "
                f"Please attach a screenshot of the page instead."
            ),
        }

    return None


def capture_url_design_reference(
    url: str,
    timeout_ms: int = 20000,
    use_pro_browser_agent: bool = False,
) -> dict:
    """
    Opens `url` in headless Chromium, validates accessibility (detecting login walls,
    HTTP 401/403/404, and anti-bot/CAPTCHA gates), and returns screenshot bytes + live
    computed CSS design tokens + structured `MotionIR` & 6-frame scroll filmstrip.
    """
    parsed = urlparse(url)
    domain = parsed.netloc or url

    is_disallowed, disallow_reason = _is_private_or_disallowed_host(parsed.hostname or "")
    if is_disallowed:
        return {
            "status": "blocked",
            "url": url,
            "domain": domain,
            "reason_code": "ssrf_blocked",
            "user_message": f"Couldn't read '{domain}': {disallow_reason} Please attach a screenshot instead.",
        }

    orig_path = (parsed.path or "").lower()
    orig_was_login = any(h in orig_path for h in _LOGIN_PATH_HINTS)

    try:
        from renderer.browser_guard import acquire_playwright_slot
        with acquire_playwright_slot(f"url-ref:{domain[:20]}"), sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            page = context.new_page()

            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            except PlaywrightTimeoutError:
                browser.close()
                return {
                    "status": "error",
                    "url": url,
                    "domain": domain,
                    "reason_code": "timeout",
                    "user_message": (
                        f"Couldn't read the design from {domain} because the page timed out while loading. "
                        f"Please attach a screenshot of the page instead."
                    ),
                }
            except Exception as nav_err:
                browser.close()
                return {
                    "status": "error",
                    "url": url,
                    "domain": domain,
                    "reason_code": "network_error",
                    "user_message": (
                        f"Couldn't reach {domain} ({str(nav_err)[:100]}). "
                        f"Please verify the URL or attach a screenshot of the page instead."
                    ),
                }

            # Allow fonts & client-rendered layouts a brief settle window
            try:
                page.wait_for_load_state("networkidle", timeout=4500)
            except Exception:
                pass
            page.wait_for_timeout(700)

            http_status = response.status if response else 200
            final_url = page.url or url
            final_parsed = urlparse(final_url)
            final_path = (final_parsed.path or "").lower()

            if http_status in (401, 403):
                browser.close()
                return {
                    "status": "blocked",
                    "url": url,
                    "domain": domain,
                    "reason_code": "http_auth",
                    "user_message": (
                        f"Couldn't read the design from {domain} because the site requires login or blocked automated access (HTTP {http_status}). "
                        f"Please attach a screenshot of the page instead."
                    ),
                }
            if http_status >= 400:
                browser.close()
                return {
                    "status": "error",
                    "url": url,
                    "domain": domain,
                    "reason_code": f"http_{http_status}",
                    "user_message": (
                        f"Couldn't read the design from {domain} (HTTP {http_status}). "
                        f"Please check the link or attach a screenshot of the page instead."
                    ),
                }

            # Inspect page text/title/inputs for login walls & anti-bot challenges
            gate_check = page.evaluate(
                """() => {
                    const title = (document.title || '').trim();
                    const bodyText = (document.body ? document.body.innerText : '') || '';
                    const trimmed = bodyText.replace(/\\s+/g, ' ').trim();
                    const htmlSnippet = (document.documentElement ? document.documentElement.innerHTML : '').slice(0, 6000).toLowerCase();
                    const passwordInputs = document.querySelectorAll('input[type="password"]').length;
                    const visibleHeadings = Array.from(document.querySelectorAll('h1, h2'))
                        .slice(0, 5)
                        .map(h => (h.innerText || '').trim().toLowerCase());
                    return {
                        title,
                        textLen: trimmed.length,
                        textLower: trimmed.slice(0, 2000).toLowerCase(),
                        htmlSnippet,
                        passwordInputs,
                        visibleHeadings,
                    };
                }"""
            )

            combined_gate_str = (
                f"{gate_check.get('title', '').lower()} "
                f"{gate_check.get('textLower', '')} "
                f"{gate_check.get('htmlSnippet', '')}"
            )

            # 1. Anti-bot / CAPTCHA gate check (never bypass!)
            if any(pat in combined_gate_str for pat in _BOT_CHALLENGE_PATTERNS):
                browser.close()
                return {
                    "status": "blocked",
                    "url": url,
                    "domain": domain,
                    "reason_code": "bot_protection",
                    "user_message": (
                        f"Couldn't read the design from {domain} because it is protected by a human-verification / anti-bot check. "
                        f"Please attach a screenshot of the page instead."
                    ),
                }

            # 2. Login wall check (redirected to login route OR password form dominating page)
            redirected_to_login = (not orig_was_login) and any(h in final_path for h in _LOGIN_PATH_HINTS)
            headings_str = " ".join(gate_check.get("visibleHeadings") or [])
            auth_heading = any(k in headings_str for k in ("sign in", "log in", "login", "welcome back", "enter your password"))
            password_gate = (gate_check.get("passwordInputs", 0) > 0) and (
                gate_check.get("textLen", 0) < 1200 or auth_heading
            )
            if redirected_to_login or password_gate:
                browser.close()
                return {
                    "status": "blocked",
                    "url": url,
                    "domain": domain,
                    "reason_code": "login_required",
                    "user_message": (
                        f"Couldn't read the design from {domain} because the page requires logging in. "
                        f"Please attach a screenshot of the page instead."
                    ),
                }

            if gate_check.get("textLen", 0) < 30:
                browser.close()
                return {
                    "status": "error",
                    "url": url,
                    "domain": domain,
                    "reason_code": "empty_page",
                    "user_message": (
                        f"Couldn't read a visible design from {domain} (the page rendered empty or requires login/scripts). "
                        f"Please attach a screenshot of the page instead."
                    ),
                }

            # 3. Extract live computed design tokens from the DOM (visual language only)
            tokens = extract_dom_visual_language(page)

            screenshot_bytes = page.screenshot(type="png", full_page=False)

            # 4. Hybrid Tiered Motion Extraction (Dense Scroll Scanner + Vision Analyst / Pro Bounded ReAct Agent)
            motion_profile: dict = {"has_scroll_choreography": False}
            motion_ir: dict | None = None
            storyboard_bytes: bytes | None = None
            try:
                from services.motion_inspector import format_motion_ir_for_prompt, inspect_reference_motion

                motion_res = inspect_reference_motion(
                    page=page,
                    domain=domain,
                    hero_png=screenshot_bytes,
                    use_pro_browser_agent=use_pro_browser_agent,
                )
                motion_profile = motion_res.get("motion_profile") or {"has_scroll_choreography": False}
                motion_ir = motion_res.get("motion_ir")
                storyboard_bytes = motion_res.get("storyboard_bytes")
            except Exception as motion_err:
                print(f"[url_reference] Motion inspector note for {domain}: {motion_err}")

            browser.close()

            visual_lang = _format_design_tokens_summary(domain, tokens or {}, motion=motion_profile)
            if motion_ir:
                from services.motion_inspector import format_motion_ir_for_prompt
                ir_block = format_motion_ir_for_prompt(motion_ir)
                if ir_block:
                    visual_lang = f"{visual_lang}\n\n{ir_block}"

            return {
                "status": "ok",
                "url": url,
                "final_url": final_url,
                "domain": domain,
                "screenshot_bytes": screenshot_bytes,
                "storyboard_bytes": storyboard_bytes,
                "tokens": tokens or {},
                "motion_profile": motion_profile,
                "motion_ir": motion_ir,
                "reference_visual_language": visual_lang,
            }

    except Exception as e:
        return {
            "status": "error",
            "url": url,
            "domain": domain,
            "reason_code": "capture_failed",
            "user_message": (
                f"Couldn't read the design from {domain} ({type(e).__name__}). "
                f"Please attach a screenshot of the page instead."
            ),
        }
