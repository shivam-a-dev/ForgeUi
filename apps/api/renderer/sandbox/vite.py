# renderer/sandbox/vite.py
"""
Unified Local Vite + Tailwind PostCSS Sandbox Provider.

Compiles generated files with real `vite build` + Tailwind PostCSS into the
shared content-addressed bundle cache (`apps/api/vite_bundles/<id>/`), serves
that exact compiled bundle over a fast ephemeral local HTTP server for
Playwright Layer 2 auditing, and guarantees 100% parity with the browser Preview.
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import threading
from typing import Any

from services.vite_builder import build_vite_bundle
from .base import SandboxProvider


class _QuietStaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class ViteSandboxProvider(SandboxProvider):
    """
    Real Local Vite + Tailwind PostCSS sandbox provider.
    Uses the exact same compiled bundle served to the frontend Preview iframe.
    """

    def __init__(self, project_id: str = "default-project", output_dir: str = "output"):
        super().__init__(project_id=project_id, output_dir=output_dir)
        self.bundle_id: str | None = None
        self.bundle_dir: str | None = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def create(self) -> str:
        self.bundle_id = None
        self.bundle_dir = None
        self.preview_url = None
        return self.project_id

    def write_files(
        self,
        files: dict[str, str],
        dependencies: dict[str, str] | None = None,
    ) -> None:
        self.files = dict(files)
        self.dependencies = dict(dependencies or {})

    def start(self) -> str:
        if not self.files:
            raise RuntimeError("No files written to ViteSandboxProvider before start().")

        res = build_vite_bundle(self.files, self.dependencies)
        if not res.get("ok"):
            # Surface exact Vite / Rollup / PostCSS compile error directly to syntax_fixer (0 browser launch!)
            raise RuntimeError(f"Vite compile error: {res.get('error')}")

        self.bundle_id = res["bundle_id"]
        self.bundle_dir = res["bundle_dir"]

        handler_cls = partial(_QuietStaticHandler, directory=self.bundle_dir)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

        self.preview_url = f"http://127.0.0.1:{port}/index.html"
        print(
            f"[ViteSandbox] Serving real Vite+Tailwind bundle {self.bundle_id} "
            f"({'cache hit' if res.get('cached') else str(res.get('build_ms')) + 'ms'}) at {self.preview_url}"
        )
        return self.preview_url

    def audit(
        self,
        max_clicks: int = 6,
        user_request: str = "",
        blueprint: dict | None = None,
        repair_instructions: str = "",
        is_revision: bool = False,
        verification_contract: dict | None = None,
        motion_ir: dict | None = None,
    ) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright
        from ..browser_agent import BrowserAgent
        from ..browser_guard import acquire_playwright_slot

        if not self.preview_url:
            raise RuntimeError("ViteSandboxProvider must be started before running visual audit.")

        with acquire_playwright_slot(f"vite-audit:{self.project_id[:8]}"), sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            agent = BrowserAgent(page, output_dir=self.output_dir, project_id=self.project_id)

            if verification_contract and (
                verification_contract.get("interactions")
                or verification_contract.get("target_pages")
            ):
                print(
                    f"[ViteSandbox] Executing Verification Contract for feature: "
                    f"'{verification_contract.get('feature')}' (target_pages={verification_contract.get('target_pages')})"
                )
                evidence = agent.run_full_audit(
                    self.preview_url,
                    max_clicks=max_clicks,
                    verification_contract=verification_contract,
                    is_revision=is_revision,
                )
            elif user_request or blueprint or repair_instructions:
                try:
                    from ..qa_agent import run_qa_agent
                    print(f"[ViteSandbox] Running Layer 2 full-route Playwright audit (is_revision={is_revision})")
                    evidence = run_qa_agent(
                        agent=agent,
                        server_url=self.preview_url,
                        user_request=user_request,
                        blueprint=blueprint,
                        repair_instructions=repair_instructions,
                        is_revision=is_revision,
                        motion_ir=motion_ir,
                    )
                except Exception as qa_err:
                    print(f"[ViteSandbox] QA audit failed: {qa_err}, falling back to static audit")
                    evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)
            else:
                evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)

            browser.close()

        return evidence

    def destroy(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._thread = None
