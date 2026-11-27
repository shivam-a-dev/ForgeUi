# nodes/patch.py
"""
Surgical Patch Planner Node for ForgeUI (Lovable & Stitch standard).

Responsible exclusively for targeted micro-edits on existing projects:
- Identifies the minimal set of files to modify (1-2 files).
- Preserves all other files untouched.
- Routes directly to code generation (or logo generation if brand emblem is requested).
"""

from langgraph.types import Command
from schemas import ForgeState


def patch_node(state: ForgeState) -> Command:
    req = state.get("sanitized_request", "") or state.get("user_request", "")
    existing_bp = state.get("blueprint") or {}
    existing_files = state.get("generated_files") or {}
    affected = list(state.get("affected_files") or ["src/App.tsx"])
    should_create_logo = bool(state.get("should_create_logo", False))
    feature_summary = state.get("feature_summary") or req

    # If logo creation is requested, ensure navigation/header components are in affected files
    if should_create_logo:
        for candidate in ["src/components/Header.tsx", "src/components/Sidebar.tsx", "src/components/Navbar.tsx"]:
            if candidate in existing_files and candidate not in affected:
                affected.append(candidate)

    patch_tasks = [{
        "id": "patch-1",
        "title": feature_summary or f"Surgical update on {', '.join([f.split('/')[-1] for f in affected[:2]])}",
        "agent": "design",
        "description": req,
    }]

    target_node = "generate_logo" if should_create_logo else "generate_code"
    print(f"[patch_node] Formulated surgical patch on {len(affected)} file(s): {affected}. Routing to {target_node}.")

    contract = state.get("preservation_contract")
    if not contract or not isinstance(contract, dict):
        change_req = state.get("change_request") or {}
        affects_theme = change_req.get("affects_theme", False)
        affects_branding = change_req.get("affects_branding", should_create_logo)
        contract = {
            "preserve": [f for f in existing_files.keys() if f not in affected],
            "allowed_to_modify": affected,
            "allowed_to_create": [],
            "forbidden_changes": [],
            "lock_theme": not affects_theme,
            "lock_branding": not affects_branding,
            "lock_routes": True,
        }

    return Command(
        goto=target_node,
        update={
            "scope": "patch",
            "plan": patch_tasks,
            "affected_files": affected,
            "blueprint": existing_bp,
            "should_create_logo": should_create_logo,
            "preservation_contract": contract,
            "status": "working" if should_create_logo else "code_generated",
        }
    )
