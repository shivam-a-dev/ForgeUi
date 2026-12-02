# utils/theme_utils.py
"""
Seamless Theme Engine utilities:
1. Semantic design-token detection & target theme mode inference.
2. Deterministic CSS `:root` RGB token parser, WCAG luminance/contrast math,
   and Token Sanity Guard (prevents harsh black light-mode borders, glaring white
   dark-mode borders, invalid hex/comma formats, and low-contrast status badges).
3. Per-file static TSX/TS theme-residue scanner (`find_theme_residue_files`) so
   clean token apps take the instant `src/index.css` fast path while apps with
   hardcoded dark/light classes unlock ONLY the exact files holding residue.
"""

from __future__ import annotations

import re
from typing import Any

_SEMANTIC_TOKEN_RE = re.compile(
    r"\b(?:bg-background|bg-card|text-foreground|bg-primary|border-border)\b"
)
_THEME_TOGGLE_RE = re.compile(
    r"\b(?:toggle|switcher|switch\s+between|both\s+(?:light|dark)|add\s+(?:a\s+)?(?:dark|light)\s+mode)\b",
    re.IGNORECASE,
)

_LIGHT_CUE_RE = re.compile(
    r"\b(?:light\s*(?:theme|mode|ui|version|palette|color)?|switch\s+to\s+light|make\s+(?:it|the\s+\w+)\s+light|"
    r"white\s*(?:theme|mode|background)|bright\s*(?:theme|mode)|day\s*mode|ivory|warm\s*cream|porcelain|paper\s*light|pastel\s*light)\b",
    re.IGNORECASE,
)
_DARK_CUE_RE = re.compile(
    r"\b(?:dark\s*(?:theme|mode|ui|version|palette|color)?|switch\s+to\s+dark|make\s+(?:it|the\s+\w+)\s+dark|"
    r"obsidian|midnight|night\s*mode|charcoal|cyberpunk|neon\s*dark|oled\s*black)\b",
    re.IGNORECASE,
)
_PALETTE_HUE_CUE_RE = re.compile(
    r"\b(?:palette|color\s*scheme|theme\s*color|recolor|gradient|emerald|teal|cyan|blue|indigo|violet|purple|"
    r"rose|pink|coral|red|crimson|amber|gold|orange|terracotta|forest|green|sage|mint|warm|cool|ocean|sunset|pastel|earth)\b",
    re.IGNORECASE,
)

_RGB_COLOR_VARS = {
    "--background", "--foreground",
    "--card", "--card-foreground",
    "--popover", "--popover-foreground",
    "--primary", "--primary-foreground",
    "--secondary", "--secondary-foreground",
    "--muted", "--muted-foreground",
    "--accent", "--accent-foreground",
    "--destructive", "--destructive-foreground",
    "--success", "--success-foreground",
    "--warning", "--warning-foreground",
    "--danger", "--danger-foreground",
    "--info", "--info-foreground",
    "--border", "--input", "--ring",
    "--chart-1", "--chart-2", "--chart-3", "--chart-4", "--chart-5",
}

_LIGHT_DEFAULTS: dict[str, tuple[int, int, int]] = {
    "--success": (4, 120, 87),           # emerald-700 (5.1:1 on /15 mint tint, 5.5:1 solid w/ white)
    "--success-foreground": (255, 255, 255),
    "--warning": (180, 83, 9),           # amber-700 (5.0:1 soft & solid)
    "--warning-foreground": (255, 255, 255),
    "--danger": (190, 18, 60),           # rose-700 (5.8:1 soft & solid)
    "--danger-foreground": (255, 255, 255),
    "--info": (3, 105, 161),             # sky-700 (5.6:1 soft & solid)
    "--info-foreground": (255, 255, 255),
    "--chart-1": (79, 70, 229),          # indigo-600
    "--chart-2": (8, 145, 178),          # cyan-600
    "--chart-3": (5, 150, 105),          # emerald-600
    "--chart-4": (217, 119, 6),          # amber-600
    "--chart-5": (219, 39, 119),         # pink-600
}

