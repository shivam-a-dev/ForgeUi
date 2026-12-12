# services/mcp_service.py
"""
Stateless MCP (Model Context Protocol, spec 2025-03-26 Streamable HTTP) server
implementation for exporting ForgeUI-generated projects to Cursor, Antigravity,
Claude Code, and other MCP-compatible IDEs at $0 LLM/infra cost.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from typing import Any

from config import get_settings
from services.export_service import build_project_repo_files, slugify_project_filename

MCP_PROTOCOL_VERSION = "2025-03-26"
MCP_SERVER_NAME = "forgeui-project-mcp"
MCP_SERVER_VERSION = "0.1.0"
MCP_TOKEN_PREFIX = "fgmcp_"

_CSS_VAR_RE = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;}\n]+);")
_FONT_IMPORT_RE = re.compile(r"fonts\.googleapis\.com/css2\?[^\"')\s]+")


class McpAuthError(RuntimeError):
    """Raised when a scoped project MCP token is missing, malformed, or revoked."""

    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.status_code = status_code


def generate_mcp_nonce() -> str:
    return secrets.token_urlsafe(12)


def _mcp_hmac_secret() -> bytes:
    settings = get_settings()
    seed = settings.supabase_secret_key.get_secret_value()
    return hashlib.sha256(f"forgeui-mcp-token-v1:{seed}".encode("utf-8")).digest()


def mint_mcp_token(project_id: str, nonce: str) -> str:
    """Mints a compact HMAC-SHA256 scoped read-only token for one ForgeUI project."""
    payload = {"p": str(project_id).strip(), "n": str(nonce).strip()}
    raw = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    sig = hmac.new(_mcp_hmac_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    return f"{MCP_TOKEN_PREFIX}{raw}.{sig}"


def verify_mcp_token(token: str) -> tuple[str, str]:
    """Verifies signature & structure of a scoped MCP token, returning (project_id, nonce)."""
    clean = (token or "").strip()
    if not clean.startswith(MCP_TOKEN_PREFIX) or "." not in clean:
        raise McpAuthError("Invalid ForgeUI MCP token format.", status_code=401)

    body = clean[len(MCP_TOKEN_PREFIX) :]
    raw, sig = body.rsplit(".", 1)
    expected_sig = hmac.new(_mcp_hmac_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, expected_sig):
        raise McpAuthError("MCP token signature verification failed.", status_code=401)

    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as err:
        raise McpAuthError("Malformed MCP token payload.", status_code=401) from err

    project_id = str(payload.get("p") or "").strip()
    nonce = str(payload.get("n") or "").strip()
    if not project_id or not nonce:
        raise McpAuthError("Incomplete MCP token claims.", status_code=401)
    return project_id, nonce


def mask_mcp_token(token: str) -> str:
    if len(token) <= 18:
        return "••••••••"
    return f"{token[:12]}...{token[-6:]}"


def extract_design_system_summary(
    *,
    project_id: str,
    title: str,
    repo_files: dict[str, str],
    routes: list[Any] | None = None,
) -> dict[str, Any]:
    """Deterministically extracts CSS custom properties, fonts, packages, and routes."""
    css_sources = [
        content
        for path, content in repo_files.items()
        if path.endswith(".css")
    ]
    merged_css = "\n".join(css_sources)
    tokens: dict[str, str] = {}
    for var_name, var_val in _CSS_VAR_RE.findall(merged_css):
        if var_name not in tokens:
            tokens[var_name] = var_val.strip()

    index_html = repo_files.get("index.html") or ""
    font_urls = sorted(set(_FONT_IMPORT_RE.findall(index_html + "\n" + merged_css)))

    pkg_deps: dict[str, str] = {}
    raw_pkg = repo_files.get("package.json")
    if raw_pkg:
        try:
            pkg_json = json.loads(raw_pkg)
            if isinstance(pkg_json.get("dependencies"), dict):
                pkg_deps = pkg_json["dependencies"]
        except Exception:
            pass

    return {
        "project_id": project_id,
        "title": title,
        "slug": slugify_project_filename(title),
        "stack": "Vite + React + TypeScript + Tailwind CSS",
        "routes": list(routes or ["/"]),
        "css_tokens": tokens,
        "google_fonts": [f"https://{u}" if not u.startswith("http") else u for u in font_urls],
        "dependencies": pkg_deps,
        "file_count": len(repo_files),
    }


def get_mcp_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "list_files",
            "description": (
                "List every runnable file path and byte size in this ForgeUI-generated "
                "Vite + React + TypeScript + Tailwind project."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "read_file",
            "description": "Read the complete UTF-8 source code of a single file in the generated project.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative project path such as 'src/App.tsx' or 'package.json'.",
                    }
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
        {
            "name": "get_design_system",
            "description": (
                "Inspect the project's routes, CSS custom properties/tokens, Google Fonts, "
                "and npm dependencies."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "export_project_bundle",
            "description": (
                "Export the entire generated Vite + React + TypeScript + Tailwind project as a JSON map "
                "of { path: content } so you can write it directly into a local workspace."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "src_only": {
                        "type": "boolean",
                        "description": "When true, return only 'src/*' files; otherwise return the full runnable project including package.json and configs.",
                    }
                },
                "additionalProperties": False,
            },
        },
    ]


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_text_result(text: str, is_error: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        payload["isError"] = True
    return payload


def handle_mcp_jsonrpc_message(
    message: dict[str, Any],
    *,
    project_id: str,
    title: str,
    files: dict[str, str],
    dependencies: dict[str, str] | None = None,
    routes: list[Any] | None = None,
) -> dict[str, Any] | None:
    """
    Executes one MCP JSON-RPC 2.0 request against a resolved ForgeUI project snapshot.
    Returns `None` for notifications (no `id`), which HTTP handlers turn into HTTP 202.
    """
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _jsonrpc_error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid JSON-RPC 2.0 request.")

    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    if not isinstance(method, str) or not method:
        return _jsonrpc_error(req_id, -32600, "Missing JSON-RPC method.")

    # Notifications have no `id` and expect no JSON-RPC response body (HTTP 202 Accepted).
    if req_id is None:
        return None

    if method == "initialize":
        requested_version = params.get("protocolVersion") if isinstance(params, dict) else None
        protocol_version = requested_version if isinstance(requested_version, str) and requested_version else MCP_PROTOCOL_VERSION
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": protocol_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {
                    "name": f"{MCP_SERVER_NAME}-{slugify_project_filename(title)}",
                    "version": MCP_SERVER_VERSION,
                },
                "instructions": (
                    f"Connected to ForgeUI project '{title}' ({project_id}). "
                    "Call list_files, read_file, get_design_system, or export_project_bundle to inspect or scaffold the app."
                ),
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    repo_files = build_project_repo_files(files, dependencies, title) if files else {}

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": get_mcp_tool_definitions()})

    if method == "tools/call":
        if not isinstance(params, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params for tools/call.")
        tool_name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}

        if tool_name == "list_files":
            listing = [
                {"path": path, "bytes": len(content.encode("utf-8"))}
                for path, content in repo_files.items()
            ]
            return _jsonrpc_result(
                req_id,
                _tool_text_result(json.dumps({"project": title, "files": listing}, indent=2)),
            )

        if tool_name == "read_file":
            target = str(args.get("path") or "").strip().lstrip("./").lstrip("/")
            if not target:
                return _jsonrpc_result(req_id, _tool_text_result("Missing required argument 'path'.", is_error=True))
            if target not in repo_files:
                return _jsonrpc_result(
                    req_id,
                    _tool_text_result(
                        f"File '{target}' not found. Available files: {', '.join(sorted(repo_files.keys()))}",
                        is_error=True,
                    ),
                )
            return _jsonrpc_result(req_id, _tool_text_result(repo_files[target]))

        if tool_name == "get_design_system":
            summary = extract_design_system_summary(
                project_id=project_id,
                title=title,
                repo_files=repo_files,
                routes=routes,
            )
            return _jsonrpc_result(req_id, _tool_text_result(json.dumps(summary, indent=2)))

        if tool_name == "export_project_bundle":
            src_only = bool(args.get("src_only", False))
            selected = (
                {k: v for k, v in repo_files.items() if k.startswith("src/")}
                if src_only
                else repo_files
            )
            bundle = {
                "project_id": project_id,
                "title": title,
                "slug": slugify_project_filename(title),
                "file_count": len(selected),
                "files": selected,
            }
            return _jsonrpc_result(req_id, _tool_text_result(json.dumps(bundle, indent=2)))

        return _jsonrpc_error(req_id, -32601, f"Unknown tool: {tool_name}")

    if method == "resources/list":
        overview_uri = f"forgeui://project/{project_id}/overview"
        resources: list[dict[str, Any]] = [
            {
                "uri": overview_uri,
                "name": f"{title} · Design System & Overview",
                "description": "Routes, Tailwind CSS variables, Google Fonts, and npm dependencies.",
                "mimeType": "application/json",
            }
        ]
        for path in repo_files.keys():
            mime = "application/json" if path.endswith(".json") else "text/plain"
            resources.append(
                {
                    "uri": f"forgeui://project/{project_id}/file/{path}",
                    "name": path,
                    "mimeType": mime,
                }
            )
        return _jsonrpc_result(req_id, {"resources": resources})

    if method == "resources/read":
        uri = str(params.get("uri") or "").strip() if isinstance(params, dict) else ""
        overview_uri = f"forgeui://project/{project_id}/overview"
        file_prefix = f"forgeui://project/{project_id}/file/"

        if uri == overview_uri:
            summary = extract_design_system_summary(
                project_id=project_id,
                title=title,
                repo_files=repo_files,
                routes=routes,
            )
            return _jsonrpc_result(
                req_id,
                {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "application/json",
                            "text": json.dumps(summary, indent=2),
                        }
                    ]
                },
            )

        if uri.startswith(file_prefix):
            rel = uri[len(file_prefix) :].lstrip("/")
            if rel in repo_files:
                mime = "application/json" if rel.endswith(".json") else "text/plain"
                return _jsonrpc_result(
                    req_id,
                    {"contents": [{"uri": uri, "mimeType": mime, "text": repo_files[rel]}]},
                )

        return _jsonrpc_error(req_id, -32002, f"Resource not found: {uri}")

    return _jsonrpc_error(req_id, -32601, f"Unsupported MCP method: {method}")
