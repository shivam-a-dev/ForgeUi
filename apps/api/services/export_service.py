# services/export_service.py
"""
Project Export Builders for ForgeUI.

Generates:
1. Full runnable Vite + React + TypeScript + Tailwind ZIP repository (`build_project_zip_bytes`).
2. Self-contained single-file Standalone HTML bundle (`build_standalone_html_bytes`) with
   all compiled CSS & ESM JS inlined so it runs directly on `file://` or any static host.
"""

from __future__ import annotations

import html
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from services.ast_validator import (
    heal_disallowed_package_imports,
    heal_esm_exports_and_imports,
    heal_missing_relative_imports,
)
from services.vite_builder import (
    VITE_TEMPLATE_DIR,
    _detect_missing_template_packages,
    build_vite_bundle,
    normalize_project_files,
)

_ROOT_CONFIG_FILES = (
    "vite.config.ts",
    "tailwind.config.js",
    "postcss.config.js",
    "tsconfig.json",
)

_STYLE_LINK_RE = re.compile(
    r'<link\b(?=[^>]*\brel=["\']stylesheet["\'])[^>]*\bhref=["\']([^"\']+)["\'][^>]*>',
    re.IGNORECASE,
)
_MODULE_PRELOAD_RE = re.compile(
    r'<link\b(?=[^>]*\brel=["\']modulepreload["\'])[^>]*>\s*',
    re.IGNORECASE,
)
_MODULE_SCRIPT_RE = re.compile(
    r'<script\b(?=[^>]*\btype=["\']module["\'])[^>]*\bsrc=["\']([^"\']+)["\'][^>]*>\s*</script>',
    re.IGNORECASE,
)
_TITLE_TAG_RE = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)


def slugify_project_filename(title: str | None, fallback: str = "forgeui-app") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "").strip().lower()).strip("-")[:48]
    return slug or fallback


def _heal_files_for_bundle(files: dict[str, str], dependencies: dict[str, str] | None) -> dict[str, Any]:
    res = build_vite_bundle(files, dependencies)
    if not res.get("ok") and res.get("error"):
        healed, r1 = heal_disallowed_package_imports(files)
        healed, r2 = heal_missing_relative_imports(healed)
        healed, r3 = heal_esm_exports_and_imports(healed)
        if len(r1) + len(r2) + len(r3) > 0:
            res = build_vite_bundle(healed, dependencies)
    return res


def _build_export_package_json(
    norm_files: dict[str, str],
    dependencies: dict[str, str] | None,
    project_title: str,
) -> str:
    pkg_path = VITE_TEMPLATE_DIR / "package.json"
    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))

    pkg_data["name"] = slugify_project_filename(project_title)
    pkg_data["scripts"] = {
        "dev": "vite",
        "build": "tsc --noEmit && vite build",
        "preview": "vite preview",
    }

    merged_deps: dict[str, str] = dict(pkg_data.get("dependencies") or {})
    dev_deps: dict[str, str] = dict(pkg_data.get("devDependencies") or {})

    for dep_name, dep_ver in (dependencies or {}).items():
        clean_name = str(dep_name or "").strip()
        if not clean_name or clean_name in dev_deps or clean_name in merged_deps:
            continue
        merged_deps[clean_name] = str(dep_ver or "latest")

    for extra_pkg in _detect_missing_template_packages(norm_files):
        if extra_pkg not in merged_deps and extra_pkg not in dev_deps:
            merged_deps[extra_pkg] = "latest"

    pkg_data["dependencies"] = dict(sorted(merged_deps.items()))
    return json.dumps(pkg_data, indent=2) + "\n"


def _apply_html_title(raw_html: str, title: str) -> str:
    safe_title = html.escape(title.strip() or "ForgeUI App")
    if _TITLE_TAG_RE.search(raw_html):
        return _TITLE_TAG_RE.sub(lambda _: f"<title>{safe_title}</title>", raw_html, count=1)
    return raw_html


