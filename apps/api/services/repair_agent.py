# services/repair_agent.py
"""
Bounded Multi-File Compiler-in-the-Loop Repair Agent for ForgeUI.

Replaces blind single-file regex/LLM shots with a real compiler-verified repair loop
operating purely on the in-memory Virtual File System (`files: dict[str, str]`):
  - Pre-loads exact numbered error snippets + imported type/prop interfaces on Turn 1.
  - Exposes batched VFS operations (`read_file`, `edit_file`, `write_file`, `finish`)
    across up to `max_turns` (default 4) iterations.
  - Runs the real authoritative `run_compiler_gate()` (`tsc --noEmit` + dev-mode Vite build)
    after EVERY mutation turn.
  - Tracks transactional `best_files` (never returns a patch that worsens error count).
  - Handles BOTH compile/type errors (pre-browser) AND dev-mode React runtime stack errors!
"""

from __future__ import annotations

import copy
import json
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from models import coder_model_candidates
from services.ast_validator import extract_data_contract_context, validate_and_autofix_vfs
from services.compiler_gate import run_compiler_gate
from services.vite_builder import VITE_TEMPLATE_DIR


class VfsOperation(BaseModel):
    action: Literal["read_file", "edit_file", "write_file", "finish"] = Field(
        description="In-memory VFS tool action to execute."
    )
    path: str = Field(
        default="",
        description="Relative file path (e.g. 'src/pages/Landing.tsx', 'src/lib/data.ts')."
    )
    start_line: int = Field(default=1, description="For read_file: 1-based start line.")
    end_line: int = Field(default=140, description="For read_file: 1-based end line.")
    old_str: str = Field(
        default="",
        description="For edit_file: exact existing substring to replace (must match verbatim)."
    )
    new_str: str = Field(
        default="",
        description="For edit_file: exact drop-in replacement text."
    )
    content: str = Field(
        default="",
        description="For write_file: complete valid TypeScript/TSX file content (never truncated)."
    )


class RepairTurnOutput(BaseModel):
    diagnosis: str = Field(
        description="Concise 1-2 sentence root-cause diagnosis of the compiler or runtime error."
    )
    operations: list[VfsOperation] = Field(
        default_factory=list,
        description="Ordered batch of VFS operations (read_file, edit_file, write_file, or finish) to execute this turn."
    )


_PROTECTED_FILES = {"src/lib/motion-primitives.tsx", "src/main.tsx"}


def _read_numbered_slice(code: str, start_line: int = 1, end_line: int = 140) -> str:
    lines = code.splitlines()
    s = max(1, start_line)
    e = min(len(lines), max(s, end_line))
    return "\n".join(f"L{i}: {lines[i - 1]}" for i in range(s, e + 1))


def _load_vfs_file(files: dict[str, str], path: str) -> str | None:
    clean = path.strip().lstrip("./").lstrip("/")
    if clean in files:
        return files[clean]
    if clean == "src/lib/motion-primitives.tsx":
        tpl = VITE_TEMPLATE_DIR / "src" / "lib" / "motion-primitives.tsx"
        if tpl.exists():
            return tpl.read_text(encoding="utf-8")
    return None


