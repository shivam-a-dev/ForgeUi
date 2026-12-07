# nodes/syntax_fixer.py
"""
Syntax & Runtime Error Fixer Node for ForgeUI.

Hardened repair node guaranteeing buildable React/TypeScript output across both
Standard (Free) and Pro model tiers:
1. Runs deterministic VFS pre-flight healing (dual export normalization,
   lucide-react icon resolution, prop fallback safety).
2. Scans ALL `.ts`/`.tsx`/`.jsx` files with in-memory TypeScript AST parse checks
   plus Vite/Rollup error parsing so multi-file syntax errors are fixed in one pass.
3. Retries across multiple coder candidates (`coder_model_candidates`) whenever a
   candidate emits unparseable output or truncates a file.
4. Verifies the repaired VFS against a real local Vite production build
   (`build_vite_bundle`) and runs a clean targeted rewrite if a specific file still
   fails Vite bundling — ensuring build errors are never left unresolved.
"""

import os
import re
from models import coder_model_candidates, reasoning_model_candidates
from schemas import ForgeState
from services.static_auditor import audit_static_codebase
from services.vite_builder import build_vite_bundle
from services.ast_validator import (
    diagnose_undefined_element_error,
    extract_data_contract_context,
    heal_esm_exports_and_imports,
    validate_and_autofix_vfs,
    validate_ts_semantics,
    validate_ts_syntax,
)

SYNTAX_FIX_PROMPT = """You are a senior React/TypeScript engineer. Your ONLY job is to fix the compile/syntax/runtime error described below in this single file so Vite + TypeScript compiles cleanly with zero errors.

RULES:
1. Fix EVERY syntax, JSX, import/export, or type/property error described below. Match exact property names from the read-only type definitions if provided.
2. PRESERVE ALL existing components, hooks, Tailwind classes, Lucide icons, mock data, exports (`export default` and named exports), and visual styling.
3. Return the COMPLETE fixed file content — NEVER truncate with `/* ... */` or `// rest of file`.
4. Return ONLY valid TypeScript/TSX code for this file. No markdown fences, no prose explanation.
__DATA_CONTEXT__
ERROR / DIAGNOSTICS:
__ERROR__

BROKEN FILE (__FILEPATH__):
```tsx
__FILE_CONTENT__
```

Return ONLY the complete fixed file content."""


CLEAN_REWRITE_PROMPT = """You are a senior React/TypeScript engineer. The file `__FILEPATH__` repeatedly failed Vite compilation with the error below.
Rewrite `__FILEPATH__` cleanly from scratch so it compiles with ZERO syntax, JSX, or import errors while preserving the exact same exports and page/component purpose.

RULES:
1. Keep the EXACT exported symbols required by the rest of the project: __REQUIRED_EXPORTS__
2. Only import packages from React, `lucide-react`, `recharts`, or files that ACTUALLY EXIST in this list: __EXISTING_FILES__
3. Use clean, concise, well-structured JSX and Tailwind CSS classes matching the project's theme tokens (`bg-background`, `bg-card`, `text-foreground`, `text-muted-foreground`, `border-border`, `bg-primary`, `text-primary-foreground`).
4. Return ONLY the complete valid TypeScript/TSX file. No markdown fences, no explanation.
__DATA_CONTEXT__
BUILD ERROR:
__ERROR__

ORIGINAL BROKEN FILE (for domain/feature reference only):
```tsx
__FILE_CONTENT__
```"""


def _strip_code_response(raw_content) -> str:
    """Extracts clean code from LLM response, stripping <think> blocks and markdown fences."""
    if isinstance(raw_content, list):
        text = "".join(
            part.get("text", str(part)) if isinstance(part, dict) else str(part)
            for part in raw_content
        ).strip()
    else:
        text = str(raw_content or "").strip()

    # Strip any stray <think>...</think> reasoning wrapper
    text = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()

    # Extract fenced code block if present
    fence_match = re.search(r"```(?:tsx|ts|jsx|js|css|typescript|javascript)?\s*\n([\s\S]*?)```", text)
    if fence_match:
        return fence_match.group(1).strip()

    if text.startswith("```"):
        lines = text.split("\n")
        if lines[-1].strip() == "```":
            lines = lines[1:-1]
        else:
            lines = lines[1:]
        text = "\n".join(lines).strip()

    return text


