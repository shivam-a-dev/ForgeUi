# api/routes/vite_preview.py
"""
Unified Vite + Tailwind Preview Endpoints for ForgeUI.

Serves the exact same compiled Vite production bundles audited by Playwright Critic
directly into the workspace preview iframe (zero Sandpack / Tailwind CDN drift).
"""

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from services.ast_validator import (
    heal_disallowed_package_imports,
    heal_esm_exports_and_imports,
    heal_missing_relative_imports,
)
from services.vite_builder import VITE_BUNDLES_DIR, build_vite_bundle

router = APIRouter()


class ViteBuildRequest(BaseModel):
    files: dict[str, str] = Field(default_factory=dict)
    reactCode: str | None = None
    dependencies: dict[str, str] = Field(default_factory=dict)
    projectId: str | None = None


@router.post("/vite-preview/build")
def build_preview_bundle(req: ViteBuildRequest) -> dict[str, Any]:
    files = dict(req.files or {})
    if not files and req.reactCode:
        files = {"src/App.tsx": req.reactCode}
    if not files:
        raise HTTPException(status_code=400, detail="Missing generated files or reactCode.")

    res = build_vite_bundle(files, req.dependencies)
    if not res["ok"] and res.get("error"):
        healed, pkg_repairs = heal_disallowed_package_imports(files)
        healed, imp_repairs = heal_missing_relative_imports(healed)
        healed, esm_repairs = heal_esm_exports_and_imports(healed)
        total_repairs = len(pkg_repairs) + len(imp_repairs) + len(esm_repairs)
        if total_repairs:
            print(f"[vite_preview] Auto-healed {total_repairs} package/import/export issue(s) before retry.")
            res = build_vite_bundle(healed, req.dependencies)
    return {
        "ok": res["ok"],
        "bundleId": res["bundle_id"],
        "previewPath": res["preview_path"],
        "error": res["error"],
        "buildMs": res["build_ms"],
        "cached": res["cached"],
    }


@router.get("/vite-preview/bundle/{bundle_id}/{asset_path:path}")
def serve_preview_asset(bundle_id: str, asset_path: str = "index.html"):
    if not bundle_id.isalnum() or len(bundle_id) > 32:
        raise HTTPException(status_code=400, detail="Invalid bundle ID.")

    bundle_root = (VITE_BUNDLES_DIR / bundle_id).resolve()
    if not bundle_root.exists() or not bundle_root.is_dir():
        raise HTTPException(status_code=404, detail="Preview bundle not found or expired.")

    clean_asset = (asset_path or "index.html").lstrip("/")
    target_file = (bundle_root / clean_asset).resolve()
    # Guard against path traversal
    if bundle_root not in target_file.parents and target_file != bundle_root:
        raise HTTPException(status_code=403, detail="Forbidden asset path.")

    if not target_file.exists() or not target_file.is_file():
        # SPA fallback to index.html
        target_file = bundle_root / "index.html"
        if not target_file.exists():
            raise HTTPException(status_code=404, detail="Bundle index.html missing.")

    media_type, _ = mimetypes.guess_type(str(target_file))
    if target_file.suffix == ".js":
        media_type = "application/javascript"
    elif target_file.suffix == ".css":
        media_type = "text/css"
    elif target_file.suffix == ".html":
        media_type = "text/html; charset=utf-8"

    headers = {
        "Cache-Control": "no-cache" if target_file.name == "index.html" else "public, max-age=31536000, immutable",
    }
    return FileResponse(path=str(target_file), media_type=media_type, headers=headers)
