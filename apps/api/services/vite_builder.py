# services/vite_builder.py
"""
Real Local Vite + Tailwind PostCSS Builder for ForgeUI.

Compiles generated multi-file React + TypeScript + Tailwind projects using a
warm pre-installed Vite template (`apps/api/vite_template/`):
  - Real Tailwind v3 PostCSS compilation (`@tailwind`, `@layer`, `@apply`, custom themes)
  - Real Vite / Rollup / esbuild bundling (~0.8-1.5s per build)
  - Content-addressed disk caching (`apps/api/vite_bundles/<sha16>/`) so Playwright Critic
    and the user's browser preview share the EXACT same compiled bundle with ~1ms cache hits
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any


API_ROOT = Path(__file__).resolve().parents[1]
VITE_TEMPLATE_DIR = API_ROOT / "vite_template"
VITE_BUNDLES_DIR = API_ROOT / "vite_bundles"
MAX_CACHED_BUNDLES = 40

_INSTALL_LOCK = threading.Lock()
_SAFE_PKG_RE = re.compile(r"^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*$")
_SKIP_PACKAGES = {"react", "react-dom", "react/jsx-runtime", "react-dom/client"}


def is_vite_available() -> bool:
    """Return True when the warm Vite template + node_modules binary is ready."""
    vite_bin = VITE_TEMPLATE_DIR / "node_modules" / ".bin" / "vite"
    return vite_bin.exists() and os.access(vite_bin, os.X_OK)


def _compute_bundle_id(files: dict[str, str], dependencies: dict[str, str] | None = None) -> str:
    h = hashlib.sha256()
    for path in sorted(files.keys()):
        h.update(path.encode("utf-8"))
        h.update(b"\0")
        h.update((files[path] or "").encode("utf-8"))
        h.update(b"\0")
    if dependencies:
        h.update(json.dumps(dependencies, sort_keys=True).encode("utf-8"))
    return h.hexdigest()[:16]


def _normalize_index_css(raw_css: str) -> str:
    """
    Ensure `@tailwind base/components/utilities;` exists for real PostCSS compilation,
    keep `@import` lines strictly at the top (CSS spec requirement), and prevent
    `height: 100%` on `html, body, #root` from breaking `window.scrollY` / `useScroll()`.
    """
    css = (raw_css or "").strip()
    import_lines: list[str] = []
    other_lines: list[str] = []
    for line in css.splitlines():
        if re.match(r"^\s*@import\b", line):
            import_lines.append(line)
        else:
            other_lines.append(line)

    body = "\n".join(other_lines)
    body = re.sub(
        r"(html\s*,\s*body\s*,\s*#root\s*\{[^}]*?)height\s*:\s*100%\s*;?",
        r"\1min-height: 100vh;",
        body,
        flags=re.IGNORECASE,
    )

    has_tw_base = bool(re.search(r"@tailwind\s+base\s*;", body))
    has_tw_comp = bool(re.search(r"@tailwind\s+components\s*;", body))
    has_tw_util = bool(re.search(r"@tailwind\s+utilities\s*;", body))

    directives: list[str] = []
    if not has_tw_base:
        directives.append("@tailwind base;")
    if not has_tw_comp:
        directives.append("@tailwind components;")
    if not has_tw_util:
        directives.append("@tailwind utilities;")

    parts: list[str] = []
    if import_lines:
        parts.append("\n".join(import_lines))
    if directives:
        parts.append("\n".join(directives))
    if body.strip():
        parts.append(body.strip())
    return "\n\n".join(parts) + "\n"


def _detect_missing_template_packages(files: dict[str, str]) -> list[str]:
    """Detect any bare npm imports used in generated files that are not yet installed in vite_template."""
    node_modules = VITE_TEMPLATE_DIR / "node_modules"
    missing: list[str] = []
    seen: set[str] = set()
    import_re = re.compile(r"""(?:import\s+[\s\S]*?\s+from\s+|import\s+)['"]([^'"./][^'"]*)['"]""")

    for path, code in files.items():
        if not path.endswith((".tsx", ".ts", ".jsx", ".js")) or not isinstance(code, str):
            continue
        for m in import_re.finditer(code):
            raw = m.group(1).strip()
            parts = raw.split("/")
            pkg = f"{parts[0]}/{parts[1]}" if raw.startswith("@") and len(parts) > 1 else parts[0]
            if not pkg or pkg in _SKIP_PACKAGES or pkg in seen:
                continue
            seen.add(pkg)
            if not _SAFE_PKG_RE.match(pkg):
                continue
            if not (node_modules / pkg).exists():
                missing.append(pkg)
    return missing


def _ensure_extra_packages(packages: list[str]) -> None:
    if not packages:
        return
    with _INSTALL_LOCK:
        still_missing = [p for p in packages if not (VITE_TEMPLATE_DIR / "node_modules" / p).exists()]
        if not still_missing:
            return
        print(f"[vite_builder] Installing extra dependency(s) into warm Vite template: {still_missing}")
        try:
            subprocess.run(
                ["npm", "install", "--no-audit", "--no-fund", "--save", *still_missing],
                cwd=str(VITE_TEMPLATE_DIR),
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
        except Exception as err:
            print(f"[vite_builder] Optional package install warning: {err}")


def _prune_old_bundles() -> None:
    if not VITE_BUNDLES_DIR.exists():
        return
    try:
        entries = [p for p in VITE_BUNDLES_DIR.iterdir() if p.is_dir()]
        if len(entries) <= MAX_CACHED_BUNDLES:
            return
        entries.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for old in entries[MAX_CACHED_BUNDLES:]:
            shutil.rmtree(old, ignore_errors=True)
    except Exception:
        pass


def _clean_vite_error(raw: str, tmpdir: str) -> str:
    text = (raw or "").replace(tmpdir + "/", "").replace(tmpdir, "")
    # Strip ANSI color codes
    text = re.sub(r"\x1b\[[0-9;]*m", "", text).strip()
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    # Keep the most actionable error lines
    important = [
        ln for ln in lines
        if not ln.startswith(("vite v", "transforming", "✓ ", "at ", "    at "))
    ]
    cleaned = "\n".join(important[:18]) if important else text[:1200]
    return cleaned[:1600]


def normalize_project_files(files: dict[str, str] | None) -> dict[str, str]:
    """
    Normalize generated file paths to `src/...`, apply `src/App.jsx` -> `src/App.tsx`
    fallback, strip template-managed root files, and normalize `src/index.css`.
    """
    norm_files: dict[str, str] = {}
    for raw_path, code in (files or {}).items():
        if not isinstance(code, str):
            continue
        p = raw_path.strip().lstrip("./").lstrip("/")
        if not p:
            continue
        if p in ("index.html", "package.json", "vite.config.ts", "tailwind.config.js", "postcss.config.js", "src/main.tsx"):
            continue
        if not p.startswith("src/") and p.endswith((".tsx", ".ts", ".jsx", ".js", ".css")):
            p = f"src/{p}"
        norm_files[p] = code

    if "src/App.tsx" not in norm_files:
        for alt in ("src/App.jsx", "src/App.js"):
            if alt in norm_files:
                norm_files["src/App.tsx"] = norm_files[alt]
                break

    if "src/App.tsx" in norm_files:
        norm_files["src/index.css"] = _normalize_index_css(norm_files.get("src/index.css", ""))
    return norm_files


def build_vite_bundle(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """
    Build a complete React + TypeScript + Tailwind production bundle using Vite.

    Returns:
      {
        "ok": bool,
        "bundle_id": str,
        "bundle_dir": str,
        "preview_path": str,   # relative API route '/api/v1/vite-preview/bundle/<id>/index.html'
        "error": str | None,
        "build_ms": int,
        "cached": bool,
      }
    """
    t0 = time.time()
    if not is_vite_available():
        return {
            "ok": False,
            "bundle_id": "",
            "bundle_dir": "",
            "preview_path": "",
            "error": "Warm Vite template is not installed at apps/api/vite_template/node_modules.",
            "build_ms": 0,
            "cached": False,
        }

    norm_files = normalize_project_files(files)

    if "src/App.tsx" not in norm_files:
        return {
            "ok": False,
            "bundle_id": "",
            "bundle_dir": "",
            "preview_path": "",
            "error": "Missing entry file src/App.tsx",
            "build_ms": int((time.time() - t0) * 1000),
            "cached": False,
        }

    bundle_id = _compute_bundle_id(norm_files, dependencies)
    VITE_BUNDLES_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = VITE_BUNDLES_DIR / bundle_id
    preview_path = f"/api/v1/vite-preview/bundle/{bundle_id}/index.html"

    # Instant disk cache hit (~1ms)
    if not force_rebuild and (target_dir / "index.html").exists():
        try:
            target_dir.touch()
        except Exception:
            pass
        return {
            "ok": True,
            "bundle_id": bundle_id,
            "bundle_dir": str(target_dir),
            "preview_path": preview_path,
            "error": None,
            "build_ms": int((time.time() - t0) * 1000),
            "cached": True,
        }

    # Auto-install any missing extra bare packages before compiling
    missing_pkgs = _detect_missing_template_packages(norm_files)
    if missing_pkgs:
        _ensure_extra_packages(missing_pkgs)

    with tempfile.TemporaryDirectory(prefix="forge_vite_ws_") as tmpdir:
        tmp_path = Path(tmpdir)
        # Copy template config & entry files, symlink warm node_modules
        for cfg in ("package.json", "vite.config.ts", "tailwind.config.js", "postcss.config.js", "tsconfig.json", "index.html"):
            shutil.copy2(VITE_TEMPLATE_DIR / cfg, tmp_path / cfg)
        os.symlink(VITE_TEMPLATE_DIR / "node_modules", tmp_path / "node_modules")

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

        vite_bin = str(VITE_TEMPLATE_DIR / "node_modules" / ".bin" / "vite")
        try:
            proc = subprocess.run(
                [vite_bin, "build", "--mode", "development", "--base", "./"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=35,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "bundle_id": bundle_id,
                "bundle_dir": "",
                "preview_path": "",
                "error": "Vite build timed out after 35s.",
                "build_ms": int((time.time() - t0) * 1000),
                "cached": False,
            }

        build_ms = int((time.time() - t0) * 1000)
        if proc.returncode != 0:
            err_msg = _clean_vite_error(proc.stderr or proc.stdout, tmpdir)
            print(f"[vite_builder] Build failed ({build_ms}ms): {err_msg[:260]}")
            return {
                "ok": False,
                "bundle_id": bundle_id,
                "bundle_dir": "",
                "preview_path": "",
                "error": err_msg or "Vite build failed with unknown error.",
                "build_ms": build_ms,
                "cached": False,
            }

        dist_dir = tmp_path / "dist"
        if not (dist_dir / "index.html").exists():
            return {
                "ok": False,
                "bundle_id": bundle_id,
                "bundle_dir": "",
                "preview_path": "",
                "error": "Vite build completed without producing dist/index.html.",
                "build_ms": build_ms,
                "cached": False,
            }

        # Atomically place built bundle into cache directory
        staging = VITE_BUNDLES_DIR / f".tmp_{bundle_id}_{os.getpid()}"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(dist_dir, staging)
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        os.replace(staging, target_dir)
        _prune_old_bundles()

        print(f"[vite_builder] Built real Vite + Tailwind bundle {bundle_id} in {build_ms}ms.")
        return {
            "ok": True,
            "bundle_id": bundle_id,
            "bundle_dir": str(target_dir),
            "preview_path": preview_path,
            "error": None,
            "build_ms": build_ms,
            "cached": False,
        }
