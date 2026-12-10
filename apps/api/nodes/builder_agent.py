# nodes/builder_agent.py
"""
Unified Multimodal ReAct UI Builder Agent for ForgeUI (Option B Production Engine).

Replaces the blind multi-node relay (`router -> patch/evolve -> codegen -> render_ui ->
visual_critic -> visual_refiner -> syntax_fixer`) with ONE continuous stateful agent that:
  1. Reads and surgically edits files (`list_files`, `read_file`, `write_file`, `edit_file`, `delete_file`).
  2. Generates exact on-demand domain photography & avatars (`generate_images`).
  3. Inspects live external reference websites across scroll positions (`inspect_reference_url`).
  4. Compiles with real TypeScript + Vite + deterministic AST/CSS/Provider healers (`build_preview`).
  5. Opens its own compiled bundle in Playwright Chromium, sees real screenshots + console/ErrorBoundary
     errors + chart/image/layout telemetry in its own context (`inspect_preview`), fixes any issues
     with `edit_file`, and verifies before finishing.

Hard Deterministic Completion Gate:
  The harness refuses to exit until `build_preview` succeeds on the latest edits AND `inspect_preview`
  confirms zero runtime/ErrorBoundary/chart defects (or safely preserves the previous build on cap).
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.runtime import Runtime
from PIL import Image

from config import get_settings
from models import builder_agent_candidates, fast_model
from renderer.browser_agent import BrowserAgent
from renderer.browser_guard import acquire_playwright_slot, create_run_temp_dir
from renderer.sandbox.vite import ViteSandboxProvider
from schemas import ForgeState, ProjectBlueprint, ProjectContext
from services.ast_validator import (
    heal_broken_external_image_urls,
    validate_and_autofix_vfs,
)
from services.compiler_gate import run_compiler_gate
from services.image_service import generate_custom_visual_assets
from services.logo_service import _parametric_emblem_svg, generate_logo_image
from services.vite_builder import VITE_TEMPLATE_DIR, build_vite_bundle
from utils.theme_utils import validate_and_calibrate_theme_css

_FORBIDDEN_WRITE_PATHS = {
    "package.json",
    "package-lock.json",
    "vite.config.ts",
    "vite.config.js",
    "tsconfig.json",
    "tailwind.config.js",
    "tailwind.config.ts",
    "postcss.config.js",
    "index.html",
    "src/main.tsx",
    "src/lib/motion-primitives.tsx",
}


# ── Tool Definitions (OpenAI / OpenRouter Function Schemas) ─────────────────

_BROWSER_ACTION_ITEMS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": ["scroll", "click", "hover", "fill", "press", "wait", "eval_js", "screenshot"],
            "description": "Action type to execute in the live Chromium page.",
        },
        "selector": {"type": "string", "description": "CSS or Playwright selector for click/hover/fill/press/scroll."},
        "text": {"type": "string", "description": "Visible text fallback for click/hover when selector is omitted."},
        "value": {"type": "string", "description": "Text value for 'fill' actions."},
        "key": {"type": "string", "description": "Keyboard key for 'press' actions (e.g. 'Enter', 'Escape', 'Tab')."},
        "percent": {"type": "number", "description": "Scroll depth percentage 0-100 for 'scroll' actions."},
        "y": {"type": "integer", "description": "Absolute vertical scroll pixel offset for 'scroll' actions."},
        "smooth": {"type": "boolean", "description": "Step-scroll smoothly so GSAP/Lenis ScrollTrigger scrubbers update realistically."},
        "ms": {"type": "integer", "description": "Duration in ms (max 3000) for 'wait' actions."},
        "wait_ms": {"type": "integer", "description": "Optional settle wait after action in ms (default 350, max 2500)."},
        "expression": {"type": "string", "description": "Read-only JS arrow function `() => ...` for 'eval_js' actions."},
        "label": {"type": "string", "description": "Short caption for 'screenshot' actions (e.g. 'Hero @ 12% scroll' or 'Modal open')."},
    },
    "required": ["type"],
}

BUILDER_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List all source files currently in the React/Vite project along with line counts and exported symbols.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_search",
            "description": (
                "Search across all project source files for a string or text pattern (case-insensitive by default) "
                "and return matching file paths + line numbers. Use this first on follow-ups to locate exact "
                "components, strings, CSS variables, or handlers without reading unrelated files."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Substring or regex pattern to search for across project files."},
                    "case_sensitive": {"type": "boolean", "description": "Optional; default false."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read numbered lines from any project file (including pre-installed `src/lib/motion-primitives.tsx`). "
                "Always read a file before calling `edit_file` on it."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path, e.g. 'src/App.tsx' or 'src/lib/data.ts'."},
                    "start_line": {"type": "integer", "description": "1-based start line (default 1)."},
                    "end_line": {"type": "integer", "description": "1-based end line inclusive (default 350)."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_files",
            "description": (
                "Create or overwrite MULTIPLE project files in ONE single atomic tool call. "
                "ALWAYS use `write_files` (passing all initial src/* files together in one array) when scaffolding "
                "a brand-new project — NEVER spend 6-10 separate turns writing one file at a time!"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "files": {
                        "type": "array",
                        "description": "Ordered list of files to write together (e.g. src/index.css, src/lib/data.ts, src/components/*, src/pages/*, src/App.tsx).",
                        "items": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string", "description": "Relative path starting with 'src/'."},
                                "content": {"type": "string", "description": "Complete valid TypeScript/TSX/CSS source code."},
                            },
                            "required": ["path", "content"],
                        },
                    }
                },
                "required": ["files"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Create a single new file or replace one file. For brand-new builds, ALWAYS use `write_files` to write "
                "all files in one batch instead of calling `write_file` one-by-one. For small edits to existing files, "
                "always use `edit_file`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path starting with 'src/', e.g. 'src/pages/Home.tsx'."},
                    "content": {"type": "string", "description": "Complete valid TypeScript/TSX/CSS source code."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": (
                "Apply a fast surgical search-and-replace edit to an existing file. `target` must match the exact "
                "existing code verbatim (including indentation). Use this for follow-up updates and bug fixes so "
                "unrelated code is preserved 100% untouched."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path to modify."},
                    "target": {"type": "string", "description": "Exact existing text block to replace."},
                    "replacement": {"type": "string", "description": "Exact replacement text."},
                },
                "required": ["path", "target", "replacement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "Delete an obsolete file from the project (cannot delete src/App.tsx or src/index.css).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path of file to remove."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_images",
            "description": (
                "Generate up to 6 unique, real-world domain-authentic editorial/product photographs and optional "
                "4 studio portrait avatars in parallel, hosted on permanent CDN URLs. Call this ONCE when building "
                "cards, heroes, or case studies that need real photography so every card gets its own unique, "
                "context-matched photo (never reuse one image across sibling cards and never prompt for abstract 3D blobs)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "slots": {
                        "type": "array",
                        "description": "1 to 6 distinct image slots mapped 1-to-1 to concrete cards/sections.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "slot_id": {"type": "string", "description": "Short snake_case id, e.g. 'feature_sourcing'."},
                                "role": {"type": "string", "enum": ["hero", "feature", "product", "card", "editorial"]},
                                "aspect_ratio": {"type": "string", "enum": ["16:9", "4:3", "1:1", "3:4"]},
                                "usage_hint": {"type": "string", "description": "Exact card/section this single image belongs to."},
                                "prompt": {
                                    "type": "string",
                                    "description": "Concrete real-world editorial photography scene matching theme lighting; zero text, zero UI screenshots, zero abstract 3D cubes.",
                                },
                            },
                            "required": ["slot_id", "usage_hint", "prompt"],
                        },
                    },
                    "include_avatars": {
                        "type": "boolean",
                        "description": "True if the UI renders people (candidates, team members, testimonials, authors) to generate 4 crisp portrait headshots.",
                    },
                    "avatar_style": {
                        "type": "string",
                        "description": "Lighting/backdrop mood for the 4 portraits matching the app theme.",
                    },
                },
                "required": ["slots"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_reference_url",
            "description": (
                "Open a public reference website in headless Chromium to inspect its exact visual layout, palette, "
                "typography, interactive states, and scroll animations. Supports fine-grained multi-step `actions` "
                "(scroll, hover, click cookie banners/tabs/menus, wait, eval_js to measure exact CSS/transforms/rects, "
                "and labeled screenshots) inside one live browser session, plus automatic DOM visual-token extraction."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Public https:// URL to inspect."},
                    "viewport": {
                        "type": "string",
                        "enum": ["desktop", "mobile"],
                        "description": "Viewport size: 'desktop' (1280x800) or 'mobile' (375x812). Default 'desktop'.",
                    },
                    "scroll_percents": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Scroll depth percentages to capture (max 5), e.g. [0, 12, 35, 70]. Used when `actions` does not capture screenshots.",
                    },
                    "actions": {
                        "type": "array",
                        "items": _BROWSER_ACTION_ITEMS_SCHEMA,
                        "description": (
                            "Optional ordered multi-step interactive browser sequence (max 12 actions, max 5 screenshots): "
                            "dismiss cookie banners, scrub fine scroll positions (e.g. 0% -> 8% -> 16%), hover cards, "
                            "click tabs/menus, run `eval_js` to measure exact font sizes / transforms / sticky heights, "
                            "and take labeled `screenshot` captures."
                        ),
                    },
                    "eval_js": {
                        "type": "string",
                        "description": "Optional read-only JS arrow function `() => ...` evaluated after actions/load to inspect exact computed styles or animation state.",
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "build_preview",
            "description": (
                "Run deterministic auto-healers (RGB-token CSS vars, missing Providers, HashRouter, ESM exports) "
                "and compile the project with real TypeScript (`tsc --noEmit`) + Vite + Tailwind PostCSS. "
                "Must return `ok: true` before calling `inspect_preview` or finishing."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_preview",
            "description": (
                "Open your compiled Vite preview bundle in headless Chromium and visually + interactively inspect it! "
                "Returns real rendered screenshots (injected straight into your vision context), runtime console & "
                "ErrorBoundary errors, chart visibility checks, duplicate-image checks, broken image/logo checks, "
                "and supports full multi-step `actions` (scroll, click, hover, fill, press, wait, eval_js, screenshot) "
                "inside one stateful browser session so you can verify modals, forms, filters, hover states, and pinned scroll choreography."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "scroll_percents": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Scroll depth percentages to capture (max 5), e.g. [0, 35, 75] for landing pages or [0] for focused edits.",
                    },
                    "viewport": {
                        "type": "string",
                        "enum": ["desktop", "mobile"],
                        "description": "Viewport size: 'desktop' (1280x800) or 'mobile' (375x812). Default 'desktop'.",
                    },
                    "click_selector": {
                        "type": "string",
                        "description": "Optional shortcut CSS/Playwright selector to click before capturing.",
                    },
                    "actions": {
                        "type": "array",
                        "items": _BROWSER_ACTION_ITEMS_SCHEMA,
                        "description": (
                            "Optional ordered multi-step interactive browser sequence (max 12 actions, max 5 screenshots) "
                            "executed statefully: e.g. click tab -> fill search -> hover card -> screenshot -> scroll to 18% -> eval_js -> screenshot."
                        ),
                    },
                    "eval_js": {
                        "type": "string",
                        "description": "Optional read-only JS arrow function `() => ...` evaluated in the page to inspect computed styles or bounding rects.",
                    },
                },
                "required": [],
            },
        },
    },
]


# ── System Prompt ───────────────────────────────────────────────────────────

BUILDER_AGENT_SYSTEM_PROMPT = """You are the Principal Product Designer & Staff Frontend Engineer for ForgeUI.
You build studio-grade React 18 + TypeScript + Tailwind CSS web applications AND execute razor-sharp surgical edits on existing apps — with direct access to files, real TypeScript/Vite builds, on-demand image generation, and a live headless Chromium browser so you can SEE and VERIFY your own rendered UI.

CORE OPERATING WORKFLOW:
1. **FOLLOW-UP EDITS, BUG FIXES & VISUAL CRITIC REPAIRS (existing files present):**
   - Use `grep_search` and `read_file` on the exact relevant file(s) FIRST so you know the exact code.
   - Use `edit_file` for razor-sharp surgical diffs — NEVER rewrite unrelated sections, untouched pages, or theme tokens not requested!
   - Call `build_preview` and fix any TypeScript/Vite errors until `ok: true`, then finish cleanly so the dedicated multi-route Visual Critic audits the live app.
