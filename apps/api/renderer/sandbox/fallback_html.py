# renderer/sandbox/fallback_html.py
"""
Fallback HTML Sandbox Provider.

Standalone local HTTP server running in-memory without external dependencies
or frontend server requirements.
"""

import os
from typing import Any
from playwright.sync_api import sync_playwright

from .base import SandboxProvider
from ..html_builder import build_html, clean_react_code
from ..dev_server import SandboxServer
from ..browser_agent import BrowserAgent


class FallbackHtmlSandboxProvider(SandboxProvider):
    """
    Lightweight in-memory Python HTTP server sandbox for zero-dependency execution.
    """

    def __init__(self, project_id: str = "default-project", output_dir: str = "output"):
        super().__init__(project_id=project_id, output_dir=output_dir)
        self.server: SandboxServer | None = None
        self.html_content: str | None = None

    def create(self) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        return self.project_id

    def write_files(
        self, 
        files: dict[str, str], 
        dependencies: dict[str, str] | None = None
    ) -> None:
        self.files = dict(files)
        entry_code = self.files.get("src/App.tsx") or next(iter(self.files.values()), "")
        safe_code = clean_react_code(entry_code)
        self.html_content = build_html(safe_code, generated_files=self.files)

        with open(os.path.join(self.output_dir, "render.html"), "w", encoding="utf-8") as f:
            f.write(self.html_content)

    def start(self) -> str:
        if not self.html_content:
            raise RuntimeError("No files written to sandbox before starting.")

        self.server = SandboxServer(self.html_content)
        self.server.__enter__()
        self.preview_url = self.server.url
        print(f"[FallbackSandbox] Local server started at: {self.preview_url}")
        return self.preview_url

    def audit(
        self,
        max_clicks: int = 5,
        user_request: str = "",
        blueprint: dict | None = None,
        repair_instructions: str = "",
        is_revision: bool = False,
        verification_contract: dict | None = None,
    ) -> dict[str, Any]:
        if not self.preview_url:
            raise RuntimeError("Sandbox must be started before running visual audit.")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            agent = BrowserAgent(page, output_dir=self.output_dir, project_id=self.project_id)

            if verification_contract and (
                verification_contract.get("interactions")
                or verification_contract.get("target_pages")
                or verification_contract.get("feature")
            ):
                print(f"[FallbackSandbox] Executing Verification Contract for feature: '{verification_contract.get('feature')}' (target_pages={verification_contract.get('target_pages')})")
                evidence = agent.run_full_audit(
                    self.preview_url,
                    max_clicks=max_clicks,
                    verification_contract=verification_contract,
                    is_revision=is_revision,
                )
            elif user_request or blueprint or repair_instructions:
                try:
                    from ..qa_agent import run_qa_agent
                    evidence = run_qa_agent(
                        agent=agent,
                        server_url=self.preview_url,
                        user_request=user_request,
                        blueprint=blueprint,
                        repair_instructions=repair_instructions,
                        is_revision=is_revision,
                    )
                except Exception as qa_err:
                    print(f"[FallbackSandbox] QA agent failed: {qa_err}, falling back to static audit")
                    evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)
            else:
                evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)

            browser.close()

        return evidence

    def destroy(self) -> None:
        if self.server:
            try:
                self.server.__exit__(None, None, None)
            except Exception:
                pass
            self.server = None
