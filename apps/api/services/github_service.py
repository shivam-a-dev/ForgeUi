# services/github_service.py
"""
Modular GitHub OAuth, Repository, Diff, and Atomic Push Service for ForgeUI.

Handles:
1. Signed OAuth state generation/verification + Fernet token encryption at rest.
2. GitHub OAuth code exchange and user profile lookup.
3. Creating/listing repositories cleanly via GitHub REST API v3.
4. Exact Git blob SHA-1 diffing against remote branch trees (zero guesswork).
5. Atomic multi-file commits via GitHub Git Data API (blobs -> tree -> commit -> ref).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from config import get_settings

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"

# Remote metadata paths preserved across pushes unless explicitly present in local files
_PRESERVED_REMOTE_PREFIXES = (".github/",)
_PRESERVED_REMOTE_FILES = {".gitignore", ".gitattributes", "LICENSE", "LICENSE.md", "LICENSE.txt"}


class GitHubConfigError(RuntimeError):
    """Raised when GitHub OAuth credentials are not configured in settings."""


class GitHubAPIError(RuntimeError):
    """Raised when GitHub returns a non-success response."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def is_github_oauth_configured() -> bool:
    settings = get_settings()
    cid = (settings.github_client_id or "").strip()
    csec = settings.github_client_secret.get_secret_value().strip() if settings.github_client_secret else ""
    return bool(cid and csec)