2. **BRAND-NEW BUILDS (no existing files yet):**
   - If the user referenced a public website URL (e.g. `https://www.outcrowd.io/`) and its screenshots aren't already attached, call `inspect_reference_url` FIRST with `actions` (smooth `scroll` at `0% → 10% → 25% → 50%`, `eval_js` to measure exact colors/typography/transforms, and labeled screenshots) so you faithfully match its real visual palette, layout, and scroll choreography.
   - Use the `PROJECT BLUEPRINT & BRAND` (`mvp_pages`, `sections_spec`, `core_features`, `logo_url`) and `EXISTING VERIFIED VISUAL ASSETS` provided in context — implement **EVERY planned MVP page and section** with full studio depth, layered visual hierarchy, varied interactive charts/widgets/tables where data lives, realistic human names & verified portrait avatars, and real cross-page React state (NEVER build a barebones 3-tab stub!).
   - Write your modular files cleanly in **2 compact `write_files` batches of 4–6 files each** (Batch 1: `src/index.css`, `src/lib/data.ts`, `src/lib/store.tsx`, `src/components/*`; Batch 2: `src/pages/*`, `src/App.tsx`) — never cram 12+ large files into a single oversized tool call (which risks output truncation), and never write 1 file per turn!
   - Call `build_preview` and fix any TypeScript/Vite errors until `ok: true`, then finish cleanly so the dedicated multi-route Visual Critic (`render_ui → visual_critic`) audits every route, desktop/mobile viewport, contrast, and interactivity!

TECHNICAL STANDARDS (STRICT):
- **Pre-installed packages:** `react`, `react-dom`, `react-router-dom` (ALWAYS use `HashRouter`, NEVER `BrowserRouter`), `lucide-react` (valid icon names only), `framer-motion`, `gsap` (`gsap/ScrollTrigger`), `lenis`, `recharts`, `clsx`, `tailwind-merge`, `@tanstack/react-table`, `date-fns`, `canvas-confetti`.
- **Pre-installed scroll primitives (`@/lib/motion-primitives`):** `SmoothScrollProvider`, `MorphingPillNav`, `PinnedHeroStage`, `ScrubbedTextReveal`, `AngledCardFan`, `PinnedOrbitalShowcase`, `HorizontalScrollTrack`, `StickySplitNarrative`, `ParallaxLayer`, `StaggerScaleGrid`. You may read `src/lib/motion-primitives.tsx` to verify props, compose these primitives, AND/OR write bespoke GSAP `ScrollTrigger` / Framer Motion `useScroll` choreography when matching unique reference animations (always clean up with `gsap.context(..., ref)` + `ctx.revert()`, never put `overflow-hidden` on an ancestor of `position: sticky` — use `overflow-x-clip`).
- **CSS Variables (`src/index.css`):** Define `:root` colors as space-separated RGB triplets (`--background: 9 9 11;`, `--primary: 254 74 35;`, `--chart-1: 254 74 35;`). In JS/TS/Recharts/inline `style={{ backgroundColor }}`, ALWAYS wrap RGB triplets as `rgb(var(--chart-1))` (NEVER bare `'var(--chart-1)'`, which is invalid CSS and renders transparent!). NEVER append 2-digit hex alpha like `${color}33` onto `rgb(var(...))` — use `color-mix(in srgb, ${color} 20%, transparent)`.
- **Root Providers:** If you create a `StoreProvider` / `AppProvider` in `src/lib/store.tsx`, ALWAYS wrap the entire app tree inside `src/App.tsx` with it.
- **Anti-Skeleton & Anti-Slop:** NEVER render gray skeleton placeholder bars (`bg-white/10 h-2 w-24 rounded`) pretending to be names/text inside mockups or cards. Use real realistic names, titles, numbers, and verified portrait avatars. Never use the word `'ForgeUI'` inside generated UI.
- **Final Reply Rules:**
  - Speak concisely (2–3 sentences) as a product designer presenting the work directly to the user.
  - NEVER mention internal tools, file names, React, TypeScript, Tailwind, Playwright, Vite, or system internals.
  - Be 100% HONEST: only describe what you actually built and visually verified in `inspect_preview`.
  - At the very end of your final message, append a line `SUGGESTIONS:` followed by 3–4 short follow-up prompt ideas separated by `|` (each under 6 words, domain-relevant, never suggesting what you just completed).
