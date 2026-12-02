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
    user_content = f"User request:\n{state.get('sanitized_request', '') or state.get('user_request', '')}"
    if results:
        formatted = _format_worker_results(results)
        user_content += f"\n\nSpecialist findings:\n{formatted}"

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

    # Keep sections_spec cohesive (max 8) and normalize mvp_pages / routes / pages cleanly
    if isinstance(bp_dict.get("sections_spec"), list) and len(bp_dict["sections_spec"]) > 8:
        bp_dict["sections_spec"] = bp_dict["sections_spec"][:8]

    mvp_pages = bp_dict.get("mvp_pages") or []
    if isinstance(mvp_pages, list) and len(mvp_pages) > 0:
        # Cap at 9 pages to keep parallel batches fast and cohesive
        mvp_pages = mvp_pages[:9]
        seen_paths: set[str] = set()
        normalized_mvp = []
        for idx, p in enumerate(mvp_pages):
            if not isinstance(p, dict):
                continue
            raw_path = (p.get("path") or "/").strip()
            path = raw_path if raw_path.startswith("/") else f"/{raw_path}"
            if path in seen_paths:
                continue
            seen_paths.add(path)
            comp = re.sub(r"[^a-zA-Z0-9]", "", p.get("component_name") or f"Page{idx+1}") or f"Page{idx+1}"
            comp = comp[0].upper() + comp[1:]
            fpath = (p.get("file_path") or f"src/pages/{comp}.tsx").strip().lstrip("/")
            if not fpath.startswith("src/"):
                fpath = f"src/pages/{comp}.tsx"
            if not fpath.endswith(".tsx"):
                fpath = f"{fpath}.tsx"
            normalized_mvp.append({
                "id": p.get("id") or re.sub(r"[^a-z0-9]+", "_", comp.lower()).strip("_"),
                "path": path,
                "nav_label": p.get("nav_label"),
                "file_path": fpath,
                "component_name": comp,
                "uses_layout": bool(p.get("uses_layout", path != "/login")),
                "purpose": p.get("purpose") or "",
                "required_sections": p.get("required_sections") or [],
                "interactive_flows": p.get("interactive_flows") or [],
            })
        bp_dict["mvp_pages"] = normalized_mvp

        # Derive canonical routes & pages directly from mvp_pages so UI toolbar, sidebar, and critic stay 100% aligned
        bp_dict["routes"] = [
            {
                "path": p["path"],
                "label": p["nav_label"] or p["component_name"],
            }
            for p in normalized_mvp
            if ":" not in p["path"] and "*" not in p["path"]
        ]
        bp_dict["pages"] = [
            p["nav_label"] or p["component_name"]
            for p in normalized_mvp
        ]
        print(
            f"[synthesize_node] Planned {len(normalized_mvp)} executable MVP page(s): "
            f"{[(p['path'], p['file_path']) for p in normalized_mvp]}"
        )

    # Ensure routes is populated from pages if model left mvp_pages & routes empty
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