def _extract_error_snippets(
    files: dict[str, str],
    tsc_errors: list[dict[str, Any]],
    runtime_error: str | None = None,
) -> str:
    """Builds exact numbered source snippets around every failing line so Turn 1 can patch immediately."""
    ranges_by_file: dict[str, list[tuple[int, int]]] = {}
    for err in tsc_errors[:20]:
        fp = err.get("file", "")
        ln = int(err.get("line") or 1)
        if fp:
            ranges_by_file.setdefault(fp, []).append((max(1, ln - 10), ln + 12))

    # Also locate file/component mentions from runtime stack traces
    if runtime_error:
        for m in re.finditer(r"(src/[A-Za-z0-9_./-]+\.(?:tsx|ts|jsx|js))(?::(\d+))?", runtime_error):
            fp = m.group(1)
            ln = int(m.group(2)) if m.group(2) else 1
            ranges_by_file.setdefault(fp, []).append((max(1, ln - 15), ln + 25))
        # Match component names like `at Landing` or `in ScrubbedTextReveal`
        for cm in re.finditer(r"(?:\bat\b|\bin\b)\s+([A-Z][A-Za-z0-9_]{2,40})", runtime_error):
            cname = cm.group(1)
            for fp, code in files.items():
                if fp in _PROTECTED_FILES or not fp.endswith((".tsx", ".ts")):
                    continue
                if f"function {cname}" in code or f"const {cname}" in code or f"<{cname}" in code:
                    # Find first occurrence line
                    for idx, line in enumerate(code.splitlines(), 1):
                        if cname in line:
                            ranges_by_file.setdefault(fp, []).append((max(1, idx - 8), idx + 28))
                            break

    blocks: list[str] = []
    for fp, spans in list(ranges_by_file.items())[:5]:
        code = _load_vfs_file(files, fp)
        if not code:
            continue
        # Merge overlapping line ranges
        spans.sort()
        merged: list[list[int]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1] + 4:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        snippet_parts = [_read_numbered_slice(code, s, e) for s, e in merged[:3]]
        blocks.append(f"--- {fp} (total {len(code.splitlines())} lines) ---\n" + "\n...\n".join(snippet_parts))

    return "\n\n".join(blocks)


def _extract_motion_primitives_interfaces(files: dict[str, str]) -> str:
    """If any file imports motion-primitives, extract its exported Props interfaces concisely."""
    if not any("motion-primitives" in (c or "") for c in files.values()):
        return ""
    code = _load_vfs_file(files, "src/lib/motion-primitives.tsx") or ""
    if not code:
        return ""
    interfaces = re.findall(r"export interface [A-Za-z0-9_]+ \{[\s\S]*?\n\}", code)
    if not interfaces:
        return ""
    return "\n\n".join(interfaces)[:3200]


def _extract_imported_component_interfaces(files: dict[str, str], broken_files: list[str]) -> str:
    """Extracts exported Props interfaces/types from component files imported by broken files."""
    if not broken_files:
        return ""
    blocks: list[str] = []
    seen: set[str] = set()
    for fp in broken_files[:6]:
        code = files.get(fp) or ""
        for m in re.finditer(r"""from\s+['"]((?:\./|\.\./|@/)[^'"]+)['"]""", code):
            raw_imp = m.group(1)
            if "motion-primitives" in raw_imp:
                continue
            cand_base = raw_imp.replace("@/", "src/")
            for ext in ("", ".tsx", ".ts"):
                cand = f"{cand_base}{ext}"
                if cand in files and cand not in seen and cand not in broken_files:
                    seen.add(cand)
                    src = files[cand]
                    ifaces = re.findall(r"export\s+(?:interface|type)\s+[A-Za-z0-9_]+[\s\S]*?(?:\n\}|;\n)", src)
                    sigs = re.findall(r"export\s+(?:default\s+)?function\s+[A-Za-z0-9_]+\s*\([^\)]{0,220}\)", src)
                    summary = "\n".join((ifaces[:4] + sigs[:3]))
                    if summary.strip():
                        blocks.append(f"// {cand}\n{summary.strip()}")
    return "\n\n".join(blocks)[:3500]


def _invoke_repair_turn(messages: list[dict[str, str]]) -> RepairTurnOutput | None:
    for idx, candidate in enumerate(coder_model_candidates):
        model_label = getattr(candidate, "model_name", None) or getattr(candidate, "model", f"candidate-{idx+1}")
        try:
            structured = candidate.with_structured_output(RepairTurnOutput)
            res: RepairTurnOutput = structured.invoke(messages)
            if res and isinstance(res, RepairTurnOutput):
                return res
        except Exception as err:
            print(f"[repair_agent] Model {model_label} structured turn failed: {str(err)[:160]}")
    return None


