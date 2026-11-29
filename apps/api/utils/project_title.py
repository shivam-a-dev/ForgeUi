# utils/project_title.py
"""Shared helpers for deriving, extracting, and validating project titles."""

from typing import Any

PLACEHOLDER_TITLES = {"", "new project", "untitled project", "active project"}


def is_placeholder_title(title: str | None) -> bool:
    return (title or "").strip().lower() in PLACEHOLDER_TITLES


def extract_llm_text(content: Any) -> str:
    """Safely extracts plain text from string or LangChain multimodal content-part lists."""
    if isinstance(content, list):
        raw = " ".join(
            part.get("text", str(part)) if isinstance(part, dict) else str(part)
            for part in content
        )
    else:
        raw = str(content or "")
    lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
    first_line = lines[0] if lines else ""
    return first_line.replace('"', "").replace("*", "").strip(" '.,:;!?-")


def derive_fallback_title(prompt_text: str | None) -> str:
    """Derives a clean, readable 3-5 word title from a user prompt when LLM auto-titling is unavailable."""
    cleaned = " ".join((prompt_text or "").replace("\n", " ").split()).strip(" \"'*.,:;!?-")
    if not cleaned:
        return "Untitled Project"
    words = cleaned.split()[:5]
    title = " ".join(words)
    if len(title) > 42:
        title = title[:39].rstrip() + "..."
    return (title[0].upper() + title[1:]) if title else "Untitled Project"