_DARK_DEFAULTS: dict[str, tuple[int, int, int]] = {
    "--success": (52, 211, 153),         # emerald-400 (8.4:1 on /15 dark tint)
    "--success-foreground": (2, 44, 34),
    "--warning": (251, 191, 36),         # amber-400
    "--warning-foreground": (69, 26, 3),
    "--danger": (251, 113, 133),         # rose-400
    "--danger-foreground": (76, 5, 25),
    "--info": (56, 189, 248),            # sky-400
    "--info-foreground": (8, 47, 73),
    "--chart-1": (129, 140, 248),        # indigo-400
    "--chart-2": (34, 211, 238),         # cyan-400
    "--chart-3": (52, 211, 153),         # emerald-400
    "--chart-4": (251, 191, 36),         # amber-400
    "--chart-5": (244, 114, 182),        # pink-400
}


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    """Compute WCAG 2.1 relative luminance (0.0 = pure black, 1.0 = pure white)."""
    def _lin(c: int) -> float:
        s = max(0.0, min(1.0, c / 255.0))
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    """Compute WCAG 2.1 contrast ratio between two RGB tuples."""
    l1 = relative_luminance(c1)
    l2 = relative_luminance(c2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _blend_rgb(base: tuple[int, int, int], target: tuple[int, int, int], weight: float) -> tuple[int, int, int]:
    w = max(0.0, min(1.0, weight))
    return (
        int(round(base[0] * (1.0 - w) + target[0] * w)),
        int(round(base[1] * (1.0 - w) + target[1] * w)),
        int(round(base[2] * (1.0 - w) + target[2] * w)),
    )


def _parse_color_value_to_rgb(raw_val: str) -> tuple[tuple[int, int, int] | None, bool]:
    """
    Parse a CSS color value into `(rgb_tuple, is_valid_space_triplet)`.
    Accepts `255 255 255`, `255, 255, 255`, `rgb(255, 255, 255)`, `#fff`, `#ffffff`.
    """
    val = raw_val.strip()
    # Exact space-separated RGB triplet (Tailwind v3 standard)
    m_space = re.fullmatch(r"(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})", val)
    if m_space:
        r, g, b = int(m_space.group(1)), int(m_space.group(2)), int(m_space.group(3))
        if max(r, g, b) <= 255:
            return (r, g, b), True

    # Comma-separated or rgb()/rgba()
    m_rgb = re.fullmatch(
        r"(?:rgba?\(\s*)?(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})(?:\s*[,/]\s*[\d.%]+)?\s*\)?",
        val,
        re.IGNORECASE,
    )
    if m_rgb:
        r, g, b = int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
        if max(r, g, b) <= 255:
            return (r, g, b), False

    # Hex (#rgb or #rrggbb)
    m_hex = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", val)
    if m_hex:
        hx = m_hex.group(1)
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)), False

    return None, False


def _extract_root_block(css: str) -> tuple[re.Match | None, str]:
    """Find the primary `:root { ... }` block inside `src/index.css`."""
    m = re.search(r":root\s*\{([^}]*)\}", css or "", re.DOTALL)
    return m, (m.group(1) if m else "")


def parse_root_rgb_tokens(css: str) -> dict[str, tuple[int, int, int]]:
    """Parse all RGB color variables defined in `:root { ... }`."""
    _, body = _extract_root_block(css)
    if not body:
        return {}
    tokens: dict[str, tuple[int, int, int]] = {}
    for m in re.finditer(r"(--[a-zA-Z0-9-]+)\s*:\s*([^;]+);", body):
        var_name = m.group(1).strip()
        if var_name not in _RGB_COLOR_VARS:
            continue
        rgb, _ = _parse_color_value_to_rgb(m.group(2))
        if rgb is not None:
            tokens[var_name] = rgb
    return tokens


