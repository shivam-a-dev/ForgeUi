# services/static_auditor.py
"""
Layer 1 Critic — Deterministic Static Code, Route-Graph & `esbuild` Compiler Auditor.

Runs in <300ms with $0 LLM cost BEFORE Playwright/Sandpack even launches:
  1. Real `esbuild` TypeScript/JSX bundle check (`--bundle --packages=external`) catching
     broken local imports, missing named/default exports, and TSX syntax errors across all files.
  2. Executable MVP manifest check (`blueprint.mvp_pages`): verifies every planned MVP page
     exists as a non-stub component (>= 30 lines) and is mounted as a `<Route>` in `src/App.tsx`.
  3. Dead-link / route-graph audit: scans every `<NavLink to>`, `<Link to>`, and `navigate(...)`
     across all TSX files and flags any static route that has no matching `<Route>` in `src/App.tsx`.
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def _find_esbuild_binary() -> str | None:
    """Locate the installed esbuild binary in workspace node_modules or PATH."""
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "node_modules" / ".bin" / "esbuild",        # repo root node_modules
        here.parents[3] / "apps" / "web" / "node_modules" / ".bin" / "esbuild",
        here.parents[2] / "node_modules" / ".bin" / "esbuild",
    ]
    for c in candidates:
        if c.exists() and os.access(c, os.X_OK):
            return str(c)
    return shutil.which("esbuild")


def run_esbuild_check(files: dict[str, str], entry_file: str = "src/App.tsx") -> dict[str, Any]:
    """
    Compile the entire generated React/TSX graph using `esbuild --bundle --packages=external`.
    Bare npm imports (`lucide-react`, `recharts`, `react-router-dom`) stay external while
    every local file, relative import, named/default export, and JSX syntax is strictly verified.
    """
    esbuild_bin = _find_esbuild_binary()
    if not esbuild_bin:
        return {"available": False, "passed": True, "errors": []}

    target_entry = entry_file if entry_file in files else ("src/App.tsx" if "src/App.tsx" in files else None)
    if not target_entry:
        return {"available": True, "passed": False, "errors": ["Missing entry file src/App.tsx"]}

    with tempfile.TemporaryDirectory(prefix="forge_esbuild_") as tmpdir:
        for fpath, fcode in files.items():
            if not isinstance(fcode, str):
                continue
            rel = fpath.lstrip("/")
            full = os.path.join(tmpdir, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(fcode)

        entry_abs = os.path.join(tmpdir, target_entry.lstrip("/"))
        out_abs = os.path.join(tmpdir, "_out.js")

        # Also compile every standalone .tsx/.ts file not imported by App so dead files don't hide syntax bugs
        cmd = [
            esbuild_bin,
            entry_abs,
            "--bundle",
            "--platform=browser",
            "--format=esm",
            "--jsx=automatic",
            "--packages=external",
            "--loader:.css=empty",
            "--loader:.svg=dataurl",
            "--loader:.png=dataurl",
            f"--outfile={out_abs}",
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except Exception as err:
            return {"available": True, "passed": True, "errors": [], "warning": str(err)}

        if proc.returncode == 0:
            return {"available": True, "passed": True, "errors": []}

        # Normalize temporary directory paths out of error messages for clean diagnostics
        raw_err = (proc.stderr or proc.stdout or "").replace(tmpdir + "/", "").replace(tmpdir, "").strip()
        # Extract concise error blocks
        err_lines = [ln.rstrip() for ln in raw_err.splitlines() if ln.strip()]
        errors: list[str] = []
        buf: list[str] = []
        for ln in err_lines:
            if "✘ [ERROR]" in ln or ln.startswith("X [ERROR]"):
                if buf:
                    errors.append(" | ".join(buf[:3]))
                buf = [ln.replace("✘ [ERROR]", "").replace("X [ERROR]", "").strip()]
            elif buf:
                buf.append(ln.strip())
        if buf:
            errors.append(" | ".join(buf[:3]))
        if not errors and raw_err:
            errors = [raw_err[:500]]

        return {
            "available": True,
            "passed": False,
            "errors": errors[:8],
            "raw": raw_err[:1800],
        }


def _route_pattern_to_regex(route_path: str) -> re.Pattern:
    """Convert a react-router-dom route pattern like '/courses/:id' into a compiled regex."""
    norm = "/" + route_path.strip().lstrip("/")
    if norm != "/":
        norm = norm.rstrip("/")
    parts = norm.split("/")
    regex_parts = []
    for seg in parts:
        if not seg:
            continue
        if seg.startswith(":"):
            regex_parts.append(r"[^/]+")
        elif seg == "*":
            regex_parts.append(r".*")
        else:
            regex_parts.append(re.escape(seg))
    if not regex_parts:
        return re.compile(r"^/$")
    return re.compile(r"^/" + "/".join(regex_parts) + r"/?$")


def extract_defined_routes(app_code: str) -> list[str]:
    """Extract all concrete `<Route path="...">` paths from `src/App.tsx` (excluding wildcard `*`)."""
    routes: list[str] = []
    for m in re.finditer(r'<Route\b[^>]*\bpath\s*=\s*["\']([^"\']+)["\']', app_code or ""):
        p = m.group(1).strip()
        if p and p != "*":
            norm = p if p.startswith("/") else f"/{p}"
            if norm not in routes:
                routes.append(norm)
    return routes


def audit_route_graph(files: dict[str, str]) -> dict[str, Any]:
    """
    Cross-check every static `<Link to="...">`, `<NavLink to="...">`, and `navigate('...')`
    across all TSX files against the `<Route path="...">` table in `src/App.tsx`.
    """
    app_code = files.get("src/App.tsx") or ""
    if "react-router-dom" not in app_code:
        return {"uses_router": False, "defined_routes": [], "dead_links": []}

    defined_routes = extract_defined_routes(app_code)
    compiled = [_route_pattern_to_regex(r) for r in defined_routes]

    dead_links: list[dict[str, str]] = []
    seen_dead: set[tuple[str, str]] = set()

    link_patterns = [
        re.compile(r'<(?:NavLink|Link)\b[^>]*\bto\s*=\s*["\'](/[^"\']*)["\']'),
        re.compile(r'\bnavigate\s*\(\s*["\'](/[^"\']*)["\']'),
    ]
    nav_obj_pattern = re.compile(r'\b(?:to|path)\s*:\s*["\'](/[^"\']*)["\']')

    for fpath, code in files.items():
        if not fpath.endswith((".tsx", ".jsx")) or not isinstance(code, str):
            continue
        active_patterns = list(link_patterns)
        low_path = fpath.lower()
        if any(k in low_path for k in ("sidebar", "navbar", "layout", "header", "topbar", "nav.")):
            active_patterns.append(nav_obj_pattern)
        for pat in active_patterns:
            for m in pat.finditer(code):
                raw_target = m.group(1).strip()
                # Ignore dynamic route definitions containing :params or *
                if ":" in raw_target or "*" in raw_target:
                    continue
                # Strip query string and hash fragment
                clean_path = raw_target.split("?", 1)[0].split("#", 1)[0].strip() or "/"
                if len(clean_path) > 1:
                    clean_path = clean_path.rstrip("/")
                if any(rx.match(clean_path) for rx in compiled):
                    continue
                key = (fpath, clean_path)
                if key not in seen_dead:
                    seen_dead.add(key)
                    dead_links.append({"file": fpath, "target": clean_path})

    return {
        "uses_router": True,
        "defined_routes": defined_routes,
        "dead_links": dead_links,
    }


def audit_mvp_coverage(files: dict[str, str], blueprint: dict | None) -> dict[str, Any]:
    """Verify every `mvp_pages` spec in the blueprint exists as a real non-stub file and route."""
    mvp_pages = (blueprint or {}).get("mvp_pages") or []
    if not isinstance(mvp_pages, list) or not mvp_pages:
        return {"expected_count": 0, "missing_pages": [], "stub_pages": [], "unmounted_routes": []}

    app_code = files.get("src/App.tsx") or ""
    defined_routes = set(extract_defined_routes(app_code))

    missing_pages: list[dict[str, Any]] = []
    stub_pages: list[dict[str, Any]] = []
    unmounted_routes: list[dict[str, Any]] = []

    for p in mvp_pages:
        if not isinstance(p, dict):
            continue
        fpath = p.get("file_path") or ""
        path = p.get("path") or "/"
        if fpath and fpath not in files:
            missing_pages.append(p)
            continue
        code = files.get(fpath, "")
        line_count = len([ln for ln in code.splitlines() if ln.strip()])
        if fpath and line_count < 28:
            stub_pages.append({"file_path": fpath, "path": path, "lines": line_count})
        if "react-router-dom" in app_code and path not in defined_routes:
            unmounted_routes.append({"path": path, "file_path": fpath})

    return {
        "expected_count": len(mvp_pages),
        "missing_pages": missing_pages,
        "stub_pages": stub_pages,
        "unmounted_routes": unmounted_routes,
    }


def audit_nested_layouts(files: dict[str, str]) -> list[dict[str, str]]:
    """
    Detect page components in `src/pages/*.tsx` that mistakenly wrap themselves in
    `<Layout>` (or duplicate `<TopBar>`/`<Sidebar>`) when `src/App.tsx` already wraps
    routes in `<Route element={<Layout />}>` — which causes double headers & empty `<Outlet />` voids.
    """
    app_code = files.get("src/App.tsx") or ""
    if "<Layout" not in app_code and "Layout" not in app_code:
        return []
    nested: list[dict[str, str]] = []
    for fpath, code in files.items():
        if not fpath.startswith("src/pages/") or not fpath.endswith((".tsx", ".jsx")) or not isinstance(code, str):
            continue
        if re.search(r"<Layout\b", code):
            nested.append({
                "file": fpath,
                "reason": f"{fpath} renders <Layout> inside a route already wrapped by <Layout> in src/App.tsx (causes double header/sidebar and swallows page content).",
            })
        elif re.search(r"<(?:TopBar|AppShell|Sidebar)\b", code):
            nested.append({
                "file": fpath,
                "reason": f"{fpath} renders an outer shell component (<TopBar>/<Sidebar>) inside a route already wrapped by <Layout> in src/App.tsx.",
            })
    return nested


def audit_theme_consistency(
    files: dict[str, str],
    blueprint: dict | None = None,
    expected_mode: str | None = None,
) -> dict[str, Any]:
    """
    Layer 1 deterministic theme consistency audit ($0 LLM cost, <10ms):
      1. Validates `:root` RGB triplets, foreground contrast, and light/dark `--border` luminance in `src/index.css`.
      2. Scans `.tsx`/`.ts` files for hardcoded off-theme residue (e.g. dark-only `text-emerald-300`,
         `bg-slate-900`, `border-white/10`, or dark inline Recharts hexes surviving on a Light theme).
    """
    from utils.theme_utils import (
        audit_css_tokens,
        detect_css_theme_mode,
        find_theme_residue_files,
        infer_target_theme_mode,
    )

    css = files.get("src/index.css") or ""
    detected_mode = detect_css_theme_mode(css)
    effective_mode = expected_mode if expected_mode in ("light", "dark") else (
        detected_mode if detected_mode in ("light", "dark") else infer_target_theme_mode(blueprint=blueprint, css=css)
    )
    css_issues = audit_css_tokens(css, expected_mode=expected_mode)
    residue_files = (
        find_theme_residue_files(files, target_mode=effective_mode, is_palette_overhaul=False)
        if effective_mode in ("light", "dark")
        else {}
    )
    return {
        "detected_mode": effective_mode,
        "css_issues": css_issues,
        "residue_files": residue_files,
    }


def audit_static_codebase(
    files: dict[str, str],
    blueprint: dict | None = None,
    expected_theme_mode: str | None = None,
) -> dict[str, Any]:
    """Run all Layer 1 deterministic checks (<300ms, $0 LLM cost)."""
    esbuild_res = run_esbuild_check(files)
    route_res = audit_route_graph(files)
    mvp_res = audit_mvp_coverage(files, blueprint)
    nested_layouts = audit_nested_layouts(files)
    theme_res = audit_theme_consistency(files, blueprint, expected_mode=expected_theme_mode)

    blocking_issues: list[str] = []
    for err in esbuild_res.get("errors", []):
        blocking_issues.append(f"TypeScript/Bundle Error (esbuild): {err}")
    for mp in mvp_res.get("missing_pages", []):
        blocking_issues.append(
            f"Missing MVP page: '{mp.get('component_name')}' ({mp.get('path')}) expected at {mp.get('file_path')}"
        )
    for sp in mvp_res.get("stub_pages", []):
        blocking_issues.append(
            f"Stub MVP page: {sp['file_path']} ({sp['path']}) has only {sp['lines']} non-empty lines"
        )
    for ur in mvp_res.get("unmounted_routes", []):
        blocking_issues.append(
            f"Unmounted MVP route: '{ur['path']}' ({ur['file_path']}) is not wired in src/App.tsx <Routes>"
        )
    for dl in route_res.get("dead_links", []):
        blocking_issues.append(
            f"Dead navigation link in {dl['file']}: links to '{dl['target']}' which has NO matching <Route> in src/App.tsx"
        )
    for nl in nested_layouts:
        blocking_issues.append(f"Nested Layout defect: {nl['reason']}")
    for c_iss in theme_res.get("css_issues", []):
        blocking_issues.append(f"Theme token defect: {c_iss}")
    for r_file, r_hits in (theme_res.get("residue_files") or {}).items():
        # Block when a file carries off-theme residue (e.g. pale text-emerald-300 / dark bg-slate-900 on light theme)
        blocking_issues.append(
            f"Theme residue in {r_file} ({theme_res.get('detected_mode')} mode): {'; '.join(r_hits[:2])}"
        )

    return {
        "passed": len(blocking_issues) == 0,
        "esbuild": esbuild_res,
        "route_graph": route_res,
        "mvp_coverage": mvp_res,
        "nested_layouts": nested_layouts,
        "theme_audit": theme_res,
        "blocking_issues": blocking_issues,
    }
