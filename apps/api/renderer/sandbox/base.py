# renderer/sandbox/base.py
"""
Base SandboxProvider Abstract Interface.

Defines the contract for all UI sandbox execution runtimes (Sandpack, Docker,
Local Vite, Cloudflare/E2B/Daytona), completely decoupling LangGraph from
the underlying execution layer.
"""

from abc import ABC, abstractmethod
from typing import Any


class SandboxProvider(ABC):
    """
    Abstract interface for UI execution, rendering, and visual audit sandboxes.
    """

    def __init__(self, project_id: str = "default-project", output_dir: str = "output"):
        self.project_id = project_id
        self.output_dir = output_dir
        self.preview_url: str | None = None
        self.files: dict[str, str] = {}
        self.dependencies: dict[str, str] = {}

    @abstractmethod
    def create(self) -> str:
        """
        Initialize the ephemeral sandbox session or workspace.
        Returns a unique session ID.
        """
        pass

    @abstractmethod
    def write_files(
        self, 
        files: dict[str, str], 
        dependencies: dict[str, str] | None = None
    ) -> None:
        """
        Write source code files and package dependencies into the sandbox.
        """
        pass

    @abstractmethod
    def start(self) -> str:
        """
        Start the sandbox dev server / preview and return the accessible preview URL.
        """
        pass

    @abstractmethod
    def audit(
        self,
        max_clicks: int = 5,
        user_request: str = "",
        blueprint: dict | None = None,
        repair_instructions: str = "",
        is_revision: bool = False,
        verification_contract: dict | None = None,
    ) -> dict[str, Any]:
        """
        Execute visual audit against the running sandbox.

        When user_request/blueprint/repair_instructions are provided,
        uses the LLM-driven QA agent for context-aware testing.
        Otherwise falls back to the static BrowserAgent audit.

        Returns visual evidence dict:
            {
                "render_error": str | None,
                "screenshots": list[dict],
                "dom_reports": list[dict],
                "console_errors": list[str],
                "nav_links_found": int,
            }
        """
        pass

    @abstractmethod
    def destroy(self) -> None:
        """
        Clean up and release sandbox resources (processes, ports, temporary files).
        """
        pass

    def __enter__(self):
        self.create()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.destroy()