def detect_css_theme_mode(css: str | None) -> str:
    """Detect 'light', 'dark', or 'unknown' directly from `:root --background` luminance."""
    if not css:
        return "unknown"
    tokens = parse_root_rgb_tokens(css)
    bg = tokens.get("--background") or tokens.get("--card")
    if bg is None:
        return "unknown"
    lum = relative_luminance(bg)
    if lum >= 0.45:
        return "light"
    if lum <= 0.30:
        return "dark"
    return "unknown"


def infer_target_theme_mode(
    user_request: str | None = None,
    blueprint: dict[str, Any] | None = None,
    css: str | None = None,
) -> str:
    """Determine the target theme surface polarity ('light', 'dark', or 'unknown')."""
    req = (user_request or "").strip()
    if req:
        has_light = bool(_LIGHT_CUE_RE.search(req))
        has_dark = bool(_DARK_CUE_RE.search(req))
        if has_light and not has_dark:
            return "light"
        if has_dark and not has_light:
            return "dark"
        # If both words appear (e.g. "change from dark theme to light theme"), inspect target preposition
        m_to = re.search(r"\b(?:to|into|with)\s+(?:a\s+)?(?:clean\s+|crisp\s+|modern\s+|warm\s+|minimal\s+)?(light|dark|white|bright)\b", req, re.IGNORECASE)
        if m_to:
            word = m_to.group(1).lower()
            return "dark" if word == "dark" else "light"

    css_mode = detect_css_theme_mode(css)
    if css_mode != "unknown":
        return css_mode

    bp_theme = str((blueprint or {}).get("palette_theme") or "").lower()
    if any(k in bp_theme for k in ("dark", "obsidian", "midnight", "charcoal", "noir", "night")):
        return "dark"
    if any(k in bp_theme for k in ("light", "white", "ivory", "cream", "paper", "bright", "porcelain")):
        return "light"
    return "unknown"


def is_palette_color_overhaul(user_request: str | None) -> bool:
    """Return True when the user asked for a specific brand/accent palette shift (beyond light/dark flip)."""
    req = (user_request or "").strip()
    if not req:
        return False
    return bool(_PALETTE_HUE_CUE_RE.search(req))


