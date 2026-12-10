# services/logo_service.py
"""
Bespoke Geometric SVG Brand Logo Service for ForgeUI.

Generates custom, studio-grade geometric SVG vector brand marks tailored to each
application's name, domain, and color palette — never generic two-letter gradient
boxes — sanitizes the XML strictly, and hosts the SVG in Supabase Storage with
1-year signed URLs (and an instant parametric geometric fallback if the LLM is unavailable).
"""

import hashlib
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from config import get_settings
from supabase import create_client

settings = get_settings()


class AwaitableDict(dict):
    """A dictionary that can also be directly awaited by async callers."""
    def __await__(self):
        async def _coro():
            return self
        return _coro().__await__()


def _get_supabase_client():
    return create_client(
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value()
    )


def _infer_palette_colors(palette_theme: str = "", domain: str = "") -> tuple[str, str, str]:
    """Infers harmonious primary, secondary, and accent colors from domain and palette context."""
    # First honor explicit hex colors mentioned in palette_theme
    explicit_hexes = re.findall(r"#[0-9A-Fa-f]{6}", palette_theme or "")
    # Filter out pure white/black/near-neutral backgrounds so logo stays vibrant
    vibrant = []
    for hx in explicit_hexes:
        r, g, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
        spread = max(r, g, b) - min(r, g, b)
        if spread >= 32 and hx.upper() not in [v.upper() for v in vibrant]:
            vibrant.append(hx.upper())
    if len(vibrant) >= 2:
        return vibrant[0], vibrant[1], vibrant[2] if len(vibrant) >= 3 else vibrant[0]
    if len(vibrant) == 1:
        p = vibrant[0]
        return p, p, "#38BDF8"

    text = f"{palette_theme} {domain}".lower()
    if any(k in text for k in ["emerald", "mint", "growth", "metric", "analytic", "finance", "revenue"]):
        return "#10B981", "#06B6D4", "#6366F1"
    if any(k in text for k in ["amber", "gold", "coffee", "roast", "warm", "terracotta", "coral", "orange"]):
        return "#F97316", "#F59E0B", "#FB7185"
    if any(k in text for k in ["cyan", "blue", "ocean", "sky", "water", "cloud"]):
        return "#06B6D4", "#3B82F6", "#6366F1"
    if any(k in text for k in ["indigo", "violet", "ai", "neural", "purple", "agent", "talent", "recruit", "hiring"]):
        return "#6366F1", "#8B5CF6", "#EC4899"
    if any(k in text for k in ["rose", "crimson", "sunset", "creative", "design", "red", "studio"]):
        return "#F43F5E", "#FB7185", "#F97316"
    if any(k in text for k in ["teal", "sage", "nordic", "health", "bio", "medical"]):
        return "#14B8A6", "#10B981", "#0EA5E9"
    if any(k in text for k in ["shield", "security", "auth", "vault", "lock", "guard"]):
        return "#38BDF8", "#3B82F6", "#6366F1"
    if any(k in text for k in ["light", "clean", "scandinavian", "minimal"]):
        return "#2563EB", "#6366F1", "#0EA5E9"
    return "#6366F1", "#3B82F6", "#10B981"


def _brand_initials(app_name: str) -> str:
    """Extracts 1 or 2 uppercase letters as brand initials."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", (app_name or "App").strip())
    words = re.findall(r"[A-Za-z0-9]+", spaced)
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    if not words:
        return "A"
    return words[0][:2].upper()


def _hex_color(value: str | None, fallback: str) -> str:
    """Validates and normalizes hex color code."""
    text = (value or "").strip()
    if re.fullmatch(r"#?[0-9A-Fa-f]{6}", text):
        return text if text.startswith("#") else f"#{text}"
    return fallback


def _initials_logo_svg(app_name: str, primary: str, secondary: str) -> str:
    """Legacy fallback square initials tile (kept for backward-compatible callers)."""
    initials = escape(_brand_initials(app_name))
    glyph_size = 28 if len(initials) > 1 else 32
    h = hashlib.md5(f"{app_name}_{primary}_{secondary}".encode("utf-8")).hexdigest()[:6]
    grad_id = f"grad_{h}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80" width="80" height="80">
  <defs>
    <linearGradient id="{grad_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{primary}" />
      <stop offset="100%" stop-color="{secondary}" />
    </linearGradient>
  </defs>
  <rect width="80" height="80" rx="18" fill="url(#{grad_id})" />
  <text x="40" y="40" text-anchor="middle" dominant-baseline="central" font-family="Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="{glyph_size}" font-weight="700" fill="#ffffff" letter-spacing="-0.5">{initials}</text>
</svg>"""


