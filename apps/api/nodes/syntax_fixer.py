# nodes/syntax_fixer.py
"""
Syntax & Runtime Error Fixer Node for ForgeUI.

Fast, surgical repair node that resolves compile, ESM export/import, and runtime
TypeErrors in generated React components:
1. Runs deterministic VFS pre-flight healing first (dual export normalization,
   lucide-react icon resolution, prop fallback safety).
2. Uses in-memory TypeScript semantic & AST diagnostics (`diagnose_undefined_element_error`)
   to pinpoint the exact broken file and line even when React's runtime error message
   omits filenames.
3. Supplies read-only `src/lib/data.ts` interface definitions so property fixes
   use real domain field names rather than guessing.
"""

import os
import re
from models import coder_model, reasoning_model
from schemas import ForgeState
from services.static_auditor import audit_static_codebase
from services.ast_validator import (
    diagnose_undefined_element_error,
    extract_data_contract_context,
    heal_esm_exports_and_imports,
    validate_and_autofix_vfs,
    validate_ts_syntax,
)

SYNTAX_FIX_PROMPT = """You are a senior React/TypeScript engineer. Your ONLY job is to patch the problem described below in this single file.

RULES:
1. Fix ONLY the problem described below. Ensure all component imports/exports and data property names match the read-only type definitions if provided.
2. PRESERVE ALL existing components, hooks, Tailwind classes, Lucide icons, mock data, exports (`export default` and named exports), and visual styling. NEVER simplify, delete, or dumb down the code.
3. Return the COMPLETE fixed file content — not a diff, not a snippet, and NEVER truncate with comments like `/* ... */`.
4. Change nothing in this file that the problem does not require.
__DATA_CONTEXT__
ERROR / DIAGNOSTICS:
__ERROR__

BROKEN FILE (__FILEPATH__):
```tsx
__FILE_CONTENT__
```

Return ONLY the complete fixed file content. No markdown fences, no explanation."""


def render_fix_prompt(error: str, filepath: str, file_content: str, data_context: str = "") -> str:
    """Insert the source without str.format(), so JSX braces are left alone."""
    data_block = (
        f"\nREAD-ONLY PROJECT DATA & TYPE DEFINITIONS (USE EXACT PROPERTY NAMES FROM THESE INTERFACES):\n```ts\n{data_context}\n```\n"
        if data_context
        else ""
    )
    return (
        SYNTAX_FIX_PROMPT
        .replace("__DATA_CONTEXT__", data_block)
        .replace("__ERROR__", error)
        .replace("__FILEPATH__", filepath)
        .replace("__FILE_CONTENT__", file_content)
    )


def _identify_broken_file(error: str, generated_files: dict[str, str]) -> tuple[str, str, str] | None:
    """
    Parse the render/compile error and VFS diagnostics to identify which file is broken.
    Returns (filepath, file_content, extra_diagnostics) or None.
    """
    if not generated_files:
        return None

    named = re.search(r"FILE:\s*(\S+)", error)
    if named and named.group(1) in generated_files:
        path = named.group(1)
        return (path, generated_files[path], "")

    error_lower = error.lower()

    # Direct file path match in error string (e.g. "/src/components/DashboardOverview.tsx")
    for fpath in generated_files:
        basename = fpath.rsplit("/", 1)[-1].replace(".tsx", "").replace(".jsx", "")
        if fpath.lower() in error_lower or f"/{fpath.lower()}" in error_lower:
            return (fpath, generated_files[fpath], "")
        if basename.lower() not in ("app", "index", "data", "utils") and re.search(rf"\b{re.escape(basename.lower())}\b", error_lower):
            return (fpath, generated_files[fpath], "")

    # Check if error mentions an explicit relative module path
    component_pattern = re.compile(r"['\"]\.?/?(?:src/)?(?:components/)?(\w+)['\"]", re.IGNORECASE)
    for match in component_pattern.findall(error):
        for fpath in generated_files:
            if match.lower() in fpath.lower():
                return (fpath, generated_files[fpath], "")

    # Run in-memory TypeScript parse + cross-file semantic diagnostics
    try:
        findings = diagnose_undefined_element_error(generated_files, error)
        if findings:
            first_fp, first_diag = findings[0]
            print(f"[syntax_fixer] VFS diagnostics pinpointed broken file: {first_fp} -> {first_diag[:140]}")
            return (first_fp, generated_files[first_fp], first_diag)
    except Exception as diag_err:
        print(f"[syntax_fixer] VFS diagnostics lookup warning: {diag_err}")

    # Fallback for root element / invalid element type crashes
    if any(k in error_lower for k in ("app.tsx", "element type is invalid", "entry point", "root")):
        if "src/App.tsx" in generated_files:
            return ("src/App.tsx", generated_files["src/App.tsx"], "")

    tsx_files = [f for f in generated_files.keys() if f.endswith((".tsx", ".jsx"))]
    if len(tsx_files) == 1:
        return (tsx_files[0], generated_files[tsx_files[0]], "")

    return None


