# utils/theme_utils.py
"""Shared helpers for detecting semantic design-token usage and theme-toggle intent."""

import re

_SEMANTIC_TOKEN_RE = re.compile(
    r"\b(?:bg-background|bg-card|text-foreground|bg-primary|border-border)\b"
)
_THEME_TOGGLE_RE = re.compile(
    r"\b(?:toggle|switcher|switch\s+between|both\s+(?:light|dark)|add\s+(?:a\s+)?(?:dark|light)\s+mode)\b",
    re.IGNORECASE,
)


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