def _select_archetype(selected_archetype: str | None, domain_text: str) -> str:
    if selected_archetype:
        key = selected_archetype.strip().lower()
        for valid in ("apex_pulse", "iso_cube", "orbital_infinity", "quantum_nexus", "prism_spectrum", "shield_vault"):
            if valid in key or key in valid:
                return valid
    lower = (domain_text or "").lower()
    if any(k in lower for k in ("security", "auth", "vault", "trust", "compliance", "shield")):
        return "shield_vault"
    if any(k in lower for k in ("data", "cloud", "infra", "warehouse", "block", "deploy", "dev")):
        return "iso_cube"
    if any(k in lower for k in ("ai", "neural", "agent", "llm", "brain", "talent", "recruit", "ats", "hiring")):
        return "quantum_nexus"
    if any(k in lower for k in ("analytic", "metric", "finance", "pulse", "health", "revenue", "trade")):
        return "apex_pulse"
    if any(k in lower for k in ("studio", "design", "creative", "agency", "media", "brand", "portfolio")):
        return "prism_spectrum"
    return "orbital_infinity"


def _parametric_emblem_svg(app_name: str, archetype: str, primary: str, secondary: str, accent: str) -> str:
    """Studio-grade deterministic multi-path geometric SVG emblem (zero-latency fallback)."""
    h = hashlib.md5(f"{app_name}_{archetype}_{primary}_{secondary}".encode("utf-8")).hexdigest()[:6]
    g1 = f"bg_{h}"
    g2 = f"fg_{h}"

    if archetype == "iso_cube":
        inner = f"""
  <polygon points="40,16 62,28.5 40,41 18,28.5" fill="#ffffff" fill-opacity="0.96" />
  <polygon points="18,28.5 40,41 40,64 18,51.5" fill="#ffffff" fill-opacity="0.68" />
  <polygon points="62,28.5 40,41 40,64 62,51.5" fill="#ffffff" fill-opacity="0.42" />
  <circle cx="40" cy="41" r="4" fill="url(#{g2})" />"""
    elif archetype == "apex_pulse":
        inner = f"""
  <path d="M18 55 L32 23 L42 43 L51 28 L62 55" fill="none" stroke="#ffffff" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" />
  <circle cx="32" cy="23" r="4" fill="#ffffff" />
  <circle cx="51" cy="28" r="4" fill="{accent}" stroke="#ffffff" stroke-width="2" />
  <path d="M22 61 H58" stroke="#ffffff" stroke-opacity="0.45" stroke-width="3" stroke-linecap="round" />"""
    elif archetype == "shield_vault":
        inner = f"""
  <path d="M40 16 L60 24 V41 C60 53.5 51.2 61.8 40 65 C28.8 61.8 20 53.5 20 41 V24 Z" fill="#ffffff" fill-opacity="0.18" stroke="#ffffff" stroke-width="4" stroke-linejoin="round" />
  <path d="M31 40.5 L37.5 47 L50 33.5" fill="none" stroke="#ffffff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" />"""
    elif archetype == "quantum_nexus":
        inner = f"""
  <polygon points="40,17 59,28 59,52 40,63 21,52 21,28" fill="none" stroke="#ffffff" stroke-opacity="0.45" stroke-width="3" stroke-linejoin="round" />
  <path d="M26 48 L40 24 L54 48 Z" fill="#ffffff" fill-opacity="0.2" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round" />
  <circle cx="40" cy="24" r="4.5" fill="#ffffff" />
  <circle cx="26" cy="48" r="4.5" fill="#ffffff" />
  <circle cx="54" cy="48" r="4.5" fill="#ffffff" />
  <circle cx="40" cy="41" r="5" fill="{accent}" stroke="#ffffff" stroke-width="2.5" />"""
    elif archetype == "prism_spectrum":
        inner = f"""
  <path d="M22 54 L40 18 L58 54 Z" fill="#ffffff" fill-opacity="0.92" />
  <path d="M40 18 L58 54 H40 Z" fill="url(#{g2})" fill-opacity="0.55" />
  <path d="M16 58 L46 42" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round" stroke-opacity="0.85" />
  <circle cx="58" cy="24" r="4.5" fill="#ffffff" fill-opacity="0.9" />"""
    else:  # orbital_infinity
        inner = f"""
  <ellipse cx="40" cy="40" rx="22" ry="11" transform="rotate(-32 40 40)" fill="none" stroke="#ffffff" stroke-width="4.5" />
  <ellipse cx="40" cy="40" rx="22" ry="11" transform="rotate(32 40 40)" fill="none" stroke="#ffffff" stroke-opacity="0.65" stroke-width="4.5" />
  <circle cx="40" cy="40" r="6" fill="#ffffff" />
  <circle cx="58" cy="26" r="3.5" fill="{accent}" stroke="#ffffff" stroke-width="2" />"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80" width="80" height="80">
  <defs>
    <linearGradient id="{g1}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{primary}" />
      <stop offset="100%" stop-color="{secondary}" />
    </linearGradient>
    <linearGradient id="{g2}" x1="100%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{accent}" />
      <stop offset="100%" stop-color="{primary}" />
    </linearGradient>
  </defs>
  <rect width="80" height="80" rx="20" fill="url(#{g1})" />{inner}
</svg>"""


