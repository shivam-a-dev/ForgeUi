# nodes/synthesize.py
"""
Synthesizer Node for ForgeUI.

Synthesizes specialist findings and product context into a comprehensive ProjectBlueprint.
"""

import re
from models import reasoning_model
from prompts import SYNTHESIZER_PROMPT
from schemas import ForgeState, ProjectBlueprint
from nodes.worker import _format_worker_results

synthesizer_model = reasoning_model.with_structured_output(ProjectBlueprint)


def synthesize_node(state: ForgeState) -> dict:
    results = state.get("worker_results", [])
    formatted = _format_worker_results(results)
    user_content = f"User request:\n{state.get('sanitized_request', '')}\n\nSpecialist findings:\n{formatted}"

    blueprint: ProjectBlueprint = synthesizer_model.invoke([
        {"role": "system", "content": SYNTHESIZER_PROMPT},
        {"role": "user",   "content": user_content},
    ])
    bp_dict = blueprint.model_dump()

    # Ensure routes is populated from pages if model left it empty
    routes = bp_dict.get("routes") or []
    if not routes and bp_dict.get("pages"):
        derived_routes = []
        for idx, page in enumerate(bp_dict["pages"]):
            clean_label = re.sub(r'\(.*?\)', '', page).strip()
            if idx == 0 and not any(r.get("path") == "/" for r in derived_routes):
                path = "/"
            else:
                slug = re.sub(r'[^a-zA-Z0-9]+', '-', clean_label.lower()).strip('-')
                slug = slug.replace("-hub", "").replace("-workspace", "").replace("-view", "").strip('-') or slug
                path = f"/{slug}" if slug else "/"
            derived_routes.append({"path": path, "label": clean_label or page})
        bp_dict["routes"] = derived_routes

    return {
        "blueprint": bp_dict,
        "routes": bp_dict.get("routes", []),
        "status": "completed",
    }