def _get_fernet() -> Fernet:
    settings = get_settings()
    raw_key = (
        settings.github_token_encryption_key.get_secret_value().strip()
        if settings.github_token_encryption_key
        else ""
    )
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    seed = settings.supabase_secret_key.get_secret_value()
    digest = hashlib.sha256(f"forgeui-github-token-key:{seed}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_github_token(token: str) -> str:
    return _get_fernet().encrypt(token.encode("utf-8")).decode("utf-8")


def decrypt_github_token(encrypted: str) -> str:
    try:
        return _get_fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")
    except InvalidToken as err:
        raise GitHubAPIError("Stored GitHub token could not be decrypted. Please reconnect GitHub.", status_code=401) from err


def sign_oauth_state(payload: dict[str, Any], ttl_seconds: int = 600) -> str:
    settings = get_settings()
    secret = settings.supabase_secret_key.get_secret_value().encode("utf-8")
    body = {
        **payload,
        "exp": int(time.time()) + ttl_seconds,
        "nonce": secrets.token_urlsafe(8),
    }
    raw = base64.urlsafe_b64encode(json.dumps(body, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(secret, raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_oauth_state(state_token: str) -> dict[str, Any]:
    settings = get_settings()
    secret = settings.supabase_secret_key.get_secret_value().encode("utf-8")
    if not state_token or "." not in state_token:
        raise GitHubAPIError("Invalid OAuth state parameter.", status_code=400)
    raw, sig = state_token.rsplit(".", 1)
    expected_sig = hmac.new(secret, raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise GitHubAPIError("OAuth state signature verification failed.", status_code=400)
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as err:
        raise GitHubAPIError("Malformed OAuth state payload.", status_code=400) from err
    if int(payload.get("exp") or 0) < int(time.time()):
        raise GitHubAPIError("GitHub login session expired. Please try connecting again.", status_code=400)
    return payload


def build_authorize_url(state_token: str, redirect_uri: str) -> str:
    if not is_github_oauth_configured():
        raise GitHubConfigError(
            "GitHub OAuth is not configured yet. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in apps/api/.env."
        )
    settings = get_settings()
    params = {
        "client_id": settings.github_client_id.strip(),  # type: ignore[union-attr]
        "redirect_uri": redirect_uri,
        "scope": "repo read:user user:email",
        "state": state_token,
        "allow_signup": "true",
    }
    return f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"


def sanitize_repo_name(raw_name: str, fallback: str = "forgeui-app") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (raw_name or "").strip()).strip("-.")
    return (cleaned[:96] or fallback)


def git_blob_sha(content: str) -> str:
    data = content.encode("utf-8")
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _gh_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ForgeUI-GitHub-Sync",
    }


def _raise_for_github_error(resp: httpx.Response, context: str) -> None:
    if resp.is_success:
        return
    msg = f"GitHub {context} failed ({resp.status_code})"
    try:
        data = resp.json()
        detail = data.get("message") or ""
        errors = data.get("errors") or []
        if errors and isinstance(errors, list) and isinstance(errors[0], dict):
            err_msg = errors[0].get("message") or ""
            if err_msg:
                detail = f"{detail}: {err_msg}" if detail else err_msg
        if detail:
            msg = detail
    except Exception:
        pass
    if resp.status_code == 401:
        msg = "GitHub authorization expired or revoked. Please sign in to GitHub again."
    raise GitHubAPIError(msg, status_code=resp.status_code if 400 <= resp.status_code < 500 else 502)


async def exchange_oauth_code(code: str, redirect_uri: str) -> dict[str, Any]:
    if not is_github_oauth_configured():
        raise GitHubConfigError("GitHub OAuth is not configured.")
    settings = get_settings()
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id.strip(),  # type: ignore[union-attr]
                "client_secret": settings.github_client_secret.get_secret_value().strip(),  # type: ignore[union-attr]
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
    _raise_for_github_error(resp, "token exchange")
    data = resp.json()
    if data.get("error") or not data.get("access_token"):
        raise GitHubAPIError(data.get("error_description") or data.get("error") or "Missing GitHub access token.", status_code=400)
    return data


async def get_github_user(token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{GITHUB_API_BASE}/user", headers=_gh_headers(token))
    _raise_for_github_error(resp, "user lookup")
    return resp.json()


async def list_user_repos(token: str, limit: int = 40) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{GITHUB_API_BASE}/user/repos",
            headers=_gh_headers(token),
            params={"sort": "updated", "per_page": min(100, max(1, limit)), "affiliation": "owner,collaborator"},
        )
    _raise_for_github_error(resp, "repository list")
    repos = []
    for r in resp.json() or []:
        owner_login = (r.get("owner") or {}).get("login") or ""
        repos.append({
            "id": r.get("id"),
            "name": r.get("name"),
            "full_name": r.get("full_name"),
            "owner": owner_login,
            "description": r.get("description") or "",
            "private": bool(r.get("private", True)),
            "default_branch": r.get("default_branch") or "main",
            "html_url": r.get("html_url") or "",
        })
    return repos


async def get_repository(token: str, owner: str, repo: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}", headers=_gh_headers(token))
    _raise_for_github_error(resp, "repository lookup")
    r = resp.json()
    return {
        "id": r.get("id"),
        "name": r.get("name"),
        "full_name": r.get("full_name"),
        "owner": (r.get("owner") or {}).get("login") or owner,
        "description": r.get("description") or "",
        "private": bool(r.get("private", True)),
        "default_branch": r.get("default_branch") or "main",
        "html_url": r.get("html_url") or f"https://github.com/{owner}/{repo}",
    }


async def create_repository(
    token: str,
    name: str,
    description: str = "",
    private: bool = True,
) -> dict[str, Any]:
    clean_name = sanitize_repo_name(name)
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{GITHUB_API_BASE}/user/repos",
            headers=_gh_headers(token),
            json={
                "name": clean_name,
                "description": (description or "").strip()[:350],
                "private": bool(private),
                "auto_init": True,
            },
        )
    _raise_for_github_error(resp, "repository creation")
    r = resp.json()
    return {
        "id": r.get("id"),
        "name": r.get("name") or clean_name,
        "full_name": r.get("full_name"),
        "owner": (r.get("owner") or {}).get("login") or "",
        "description": r.get("description") or "",
        "private": bool(r.get("private", private)),
        "default_branch": r.get("default_branch") or "main",
        "html_url": r.get("html_url") or "",
    }


async def _fetch_branch_tree_state(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    branch: str,
) -> dict[str, Any]:
    """Fetches current HEAD commit SHA, tree SHA, and {path: blob_sha} map for `branch`."""
    # Newly auto-initialized repos can take ~200-400ms to expose refs/heads/main
    ref_resp = None
    for attempt in range(3):
        ref_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/ref/heads/{branch}",
            headers=_gh_headers(token),
        )
        if ref_resp.status_code in (200, 404, 409):
            if ref_resp.status_code == 200 or attempt == 2:
                break
        await asyncio.sleep(0.35)

    assert ref_resp is not None
    if ref_resp.status_code in (404, 409):
        return {
            "empty": True,
            "commit_sha": None,
            "tree_sha": None,
            "blobs": {},
        }
    _raise_for_github_error(ref_resp, "branch lookup")

    head_sha = ((ref_resp.json() or {}).get("object") or {}).get("sha")
    if not head_sha:
        return {"empty": True, "commit_sha": None, "tree_sha": None, "blobs": {}}

    commit_resp = await client.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/commits/{head_sha}",
        headers=_gh_headers(token),
    )
    _raise_for_github_error(commit_resp, "commit lookup")
    tree_sha = ((commit_resp.json() or {}).get("tree") or {}).get("sha")
    if not tree_sha:
        return {"empty": True, "commit_sha": head_sha, "tree_sha": None, "blobs": {}}

    tree_resp = await client.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{tree_sha}",
        headers=_gh_headers(token),
        params={"recursive": "1"},
    )
    _raise_for_github_error(tree_resp, "tree lookup")
    blobs: dict[str, str] = {}
    for entry in (tree_resp.json() or {}).get("tree") or []:
        if entry.get("type") == "blob" and entry.get("path") and entry.get("sha"):
            blobs[entry["path"]] = entry["sha"]

    return {
        "empty": False,
        "commit_sha": head_sha,
        "tree_sha": tree_sha,
        "blobs": blobs,
    }


