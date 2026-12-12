# api/routes/github.py
"""
GitHub Sync Endpoints for ForgeUI.

Supports:
1. OAuth popup authorization flow (`/github/oauth/start`, `/github/oauth/callback`).
2. Listing & disconnecting user GitHub connections.
3. Inspecting live project <-> repository diff status (`/projects/{project_id}/github/status`).
4. Creating a new GitHub repository + initial atomic push (`/projects/{project_id}/github/repos`).
5. Linking or unlinking an existing repository (`/projects/{project_id}/github/link`).
6. Pushing changed files with custom commit message (`/projects/{project_id}/github/push`).
"""

from __future__ import annotations

import asyncio
import html
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from supabase import create_client

from api.auth import AuthenticatedUser, assert_project_access, get_current_user
from api.routes.share import _resolve_project_artifact
from config import get_settings
from services.export_service import build_project_repo_files
from services.github_service import (
    GitHubAPIError,
    GitHubConfigError,
    build_authorize_url,
    commit_and_push_files,
    compute_repo_diff,
    create_repository,
    decrypt_github_token,
    encrypt_github_token,
    exchange_oauth_code,
    get_github_user,
    get_repository,
    is_github_oauth_configured,
    list_user_repos,
    sanitize_repo_name,
    sign_oauth_state,
    verify_oauth_state,
)

router = APIRouter()
settings = get_settings()
supabase = create_client(
    settings.supabase_url,
    settings.supabase_secret_key.get_secret_value(),
)


class CreateGitHubRepoRequest(BaseModel):
    connection_id: str | None = None
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=350)
    private: bool = True
    commit_message: str = Field(default="Initial commit from ForgeUI", max_length=240)
    turn_id: str | None = None


class LinkGitHubRepoRequest(BaseModel):
    connection_id: str
    repo_full_name: str = Field(..., min_length=3, max_length=200)


class PushGitHubRepoRequest(BaseModel):
    connection_id: str | None = None
    commit_message: str = Field(default="Update UI from ForgeUI", min_length=1, max_length=240)
    turn_id: str | None = None


def _resolve_oauth_redirect_uri(request: Request) -> str:
    if settings.github_redirect_uri and settings.github_redirect_uri.strip():
        return settings.github_redirect_uri.strip()
    return str(request.url_for("github_oauth_callback"))


def _get_user_connections_sync(user_id: str) -> list[dict[str, Any]]:
    res = (
        supabase.table("github_connections")
        .select("id, user_id, github_user_id, github_login, github_name, avatar_url, scopes, updated_at")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .execute()
    )
    return res.data or []