def syntax_fixer_node(state: ForgeState) -> dict:
    """
    Surgical syntax & runtime fixer. Runs deterministic VFS healing first, then
    patches the broken file using reasoning_model with full data type context.
    """
    render_error = state.get("render_error", "")
    orig_files = dict(state.get("generated_files") or {})
    critique = state.get("critique") or {}
    repair_instructions = critique.get("repair_instructions", "") if isinstance(critique, dict) else ""
    error_context = render_error or repair_instructions

    if not orig_files:
        return {"render_error": render_error, "status": "code_generated"}

    # Step 1: Deterministic pre-flight VFS healing (fixes missing `export default App`,
    # default-vs-named export mismatches, invalid lucide-react icons, and rogue quotes)
    generated_files, vfs_repairs = validate_and_autofix_vfs(orig_files)
    if generated_files != orig_files:
        print(f"[syntax_fixer] Deterministic VFS healer applied {len(vfs_repairs)} repair(s): {vfs_repairs[:3]}")
        remaining_findings = diagnose_undefined_element_error(generated_files, error_context)
        if not remaining_findings and (
            "element type is invalid" in error_context.lower()
            or "export" in error_context.lower()
            or any("Surgically repaired" in r for r in vfs_repairs)
        ):
            react_code = generated_files.get("src/App.tsx") or state.get("react_code", "")
            refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
            return {
                "generated_files": generated_files,
                "react_code": react_code,
                "static_audit": refreshed_audit,
                "render_error": None,
                "status": "code_generated",
            }

    # Step 2: Pinpoint the broken file for targeted LLM repair
    target = _identify_broken_file(error_context, generated_files)
    if not target:
        print("[syntax_fixer] Could not identify the file. Leaving the project unchanged.")
        if generated_files != orig_files:
            refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
            return {
                "generated_files": generated_files,
                "react_code": generated_files.get("src/App.tsx") or state.get("react_code", ""),
                "static_audit": refreshed_audit,
                "render_error": None,
                "status": "code_generated",
            }
        return {
            "render_error": render_error,
            "status": "code_generated",
        }

    filepath, file_content, extra_diag = target
    full_error = f"{error_context}\n\nCOMPILER DIAGNOSTICS:\n{extra_diag}" if extra_diag else error_context
    data_context = extract_data_contract_context({
        fp: fc for fp, fc in generated_files.items() if fp != filepath
    })

    use_coder = len(file_content) > 12000
    print(f"[syntax_fixer] Fixing {filepath} ({len(file_content)} chars) with {'coder' if use_coder else 'reasoning'} model...")

    try:
        prompt = render_fix_prompt(full_error[:3000], filepath, file_content[:60000], data_context=data_context)
        fix_llm = coder_model if use_coder else reasoning_model
        response = fix_llm.invoke([{"role": "user", "content": prompt}])
        raw_content = response.content if hasattr(response, "content") else response
        if isinstance(raw_content, list):
            fixed_content = "".join(
                part.get("text", str(part)) if isinstance(part, dict) else str(part)
                for part in raw_content
            ).strip()
        else:
            fixed_content = str(raw_content).strip()

        if fixed_content.startswith("```"):
            lines = fixed_content.split("\n")
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            fixed_content = "\n".join(lines).strip()

        if len(fixed_content) < len(file_content) * 0.65 or len(fixed_content) < 80:
            print(f"[syntax_fixer] Fixed content significantly shorter ({len(fixed_content)} vs {len(file_content)} chars). Preserving original.")
            return {"render_error": render_error, "status": "code_generated"}

        re_diags = validate_ts_syntax({filepath: fixed_content})
        if re_diags.get(filepath):
            print(f"[syntax_fixer] Fixed content no longer parses: {re_diags[filepath]}. Keeping the previous file.")
            return {"render_error": render_error, "status": "code_generated"}

        generated_files[filepath] = fixed_content
        generated_files, _ = heal_esm_exports_and_imports(generated_files)

        local_path = os.path.join("output", filepath)
        if os.path.exists(os.path.dirname(local_path)):
            with open(local_path, "w", encoding="utf-8") as f:
                f.write(generated_files[filepath])

        react_code = state.get("react_code", "")
        if filepath.endswith("App.tsx") or filepath == "src/App.tsx":
            react_code = generated_files[filepath]

        refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
        print(
            f"[syntax_fixer] Successfully patched {filepath} ({len(file_content)} -> {len(generated_files[filepath])} chars); "
            f"Layer 1 static audit passed={refreshed_audit.get('passed')}"
        )
        return {
            "generated_files": generated_files,
            "react_code": react_code,
            "static_audit": refreshed_audit,
            "render_error": None,
            "status": "code_generated",
        }

    except Exception as e:
        print(f"[syntax_fixer] Fix attempt failed: {e}. Passing through unchanged.")
        return {
            "render_error": render_error,
            "status": "code_generated",
        }