def _sanitize_and_validate_svg(raw_text: str, seed_key: str) -> str | None:
    """
    Extracts, sanitizes, and XML-validates an LLM-generated `<svg viewBox="0 0 80 80">` brand mark.
    Returns None if malformed, unsafe, empty, or containing generic text-only initials.
    """
    if not raw_text:
        return None
    cleaned = re.sub(r"```(?:svg|xml|html)?\s*", "", raw_text, flags=re.IGNORECASE)
    cleaned = cleaned.replace("```", "").strip()

    m = re.search(r"<svg\b[\s\S]*?</svg>", cleaned, flags=re.IGNORECASE)
    if not m:
        return None
    svg = m.group(0).strip()

    # Normalize root <svg> attributes cleanly first so standard xmlns="http://www.w3.org/2000/svg" is never flagged
    svg = re.sub(
        r"<svg\b[^>]*>",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80" width="80" height="80">',
        svg,
        count=1,
        flags=re.IGNORECASE,
    )

    inner_body = re.sub(r"^<svg\b[^>]*>", "", svg, count=1, flags=re.IGNORECASE)

    # Security checks — reject scripts, event handlers, external URLs, foreignObject, raster images
    forbidden_patterns = (
        r"<script\b",
        r"\bon[a-z]+\s*=",
        r"javascript:",
        r"<foreignObject\b",
        r"<image\b",
        r"https?://(?!www\.w3\.org/)",
        r"<text\b",  # Force true geometric icon mark, never a boring text-initials box!
    )
    for pat in forbidden_patterns:
        if re.search(pat, inner_body, flags=re.IGNORECASE):
            return None

    # Namespace gradient/clip IDs so multiple inline/rendered SVGs never collide
    suffix = hashlib.md5(seed_key.encode("utf-8")).hexdigest()[:6]
    declared_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', svg))
    for old_id in declared_ids:
        new_id = f"f_{suffix}_{re.sub(r'[^a-zA-Z0-9_]', '', old_id)[:18]}"
        svg = svg.replace(f'id="{old_id}"', f'id="{new_id}"').replace(f"id='{old_id}'", f"id='{new_id}'")
        svg = svg.replace(f"url(#{old_id})", f"url(#{new_id})")

    # Must contain at least 2 real vector geometry shapes
    shape_count = len(re.findall(r"<(?:path|circle|rect|polygon|polyline|ellipse|line)\b", svg, flags=re.IGNORECASE))
    if shape_count < 2 or len(svg) > 6500:
        return None

    # Validate strict XML well-formedness & basic viewBox (0..80) bounds
    try:
        root = ET.fromstring(svg)
        for el in root.iter():
            tag = el.tag.split("}")[-1].lower()
            if tag in ("circle", "ellipse"):
                cx = float(el.attrib.get("cx", "40"))
                cy = float(el.attrib.get("cy", "40"))
                rx = float(el.attrib.get("rx", el.attrib.get("r", "0")))
                ry = float(el.attrib.get("ry", el.attrib.get("r", "0")))
                if cx - rx < -1.0 or cx + rx > 81.0 or cy - ry < -1.0 or cy + ry > 81.0:
                    return None
    except (ET.ParseError, ValueError):
        return None

    return svg


