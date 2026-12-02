# utils/file_block_parser.py
"""
Streaming-friendly tagged multi-file output format & resilient parser for ForgeUI.

Replaces single-shot JSON tool calling (`with_structured_output(MultiFileArtifact)`), which:
  - inflates tokens ~30% with JSON escaping (`\\n`, `\\"`)
  - throws LengthFinishReasonError and discards 100% of generated files if truncated by 1 token

Instead, models emit raw unescaped files inside `<forge_file path="...">...</forge_file>` blocks
plus an optional `<forge_meta>{...}</forge_meta>` JSON header. Even partial outputs remain usable.
"""

import json
import re
import time
from typing import Any
from schemas import FileEntry, MultiFileArtifact

FILE_BLOCK_OUTPUT_INSTRUCTIONS = """
OUTPUT FORMAT (STRICT — DO NOT WRAP THE ENTIRE RESPONSE IN JSON):
Return your multi-file project using raw, unescaped `<forge_file>` tags preceded by a single `<forge_meta>` JSON block.

<forge_meta>
{"entry_file": "src/App.tsx", "dependencies": {}, "routes": [{"path": "/", "label": "Home"}], "explanation": "One concise sentence describing the architecture."}
</forge_meta>

<forge_file path="src/index.css">
@tailwind base;
@tailwind components;
@tailwind utilities;
/* design tokens here */
</forge_file>

<forge_file path="src/App.tsx">
// raw unescaped TypeScript/JSX here
</forge_file>

RULES FOR THIS FORMAT:
1. Output ONLY `<forge_meta>` and `<forge_file>` blocks — NO conversational preamble, summary prose, or markdown fences outside the tags.
2. Emit `<forge_meta>` FIRST, then `src/index.css`, then supporting data/components, then `src/App.tsx` (ensuring every file is complete and closed with `</forge_file>`).
3. Keep the architecture well-structured, rich, and complete (typically 6–10 modular files with thorough, domain-authentic datasets and polished UI components) and ALWAYS finish cleanly with `src/App.tsx`. NEVER omit `src/App.tsx`.
4. Write RAW TypeScript/TSX/CSS directly inside `<forge_file path="...">...</forge_file>` — NO JSON escaping, NO markdown triple-backtick fences inside the tags.
5. Keep `src/App.tsx` and every component clean, complete, and production-ready without placeholder comments.
"""

SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS = """
OUTPUT FORMAT (STRICT — SURGICAL PATCH MODE):
Return ONLY the modified target file(s) using raw, unescaped `<forge_file>` tags preceded by a single `<forge_meta>` JSON block.

<forge_meta>
{"entry_file": "src/App.tsx", "dependencies": {}, "explanation": "One concise sentence summarizing the targeted change."}
</forge_meta>

<forge_file path="src/components/TargetFile.tsx">
// complete updated raw unescaped TypeScript/TSX/CSS for ONLY the modified target file(s)
</forge_file>

RULES FOR SURGICAL MODE:
1. Output ONLY `<forge_meta>` and `<forge_file>` blocks for the target file(s) being modified — DO NOT re-emit untouched files (`src/index.css`, `src/App.tsx`, or other components) unless explicitly targeted.
2. Write RAW TypeScript/TSX/CSS directly inside `<forge_file path="...">...</forge_file>` — NO JSON escaping, NO markdown triple-backtick fences inside the tags, and NO conversational prose outside the tags.
3. Return COMPLETE code for each modified file (no placeholder comments or truncation).
"""

_META_RE = re.compile(r"<forge_meta>\s*([\s\S]*?)\s*</forge_meta>", re.IGNORECASE)
_FILE_RE = re.compile(
    r"""<forge_file\s+path=["']([^"']+)["']\s*>([\s\S]*?)</forge_file>""",
    re.IGNORECASE,
)
_FENCE_START_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\n")
_FENCE_END_RE = re.compile(r"\n```\s*$")


def _strip_inner_fence(code: str) -> str:
    text = code.strip("\r\n")
    text = _FENCE_START_RE.sub("", text)
    text = _FENCE_END_RE.sub("", text)
    return text.strip("\r\n") + "\n"


def _normalize_path(raw_path: str) -> str:
    p = raw_path.strip().lstrip("./").lstrip("/")
    if not p.startswith("src/") and p.endswith((".tsx", ".ts", ".jsx", ".js", ".css")):
        p = f"src/{p}"
    return p


def _extract_chunk_text(chunk: Any) -> str:
    content = getattr(chunk, "content", chunk)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") in (None, "text", "output_text"):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return ""


