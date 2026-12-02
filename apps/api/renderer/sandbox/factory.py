# renderer/sandbox/factory.py
"""
SandboxProvider Factory.

Dynamically instantiates the appropriate sandbox provider based on environment
configuration or explicit runtime requests.
"""

from config import get_settings
from services.vite_builder import is_vite_available
from .base import SandboxProvider
from .vite import ViteSandboxProvider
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
        - "vite": Real local Vite + Tailwind PostCSS production build (default when installed)
        - "sandpack": Next.js Sandpack preview with state machine handshake
        - "docker": Ephemeral container sandbox (Docker / gVisor)
        - "fallback": Standalone in-memory Python HTTP server
    """
    settings = get_settings()
    configured = (name or getattr(settings, "sandbox_provider", "") or "").lower().strip()
    provider_name = configured or ("vite" if is_vite_available() else "sandpack")

    # Upgrade legacy default 'sandpack' to unified 'vite' automatically when warm Vite template is installed
    if not name and provider_name == "sandpack" and is_vite_available():
        provider_name = "vite"

    if provider_name == "vite":
        if is_vite_available():
            return ViteSandboxProvider(project_id=project_id, output_dir=output_dir)
        print("[SandboxFactory] Vite template not installed, falling back to Sandpack.")
        provider_name = "sandpack"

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

    print(f"[SandboxFactory] Unknown provider '{provider_name}', defaulting to Vite/Sandpack.")
    return ViteSandboxProvider(project_id=project_id, output_dir=output_dir) if is_vite_available() else SandpackSandboxProvider(project_id=project_id, output_dir=output_dir)