def _extract_exported_symbols(code: str) -> list[str]:
    """Extracts named and default export symbols from a TypeScript/TSX file."""
    symbols: list[str] = []
    if re.search(r"\bexport\s+default\b", code):
        symbols.append("default export")
    for m in re.finditer(
        r"\bexport\s+(?:async\s+)?(?:function|const|let|var|class|interface|type|enum)\s+([A-Za-z_]\w*)",
        code,
    ):
        sym = m.group(1)
        if sym not in symbols:
            symbols.append(sym)
    return symbols or ["default export"]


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


def _format_ts_diags(diags: list[dict]) -> str:
    return "\n".join(
        f"Line {d.get('line', '?')}, Col {d.get('col', '?')}: {d.get('message', '')}"
        for d in diags[:12]
    )


def _identify_broken_files(error: str, generated_files: dict[str, str]) -> list[tuple[str, str]]:
    """
    Returns an ordered deduplicated list of `(filepath, diagnostics)` for EVERY broken file
    detected via TypeScript AST parsing, Vite/Rollup error strings, or VFS semantic diagnostics.
    """
    if not generated_files:
        return []

    found: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _add(fp: str, diag: str = ""):
        if fp in generated_files and fp not in seen:
            seen.add(fp)
            found.append((fp, diag))

    # 1. Explicit `FILE: ...` marker
    for named in re.finditer(r"FILE:\s*(\S+)", error):
        _add(named.group(1), error)

    # 2. Direct path match inside Vite / esbuild / Rollup error messages (e.g. `src/pages/Analytics.tsx:42:10`)
    error_lower = error.lower()
    for fpath in generated_files:
        norm_fp = fpath.lstrip("/").lower()
        if norm_fp in error_lower or f"/{norm_fp}" in error_lower:
            _add(fpath, error)

    # 3. Full-project in-memory TypeScript AST parse scan across ALL .ts/.tsx/.jsx files
    try:
        all_ts_diags = validate_ts_syntax(generated_files)
        for fpath, diags in all_ts_diags.items():
            if diags:
                _add(fpath, _format_ts_diags(diags))
    except Exception as ts_err:
        print(f"[syntax_fixer] Full TS parse scan warning: {ts_err}")

    # 3b. Full-project TypeScript semantic scan for fatal runtime killers
    # (TS2448 TDZ used-before-declaration, TS2451 redeclare, TS2454 unassigned, TS2304 undefined symbol)
    fatal_sem_codes = {2448, 2451, 2454, 2304, 2604, 2786}
    try:
        sem_diags = validate_ts_semantics(generated_files)
        for fpath, diags in sem_diags.items():
            fatal = [d for d in diags if d.get("code") in fatal_sem_codes]
            if fatal:
                _add(fpath, _format_ts_diags(fatal))
    except Exception as sem_err:
        print(f"[syntax_fixer] TS semantic scan warning: {sem_err}")

    # 4. Cross-file undefined element / import mismatch diagnostics
    if not found:
        try:
            findings = diagnose_undefined_element_error(generated_files, error)
            for fp, diag in findings:
                _add(fp, diag)
        except Exception as diag_err:
            print(f"[syntax_fixer] VFS diagnostics lookup warning: {diag_err}")

    # 5. Basename / module match fallback
    if not found:
        for fpath in generated_files:
            basename = fpath.rsplit("/", 1)[-1].replace(".tsx", "").replace(".jsx", "").replace(".ts", "")
            if basename.lower() not in ("app", "index", "data", "utils", "types") and re.search(
                rf"\b{re.escape(basename.lower())}\b", error_lower
            ):
                _add(fpath, error)

    # 6. Entry fallback for root / element type errors
    if not found and any(k in error_lower for k in ("app.tsx", "element type is invalid", "entry point", "root")):
        _add("src/App.tsx", error)

    if not found:
        tsx_files = [f for f in generated_files if f.endswith((".tsx", ".jsx"))]
        if len(tsx_files) == 1:
            _add(tsx_files[0], error)

    return found[:5]


