# services/version_history.py
"""
Version History Service for ForgeUI.

Rebuilds the project's generation versions from persisted chat messages so the router
and codegen can restore real code from an earlier version instead of re-inventing it.
Numbering mirrors the frontend History dropdown (v1 = first generated version).
"""

from typing import Any


def load_version_history(supabase: Any, project_id: str, keep_last: int = 5) -> list[dict]:
    """
    Return the most recent `keep_last` versions, oldest first:
        [{"version": int, "user_prompt": str, "generated_files": dict, "blueprint": dict | None, "created_at": str}]
    """
    try:
        res = (
            supabase.table("messages")
            .select("role, content, metadata, created_at")
            .eq("project_id", project_id)
            .order("created_at", desc=False)
            .execute()
        )
    except Exception as e:
        print(f"[version_history] Could not load messages for project {project_id}: {e}")
        return []

    versions: list[dict] = []
    last_user_prompt = ""
    for msg in res.data or []:
        role = msg.get("role")
        if role == "user":
            last_user_prompt = (msg.get("content") or "").strip()
            continue
        if role != "assistant":
            continue
        meta = msg.get("metadata") or {}
        if meta.get("type") in ("restore", "reset_baseline"):
            continue
        files = meta.get("generated_files")
        if not files or meta.get("status") == "stopped":
            continue
        # Skip assistant messages whose files are identical to the previous version (e.g. failed/rolled-back turns)
        if versions and versions[-1]["generated_files"] == files:
            continue
        versions.append({
            "version": len(versions) + 1,
            "user_prompt": last_user_prompt,
            "generated_files": files,
            "blueprint": meta.get("blueprint"),
            "created_at": msg.get("created_at"),
        })

    return versions[-keep_last:]


def summarize_version_history(versions: list[dict] | None) -> str:
    """Compact, prompt-friendly description of each version (no code)."""
    if not versions:
        return ""
    latest = versions[-1]["version"]
    lines = []
    for v in versions:
        tag = " (CURRENT)" if v["version"] == latest else ""
        prompt = (v.get("user_prompt") or "").replace("\n", " ")[:160]
        files = list((v.get("generated_files") or {}).keys())
        lines.append(f"- v{v['version']}{tag}: produced by user prompt \"{prompt}\" | {len(files)} files: {files[:12]}")
    return "\n".join(lines)


def get_version(versions: list[dict] | None, number: int | None) -> dict | None:
    if not versions or number is None:
        return None
    return next((v for v in versions if v.get("version") == number), None)