def _should_preserve_remote_path(path: str) -> bool:
    return path in _PRESERVED_REMOTE_FILES or any(path.startswith(pref) for pref in _PRESERVED_REMOTE_PREFIXES)


async def compute_repo_diff(
    token: str,
    owner: str,
    repo: str,
    branch: str,
    local_files: dict[str, str],
) -> dict[str, Any]:
    """Compares `local_files` against the live remote GitHub tree using exact Git blob SHA-1."""
    async with httpx.AsyncClient(timeout=20.0) as client:
        remote = await _fetch_branch_tree_state(client, token, owner, repo, branch)

    remote_blobs: dict[str, str] = remote["blobs"]
    changed_files: list[dict[str, str]] = []

    for path in sorted(local_files.keys()):
        local_sha = git_blob_sha(local_files[path])
        rem_sha = remote_blobs.get(path)
        if rem_sha is None:
            changed_files.append({"path": path, "status": "added"})
        elif rem_sha != local_sha:
            changed_files.append({"path": path, "status": "modified"})

    for path in sorted(remote_blobs.keys()):
        if path not in local_files and not _should_preserve_remote_path(path):
            changed_files.append({"path": path, "status": "deleted"})

    status = "in_sync" if len(changed_files) == 0 else ("empty" if remote["empty"] else "ahead")
    return {
        "status": status,
        "changed_count": len(changed_files),
        "changed_files": changed_files,
        "remote_commit_sha": remote.get("commit_sha"),
    }