def validate_and_calibrate_theme_css(
    css: str,
    target_mode: str | None = None,
) -> tuple[str, list[str]]:
    """
    Deterministic Token Sanity Guard for `src/index.css`.
    Fixes:
      1. Hex / comma-separated / rgb() values inside Tailwind RGB triplet tokens.
      2. Harsh solid black `--border` on light backgrounds (the #1 light-theme defect!)
         and glaring white `--border` on dark backgrounds.
      3. Inverted `--foreground` / `--card-foreground` / `--muted-foreground` contrast.
      4. Missing or low-contrast semantic status (`--success`, `--warning`, `--danger`, `--info`)
         and `--chart-1..5` tokens.
    Returns `(calibrated_css, notes_of_fixes_applied)`.
    """
    if not css or not isinstance(css, str):
        return css, []

    root_match, root_body = _extract_root_block(css)
    if not root_match:
        return css, []

    fixes: list[str] = []
    parsed: dict[str, tuple[int, int, int]] = {}

    # 1. Normalize non-triplet RGB formats (#hex, rgb(), comma-separated) in :root
    def _normalize_decl(m: re.Match) -> str:
        indent = m.group(1)
        var_name = m.group(2)
        raw_val = m.group(3)
        if var_name not in _RGB_COLOR_VARS:
            return m.group(0)
        rgb, is_clean = _parse_color_value_to_rgb(raw_val)
        if rgb is None:
            return m.group(0)
        parsed[var_name] = rgb
        if not is_clean:
            fixes.append(f"Normalized {var_name} to space-separated RGB triplet ({rgb[0]} {rgb[1]} {rgb[2]})")
            return f"{indent}{var_name}: {rgb[0]} {rgb[1]} {rgb[2]};"
        return m.group(0)

    new_body = re.sub(
        r"([ \t]*)(--[a-zA-Z0-9-]+)\s*:\s*([^;\n]+);",
        _normalize_decl,
        root_body,
    )

    bg = parsed.get("--background")
    card = parsed.get("--card") or bg
    if bg is None:
        return css, fixes

    bg_lum = relative_luminance(bg)
    mode = "light" if bg_lum >= 0.45 else ("dark" if bg_lum <= 0.30 else (target_mode or "unknown"))
    if mode not in ("light", "dark"):
        return css[: root_match.start(1)] + new_body + css[root_match.end(1) :], fixes

    def _upsert_var(body_text: str, var_name: str, rgb: tuple[int, int, int]) -> str:
        triplet = f"{rgb[0]} {rgb[1]} {rgb[2]}"
        pat = re.compile(rf"([ \t]*){re.escape(var_name)}\s*:\s*[^;\n]+;")
        if pat.search(body_text):
            return pat.sub(rf"\g<1>{var_name}: {triplet};", body_text, count=1)
        suffix = "" if body_text.endswith("\n") else "\n"
        return f"{body_text}{suffix}  {var_name}: {triplet};\n"

    # 2. Foreground / Card-Foreground / Muted-Foreground contrast guard
    fg = parsed.get("--foreground")
    if fg is None or contrast_ratio(fg, bg) < 4.5:
        safe_fg = (15, 23, 42) if mode == "light" else (241, 245, 249)
        new_body = _upsert_var(new_body, "--foreground", safe_fg)
        parsed["--foreground"] = safe_fg
        fixes.append(f"Calibrated --foreground for {mode} background contrast")
        fg = safe_fg

    card_fg = parsed.get("--card-foreground")
    if card is not None and (card_fg is None or contrast_ratio(card_fg, card) < 4.5):
        safe_card_fg = (15, 23, 42) if mode == "light" else (241, 245, 249)
        new_body = _upsert_var(new_body, "--card-foreground", safe_card_fg)
        parsed["--card-foreground"] = safe_card_fg
        fixes.append(f"Calibrated --card-foreground for {mode} card contrast")

    muted_fg = parsed.get("--muted-foreground")
    ref_surface = card or bg
    if muted_fg is None or contrast_ratio(muted_fg, ref_surface) < 4.5:
        safe_muted_fg = (71, 85, 105) if mode == "light" else (148, 163, 184)
        new_body = _upsert_var(new_body, "--muted-foreground", safe_muted_fg)
        parsed["--muted-foreground"] = safe_muted_fg
        fixes.append(f"Calibrated --muted-foreground for {mode} WCAG AA readability")

    # 3. Border Luminance Guard (kills solid black wireframe borders on light & glaring white on dark!)
    border_rgb = parsed.get("--border")
    if mode == "light":
        if border_rgb is None or relative_luminance(border_rgb) < 0.58:
            # Blend 88% canvas with 12% foreground so warm cream stays warm and cool white stays crisp slate-200
            safe_border = _blend_rgb(bg, fg, 0.12)
            if relative_luminance(safe_border) < 0.72:
                safe_border = (226, 232, 240)
            new_body = _upsert_var(new_body, "--border", safe_border)
            parsed["--border"] = safe_border
            fixes.append(
                f"Softened harsh light-mode --border ({border_rgb} -> {safe_border}) to eliminate dark wireframe outlines"
            )
    else:
        if border_rgb is None or relative_luminance(border_rgb) > 0.45:
            safe_border = _blend_rgb(card or bg, fg, 0.14)
            if relative_luminance(safe_border) > 0.18:
                safe_border = (38, 45, 64)
            new_body = _upsert_var(new_body, "--border", safe_border)
            parsed["--border"] = safe_border
            fixes.append(
                f"Calibrated dark-mode --border ({border_rgb} -> {safe_border}) to avoid glaring white outlines"
            )

    # 4. Backfill & contrast-check semantic status (--success/--warning/--danger/--info) and --chart-1..5 tokens
    defaults = _LIGHT_DEFAULTS if mode == "light" else _DARK_DEFAULTS
    for var_name, default_rgb in defaults.items():
        existing = parsed.get(var_name)
        if existing is None:
            new_body = _upsert_var(new_body, var_name, default_rgb)
            parsed[var_name] = default_rgb
        elif var_name in ("--success", "--warning", "--danger", "--info"):
            # Ensure soft badge `bg-<status>/15 text-<status>` stays legible (>= 3.8:1 over card surface)
            tinted_bg = _blend_rgb(ref_surface, existing, 0.15)
            if contrast_ratio(existing, tinted_bg) < 3.8:
                new_body = _upsert_var(new_body, var_name, default_rgb)
                parsed[var_name] = default_rgb
                fixes.append(f"Boosted {var_name} contrast for {mode}-mode status badges")

    updated_css = css[: root_match.start(1)] + new_body + css[root_match.end(1) :]
    return updated_css, fixes