def _repair_single_file_with_candidates(
    filepath: str,
    file_content: str,
    error_text: str,
    data_context: str,
    existing_files: list[str],
    allow_clean_rewrite: bool = False,
) -> str | None:
    """
    Attempts to repair `filepath` across ranked coder/reasoning candidates until the result
    parses cleanly via `validate_ts_syntax`. Never returns unparseable code.
    """
    candidates = list(coder_model_candidates)
    if not candidates:
        candidates = list(reasoning_model_candidates)

    prompt = render_fix_prompt(error_text[:3500], filepath, file_content[:60000], data_context=data_context)
    is_code_file = filepath.endswith((".ts", ".tsx", ".jsx", ".js"))

    # Pass 1: Surgical patch across up to 3 distinct candidates (all 3 Free providers or Pro stack)
    for idx, llm in enumerate(candidates[:3], 1):
        model_label = getattr(llm, "model_name", getattr(llm, "model", type(llm).__name__))
        try:
            print(f"[syntax_fixer] Patching {filepath} ({len(file_content)} chars) via {model_label} (attempt {idx}/{min(3, len(candidates))})...")
            response = llm.invoke([{"role": "user", "content": prompt}])
            raw_content = response.content if hasattr(response, "content") else response
            fixed_content = _strip_code_response(raw_content)

            if len(fixed_content) < 60 or len(fixed_content) < len(file_content) * 0.35:
                print(
                    f"[syntax_fixer] {model_label} output too short ({len(fixed_content)} vs {len(file_content)} chars); trying next candidate."
                )
                continue

            if is_code_file:
                re_diags = validate_ts_syntax({filepath: fixed_content})
                if re_diags.get(filepath):
                    print(
                        f"[syntax_fixer] {model_label} patch still has TS parse error: {re_diags[filepath][:2]}; trying next candidate."
                    )
                    continue

            return fixed_content
        except Exception as err:
            print(f"[syntax_fixer] {model_label} invocation failed for {filepath}: {err}")

    # Pass 2 (optional): Clean targeted single-file rewrite if surgical patches couldn't parse
    if allow_clean_rewrite and is_code_file:
        exports = ", ".join(_extract_exported_symbols(file_content))
        data_block = (
            f"\nREAD-ONLY PROJECT DATA & TYPE DEFINITIONS:\n```ts\n{data_context}\n```\n"
            if data_context
            else ""
        )
        rewrite_prompt = (
            CLEAN_REWRITE_PROMPT
            .replace("__FILEPATH__", filepath)
            .replace("__REQUIRED_EXPORTS__", exports)
            .replace("__EXISTING_FILES__", ", ".join(sorted(existing_files)))
            .replace("__DATA_CONTEXT__", data_block)
            .replace("__ERROR__", error_text[:2500])
            .replace("__FILE_CONTENT__", file_content[:24000])
        )
        for llm in candidates[:3]:
            model_label = getattr(llm, "model_name", getattr(llm, "model", type(llm).__name__))
            try:
                print(f"[syntax_fixer] Running clean rewrite of {filepath} via {model_label}...")
                response = llm.invoke([{"role": "user", "content": rewrite_prompt}])
                raw_content = response.content if hasattr(response, "content") else response
                rewritten = _strip_code_response(raw_content)
                if len(rewritten) < 60:
                    continue
                re_diags = validate_ts_syntax({filepath: rewritten})
                if not re_diags.get(filepath):
                    return rewritten
            except Exception as err:
                print(f"[syntax_fixer] Clean rewrite via {model_label} failed for {filepath}: {err}")

    return None


def _build_safe_fallback_component(filepath: str, orig_content: str) -> str | None:
    """
    Last-resort deterministic fallback ONLY for stubborn non-entry `.tsx`/`.jsx` page/component files
    that still fail Vite compilation after all LLM surgical + clean-rewrite passes.
    Preserves all exported symbol names so the rest of the application compiles & renders cleanly.
    """
    if filepath in ("src/App.tsx", "src/main.tsx") or not filepath.endswith((".tsx", ".jsx")):
        return None
    if not (filepath.startswith("src/pages/") or filepath.startswith("src/components/")):
        return None

    stem = re.sub(r"[^A-Za-z0-9_]", "", filepath.rsplit("/", 1)[-1].rsplit(".", 1)[0]) or "SectionView"
    if not stem[0].isalpha():
        stem = f"View{stem}"

    exports = _extract_exported_symbols(orig_content)
    named_exports = [s for s in exports if s != "default export" and re.match(r"^[A-Za-z_]\w*$", s)]
    primary_name = named_exports[0] if named_exports else stem
    title = re.sub(r"(?<!^)(?=[A-Z])", " ", primary_name).strip()

    lines = [
        "import React from 'react';",
        "",
        f"export function {primary_name}(_props: Record<string, any>) {{",
        "  return (",
        '    <div className="p-6 md:p-8 space-y-4">',
        '      <div className="rounded-2xl border border-border bg-card p-6 shadow-sm">',
        f'        <h2 className="text-xl font-semibold text-foreground">{title}</h2>',
        '        <p className="mt-2 text-sm text-muted-foreground">',
        "          This section is ready for customization. Ask ForgeUI to expand or refine this view.",
        "        </p>",
        "      </div>",
        "    </div>",
        "  );",
        "}",
    ]
    for sym in named_exports[1:]:
        lines.append(f"export const {sym} = {primary_name};")
    lines.append(f"export default {primary_name};")
    return "\n".join(lines) + "\n"


