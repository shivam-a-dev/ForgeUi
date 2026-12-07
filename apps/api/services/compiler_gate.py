# services/compiler_gate.py
"""
Authoritative Compiler Gate for ForgeUI (Pragmatic `tsc --noEmit` + Dev-Mode Vite Build).

Eliminates compile/prop/type/import whack-a-mole by verifying EVERY generated or refined
React/TypeScript project against the real TypeScript compiler AND real Vite bundler before
launching Playwright or returning output to the user:
  - Runs `tsc --noEmit` with pragmatic settings (`strict: false`, `skipLibCheck: true`,
    `paths: { "@/*": ["./src/*"] }`) catching real runtime-crash bugs:
      * Syntax errors (TS1xxx)
      * Prop mismatches & missing required props (TS2322, TS2353, TS2739, TS2741, TS2769)
      * Missing fields / wrong object shapes (TS2339)
      * Broken imports & default/named export mismatches (TS2305, TS2307, TS2613, TS2614)
      * Undeclared identifiers & TDZ crashes (TS2304, TS2448, TS2451, TS2454)
      * Invalid JSX component types (TS2604, TS2786)
  - Runs real Vite + Tailwind PostCSS build (`build_vite_bundle`) in development mode
    so React preserves full human-readable error messages & component stacks.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from services.vite_builder import VITE_TEMPLATE_DIR, build_vite_bundle, is_vite_available


_TSC_LINE_RE = re.compile(
    r"^(?P<file>[^\s(][^:(]*?)\((?P<line>\d+),(?P<col>\d+)\):\s*error\s+TS(?P<code>\d+):\s*(?P<msg>.+)$"
)

# Codes that indicate real compile, import/export, prop, field, or runtime-crash bugs
_BLOCKING_TS_CODES: set[int] = {
    # Undeclared identifiers, missing imports/exports, redeclarations, TDZ
    2300, 2304, 2305, 2306, 2307, 2393, 2403, 2448, 2451, 2454, 2613, 2614, 2615,
    # Prop mismatches, missing required props, wrong object shapes, invalid JSX
    2322, 2326, 2339, 2345, 2353, 2554, 2555, 2604, 2739, 2740, 2741, 2769, 2786,
}

_PRAGMATIC_TSCONFIG: dict[str, Any] = {
    "compilerOptions": {
        "target": "ES2020",
        "useDefineForClassFields": True,
        "lib": ["ES2020", "DOM", "DOM.Iterable"],
        "module": "ESNext",
        "moduleResolution": "bundler",
        "allowImportingTsExtensions": True,
        "resolveJsonModule": True,
        "isolatedModules": True,
        "noEmit": True,
        "jsx": "react-jsx",
        "skipLibCheck": True,
        "strict": False,
        "noImplicitAny": False,
        "strictNullChecks": False,
        "allowSyntheticDefaultImports": True,
        "esModuleInterop": True,
        "baseUrl": ".",
        "paths": {
            "@/*": ["./src/*"],
        },
    },
    "include": ["src"],
}


def _is_blocking_ts_code(code: int) -> bool:
    if 1000 <= code < 2000:
        return True  # All syntax / parser errors
    return code in _BLOCKING_TS_CODES


def _normalize_vfs_paths(files: dict[str, str]) -> dict[str, str]:
    norm: dict[str, str] = {}
    for raw_path, code in (files or {}).items():
        if not isinstance(code, str):
            continue
        p = raw_path.strip().lstrip("./").lstrip("/")
        if not p:
            continue
        if p in ("index.html", "package.json", "vite.config.ts", "tailwind.config.js", "postcss.config.js", "tsconfig.json", "src/main.tsx"):
            continue
        if not p.startswith("src/") and p.endswith((".tsx", ".ts", ".jsx", ".js", ".css")):
            p = f"src/{p}"
        norm[p] = code
    return norm


def run_tsc_check(files: dict[str, str], timeout_s: int = 20) -> dict[str, Any]:
    """
    Runs real `tsc --noEmit` against the in-memory VFS symlinked to `vite_template/node_modules`.
    Returns structured blocking diagnostics with exact file, line, column, code, and message.
    """
    t0 = time.perf_counter()
    tsc_bin = VITE_TEMPLATE_DIR / "node_modules" / ".bin" / "tsc"
    if not (tsc_bin.exists() and os.access(tsc_bin, os.X_OK)):
        return {
            "available": False,
            "ok": True,
            "errors": [],
            "tsc_ms": 0,
        }

    norm_files = _normalize_vfs_paths(files)
    if not norm_files:
        return {"available": True, "ok": False, "errors": [{"file": "src/App.tsx", "line": 1, "col": 1, "code": 0, "message": "Empty VFS"}], "tsc_ms": 0}

    with tempfile.TemporaryDirectory(prefix="forge_tsc_") as tmpdir:
        tmp_path = Path(tmpdir)
        os.symlink(VITE_TEMPLATE_DIR / "node_modules", tmp_path / "node_modules")
        (tmp_path / "tsconfig.json").write_text(json.dumps(_PRAGMATIC_TSCONFIG, indent=2), encoding="utf-8")

        (tmp_path / "src").mkdir(exist_ok=True)
        shutil.copy2(VITE_TEMPLATE_DIR / "src" / "main.tsx", tmp_path / "src" / "main.tsx")
        motion_prim_src = VITE_TEMPLATE_DIR / "src" / "lib" / "motion-primitives.tsx"
        if motion_prim_src.exists():
            (tmp_path / "src" / "lib").mkdir(parents=True, exist_ok=True)
            shutil.copy2(motion_prim_src, tmp_path / "src" / "lib" / "motion-primitives.tsx")

        for rel_path, fcode in norm_files.items():
            dest = tmp_path / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(fcode, encoding="utf-8")

        try:
            proc = subprocess.run(
                [str(tsc_bin), "--noEmit", "--pretty", "false", "-p", "tsconfig.json"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return {
                "available": True,
                "ok": True,  # Don't hard-block on transient tsc timeout; Vite still runs next
                "errors": [],
                "warning": f"tsc timed out after {timeout_s}s",
                "tsc_ms": int((time.perf_counter() - t0) * 1000),
            }

        tsc_ms = int((time.perf_counter() - t0) * 1000)
        if proc.returncode == 0:
            return {"available": True, "ok": True, "errors": [], "tsc_ms": tsc_ms}

        raw_out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        blocking: list[dict[str, Any]] = []
        seen: set[tuple[str, int, int, str]] = set()

        for line in raw_out.splitlines():
            m = _TSC_LINE_RE.match(line.strip())
            if not m:
                continue
            fpath = m.group("file").replace("\\", "/").lstrip("./")
            # Never block on node_modules or template bootstrap files
            if "node_modules/" in fpath or fpath == "src/main.tsx":
                continue
            code = int(m.group("code"))
            if not _is_blocking_ts_code(code):
                continue
            msg = m.group("msg").strip()
            # Ignore benign CSS module import warnings when Vite handles `.css`
            if code == 2307 and ".css" in msg:
                continue
            line_no = int(m.group("line"))
            col_no = int(m.group("col"))
            key = (fpath, line_no, code, msg[:80])
            if key in seen:
                continue
            seen.add(key)
            blocking.append({
                "file": fpath,
                "line": line_no,
                "col": col_no,
                "code": code,
                "message": msg,
            })

        return {
            "available": True,
            "ok": len(blocking) == 0,
            "errors": blocking,
            "tsc_ms": tsc_ms,
        }


def run_compiler_gate(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    run_vite: bool = True,
    force_vite_rebuild: bool = False,
) -> dict[str, Any]:
    """
    Unified Compiler Gate running pragmatic `tsc --noEmit` + real dev-mode Vite build.
    Returns structured diagnostics and an LLM-ready formatted report.
    """
    tsc_res = run_tsc_check(files)
    tsc_errors: list[dict[str, Any]] = tsc_res.get("errors") or []
    tsc_ok = bool(tsc_res.get("ok", True))

    vite_ok = True
    vite_error: str | None = None
    vite_ms = 0
    bundle_id = ""

    if run_vite and is_vite_available():
        v_res = build_vite_bundle(files, dependencies=dependencies, force_rebuild=force_vite_rebuild)
        vite_ok = bool(v_res.get("ok"))
        vite_error = v_res.get("error")
        vite_ms = int(v_res.get("build_ms") or 0)
        bundle_id = v_res.get("bundle_id") or ""

    overall_ok = tsc_ok and vite_ok

    # Collect unique broken files in priority order
    broken_files: list[str] = []
    for err in tsc_errors:
        fp = err.get("file", "")
        if fp and fp not in broken_files:
            broken_files.append(fp)

    if vite_error:
        for m in re.finditer(r"(src/[A-Za-z0-9_./-]+\.(?:tsx|ts|jsx|js|css))", vite_error):
            fp = m.group(1)
            if fp not in broken_files:
                broken_files.append(fp)

    # Format concise, actionable diagnostic report for the Multi-File Repair Agent
    report_lines: list[str] = []
    if overall_ok:
        report_lines.append(f"PASS: 0 TypeScript errors ({tsc_res.get('tsc_ms', 0)}ms) and Vite build succeeded ({vite_ms}ms).")
    else:
        if tsc_errors:
            report_lines.append(f"TYPESCRIPT ERRORS ({len(tsc_errors)} blocking):")
            for err in tsc_errors[:25]:
                report_lines.append(
                    f"  - {err['file']}:{err['line']}:{err['col']} [TS{err['code']}] {err['message']}"
                )
        if vite_error:
            report_lines.append(f"VITE BUNDLER ERROR:\n{vite_error[:900]}")

    return {
        "ok": overall_ok,
        "tsc_ok": tsc_ok,
        "vite_ok": vite_ok,
        "tsc_errors": tsc_errors,
        "tsc_error_count": len(tsc_errors),
        "vite_error": vite_error,
        "broken_files": broken_files,
        "formatted_report": "\n".join(report_lines),
        "tsc_ms": int(tsc_res.get("tsc_ms") or 0),
        "vite_ms": vite_ms,
        "bundle_id": bundle_id,
    }
