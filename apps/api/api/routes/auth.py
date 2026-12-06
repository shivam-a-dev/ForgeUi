from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from supabase import create_client

from api.auth import (
    AuthenticatedUser,
    get_current_user,
    invalidate_auth_cache,
    require_admin,
)
from config import get_settings

router = APIRouter(prefix="/auth")
settings = get_settings()
_supabase = create_client(
    settings.supabase_url,
    settings.supabase_secret_key.get_secret_value(),
)


class ProAccessRequestPayload(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=120)
    note: str | None = Field(default=None, max_length=300)


class AdminDecisionPayload(BaseModel):
    action: Literal["approve", "reject", "revoke"]


class AdminPreApprovePayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    company_name: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=300)


@router.get("/me")
async def get_me(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Returns the authenticated user's identity, role, Pro model access, and request status."""
    request_status = "approved" if current_user.pro_access else "none"
    if not current_user.pro_access:
        try:
            req_res = (
                _supabase.table("pro_access_requests")
                .select("status")
                .ilike("email", current_user.email)
                .limit(1)
                .execute()
            )
            if req_res.data and req_res.data[0].get("status"):
                request_status = req_res.data[0]["status"]
        except Exception:
            pass

    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_admin": current_user.is_admin,
        "pro_access": current_user.pro_access,
        "is_unlimited": current_user.is_unlimited,
        "builds_used": current_user.builds_used,
        "build_limit": current_user.build_limit,
        "builds_remaining": current_user.builds_remaining,
        "access_request_status": request_status,
    }


