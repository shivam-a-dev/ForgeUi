# nodes/synthesize.py
"""
Synthesizer Node for ForgeUI.

Synthesizes specialist findings and product context into a comprehensive ProjectBlueprint.
"""

import re
from langchain_core.messages import HumanMessage, SystemMessage
from models import critic_vision_model, design_model
from prompts import SYNTHESIZER_PROMPT
from schemas import ForgeState, ProjectBlueprint
from nodes.worker import _format_worker_results

synthesizer_model = design_model.with_structured_output(ProjectBlueprint)
multimodal_synthesizer_model = critic_vision_model.with_structured_output(ProjectBlueprint)


def synthesize_node(state: ForgeState) -> dict:
    results = state.get("worker_results", [])
    attached_images = state.get("attached_images") or []
    formatted = _format_worker_results(results)
    user_content = f"User request:\n{state.get('sanitized_request', '') or state.get('user_request', '')}\n\nSpecialist findings:\n{formatted}"

    ref_visual_lang = state.get("reference_visual_language")
    if ref_visual_lang:
        user_content += (
            f"\n\n{ref_visual_lang}\n"
            f"Adopt these extracted colors, typography, corner radii, surface mode, and navigation grammar in "
            f"`palette_theme` and `layout_strategy` while keeping 100% of the user's requested product domain and copy."
        )

    if attached_images:
        user_content += (
            f"\n\nAttached Reference Image(s): {len(attached_images)}. Inspect the image(s) carefully for domain "
            f"terminology, exact workflow steps, and content to expand into detailed `sections_spec` entries, "
            f"while keeping the product brand strictly separate from any storytelling/animation `visual_metaphor`."
        )
        content_parts = [{"type": "text", "text": user_content}]
        for img in attached_images:
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"}
            })
        blueprint: ProjectBlueprint = multimodal_synthesizer_model.invoke([
            SystemMessage(content=SYNTHESIZER_PROMPT),
            HumanMessage(content=content_parts),
        ])
    else:
        blueprint: ProjectBlueprint = synthesizer_model.invoke([
            {"role": "system", "content": SYNTHESIZER_PROMPT},
            {"role": "user",   "content": user_content},
        ])
    bp_dict = blueprint.model_dump()

    # Keep sections_spec cohesive (max 7) so codegen stays fast, complete, and under token/time budgets
    if isinstance(bp_dict.get("sections_spec"), list) and len(bp_dict["sections_spec"]) > 7:
        bp_dict["sections_spec"] = bp_dict["sections_spec"][:7]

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