def _error_score(gate: dict[str, Any]) -> int:
    return (0 if gate.get("vite_ok") else 100) + int(gate.get("tsc_error_count") or 0)


def run_compiler_repair_loop(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    runtime_error: str | None = None,
    max_turns: int = 4,
    context_label: str = "compiler_gate",
) -> dict[str, Any]:
    """
    Runs the authoritative Compiler Gate (`tsc --noEmit` + Vite build) and, if any
    compile/type/runtime error is present, executes the bounded multi-file VFS Repair Agent
    until all blocking errors are resolved (or `max_turns` is reached).

    Returns:
      {
        "ok": bool,
        "files": dict[str, str],
        "gate": dict,
        "turns_used": int,
        "repairs_log": list[str],
        "modified_files": list[str],
      }
    """
    t0 = time.perf_counter()
    working_files = copy.deepcopy(files)
    # 1. Fast $0 deterministic pre-flight healing first
    working_files, pre_repairs = validate_and_autofix_vfs(working_files)
    initial_gate = run_compiler_gate(working_files, dependencies=dependencies, run_vite=True)

    # If compile + tsc are already 100% green AND there is no runtime error to fix, exit immediately!
    if initial_gate["ok"] and not runtime_error:
        print(
            f"[repair_agent:{context_label}] Compiler gate PASSED on first check "
            f"(tsc={initial_gate['tsc_ms']}ms, vite={initial_gate['vite_ms']}ms)."
        )
        return {
            "ok": True,
            "files": working_files,
            "gate": initial_gate,
            "turns_used": 0,
            "repairs_log": pre_repairs,
            "modified_files": [],
        }

    print(
        f"[repair_agent:{context_label}] Triggering bounded {max_turns}-turn Multi-File Repair Agent "
        f"(tsc_errors={initial_gate['tsc_error_count']}, vite_ok={initial_gate['vite_ok']}, "
        f"runtime_err={bool(runtime_error)})"
    )

    best_files = copy.deepcopy(working_files)
    best_gate = initial_gate
    best_score = _error_score(initial_gate)
    repairs_log: list[str] = list(pre_repairs)
    modified_files: set[str] = set()

    file_tree = sorted(working_files.keys())
    data_contracts = extract_data_contract_context(working_files)
    mp_interfaces = _extract_motion_primitives_interfaces(working_files)
    comp_interfaces = _extract_imported_component_interfaces(working_files, initial_gate.get("broken_files") or [])
    snippets = _extract_error_snippets(working_files, initial_gate.get("tsc_errors") or [], runtime_error=runtime_error)

    system_prompt = (
        "You are ForgeUI's Staff TypeScript/React Compiler Repair Agent.\n"
        "Your ONLY job is to eliminate EVERY TypeScript (`tsc --noEmit`), Vite bundler, and React runtime error "
        "in this multi-file React project using surgical VFS tool operations.\n\n"
        "AVAILABLE OPERATIONS (you may batch multiple operations per turn):\n"
        "- `read_file(path, start_line, end_line)`: Read lines from any file (including imported components/types like `src/lib/data.ts`, `src/lib/store.tsx`, `src/lib/motion-primitives.tsx`).\n"
        "- `edit_file(path, old_str, new_str)`: Preferred! Exact surgical substring replacement (preserve surrounding code, styling, and motion).\n"
        "- `write_file(path, content)`: Full-file replacement ONLY when a file has pervasive syntax corruption (never truncate!).\n"
        "- `finish()`: Call when all errors are resolved.\n\n"
        "STRICT RULES:\n"
        "1. NEVER modify `src/lib/motion-primitives.tsx` or `src/main.tsx` — fix the CALL SITE to match their exact TypeScript Props interfaces!\n"
        "2. Prefer `edit_file` over `write_file` so visual design, Tailwind classes, and working logic stay 100% intact.\n"
        "3. Fix ALL reported errors across ALL broken files in a single batched turn whenever you already have enough context.\n"
        "4. If an error references an imported file whose interface isn't shown yet, call `read_file` on that file first.\n"
        "5. Never introduce new non-installed npm packages (stick to react, react-router-dom, lucide-react, framer-motion, gsap, lenis, recharts, @/lib/motion-primitives)."
    )

    initial_user_parts = [
        f"PROJECT FILE TREE:\n{json.dumps(file_tree)}",
        f"COMPILER GATE DIAGNOSTICS:\n{initial_gate['formatted_report']}",
    ]
    if runtime_error:
        initial_user_parts.append(
            f"DEV-MODE REACT RUNTIME ERROR (MUST FIX AT THE ROOT CALL SITE):\n{runtime_error[:1200]}"
        )
    if snippets:
        initial_user_parts.append(f"RELEVANT SOURCE SNIPPETS AROUND ERRORS:\n{snippets[:10000]}")
    if mp_interfaces:
        initial_user_parts.append(f"READ-ONLY `@/lib/motion-primitives` INTERFACES:\n```ts\n{mp_interfaces}\n```")
    if comp_interfaces:
        initial_user_parts.append(f"READ-ONLY IMPORTED COMPONENT PROPS & SIGNATURES:\n```ts\n{comp_interfaces}\n```")
    if data_contracts:
        initial_user_parts.append(f"READ-ONLY PROJECT DATA/TYPE DEFINITIONS:\n```ts\n{data_contracts[:3500]}\n```")

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(initial_user_parts)},
    ]

    turns_used = 0
    runtime_fixed_attempted = False

    for turn in range(1, max_turns + 1):
        turns_used = turn
        turn_out = _invoke_repair_turn(messages)
        if not turn_out:
            print(f"[repair_agent:{context_label}] Turn {turn}: all model candidates failed.")
            break

        print(f"  [repair_agent turn {turn}/{max_turns}] diagnosis='{turn_out.diagnosis[:110]}' | ops={len(turn_out.operations)}")
        if not turn_out.operations:
            if best_gate["ok"] and (not runtime_error or runtime_fixed_attempted):
                break
            if turn < max_turns:
                messages.append({
                    "role": "assistant",
                    "content": json.dumps({"diagnosis": turn_out.diagnosis, "operations": []}),
                })
                messages.append({
                    "role": "user",
                    "content": (
                        "You returned 0 operations while blocking errors still remain:\n"
                        f"{best_gate['formatted_report']}\n\n"
                        "You MUST emit the exact `edit_file` (or `read_file`) operation(s) in `operations` now."
                    ),
                })
                continue
            break

        obs_lines: list[str] = []
        mutated_this_turn = False
        requested_finish = False
        candidate_files = copy.deepcopy(working_files)

        for op in turn_out.operations:
            act = op.action
            fp = (op.path or "").strip().lstrip("./").lstrip("/")

            if act == "finish":
                requested_finish = True
                continue

            if act == "read_file":
                content = _load_vfs_file(candidate_files, fp)
                if content is None:
                    obs_lines.append(f"[read_file {fp}] ERROR: File not found. Available: {sorted(candidate_files.keys())}")
                else:
                    sliced = _read_numbered_slice(content, op.start_line, op.end_line)
                    obs_lines.append(f"[read_file {fp} L{op.start_line}-L{op.end_line} (total {len(content.splitlines())} lines)]:\n{sliced[:4500]}")

            elif act == "edit_file":
                if fp in _PROTECTED_FILES:
                    obs_lines.append(f"[edit_file {fp}] REJECTED: {fp} is a protected runtime file. Fix the calling file instead.")
                    continue
                cur = candidate_files.get(fp)
                if cur is None:
                    obs_lines.append(f"[edit_file {fp}] ERROR: File does not exist in VFS.")
                    continue
                if not op.old_str or op.old_str not in cur:
                    obs_lines.append(
                        f"[edit_file {fp}] ERROR: `old_str` did not match verbatim. Call `read_file` on {fp} to inspect exact lines."
                    )
                    continue
                candidate_files[fp] = cur.replace(op.old_str, op.new_str, 1)
                mutated_this_turn = True
                modified_files.add(fp)
                runtime_fixed_attempted = True
                repairs_log.append(f"Turn {turn}: edited {fp}")
                obs_lines.append(f"[edit_file {fp}] OK: Applied surgical patch.")

            elif act == "write_file":
                if fp in _PROTECTED_FILES:
                    obs_lines.append(f"[write_file {fp}] REJECTED: {fp} is a protected runtime file. Fix the calling file instead.")
                    continue
                new_code = (op.content or "").strip()
                existing = candidate_files.get(fp, "")
                if existing and len(existing) > 400 and len(new_code) < len(existing) * 0.45:
                    obs_lines.append(
                        f"[write_file {fp}] REJECTED: New content ({len(new_code)} chars) looks truncated vs original ({len(existing)} chars). Use `edit_file` instead."
                    )
                    continue
                if not new_code:
                    obs_lines.append(f"[write_file {fp}] REJECTED: Empty content.")
                    continue
                candidate_files[fp] = new_code
                mutated_this_turn = True
                modified_files.add(fp)
                runtime_fixed_attempted = True
                repairs_log.append(f"Turn {turn}: rewrote {fp}")
                obs_lines.append(f"[write_file {fp}] OK: Wrote {len(new_code)} chars.")

        if mutated_this_turn:
            # Re-run deterministic $0 pre-flight + real compiler gate
            candidate_files, post_pre = validate_and_autofix_vfs(candidate_files)
            gate = run_compiler_gate(candidate_files, dependencies=dependencies, run_vite=True)
            score = _error_score(gate)
            working_files = candidate_files

            if score <= best_score or (runtime_error and gate["ok"] and runtime_fixed_attempted):
                best_files = copy.deepcopy(candidate_files)
                best_gate = gate
                best_score = score

            obs_lines.append(f"[run_compiler_check] {gate['formatted_report']}")
            print(
                f"  [repair_agent turn {turn}] compiler_check: ok={gate['ok']} "
                f"(tsc_errors={gate['tsc_error_count']}, vite_ok={gate['vite_ok']})"
            )

            if gate["ok"] and (not runtime_error or runtime_fixed_attempted):
                elapsed_s = round(time.perf_counter() - t0, 2)
                print(f"[repair_agent:{context_label}] RESOLVED all compiler/runtime issues in {turn} turn(s) ({elapsed_s}s)!")
                return {
                    "ok": True,
                    "files": best_files,
                    "gate": best_gate,
                    "turns_used": turns_used,
                    "repairs_log": repairs_log,
                    "modified_files": sorted(modified_files),
                }

        if requested_finish and best_gate["ok"] and (not runtime_error or runtime_fixed_attempted):
            break

        # Keep conversation window compact while preserving Turn 1 diagnosis + latest observation
        messages.append({
            "role": "assistant",
            "content": json.dumps({"diagnosis": turn_out.diagnosis, "ops_count": len(turn_out.operations)}),
        })
        messages.append({
            "role": "user",
            "content": (
                f"Turn {turn}/{max_turns} Tool Results:\n" + "\n\n".join(obs_lines) +
                ("\n\nApply the remaining fixes now." if turn < max_turns else "")
            ),
        })
        if len(messages) > 8:
            messages = [messages[0], messages[1], *messages[-4:]]

    elapsed_s = round(time.perf_counter() - t0, 2)
    print(
        f"[repair_agent:{context_label}] Finished after {turns_used} turn(s) ({elapsed_s}s): "
        f"ok={best_gate['ok']} (tsc_errors={best_gate['tsc_error_count']}, vite_ok={best_gate['vite_ok']})"
    )
    return {
        "ok": bool(best_gate["ok"]),
        "files": best_files,
        "gate": best_gate,
        "turns_used": turns_used,
        "repairs_log": repairs_log,
        "modified_files": sorted(modified_files),
    }