def audit_css_tokens(css: str | None, expected_mode: str | None = None) -> list[str]:
    """Layer 1 read-only audit of `:root` RGB tokens in `src/index.css`."""
    if not css:
        return []
    _, root_body = _extract_root_block(css)
    if not root_body:
        return []

    issues: list[str] = []
    parsed: dict[str, tuple[int, int, int]] = {}
    for m in re.finditer(r"(--[a-zA-Z0-9-]+)\s*:\s*([^;\n]+);", root_body):
        var_name = m.group(1).strip()
        if var_name not in _RGB_COLOR_VARS:
            continue
        rgb, is_clean = _parse_color_value_to_rgb(m.group(2))
        if rgb is not None:
            parsed[var_name] = rgb
            if not is_clean:
                issues.append(
                    f"src/index.css: `{var_name}` is not a space-separated RGB triplet ('{m.group(2).strip()}'), breaking Tailwind opacity utilities."
                )

    bg = parsed.get("--background")
    if bg is None:
        return issues

    bg_lum = relative_luminance(bg)
    detected_mode = "light" if bg_lum >= 0.45 else ("dark" if bg_lum <= 0.30 else "unknown")

    if expected_mode == "light" and detected_mode == "dark":
        issues.append(f"src/index.css: Light theme requested, but `--background` is still dark RGB {bg}.")
    elif expected_mode == "dark" and detected_mode == "light":
        issues.append(f"src/index.css: Dark theme requested, but `--background` is still light RGB {bg}.")

    fg = parsed.get("--foreground")
    if fg and contrast_ratio(fg, bg) < 4.5:
        issues.append(
            f"src/index.css: `--foreground` {fg} has low contrast ({contrast_ratio(fg, bg):.2f}:1) against `--background` {bg}."
        )

    border = parsed.get("--border")
    if detected_mode == "light" and border and relative_luminance(border) < 0.55:
        issues.append(
            f"src/index.css: Harsh dark `--border` {border} on light background creates black wireframe outlines (use soft pale border like `226 232 240`)."
        )
    elif detected_mode == "dark" and border and relative_luminance(border) > 0.50:
        issues.append(
            f"src/index.css: Glaring light `--border` {border} on dark background creates harsh outlines (use subtle dark border like `38 45 64`)."
        )

    return issues


# ── Per-File Static Theme-Residue Scanner ──────────────────────────────────────

_DARK_BG_CONTEXT_RE = re.compile(
    r"\b(?:bg-(?:slate|zinc|gray|neutral|stone)-(?:800|900|950)|bg-black|bg-primary|bg-indigo-(?:600|700|800|900)|"
    r"bg-violet-(?:600|700|800|900)|bg-blue-(?:600|700|800|900)|bg-emerald-(?:600|700|800|900)|"
    r"bg-gradient-to-|from-(?:indigo|violet|purple|blue|slate|zinc|emerald|cyan)-(?:600|700|800|900))\b"
)
_LIGHT_BG_CONTEXT_RE = re.compile(
    r"\b(?:bg-white(?!\s*/)|bg-(?:slate|zinc|gray|neutral|stone|emerald|rose|amber|blue|indigo|violet)-(?:50|100|200))\b"
)

