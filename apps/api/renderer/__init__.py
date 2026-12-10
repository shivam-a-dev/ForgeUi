# renderer/__init__.py
"""
ForgeUI Renderer Package

Modules:
    html_builder  — build_html(), clean_react_code() (fallback sandbox)
    dev_server    — SandboxServer (local HTTP context manager fallback)
    browser_agent — BrowserAgent (Playwright-based visual testing)

Public API:
    render_react_to_screenshot()  — Entry point used by graph.py's render_ui_node.
                                    Uses the frontend Sandpack preview by default,
                                    falling back to local HTML sandbox if unreachable.
"""

import os
import re
import httpx
from playwright.sync_api import sync_playwright

from config import get_settings
from .html_builder import build_html, clean_react_code
from .dev_server import SandboxServer
from .browser_agent import BrowserAgent
from .sandbox import (
    SandboxProvider,
    SandpackSandboxProvider,
    FallbackHtmlSandboxProvider,
    DockerSandboxProvider,
    get_sandbox_provider,
)

__all__ = [
    "clean_react_code",
    "build_html",
    "SandboxServer",
    "BrowserAgent",
    "SandboxProvider",
    "SandpackSandboxProvider",
    "FallbackHtmlSandboxProvider",
    "DockerSandboxProvider",
    "get_sandbox_provider",
    "render_react_to_screenshot",
]


def _get_supabase():
    """Lazy-init Supabase client (avoids import-time side effects)."""
    from supabase import create_client

    settings = get_settings()
    return create_client(
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value(),
    ), settings


def _detect_dependencies(files: dict, base_deps: dict | None = None) -> dict:
    """Auto-detect common npm packages from import statements in files."""
    import re
    deps = dict(base_deps or {})
    known_packages = {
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
    }
    # React internals that Sandpack bundles — never inject
    skip_packages = {"react", "react-dom", "react/jsx-runtime"}

    for code in files.values():
        if not isinstance(code, str):
            continue
        # 1. Match known packages via fast string check
        for pkg, version in known_packages.items():
            if pkg not in deps and (f"from '{pkg}'" in code or f'from "{pkg}"' in code or f"from '{pkg}/" in code or f'from "{pkg}/' in code):
                deps[pkg] = version
        # 2. Dynamic regex: detect ANY bare import not already covered
        for match in re.finditer(r"""(?:import\s+.*?from\s+|import\s+)['"]([^'"./][^'"]*)['"]""", code):
            raw = match.group(1)
            parts = raw.split("/")
            pkg_name = f"{parts[0]}/{parts[1]}" if raw.startswith("@") and len(parts) > 1 else parts[0]
            if pkg_name in skip_packages or pkg_name in deps:
                continue
            deps[pkg_name] = known_packages.get(pkg_name, "latest")
    if "recharts" in deps and "react-is" not in deps:
        deps["react-is"] = "^18.2.0"
    return deps


def _render_via_frontend(
    frontend_url: str,
    react_code: str,
    generated_files: dict | None = None,
    generated_dependencies: dict | None = None,
) -> dict:
    """
    POST files/code and dependencies to the frontend preview API, navigate Playwright
    to the headless Sandpack preview page, and collect visual evidence.
    """
    files = generated_files or {"src/App.tsx": react_code}
    dependencies = _detect_dependencies(files, generated_dependencies)

    payload: dict = {
        "files": files,
        "reactCode": react_code,
        "dependencies": dependencies,
    }

    api_url = f"{frontend_url.rstrip('/')}/api/preview"
    resp = httpx.post(api_url, json=payload, timeout=5.0)
    resp.raise_for_status()

    preview_id = resp.json().get("previewId")
    if not preview_id:
        raise ValueError("Frontend /api/preview did not return previewId")

    preview_url = f"{frontend_url.rstrip('/')}/preview-render/{preview_id}?headless=true"
    print(f"[renderer] Navigating Playwright to frontend preview: {preview_url} (deps: {list(dependencies.keys())})")

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        agent = BrowserAgent(page, output_dir="output")
        evidence = agent.run_full_audit(preview_url)
        browser.close()

    return evidence


