# renderer/sandbox/factory.py
"""
SandboxProvider Factory.

Dynamically instantiates the appropriate sandbox provider based on environment
configuration or explicit runtime requests.
"""

from config import get_settings
from .base import SandboxProvider
from .sandpack import SandpackSandboxProvider
from .fallback_html import FallbackHtmlSandboxProvider
from .docker import DockerSandboxProvider


def get_sandbox_provider(
    name: str | None = None,
    project_id: str = "default-project",
    output_dir: str = "output"
) -> SandboxProvider:
    """
    Factory function to retrieve a configured SandboxProvider instance.
    Supported providers:
        - "sandpack": Next.js Sandpack preview with state machine handshake (default)
        - "docker": Ephemeral container sandbox (Docker / gVisor)
        - "fallback": Standalone in-memory Python HTTP server
    """
    settings = get_settings()
    provider_name = (name or getattr(settings, "sandbox_provider", "sandpack")).lower().strip()

    if provider_name == "docker":
        try:
            provider = DockerSandboxProvider(project_id=project_id, output_dir=output_dir)
            return provider
        except Exception as e:
            print(f"[SandboxFactory] Docker sandbox initialization failed ({e}), falling back to Sandpack.")
            provider_name = "sandpack"

    if provider_name == "sandpack":
        return SandpackSandboxProvider(project_id=project_id, output_dir=output_dir)

    if provider_name in ("fallback", "html", "local"):
        return FallbackHtmlSandboxProvider(project_id=project_id, output_dir=output_dir)

    print(f"[SandboxFactory] Unknown provider '{provider_name}', defaulting to Sandpack.")
    return SandpackSandboxProvider(project_id=project_id, output_dir=output_dir)