_USER_LOGO_REQUEST_RE = re.compile(
    r"\b(?:logo|brand\s*mark|brand\s*icon|app\s*icon|emblem|monogram|wordmark)\b",
    re.IGNORECASE,
)


def _extract_special_logo_request(
    user_request: str,
    custom_prompt: str | None = None,
    logo_concept: str = "",
) -> str:
    """
    Returns a special logo instruction ONLY when the user actually asked for one
    (either via explicit design-fork `custom_prompt` or mentioning logo/emblem/icon
    in `user_request`). Never injects unsolicited synthesizer metaphors.
    """
    explicit = (custom_prompt or "").strip()
    if explicit:
        return explicit

    req = (user_request or "").strip()
    if req and _USER_LOGO_REQUEST_RE.search(req):
        # Extract the specific sentence(s) mentioning the logo so Gemini sees the exact user ask
        sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", req) if s.strip()]
        logo_sentences = [s for s in sentences if _USER_LOGO_REQUEST_RE.search(s)]
        if logo_sentences:
            return " ".join(logo_sentences)[:360]
        if logo_concept.strip():
            return logo_concept.strip()[:360]
    return ""


def _generate_bespoke_geometric_svg(
    app_name: str,
    palette_theme: str,
    special_request: str,
    domain: str,
    user_request: str,
    primary: str,
    secondary: str,
    accent: str,
) -> str | None:
    """Uses Paid Gemini (`gemini-3.8-flash` -> `gemini-4-hydrogen`) to craft a brand-specific SVG mark."""
    try:
        from models import build_chat_model

        app_summary = (domain or user_request or "").strip()[:420]
        theme_line = (palette_theme or "").strip()
        palette_str = (
            f"{theme_line} (primary={primary}, secondary={secondary}, accent={accent})"
            if theme_line
            else f"primary={primary}, secondary={secondary}, accent={accent}"
        )
        special_block = (
            f"\nSpecial User Logo Request (follow closely): {special_request}"
            if special_request
            else ""
        )

        prompt = (
            f"Design an original, memorable, studio-grade vector brand logo SVG for this product.\n\n"
            f"Brand Name: {app_name}\n"
            f"App Summary: {app_summary}\n"
            f"Theme & Palette: {palette_str}"
            f"{special_block}\n\n"
            f"DESIGN FREEDOM & CRAFT:\n"
            f"- Let the brand name, product purpose, and theme palette drive a unique visual identity — e.g., a clever geometric vector monogram built from `<path>` curves/strokes around the brand's distinct letterform, a negative-space mark, or a tailored brand symbol.\n"
            f"- Avoid generic clichés (do NOT default to generic lightning bolts, plain isometric cubes, or repetitive zig-zag pulse lines unless specifically requested).\n\n"
            f"TECHNICAL SVG REQUIREMENTS:\n"
            f"1. Output ONLY raw valid `<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 80 80\" width=\"80\" height=\"80\">...</svg>` — zero markdown fences, zero prose.\n"
            f"2. Center the composition cleanly inside the 0..80 viewBox with comfortable breathing room (nothing clipped outside 0..80), styled so it reads crisply at 28px–40px in a navbar on this theme.\n"
            f"3. Use pure vector geometry (`<path>`, `<circle>`, `<rect>`, `<polygon>`, `<ellipse>`, `<linearGradient>`). Do NOT use `<text>` tags (if crafting a lettermark, draw it as crisp `<path>` vector geometry), scripts, or external URLs. Keep total SVG under 2800 characters."
        )
        for slug in ("gemini-3.8-flash", "gemini-4-hydrogen"):
            try:
                svg_llm = build_chat_model(slug, temperature=0.65, timeout=25, max_retries=0, max_tokens=1536)
                response = svg_llm.invoke([{"role": "user", "content": prompt}])
                content = response.content if hasattr(response, "content") else str(response)
                if isinstance(content, list):
                    content = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in content
                    )
                validated = _sanitize_and_validate_svg(str(content), f"{app_name}_{primary}_{secondary}")
                if validated:
                    return validated
            except Exception as model_err:
                print(f"[LogoService] {slug} SVG attempt skipped ({str(model_err)[:120]})")
        return None
    except Exception as err:
        print(f"[LogoService] Bespoke SVG LLM generation skipped ({err}); using parametric geometric mark.")
        return None


