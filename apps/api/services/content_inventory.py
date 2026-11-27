# services/content_inventory.py
"""
Content Inventory Service for ForgeUI.

Before a broad follow-up rewrite (reference-driven redesign, theme overhaul, or a restore),
an LLM reads the current source and lists every user-visible section/component.

The inventory is model-derived (no hardcoded component lists) and is used as:
- a must-keep checklist for codegen and visual_refiner, and
- an objective regression signal for the visual critic (anchor texts that disappeared from the code).
"""

import json
import re

from models import reasoning_model
from schemas import ContentInventory

inventory_model = reasoning_model.with_structured_output(ContentInventory)

_MAX_SOURCE_CHARS = 90_000

INVENTORY_PROMPT = """You are auditing a React + Tailwind application before it is modified.
List EVERY meaningful user-visible element a person would notice was missing if it disappeared:
screens/tabs, navigation items, brand mark and app name, hero/welcome banners, KPI/metric cards,
charts (and their type), tables, lists, feeds, forms, filters, toggles, and other notable widgets.

Rules:
- Describe what IS in the code. Do not invent or suggest anything.
- For each element, copy one short user-visible string verbatim from the source into `anchor_text`
  (its title/label as it literally appears in the code). Leave it empty if no literal string exists.
- Group repeated elements sensibly (e.g. one entry per KPI card, one entry per chart, one per table).

Project blueprint (for context only):
{blueprint}

Source files:
{sources}
"""


def _collect_sources(files: dict[str, str]) -> str:
    parts: list[str] = []
    budget = _MAX_SOURCE_CHARS
    ui_files = sorted(
        (p for p in files if p.endswith((".tsx", ".jsx", ".ts", ".js")) and isinstance(files[p], str)),
        key=lambda p: (0 if p.endswith("App.tsx") else 1, p),
    )
    for path in ui_files:
        code = files[path]
        if budget <= 0:
            break
        chunk = code[:budget]
        parts.append(f"--- {path} ---\n{chunk}")
        budget -= len(chunk)
    return "\n\n".join(parts)


def extract_content_inventory(files: dict[str, str] | None, blueprint: dict | None = None) -> dict | None:
    """Return a ContentInventory dict for the given files, or None if extraction fails."""
    if not files:
        return None
    try:
        prompt = (
            INVENTORY_PROMPT
            .replace("{blueprint}", json.dumps(blueprint or {}, indent=2)[:4000])
            .replace("{sources}", _collect_sources(files))
        )
        inventory: ContentInventory = inventory_model.invoke([{"role": "user", "content": prompt}])
        data = inventory.model_dump()
        print(f"[content_inventory] Extracted {len(data.get('items', []))} items across {len(data.get('screens', []))} screen(s).")
        return data
    except Exception as e:
        print(f"[content_inventory] Extraction failed (continuing without inventory): {e}")
        return None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def find_missing_items(inventory: dict | None, files: dict[str, str] | None) -> list[dict]:
    """
    Objective regression signal: inventory items whose verbatim anchor text no longer
    appears anywhere in the generated source. Items without an anchor are not checked.
    """
    if not inventory or not files:
        return []
    corpus = _normalize(" ".join(c for c in files.values() if isinstance(c, str)))
    missing = []
    for item in inventory.get("items", []):
        anchor = _normalize(item.get("anchor_text", ""))
        if anchor and len(anchor) >= 3 and anchor not in corpus:
            missing.append(item)
    return missing


def format_inventory(inventory: dict | None, max_items: int = 80) -> str:
    """Render an inventory as a compact checklist for prompts."""
    if not inventory:
        return ""
    lines = []
    if inventory.get("app_name"):
        lines.append(f"App name: {inventory['app_name']}")
    if inventory.get("screens"):
        lines.append(f"Screens: {', '.join(inventory['screens'])}")
    for item in inventory.get("items", [])[:max_items]:
        where = " / ".join(x for x in (item.get("screen"), item.get("file")) if x)
        anchor = f' — "{item["anchor_text"]}"' if item.get("anchor_text") else ""
        lines.append(f"- [{item.get('kind', 'element')}] {item.get('name', '')}{anchor}" + (f" ({where})" if where else ""))
    return "\n".join(lines)


def format_missing_items(missing: list[dict]) -> str:
    return "\n".join(
        f"- [{m.get('kind', 'element')}] {m.get('name', '')} (anchor \"{m.get('anchor_text', '')}\" no longer found in code)"
        for m in missing
    )

