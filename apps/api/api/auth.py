"""
FastAPI authentication & project ownership guards backed by Supabase Auth.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import create_client

from config import get_settings

settings = get_settings()
_supabase = create_client(
    settings.supabase_url,
    settings.supabase_secret_key.get_secret_value(),
)

_bearer_scheme = HTTPBearer(auto_error=False)

# Short-lived in-memory token verification cache (token_sha256 -> (expires_at, AuthenticatedUser))
_TOKEN_CACHE: dict[str, tuple[float, "AuthenticatedUser"]] = {}
_TOKEN_CACHE_TTL_SECONDS = 60.0
_TOKEN_CACHE_MAX_ENTRIES = 512


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
    role: Literal["admin", "user"]
    is_admin: bool
    pro_access: bool = False
    full_name: str | None = None
    builds_used: int = 0
    build_limit: int = 3

    @property
    def is_unlimited(self) -> bool:
        return bool(self.pro_access or self.is_admin)

    @property
    def builds_remaining(self) -> int | None:
        if self.is_unlimited:
            return None
        return max(0, self.build_limit - self.builds_used)


def invalidate_auth_cache() -> None:
    """Clears the short-lived token cache (e.g. immediately after admin approves/revokes Pro access)."""
    _TOKEN_CACHE.clear()


def _extract_jwt_exp(token: str) -> float | None:
    """Reads the unverified JWT `exp` claim strictly to cap local cache TTL."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        exp = payload.get("exp")
        return float(exp) if isinstance(exp, (int, float)) else None
    except Exception:
        return None


def _verify_token_sync(token: str) -> AuthenticatedUser:
    """Verifies a Supabase access token against Supabase Auth and resolves user role."""
    try:
        user_resp = _supabase.auth.get_user(token)
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token.",
        ) from exc

    user_obj = getattr(user_resp, "user", None)
    if not user_obj or not getattr(user_obj, "id", None):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token.",
        )

    user_id = str(user_obj.id)
    email = (getattr(user_obj, "email", None) or "").strip().lower()
    user_meta = getattr(user_obj, "user_metadata", None) or {}
    full_name = (
        user_meta.get("full_name")
        or user_meta.get("name")
        or user_meta.get("user_name")
        or (email.split("@")[0] if email else None)
    )
    is_admin = email in settings.admin_email_set
    pro_access = is_admin
    builds_used = 0
    build_limit = 3

    # Load role, pro_access, & Beta build quota from public.profiles
    try:
        prof = (
            _supabase.table("profiles")
            .select("role, pro_access, full_name, builds_used, build_limit")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        if prof.data:
            row = prof.data[0]
            if row.get("role") == "admin":
                is_admin = True
            if is_admin or bool(row.get("pro_access")):
                pro_access = True
            if row.get("full_name"):
                full_name = row["full_name"]
            if row.get("builds_used") is not None:
                builds_used = int(row["builds_used"])
            if row.get("build_limit") is not None:
                build_limit = int(row["build_limit"])
    except Exception:
        pass

    return AuthenticatedUser(
        id=user_id,
        email=email,
        role="admin" if is_admin else "user",
        is_admin=is_admin,
        pro_access=pro_access,
        full_name=full_name,
        builds_used=builds_used,
        build_limit=build_limit,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency returning the authenticated Supabase user from the Bearer JWT."""
    if not credentials or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    token = credentials.credentials.strip()
    token_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()

    cached = _TOKEN_CACHE.get(token_key)
    if cached and cached[0] > now:
        return cached[1]

    user = await asyncio.to_thread(_verify_token_sync, token)

    jwt_exp = _extract_jwt_exp(token)
    cache_until = now + _TOKEN_CACHE_TTL_SECONDS
    if jwt_exp is not None:
        cache_until = min(cache_until, jwt_exp)

    if cache_until > now:
        if len(_TOKEN_CACHE) >= _TOKEN_CACHE_MAX_ENTRIES:
            # Evict expired entries first, else clear oldest half
            expired = [k for k, (exp_ts, _) in _TOKEN_CACHE.items() if exp_ts <= now]
            for k in expired:
                _TOKEN_CACHE.pop(k, None)
            if len(_TOKEN_CACHE) >= _TOKEN_CACHE_MAX_ENTRIES:
                _TOKEN_CACHE.clear()
        _TOKEN_CACHE[token_key] = (cache_until, user)

    return user


async def require_admin(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """FastAPI dependency that restricts an endpoint to admin users."""
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return user


def _fetch_project_for_access_sync(project_id: str) -> dict[str, Any] | None:
    res = (
        _supabase.table("projects")
        .select("id, owner_id, title, created_at")
        .eq("id", project_id)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


async def assert_project_access(
    project_id: str,
    user: AuthenticatedUser,
) -> dict[str, Any]:
    """
    Verifies that `project_id` exists and belongs to `user`.
    Raises 404 if not found or 403 if the caller does not own the project.
    """
    project = await asyncio.to_thread(_fetch_project_for_access_sync, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    owner_id = str(project.get("owner_id") or "")
    if owner_id != user.id:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this project.",
        )

    return project
