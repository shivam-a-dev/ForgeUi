# api/routes/mcp.py
"""
MCP Export Endpoints for ForgeUI (Streamable HTTP, MCP spec 2025-03-26).

Provides:
1. Authenticated Studio config endpoints (`/projects/{project_id}/mcp`, `/projects/{project_id}/mcp/rotate`)
   that mint/rotate revocable scoped MCP tokens and return ready-to-paste Cursor & Antigravity JSON.
2. External MCP Client Streamable HTTP endpoints:
   - `POST /mcp/projects/{project_id}` (`Authorization: Bearer <fgmcp_token>`) — Cursor / Claude Code / IDEs
   - `POST /mcp/t/{token}` (capability-token URL, zero headers) — Antigravity `mcp_config.json`
"""

from __future__ import annotations

import asyncio
import hmac
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from supabase import create_client

from api.auth import AuthenticatedUser, assert_project_access, get_current_user
from api.routes.share import _resolve_project_artifact
from config import get_settings
from services.export_service import slugify_project_filename
from services.mcp_service import (
    McpAuthError,
    generate_mcp_nonce,
    get_mcp_tool_definitions,
    handle_mcp_jsonrpc_message,
    mask_mcp_token,
    mint_mcp_token,
    verify_mcp_token,
)

router = APIRouter()
settings = get_settings()
supabase = create_client(
    settings.supabase_url,
    settings.supabase_secret_key.get_secret_value(),
)

_COLUMN_ENSURED = False


def _ensure_mcp_nonce_column_sync() -> None:
    global _COLUMN_ENSURED
    if _COLUMN_ENSURED:
        return
    try:
        with psycopg.connect(settings.supabase_db_url, connect_timeout=4) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "ALTER TABLE public.projects ADD COLUMN IF NOT EXISTS mcp_token_nonce TEXT;"
                )
            conn.commit()
        _COLUMN_ENSURED = True
    except Exception as err:
        # Non-fatal fallback: project fetch handles missing column gracefully
        print(f"[mcp] Skipped auto-adding mcp_token_nonce column: {err}")