def build_project_repo_files(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    project_title: str = "ForgeUI Prototype",
) -> dict[str, str]:
    """
    Produces the complete runnable Vite + React + TypeScript + Tailwind file map
    shared identically by ZIP Export and GitHub Repository Sync.
    """
    norm_files = normalize_project_files(files)
    if "src/App.tsx" not in norm_files:
        raise ValueError("Missing entry file src/App.tsx in project.")

    clean_title = (project_title or "ForgeUI Prototype").strip() or "ForgeUI Prototype"
    repo_files: dict[str, str] = {}

    repo_files["package.json"] = _build_export_package_json(norm_files, dependencies, clean_title)

    index_html = (VITE_TEMPLATE_DIR / "index.html").read_text(encoding="utf-8")
    repo_files["index.html"] = _apply_html_title(index_html, clean_title)

    for cfg in _ROOT_CONFIG_FILES:
        cfg_path = VITE_TEMPLATE_DIR / cfg
        if cfg_path.exists():
            repo_files[cfg] = cfg_path.read_text(encoding="utf-8")

    main_tsx = VITE_TEMPLATE_DIR / "src" / "main.tsx"
    if main_tsx.exists():
        repo_files["src/main.tsx"] = main_tsx.read_text(encoding="utf-8")

    motion_prim = VITE_TEMPLATE_DIR / "src" / "lib" / "motion-primitives.tsx"
    if motion_prim.exists() and "src/lib/motion-primitives.tsx" not in norm_files:
        repo_files["src/lib/motion-primitives.tsx"] = motion_prim.read_text(encoding="utf-8")

    if "src/vite-env.d.ts" not in norm_files:
        repo_files["src/vite-env.d.ts"] = '/// <reference types="vite/client" />\n'

    repo_files["README.md"] = (
        f"# {clean_title}\n\n"
        "Generated & synced with **ForgeUI** (Vite + React + TypeScript + Tailwind CSS).\n\n"
        "## Run Locally\n\n"
        "```bash\n"
        "npm install\n"
        "npm run dev\n"
        "```\n\n"
        "## Production Build\n\n"
        "```bash\n"
        "npm run build\n"
        "npm run preview\n"
        "```\n"
    )

    for rel_path in sorted(norm_files.keys()):
        repo_files[rel_path.lstrip("/")] = norm_files[rel_path]

    return repo_files


def build_project_zip_bytes(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    project_title: str = "ForgeUI Prototype",
) -> bytes:
    """
    Packages a complete, self-contained runnable Vite + React + TypeScript + Tailwind
    repository as an in-memory `.zip` archive.
    """
    clean_title = (project_title or "ForgeUI Prototype").strip() or "ForgeUI Prototype"
    root_folder = slugify_project_filename(clean_title)
    repo_files = build_project_repo_files(files, dependencies, clean_title)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path, content in repo_files.items():
            zf.writestr(f"{root_folder}/{rel_path}", content)

    return buf.getvalue()


def _resolve_bundle_asset(bundle_dir: Path, raw_href: str) -> Path | None:
    clean_rel = (raw_href or "").split("?")[0].split("#")[0].strip().lstrip("./").lstrip("/")
    if not clean_rel:
        return None
    candidate = (bundle_dir / clean_rel).resolve()
    if bundle_dir.resolve() not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def build_standalone_html_bytes(
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    project_title: str = "ForgeUI Prototype",
) -> bytes:
    """
    Compiles the project via Vite and inlines compiled CSS + ESM JavaScript into a
    single standalone `.html` file that runs directly in any modern browser.
    """
    if not files:
        raise ValueError("No generated files found to export.")

    build_res = _heal_files_for_bundle(files, dependencies)
    if not build_res.get("ok") or not build_res.get("bundle_dir"):
        raise RuntimeError(build_res.get("error") or "Could not compile standalone HTML bundle.")

    bundle_dir = Path(build_res["bundle_dir"])
    index_path = bundle_dir / "index.html"
    if not index_path.is_file():
        raise RuntimeError("Compiled Vite bundle index.html is missing.")

    raw_html = index_path.read_text(encoding="utf-8")
    clean_title = (project_title or "ForgeUI Prototype").strip() or "ForgeUI Prototype"
    raw_html = _apply_html_title(raw_html, clean_title)
    raw_html = _MODULE_PRELOAD_RE.sub("", raw_html)

    def _inline_css(match: re.Match[str]) -> str:
        href = match.group(1)
        asset_path = _resolve_bundle_asset(bundle_dir, href)
        if not asset_path:
            return match.group(0)
        css_text = asset_path.read_text(encoding="utf-8")
        css_text = re.sub(r"\n?/\*#\s*sourceMappingURL=.*?\*/\s*$", "", css_text, flags=re.DOTALL)
        css_text = re.sub(r"(?i)</(style)", r"<\/\1", css_text)
        return f"<style>\n{css_text}\n</style>"

    def _inline_js(match: re.Match[str]) -> str:
        src = match.group(1)
        asset_path = _resolve_bundle_asset(bundle_dir, src)
        if not asset_path:
            return match.group(0)
        js_text = asset_path.read_text(encoding="utf-8")
        # Strip Vite's huge inline data-URI sourcemap so the standalone file stays compact
        js_text = re.sub(r"\n?//#\s*sourceMappingURL=data:[^\n]*\s*$", "", js_text)
        js_text = re.sub(r"(?i)</(script)", r"<\/\1", js_text)
        return f'<script type="module">\n{js_text}\n</script>'

    standalone_html = _STYLE_LINK_RE.sub(_inline_css, raw_html)
    standalone_html = _MODULE_SCRIPT_RE.sub(_inline_js, standalone_html)
    return standalone_html.encode("utf-8")
