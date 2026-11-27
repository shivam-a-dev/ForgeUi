# services/logo_service.py
"""
Logo & Brand Identity Generation Service for ForgeUI.

Autonomous brand identity engine that generates clean, themed initials brand logos
for applications and uploads them to Supabase Storage as SVG vector marks.
"""

import hashlib
import re
import urllib.parse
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
    text = f"{palette_theme} {domain}".lower()
    if any(k in text for k in ['emerald', 'mint', 'growth', 'metric', 'analytic', 'finance', 'revenue']):
        return '#10B981', '#06B6D4', '#6366F1'  # Emerald, Cyan, Indigo
    elif any(k in text for k in ['amber', 'gold', 'cyber', 'devops', 'cloud', 'warn']):
        return '#F59E0B', '#F97316', '#EAB308'  # Amber, Orange, Yellow
    elif any(k in text for k in ['cyan', 'blue', 'ocean', 'sky', 'water']):
        return '#06B6D4', '#3B82F6', '#6366F1'  # Cyan, Blue, Indigo
    elif any(k in text for k in ['indigo', 'violet', 'ai', 'neural', 'purple', 'agent']):
        return '#6366F1', '#8B5CF6', '#EC4899'  # Indigo, Violet, Pink
    elif any(k in text for k in ['rose', 'coral', 'sunset', 'creative', 'design', 'red']):
        return '#F43F5E', '#FB7185', '#F97316'  # Rose, Coral, Orange
    elif any(k in text for k in ['teal', 'sage', 'nordic', 'health', 'bio']):
        return '#14B8A6', '#10B981', '#0EA5E9'  # Teal, Emerald, Sky
    elif any(k in text for k in ['shield', 'security', 'auth', 'vault', 'lock', 'guard']):
        return '#38BDF8', '#3B82F6', '#6366F1'  # Sky, Blue, Indigo
    elif any(k in text for k in ['light', 'clean', 'scandinavian', 'minimal']):
        return '#2563EB', '#6366F1', '#0EA5E9'  # Royal Blue, Indigo, Sky
    else:
        return '#6366F1', '#3B82F6', '#10B981'  # Default modern tech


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
    """Square initials tile in the app's theme gradient. The app name is HTML text beside the image."""
    initials = escape(_brand_initials(app_name))
    glyph_size = 28 if len(initials) > 1 else 32
    h = hashlib.md5(f"{app_name}_{primary}_{secondary}".encode('utf-8')).hexdigest()[:6]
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


def _upload_logo_svg(project_id: str, svg: str) -> str:
    """Uploads the initials SVG to Supabase storage with a data URI fallback."""
    import time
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
        print(f"[LogoService] SVG upload failed, using an inline logo: {err}")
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
    """Builds an initials logo in the app theme and uploads to Supabase storage."""
    final_app_name = app_name.strip() if app_name and app_name.strip().lower() not in ("product", "forgeui", "unknown", "app") else (app_name or "Brand")
    inferred_primary, inferred_secondary, _accent = _infer_palette_colors(palette_theme, f"{domain} {user_request}")
    primary = _hex_color(selected_primary, inferred_primary)
    secondary = _hex_color(selected_secondary or selected_accent, inferred_secondary)
    svg = _initials_logo_svg(final_app_name, primary, secondary)
    initials = _brand_initials(final_app_name)
    print(f"[LogoService] Initials logo for '{final_app_name}' ({initials}: {primary} -> {secondary}).")
    return AwaitableDict({
        "logo_url": _upload_logo_svg(project_id, svg),
        "app_name": final_app_name,
        "visual_metaphor": f"{initials} initials for {final_app_name}",
        "image_prompt": None,
    })