def _get_connection_by_id_sync(connection_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    q = (
        supabase.table("github_connections")
        .select("*")
        .eq("id", connection_id)
    )
    if user_id:
        q = q.eq("user_id", user_id)
    res = q.limit(1).execute()
    return res.data[0] if res.data else None


def _get_project_sync_sync(project_id: str) -> dict[str, Any] | None:
    res = (
        supabase.table("project_github_syncs")
        .select("*")
        .eq("project_id", project_id)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def _upsert_github_connection_sync(
    user_id: str,
    gh_user: dict[str, Any],
    access_token: str,
    scopes: str,
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    gh_uid = str(gh_user["id"])
    payload = {
        "user_id": user_id,
        "github_user_id": gh_uid,
        "github_login": gh_user.get("login") or "",
        "github_name": gh_user.get("name") or gh_user.get("login") or "",
        "avatar_url": gh_user.get("avatar_url") or "",
        "access_token_enc": encrypt_github_token(access_token),
        "scopes": scopes or "",
        "updated_at": now_iso,
    }
    res = (
        supabase.table("github_connections")
        .upsert(payload, on_conflict="user_id,github_user_id")
        .execute()
    )
    row = res.data[0]
    return {
        "id": str(row["id"]),
        "github_user_id": row["github_user_id"],
        "github_login": row["github_login"],
        "github_name": row.get("github_name"),
        "avatar_url": row.get("avatar_url"),
    }


async def _resolve_user_token_and_connection(
    user_id: str,
    requested_connection_id: str | None = None,
    sync_row: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    connections = await asyncio.to_thread(_get_user_connections_sync, user_id)
    if not connections:
        raise HTTPException(status_code=400, detail="Please sign in to GitHub first.")

    target_id = requested_connection_id
    if not target_id and sync_row:
        sync_cid = str(sync_row.get("connection_id") or "")
        if any(str(c["id"]) == sync_cid for c in connections):
            target_id = sync_cid

    conn_summary = next((c for c in connections if str(c["id"]) == str(target_id)), connections[0])
    full_conn = await asyncio.to_thread(_get_connection_by_id_sync, str(conn_summary["id"]), user_id)
    if not full_conn:
        raise HTTPException(status_code=404, detail="GitHub connection not found.")
    token = decrypt_github_token(full_conn["access_token_enc"])
    return full_conn, token


async def _load_repo_files(project_id: str, project_title: str, turn_id: str | None = None) -> dict[str, str]:
    artifact = await _resolve_project_artifact(project_id, turn_id=turn_id)
    files = artifact.get("generated_files") or {}
    if not files:
        raise HTTPException(status_code=404, detail="Generate a prototype before syncing to GitHub.")
    try:
        return build_project_repo_files(files, artifact.get("generated_dependencies") or {}, project_title)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


def _oauth_popup_html(ok: bool, message: str, origin: str, connection: dict[str, Any] | None = None) -> str:
    safe_origin = origin if origin.startswith(("http://", "https://")) else "*"
    payload_json = json.dumps({
        "type": "forge-github-connected",
        "ok": ok,
        "message": message,
        "connection": connection,
    })
    safe_title = "GitHub Connected" if ok else "GitHub Connection Error"
    safe_msg = html.escape(message)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{safe_title}</title>
  <style>
    body {{ margin: 0; font-family: ui-sans-serif, system-ui, sans-serif; background: #090d16; color: #f8fafc; display: grid; place-items: center; min-height: 100vh; text-align: center; padding: 24px; }}
    .card {{ max-width: 360px; padding: 24px; border-radius: 16px; background: #101626; border: 1px solid rgba(255,255,255,0.1); }}
    p {{ color: #94a3b8; font-size: 14px; line-height: 1.5; }}
  </style>
</head>
<body>
  <div class="card">
    <h3>{safe_title}</h3>
    <p>{safe_msg}</p>
  </div>
  <script>
    (function () {{
      var data = {payload_json};
      try {{
        if (window.opener) {{
          window.opener.postMessage(data, {json.dumps(safe_origin)});
        }}
      }} catch (e) {{
        try {{
          if (window.opener) window.opener.postMessage(data, '*');
        }} catch (_) {{}}
      }}
      setTimeout(function () {{ window.close(); }}, 250);
    }})();
  </script>
</body>
</html>"""


@router.get("/github/oauth/start")
async def start_github_oauth(
    request: Request,
    project_id: str | None = Query(default=None),
    origin: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns a GitHub OAuth authorization URL so the UI can open a centered popup."""
    if not is_github_oauth_configured():
        raise HTTPException(
            status_code=503,
            detail="GitHub OAuth is not configured on the server (missing GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET).",
        )
    resolved_origin = (origin or "").strip() or (request.headers.get("origin") or settings.frontend_url).strip()
    state_token = sign_oauth_state({
        "uid": current_user.id,
        "pid": project_id or "",
        "origin": resolved_origin,
    })
    redirect_uri = _resolve_oauth_redirect_uri(request)
    try:
        authorize_url = build_authorize_url(state_token, redirect_uri)
    except GitHubConfigError as err:
        raise HTTPException(status_code=503, detail=str(err))
    return {"authorize_url": authorize_url}


@router.get("/github/oauth/callback", name="github_oauth_callback", response_class=HTMLResponse)
async def github_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
):
    """GitHub OAuth redirect handler: exchanges code, encrypts token, and notifies opener popup."""
    origin = settings.frontend_url
    try:
        state_payload = verify_oauth_state(state or "")
        origin = state_payload.get("origin") or settings.frontend_url
        user_id = str(state_payload.get("uid") or "")
        if not user_id:
            raise GitHubAPIError("Missing user reference in OAuth state.", status_code=400)

        if error:
            raise GitHubAPIError(error_description or f"GitHub authorization declined ({error}).", status_code=400)
        if not code:
            raise GitHubAPIError("Missing GitHub authorization code.", status_code=400)

        redirect_uri = _resolve_oauth_redirect_uri(request)
        token_data = await exchange_oauth_code(code, redirect_uri)
        access_token = token_data["access_token"]
        scopes = token_data.get("scope") or ""
        gh_user = await get_github_user(access_token)
        connection = await asyncio.to_thread(_upsert_github_connection_sync, user_id, gh_user, access_token, scopes)
        return HTMLResponse(
            content=_oauth_popup_html(
                True,
                f"Connected @{connection['github_login']}. Returning to ForgeUI...",
                origin,
                connection=connection,
            )
        )
    except GitHubAPIError as err:
        return HTMLResponse(content=_oauth_popup_html(False, str(err), origin), status_code=200)
    except Exception as err:
        return HTMLResponse(content=_oauth_popup_html(False, f"Unexpected OAuth error: {err}", origin), status_code=200)


@router.get("/github/connections/{connection_id}/repos")
async def get_github_repositories(
    connection_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Lists repositories accessible to the selected connected GitHub account."""
    conn = await asyncio.to_thread(_get_connection_by_id_sync, connection_id, current_user.id)
    if not conn:
        raise HTTPException(status_code=404, detail="GitHub account connection not found.")
    try:
        token = decrypt_github_token(conn["access_token_enc"])
        repos = await list_user_repos(token)
        return {"repos": repos}
    except GitHubAPIError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.delete("/github/connections/{connection_id}")
async def disconnect_github_account(
    connection_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Disconnects a GitHub account for the current user."""
    conn = await asyncio.to_thread(_get_connection_by_id_sync, connection_id, current_user.id)
    if not conn:
        raise HTTPException(status_code=404, detail="GitHub connection not found.")

    def _delete():
        supabase.table("github_connections").delete().eq("id", connection_id).eq("user_id", current_user.id).execute()
        return {"disconnected": True, "id": connection_id}

    return await asyncio.to_thread(_delete)


@router.get("/projects/{project_id}/github/status")
async def get_project_github_status(
    project_id: str,
    turn_id: str | None = Query(default=None),
    connection_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns connected GitHub accounts, linked repo metadata, and live file diff status."""
    project = await assert_project_access(project_id, current_user, required_role="viewer")
    connections, sync_row = await asyncio.gather(
        asyncio.to_thread(_get_user_connections_sync, current_user.id),
        asyncio.to_thread(_get_project_sync_sync, project_id),
    )

    clean_connections = [
        {
            "id": str(c["id"]),
            "github_user_id": c["github_user_id"],
            "github_login": c["github_login"],
            "github_name": c.get("github_name"),
            "avatar_url": c.get("avatar_url"),
        }
        for c in connections
    ]

    sync_payload: dict[str, Any] | None = None
    diff_payload: dict[str, Any] | None = None
    sync_error: str | None = None

    if sync_row:
        sync_payload = {
            "id": str(sync_row["id"]),
            "connection_id": str(sync_row["connection_id"]),
            "repo_owner": sync_row["repo_owner"],
            "repo_name": sync_row["repo_name"],
            "repo_full_name": sync_row["repo_full_name"],
            "repo_url": sync_row["repo_url"],
            "is_private": bool(sync_row.get("is_private", True)),
            "branch": sync_row.get("default_branch") or "main",
            "last_synced_commit_sha": sync_row.get("last_synced_commit_sha"),
            "last_synced_at": sync_row.get("last_synced_at"),
        }

        if clean_connections:
            try:
                _, token = await _resolve_user_token_and_connection(
                    current_user.id,
                    requested_connection_id=connection_id,
                    sync_row=sync_row,
                )
                repo_files = await _load_repo_files(
                    project_id,
                    project.get("title") or "ForgeUI Prototype",
                    turn_id=turn_id,
                )
                diff_payload = await compute_repo_diff(
                    token=token,
                    owner=sync_row["repo_owner"],
                    repo=sync_row["repo_name"],
                    branch=sync_row.get("default_branch") or "main",
                    local_files=repo_files,
                )
            except HTTPException as http_err:
                if http_err.status_code != 404:
                    sync_error = str(http_err.detail)
            except GitHubAPIError as gh_err:
                sync_error = str(gh_err)

    return {
        "oauth_configured": is_github_oauth_configured(),
        "connections": clean_connections,
        "sync": sync_payload,
        "diff": diff_payload,
        "error": sync_error,
    }


@router.post("/projects/{project_id}/github/repos")
async def create_and_push_project_repo(
    project_id: str,
    payload: CreateGitHubRepoRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Creates a brand-new GitHub repository, links it, and pushes the full project in one atomic commit."""
    project = await assert_project_access(project_id, current_user, required_role="editor")
    conn, token = await _resolve_user_token_and_connection(current_user.id, payload.connection_id)
    title = project.get("title") or "ForgeUI Prototype"
    repo_files = await _load_repo_files(project_id, title, turn_id=payload.turn_id)

    try:
        repo = await create_repository(
            token=token,
            name=sanitize_repo_name(payload.name),
            description=payload.description,
            private=payload.private,
        )
        push_res = await commit_and_push_files(
            token=token,
            owner=repo["owner"] or conn["github_login"],
            repo=repo["name"],
            branch=repo["default_branch"] or "main",
            local_files=repo_files,
            commit_message=payload.commit_message or "Initial commit from ForgeUI",
        )
    except GitHubAPIError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))

    now_iso = datetime.now(timezone.utc).isoformat()
    sync_record = {
        "project_id": project_id,
        "connection_id": str(conn["id"]),
        "repo_owner": repo["owner"] or conn["github_login"],
        "repo_name": repo["name"],
        "repo_full_name": repo["full_name"],
        "repo_url": repo["html_url"],
        "is_private": bool(repo["private"]),
        "default_branch": repo["default_branch"] or "main",
        "last_synced_commit_sha": push_res.get("commit_sha"),
        "last_synced_tree_sha": push_res.get("tree_sha"),
        "last_synced_at": now_iso,
        "created_by": current_user.id,
        "updated_at": now_iso,
    }

    saved = await asyncio.to_thread(
        lambda: supabase.table("project_github_syncs")
        .upsert(sync_record, on_conflict="project_id")
        .execute()
        .data[0]
    )

    return {
        "sync": {
            "id": str(saved["id"]),
            "connection_id": str(saved["connection_id"]),
            "repo_owner": saved["repo_owner"],
            "repo_name": saved["repo_name"],
            "repo_full_name": saved["repo_full_name"],
            "repo_url": saved["repo_url"],
            "is_private": bool(saved["is_private"]),
            "branch": saved["default_branch"],
            "last_synced_commit_sha": saved.get("last_synced_commit_sha"),
            "last_synced_at": saved.get("last_synced_at"),
        },
        "commit_sha": push_res.get("commit_sha"),
        "commit_url": push_res.get("commit_url"),
    }


@router.post("/projects/{project_id}/github/link")
async def link_existing_project_repo(
    project_id: str,
    payload: LinkGitHubRepoRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Links an existing GitHub repository (`owner/repo`) to the project without immediately overwriting it."""
    await assert_project_access(project_id, current_user, required_role="editor")
    if "/" not in payload.repo_full_name:
        raise HTTPException(status_code=400, detail="Repository must be formatted as owner/name.")
    owner, repo_name = [part.strip() for part in payload.repo_full_name.split("/", 1)]
    conn, token = await _resolve_user_token_and_connection(current_user.id, payload.connection_id)

    try:
        repo = await get_repository(token, owner, repo_name)
    except GitHubAPIError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))

    now_iso = datetime.now(timezone.utc).isoformat()
    sync_record = {
        "project_id": project_id,
        "connection_id": str(conn["id"]),
        "repo_owner": repo["owner"],
        "repo_name": repo["name"],
        "repo_full_name": repo["full_name"],
        "repo_url": repo["html_url"],
        "is_private": bool(repo["private"]),
        "default_branch": repo["default_branch"] or "main",
        "last_synced_commit_sha": None,
        "last_synced_tree_sha": None,
        "last_synced_at": None,
        "created_by": current_user.id,
        "updated_at": now_iso,
    }
    saved = await asyncio.to_thread(
        lambda: supabase.table("project_github_syncs")
        .upsert(sync_record, on_conflict="project_id")
        .execute()
        .data[0]
    )
    return {
        "sync": {
            "id": str(saved["id"]),
            "connection_id": str(saved["connection_id"]),
            "repo_owner": saved["repo_owner"],
            "repo_name": saved["repo_name"],
            "repo_full_name": saved["repo_full_name"],
            "repo_url": saved["repo_url"],
            "is_private": bool(saved["is_private"]),
            "branch": saved["default_branch"],
            "last_synced_commit_sha": saved.get("last_synced_commit_sha"),
            "last_synced_at": saved.get("last_synced_at"),
        }
    }


@router.delete("/projects/{project_id}/github/link")
async def unlink_project_repo(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Unlinks the GitHub repository from this project (never deletes the remote repository)."""
    await assert_project_access(project_id, current_user, required_role="editor")
    await asyncio.to_thread(
        lambda: supabase.table("project_github_syncs").delete().eq("project_id", project_id).execute()
    )
    return {"unlinked": True}


@router.post("/projects/{project_id}/github/push")
async def push_project_changes_to_github(
    project_id: str,
    payload: PushGitHubRepoRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Pushes all local changes to the linked GitHub repository branch."""
    project = await assert_project_access(project_id, current_user, required_role="editor")
    sync_row = await asyncio.to_thread(_get_project_sync_sync, project_id)
    if not sync_row:
        raise HTTPException(status_code=404, detail="No GitHub repository is linked to this project.")

    conn, token = await _resolve_user_token_and_connection(
        current_user.id,
        requested_connection_id=payload.connection_id,
        sync_row=sync_row,
    )
    repo_files = await _load_repo_files(
        project_id,
        project.get("title") or "ForgeUI Prototype",
        turn_id=payload.turn_id,
    )

    try:
        push_res = await commit_and_push_files(
            token=token,
            owner=sync_row["repo_owner"],
            repo=sync_row["repo_name"],
            branch=sync_row.get("default_branch") or "main",
            local_files=repo_files,
            commit_message=payload.commit_message,
        )
    except GitHubAPIError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))

    now_iso = datetime.now(timezone.utc).isoformat()
    await asyncio.to_thread(
        lambda: supabase.table("project_github_syncs")
        .update({
            "connection_id": str(conn["id"]),
            "last_synced_commit_sha": push_res.get("commit_sha"),
            "last_synced_tree_sha": push_res.get("tree_sha"),
            "last_synced_at": now_iso,
            "updated_at": now_iso,
        })
        .eq("project_id", project_id)
        .execute()
    )

    return {
        "pushed": push_res["pushed"],
        "commit_sha": push_res.get("commit_sha"),
        "commit_url": push_res.get("commit_url"),
        "files_uploaded": push_res.get("files_uploaded", 0),
        "last_synced_at": now_iso,
    }