def parse_file_blocks_to_artifact(raw_text: str) -> MultiFileArtifact:
    """Parses `<forge_meta>` + `<forge_file>` blocks into a standard MultiFileArtifact."""
    meta: dict[str, Any] = {}
    meta_match = _META_RE.search(raw_text)
    if meta_match:
        raw_meta = _strip_inner_fence(meta_match.group(1)).strip()
        try:
            parsed = json.loads(raw_meta)
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            # Tolerate minor trailing commas in meta JSON
            cleaned = re.sub(r",\s*([}\]])", r"\1", raw_meta)
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict):
                    meta = parsed
            except Exception:
                pass

    files_map: dict[str, str] = {}
    for m in _FILE_RE.finditer(raw_text):
        path = _normalize_path(m.group(1))
        code = _strip_inner_fence(m.group(2))
        if path and code.strip():
            files_map[path] = code

    # Fallback: if model returned raw JSON matching MultiFileArtifact schema
    if not files_map:
        stripped = _strip_inner_fence(raw_text).strip()
        if stripped.startswith("{") and '"files"' in stripped:
            try:
                data = json.loads(stripped)
                if isinstance(data, dict) and isinstance(data.get("files"), list):
                    for f in data["files"]:
                        if isinstance(f, dict) and f.get("path") and f.get("content"):
                            files_map[_normalize_path(f["path"])] = str(f["content"])
                    meta = meta or data
            except Exception:
                pass

    if not files_map:
        raise ValueError(f"Model output contained 0 parseable <forge_file> blocks (raw_len={len(raw_text)}).")

    file_entries = [FileEntry(path=p, content=c) for p, c in files_map.items()]
    deps = meta.get("dependencies") if isinstance(meta.get("dependencies"), dict) else {}
    raw_routes = meta.get("routes") if isinstance(meta.get("routes"), list) else []
    clean_routes = [
        {"path": str(r.get("path", "/")).strip() or "/", "label": str(r.get("label", "Home")).strip() or "Home"}
        for r in raw_routes
        if isinstance(r, dict)
    ]
    entry_file = _normalize_path(str(meta.get("entry_file") or "src/App.tsx"))
    if entry_file not in files_map and "src/App.tsx" in files_map:
        entry_file = "src/App.tsx"

    return MultiFileArtifact(
        explanation=str(meta.get("explanation") or f"Generated {len(file_entries)} project files."),
        files=file_entries,
        dependencies={str(k): str(v) for k, v in deps.items()},
        entry_file=entry_file,
        routes=clean_routes,
    )


def stream_file_blocks_to_artifact(
    model: Any,
    messages: Any,
    label: str = "codegen",
    wall_timeout: float = 140.0,
    first_token_timeout: float = 20.0,
    require_entry_file: bool = True,
    on_file_streamed: Any = None,
) -> MultiFileArtifact:
    """
    Streams response chunks from `model` with a hard wall-clock deadline (`wall_timeout`)
    and a fast first-visible-token timeout (`first_token_timeout`) to avoid silent reasoning stalls.
    """
    t0 = time.time()
    chunks: list[str] = []
    seen_files = 0
    accumulated = ""

    for chunk in model.stream(messages):
        text = _extract_chunk_text(chunk)
        if text:
            chunks.append(text)
            accumulated += text
            matches = list(_FILE_RE.finditer(accumulated))
            new_count = len(matches)
            if new_count > seen_files:
                seen_files = new_count
                latest_path = _normalize_path(matches[-1].group(1))
                elapsed = time.time() - t0
                print(f"[{label}] Streamed {seen_files} file(s): {latest_path} ({len(accumulated)} chars, {elapsed:.1f}s)...")
                if callable(on_file_streamed):
                    try:
                        on_file_streamed(latest_path, seen_files, elapsed)
                    except Exception:
                        pass
        elif not accumulated and (time.time() - t0 > first_token_timeout):
            raise TimeoutError(
                f"{label} produced 0 visible chars within {first_token_timeout:.0f}s (provider/reasoning stall)."
            )
        if time.time() - t0 > wall_timeout:
            has_app = any(_normalize_path(m.group(1)).endswith(("App.tsx", "App.jsx")) for m in _FILE_RE.finditer(accumulated))
            if seen_files > 0 and (not require_entry_file or has_app):
                print(
                    f"[{label}] Wall-clock timeout ({wall_timeout:.0f}s) reached with {seen_files} complete file(s); "
                    f"recovering completed files."
                )
                break
            raise TimeoutError(
                f"{label} exceeded wall-clock timeout of {wall_timeout:.0f}s "
                f"(files={seen_files}, has_app={has_app})."
            )

    raw_text = "".join(chunks)
    artifact = parse_file_blocks_to_artifact(raw_text)
    if require_entry_file and not any(f.path.endswith(("App.tsx", "App.jsx")) for f in artifact.files):
        raise ValueError(
            f"{label} truncated before emitting src/App.tsx "
            f"({len(artifact.files)} files, {len(raw_text)} chars)."
        )
    print(f"[{label}] Parsed {len(artifact.files)} file(s) ({len(raw_text)} raw chars) in {time.time() - t0:.1f}s.")
    return artifact


def stream_file_blocks_with_fallbacks(
    candidates: list[Any],
    messages: Any,
    label_prefix: str = "codegen",
    wall_timeout: float = 140.0,
    require_entry_file: bool = True,
    on_file_streamed: Any = None,
) -> MultiFileArtifact:
    """
    Iterates explicitly over candidate LLM instances with per-model streaming and hard wall-clock
    deadlines, avoiding RunnableWithFallbacks mid-stream ambiguity and hiding which model ran.
    """
    last_err: Exception | None = None
    total = len(candidates)
    for idx, item in enumerate(candidates):
        if isinstance(item, tuple) and len(item) == 2:
            model_label, model = item
        else:
            model = item
            model_label = getattr(model, "model_name", None) or getattr(model, "model", f"model-{idx + 1}")
        print(f"[{label_prefix}] Streaming {model_label} (attempt {idx + 1}/{total})...")
        try:
            return stream_file_blocks_to_artifact(
                model,
                messages,
                label=f"{label_prefix}:{model_label}",
                wall_timeout=wall_timeout,
                require_entry_file=require_entry_file,
                on_file_streamed=on_file_streamed,
            )
        except Exception as err:
            print(f"[{label_prefix}] {model_label} failed ({type(err).__name__}: {str(err)[:220]}).")
            last_err = err
    raise last_err or RuntimeError(f"All {label_prefix} models failed.")