@router.post("/request-pro-access")
async def request_pro_access(
    payload: ProAccessRequestPayload,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Submits a request to unlock Pro models for the authenticated user."""
    if current_user.pro_access:
        return {
            "status": "approved",
            "pro_access": True,
            "message": "Pro model access is already unlocked for your account.",
        }

    cleaned_company = (payload.company_name or "").strip()
    if len(cleaned_company) < 2:
        raise HTTPException(
            status_code=400,
            detail="Company or organization name is required.",
        )

    cleaned_note = (payload.note or "").strip() or None
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        existing = (
            _supabase.table("pro_access_requests")
            .select("id, status")
            .ilike("email", current_user.email)
            .limit(1)
            .execute()
        )
        if existing.data:
            row = existing.data[0]
            if row.get("status") == "approved":
                _supabase.table("profiles").update(
                    {"pro_access": True, "updated_at": now_iso}
                ).eq("id", current_user.id).execute()
                invalidate_auth_cache()
                return {
                    "status": "approved",
                    "pro_access": True,
                    "message": "Pro model access is approved for your account.",
                }

            _supabase.table("pro_access_requests").update(
                {
                    "user_id": current_user.id,
                    "full_name": current_user.full_name,
                    "company_name": cleaned_company,
                    "note": cleaned_note,
                    "status": "pending",
                    "updated_at": now_iso,
                }
            ).eq("id", row["id"]).execute()
        else:
            _supabase.table("pro_access_requests").insert(
                {
                    "user_id": current_user.id,
                    "email": current_user.email,
                    "full_name": current_user.full_name,
                    "company_name": cleaned_company,
                    "note": cleaned_note,
                    "status": "pending",
                    "updated_at": now_iso,
                }
            ).execute()

        return {
            "status": "pending",
            "pro_access": False,
            "message": "Request submitted. We'll unlock Pro models for your account once approved.",
        }
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to submit access request: {exc}",
        ) from exc


@router.get("/admin/pro-requests")
async def list_pro_access_requests(
    _admin: AuthenticatedUser = Depends(require_admin),
):
    """Admin-only: lists all Pro model access requests and grants."""
    try:
        res = (
            _supabase.table("pro_access_requests")
            .select("id, user_id, email, full_name, company_name, note, status, reviewed_at, created_at, updated_at")
            .order("created_at", desc=True)
            .execute()
        )
        rows = res.data or []
        # Sort pending first, then approved, then rejected
        order_rank = {"pending": 0, "approved": 1, "rejected": 2}
        rows.sort(key=lambda r: (order_rank.get(r.get("status", ""), 3),))
        return {"requests": rows}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load access requests: {exc}") from exc


@router.post("/admin/pro-requests/{request_id}/decision")
async def decide_pro_access_request(
    request_id: str,
    payload: AdminDecisionPayload,
    admin: AuthenticatedUser = Depends(require_admin),
):
    """Admin-only: approves, rejects, or revokes Pro model access for a request."""
    try:
        res = (
            _supabase.table("pro_access_requests")
            .select("id, user_id, email")
            .eq("id", request_id)
            .limit(1)
            .execute()
        )
        if not res.data:
            raise HTTPException(status_code=404, detail="Access request not found.")

        req_row = res.data[0]
        target_email = (req_row.get("email") or "").strip().lower()
        target_user_id = req_row.get("user_id")
        now_iso = datetime.now(timezone.utc).isoformat()

        grant = payload.action == "approve"
        next_status = "approved" if grant else "rejected"

        _supabase.table("pro_access_requests").update(
            {
                "status": next_status,
                "reviewed_by": admin.id,
                "reviewed_at": now_iso,
                "updated_at": now_iso,
            }
        ).eq("id", request_id).execute()

        # Sync profiles.pro_access by user_id or email (never revoke an admin)
        if target_email not in settings.admin_email_set:
            if target_user_id:
                _supabase.table("profiles").update(
                    {"pro_access": grant, "updated_at": now_iso}
                ).eq("id", target_user_id).execute()
            elif target_email:
                _supabase.table("profiles").update(
                    {"pro_access": grant, "updated_at": now_iso}
                ).ilike("email", target_email).execute()

        invalidate_auth_cache()
        return {"id": request_id, "status": next_status, "pro_access": grant}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to update access request: {exc}") from exc


@router.post("/admin/pro-grant")
async def admin_preapprove_email(
    payload: AdminPreApprovePayload,
    admin: AuthenticatedUser = Depends(require_admin),
):
    """Admin-only: pre-approves or immediately grants Pro model access to any email address."""
    target_email = payload.email.strip().lower()
    if "@" not in target_email or "." not in target_email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    now_iso = datetime.now(timezone.utc).isoformat()
    cleaned_company = (payload.company_name or "").strip() or None
    note = (payload.note or "").strip() or "Granted by admin"

    try:
        # Check if user already has a profile
        prof_res = (
            _supabase.table("profiles")
            .select("id, full_name")
            .ilike("email", target_email)
            .limit(1)
            .execute()
        )
        matched_user_id = prof_res.data[0]["id"] if prof_res.data else None
        matched_name = prof_res.data[0].get("full_name") if prof_res.data else None

        existing = (
            _supabase.table("pro_access_requests")
            .select("id")
            .ilike("email", target_email)
            .limit(1)
            .execute()
        )
        if existing.data:
            _supabase.table("pro_access_requests").update(
                {
                    "user_id": matched_user_id,
                    "full_name": matched_name,
                    "company_name": cleaned_company,
                    "note": note,
                    "status": "approved",
                    "reviewed_by": admin.id,
                    "reviewed_at": now_iso,
                    "updated_at": now_iso,
                }
            ).eq("id", existing.data[0]["id"]).execute()
        else:
            _supabase.table("pro_access_requests").insert(
                {
                    "user_id": matched_user_id,
                    "email": target_email,
                    "full_name": matched_name,
                    "company_name": cleaned_company,
                    "note": note,
                    "status": "approved",
                    "reviewed_by": admin.id,
                    "reviewed_at": now_iso,
                    "updated_at": now_iso,
                }
            ).execute()

        if matched_user_id:
            _supabase.table("profiles").update(
                {"pro_access": True, "updated_at": now_iso}
            ).eq("id", matched_user_id).execute()

        invalidate_auth_cache()
        return {"email": target_email, "status": "approved", "pro_access": True}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to grant Pro access: {exc}") from exc
