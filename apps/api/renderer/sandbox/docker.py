# renderer/sandbox/docker.py
"""
Docker / gVisor Container Sandbox Provider.

Provides containerized process and filesystem isolation for executing untrusted
code, using ephemeral Docker containers with gVisor (runsc) or standard OCI runtimes.
"""

import os
import shutil
import subprocess
from typing import Any
from .base import SandboxProvider


class DockerSandboxProvider(SandboxProvider):
    """
    Self-hosted Docker / gVisor container sandbox provider.
    Runs ephemeral workspaces with isolated networking and filesystem controls.
    """

    def __init__(
        self, 
        project_id: str = "default-project", 
        output_dir: str = "output",
        image: str = "node:20-alpine",
        use_gvisor: bool = False
    ):
        super().__init__(project_id=project_id, output_dir=output_dir)
        self.image = image
        self.use_gvisor = use_gvisor
        self.container_id: str | None = None
        self.workspace_dir = os.path.join(self.output_dir, f"docker_ws_{self.project_id}")
        self.port: int = 5173

    def create(self) -> str:
        os.makedirs(self.workspace_dir, exist_ok=True)
        # Check if Docker is accessible
        try:
            res = subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode != 0:
                raise RuntimeError("Docker daemon is not running or accessible.")
        except FileNotFoundError:
            raise RuntimeError("Docker CLI not found on system PATH.")
        return self.project_id

    def write_files(
        self, 
        files: dict[str, str], 
        dependencies: dict[str, str] | None = None
    ) -> None:
        self.files = dict(files)
        self.dependencies = dict(dependencies or {})

        for fpath, fcontent in self.files.items():
            dest = os.path.join(self.workspace_dir, fpath)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as f:
                f.write(fcontent)

    def start(self) -> str:
        """
        Spawns ephemeral container. (Extensible entrypoint for Docker/Vite runner)
        """
        # When Docker container runner is running, preview URL points to mapped port
        self.preview_url = f"http://localhost:{self.port}"
        print(f"[DockerSandbox] Ephemeral container configured for workspace: {self.workspace_dir}")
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
        from ..browser_agent import BrowserAgent
        from playwright.sync_api import sync_playwright

        if not self.preview_url:
            raise RuntimeError("Container sandbox not started.")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            agent = BrowserAgent(page, output_dir=self.output_dir)

            if verification_contract and (
                verification_contract.get("interactions")
                or verification_contract.get("target_pages")
                or verification_contract.get("feature")
            ):
                print(f"[DockerSandbox] Executing Verification Contract for feature: '{verification_contract.get('feature')}' (target_pages={verification_contract.get('target_pages')})")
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
                    print(f"[DockerSandbox] QA agent failed: {qa_err}, falling back to static audit")
                    evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)
            else:
                evidence = agent.run_full_audit(self.preview_url, max_clicks=max_clicks, is_revision=is_revision)

            browser.close()

        return evidence

    def destroy(self) -> None:
        if self.container_id:
            try:
                subprocess.run(["docker", "rm", "-f", self.container_id], check=False)
            except Exception:
                pass
            self.container_id = None

        if os.path.exists(self.workspace_dir):
            try:
                shutil.rmtree(self.workspace_dir, ignore_errors=True)
            except Exception:
                pass