# Dark-mode classes that become ugly/unreadable residue on a Light theme
_LIGHT_MODE_RESIDUE_PATTERNS: list[tuple[str, re.Pattern, bool]] = [
    # (label, regex, skip_if_dark_bg_on_same_line)
    (
        "pale dark-mode badge/label text (text-*-100/200/300)",
        re.compile(r"(?<!dark:)\btext-(?:emerald|green|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|red|amber|yellow|orange|lime|slate|zinc|gray|neutral)-(?:100|200|300)\b"),
        True,
    ),
    (
        "hardcoded dark surface background (bg-slate/zinc/gray-800..950 or dark hex)",
        re.compile(r"(?<!dark:)\b(?:bg-(?:slate|zinc|gray|neutral|stone)-(?:800|900|950)|bg-\[#(?:0[0-9a-fA-F]{5}|1[0-9a-fA-F]{5}|2[0-3][0-9a-fA-F]{4})\])"),
        False,
    ),
    (
        "dark-mode translucent white border/fill (border-white/* or bg-white/5..15)",
        re.compile(r"(?<!dark:)\b(?:border-white/(?:\[?0?\.\d+\]?|\d+)|bg-white/(?:\[?0?\.[01]\d*\]?|5|10|15))\b"),
        True,
    ),
    (
        "harsh solid black/slate-900 border",
        re.compile(r"(?<!dark:)\bborder-(?:black|slate-900|slate-950|zinc-900|zinc-950|gray-900|gray-950)\b"),
        False,
    ),
    (
        "hardcoded dark inline chart/tooltip hex",
        re.compile(r"(?:backgroundColor|fill|stroke)\s*[:=]\s*['\"]#(?:0[0-9a-fA-F]{5}|1[0-9a-fA-F]{5}|2[0-3][0-9a-fA-F]{4})['\"]"),
        False,
    ),
]

# Light-mode classes that become harsh/unreadable residue on a Dark theme
_DARK_MODE_RESIDUE_PATTERNS: list[tuple[str, re.Pattern, bool]] = [
    # (label, regex, skip_if_light_bg_on_same_line)
    (
        "hardcoded white/light surface background (bg-white / bg-slate-50..100 / light hex)",
        re.compile(r"(?<!dark:)\b(?:bg-white(?![/\w-])|bg-(?:slate|zinc|gray|neutral|stone)-(?:50|100)|bg-\[#(?:[fF]{3}|[fF][0-9a-fA-F]{5}|[eE][89a-fA-F][0-9a-fA-F]{4})\])"),
        False,
    ),
    (
        "hardcoded dark ink text (text-slate/gray-800..950 or dark semantic -700..900)",
        re.compile(r"(?<!dark:)\btext-(?:slate|zinc|gray|neutral|stone)-(?:700|800|900|950)\b|(?<!dark:)\btext-black\b"),
        True,
    ),
    (
        "hardcoded light-mode border (border-slate/gray-100..300)",
        re.compile(r"(?<!dark:)\bborder-(?:slate|zinc|gray|neutral|stone)-(?:100|200|300)\b"),
        True,
    ),
    (
        "hardcoded light inline chart/tooltip hex",
        re.compile(r"(?:backgroundColor|fill|stroke)\s*[:=]\s*['\"]#(?:[fF]{3}|[fF][0-9a-fA-F]{5}|[eE][0-9a-fA-F]{5})['\"]"),
        False,
    ),
]

