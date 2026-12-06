# renderer/sandbox/sandpack.py
"""
Sandpack Sandbox Provider.

Leverages Next.js + Sandpack with the deterministic state-machine protocol
(__PREVIEW_STATUS__ = 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR') and Playwright
BrowserAgent for live interactive UI auditing.
"""

import httpx
from typing import Any
from playwright.sync_api import sync_playwright

from config import get_settings
from .base import SandboxProvider
from ..browser_agent import BrowserAgent


class SandpackSandboxProvider(SandboxProvider):
    """
    Frontend Sandpack execution provider with deterministic state machine.
    """

    def __init__(self, project_id: str = "default-project", output_dir: str = "output"):
        super().__init__(project_id=project_id, output_dir=output_dir)
        self.settings = get_settings()
        self.frontend_url = getattr(self.settings, "frontend_url", "http://localhost:3000").rstrip("/")
        self.preview_id: str | None = None

    def create(self) -> str:
        self.preview_id = None
        self.preview_url = None
        return self.project_id

    def _detect_dependencies(self, files: dict, base_deps: dict | None = None) -> dict:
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
        skip_packages = {"react", "react-dom", "react/jsx-runtime"}

        for code in files.values():
            if not isinstance(code, str):
                continue
            for pkg, version in known_packages.items():
                if pkg not in deps and (
                    f"from '{pkg}'" in code or 
                    f'from "{pkg}"' in code or 
                    f"from '{pkg}/" in code or 
                    f'from "{pkg}/' in code
                ):
                    deps[pkg] = version
            # Dynamic regex: detect any bare import not already covered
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

    def write_files(
        self, 
        files: dict[str, str], 
        dependencies: dict[str, str] | None = None
    ) -> None:
        self.files = dict(files)
        self.dependencies = self._detect_dependencies(files, dependencies)

    def start(self) -> str:
        entry_code = self.files.get("src/App.tsx") or next(iter(self.files.values()), "")
        payload = {
            "files": self.files,
            "reactCode": entry_code,
            "dependencies": self.dependencies,
        }

        api_url = f"{self.frontend_url}/api/preview"
        resp = httpx.post(api_url, json=payload, timeout=5.0)
        resp.raise_for_status()

        self.preview_id = resp.json().get("previewId")
        if not self.preview_id:
            raise ValueError("Frontend /api/preview did not return previewId")

        self.preview_url = f"{self.frontend_url}/preview-render/{self.preview_id}?headless=true"
        print(f"[SandpackSandbox] Preview ready at: {self.preview_url} (deps: {list(self.dependencies.keys())})")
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

            # Prioritize deterministic verification contract audit when specific interactions or target pages exist
            if verification_contract and (
                verification_contract.get("interactions")
                or verification_contract.get("target_pages")
            ):
                print(f"[SandpackSandbox] Executing Verification Contract for feature: '{verification_contract.get('feature')}' (target_pages={verification_contract.get('target_pages')})")
                evidence = agent.run_full_audit(
                    self.preview_url,
                    max_clicks=max_clicks,
                    verification_contract=verification_contract,
                    is_revision=is_revision,
                )
            elif user_request or blueprint or repair_instructions:
                try:
                    from ..qa_agent import run_qa_agent
                    print(f"[SandpackSandbox] Running deterministic browser QA audit (is_revision={is_revision})")
                    evidence = run_qa_agent(
                        agent=agent,
                        server_url=self.preview_url,
                        user_request=user_request,
                        blueprint=blueprint,
                        repair_instructions=repair_instructions,
                        is_revision=is_revision,
                    )
                except Exception as qa_err:
                    print(f"[SandpackSandbox] QA agent failed: {qa_err}, falling back to static audit")
                    evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)
            else:
                evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)

            browser.close()

        return evidence

    def destroy(self) -> None:
        # Sessions in Next.js in-memory store auto-expire via TTL_MS
        pass