def _fetch_project_for_mcp_sync(project_id: str) -> dict[str, Any] | None:
    _ensure_mcp_nonce_column_sync()
    try:
        res = (
            supabase.table("projects")
            .select("id, title, created_at, mcp_token_nonce")
            .eq("id", project_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None
    except Exception:
        res = (
            supabase.table("projects")
            .select("id, title, created_at")
            .eq("id", project_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None


def _get_or_init_mcp_nonce_sync(project_id: str, rotate: bool = False) -> tuple[dict[str, Any], str]:
    row = _fetch_project_for_mcp_sync(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project not found.")

    existing_nonce = str(row.get("mcp_token_nonce") or "").strip()
    if existing_nonce and not rotate:
        return row, existing_nonce

    new_nonce = generate_mcp_nonce()
    try:
        supabase.table("projects").update({"mcp_token_nonce": new_nonce}).eq("id", project_id).execute()
        row["mcp_token_nonce"] = new_nonce
        return row, new_nonce
    except Exception:
        # Fallback when column wasn't writable in constrained DB environments
        if existing_nonce:
            return row, existing_nonce
        return row, "default"


def _resolve_api_origin(request: Request) -> str:
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    if forwarded_host:
        proto = forwarded_proto or request.url.scheme or "https"
        return f"{proto}://{forwarded_host}".rstrip("/")
    return str(request.base_url).rstrip("/")


def _build_mcp_client_payload(request: Request, project_row: dict[str, Any], nonce: str) -> dict[str, Any]:
    project_id = str(project_row["id"])
    title = str(project_row.get("title") or "Untitled Prototype").strip() or "Untitled Prototype"
    slug = slugify_project_filename(title)
    token = mint_mcp_token(project_id, nonce)
    origin = _resolve_api_origin(request)

    header_endpoint = f"{origin}/api/v1/mcp/projects/{project_id}"
    token_endpoint = f"{origin}/api/v1/mcp/t/{token}"
    server_key = f"forgeui-{slug}"

    cursor_config = {
        "mcpServers": {
            server_key: {
                "url": header_endpoint,
                "headers": {
                    "Authorization": f"Bearer {token}",
                },
            }
        }
    }
    antigravity_config = {
        "mcpServers": {
            server_key: {
                "url": token_endpoint,
            }
        }
    }

    return {
        "project_id": project_id,
        "title": title,
        "server_name": server_key,
        "endpoint_url": header_endpoint,
        "token_url": token_endpoint,
        "token": token,
        "token_masked": mask_mcp_token(token),
        "cursor_config": cursor_config,
        "antigravity_config": antigravity_config,
        "tools": [
            {"name": t["name"], "description": t["description"]}
            for t in get_mcp_tool_definitions()
        ],
    }


@router.get("/projects/{project_id}/mcp")
async def get_project_mcp_export(
    project_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns scoped Streamable HTTP MCP connection config for Cursor & Antigravity."""
    await assert_project_access(project_id, current_user, required_role="viewer")
    project_row, nonce = await asyncio.to_thread(_get_or_init_mcp_nonce_sync, project_id, False)
    return _build_mcp_client_payload(request, project_row, nonce)


@router.post("/projects/{project_id}/mcp/rotate")
async def rotate_project_mcp_token(
    project_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Rotates the project MCP nonce, immediately revoking all previous MCP URLs/tokens."""
    await assert_project_access(project_id, current_user, required_role="editor")
    project_row, nonce = await asyncio.to_thread(_get_or_init_mcp_nonce_sync, project_id, True)
    return _build_mcp_client_payload(request, project_row, nonce)


def _extract_bearer_token(request: Request) -> str:
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


async def _authenticate_and_dispatch_mcp(
    request: Request,
    raw_token: str,
    expected_project_id: str | None = None,
) -> Response:
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing MCP Bearer token.")

    try:
        token_project_id, token_nonce = verify_mcp_token(raw_token)
    except McpAuthError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))

    if expected_project_id and token_project_id != expected_project_id:
        raise HTTPException(status_code=403, detail="MCP token does not grant access to this project.")

    project_row = await asyncio.to_thread(_fetch_project_for_mcp_sync, token_project_id)
    if not project_row:
        raise HTTPException(status_code=404, detail="Project not found.")

    stored_nonce = str(project_row.get("mcp_token_nonce") or "default").strip() or "default"
    if not hmac.compare_digest(token_nonce, stored_nonce):
        raise HTTPException(status_code=401, detail="This MCP token has been revoked or rotated.")

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid JSON body."}},
        )

    artifact = await _resolve_project_artifact(token_project_id, project_row.get("created_at"))
    files = artifact.get("generated_files") or {}
    dependencies = artifact.get("generated_dependencies") or {}
    routes = artifact.get("routes") or []
    title = str(project_row.get("title") or "ForgeUI Prototype").strip() or "ForgeUI Prototype"

    if isinstance(body, list):
        responses: list[dict[str, Any]] = []
        for item in body:
            res = handle_mcp_jsonrpc_message(
                item,
                project_id=token_project_id,
                title=title,
                files=files,
                dependencies=dependencies,
                routes=routes,
            )
            if res is not None:
                responses.append(res)
        if not responses:
            return Response(status_code=202)
        return JSONResponse(content=responses, media_type="application/json")

    if isinstance(body, dict):
        res = handle_mcp_jsonrpc_message(
            body,
            project_id=token_project_id,
            title=title,
            files=files,
            dependencies=dependencies,
            routes=routes,
        )
        if res is None:
            return Response(status_code=202)
        return JSONResponse(content=res, media_type="application/json")

    return JSONResponse(
        status_code=400,
        content={"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid JSON-RPC payload."}},
    )


@router.post("/mcp/projects/{project_id}")
async def mcp_streamable_http_bearer(project_id: str, request: Request):
    """Streamable HTTP MCP endpoint authenticated via `Authorization: Bearer <fgmcp_token>`."""
    token = _extract_bearer_token(request)
    return await _authenticate_and_dispatch_mcp(request, token, expected_project_id=project_id)


@router.post("/mcp/t/{token}")
async def mcp_streamable_http_token_url(token: str, request: Request):
    """Streamable HTTP MCP endpoint authenticated via scoped capability URL (for Antigravity `url`)."""
    return await _authenticate_and_dispatch_mcp(request, token)


@router.get("/mcp/projects/{project_id}")
@router.get("/mcp/t/{token}")
async def mcp_streamable_http_get_unsupported():
    """Stateless Streamable HTTP servers return 405 on GET SSE probe per MCP 2025-03-26 spec."""
    return Response(status_code=405, headers={"Allow": "POST, DELETE"})


@router.delete("/mcp/projects/{project_id}")
@router.delete("/mcp/t/{token}")
async def mcp_streamable_http_delete():
    return Response(status_code=200)