_HARDCODED_HUE_RE = re.compile(
    r"\b(?:bg|text|border|from|to|via|ring)-(?:violet|purple|indigo|cyan|sky|blue|emerald|teal|rose|pink|fuchsia|amber|orange|red|green)-(?:300|400|500|600|700)\b"
)
_INLINE_CHART_HEX_RE = re.compile(r"(?:stroke|fill|stopColor)\s*[:=]\s*['\"]#[0-9a-fA-F]{6}['\"]")


def find_theme_residue_files(
    files: dict[str, str] | None,
    target_mode: str,
    is_palette_overhaul: bool = False,
) -> dict[str, list[str]]:
    """
    Scan `.tsx`, `.jsx`, and `.ts` files for hardcoded theme classes or inline hex colors
    that clash with `target_mode` ('light' or 'dark') or a requested palette color overhaul.
    Returns `{file_path: [concise finding descriptions]}` for ONLY the files needing cleanup.
    """
    if not files or target_mode not in ("light", "dark"):
        if not (files and is_palette_overhaul):
            return {}

    patterns = (
        _LIGHT_MODE_RESIDUE_PATTERNS
        if target_mode == "light"
        else (_DARK_MODE_RESIDUE_PATTERNS if target_mode == "dark" else [])
    )
    flagged: dict[str, list[str]] = {}

    for fpath, code in sorted(files.items()):
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".jsx", ".ts")):
            continue
        low = fpath.lower()
        if low.endswith(("types.ts", "utils.ts", "main.tsx", "vite-env.d.ts")):
            continue

        file_hits: dict[str, list[str]] = {}
        for line in code.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("*"):
                continue

            for label, pat, check_bg_ctx in patterns:
                matches = pat.findall(line)
                if not matches:
                    continue
                if check_bg_ctx:
                    if target_mode == "light" and _DARK_BG_CONTEXT_RE.search(line):
                        continue
                    if target_mode == "dark" and _LIGHT_BG_CONTEXT_RE.search(line):
                        continue
                samples = file_hits.setdefault(label, [])
                for tok in matches:
                    tok_str = tok if isinstance(tok, str) else str(tok)
                    if tok_str and tok_str not in samples and len(samples) < 4:
                        samples.append(tok_str)

            if is_palette_overhaul and fpath.endswith((".tsx", ".jsx")):
                hue_hits = _HARDCODED_HUE_RE.findall(line)
                hex_hits = _INLINE_CHART_HEX_RE.findall(line)
                if hue_hits:
                    samples = file_hits.setdefault("hardcoded accent Tailwind hues", [])
                    for h in hue_hits:
                        if h not in samples and len(samples) < 4:
                            samples.append(h)
                if hex_hits:
                    samples = file_hits.setdefault("hardcoded inline SVG/chart hex colors", [])
                    for h in hex_hits:
                        if h not in samples and len(samples) < 4:
                            samples.append(h)

        if file_hits:
            flagged[fpath] = [
                f"{label}: {', '.join(samples)}"
                for label, samples in list(file_hits.items())[:4]
            ]

    return flagged


def uses_design_tokens(files: dict[str, str] | None) -> bool:
    """Returns True when src/index.css defines :root tokens and TSX files use semantic token classes."""
    if not files:
        return False
    css = files.get("src/index.css") or ""
    if not (":root" in css and "--background" in css and ("--primary" in css or "--card" in css)):
        return False
    combined_tsx = " ".join(
        code for path, code in files.items() if isinstance(code, str) and path.endswith((".tsx", ".jsx"))
    )
    return bool(_SEMANTIC_TOKEN_RE.search(combined_tsx))


def wants_theme_toggle(user_request: str | None, delta_plan: dict | None = None) -> bool:
    """Returns True when the request asks to add an interactive dark/light toggle rather than replacing the palette."""
    if isinstance(delta_plan, dict) and delta_plan.get("theme_decision") == "add_toggle_keep_both":
        return True
    return bool(_THEME_TOGGLE_RE.search(user_request or ""))