def _render_via_local_sandbox(
    react_code: str,
    generated_files: dict | None = None,
) -> dict:
    """Fallback local HTML sandbox using html_builder + SandboxServer."""
    safe_code = clean_react_code(react_code)
    html = build_html(safe_code, generated_files=generated_files)

    with open("output/render.html", "w", encoding="utf-8") as f:
        f.write(html)

    with SandboxServer(html) as server:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            agent = BrowserAgent(page, output_dir="output")
            evidence = agent.run_full_audit(server.url)
            browser.close()

    return evidence


def render_react_to_screenshot(
    react_code: str,
    project_id: str = "default-project",
    generated_files: dict | None = None,
    generated_dependencies: dict | None = None,
    user_request: str = "",
    blueprint: dict | None = None,
    repair_instructions: str = "",
    is_revision: bool = False,
    verification_contract: dict | None = None,
    motion_ir: dict | None = None,
) -> dict:
    """
    Render React code, run a full visual audit with BrowserAgent,
    and upload results to Supabase.

    Tries frontend Sandpack preview first. If the frontend server is unreachable,
    gracefully falls back to the local HTML sandbox.

    When user_request/blueprint/repair_instructions are provided, uses the
    LLM-driven QA agent for context-aware testing instead of the static audit.

    Returns:
        {
            "local_path":       str,   # primary screenshot path
            "signed_url":       str,   # Supabase signed URL (if uploaded)
            "visual_evidence":  dict,  # multi-screenshot audit results
        }

    Raises RuntimeError if the component fails to render (caught by
    graph.py's render_ui_node and fed into the repair loop).
    """
    safe_pid = re.sub(r"[^a-zA-Z0-9_-]+", "", (project_id or "default"))[:24] or "default"
    run_output_dir = os.path.join("output", safe_pid)
    os.makedirs(run_output_dir, exist_ok=True)
    settings = get_settings()

    files = generated_files or {"src/App.tsx": react_code}
    provider = get_sandbox_provider(project_id=project_id, output_dir=run_output_dir)

    evidence = None
    vite_compile_error = None
    # ── 1. Execute via Configured Sandbox Provider ─────────────────
    try:
        with provider as sandbox:
            sandbox.write_files(files, generated_dependencies)
            sandbox.start()
            audit_kwargs = dict(
                max_clicks=6,
                user_request=user_request,
                blueprint=blueprint,
                repair_instructions=repair_instructions,
                is_revision=is_revision,
                verification_contract=verification_contract,
            )
            if type(sandbox).__name__ == "ViteSandboxProvider":
                audit_kwargs["motion_ir"] = motion_ir
            evidence = sandbox.audit(**audit_kwargs)
    except Exception as sandbox_err:
        err_msg = str(sandbox_err)
        if "Vite compile error:" in err_msg:
            # Real TypeScript/Vite build error: surface immediately to syntax_fixer (never mask with FallbackHtml!)
            vite_compile_error = err_msg.replace("Vite compile error:", "").strip()
            print(f"[renderer] Vite compile error detected: {vite_compile_error[:240]}")
            evidence = {
                "render_error": vite_compile_error,
                "screenshots": [],
                "dom_reports": [],
                "console_errors": [vite_compile_error],
                "nav_links_found": 0,
            }
        else:
            print(
                f"[renderer] Primary sandbox '{type(provider).__name__}' failed: {sandbox_err}. "
                f"Falling back to FallbackHtmlSandboxProvider."
            )

    # ── 2. Fallback to Local In-Memory HTML Sandbox ────────────────
    # Check if primary sandbox failed completely or returned a harness/bundler error
    is_harness_failure = False
    if evidence and evidence.get("render_error"):
        err = str(evidence["render_error"]).lower()
        if any(h in err for h in ["/src/index.js", "/index.js", "timed out", "sandpack render error", "preview session", "could not find module in path"]):
            is_harness_failure = True
            print(f"[renderer] Primary sandbox reported harness/bundler failure: {evidence['render_error']}. Falling back to FallbackHtmlSandboxProvider...")

    if evidence is None or is_harness_failure:
        fallback = FallbackHtmlSandboxProvider(project_id=project_id, output_dir=run_output_dir)
        try:
            with fallback as sandbox:
                sandbox.write_files(files, generated_dependencies)
                sandbox.start()
                fallback_evidence = sandbox.audit(
                    max_clicks=5,
                    user_request=user_request,
                    blueprint=blueprint,
                    repair_instructions=repair_instructions,
                    is_revision=is_revision,
                    verification_contract=verification_contract,
                )
                if fallback_evidence and (evidence is None or not fallback_evidence.get("render_error")):
                    evidence = fallback_evidence
                    print("[renderer] FallbackHtmlSandboxProvider successfully salvaged render!")
                elif evidence is None:
                    evidence = fallback_evidence
        except Exception as fb_err:
            print(f"[renderer] FallbackHtmlSandboxProvider failed: {fb_err}")

    render_error = evidence.get("render_error")
    if render_error and "Cannot assign to read only property 'message' of object '" in str(render_error):
        match = re.search(r"Cannot assign to read only property 'message' of object '([\s\S]*?)'(?:\s|$)", str(render_error))
        if match:
            render_error = match.group(1).strip()
            evidence["render_error"] = render_error

    # ── 3. Upload to Supabase ─────────────────────────────────────
    signed_url = None
    local_path = os.path.join(run_output_dir, "screenshot.png")
    primary = evidence["screenshots"][0] if evidence.get("screenshots") else None
    if primary:
        local_path = primary["path"]

    try:
        supabase, _ = _get_supabase()

        if primary:
            cloud_path = f"projects/{project_id}/screenshots/screenshot.png"
            with open(local_path, "rb") as f:
                supabase.storage.from_(settings.supabase_bucket).upload(
                    cloud_path, f, {"content-type": "image/png", "upsert": "true"}
                )
            signed_res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(
                cloud_path, expires_in=3600
            )
            signed_url = signed_res.get("signedURL") or signed_res.get("signedUrl")

        # Upload .tsx code (legacy single-file path)
        code_path = f"projects/{project_id}/ForgeUIPrototype.tsx"
        supabase.storage.from_(settings.supabase_bucket).upload(
            code_path, react_code.encode("utf-8"),
            {"content-type": "text/plain", "upsert": "true"},
        )

        # Upload all generated files to Supabase under projects/{project_id}/generated/
        if generated_files:
            for fpath, fcode in generated_files.items():
                clean_fpath = fpath.lstrip("/")
                file_cloud_path = f"projects/{project_id}/generated/{clean_fpath}"
                content_type = "text/plain"
                if clean_fpath.endswith((".ts", ".tsx")):
                    content_type = "application/typescript"
                elif clean_fpath.endswith((".js", ".jsx")):
                    content_type = "application/javascript"
                elif clean_fpath.endswith(".json"):
                    content_type = "application/json"
                elif clean_fpath.endswith(".css"):
                    content_type = "text/css"
                try:
                    supabase.storage.from_(settings.supabase_bucket).upload(
                        file_cloud_path, fcode.encode("utf-8"),
                        {"content-type": content_type, "upsert": "true"},
                    )
                except Exception as up_err:
                    print(f"[renderer] Failed to upload generated file {clean_fpath}: {up_err}")
    except Exception as supa_err:
        print(f"[renderer] Supabase upload warning: {supa_err}")

    # Raise if render failed — triggers the repair loop in graph.py
    if render_error:
        raise RuntimeError(f"React component error: {render_error}")

    return {
        "local_path": local_path,
        "signed_url": signed_url,
        "visual_evidence": evidence,
    }