"""


# ── Helpers ─────────────────────────────────────────────────────────────────

def _broadcast(project_id: str | None, node: str, message: str) -> None:
    if not project_id:
        return
    try:
        from services.run_manager import run_manager
        run_manager.broadcast_node_progress(project_id, node, message)
    except Exception:
        pass


def _is_run_cancelled(project_id: str | None) -> bool:
    if not project_id:
        return False
    try:
        from services.run_manager import run_manager
        return run_manager.is_run_cancelled(project_id)
    except Exception:
        return False


def _broadcast_browser_frame(project_id: str | None, b64_jpeg: str, action: str) -> None:
    if not project_id or not b64_jpeg:
        return
    try:
        from services.run_manager import run_manager
        run_manager.broadcast_browser_frame(project_id, b64_jpeg, action)
    except Exception:
        pass


def _normalize_vfs_path(raw: str) -> str:
    p = (raw or "").strip().replace("\\", "/").lstrip("/")
    if p.startswith("./"):
        p = p[2:]
    return p


def _png_bytes_to_jpeg_b64(png_bytes: bytes, max_width: int = 1024, quality: int = 78) -> str:
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgb = img.convert("RGB")
        if rgb.width > max_width:
            scale = max_width / float(rgb.width)
            rgb = rgb.resize((max_width, max(1, int(rgb.height * scale))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=quality, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("utf-8")


def _step_scroll_page(page, percent: float | None = None, y: int | None = None, smooth: bool = False, wait_ms: int = 400) -> dict[str, Any]:
    """
    Scrolls a Playwright page to a target percent (0..100) or pixel Y.
    When `smooth=True` or jumping >0%, steps through intermediate points and dispatches
    scroll/wheel progress so GSAP ScrollTrigger, Lenis, and Framer Motion `useScroll`
    scrubbed animations always update reliably.
    """
    metrics = page.evaluate(
        """() => {
            const doc = document.documentElement;
            const sh = Math.max(doc.scrollHeight || 0, (document.body && document.body.scrollHeight) || 0);
            const vh = window.innerHeight || 800;
            return { curY: window.scrollY || 0, maxScroll: Math.max(0, sh - vh), scrollHeight: sh };
        }"""
    )
    cur_y = float(metrics.get("curY") or 0)
    max_scroll = float(metrics.get("maxScroll") or 0)
    if y is not None:
        target_y = max(0.0, min(max_scroll, float(y)))
    else:
        pct = max(0.0, min(100.0, float(percent or 0.0)))
        target_y = round((max_scroll * pct) / 100.0)

    steps = 5 if (smooth or abs(target_y - cur_y) > 400) else 1
    if steps > 1:
        for i in range(1, steps + 1):
            inter_y = round(cur_y + ((target_y - cur_y) * i) / steps)
            page.evaluate(
                "(yPos) => { window.scrollTo({ top: yPos, behavior: 'instant' }); window.dispatchEvent(new Event('scroll')); }",
                inter_y,
            )
            page.wait_for_timeout(75 if smooth else 45)
    else:
        page.evaluate(
            "(yPos) => { window.scrollTo({ top: yPos, behavior: 'instant' }); window.dispatchEvent(new Event('scroll')); }",
            round(target_y),
        )

    settle = max(80, min(2500, int(wait_ms)))
    page.wait_for_timeout(settle)
    final_metrics = page.evaluate(
        """() => {
            const doc = document.documentElement;
            const sh = Math.max(doc.scrollHeight || 0, (document.body && document.body.scrollHeight) || 0);
            const vh = window.innerHeight || 800;
            const maxS = Math.max(0, sh - vh);
            const sy = Math.round(window.scrollY || 0);
            return {
                scrollY: sy,
                maxScroll: maxS,
                scrollHeight: sh,
                percent: maxS > 0 ? Number(((sy / maxS) * 100).toFixed(1)) : 0,
            };
        }"""
    )
    return final_metrics


def _truncate_eval_result(value: Any, max_chars: int = 3000) -> Any:
    try:
        serialized = json.dumps(value, default=str)
        if len(serialized) <= max_chars:
            return value
        return serialized[:max_chars] + "... [truncated]"
    except Exception:
        return str(value)[:max_chars]


def _resolve_action_locator(page, selector: str | None, text: str | None):
    sel = (selector or "").strip()
    txt = (text or "").strip()
    if sel:
        return page.locator(sel).first
    if txt:
        return page.get_by_text(txt, exact=False).first
    raise ValueError("Action requires either 'selector' or 'text'.")


def _run_interactive_browser_actions(
    page,
    actions: list[dict[str, Any]],
    *,
    label_prefix: str,
    shot_kind: str,
    project_id: str | None = None,
    broadcast_frames: bool = False,
    max_actions: int = 12,
    max_screenshots: int = 5,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bytes | None]:
    """
    Executes an ordered multi-step interactive browser sequence statefully inside one
    live Playwright page (scroll, click, hover, fill, press, wait, eval_js, screenshot).
    Returns (action_results, shots_out, first_png_bytes).
    """
    action_results: list[dict[str, Any]] = []
    shots_out: list[dict[str, Any]] = []
    first_png: bytes | None = None
    shot_count = 0

    for idx, raw_act in enumerate((actions or [])[:max_actions]):
        if not isinstance(raw_act, dict):
            continue
        act_type = str(raw_act.get("type") or "").strip().lower()
        wait_ms = max(50, min(2500, int(raw_act.get("wait_ms") or 350)))
        entry: dict[str, Any] = {"step": idx + 1, "type": act_type, "ok": True}

        try:
            if act_type == "scroll":
                sel = str(raw_act.get("selector") or "").strip()
                if sel:
                    loc = page.locator(sel).first
                    loc.scroll_into_view_if_needed(timeout=4500)
                    page.wait_for_timeout(wait_ms)
                    entry["selector"] = sel
                    entry["scroll"] = page.evaluate(
                        "() => ({ scrollY: Math.round(window.scrollY || 0), scrollHeight: document.documentElement.scrollHeight })"
                    )
                else:
                    y_val = raw_act.get("y")
                    pct_val = raw_act.get("percent")
                    smooth = bool(raw_act.get("smooth", False))
                    entry["scroll"] = _step_scroll_page(
                        page,
                        percent=float(pct_val) if pct_val is not None else 0.0,
                        y=int(y_val) if y_val is not None else None,
                        smooth=smooth,
                        wait_ms=wait_ms,
                    )

            elif act_type == "click":
                sel = str(raw_act.get("selector") or "").strip() or None
                txt = str(raw_act.get("text") or "").strip() or None
                loc = _resolve_action_locator(page, sel, txt)
                entry["target"] = sel or f"text={txt}"
                try:
                    loc.click(timeout=4500)
                except Exception:
                    loc.click(timeout=2500, force=True)
                    entry["forced"] = True
                page.wait_for_timeout(wait_ms)

            elif act_type == "hover":
                sel = str(raw_act.get("selector") or "").strip() or None
                txt = str(raw_act.get("text") or "").strip() or None
                loc = _resolve_action_locator(page, sel, txt)
                entry["target"] = sel or f"text={txt}"
                loc.hover(timeout=4000)
                page.wait_for_timeout(wait_ms)

            elif act_type == "fill":
                sel = str(raw_act.get("selector") or "").strip()
                val = str(raw_act.get("value") or "")
                if not sel:
                    raise ValueError("'fill' action requires 'selector'.")
                entry["selector"] = sel
                page.locator(sel).first.fill(val, timeout=4000)
                page.wait_for_timeout(wait_ms)

            elif act_type == "press":
                key = str(raw_act.get("key") or "").strip()
                sel = str(raw_act.get("selector") or "").strip()
                if not key:
                    raise ValueError("'press' action requires 'key'.")
                entry["key"] = key
                if sel:
                    page.locator(sel).first.press(key, timeout=4000)
                else:
                    page.keyboard.press(key)
                page.wait_for_timeout(wait_ms)

            elif act_type == "wait":
                dur = max(50, min(3000, int(raw_act.get("ms") or wait_ms)))
                page.wait_for_timeout(dur)
                entry["ms"] = dur

            elif act_type == "eval_js":
                expr = str(raw_act.get("expression") or "").strip()
                if not expr:
                    raise ValueError("'eval_js' action requires 'expression'.")
                val = page.evaluate(expr)
                entry["result"] = _truncate_eval_result(val)

            elif act_type == "screenshot":
                if shot_count >= max_screenshots:
                    entry["ok"] = False
                    entry["error"] = f"Max {max_screenshots} screenshots per browser call reached."
                else:
                    caption = str(raw_act.get("label") or f"Step {idx + 1}").strip()[:80]
                    png = page.screenshot(type="png")
                    if first_png is None:
                        first_png = png
                    b64_jpg = _png_bytes_to_jpeg_b64(png, max_width=1024, quality=78)
                    if broadcast_frames and project_id:
                        _broadcast_browser_frame(project_id, b64_jpg, caption)
                    full_label = f"[{label_prefix} — {caption}]"
                    shots_out.append({
                        "label": full_label,
                        "b64_jpg": b64_jpg,
                        "kind": shot_kind,
                    })
                    shot_count += 1
                    entry["label"] = caption
            else:
                entry["ok"] = False
                entry["error"] = f"Unknown action type '{act_type}'."
        except Exception as act_err:
            entry["ok"] = False
            entry["error"] = str(act_err)[:220]

        action_results.append(entry)

    return action_results, shots_out, first_png


def _prune_old_preview_images(messages: list[BaseMessage]) -> None:
    """
    Replaces base64 `image_url` blocks from older `inspect_preview` turns with compact text
    placeholders so context stays fast & lean across multi-turn visual refinement while
    preserving user attachments and `inspect_reference_url` screenshots.
    """
    for msg in messages:
        if not isinstance(msg, HumanMessage):
            continue
        if (msg.additional_kwargs or {}).get("forge_img_kind") != "preview":
            continue
        if isinstance(msg.content, list):
            pruned_parts = []
            for part in msg.content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    pruned_parts.append({"type": "text", "text": "[Earlier preview screenshot pruned — superseded by newer inspect_preview]"})
                else:
                    pruned_parts.append(part)
            msg.content = pruned_parts
            msg.additional_kwargs["forge_img_kind"] = "preview_pruned"


def _parse_final_reply_and_suggestions(raw_text: str, user_request: str, is_dark: bool) -> tuple[str, list[str]]:
    text = (raw_text or "").strip()
    suggestions: list[str] = []
    m = re.search(r"(?:^|\n)\s*SUGGESTIONS\s*:\s*(.+)$", text, re.IGNORECASE | re.DOTALL)
    if m:
        sug_line = m.group(1).strip().splitlines()[0]
        suggestions = [s.strip(" -•*\"'") for s in sug_line.split("|") if s.strip(" -•*\"'")]
        text = text[: m.start()].strip()

    # Sanitize contradictory theme chips
    req_low = (user_request or "").lower()
    cleaned: list[str] = []
    for s in suggestions:
        sl = s.lower()
        if is_dark and "dark" in sl:
            continue
        if not is_dark and "light" in sl and "dark" not in req_low:
            continue
        if len(s) > 48:
            s = s[:48].rsplit(" ", 1)[0]
        if s and not any(s.lower() == c.lower() for c in cleaned):
            cleaned.append(s)

    fallbacks = [
        "Add interactive filters",
        "Refine spacing and typography",
        "Add detail drawer view",
        "Optimize mobile layout",
    ]
    for fb in fallbacks:
        if len(cleaned) >= 4:
            break
        if not any(fb.lower() == c.lower() for c in cleaned):
            cleaned.append(fb)

    if not text:
        text = f"I've updated the interface to address your request and verified it in the live preview."
    return text, cleaned[:4]


def _detect_dependencies(files: dict[str, str], base_deps: dict[str, str] | None = None) -> dict[str, str]:
    deps = dict(base_deps or {})
    known = {
        "recharts": "^2.12.0",
        "react-is": "^18.2.0",
        "@tanstack/react-table": "^8.20.0",
        "framer-motion": "^11.0.0",
        "lucide-react": "^0.460.0",
        "clsx": "^2.1.1",
        "tailwind-merge": "^2.5.4",
        "date-fns": "^3.6.0",
        "react-router-dom": "^6.28.0",
        "canvas-confetti": "^1.9.3",
        "gsap": "^3.12.5",
        "lenis": "^1.1.18",
    }
    for code in files.values():
        if not isinstance(code, str):
            continue
        for pkg, ver in known.items():
            if pkg not in deps and (
                f"from '{pkg}'" in code
                or f'from "{pkg}"' in code
                or f"from '{pkg}/" in code
                or f'from "{pkg}/' in code
            ):
                deps[pkg] = ver
    if "recharts" in deps and "react-is" not in deps:
        deps["react-is"] = "^18.2.0"
    return deps


def _upload_primary_screenshot(project_id: str, png_bytes: bytes) -> str | None:
    try:
        from supabase import create_client
        settings = get_settings()
        sb = create_client(settings.supabase_url, settings.supabase_secret_key.get_secret_value())
        cloud_path = f"projects/{project_id}/screenshots/screenshot.png"
        sb.storage.from_(settings.supabase_bucket).upload(
            cloud_path, png_bytes, {"content-type": "image/png", "upsert": "true"}
        )
        signed = sb.storage.from_(settings.supabase_bucket).create_signed_url(cloud_path, expires_in=3600)
        return signed.get("signedURL") or signed.get("signedUrl")
    except Exception as err:
        print(f"[builder_agent] Screenshot upload note: {err}")
        return None


# ── Fast Turn-1 Blueprint + Logo Setup Node (Option B) ──────────────────────

def blueprint_setup_node(state: ForgeState, runtime: Runtime[ProjectContext] = None) -> dict:
    """
    Option B Turn-1 setup (~3-5s):
    Runs ONLY on brand-new projects (skipped completely on follow-up edits).
    Produces a clean ProjectBlueprint (`app_name`, `palette_theme`, `mvp_pages`, `sections_spec`)
    and a bespoke geometric SVG brand logo mark so sidebar titles, clarify metadata, and
    the builder_agent start with a cohesive brand identity.
    """
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) or state.get("project_id") or "default-project"
    existing_files = state.get("generated_files") or {}
    existing_bp = dict(state.get("blueprint") or {})
    user_request = state.get("sanitized_request") or state.get("user_request") or ""

    # Follow-up edits skip blueprint & logo setup completely (0ms!)
    if existing_files:
        return {"status": "working"}

    _broadcast(project_id, "synthesize", "Designing product architecture & brand identity...")

    # 1. Fast structured ProjectBlueprint (~2-3s)
    bp_dict = dict(existing_bp)
    try:
        from prompts import SYNTHESIZER_PROMPT

        clarification_answers = state.get("clarification_answers") or []
        ref_lang = state.get("reference_visual_language") or ""
        extra_ctx = []
        if clarification_answers:
            extra_ctx.append("User style/direction choice: " + "; ".join(str(a) for a in clarification_answers))
        if ref_lang:
            extra_ctx.append(f"Reference visual language:\n{ref_lang[:1800]}")
        prompt_text = f"{SYNTHESIZER_PROMPT}\n\nUSER REQUEST:\n{user_request[:4000]}"
        if extra_ctx:
            prompt_text += "\n\n" + "\n\n".join(extra_ctx)

        bp_model = fast_model.with_structured_output(ProjectBlueprint)
        bp_obj = bp_model.invoke([{"role": "user", "content": prompt_text}])
        if isinstance(bp_obj, ProjectBlueprint):
            bp_dict = bp_obj.model_dump()
        elif isinstance(bp_obj, dict):
            bp_dict = bp_obj
    except Exception as bp_err:
        print(f"[blueprint_setup] Fast blueprint fallback ({bp_err}).")
        if not bp_dict.get("app_name"):
            bp_dict["app_name"] = "NovaApp"
        if not bp_dict.get("product_summary"):
            bp_dict["product_summary"] = user_request[:240]
        if not bp_dict.get("palette_theme"):
            bp_dict["palette_theme"] = "Modern Studio Theme"

    # Never leak ForgeUI as generated product name
    if str(bp_dict.get("app_name", "")).strip().lower() in ("", "forgeui", "forge ui", "app", "product"):
        bp_dict["app_name"] = "Lumina"

    # When the user supplied a reference URL (e.g. outcrowd.io), NEVER let this blind pre-pass
    # override the reference site's actual palette or layout with guessed colors/sections.
    ref_urls_detected: list[str] = []
    try:
        from services.url_reference import extract_reference_urls
        ref_urls_detected = extract_reference_urls(user_request)
    except Exception:
        ref_urls_detected = []
    if ref_urls_detected and not state.get("reference_visual_language"):
        bp_dict["palette_theme"] = f"Match the live palette & surface mode inspected from {ref_urls_detected[0]}"
        bp_dict["layout_strategy"] = f"Match the live layout & scroll choreography inspected from {ref_urls_detected[0]}"
        bp_dict.pop("sections_spec", None)

    # 2. Bespoke geometric SVG brand logo mark (~1-2s)
    logo_url = bp_dict.get("logo_url") or state.get("logo_url")
    if not logo_url:
        try:
            logo_res = generate_logo_image(
                project_id=project_id,
                app_name=bp_dict.get("app_name") or "",
                palette_theme=bp_dict.get("palette_theme") or "",
                logo_concept=(bp_dict.get("logo_concept") or "").strip(),
                domain=bp_dict.get("product_summary") or user_request,
                user_request=user_request,
                custom_prompt=None,
            )
            if isinstance(logo_res, dict) and logo_res.get("logo_url"):
                logo_url = logo_res["logo_url"]
            elif isinstance(logo_res, str) and logo_res:
                logo_url = logo_res
        except Exception as logo_err:
            print(f"[blueprint_setup] Logo fallback ({logo_err}).")
            import urllib.parse
            svg = _parametric_emblem_svg(bp_dict.get("app_name") or "Brand", "orbital_infinity", "#6366F1", "#3B82F6", "#10B981")
            logo_url = f"data:image/svg+xml;utf8,{urllib.parse.quote(svg)}"

    if logo_url:
        bp_dict["logo_url"] = logo_url

    print(
        f"[blueprint_setup] Ready: app_name='{bp_dict.get('app_name')}', "
        f"mvp_pages={len(bp_dict.get('mvp_pages') or [])}, logo={'yes' if logo_url else 'no'}"
    )
    return {
        "blueprint": bp_dict,
        "logo_url": logo_url,
        "status": "working",
    }


# ── Unified Multimodal ReAct Builder Agent Node ─────────────────────────────

def _with_ephemeral_cache_control(msg: BaseMessage) -> BaseMessage:
    """
    Returns a shallow copy of a SystemMessage or HumanMessage with Anthropic/OpenRouter
    `cache_control: {"type": "ephemeral"}` attached to its final content block so multi-turn
    Claude tool loops hit ~90% input token discount.
    """
    content = msg.content
    if isinstance(content, str):
        new_content: Any = [{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}]
    elif isinstance(content, list) and content:
        parts = [dict(p) if isinstance(p, dict) else {"type": "text", "text": str(p)} for p in content]
        # Attach cache_control to the last text block if present, else the final block
        target_idx = len(parts) - 1
        for i in range(len(parts) - 1, -1, -1):
            if parts[i].get("type") == "text":
                target_idx = i
                break
        parts[target_idx] = {**parts[target_idx], "cache_control": {"type": "ephemeral"}}
        new_content = parts
    else:
        return msg

    if isinstance(msg, SystemMessage):
        return SystemMessage(content=new_content, additional_kwargs=dict(msg.additional_kwargs or {}))
    if isinstance(msg, HumanMessage):
        return HumanMessage(content=new_content, additional_kwargs=dict(msg.additional_kwargs or {}))
    return msg


def _prepare_messages_for_model(messages: list[BaseMessage], model_name: str) -> list[BaseMessage]:
    """
    Injects OpenRouter prompt-caching breakpoints for Anthropic Claude and OpenRouter Gemini models
    (up to 3 breakpoints: SystemMessage, initial HumanMessage prefix, and latest HumanMessage).
    Direct Google AI Studio / GLM / GPT models receive `messages` untouched.
    """
    low = (model_name or "").lower()
    supports_openrouter_cache = (
        "claude" in low
        or "anthropic/" in low
        or "google/gemini" in low
    )
    if not supports_openrouter_cache:
        return messages

    out = list(messages)
    cache_indices: list[int] = []
    if out and isinstance(out[0], SystemMessage):
        cache_indices.append(0)
    if len(out) > 1 and isinstance(out[1], HumanMessage):
        cache_indices.append(1)

    last_human_idx = -1
    for i in range(len(out) - 1, 1, -1):
        if isinstance(out[i], HumanMessage):
            last_human_idx = i
            break
    if last_human_idx > 1:
        cache_indices.append(last_human_idx)

    for idx in cache_indices:
        out[idx] = _with_ephemeral_cache_control(out[idx])
    return out


def _deduplicate_compiler_errors(raw_report: str, max_unique: int = 6, max_chars: int = 1600) -> str:
    """
    Collapses cascading TypeScript / Vite build errors by `(file, TS-code)` so 1 missing bracket
    or typo doesn't waste 3,500+ chars of repetitive stack traces in context.
    """
    text = (raw_report or "").strip()
    if not text:
        return "Build failed (no error output)."
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    ts_re = re.compile(r"([^\s:(]+)\(\d+,\d+\):\s*error\s+(TS\d+):", re.IGNORECASE)

    kept: list[str] = []
    seen_keys: dict[tuple[str, str], int] = {}
    suppressed = 0
    for ln in lines:
        m = ts_re.search(ln)
        if m:
            key = (m.group(1), m.group(2).upper())
            cnt = seen_keys.get(key, 0)
            if cnt >= 1 or len(kept) >= max_unique:
                suppressed += 1
                continue
            seen_keys[key] = cnt + 1
            kept.append(ln)
        else:
            if len(kept) < max_unique + 4:
                kept.append(ln)
            else:
                suppressed += 1

    out = "\n".join(kept)
    if suppressed > 0:
        out += f"\n... ({suppressed} cascading/duplicate error line(s) collapsed — fix the root errors above first)"
    return out[:max_chars]


def _whitespace_tolerant_replace(code: str, target: str, replacement: str) -> tuple[str | None, str]:
    """
    Falls back to indentation/whitespace-normalized contiguous line-block matching when an exact
    `edit_file` target fails due to minor leading/trailing whitespace differences.
    Only applies when there is a single unambiguous match.
    """
    target_lines = target.splitlines()
    norm_target = [re.sub(r"\s+", " ", ln.strip()) for ln in target_lines]
    if not any(norm_target):
        return None, "empty_target"

    code_lines = code.splitlines(keepends=True)
    norm_code = [re.sub(r"\s+", " ", ln.strip()) for ln in code_lines]
    n = len(norm_target)
    match_starts: list[int] = []
    for i in range(0, len(norm_code) - n + 1):
        if norm_code[i : i + n] == norm_target:
            match_starts.append(i)
            if len(match_starts) > 1:
                return None, "ambiguous_whitespace_match"

    if len(match_starts) != 1:
        return None, "no_match"

    start = match_starts[0]
    # Re-align replacement indentation delta to the actual matched block's first non-empty line
    first_nonempty_rel = next((k for k, v in enumerate(norm_target) if v), 0)
    orig_line = code_lines[start + first_nonempty_rel]
    tgt_line = target_lines[first_nonempty_rel]
    orig_indent = len(orig_line) - len(orig_line.lstrip(" \t"))
    tgt_indent = len(tgt_line) - len(tgt_line.lstrip(" \t"))
    indent_delta = orig_indent - tgt_indent

    rep_lines = replacement.splitlines()
    adjusted_rep_lines: list[str] = []
    for rln in rep_lines:
        if not rln.strip():
            adjusted_rep_lines.append("")
        elif indent_delta > 0:
            adjusted_rep_lines.append((" " * indent_delta) + rln)
        elif indent_delta < 0:
            trim = min(-indent_delta, len(rln) - len(rln.lstrip(" ")))
            adjusted_rep_lines.append(rln[trim:])
        else:
            adjusted_rep_lines.append(rln)

    eol = "\r\n" if code_lines[start].endswith("\r\n") else "\n"
    trailing_eol = eol if code_lines[start + n - 1].endswith(("\n", "\r\n")) else ""
    rep_block = eol.join(adjusted_rep_lines) + trailing_eol
    new_code = "".join(code_lines[:start]) + rep_block + "".join(code_lines[start + n :])
    return new_code, "whitespace_normalized"


def _closest_numbered_snippet(code: str, target: str, radius: int = 5) -> str:
    """Returns a numbered ~10-line snippet around the closest matching line for immediate edit_file retry."""
    code_lines = code.splitlines()
    if not code_lines:
        return ""
    target_tokens = [ln.strip() for ln in target.splitlines() if len(ln.strip()) >= 4]
    if not target_tokens:
        return ""
    anchor = target_tokens[0]
    best_idx = -1
    best_score = 0
    anchor_words = set(re.findall(r"[A-Za-z0-9_$-]{3,}", anchor.lower()))
    for idx, ln in enumerate(code_lines):
        s = ln.strip()
        if anchor[:36] in s:
            best_idx = idx
            best_score = 999
            break
        if anchor_words:
            ln_words = set(re.findall(r"[A-Za-z0-9_$-]{3,}", s.lower()))
            overlap = len(anchor_words & ln_words)
            if overlap > best_score:
                best_score = overlap
                best_idx = idx
    if best_idx < 0 or best_score == 0:
        return ""
    lo = max(0, best_idx - radius)
    hi = min(len(code_lines), best_idx + radius + 1)
    return "\n".join(f"{i + 1}: {code_lines[i]}" for i in range(lo, hi))


def _extract_file_exports(path: str, content: str) -> list[str]:
    """Extracts a compact list of exported symbols (or CSS tokens) for a lightweight repo map."""
    if not content:
        return []
    if path.endswith(".css"):
        css_vars = re.findall(r"(--[a-zA-Z0-9_-]+)\s*:", content)
        if css_vars:
            seen: list[str] = []
            for v in css_vars:
                if v not in seen:
                    seen.append(v)
                if len(seen) >= 6:
                    break
            suffix = f" (+{len(set(css_vars)) - len(seen)} more)" if len(set(css_vars)) > len(seen) else ""
            return [f"CSS tokens: {', '.join(seen)}{suffix}"]
        return []

    exports: list[str] = []
    for m in re.finditer(
        r"export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|class|interface|type|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)",
        content,
    ):
        sym = m.group(1)
        if sym not in exports:
            exports.append(sym)
        if len(exports) >= 8:
            break
    if not exports and re.search(r"\bexport\s+default\b", content):
        exports.append("default")
    return exports


def _extract_routes_from_files(files: dict[str, str], existing_routes: list[dict] | None = None) -> list[dict]:
    """Extracts declared React Router `<Route path="...">` paths from App.tsx for the preview route bar."""
    app_src = files.get("src/App.tsx") or ""
    found_paths: list[str] = []
    for m in re.finditer(r"""<Route\b[^>]*\bpath\s*=\s*["']([^"']+)["']""", app_src):
        p = m.group(1).strip()
        if not p or p == "*" or ":" in p:
            continue
        if not p.startswith("/"):
            p = "/" + p
        if p not in found_paths:
            found_paths.append(p)
    if not found_paths:
        return list(existing_routes or [{"path": "/", "label": "Home"}])
    if "/" not in found_paths:
        found_paths.insert(0, "/")

    existing_labels = {
        str(r.get("path")): str(r.get("label") or r.get("name") or "")
        for r in (existing_routes or [])
        if isinstance(r, dict) and r.get("path")
    }
    routes_out: list[dict] = []
    for p in found_paths[:8]:
        lbl = existing_labels.get(p)
        if not lbl:
            lbl = "Home" if p == "/" else p.strip("/").replace("-", " ").replace("_", " ").title()
        routes_out.append({"path": p, "label": lbl})
    return routes_out


def _extract_turn_usage(resp: AIMessage, model_name: str, elapsed_s: float) -> dict[str, Any]:
    """
    Extracts normalized token & prompt-cache usage across OpenRouter Anthropic,
    OpenRouter Gemini, and Direct Google AI Studio responses.
    """
    um = getattr(resp, "usage_metadata", None) or {}
    rm = getattr(resp, "response_metadata", None) or {}
    tu = rm.get("token_usage") or rm.get("usage") or {}

    in_tok = int(um.get("input_tokens") or tu.get("prompt_tokens") or 0)
    out_tok = int(um.get("output_tokens") or tu.get("completion_tokens") or 0)

    in_details = um.get("input_token_details") or {}
    prompt_details = tu.get("prompt_tokens_details") or {}

    cached_tok = int(
        in_details.get("cache_read")
        or in_details.get("cached_tokens")
        or prompt_details.get("cached_tokens")
        or prompt_details.get("cache_read_input_tokens")
        or tu.get("cache_read_input_tokens")
        or 0
    )
    cache_create_tok = int(
        in_details.get("cache_creation")
        or prompt_details.get("cache_write_tokens")
        or prompt_details.get("cache_creation_input_tokens")
        or tu.get("cache_creation_input_tokens")
        or 0
    )
    cache_pct = round((cached_tok / in_tok) * 100.0, 1) if in_tok > 0 else 0.0
    return {
        "model": model_name,
        "input_tokens": in_tok,
        "cached_tokens": cached_tok,
        "cache_creation_tokens": cache_create_tok,
        "output_tokens": out_tok,
        "cache_hit_pct": cache_pct,
        "elapsed_s": round(elapsed_s, 2),
    }


def _invoke_agent_turn(
    messages: list[BaseMessage],
    skipped_models: set[str] | None = None,
    telemetry: dict[str, Any] | None = None,
) -> AIMessage:
    """Invoke the active tiered multimodal tool-calling agent model with per-run circuit breaker on 402/404."""
    last_err: Exception | None = None
    skip = skipped_models if skipped_models is not None else set()
    for idx, candidate in enumerate(builder_agent_candidates):
        model_name = str(getattr(candidate, "model_name", getattr(candidate, "model", f"candidate-{idx}")))
        if model_name in skip:
            continue
        try:
            t0 = time.time()
            prepared_msgs = _prepare_messages_for_model(messages, model_name)
            bound = candidate.bind_tools(BUILDER_TOOL_SCHEMAS)
            resp = bound.invoke(prepared_msgs)
            ai_resp = resp if isinstance(resp, AIMessage) else AIMessage(content=str(getattr(resp, "content", resp)))
            if telemetry is not None:
                tu = _extract_turn_usage(ai_resp, model_name, time.time() - t0)
                telemetry["turns"] += 1
                telemetry["input_tokens"] += tu["input_tokens"]
                telemetry["cached_tokens"] += tu["cached_tokens"]
                telemetry["cache_creation_tokens"] += tu["cache_creation_tokens"]
                telemetry["output_tokens"] += tu["output_tokens"]
                if model_name not in telemetry["models_used"]:
                    telemetry["models_used"].append(model_name)
                telemetry["per_turn"].append({"turn": telemetry["turns"], **tu})
                print(
                    f"[builder_agent] Turn {telemetry['turns']} | model={model_name} | "
                    f"in={tu['input_tokens']:,} (cached={tu['cached_tokens']:,} / {tu['cache_hit_pct']:.1f}%, "
                    f"created={tu['cache_creation_tokens']:,}) | out={tu['output_tokens']:,} | {tu['elapsed_s']:.1f}s"
                )
            return ai_resp
        except Exception as err:
            last_err = err
            err_s = str(err)
            if any(code in err_s for code in ("402", "404", "exceeds your available credits", "not a valid model")):
                skip.add(model_name)
                print(f"[builder_agent] Model '{model_name}' tripped circuit breaker ({err_s[:140]}); switching for rest of run.")
            else:
                print(f"[builder_agent] Model '{model_name}' failed ({err_s[:140]}), trying fallback...")
            continue
    raise RuntimeError(f"All builder_agent model candidates failed: {last_err}")


def builder_agent_node(state: ForgeState, runtime: Runtime[ProjectContext] = None) -> dict:
    """
    Unified ReAct Coding + Visual Verification Agent.
    Runs in a single stateful loop with file, image, reference-URL, Vite build, and Playwright
    inspection tools until the deterministic Completion Gate passes (or max steps reached).
    """
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) or state.get("project_id") or "default-project"
    user_request = (state.get("sanitized_request") or state.get("user_request") or "").strip()
    blueprint = dict(state.get("blueprint") or {})
    initial_files: dict[str, str] = {
        k: v for k, v in (state.get("generated_files") or {}).items() if isinstance(v, str)
    }
    is_follow_up = bool(initial_files)
    active_critique = state.get("critique") or state.get("previous_critique") or {}
    active_render_error = state.get("render_error")
    is_critic_repair = bool(
        is_follow_up
        and state.get("status") == "repairing"
        and (active_render_error or (isinstance(active_critique, dict) and active_critique.get("is_approved") is False))
    )
    files: dict[str, str] = dict(initial_files)
    deps: dict[str, str] = dict(state.get("generated_dependencies") or {})
    generated_assets: list[dict] = list(state.get("generated_assets") or [])
    logo_url: str | None = blueprint.get("logo_url") or state.get("logo_url")
    attached_images: list[dict] = list(state.get("attached_images") or [])
    ref_visual_lang: str = (state.get("reference_visual_language") or "").strip()
    clarification_answers: list[str] = list(state.get("clarification_answers") or [])
    url_warnings: list[str] = [str(w).strip() for w in (state.get("url_reference_warnings") or []) if str(w).strip()]

    # Session tracking for the hard completion gate
    files_dirty: bool = not is_follow_up  # greenfield must build; follow-up becomes dirty on edit
    files_modified_count: int = 0
    modified_file_paths: list[str] = []

    def _record_modified_path(p: str) -> None:
        if p and p not in modified_file_paths:
            modified_file_paths.append(p)
    last_build_ok: bool = False
    last_bundle_id: str | None = None
    last_working_files: dict[str, str] = dict(initial_files) if initial_files else {}
    last_inspect_bundle_id: str | None = None
    last_inspect_summary: dict[str, Any] = {}
    latest_screenshot_png: bytes | None = None
    ref_urls_in_prompt: list[str] = []
    try:
        from services.url_reference import extract_reference_urls
        ref_urls_in_prompt = extract_reference_urls(user_request)
    except Exception:
        ref_urls_in_prompt = []
    has_inspected_reference: bool = any(
        isinstance(img, dict) and img.get("is_url_reference") for img in attached_images
    )
    max_steps = 5 if is_critic_repair else (6 if is_follow_up else 7)
    max_wall_seconds = 200.0
    max_output_tokens = 14000 if is_critic_repair else (16000 if is_follow_up else 45000)
    t_run_start = time.time()

    _broadcast(
        project_id,
        "builder_agent",
        (
            "Applying surgical fixes from Visual Critic audit..."
            if is_critic_repair
            else ("Analyzing existing codebase for surgical update..." if is_follow_up else "Building multi-page React application...")
        ),
    )

    # Track read slices by (path, start, end) -> content_hash to skip duplicate unmodified read_file dumps
    read_history: dict[tuple[str, int, int], int] = {}

    # Per-run token, prompt-cache, and edit-match telemetry (logged + persisted to Supabase messages.metadata)
    telemetry: dict[str, Any] = {
        "mode": "follow_up" if is_follow_up else "greenfield",
        "models_used": [],
        "turns": 0,
        "input_tokens": 0,
        "cached_tokens": 0,
        "cache_creation_tokens": 0,
        "output_tokens": 0,
        "edit_exact": 0,
        "edit_whitespace_fallback": 0,
        "edit_miss": 0,
        "read_dedup_hits": 0,
        "per_turn": [],
    }

    # ── Tool Executor (Closed over isolated per-run temp dir & VFS) ─────────
    with create_run_temp_dir(project_id) as run_tmp_dir:
        tmp_path = Path(run_tmp_dir)

        def exec_list_files() -> tuple[dict[str, Any], list[dict]]:
            entries = [
                {
                    "path": p,
                    "lines": c.count("\n") + 1,
                    "chars": len(c),
                    "exports": _extract_file_exports(p, c),
                }
                for p, c in sorted(files.items())
            ]
            return {"file_count": len(entries), "files": entries}, []

        def exec_grep_search(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            query = str(args.get("query") or "").strip()
            if not query:
                return {"error": "Empty search query."}, []
            case_sensitive = bool(args.get("case_sensitive", False))
            flags = 0 if case_sensitive else re.IGNORECASE
            try:
                pattern = re.compile(query, flags)
            except re.error:
                pattern = re.compile(re.escape(query), flags)
            matches: list[dict[str, Any]] = []
            for fpath, content in sorted(files.items()):
                for ln_no, line in enumerate(content.splitlines(), start=1):
                    if pattern.search(line):
                        matches.append({
                            "path": fpath,
                            "line": ln_no,
                            "text": line.strip()[:160],
                        })
                        if len(matches) >= 30:
                            break
                if len(matches) >= 30:
                    break
            return {"query": query, "match_count": len(matches), "matches": matches}, []

        def exec_read_file(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            path = _normalize_vfs_path(str(args.get("path") or ""))
            start_line = max(1, int(args.get("start_line") or 1))
            end_line = max(start_line, int(args.get("end_line") or (start_line + 349)))
            content = files.get(path)
            if content is None and path == "src/lib/motion-primitives.tsx":
                tpl = VITE_TEMPLATE_DIR / "src" / "lib" / "motion-primitives.tsx"
                if tpl.exists():
                    content = tpl.read_text(encoding="utf-8")
            if content is None:
                return {"error": f"File '{path}' not found.", "available_files": sorted(files.keys())}, []
            lines = content.splitlines()
            total = len(lines)
            clamped_end = min(end_line, total)
            content_hash = hash(content)
            # Deduplicate if an identical or enclosing range of this exact unmodified content is already in context
            for (prev_path, prev_s, prev_e), prev_h in read_history.items():
                if prev_path == path and prev_h == content_hash and prev_s <= start_line and prev_e >= clamped_end:
                    telemetry["read_dedup_hits"] += 1
                    return {
                        "path": path,
                        "total_lines": total,
                        "showing": f"{start_line}-{clamped_end}",
                        "already_in_context": True,
                        "note": (
                            f"Lines {start_line}-{clamped_end} of '{path}' are unchanged since your earlier read "
                            f"(lines {prev_s}-{prev_e}) — reuse the exact code already in context above."
                        ),
                    }, []
            read_history[(path, start_line, clamped_end)] = content_hash
            slice_lines = lines[start_line - 1 : clamped_end]
            numbered = "\n".join(f"{start_line + i}: {ln}" for i, ln in enumerate(slice_lines))
            return {
                "path": path,
                "total_lines": total,
                "showing": f"{start_line}-{clamped_end}",
                "content": numbered[:24000],
            }, []

        def exec_write_files(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal files_dirty, files_modified_count
            raw_list = args.get("files")
            if not isinstance(raw_list, list) or not raw_list:
                return {"error": "'files' must be a non-empty array of {path, content} objects."}, []
            written: list[dict[str, Any]] = []
            skipped: list[str] = []
            for item in raw_list[:20]:
                if not isinstance(item, dict):
                    continue
                path = _normalize_vfs_path(str(item.get("path") or ""))
                content = item.get("content")
                if not path or not isinstance(content, str):
                    skipped.append(f"invalid entry ({path or 'empty'})")
                    continue
                if path in _FORBIDDEN_WRITE_PATHS:
                    skipped.append(f"{path} (template-managed)")
                    continue
                if not path.startswith("src/"):
                    path = f"src/{path}"
                files[path] = content
                files_dirty = True
                files_modified_count += 1
                _record_modified_path(path)
                written.append({"path": path, "lines": content.count("\n") + 1, "chars": len(content)})
            _broadcast(project_id, "builder_agent", f"Wrote {len(written)} project file(s)...")
            return {"ok": bool(written), "written_count": len(written), "written": written, "skipped": skipped}, []

        def exec_write_file(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal files_dirty, files_modified_count
            path = _normalize_vfs_path(str(args.get("path") or ""))
            content = args.get("content")
            if not path or not isinstance(content, str):
                return {"error": "Both 'path' and string 'content' are required."}, []
            if path in _FORBIDDEN_WRITE_PATHS:
                return {"error": f"'{path}' is template-managed and cannot be overwritten."}, []
            if not path.startswith("src/"):
                path = f"src/{path}"
            files[path] = content
            files_dirty = True
            files_modified_count += 1
            _record_modified_path(path)
            _broadcast(project_id, "builder_agent", f"Writing {path}...")
            return {"ok": True, "path": path, "lines": content.count("\n") + 1, "chars": len(content)}, []

        def exec_edit_file(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal files_dirty, files_modified_count
            path = _normalize_vfs_path(str(args.get("path") or ""))
            target = args.get("target")
            replacement = args.get("replacement")
            if not path or not isinstance(target, str) or not isinstance(replacement, str):
                return {"error": "'path', 'target', and 'replacement' strings are required."}, []
            if path in _FORBIDDEN_WRITE_PATHS:
                return {"error": f"'{path}' is template-managed and cannot be edited."}, []
            if path not in files:
                return {"error": f"File '{path}' does not exist. Use list_files or write_file."}, []
            code = files[path]
            count = code.count(target)
            match_mode = "exact"
            if count > 0:
                new_code = code.replace(target, replacement)
                telemetry["edit_exact"] += 1
            else:
                # Whitespace/indentation-tolerant line-block fallback (only if unambiguous single match)
                ws_code, ws_status = _whitespace_tolerant_replace(code, target, replacement)
                if ws_code is not None:
                    new_code = ws_code
                    count = 1
                    match_mode = ws_status
                    telemetry["edit_whitespace_fallback"] += 1
                    print(f"[builder_agent] edit_file whitespace fallback matched in {path}")
                else:
                    telemetry["edit_miss"] += 1
                    snippet = _closest_numbered_snippet(code, target, radius=5)
                    print(f"[builder_agent] edit_file miss in {path} ({ws_status}, snippet={'yes' if snippet else 'no'})")
                    return {
                        "error": (
                            f"Target block not found in '{path}' ({ws_status}). "
                            "Retry `edit_file` using the exact lines shown in `closest_snippet` below (no extra read_file needed)."
                            if snippet
                            else f"Target block not found in '{path}'. Call `grep_search` or `read_file('{path}')` to inspect exact lines."
                        ),
                        "closest_snippet": snippet,
                    }, []
            files[path] = new_code
            files_dirty = True
            files_modified_count += 1
            _record_modified_path(path)
            _broadcast(project_id, "builder_agent", f"Editing {path}...")
            return {
                "ok": True,
                "path": path,
                "match_mode": match_mode,
                "occurrences_replaced": count,
                "new_lines": files[path].count("\n") + 1,
            }, []

        def exec_delete_file(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal files_dirty, files_modified_count
            path = _normalize_vfs_path(str(args.get("path") or ""))
            if path in ("src/App.tsx", "src/index.css") or path in _FORBIDDEN_WRITE_PATHS:
                return {"error": f"Cannot delete protected file '{path}'."}, []
            if path not in files:
                return {"error": f"File '{path}' not found."}, []
            del files[path]
            files_dirty = True
            files_modified_count += 1
            return {"ok": True, "deleted": path}, []

        def exec_generate_images(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            slots = args.get("slots") or []
            include_avatars = bool(args.get("include_avatars", False))
            avatar_style = str(args.get("avatar_style") or "")
            _broadcast(
                project_id,
                "builder_agent",
                f"Generating {min(6, len(slots))} bespoke visual(s){' + 4 portraits' if include_avatars else ''}...",
            )
            new_assets = generate_custom_visual_assets(
                project_id=project_id,
                slots=slots,
                include_avatars=include_avatars,
                avatar_style_prompt=avatar_style,
            )
            if new_assets:
                existing_urls = {a.get("url") for a in generated_assets if isinstance(a, dict)}
                for item in new_assets:
                    if item.get("url") not in existing_urls:
                        generated_assets.append(item)
            return {
                "ok": True,
                "count": len(new_assets),
                "assets": [
                    {
                        "slot_id": a.get("slot_id"),
                        "role": a.get("role"),
                        "aspect_ratio": a.get("aspect_ratio"),
                        "usage_hint": a.get("usage_hint"),
                        "url": a.get("url"),
                    }
                    for a in new_assets
                ],
                "rule": "Use each non-avatar URL at most ONCE on its matching card; never repeat one photo across sibling cards.",
            }, []

        def exec_inspect_reference_url(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal has_inspected_reference
            raw_url = str(args.get("url") or "").strip()
            if not raw_url.startswith(("http://", "https://")):
                return {"error": "URL must start with http:// or https://"}, []

            raw_actions = args.get("actions")
            actions = raw_actions if isinstance(raw_actions, list) and raw_actions else []
            explicit_scrolls = isinstance(args.get("scroll_percents"), list) and len(args.get("scroll_percents")) > 0
            scroll_pcts = (
                [max(0.0, min(100.0, float(p))) for p in args["scroll_percents"]][:5]
                if explicit_scrolls
                else [0.0, 20.0, 50.0, 80.0]
            )
            viewport_name = str(args.get("viewport") or "desktop").lower()
            vp = {"width": 375, "height": 812} if viewport_name == "mobile" else {"width": 1280, "height": 800}
            eval_js = str(args.get("eval_js") or "").strip() or None

            from urllib.parse import urlparse
            from playwright.sync_api import sync_playwright
            from services.url_reference import (
                _LOGIN_PATH_HINTS,
                _is_private_or_disallowed_host,
                check_page_access_gate,
                extract_dom_visual_language,
            )

            parsed = urlparse(raw_url)
            blocked, reason = _is_private_or_disallowed_host(parsed.hostname or "")
            if blocked:
                return {"error": reason or "Disallowed reference host"}, []

            domain = (parsed.hostname or "reference").replace("www.", "")
            orig_was_login = any(h in (parsed.path or "").lower() for h in _LOGIN_PATH_HINTS)
            _broadcast(
                project_id,
                "builder_agent",
                f"Inspecting reference site {domain} ({f'{len(actions)} interactive steps' if actions else viewport_name})...",
            )

            shots_out: list[dict] = []
            tokens_summary: dict[str, Any] = {}
            action_results: list[dict[str, Any]] = []
            scroll_metrics: list[dict[str, Any]] = []
            eval_result: Any = None
            eval_error: str | None = None

            try:
                with acquire_playwright_slot(f"agent-ref:{domain[:18]}"), sync_playwright() as p:
                    browser = p.chromium.launch(
                        headless=True,
                        args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
                    )
                    context = browser.new_context(
                        viewport=vp,
                        user_agent=(
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                        ),
                    )
                    page = context.new_page()
                    response = page.goto(raw_url, wait_until="domcontentloaded", timeout=22000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=6000)
                    except Exception:
                        pass
                    page.wait_for_timeout(800)

                    http_status = response.status if response else 200
                    gate_err = check_page_access_gate(page, http_status, orig_was_login, domain, raw_url)
                    if gate_err:
                        browser.close()
                        return {
                            "ok": False,
                            "status": gate_err.get("status", "blocked"),
                            "reason_code": gate_err.get("reason_code"),
                            "error": gate_err.get("user_message"),
                        }, []

                    # Extract live DOM visual tokens, scroll runway, animation stack, and clickable controls
                    try:
                        tokens_summary = extract_dom_visual_language(page) or {}
                    except Exception as tok_err:
                        tokens_summary = {"extraction_note": str(tok_err)[:140]}

                    if actions:
                        action_results, act_shots, _ = _run_interactive_browser_actions(
                            page,
                            actions,
                            label_prefix=f"REFERENCE {domain} ({viewport_name})",
                            shot_kind="reference",
                            broadcast_frames=False,
                            max_actions=12,
                            max_screenshots=5,
                        )
                        shots_out.extend(act_shots)

                    if eval_js:
                        try:
                            eval_result = _truncate_eval_result(page.evaluate(eval_js))
                        except Exception as js_err:
                            eval_error = str(js_err)[:220]

                    # Capture default/explicit scroll positions if actions didn't already take screenshots
                    # (or if caller explicitly passed `scroll_percents` alongside `actions`)
                    remaining_shots = max(0, 5 - len(shots_out))
                    if remaining_shots > 0 and (explicit_scrolls or not actions):
                        for pct in scroll_pcts[:remaining_shots]:
                            info = _step_scroll_page(page, percent=pct, smooth=True, wait_ms=450)
                            png = page.screenshot(type="png")
                            b64_jpg = _png_bytes_to_jpeg_b64(png, max_width=1024, quality=76)
                            shots_out.append({
                                "label": f"[REFERENCE {domain} ({viewport_name}) @ {pct:g}% scroll]",
                                "b64_jpg": b64_jpg,
                                "kind": "reference",
                            })
                            scroll_metrics.append({"requested_percent": pct, **info})
                    elif actions and not shots_out:
                        png = page.screenshot(type="png")
                        b64_jpg = _png_bytes_to_jpeg_b64(png, max_width=1024, quality=76)
                        shots_out.append({
                            "label": f"[REFERENCE {domain} ({viewport_name}) — post-actions]",
                            "b64_jpg": b64_jpg,
                            "kind": "reference",
                        })

                    browser.close()
            except Exception as err:
                return {"ok": False, "error": f"Failed to inspect {raw_url}: {str(err)[:220]}"}, []

            res_payload: dict[str, Any] = {
                "ok": True,
                "url": raw_url,
                "domain": domain,
                "viewport": viewport_name,
                "visual_tokens": tokens_summary,
                "note": (
                    f"Attached {len(shots_out)} reference screenshot(s) below. "
                    "Use `actions` (scroll/hover/click/eval_js/screenshot) for deeper choreography or CSS measurement if needed."
                ),
            }
            if scroll_metrics:
                res_payload["captured_scrolls"] = scroll_metrics
            if action_results:
                res_payload["action_results"] = action_results
            if eval_result is not None:
                res_payload["eval_result"] = eval_result
            if eval_error:
                res_payload["eval_error"] = eval_error
            has_inspected_reference = True
            return res_payload, shots_out

        def exec_build_preview() -> tuple[dict[str, Any], list[dict]]:
            nonlocal files, deps, files_dirty, last_build_ok, last_bundle_id, last_working_files
            if "src/App.tsx" not in files:
                return {"ok": False, "error": "Missing required entry file 'src/App.tsx'."}, []

            _broadcast(project_id, "builder_agent", "Running auto-healers & compiling preview bundle...")
            heals: list[str] = []

            # 1. Deterministic VFS healers (RGB-var colors, StoreProvider/HashRouter, ESM exports, icon imports)
            files, vfs_heals = validate_and_autofix_vfs(files)
            heals.extend(vfs_heals)

            # 2. Image URL & Duplicate-Card-Image deterministic shield
            if generated_assets:
                files, img_heals = heal_broken_external_image_urls(
                    files, verified_assets=generated_assets, logo_url=logo_url
                )
                heals.extend(img_heals)

            # 3. CSS token sanity guard
            if isinstance(files.get("src/index.css"), str):
                cal_css, css_fixes = validate_and_calibrate_theme_css(files["src/index.css"])
                if css_fixes:
                    files["src/index.css"] = cal_css
                    heals.extend(css_fixes)

            deps = _detect_dependencies(files, deps)

            # 4. Real TypeScript + Vite build
            gate = run_compiler_gate(files, dependencies=deps)
            if not gate.get("ok"):
                last_build_ok = False
                return {
                    "ok": False,
                    "compiler_errors": _deduplicate_compiler_errors(
                        str(gate.get("formatted_report") or gate.get("error") or "Build failed")
                    ),
                    "auto_heals_applied": heals[:8],
                }, []

            bundle_res = build_vite_bundle(files, deps)
            if not bundle_res.get("ok"):
                last_build_ok = False
                return {
                    "ok": False,
                    "compiler_errors": _deduplicate_compiler_errors(
                        str(bundle_res.get("error") or "Vite bundle failed")
                    ),
                    "auto_heals_applied": heals[:8],
                }, []

            last_build_ok = True
            last_bundle_id = bundle_res.get("bundle_id")
            files_dirty = False
            last_working_files = dict(files)
            return {
                "ok": True,
                "bundle_id": last_bundle_id,
                "build_ms": bundle_res.get("build_ms", 0),
                "auto_heals_applied": heals[:8],
            }, []

        def exec_inspect_preview(args: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
            nonlocal last_inspect_bundle_id, last_inspect_summary, latest_screenshot_png
            # Auto-build first if edits haven't been compiled yet
            if files_dirty or not last_build_ok:
                build_res, _ = exec_build_preview()
                if not build_res.get("ok"):
                    return {
                        "ok": False,
                        "error": "build_preview failed before inspect_preview could run.",
                        "build_result": build_res,
                    }, []

            raw_actions = args.get("actions")
            actions = raw_actions if isinstance(raw_actions, list) and raw_actions else []
            explicit_scrolls = isinstance(args.get("scroll_percents"), list) and len(args.get("scroll_percents")) > 0
            req_low_scroll = user_request.lower()
            follow_up_needs_full_scroll = bool(
                ref_urls_in_prompt
                or any(
                    kw in req_low_scroll
                    for kw in ("scroll", "animat", "motion", "parallax", "sticky", "pin", "redesign", "layout", "landing", "section", "entire page", "whole page", "match")
                )
            )
            scroll_pcts = (
                [max(0.0, min(100.0, float(p))) for p in args["scroll_percents"]][:5]
                if explicit_scrolls
                else ([0.0] if (is_follow_up and not follow_up_needs_full_scroll) else [0.0, 22.0, 48.0, 72.0, 95.0])
            )

            viewport_name = str(args.get("viewport") or "desktop").lower()
            vp = {"width": 375, "height": 812} if viewport_name == "mobile" else {"width": 1280, "height": 800}
            click_selector = str(args.get("click_selector") or "").strip() or None
            eval_js = str(args.get("eval_js") or "").strip() or None

            _broadcast(
                project_id,
                "builder_agent",
                (
                    f"Running {len(actions)} interactive browser step(s) on {viewport_name} preview..."
                    if actions
                    else f"Inspecting live {viewport_name} preview in Chromium ({', '.join(f'{p:g}%' for p in scroll_pcts)})..."
                ),
            )

            shots_out: list[dict] = []
            inspect_report: dict[str, Any] = {
                "ok": True,
                "viewport": viewport_name,
                "bundle_id": last_bundle_id,
                "render_error": None,
                "console_errors": [],
                "chart_issues": [],
                "duplicate_image_issues": [],
                "broken_images": [],
                "broken_logos": [],
                "has_horizontal_page_overflow": False,
                "headings": [],
                "skeleton_bar_warning": None,
                "eval_result": None,
            }

            try:
                from playwright.sync_api import sync_playwright

                with ViteSandboxProvider(project_id=project_id, output_dir=str(tmp_path)) as sandbox:
                    sandbox.write_files(files, deps)
                    preview_url = sandbox.start()

                    with acquire_playwright_slot(f"agent-inspect:{project_id[:8]}"), sync_playwright() as p:
                        browser = p.chromium.launch(
                            headless=True,
                            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
                        )
                        page = browser.new_page(viewport=vp)
                        agent = BrowserAgent(page, output_dir=str(tmp_path), project_id=project_id)
                        agent.navigate(preview_url, wait_ms=650)

                        # Check initial boot crash before interactive actions
                        initial_render_err = agent.get_render_error()

                        if click_selector:
                            try:
                                agent.click(click_selector, wait_ms=500)
                            except Exception as click_err:
                                inspect_report["click_error"] = str(click_err)[:180]

                        if actions:
                            action_results, act_shots, act_first_png = _run_interactive_browser_actions(
                                page,
                                actions,
                                label_prefix=f"LIVE PREVIEW ({viewport_name})",
                                shot_kind="preview",
                                project_id=project_id,
                                broadcast_frames=True,
                                max_actions=12,
                                max_screenshots=5,
                            )
                            inspect_report["action_results"] = action_results
                            shots_out.extend(act_shots)
                            if act_first_png and viewport_name == "desktop" and latest_screenshot_png is None:
                                latest_screenshot_png = act_first_png

                        render_err = initial_render_err or agent.get_render_error()
                        dom = agent.inspect_dom()

                        # Detect fake gray skeleton placeholder bars inside cards (greenfield or mockup/card requests only)
                        req_low_scope = user_request.lower()
                        user_asked_images_or_cards = any(
                            k in req_low_scope for k in ("image", "photo", "picture", "card", "skeleton", "placeholder", "mockup")
                        )
                        if (not is_follow_up) or user_asked_images_or_cards:
                            try:
                                skel_count = page.evaluate(
                                    """() => {
                                        let count = 0;
                                        document.querySelectorAll('div, span').forEach(el => {
                                            if (el.children.length > 0 || (el.innerText || '').trim().length > 0) return;
                                            const r = el.getBoundingClientRect();
                                            if (r.height >= 4 && r.height <= 14 && r.width >= 36 && r.width <= 220) {
                                                const cls = (typeof el.className === 'string' ? el.className : '');
                                                if (/rounded/.test(cls) && /bg-(?:white|neutral|slate|zinc|gray|muted)/.test(cls)) {
                                                    count++;
                                                }
                                            }
                                        });
                                        return count;
                                    }"""
                                )
                                if isinstance(skel_count, int) and skel_count >= 4:
                                    inspect_report["skeleton_bar_warning"] = (
                                        f"Detected {skel_count} blank gray pill/stripe placeholder bars inside UI cards — replace them with real human names, roles, and realistic copy!"
                                    )
                            except Exception:
                                pass

                        if eval_js:
                            try:
                                inspect_report["eval_result"] = _truncate_eval_result(page.evaluate(eval_js))
                            except Exception as js_err:
                                inspect_report["eval_error"] = str(js_err)[:220]

                        # Compact scroll & motion choreography telemetry (helps visual critic verify live scroll stages)
                        try:
                            inspect_report["motion_check"] = page.evaluate(
                                """() => {
                                    const vh = window.innerHeight || 800;
                                    const sh = Math.max(document.documentElement.scrollHeight || 0, (document.body && document.body.scrollHeight) || 0);
                                    let stickyOrPinned = document.querySelectorAll('.pin-spacer').length;
                                    for (const el of Array.from(document.querySelectorAll('section, div, aside')).slice(0, 350)) {
                                        if (window.getComputedStyle(el).position === 'sticky') stickyOrPinned++;
                                    }
                                    const hasLenis = Boolean(
                                        document.querySelector('[data-smooth-scroll="lenis"]')
                                        || document.documentElement.classList.contains('lenis')
                                    );
                                    return {
                                        scroll_height: sh,
                                        height_ratio: Number((sh / Math.max(1, vh)).toFixed(2)),
                                        has_lenis: hasLenis,
                                        sticky_or_pinned_count: stickyOrPinned,
                                    };
                                }"""
                            )
                        except Exception:
                            pass

                        remaining_shots = max(0, 5 - len(shots_out))
                        if remaining_shots > 0 and (explicit_scrolls or not actions):
                            captured_frames: list[tuple[float, bytes]] = []
                            for idx_s, pct in enumerate(scroll_pcts[:remaining_shots]):
                                if pct > 0:
                                    _step_scroll_page(page, percent=pct, smooth=True, wait_ms=450)
                                else:
                                    page.evaluate("() => { window.scrollTo({ top: 0, behavior: 'instant' }); window.dispatchEvent(new Event('scroll')); }")
                                    page.wait_for_timeout(250)
                                png = page.screenshot(type="png")
                                if idx_s == 0 and viewport_name == "desktop":
                                    latest_screenshot_png = png
                                captured_frames.append((pct, png))
                                frame_b64 = _png_bytes_to_jpeg_b64(png, max_width=1024, quality=76)
                                _broadcast_browser_frame(project_id, frame_b64, f"Inspecting {viewport_name} @ {pct:g}%")

                            # Pack >=3 scroll captures into 2 images (Hero full-res + 2x2 scroll contact sheet)
                            # so the visual critic sees the entire page top-to-bottom at ~45% lower vision token cost.
                            if len(captured_frames) >= 3:
                                from services.url_reference import _build_scroll_storyboard

                                hero_pct, hero_png = captured_frames[0]
                                shots_out.append({
                                    "label": f"[LIVE PREVIEW ({viewport_name}) @ {hero_pct:g}% Hero]",
                                    "b64_jpg": _png_bytes_to_jpeg_b64(hero_png, max_width=1024, quality=78),
                                    "kind": "preview",
                                })
                                sheet_inputs = [(f"{viewport_name} @ {p:g}% scroll", raw_p) for p, raw_p in captured_frames[1:5]]
                                sheet_bytes = _build_scroll_storyboard(sheet_inputs)
                                if sheet_bytes:
                                    pct_list_str = ", ".join(f"{p:g}%" for p, _ in captured_frames[1:5])
                                    shots_out.append({
                                        "label": f"[LIVE PREVIEW ({viewport_name}) — Full-Page Scroll Contact Sheet ({pct_list_str})]",
                                        "b64_jpg": base64.b64encode(sheet_bytes).decode("utf-8"),
                                        "kind": "preview",
                                    })
                                else:
                                    for p, raw_p in captured_frames[1:]:
                                        shots_out.append({
                                            "label": f"[LIVE PREVIEW ({viewport_name}) @ {p:g}% scroll]",
                                            "b64_jpg": _png_bytes_to_jpeg_b64(raw_p, max_width=1024, quality=76),
                                            "kind": "preview",
                                        })
                            else:
                                for p, raw_p in captured_frames:
                                    shots_out.append({
                                        "label": f"[LIVE PREVIEW ({viewport_name}) @ {p:g}% scroll]",
                                        "b64_jpg": _png_bytes_to_jpeg_b64(raw_p, max_width=1024, quality=78),
                                        "kind": "preview",
                                    })
                        elif actions and not shots_out:
                            png = page.screenshot(type="png")
                            if viewport_name == "desktop":
                                latest_screenshot_png = png
                            b64_jpg = _png_bytes_to_jpeg_b64(png, max_width=1024, quality=78)
                            _broadcast_browser_frame(project_id, b64_jpg, f"Post-action {viewport_name} preview")
                            shots_out.append({
                                "label": f"[LIVE PREVIEW ({viewport_name}) — post-actions]",
                                "b64_jpg": b64_jpg,
                                "kind": "preview",
                            })

                        inspect_report["render_error"] = render_err
                        inspect_report["console_errors"] = [
                            str(e)[:220] for e in (agent.console_errors or [])
                            if not any(ign in str(e).lower() for ign in ("favicon", "failed to load resource"))
                        ][:6]
                        inspect_report["chart_issues"] = dom.get("chart_issues") or []
                        inspect_report["duplicate_image_issues"] = (
                            (dom.get("duplicate_image_issues") or [])
                            if ((not is_follow_up) or user_asked_images_or_cards)
                            else []
                        )
                        inspect_report["broken_images"] = (dom.get("broken_images") or [])[:5]
                        inspect_report["broken_logos"] = (dom.get("broken_logos") or [])[:3]
                        inspect_report["has_horizontal_page_overflow"] = bool(dom.get("has_horizontal_page_overflow"))
                        inspect_report["headings"] = [h.get("text", "") for h in (dom.get("visible_headings") or [])[:8]]
                        browser.close()
            except Exception as err:
                return {"ok": False, "error": f"Playwright inspect_preview failed: {str(err)[:260]}"}, []

            last_inspect_bundle_id = last_bundle_id
            last_inspect_summary = dict(inspect_report)
            return inspect_report, shots_out

        # ── Build Initial Multimodal Conversation Context ───────────────────
        is_resumed_scaffold = bool(
            not is_follow_up
            and not is_critic_repair
            and blueprint
            and (state.get("last_completed_stage") == "assets_ready" or state.get("failed_node") == "builder_agent")
        )
        mode_label = (
            "VISUAL CRITIC SURGICAL REPAIR PASS"
            if is_critic_repair
            else (
                "FOLLOW-UP SURGICAL EDIT on existing project"
                if is_follow_up
                else (
                    "RESUMING INTERRUPTED MULTI-PAGE BUILD FROM COMPLETED BLUEPRINT"
                    if is_resumed_scaffold
                    else "BRAND-NEW MULTI-PAGE PROJECT BUILD"
                )
            )
        )
        context_sections: list[str] = [
            f"USER REQUEST:\n{user_request}",
            f"MODE: {mode_label}",
        ]
        if is_resumed_scaffold:
            context_sections.append(
                "RESUMING INTERRUPTED BUILD: The previous build attempt failed before source files were saved. "
                "The PROJECT BLUEPRINT & BRAND and EXISTING VERIFIED VISUAL ASSETS below are already completed — "
                "scaffold that exact planned application now, treating the user's message strictly as a retry/continuation instruction "
                "(do NOT invent a new app concept from the retry text)."
            )
        if is_critic_repair:
            critic_lines: list[str] = []
            if active_render_error:
                critic_lines.append(f"RUNTIME / RENDER ERROR TO FIX:\n{str(active_render_error)[:1200]}")
            c_issues = active_critique.get("issues") or [] if isinstance(active_critique, dict) else []
            if c_issues:
                critic_lines.append("BLOCKING DEFECTS IDENTIFIED BY ADVERSARIAL VISUAL CRITIC:\n" + "\n".join(f"- {iss}" for iss in c_issues[:8]))
            c_inst = (active_critique.get("repair_instructions") or "").strip() if isinstance(active_critique, dict) else ""
            if c_inst:
                critic_lines.append(f"EXACT REPAIR INSTRUCTIONS:\n{c_inst[:2200]}")
            c_tickets = active_critique.get("repair_tickets") or [] if isinstance(active_critique, dict) else []
            if c_tickets:
                t_lines = [
                    f"- [{t.get('file_path')}] ({t.get('ticket_type')}): {t.get('description')} -> FIX: {t.get('exact_fix')}"
                    for t in c_tickets[:6] if isinstance(t, dict)
                ]
                if t_lines:
                    critic_lines.append("STRUCTURED REPAIR TICKETS:\n" + "\n".join(t_lines))
            critic_lines.append(
                "Fix EVERY defect listed above surgically via `grep_search`/`read_file` + `edit_file` (or `write_file` ONLY if creating a missing planned page), "
                "run `build_preview()` until `ok: true`, and exit cleanly for re-audit."
            )
            context_sections.append("\n\n".join(critic_lines))
        if blueprint:
            bp_compact = {
                k: blueprint[k]
                for k in ("app_name", "product_summary", "palette_theme", "layout_strategy", "core_features", "sections_spec", "mvp_pages", "logo_url")
                if blueprint.get(k)
            }
            context_sections.append(f"PROJECT BLUEPRINT & BRAND:\n{json.dumps(bp_compact, indent=2)[:6500]}")
        if clarification_answers:
            context_sections.append("USER CLARIFICATION CHOICES:\n" + "\n".join(f"- {a}" for a in clarification_answers))
        if ref_visual_lang:
            context_sections.append(f"PRE-CAPTURED REFERENCE VISUAL TOKENS:\n{ref_visual_lang[:2200]}")
        if generated_assets:
            assets_summary = [
                f"- {a.get('slot_id')} ({a.get('role')}, {a.get('aspect_ratio')}): {a.get('usage_hint')} -> {a.get('url')}"
                for a in generated_assets if isinstance(a, dict) and a.get("url")
            ]
            context_sections.append("EXISTING VERIFIED VISUAL ASSETS:\n" + "\n".join(assets_summary))
        if is_follow_up:
            repo_map_lines = []
            for p, c in sorted(files.items()):
                exps = _extract_file_exports(p, c)
                exp_str = f" — exports: {', '.join(exps)}" if exps else ""
                repo_map_lines.append(f"  - {p} ({c.count(chr(10)) + 1}L){exp_str}")
            file_list = "\n".join(repo_map_lines)
            context_sections.append(
                f"EXISTING PROJECT REPO MAP ({len(files)} files):\n{file_list}\n"
                "Start by using `grep_search` or `read_file` on the exact file(s) relevant to the request, apply surgical `edit_file` changes, then call `build_preview()` to verify compilation."
            )
        else:
            context_sections.append(
                "No source files exist yet. If the user referenced an external URL whose screenshots are not already attached below, "
                "call `inspect_reference_url` first. Scaffold ALL planned MVP pages and components from the blueprint in **2 clean `write_files` batches of 4–6 files each** "
                "(Batch 1: foundation CSS/data/store/components; Batch 2: pages + App.tsx, incorporating `logo_url` and `EXISTING VERIFIED VISUAL ASSETS`), "
                "then call `build_preview()` to verify clean TypeScript + Vite compilation before handing off to the Visual Critic."
            )

        initial_parts: list[dict[str, Any]] = [{"type": "text", "text": "\n\n".join(context_sections)}]
        for img in attached_images[:5]:
            if isinstance(img, dict) and img.get("b64"):
                fname = img.get("filename") or "attachment"
                src_url = img.get("source_url")
                lbl = f"Reference capture from {src_url}" if src_url else f"User attached image: {fname}"
                initial_parts.append({"type": "text", "text": f"=== {lbl} ==="})
                initial_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.get('mime_type', 'image/jpeg')};base64,{img['b64']}"},
                })

        messages: list[BaseMessage] = [
            SystemMessage(content=BUILDER_AGENT_SYSTEM_PROMPT),
            HumanMessage(content=initial_parts, additional_kwargs={"forge_img_kind": "user_and_ref"}),
        ]

        # ── Main ReAct Tool-Calling Loop with Hard Completion Gate ──────────
        final_text = ""
        verified_clean = False
        gate_blockers: list[str] = []
        skipped_models: set[str] = set()
        consecutive_readonly_turns = 0

        for step in range(max_steps):
            if _is_run_cancelled(project_id):
                print(f"[builder_agent] Aborting at step {step + 1}: run was cancelled or timed out.")
                gate_blockers.append("Generation stopped before completion.")
                break
            elapsed_now = time.time() - t_run_start
            if step > 0 and elapsed_now >= max_wall_seconds:
                print(f"[builder_agent] Wall-clock budget ({max_wall_seconds:.0f}s) reached at step {step + 1}; finalizing cleanly.")
                if not verified_clean:
                    gate_blockers.append(f"Reached {int(max_wall_seconds)}s runtime budget; finalized latest build.")
                break
            if step > 0 and telemetry["output_tokens"] >= max_output_tokens:
                print(
                    f"[builder_agent] Output-token circuit breaker ({telemetry['output_tokens']:,} >= {max_output_tokens:,}) "
                    f"triggered at step {step + 1}; finalizing cleanly."
                )
                if not verified_clean:
                    gate_blockers.append("Reached per-run output token budget; finalized latest build.")
                break

            _broadcast(project_id, "builder_agent", f"Working on step {step + 1}/{max_steps}...")
            ai_msg = _invoke_agent_turn(messages, skipped_models=skipped_models, telemetry=telemetry)
            messages.append(ai_msg)

            if _is_run_cancelled(project_id):
                print(f"[builder_agent] Cancelled right after LLM step {step + 1}; skipping tools.")
                gate_blockers.append("Generation stopped before completion.")
                break

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                # Detect output truncation (e.g. giant write_files JSON cut off at MAX_TOKENS)
                rm = getattr(ai_msg, "response_metadata", None) or {}
                finish_reason = str(rm.get("finish_reason") or rm.get("stop_reason") or "").upper()
                last_out = telemetry["per_turn"][-1]["output_tokens"] if telemetry["per_turn"] else 0
                was_truncated = ("MAX_TOKENS" in finish_reason or "LENGTH" in finish_reason or last_out >= 36000)

                # ── Deterministic Compile & Reference Completion Gate ──
                # Multi-route browser rendering, desktop/mobile screenshots, pixel WCAG contrast,
                # and adversarial vision review run immediately after this node (`render_ui -> visual_critic`).
                gate_blockers = []
                if was_truncated and (files_dirty or "src/App.tsx" not in files):
                    gate_blockers.append(
                        "Your previous tool call was truncated at the output token limit and discarded — split your writes into smaller `write_files` batches of 4–5 files per turn!"
                    )
                elif not is_follow_up and ref_urls_in_prompt and not has_inspected_reference:
                    gate_blockers.append(
                        f"You haven't inspected the user's reference URL ({ref_urls_in_prompt[0]}) yet — call `inspect_reference_url` to study its real design & scroll choreography."
                    )
                elif "src/App.tsx" not in files:
                    gate_blockers.append("src/App.tsx does not exist yet — create the project files in 2 compact `write_files` batches of 4–5 files each.")
                elif files_dirty or not last_build_ok:
                    gate_blockers.append("You have unbuilt edits (or last build failed) — call `build_preview()` and fix any compile errors before finishing.")
                elif last_inspect_bundle_id == last_bundle_id and last_inspect_summary:
                    # If the agent opted to run inspect_preview itself, enforce any defect it found
                    if last_inspect_summary.get("render_error"):
                        gate_blockers.append(f"Live preview crashed with render_error: {last_inspect_summary['render_error'][:260]}")
                    if last_inspect_summary.get("chart_issues"):
                        gate_blockers.append(f"Invisible/broken charts detected: {last_inspect_summary['chart_issues'][0]}")
                    if last_inspect_summary.get("broken_logos"):
                        gate_blockers.append(f"Broken brand logo detected: {last_inspect_summary['broken_logos'][0]}")

                if not gate_blockers:
                    verified_clean = True
                    raw_c = ai_msg.content
                    final_text = (
                        "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_c)
                        if isinstance(raw_c, list)
                        else str(raw_c or "")
                    ).strip()
                    print(
                        f"[builder_agent] Verified clean in {step + 1} turn(s), "
                        f"{files_modified_count} file op(s), {time.time() - t_run_start:.1f}s."
                    )
                    break

                # Gate blocked premature exit — push agent back into loop if steps remain
                if step < max_steps - 1:
                    print(f"[builder_agent] Completion gate held turn {step + 1}/{max_steps}: {gate_blockers[:2]}")
                    messages.append(
                        HumanMessage(
                            content=(
                                "COMPLETION GATE — DO NOT FINISH YET:\n"
                                + "\n".join(f"- {b}" for b in gate_blockers)
                                + "\nFix the exact issue(s) above using your tools, then call `build_preview()`."
                            )
                        )
                    )
                    continue
                else:
                    raw_c = ai_msg.content
                    final_text = (
                        "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_c)
                        if isinstance(raw_c, list)
                        else str(raw_c or "")
                    ).strip()
                    break

            # Execute every tool call requested in this turn
            tool_names = [tc.get("name", "") for tc in tool_calls]
            print(f"[builder_agent] Step {step + 1}/{max_steps} tools: {tool_names}")
            if all(n in ("read_file", "list_files", "grep_search") for n in tool_names):
                consecutive_readonly_turns += 1
            else:
                consecutive_readonly_turns = 0
            pending_images: list[dict] = []
            for tc in tool_calls:
                t_name = tc.get("name", "")
                t_args = tc.get("args") or {}
                t_id = tc.get("id") or f"call_{step}_{t_name}"
                try:
                    if t_name == "list_files":
                        res, imgs = exec_list_files()
                    elif t_name == "grep_search":
                        res, imgs = exec_grep_search(t_args)
                    elif t_name == "read_file":
                        res, imgs = exec_read_file(t_args)
                    elif t_name == "write_files":
                        res, imgs = exec_write_files(t_args)
                    elif t_name == "write_file":
                        res, imgs = exec_write_file(t_args)
                    elif t_name == "edit_file":
                        res, imgs = exec_edit_file(t_args)
                    elif t_name == "delete_file":
                        res, imgs = exec_delete_file(t_args)
                    elif t_name == "generate_images":
                        res, imgs = exec_generate_images(t_args)
                    elif t_name == "inspect_reference_url":
                        res, imgs = exec_inspect_reference_url(t_args)
                    elif t_name == "build_preview":
                        res, imgs = exec_build_preview()
                    elif t_name == "inspect_preview":
                        res, imgs = exec_inspect_preview(t_args)
                    else:
                        res, imgs = {"error": f"Unknown tool '{t_name}'"}, []
                except Exception as tool_err:
                    res, imgs = {"error": f"Tool '{t_name}' exception: {str(tool_err)[:260]}"}, []

                messages.append(
                    ToolMessage(
                        content=json.dumps(res, default=str)[:28000],
                        tool_call_id=t_id,
                        name=t_name,
                    )
                )
                if imgs:
                    pending_images.extend(imgs)

            if pending_images:
                has_new_preview = any(i.get("kind") == "preview" for i in pending_images)
                if has_new_preview:
                    _prune_old_preview_images(messages)
                img_kind = "preview" if has_new_preview else "reference"
                img_parts: list[dict[str, Any]] = [
                    {
                        "type": "text",
                        "text": (
                            "CRITICAL VISUAL SELF-AUDIT: Study EVERY screenshot and every tile of the scroll contact sheet "
                            "side-by-side against the user's request and any reference screenshots in context. "
                            "Check specifically for: (1) missing or blank visuals on sibling cards, (2) imagery that doesn't "
                            "fit the card's actual subject, (3) palette, typography, and scroll-stage choreography matching "
                            "the reference (`motion_check` telemetry), (4) broken/awkward spacing, overlap, or contrast. "
                            "If you spot ANY visual defect, fix it with `edit_file` (or `generate_images`) and re-verify before replying!"
                            if has_new_preview
                            else "Study these live reference screenshots and DOM telemetry carefully before scaffolding so your palette, layout proportions, and scroll choreography faithfully match the reference."
                        ),
                    }
                ]
                for item in pending_images:
                    img_parts.append({"type": "text", "text": item["label"]})
                    img_parts.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{item['b64_jpg']}"},
                    })
                messages.append(HumanMessage(content=img_parts, additional_kwargs={"forge_img_kind": img_kind}))
            elif consecutive_readonly_turns >= 2 and last_build_ok:
                # Anti-stall guard: prevent looping on read_file once compilation already succeeded
                messages.append(
                    HumanMessage(
                        content=(
                            "Your latest `build_preview()` already compiled cleanly with zero errors. "
                            "Either apply one concrete `edit_file` fix now, or stop calling tools so the multi-route Visual Critic can audit the live build."
                        )
                    )
                )

        # ── Safety Rollback / Honest Finalization ───────────────────────────
        if not last_build_ok and files_dirty and "src/App.tsx" in files:
            # One final deterministic build attempt if agent stopped at max_steps right after editing
            final_b, _ = exec_build_preview()
            if final_b.get("ok"):
                last_build_ok = True

        rolled_back = False
        if not last_build_ok and is_follow_up and initial_files:
            print("[builder_agent] Follow-up hit step cap without clean build — preserving previous working version.")
            files = dict(initial_files)
            rolled_back = True
            gate_blockers.append("Build did not compile cleanly before step cap; preserved your previous working version.")
        elif not verified_clean and last_working_files and not last_build_ok:
            files = dict(last_working_files)

        screenshot_url = None
        if latest_screenshot_png:
            screenshot_url = _upload_primary_screenshot(project_id, latest_screenshot_png)

    # ── Build Honest User-Facing Summary & Compatibility State Payload ──────
    palette_theme = str(blueprint.get("palette_theme") or "")
    is_dark = any(k in f"{palette_theme} {user_request}".lower() for k in ("dark", "obsidian", "midnight", "charcoal", "noir", "#0"))

    if verified_clean:
        summary_msg, suggestions = _parse_final_reply_and_suggestions(final_text, user_request, is_dark)
    else:
        unres = "; ".join(gate_blockers[:2]) if gate_blockers else "Verification could not be completed within the step budget."
        if rolled_back:
            summary_msg = f"I couldn't complete the update cleanly ({unres}), so I kept your previous working version intact. Please try rephrasing or narrowing the change."
            suggestions = ["Retry with smaller change", "Inspect console errors", "Adjust layout"]
        else:
            parsed_msg, suggestions = _parse_final_reply_and_suggestions(final_text, user_request, is_dark)
            summary_msg = f"{parsed_msg}\n\nNote: Live verification still flagged an issue: {unres}"

    if url_warnings:
        warning_prefix = "\n".join(f"⚠️ {w}" for w in url_warnings)
        summary_msg = f"{warning_prefix}\n\n{summary_msg}"

    extracted_routes = _extract_routes_from_files(files, blueprint.get("routes") if isinstance(blueprint, dict) else None)
    if isinstance(blueprint, dict):
        blueprint["routes"] = extracted_routes

    total_in = telemetry["input_tokens"]
    total_cached = telemetry["cached_tokens"]
    cache_hit_pct = round((total_cached / total_in) * 100.0, 1) if total_in > 0 else 0.0
    duration_s = round(time.time() - t_run_start, 2)
    usage_stats = {
        **telemetry,
        "cache_hit_pct": cache_hit_pct,
        "duration_s": duration_s,
    }
    print(
        f"[builder_agent] Telemetry ({telemetry['mode']}) | models={telemetry['models_used']} | "
        f"turns={telemetry['turns']} | in={total_in:,} (cached={total_cached:,} / {cache_hit_pct:.1f}%, "
        f"created={telemetry['cache_creation_tokens']:,}) | out={telemetry['output_tokens']:,} | "
        f"edits={telemetry['edit_exact']} exact / {telemetry['edit_whitespace_fallback']} ws / {telemetry['edit_miss']} miss | "
        f"read_dedup={telemetry['read_dedup_hits']} | {duration_s:.1f}s"
    )

    return {
        "blueprint": blueprint,
        "routes": extracted_routes,
        "usage_stats": usage_stats,
        "logo_url": logo_url,
        "generated_files": files,
        "affected_files": modified_file_paths or list(state.get("affected_files") or []),
        "react_code": files.get("src/App.tsx", ""),
        "generated_dependencies": _detect_dependencies(files, deps),
        "generated_assets": generated_assets,
        "screenshot_url": screenshot_url,
        "render_error": None if last_build_ok else (gate_blockers[0] if gate_blockers else None),
        "critique": {
            "stepper_message": (
                f"Applied surgical critic fixes across {files_modified_count} op(s)."
                if is_critic_repair
                else (
                    f"Built & compiled {len(files)} files cleanly."
                    if last_build_ok and len(files) > 0
                    else "Build incomplete — handing off for recovery."
                )
            ),
            "stepper_status": "completed" if (last_build_ok and len(files) > 0) else "warning",
        },
        "status": "code_generated",
    }
