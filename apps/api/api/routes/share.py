# api/routes/share.py
"""
Project Sharing & Public Viewer Endpoints for ForgeUI.

Provides:
1. Authenticated collaborator management (invite by email, role updates, removal).
2. Authenticated public view-only link toggle & secure token generation/rotation.
3. Unauthenticated public viewer endpoint (`GET /share/{share_token}`) serving the
   compiled read-only Vite preview bundle without requiring login or leaking code/prompts.
"""

from __future__ import annotations

import asyncio
import re
import secrets
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from supabase import create_client

from api.auth import AuthenticatedUser, assert_project_access, get_current_user
from config import get_settings
from services.ast_validator import (
    heal_disallowed_package_imports,
    heal_esm_exports_and_imports,
    heal_missing_relative_imports,
)
from services.email_service import send_collaborator_invite_email
from services.export_service import (
    build_project_zip_bytes,
    build_standalone_html_bytes,
    slugify_project_filename,
)
from services.vite_builder import build_vite_bundle

router = APIRouter()
settings = get_settings()
supabase = create_client(
    settings.supabase_url,
    settings.supabase_secret_key.get_secret_value(),
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PublicShareUpdateRequest(BaseModel):
    enabled: bool
    regenerate_token: bool = False


class CollaboratorInviteRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    role: Literal["editor", "viewer"] = "viewer"


class CollaboratorRoleUpdateRequest(BaseModel):
    role: Literal["editor", "viewer"]


def _name_from_email(email: str) -> str:
    local = (email or "").split("@")[0]
    parts = [p for p in re.split(r"[._-]+", local) if p]
    return " ".join(p.capitalize() for p in parts) or email


def _lookup_profiles_by_ids_and_emails(
    user_ids: list[str],
    emails: list[str],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_id: dict[str, dict[str, Any]] = {}
    by_email: dict[str, dict[str, Any]] = {}
    try:
        if user_ids:
            res = (
                supabase.table("profiles")
                .select("id, email, full_name, avatar_url")
                .in_("id", list(set(user_ids)))
                .execute()
            )
            for row in res.data or []:
                by_id[str(row["id"])] = row
                if row.get("email"):
                    by_email[row["email"].strip().lower()] = row
    except Exception:
        pass

    missing_emails = [e for e in set(emails) if e and e not in by_email]
    if missing_emails:
        try:
            for em in missing_emails:
                res = (
                    supabase.table("profiles")
                    .select("id, email, full_name, avatar_url")
                    .ilike("email", em)
                    .limit(1)
                    .execute()
                )
                if res.data:
                    row = res.data[0]
                    by_id[str(row["id"])] = row
                    by_email[em] = row
        except Exception:
            pass
    return by_id, by_email


def _build_share_settings_sync(project: dict[str, Any]) -> dict[str, Any]:
    project_id = str(project["id"])
    owner_id = str(project.get("owner_id") or "")

    collab_res = (
        supabase.table("project_collaborators")
        .select("id, project_id, email, user_id, role, created_at")
        .eq("project_id", project_id)
        .order("created_at", desc=False)
        .execute()
    )
    collab_rows = collab_res.data or []

    user_ids = [owner_id] + [str(r["user_id"]) for r in collab_rows if r.get("user_id")]
    emails = [(r.get("email") or "").strip().lower() for r in collab_rows if r.get("email")]
    by_id, by_email = _lookup_profiles_by_ids_and_emails(user_ids, emails)

    owner_prof = by_id.get(owner_id) or {}
    owner_email = (owner_prof.get("email") or "").strip().lower()
    owner_name = owner_prof.get("full_name") or (_name_from_email(owner_email) if owner_email else "Workspace Owner")

    collaborators = []
    for row in collab_rows:
        em = (row.get("email") or "").strip().lower()
        uid = str(row["user_id"]) if row.get("user_id") else None
        prof = (by_id.get(uid) if uid else None) or by_email.get(em) or {}
        resolved_uid = uid or (str(prof["id"]) if prof.get("id") else None)
        collaborators.append({
            "id": str(row["id"]),
            "user_id": resolved_uid,
            "email": em,
            "name": prof.get("full_name") or _name_from_email(em),
            "avatar_url": prof.get("avatar_url"),
            "role": row.get("role") if row.get("role") in ("editor", "viewer") else "viewer",
            "pending": resolved_uid is None,
            "created_at": row.get("created_at"),
        })

    return {
        "project_id": project_id,
        "title": project.get("title") or "Untitled Prototype",
        "access_role": project.get("_access_role") or "owner",
        "owner": {
            "id": owner_id,
            "name": owner_name,
            "email": owner_email,
            "avatar_url": owner_prof.get("avatar_url"),
        },
        "public_share_enabled": bool(project.get("public_share_enabled", False)),
        "public_share_token": project.get("public_share_token"),
        "collaborators": collaborators,
    }


@router.get("/projects/{project_id}/share")
async def get_project_share_settings(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns collaborator list and public view-only link settings for a project."""
    project = await assert_project_access(project_id, current_user, required_role="viewer")
    return await asyncio.to_thread(_build_share_settings_sync, project)


@router.patch("/projects/{project_id}/share/public")
async def update_public_share_settings(
    project_id: str,
    payload: PublicShareUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Enables/disables (or rotates) the public view-only share link for a project (owner only)."""
    project = await assert_project_access(project_id, current_user, required_role="owner")

    token = project.get("public_share_token")
    if payload.regenerate_token or (payload.enabled and not token):
        token = secrets.token_urlsafe(16)

    def _update():
        res = (
            supabase.table("projects")
            .update({
                "public_share_enabled": payload.enabled,
                "public_share_token": token,
            })
            .eq("id", project_id)
            .execute()
        )
        updated = res.data[0] if res.data else {**project, "public_share_enabled": payload.enabled, "public_share_token": token}
        updated["_access_role"] = "owner"
        return _build_share_settings_sync(updated)

    return await asyncio.to_thread(_update)


@router.post("/projects/{project_id}/share/collaborators")
async def invite_project_collaborator(
    project_id: str,
    payload: CollaboratorInviteRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Invites a collaborator by email with editor or viewer role and dispatches an invite email (owner only)."""
    project = await assert_project_access(project_id, current_user, required_role="owner")
    email = payload.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if email == (current_user.email or "").strip().lower():
        raise HTTPException(status_code=400, detail="You are already the owner of this project.")

    req_origin = (request.headers.get("origin") or "").strip().rstrip("/")
    app_origin = req_origin if req_origin.startswith(("http://", "https://")) else settings.frontend_url
    project_title = project.get("title") or "Untitled Prototype"
    inviter_name = current_user.full_name or _name_from_email(current_user.email)

    def _invite():
        # Auto-link if an account with this email already exists in public.profiles
        matched_uid = None
        matched_name = _name_from_email(email)
        matched_avatar = None
        try:
            prof_res = (
                supabase.table("profiles")
                .select("id, full_name, avatar_url")
                .ilike("email", email)
                .limit(1)
                .execute()
            )
            if prof_res.data:
                matched_uid = str(prof_res.data[0]["id"])
                matched_name = prof_res.data[0].get("full_name") or matched_name
                matched_avatar = prof_res.data[0].get("avatar_url")
        except Exception:
            pass

        # Dispatch real collaboration invite email (Resend -> SMTP -> Supabase Auth mailer)
        delivery = send_collaborator_invite_email(
            to_email=email,
            project_id=project_id,
            project_title=project_title,
            inviter_name=inviter_name,
            role=payload.role,
            app_origin=app_origin,
            existing_user_id=matched_uid,
        )
        linked_uid = matched_uid or delivery.get("linked_user_id")

        existing = (
            supabase.table("project_collaborators")
            .select("id")
            .eq("project_id", project_id)
            .ilike("email", email)
            .limit(1)
            .execute()
        )
        if existing.data:
            cid = existing.data[0]["id"]
            res = (
                supabase.table("project_collaborators")
                .update({
                    "role": payload.role,
                    "user_id": linked_uid,
                    "updated_at": "NOW()",
                })
                .eq("id", cid)
                .execute()
            )
            row = res.data[0]
        else:
            res = (
                supabase.table("project_collaborators")
                .insert({
                    "project_id": project_id,
                    "email": email,
                    "user_id": linked_uid,
                    "role": payload.role,
                    "invited_by": current_user.id,
                })
                .execute()
            )
            row = res.data[0]

        return {
            "id": str(row["id"]),
            "user_id": linked_uid,
            "email": email,
            "name": matched_name,
            "avatar_url": matched_avatar,
            "role": row["role"],
            "pending": matched_uid is None,
            "created_at": row.get("created_at"),
            "email_sent": bool(delivery.get("email_sent")),
            "email_provider": delivery.get("provider"),
            "email_error": delivery.get("error"),
            "invite_url": delivery.get("invite_url"),
        }

    return await asyncio.to_thread(_invite)


@router.patch("/projects/{project_id}/share/collaborators/{collaborator_id}")
async def update_project_collaborator_role(
    project_id: str,
    collaborator_id: str,
    payload: CollaboratorRoleUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Updates an existing collaborator's role between editor and viewer (owner only)."""
    await assert_project_access(project_id, current_user, required_role="owner")

    def _update():
        res = (
            supabase.table("project_collaborators")
            .update({"role": payload.role, "updated_at": "NOW()"})
            .eq("id", collaborator_id)
            .eq("project_id", project_id)
            .execute()
        )
        if not res.data:
            raise HTTPException(status_code=404, detail="Collaborator not found.")
        return {"id": str(res.data[0]["id"]), "role": res.data[0]["role"]}

    return await asyncio.to_thread(_update)


@router.delete("/projects/{project_id}/share/collaborators/{collaborator_id}")
async def remove_project_collaborator(
    project_id: str,
    collaborator_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Removes a collaborator from the project (owner only)."""
    await assert_project_access(project_id, current_user, required_role="owner")

    def _delete():
        supabase.table("project_collaborators").delete().eq("id", collaborator_id).eq("project_id", project_id).execute()
        return {"removed": True, "id": collaborator_id}

    return await asyncio.to_thread(_delete)


def _extract_latest_artifact_from_messages_sync(
    project_id: str,
    turn_id: str | None = None,
) -> dict[str, Any]:
    """Loads active (or specific `turn_id`) generated_files, react_code, dependencies, and routes from public.messages."""
    res = (
        supabase.table("messages")
        .select("id, role, metadata, created_at")
        .eq("project_id", project_id)
        .eq("role", "assistant")
        .order("created_at", desc=True)
        .limit(40 if turn_id else 25)
        .execute()
    )
    rows = res.data or []
    clean_tid = (turn_id or "").strip()

    def _row_to_artifact(row: dict[str, Any]) -> dict[str, Any] | None:
        meta = row.get("metadata") or {}
        if not isinstance(meta, dict):
            return None
        files = meta.get("generated_files")
        react_code = meta.get("react_code")
        if (isinstance(files, dict) and files) or (isinstance(react_code, str) and react_code.strip()):
            bp = meta.get("blueprint") or {}
            routes = meta.get("routes") or (bp.get("routes") if isinstance(bp, dict) else None) or []
            return {
                "generated_files": files if isinstance(files, dict) and files else {"src/App.tsx": react_code},
                "generated_dependencies": meta.get("generated_dependencies") or {},
                "routes": routes,
                "updated_at": row.get("created_at"),
            }
        return None

    if clean_tid:
        for row in rows:
            meta = row.get("metadata") or {}
            if not isinstance(meta, dict):
                continue
            if str(meta.get("turn_id") or "") == clean_tid or str(row.get("id") or "") == clean_tid:
                art = _row_to_artifact(row)
                if art:
                    return art

    for row in rows:
        art = _row_to_artifact(row)
        if art:
            return art
    return {}


async def _resolve_project_artifact(project_id: str, created_at: Any = None, turn_id: str | None = None) -> dict[str, Any]:
    artifact = await asyncio.to_thread(_extract_latest_artifact_from_messages_sync, project_id, turn_id)
    if artifact.get("generated_files"):
        return artifact

    # Fallback to in-memory RunManager cache if run just finished or hasn't persisted
    try:
        from services.run_manager import run_manager
        run = run_manager._runs.get(project_id)
        if run and (run.final_generated_files or run.final_react_code):
            return {
                "generated_files": dict(run.final_generated_files) if run.final_generated_files else {"src/App.tsx": run.final_react_code},
                "generated_dependencies": dict(run.final_generated_dependencies or {}),
                "routes": list(run.final_routes or []),
                "updated_at": created_at,
            }
    except Exception:
        pass

    # Fallback to LangGraph checkpointer state if messages didn't persist generated_files
    try:
        from graph import get_graph

        app = await get_graph()
        state = await asyncio.wait_for(
            app.aget_state({"configurable": {"thread_id": f"thread-{project_id}"}}),
            timeout=2.5,
        )
        vals = (state.values or {}) if state else {}
        files = vals.get("generated_files")
        react_code = vals.get("react_code")
        if (isinstance(files, dict) and files) or react_code:
            return {
                "generated_files": files if isinstance(files, dict) and files else {"src/App.tsx": react_code},
                "generated_dependencies": vals.get("generated_dependencies") or {},
                "routes": vals.get("routes") or (vals.get("blueprint") or {}).get("routes") or [],
                "updated_at": created_at,
            }
    except Exception as err:
        print(f"[share] Checkpointer fallback skipped: {err}")

    return {}


@router.get("/projects/{project_id}/export/zip")
async def export_project_zip(
    project_id: str,
    turn_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Exports the complete runnable Vite + React + TypeScript + Tailwind repository as a `.zip` archive."""
    project = await assert_project_access(project_id, current_user, required_role="viewer")
    artifact = await _resolve_project_artifact(project_id, project.get("created_at"), turn_id=turn_id)
    files = artifact.get("generated_files") or {}
    if not files:
        raise HTTPException(status_code=404, detail="No generated source files found to export.")

    title = project.get("title") or "ForgeUI Prototype"
    try:
        zip_bytes = await asyncio.to_thread(
            build_project_zip_bytes,
            files,
            artifact.get("generated_dependencies") or {},
            title,
        )
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Failed to package project ZIP: {err}")

    filename = f"{slugify_project_filename(title)}.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/projects/{project_id}/export/html")
async def export_project_standalone_html(
    project_id: str,
    turn_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Compiles and exports the prototype as a single self-contained standalone `.html` file."""
    project = await assert_project_access(project_id, current_user, required_role="viewer")
    artifact = await _resolve_project_artifact(project_id, project.get("created_at"), turn_id=turn_id)
    files = artifact.get("generated_files") or {}
    if not files:
        raise HTTPException(status_code=404, detail="No generated source files found to export.")

    title = project.get("title") or "ForgeUI Prototype"
    try:
        html_bytes = await asyncio.to_thread(
            build_standalone_html_bytes,
            files,
            artifact.get("generated_dependencies") or {},
            title,
        )
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Failed to compile standalone HTML: {err}")

    filename = f"{slugify_project_filename(title)}.html"
    return Response(
        content=html_bytes,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/share/{share_token}")
async def get_public_shared_project(share_token: str):
    """
    UNAUTHENTICATED public read-only viewer endpoint.
    Resolves `share_token`, verifies `public_share_enabled=true`, compiles/retrieves the
    cached Vite bundle, and returns ONLY the compiled preview URL + display metadata
    (never source code, prompts, or private files).
    """
    clean_token = (share_token or "").strip()
    if not clean_token or len(clean_token) > 128:
        raise HTTPException(status_code=404, detail="Shared prototype not found.")

    def _fetch_project():
        res = (
            supabase.table("projects")
            .select("id, owner_id, title, public_share_enabled, public_share_token, created_at")
            .eq("public_share_token", clean_token)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    project = await asyncio.to_thread(_fetch_project)
    if not project or not project.get("public_share_enabled"):
        raise HTTPException(
            status_code=404,
            detail="This shared link is unavailable or has been disabled by the owner.",
        )

    project_id = str(project["id"])
    artifact = await _resolve_project_artifact(project_id, project.get("created_at"))

    # Resolve owner display name
    def _owner_name():
        try:
            p = (
                supabase.table("profiles")
                .select("full_name, email")
                .eq("id", project["owner_id"])
                .limit(1)
                .execute()
            )
            if p.data:
                return p.data[0].get("full_name") or _name_from_email(p.data[0].get("email") or "")
        except Exception:
            pass
        return "ForgeUI Creator"

    owner_name = await asyncio.to_thread(_owner_name)
    files = artifact.get("generated_files") or {}
    deps = artifact.get("generated_dependencies") or {}

    if not files:
        return {
            "project_id": project_id,
            "title": project.get("title") or "Untitled Prototype",
            "owner_name": owner_name,
            "routes": [],
            "has_preview": False,
            "bundle_id": None,
            "preview_path": None,
            "updated_at": project.get("created_at"),
        }

    def _compile_bundle():
        res = build_vite_bundle(files, deps)
        if not res["ok"] and res.get("error"):
            healed, r1 = heal_disallowed_package_imports(files)
            healed, r2 = heal_missing_relative_imports(healed)
            healed, r3 = heal_esm_exports_and_imports(healed)
            if len(r1) + len(r2) + len(r3) > 0:
                res = build_vite_bundle(healed, deps)
        return res

    build_res = await asyncio.to_thread(_compile_bundle)
    if not build_res.get("ok"):
        raise HTTPException(
            status_code=500,
            detail="Could not compile the shared preview right now.",
        )

    return {
        "project_id": project_id,
        "title": project.get("title") or "Untitled Prototype",
        "owner_name": owner_name,
        "routes": artifact.get("routes") or [{"path": "/", "label": "Overview"}],
        "has_preview": True,
        "bundle_id": build_res["bundle_id"],
        "preview_path": build_res["preview_path"],
        "updated_at": artifact.get("updated_at") or project.get("created_at"),
    }