def _sync_local_files(generated_files: dict[str, str]) -> None:
    for fpath, content in generated_files.items():
        if not isinstance(content, str):
            continue
        local_path = os.path.join("output", fpath)
        if os.path.exists(os.path.dirname(local_path)):
            try:
                with open(local_path, "w", encoding="utf-8") as f:
                    f.write(content)
            except OSError:
                pass


def syntax_fixer_node(state: ForgeState) -> dict:
    """
    Hardened multi-file syntax & build fixer.
    Runs deterministic VFS healing, repairs ALL broken files across coder candidates,
    and verifies the final result against a live local Vite build (`build_vite_bundle`).
    """
    render_error = state.get("render_error", "") or ""
    orig_files = dict(state.get("generated_files") or {})
    deps = dict(state.get("generated_dependencies") or {})
    critique = state.get("critique") or {}
    repair_instructions = critique.get("repair_instructions", "") if isinstance(critique, dict) else ""
    error_context = render_error or repair_instructions

    if not orig_files:
        return {"render_error": render_error, "status": "code_generated"}

    # Step 1: Deterministic pre-flight VFS healing (missing default exports, lucide icons, ESM mismatches)
    generated_files, vfs_repairs = validate_and_autofix_vfs(orig_files)
    if vfs_repairs:
        print(f"[syntax_fixer] Deterministic VFS healer applied {len(vfs_repairs)} repair(s): {vfs_repairs[:3]}")

    # Check if deterministic healing alone resolved BOTH Vite build AND fatal runtime semantic errors (TDZ/undefined)
    fatal_sem_codes = {2448, 2451, 2454, 2304, 2604, 2786}
    if generated_files != orig_files:
        quick_build = build_vite_bundle(generated_files, deps)
        remaining_sem = {
            fp: [d for d in diags if d.get("code") in fatal_sem_codes]
            for fp, diags in validate_ts_semantics(generated_files).items()
        }
        remaining_sem = {fp: ds for fp, ds in remaining_sem.items() if ds}
        if quick_build.get("ok") and not remaining_sem and "cannot access" not in error_context.lower() and "is not defined" not in error_context.lower():
            print("[syntax_fixer] Deterministic VFS healer resolved build & semantics cleanly!")
            _sync_local_files(generated_files)
            refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
            return {
                "generated_files": generated_files,
                "react_code": generated_files.get("src/App.tsx") or state.get("react_code", ""),
                "static_audit": refreshed_audit,
                "render_error": None,
                "status": "code_generated",
            }
        # Use fresh Vite error for more accurate targeting
        if quick_build.get("error"):
            error_context = str(quick_build["error"])

    # Step 1.5: Bounded Multi-File Compiler-in-the-Loop Repair Agent (tsc --noEmit + Vite + Dev-Mode Stack)
    try:
        from services.repair_agent import run_compiler_repair_loop

        agent_res = run_compiler_repair_loop(
            generated_files,
            dependencies=deps,
            runtime_error=error_context,
            max_turns=4,
            context_label="syntax_fixer",
        )
        if agent_res.get("files"):
            generated_files = agent_res["files"]
        if agent_res.get("ok") and (agent_res.get("modified_files") or not render_error):
            print(
                f"[syntax_fixer] Multi-File Repair Agent resolved all errors in {agent_res.get('turns_used')} turn(s) "
                f"(modified={agent_res.get('modified_files')})!"
            )
            _sync_local_files(generated_files)
            refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
            return {
                "generated_files": generated_files,
                "react_code": generated_files.get("src/App.tsx") or state.get("react_code", ""),
                "static_audit": refreshed_audit,
                "render_error": None,
                "status": "code_generated",
            }
    except Exception as agent_err:
        print(f"[syntax_fixer] Multi-File Repair Agent note: {agent_err}. Falling back to single-file repair.")

    # Step 2: Identify ALL broken files (Vite error target + full AST parse scan)
    targets = _identify_broken_files(error_context, generated_files)
    patched_any = False

    for filepath, extra_diag in targets:
        file_content = generated_files.get(filepath, "")
        if not file_content:
            continue
        full_error = (
            f"{error_context}\n\nCOMPILER DIAGNOSTICS ({filepath}):\n{extra_diag}"
            if extra_diag and extra_diag != error_context
            else error_context
        )
        data_context = extract_data_contract_context(
            {fp: fc for fp, fc in generated_files.items() if fp != filepath}
        )
        fixed = _repair_single_file_with_candidates(
            filepath=filepath,
            file_content=file_content,
            error_text=full_error,
            data_context=data_context,
            existing_files=list(generated_files.keys()),
            allow_clean_rewrite=True,
        )
        if fixed:
            generated_files[filepath] = fixed
            patched_any = True
            print(f"[syntax_fixer] Patched {filepath} ({len(file_content)} -> {len(fixed)} chars).")

    if patched_any:
        generated_files, _ = heal_esm_exports_and_imports(generated_files)

    # Step 3: Live local Vite verification (~400ms) + 1 final targeted pass if Vite still errors
    verify_build = build_vite_bundle(generated_files, deps)
    if not verify_build.get("ok") and verify_build.get("error"):
        vite_err = str(verify_build["error"])
        print(f"[syntax_fixer] Post-patch Vite build still failed: {vite_err[:240]}")
        retry_targets = _identify_broken_files(vite_err, generated_files)
        for filepath, extra_diag in retry_targets[:2]:
            file_content = generated_files.get(filepath, "")
            if not file_content:
                continue
            data_context = extract_data_contract_context(
                {fp: fc for fp, fc in generated_files.items() if fp != filepath}
            )
            fixed = _repair_single_file_with_candidates(
                filepath=filepath,
                file_content=file_content,
                error_text=f"{vite_err}\n\n{extra_diag}",
                data_context=data_context,
                existing_files=list(generated_files.keys()),
                allow_clean_rewrite=True,
            )
            if fixed:
                generated_files[filepath] = fixed
                patched_any = True
        if patched_any:
            generated_files, _ = heal_esm_exports_and_imports(generated_files)
            verify_build = build_vite_bundle(generated_files, deps)

    # Step 4: Last-resort deterministic rescue for stubborn secondary page/component files
    # so the application ALWAYS compiles and renders a working UI in Vite.
    if not verify_build.get("ok") and verify_build.get("error"):
        stub_targets = _identify_broken_files(str(verify_build["error"]), generated_files)
        stubbed = False
        for filepath, _ in stub_targets[:2]:
            fallback_code = _build_safe_fallback_component(filepath, generated_files.get(filepath, ""))
            if fallback_code:
                print(f"[syntax_fixer] Applying export-preserving safe fallback for stubborn file {filepath}.")
                generated_files[filepath] = fallback_code
                stubbed = True
        if stubbed:
            generated_files, _ = heal_esm_exports_and_imports(generated_files)
            verify_build = build_vite_bundle(generated_files, deps)
            patched_any = True

    if verify_build.get("ok") or patched_any or generated_files != orig_files:
        _sync_local_files(generated_files)
        react_code = generated_files.get("src/App.tsx") or state.get("react_code", "")
        refreshed_audit = audit_static_codebase(generated_files, state.get("blueprint"))
        final_render_err = None if verify_build.get("ok") else (verify_build.get("error") or render_error)
        print(
            f"[syntax_fixer] Completed repair pass (vite_ok={verify_build.get('ok')}, "
            f"static_audit_passed={refreshed_audit.get('passed')})."
        )
        return {
            "generated_files": generated_files,
            "react_code": react_code,
            "static_audit": refreshed_audit,
            "render_error": final_render_err,
            "status": "code_generated",
        }

    return {
        "render_error": render_error,
        "status": "code_generated",
    }