def _upload_logo_svg(project_id: str, svg: str) -> str:
    """Uploads the SVG mark to Supabase storage with a data URI fallback."""
    encoded = urllib.parse.quote(svg)
    data_uri = f"data:image/svg+xml;utf8,{encoded}"
    try:
        supabase = _get_supabase_client()
        cloud_path = f"projects/{project_id}/assets/logo-{int(time.time() * 1000)}.svg"
        supabase.storage.from_(settings.supabase_bucket).upload(
            cloud_path,
            svg.encode("utf-8"),
            {"content-type": "image/svg+xml", "upsert": "true", "cache-control": "0"},
        )
        signed_res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(
            cloud_path,
            expires_in=86400 * 365,
        )
        logo_url = signed_res.get("signedURL") or signed_res.get("signed_url")
        if logo_url:
            return logo_url
    except Exception as err:
        print(f"[LogoService] SVG upload failed, using inline SVG data URI: {err}")
    return data_uri


def generate_logo_image(
    project_id: str,
    app_name: str = "",
    palette_theme: str = "",
    logo_concept: str = "",
    domain: str = "",
    user_request: str = "",
    custom_prompt: str | None = None,
    selected_archetype: str | None = None,
    selected_primary: str | None = None,
    selected_secondary: str | None = None,
    selected_accent: str | None = None,
    image_seed: int | None = None,
    chosen_logo_url: str | None = None,
) -> AwaitableDict:
    """
    Builds a bespoke geometric SVG brand mark (LLM-crafted geometric emblem with
    parametric studio-grade vector fallback) and uploads it to Supabase Storage.
    """
    if chosen_logo_url and chosen_logo_url.startswith(("http://", "https://", "data:image/")):
        return AwaitableDict({
            "logo_url": chosen_logo_url,
            "app_name": app_name or "Brand",
            "visual_metaphor": logo_concept or "User-selected brand mark",
            "image_prompt": custom_prompt,
        })

    final_app_name = (
        app_name.strip()
        if app_name and app_name.strip().lower() not in ("product", "forgeui", "unknown", "app")
        else (app_name or "Brand")
    )
    inferred_primary, inferred_secondary, inferred_accent = _infer_palette_colors(
        palette_theme, f"{domain} {user_request}"
    )
    primary = _hex_color(selected_primary, inferred_primary)
    secondary = _hex_color(selected_secondary, inferred_secondary)
    accent = _hex_color(selected_accent, inferred_accent)

    special_request = _extract_special_logo_request(
        user_request=user_request,
        custom_prompt=custom_prompt,
        logo_concept=logo_concept,
    )
    t0 = time.time()
    svg = _generate_bespoke_geometric_svg(
        app_name=final_app_name,
        palette_theme=palette_theme,
        special_request=special_request,
        domain=domain,
        user_request=user_request,
        primary=primary,
        secondary=secondary,
        accent=accent,
    )
    source = "llm_geometric_svg"
    archetype = _select_archetype(selected_archetype, f"{final_app_name} {domain} {user_request} {special_request}")
    if not svg:
        svg = _parametric_emblem_svg(final_app_name, archetype, primary, secondary, accent)
        source = f"parametric_{archetype}"

    logo_url = _upload_logo_svg(project_id, svg)
    print(
        f"[LogoService] Bespoke SVG logo ready for '{final_app_name}' "
        f"({source}, special_req={bool(special_request)}, {primary}->{secondary}, {time.time() - t0:.2f}s)."
    )
    return AwaitableDict({
        "logo_url": logo_url,
        "app_name": final_app_name,
        "visual_metaphor": special_request or f"Bespoke brand mark ({source}) for {final_app_name}",
        "image_prompt": special_request or None,
    })
