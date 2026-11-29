# nodes/evolve.py
"""
Architectural Feature Evolution Node for ForgeUI.

Responsible for expanding an existing project with major new capabilities:
- Formulates a DeltaPlan respecting existing architecture and brand identity.
- Updates the ProjectBlueprint using evolve_blueprint().
- Prepares concrete delta tasks for code generation.
- Routes to generate_code (or generate_logo if brand update is needed).
"""

import json
from langgraph.types import Command
from langchain_core.messages import HumanMessage, SystemMessage
from models import reasoning_model
from prompts import DELTA_PLANNER_PROMPT
from schemas import DeltaPlan, ForgeState
from services.blueprint_evolver import evolve_blueprint

delta_plan_model = reasoning_model.with_structured_output(DeltaPlan)


def evolve_node(state: ForgeState) -> Command:
    req = state.get("sanitized_request", "") or state.get("user_request", "")
    existing_bp = state.get("blueprint") or {}
    existing_files = state.get("generated_files") or {}
    candidate_affected = state.get("affected_files") or list(existing_files.keys())
    attached_images = state.get("attached_images") or []

    bp_context_json = json.dumps(existing_bp, indent=2)
    delta_prompt = (
        f"EXISTING PROJECT BLUEPRINT:\n{bp_context_json}\n\n"
        f"EXISTING PROJECT FILES:\n{list(existing_files.keys())}\n\n"
        f"FEATURE EVOLUTION REQUEST:\n{req}\n\n"
        f"CANDIDATE AFFECTED FILES:\n{candidate_affected}"
    )

    print(f"[evolve_node] Formulating Delta Plan for: {req[:60]}...")
    if attached_images:
        content_parts = [{"type": "text", "text": delta_prompt}]
        for img in attached_images:
            content_parts.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                },
            })
        delta: DeltaPlan = delta_plan_model.invoke([
            SystemMessage(content=DELTA_PLANNER_PROMPT),
            HumanMessage(content=content_parts),
        ])
    else:
        delta: DeltaPlan = delta_plan_model.invoke([
            {"role": "system", "content": DELTA_PLANNER_PROMPT},
            {"role": "user",   "content": delta_prompt},
        ])
    print(f"[evolve_node] Delta plan formulated: {delta.feature_summary} (affected: {delta.affected_files}, create_logo: {delta.should_create_logo})")

    updated_bp = evolve_blueprint(existing_bp, delta)
    target_node = "generate_logo" if delta.should_create_logo else "generate_code"

    delta_tasks = []
    features = delta.new_features or ([delta.feature_summary] if delta.feature_summary else [])
    for i, feat in enumerate(features[:4]):
        delta_tasks.append({
            "id": f"delta-{i+1}",
            "title": feat,
            "agent": "design",
            "description": feat,
        })
    if not delta_tasks:
        delta_tasks.append({
            "id": "delta-1",
            "title": delta.feature_summary or req,
            "agent": "design",
            "description": req,
        })

    contract = state.get("preservation_contract") or {}
    if not isinstance(contract, dict):
        contract = {}

    affected_list = list(delta.affected_files or candidate_affected)
    if delta.theme_decision != "preserve" and "src/index.css" not in affected_list:
        affected_list.append("src/index.css")
    preserve_list = [
        f for f in set(contract.get("preserve", []) + delta.preserved_invariants + [f for f in existing_files.keys() if f not in affected_list])
        if f not in affected_list
    ]

    contract["preserve"] = preserve_list
    contract["allowed_to_modify"] = affected_list
    contract["allowed_to_create"] = contract.get("allowed_to_create", []) + [f"src/components/{p.replace(' ', '')}.tsx" for p in (delta.new_pages or [])]
    contract["forbidden_changes"] = []
    contract["lock_theme"] = delta.theme_decision == "preserve"
    contract["lock_branding"] = not delta.should_create_logo
    contract["lock_routes"] = not bool(delta.new_pages)

    return Command(
        goto=target_node,
        update={
            "scope": "evolve",
            "blueprint": updated_bp,
            "delta_plan": delta.model_dump(),
            "plan": delta_tasks,
            "affected_files": affected_list,
            "should_create_logo": delta.should_create_logo,
            "preservation_contract": contract,
            "status": "working" if delta.should_create_logo else "code_generated",
        }
    )