async def commit_and_push_files(
    token: str,
    owner: str,
    repo: str,
    branch: str,
    local_files: dict[str, str],
    commit_message: str,
) -> dict[str, Any]:
    """
    Creates an atomic commit containing `local_files` (uploading only changed blobs,
    preserving `.github/` & license metadata) and advances `refs/heads/{branch}`.
    """
    clean_msg = (commit_message or "").strip() or "Update UI from ForgeUI"
    async with httpx.AsyncClient(timeout=30.0) as client:
        remote = await _fetch_branch_tree_state(client, token, owner, repo, branch)

        # If the repository has zero commits yet, seed README.md via Contents API so refs/heads/<branch> exists
        if remote["empty"]:
            seed_content = local_files.get("README.md") or f"# {repo}\n"
            seed_resp = await client.put(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/README.md",
                headers=_gh_headers(token),
                json={
                    "message": "Initialize repository",
                    "content": base64.b64encode(seed_content.encode("utf-8")).decode("ascii"),
                    "branch": branch,
                },
            )
            _raise_for_github_error(seed_resp, "repository bootstrap")
            remote = await _fetch_branch_tree_state(client, token, owner, repo, branch)

        head_sha = remote["commit_sha"]
        remote_blobs: dict[str, str] = remote["blobs"]

        # Upload blobs only for new or modified files (concurrency bounded cleanly)
        tree_entries: list[dict[str, str]] = []
        to_upload: list[tuple[str, str]] = []

        for path in sorted(local_files.keys()):
            content = local_files[path]
            local_sha = git_blob_sha(content)
            if remote_blobs.get(path) == local_sha:
                tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": local_sha})
            else:
                to_upload.append((path, content))

        sem = asyncio.Semaphore(6)

        async def _upload_blob(path: str, content: str) -> dict[str, str]:
            async with sem:
                resp = await client.post(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/blobs",
                    headers=_gh_headers(token),
                    json={
                        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                        "encoding": "base64",
                    },
                )
                _raise_for_github_error(resp, f"blob upload ({path})")
                sha = resp.json()["sha"]
                return {"path": path, "mode": "100644", "type": "blob", "sha": sha}

        if to_upload:
            uploaded_entries = await asyncio.gather(*(_upload_blob(p, c) for p, c in to_upload))
            tree_entries.extend(uploaded_entries)

        # Preserve remote workflow/repo-config files not touched by ForgeUI
        local_paths_set = set(local_files.keys())
        for rem_path, rem_sha in remote_blobs.items():
            if rem_path not in local_paths_set and _should_preserve_remote_path(rem_path):
                tree_entries.append({"path": rem_path, "mode": "100644", "type": "blob", "sha": rem_sha})

        tree_entries.sort(key=lambda item: item["path"])
        tree_resp = await client.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees",
            headers=_gh_headers(token),
            json={"tree": tree_entries},
        )
        _raise_for_github_error(tree_resp, "tree creation")
        new_tree_sha = tree_resp.json()["sha"]

        # Skip creating empty commit if nothing actually changed vs HEAD
        if new_tree_sha == remote.get("tree_sha"):
            return {
                "pushed": False,
                "commit_sha": head_sha,
                "tree_sha": new_tree_sha,
                "commit_url": f"https://github.com/{owner}/{repo}/commit/{head_sha}" if head_sha else "",
                "files_uploaded": 0,
            }

        commit_payload: dict[str, Any] = {
            "message": clean_msg,
            "tree": new_tree_sha,
            "parents": [head_sha] if head_sha else [],
        }
        commit_resp = await client.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/commits",
            headers=_gh_headers(token),
            json=commit_payload,
        )
        _raise_for_github_error(commit_resp, "commit creation")
        new_commit_sha = commit_resp.json()["sha"]

        ref_resp = await client.patch(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/refs/heads/{branch}",
            headers=_gh_headers(token),
            json={"sha": new_commit_sha, "force": False},
        )
        _raise_for_github_error(ref_resp, "branch ref push")

        return {
            "pushed": True,
            "commit_sha": new_commit_sha,
            "tree_sha": new_tree_sha,
            "commit_url": f"https://github.com/{owner}/{repo}/commit/{new_commit_sha}",
            "files_uploaded": len(to_upload),
        }
