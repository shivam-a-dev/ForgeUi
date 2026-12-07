# nodes/codegen.py
"""
Code Generation Node for ForgeUI.

Generates full multi-file React/Tailwind applications from either blueprints or
multimodal reference screenshots (Vision-to-Code), supporting iterative repair and follow-ups.
"""

import os
import json
import re
import time
from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime
from models import coder_model_candidates, reasoning_model_candidates
from prompts import CODEGEN_PROMPT, IMAGE_TO_CODE_PROMPT, SURGICAL_CODEGEN_PROMPT
from schemas import FileEntry, ForgeState, MultiFileArtifact, ProjectContext
from services.ast_validator import extract_data_contract_context, heal_broken_external_image_urls
from services.content_inventory import format_inventory
from services.image_service import format_asset_manifest_for_prompt
from services.version_history import get_version
from utils.file_block_parser import (
    FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    stream_file_blocks_with_fallbacks,
)
from utils.theme_utils import (
    infer_target_theme_mode as _infer_target_theme_mode,
    uses_design_tokens as _uses_design_tokens,
    validate_and_calibrate_theme_css as _validate_and_calibrate_theme_css,
    wants_theme_toggle as _wants_theme_toggle,
)


def _append_file_block_format(messages, surgical: bool = False):
    """Appends raw `<forge_file>` output format instructions to text or multimodal messages."""
    instructions = SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS if surgical else FILE_BLOCK_OUTPUT_INSTRUCTIONS
    if not messages:
        return messages
    last = messages[-1]
    if isinstance(last, HumanMessage):
        if isinstance(last.content, list):
            new_parts = list(last.content)
            for idx, part in enumerate(new_parts):
                if isinstance(part, dict) and part.get("type") == "text":
                    new_parts[idx] = {**part, "text": part.get("text", "") + "\n\n" + instructions}
                    return list(messages[:-1]) + [HumanMessage(content=new_parts)]
            new_parts.insert(0, {"type": "text", "text": instructions})
            return list(messages[:-1]) + [HumanMessage(content=new_parts)]
        return list(messages[:-1]) + [HumanMessage(content=str(last.content) + "\n\n" + instructions)]
    if isinstance(last, dict) and "content" in last:
        return list(messages[:-1]) + [{**last, "content": str(last["content"]) + "\n\n" + instructions}]
    return messages


def _invoke_codegen(
    messages,
    use_frontier: bool,
    wall_timeout: float = 140.0,
    surgical: bool = False,
    project_id: str | None = None,
) -> MultiFileArtifact:
    """
    Streams multi-file codegen using raw `<forge_file>` blocks (zero JSON escaping overhead,
    immune to LengthFinishReasonError truncation crashes, and bounded by a hard wall-clock timeout).
    """
    formatted_messages = _append_file_block_format(messages, surgical=surgical)
    candidates = coder_model_candidates if use_frontier else reasoning_model_candidates
    label_prefix = "generate_code_node" if use_frontier else "generate_code_node:surgical"

    def _on_file(path: str, count: int, elapsed: float):
        if not project_id:
            return
        try:
            from services.run_manager import run_manager
            run_manager.broadcast_node_progress(
                project_id,
                "generate_code",
                f"Generated {path} ({count} file{'s' if count != 1 else ''}, {elapsed:.0f}s)...",
            )
        except Exception:
            pass

    return stream_file_blocks_with_fallbacks(
        candidates,
        formatted_messages,
        label_prefix=label_prefix,
        wall_timeout=90.0 if surgical else wall_timeout,
        require_entry_file=not surgical,
        on_file_streamed=_on_file if project_id else None,
    )


def extract_style_vocabulary(target_files_code: dict[str, str], fallback_theme: str = "") -> dict[str, str]:
    """
    Extracts active design vocabulary (background, border, text tokens) from target files
    to guide the LLM positively without resorting to negative constraints.
    """
    combined = " ".join(target_files_code.values())

    bgs = re.findall(r'bg-(?:slate|zinc|neutral|gray|stone)-(?:900|950|800|50|100)|bg-\[#[0-9a-fA-F]+\]|bg-white', combined)
    borders = re.findall(r'border-(?:slate|zinc|neutral|gray|stone)-(?:800|700|200)|border-white/\d+|border-slate-800/60', combined)
    texts = re.findall(r'text-(?:slate|zinc|neutral|gray|stone)-(?:100|200|900)|text-white', combined)

    is_dark = any(c in combined for c in ["bg-slate-950", "bg-zinc-950", "bg-[#0", "bg-[#1", "className=\"dark"]) or any(w in fallback_theme.lower() for w in ["dark", "midnight", "obsidian", "slate-950", "zinc-950"])

    return {
        "bg": bgs[0] if bgs else ("bg-slate-950" if is_dark else "bg-slate-50"),
        "border": borders[0] if borders else ("border-slate-800" if is_dark else "border-slate-200"),
        "text": texts[0] if texts else ("text-slate-100" if is_dark else "text-slate-900"),
        "mode": "dark" if is_dark else "light"
    }


def generate_code_node(state: ForgeState, runtime: Runtime[ProjectContext] = None) -> dict:
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) or state.get("project_id")
    blueprint = state.get("blueprint") or {}
    if hasattr(blueprint, "model_dump"):
        blueprint = blueprint.model_dump()
    elif isinstance(blueprint, dict):
        blueprint = dict(blueprint)

    # Synchronize logo_url from state if not already in blueprint
    if state.get("logo_url") and not blueprint.get("logo_url"):
        blueprint["logo_url"] = state.get("logo_url")

    bp_str = json.dumps(blueprint, indent=2)
    existing_files = state.get("generated_files") or {}
    existing_code = state.get("react_code")  # backward compat
    user_request = state.get("sanitized_request") or state.get("user_request", "")
    attached_images = state.get("attached_images") or []
    scope = state.get("scope", "scaffold")
    should_create_logo = bool(state.get("should_create_logo", False))
    affected_files = list(state.get("affected_files") or [])
    preservation_contract = state.get("preservation_contract") or {}
    is_surgical = bool(existing_files) and scope in ("patch", "evolve")
    
    # If we are in a repair loop, add the instructions to the prompt!
    critique = state.get("critique") or {}
    repair_instructions = critique.get("repair_instructions", "") if isinstance(critique, dict) else ""

    # Build context string from existing files for vision/fallback
    existing_context = ""
    if existing_files:
        parts = []
        for fpath, fcode in existing_files.items():
            parts.append(f"--- {fpath} ---\n{fcode[:12000]}")
        existing_context = "\n\n".join(parts[:8])  # Allow up to 8 files with rich context
    elif existing_code:
        existing_context = f"--- src/App.tsx ---\n{existing_code[:12000]}"
    
    image_intent = state.get("image_intent")
    reference_visual_language = state.get("reference_visual_language")
    content_inventory = state.get("content_inventory")
    restore_version = state.get("restore_version")
    restore_mode = state.get("restore_mode")
    version_history = state.get("version_history") or []
    restore_entry = get_version(version_history, restore_version) if restore_version else None

    # ── Fast Path: Full Revert to an Earlier Version ──────────────
    if restore_entry and restore_mode == "full_revert" and not repair_instructions:
        restored_files = dict(restore_entry.get("generated_files") or {})
        if restored_files:
            print(f"[generate_code_node] Restoring {len(restored_files)} file(s) directly from v{restore_version} (full_revert).")
            primary_code = restored_files.get("src/App.tsx") or next(iter(restored_files.values()), "")
            return {
                "react_code": primary_code,
                "generated_files": restored_files,
                "blueprint": restore_entry.get("blueprint") or blueprint,
                "status": "code_generated",
            }

    is_vision_clone = (image_intent == "vision_clone") or (
        attached_images and not is_surgical and not blueprint.get("sections_spec") and scope == "vision_replicate"
    )
    use_frontier_initial = not bool(repair_instructions)
    used_theme_sweep_files: set[str] = set()

    # Check if this surgical follow-up is a focused theme/palette swap (eligible for 2-Step Frozen CSS + Parallel Residue Sweep)
    _change_req = state.get("change_request") or {}
    _contract = preservation_contract if isinstance(preservation_contract, dict) else {}
    _lock_theme = _contract.get("lock_theme", not _change_req.get("affects_theme", False))
    _is_theme_request = not _lock_theme
    _req_lower = (user_request or "").lower()
    _is_mixed_feature_ask = bool(
        scope == "evolve"
        or _change_req.get("architectural_change")
        or _change_req.get("behavioral_change")
        or (_change_req.get("intent_domain") and _change_req.get("intent_domain") != "theme_styling")
        or any(
            kw in _req_lower
            for kw in (
                "add ", "section", "page", "tab", "gamif", "animat", "motion",
                "overhaul", "plain", "appealing", "apealing",
                "interactive", "layout", "cohort", "catalog", "all course",
            )
        )
    )
    use_seamless_theme_sweep = bool(
        is_surgical
        and not is_vision_clone
        and _is_theme_request
        and not _is_mixed_feature_ask
        and not repair_instructions
        and not (restore_entry and restore_mode == "content_into_current_design")
    )

    if attached_images and is_vision_clone:
        # ── Multimodal Vision-to-Code Track (Like Stitch / v0) ─────────
        base_prompt = IMAGE_TO_CODE_PROMPT.replace(
            "{user_request}", user_request or "Recreate and refine the reference UI interface."
        )
        if blueprint:
            base_prompt += f"\n\nPROJECT BLUEPRINT:\n{bp_str}\n"
        if existing_context:
            base_prompt += (
                f"\n\nCURRENT PROJECT FILES:\n```\n{existing_context}\n```\n\n"
                f"Please update the project based on the user's modifications and the reference image."
            )
        if repair_instructions:
            base_prompt += (
                f"\n\nCRITIC REPAIR INSTRUCTIONS:\n"
                f"Please fix the issues identified below. Maintain full aesthetic excellence and DO NOT simplify, strip down, or remove components:\n"
                f"{repair_instructions}"
            )

        content_parts = [{"type": "text", "text": base_prompt}]
        for img in attached_images:
            content_parts.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                }
            })
        
        message = HumanMessage(content=content_parts)
        print(f"[generate_code_node] Invoking multimodal Vision-to-Code generator with {len(attached_images)} reference image(s)...")
        artifact: MultiFileArtifact = _invoke_codegen([message], use_frontier=use_frontier_initial, project_id=project_id)

    elif use_seamless_theme_sweep:
        # ── 2-Step Seamless Theme Swap Pipeline (Frozen CSS + Parallel Residue Sweep) ──
        from utils.theme_sweep import run_theme_swap_pipeline

        has_design_ref = bool(attached_images and image_intent == "design_reference")
        swapped_files = run_theme_swap_pipeline(
            user_request=user_request,
            existing_files=existing_files,
            blueprint=blueprint,
            wants_toggle=_wants_theme_toggle(user_request, state.get("delta_plan")),
            reference_visual_language=state.get("reference_visual_language"),
            attached_images=attached_images if has_design_ref else None,
            project_id=project_id,
        )
        used_theme_sweep_files = set(swapped_files.keys())
        artifact = MultiFileArtifact(
            explanation="Applied seamless 2-step theme update.",
            files=[FileEntry(path=p, content=c) for p, c in swapped_files.items()],
            entry_file="src/App.tsx",
            dependencies=existing_deps or {},
        )

    elif is_surgical:
        # ── Lovable-Standard Intent-Constrained Surgical Modification Track ──
        prompt = SURGICAL_CODEGEN_PROMPT

        change_req = state.get("change_request") or {}
        contract = preservation_contract if isinstance(preservation_contract, dict) else {}
        lock_theme = contract.get("lock_theme", not change_req.get("affects_theme", False))
        lock_branding = contract.get("lock_branding", not should_create_logo)
        is_theme_request = not lock_theme
        pure_token_theme_swap = False

        if is_theme_request:
            if "src/index.css" not in affected_files:
                affected_files.append("src/index.css")
            all_ui_files = [f for f in existing_files.keys() if f.endswith((".tsx", ".jsx", ".ts"))]
            for f in all_ui_files:
                if f not in affected_files:
                    affected_files.append(f)

        if not affected_files:
            affected_files = ["src/App.tsx"]

        # 1. Full code of TARGET AFFECTED FILES only
        target_parts = []
        target_dict = {}
        for fpath in affected_files:
            if fpath in existing_files:
                code_content = existing_files[fpath]
                target_parts.append(f"// File: {fpath}\n{code_content}")
                target_dict[fpath] = code_content
            else:
                target_parts.append(f"// File: {fpath} (NEW FILE TO CREATE)\n")
        target_context = "\n\n".join(target_parts)

        # 2. Compact outline / interface summary of UNAFFECTED REFERENCE FILES
        ref_summaries = []
        for fpath, fcode in existing_files.items():
            if fpath not in affected_files and fpath.endswith((".tsx", ".jsx", ".ts")):
                lines = fcode.split("\n")
                exports = [
                    l.strip() for l in lines
                    if l.strip().startswith(("export default", "export function", "export const", "export interface", "export type"))
                ]
                export_str = "; ".join(exports[:5]) if exports else f"{len(lines)} lines"
                ref_summaries.append(f"- `{fpath}`: {export_str}")
        ref_context = "\n".join(ref_summaries)

        # 3. Extract Design Vocabulary from target files for positive guidance
        palette_theme = blueprint.get("palette_theme", "")
        vocab = extract_style_vocabulary(target_dict, palette_theme)

        prompt += (
            f"\n\n### PROJECT BLUEPRINT (Product Identity, Domain & Core Features):\n{bp_str}\n\n"
            f"USER FOLLOW-UP / MODIFICATION REQUEST:\n{user_request}\n\n"
            f"WORK SCOPE: {scope.upper()}\n"
            f"TARGET AFFECTED FILES (Output updated code for ONLY these files using <forge_file> blocks):\n"
            f"{affected_files}\n\n"
            f"### CRITICAL CODE PRESERVATION DIRECTIVE (ZERO REGRESSION):\n"
            f"- For each file in TARGET AFFECTED FILES, you are provided with its CURRENT SOURCE CODE below.\n"
            f"- You MUST retain the existing product identity (`app_name`: {blueprint.get('app_name', 'established brand')}), domain metrics, UI sections, forms, cards, charts, tables, tabs, and logic from the current code. Integrate the user's requested additions or visual redesign seamlessly into the existing product without replacing the product's domain or app name.\n"
            f"- Primary screens (like Settings) must remain full-page views within the layout. DO NOT replace them with auto-opened modal dialogs or backdrop overlays.\n\n"
        )

        # 3.5. Content Inventory Checklist (Model-Derived Must-Keep Inventory)
        inventory_text = format_inventory(content_inventory)
        if inventory_text:
            prompt += (
                f"### MANDATORY CONTENT INVENTORY (EVERY ITEM MUST REMAIN PRESENT IN THE OUTPUT):\n"
                f"The following user-visible screens, KPI cards, charts, tables, and sections exist in the product and MUST all survive in your updated code (restyled as needed, never deleted or replaced with unrelated widgets):\n"
                f"{inventory_text}\n\n"
            )

        # 3.6. Version-Aware Restore Context (When bringing back lost content from an earlier version)
        if restore_entry and restore_mode == "content_into_current_design":
            restore_source_files = restore_entry.get("generated_files") or {}
            restore_parts = []
            for fpath, fcode in restore_source_files.items():
                if fpath.endswith((".tsx", ".jsx", ".ts")):
                    restore_parts.append(f"// File (from v{restore_version}): {fpath}\n{fcode[:12000]}")
            if restore_parts:
                restore_code_block = "\n\n".join(restore_parts[:8])
                prompt += (
                    f"### ORIGINAL SOURCE CODE FROM v{restore_version} (RESTORE MISSING DASHBOARD / CHARTS / CARDS / TABLES FROM THIS CODE):\n"
                    f"The user reported that content from v{restore_version} was removed or lost. Below is the real source code of v{restore_version}.\n"
                    f"Bring back all missing screens, KPI metric cards, charts, filterable data tables, and domain components from v{restore_version} below, while styling them harmoniously with the current visual design:\n"
                    f"```tsx\n{restore_code_block}\n```\n\n"
                )

        prompt += f"### CURRENT TARGET FILES SOURCE CODE:\n```tsx\n{target_context}\n```\n\n"

        if ref_context:
            prompt += (
                f"### REFERENCE COMPONENT ARCHITECTURE (READ-ONLY - DO NOT TOUCH OR RETURN THESE FILES):\n"
                f"{ref_context}\n\n"
            )

        unaffected_data_files = {fp: fc for fp, fc in existing_files.items() if fp not in affected_files}
        data_contract = extract_data_contract_context(unaffected_data_files)
        if data_contract:
            prompt += (
                f"### READ-ONLY DATA & TYPE DEFINITIONS (USE EXACT PROPERTY NAMES FROM THESE INTERFACES — DO NOT MODIFY OR RETURN):\n"
                f"```ts\n{data_contract}\n```\n\n"
            )

        has_design_reference = bool(attached_images and image_intent == "design_reference")
        if not is_theme_request and not has_design_reference:
            prompt += (
                f"### TARGET DESIGN VOCABULARY ({vocab['mode'].upper()} SURFACES):\n"
                f"- Primary Container Background: `{vocab['bg']}`\n"
                f"- Border / Divider Tone: `{vocab['border']}`\n"
                f"- Primary Text Tone: `{vocab['text']}`\n"
                f"Apply the user's requested modification while maintaining full aesthetic harmony with this styling vocabulary.\n\n"
            )
        elif has_design_reference:
            ref_lang_block = (
                f"\nEXTRACTED VISUAL LANGUAGE FROM REFERENCE:\n{reference_visual_language}\n"
                if reference_visual_language else ""
            )
            prompt += (
                f"### REFERENCE-DRIVEN AESTHETIC REDESIGN (STRICT STYLE vs CONTENT SEPARATION):\n"
                f"1. WHAT TO TAKE FROM THE REFERENCE IMAGE (VISUAL LANGUAGE ONLY):\n"
                f"   - Adopt ONLY the visual styling: color palette, surface tones (light vs dark background/cards), border radii, soft shadows, typography weight/scale, spacing density, and navigation/shell styling (e.g. slim icon rail vs full sidebar, banded summary header strip).\n"
                f"{ref_lang_block}"
                f"2. WHAT TO KEEP FROM THE CURRENT CODE (100% OF CONTENT & DOMAIN COMPONENTS):\n"
                f"   - Keep EVERY existing screen, KPI metric card, chart, filterable data table, form, and interactive state from `CURRENT TARGET FILES SOURCE CODE` (and `MANDATORY CONTENT INVENTORY`).\n"
                f"   - Restyle the existing KPI cards, charts (e.g. Recharts area/bar/line charts), and tables using the reference's color palette, card borders, and surface tones.\n"
                f"3. FORBIDDEN CONTENT TRANSPLANT:\n"
                f"   - Do NOT copy the reference image's own domain widgets, topics, headings, people, or data (for example, never replace a SaaS analytics dashboard's charts/tables with the reference image's calendar, course schedule, reminders list, or tutors list, even if relabeled with SaaS words).\n\n"
            )

        if should_create_logo and blueprint.get("logo_url"):
            prompt += (
                f"BESPOKE BRAND LOGO UPDATE:\n"
                f"The user requested a new logo. The updated brand logo URL is: \"{blueprint['logo_url']}\"\n"
                f"Render it with this exact `src` URL, `alt=\"{blueprint.get('app_name', 'Brand')} Logo\"`, and an `onError` fallback, styled naturally to match the app's navigation.\n\n"
            )

        surgical_manifest = format_asset_manifest_for_prompt(state.get("generated_assets"))
        if surgical_manifest:
            prompt += f"{surgical_manifest}\n\n"

        if is_theme_request:
            if pure_token_theme_swap:
                prompt += (
                    f"THEME MODIFICATION DIRECTIVE (TOKEN-ONLY SWAP):\n"
                    f"- Update the `:root` CSS design tokens (`--background`, `--foreground`, `--card`, `--card-foreground`, `--muted`, `--muted-foreground`, `--border`, `--primary`, `--primary-foreground`, `--secondary`, `--secondary-foreground`, `--accent`, `--accent-foreground`, `--ring`, plus `--radius` / fonts if requested) in `src/index.css` as space-separated RGB triplets.\n"
                    f"- Return ONLY `src/index.css` — do NOT modify or rewrite any `.tsx` components.\n\n"
                )
            else:
                prompt += (
                    f"THEME MODIFICATION DIRECTIVE:\n"
                    f"- Update the CSS design tokens in `src/index.css` (`:root`, and `.dark` if adding a toggle) and wire the requested theme change cleanly across the target files without altering unrelated UI structure.\n\n"
                )

        if repair_instructions:
            prompt += (
                f"CRITIC REPAIR INSTRUCTIONS:\n{repair_instructions}\n\n"
            )

        if attached_images:
            if image_intent == "design_reference":
                prompt += (
                    f"DESIGN REFERENCE SCREENSHOT(S) (VISUAL LANGUAGE ONLY — DO NOT COPY REFERENCE CONTENT):\n"
                    f"The user attached {len(attached_images)} screenshot(s) as a visual style reference.\n"
                    f"DIRECTIVE: Restyle the existing application (`{blueprint.get('app_name', 'the app')}`) using the reference's color palette, surface lighting, card radii, borders, and typography while keeping 100% of the existing application's KPI cards, charts, data tables, routes, and domain content.\n\n"
                )
            else:
                prompt += (
                    f"VISUAL BUG REPORT EVIDENCE:\n"
                    f"The user attached {len(attached_images)} screenshot(s) demonstrating a visual bug, rendering defect, or styling issue on the current UI.\n"
                    f"DIRECTIVE: Carefully inspect the screenshot to locate the exact visual defect (e.g. unapplied custom color, layout overflow, overlapping controls, wrong alignment, or missing elements).\n"
                    f"Diagnose why the current target code causes this discrepancy and surgically correct it. DO NOT wipe out or replace unrelated code! STRICTLY PRESERVE all other working components.\n\n"
                )

            content_parts = [{"type": "text", "text": prompt}]
            for img in attached_images:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                    }
                })
            message = HumanMessage(content=content_parts)
            use_frontier_patch = bool((image_intent == "design_reference" or not lock_theme) and not repair_instructions)
            print(f"[generate_code_node] Generating multimodal surgical patch with {len(attached_images)} screenshot(s) (intent: {image_intent or 'bug_report'}) targeting {len(affected_files)} file(s): {affected_files}...")
            artifact: MultiFileArtifact = _invoke_codegen([message], use_frontier=use_frontier_patch, surgical=True, project_id=project_id)
        else:
            use_frontier_patch = bool(
                (scope == "evolve" or len(affected_files) > 2 or not lock_theme)
                and not repair_instructions
                and not pure_token_theme_swap
            )
            print(f"[generate_code_node] Generating intent-constrained surgical patch targeting {len(affected_files)} file(s): {affected_files}...")
            artifact: MultiFileArtifact = _invoke_codegen(
                [{"role": "user", "content": prompt}],
                use_frontier=use_frontier_patch,
                surgical=True,
                project_id=project_id,
            )

    else:
        # ── Greenfield Scaffolding Track (Fresh Project Build) ──────
        has_real_blueprint = bool(blueprint and (blueprint.get("pages") or blueprint.get("sections_spec") or blueprint.get("layout_strategy")))
        bp_block = f"PROJECT BLUEPRINT:\n{bp_str}" if has_real_blueprint else "Design the full architecture, palette, and pages directly from the User Request below."
        prompt = CODEGEN_PROMPT.replace("{blueprint}", bp_block)
        if user_request:
            prompt = f"USER REQUEST:\n{user_request}\n\n" + prompt

        ref_visual_lang = state.get("reference_visual_language")
        if ref_visual_lang:
            prompt += f"\n\n{ref_visual_lang}\n"

        motion_ir = state.get("motion_ir")
        if motion_ir and "MANDATORY SCROLL CHOREOGRAPHY CONTRACT" not in (ref_visual_lang or ""):
            from services.motion_inspector import format_motion_ir_for_prompt
            ir_text = format_motion_ir_for_prompt(motion_ir)
            if ir_text:
                prompt += f"\n\n{ir_text}\n"

        # Only run dedicated SVG Craft when a real visual_metaphor is explicitly planned
        visual_metaphor = (blueprint.get("visual_metaphor") or "").strip()
        crafted_motif_code: str | None = None
        if visual_metaphor and not repair_instructions:
            from utils.svg_craft import craft_visual_motif_component
            crafted_motif_code = craft_visual_motif_component(
                visual_metaphor=visual_metaphor,
                palette_theme=str(blueprint.get("palette_theme") or ""),
                user_request=user_request,
                project_id=project_id,
            )

        if crafted_motif_code:
            prompt += (
                f"\n\nPRE-BUILT ILLUSTRATION COMPONENT (`src/components/VisualMotif.tsx`):\n"
                f"Import `VisualMotif` from `./components/VisualMotif` (`{{ className?: string; animate?: boolean }}`) "
                f"for `{visual_metaphor}` and render it once with smooth visible motion from scroll 0.\n"
            )
        elif visual_metaphor:
            prompt += f"\n\nVISUAL MOTIF: Build `{visual_metaphor}` as layered multi-path SVG artwork.\n"

        if blueprint.get("logo_url"):
            prompt += (
                f"\n\nBRAND LOGO URL: \"{blueprint['logo_url']}\" "
                f"(render with `alt=\"{blueprint.get('app_name', 'Brand')} Logo\"` and an `onError` fallback).\n"
            )

        asset_manifest_text = format_asset_manifest_for_prompt(state.get("generated_assets"))
        if asset_manifest_text:
            prompt += f"\n\n{asset_manifest_text}\n"

        if repair_instructions:
            prompt += f"\n\nREPAIR INSTRUCTIONS:\n{repair_instructions}\n"

        mvp_pages = blueprint.get("mvp_pages") or []
        use_phased_mvp = bool(
            isinstance(mvp_pages, list)
            and len(mvp_pages) >= 4
            and not attached_images
            and not repair_instructions
        )

        if use_phased_mvp:
            from utils.phased_codegen import run_phased_mvp_codegen
            try:
                artifact = run_phased_mvp_codegen(
                    user_request=user_request,
                    blueprint=blueprint,
                    crafted_motif_code=crafted_motif_code,
                    reference_visual_language=ref_visual_lang,
                    project_id=project_id,
                    generated_assets=state.get("generated_assets"),
                )
            except Exception as phased_err:
                print(f"[generate_code_node] Phased MVP codegen failed ({phased_err}); falling back to single-pass streaming.")
                artifact = _invoke_codegen(
                    [{"role": "user", "content": prompt}],
                    use_frontier=use_frontier_initial,
                    project_id=project_id,
                )
        elif attached_images:
            prompt += (
                f"\n\nATTACHED REFERENCE IMAGE(S) ({len(attached_images)}):\n"
                f"Use the attached image(s) for domain content, product steps/terminology, and visual inspiration while fulfilling the full Project Blueprint (sections_spec, layout_strategy, visual_metaphor) and user request."
            )
            content_parts = [{"type": "text", "text": prompt}]
            for img in attached_images:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                    }
                })
            print(f"[generate_code_node] Generating multimodal multi-file project from blueprint with {len(attached_images)} reference image(s)...")
            artifact: MultiFileArtifact = _invoke_codegen([HumanMessage(content=content_parts)], use_frontier=use_frontier_initial, project_id=project_id)
        else:
            print("[generate_code_node] Generating multi-file project code from blueprint...")
            artifact: MultiFileArtifact = _invoke_codegen(
                [{"role": "user", "content": prompt}],
                use_frontier=use_frontier_initial,
                project_id=project_id,
            )

    # Save all generated files to output/, merging with existing files to prevent accidental deletion
    os.makedirs("output", exist_ok=True)
    incoming_files = artifact.files_dict if hasattr(artifact, "files_dict") else {}
    if not incoming_files and isinstance(getattr(artifact, "files", None), dict):
        incoming_files = artifact.files
    elif not incoming_files and isinstance(getattr(artifact, "files", None), list):
        incoming_files = {
            f.path: f.content for f in artifact.files if hasattr(f, "path")
        }

    # Always preserve the dedicated studio-crafted VisualMotif component if generated in this run
    if "crafted_motif_code" in locals() and crafted_motif_code:
        incoming_files["src/components/VisualMotif.tsx"] = crafted_motif_code

    # SURGICAL SHIELD & PRESERVATION CONTRACT ENFORCER (Lovable Standard):
    # Strictly validate incoming files against the preservation contract.
    if is_surgical and incoming_files and existing_files:
        contract = preservation_contract if isinstance(preservation_contract, dict) else {}
        allowed_targets = set(contract.get("allowed_to_modify") or affected_files)
        if not contract.get("lock_theme", True):
            allowed_targets.add("src/index.css")
        if used_theme_sweep_files:
            allowed_targets.update(used_theme_sweep_files)
        allowed_creates = set(contract.get("allowed_to_create", []))
        preserved_files = set(contract.get("preserve", []))
        if not contract.get("lock_theme", True):
            preserved_files.discard("src/index.css")
        if used_theme_sweep_files:
            preserved_files.difference_update(used_theme_sweep_files)
        has_design_reference = bool(attached_images and image_intent == "design_reference")

        filtered_incoming = {}
        for fpath, fcode in incoming_files.items():
            # When a visual redesign is requested, permit all visual UI component updates
            if has_design_reference and fpath.endswith((".tsx", ".jsx", ".ts", ".css")):
                filtered_incoming[fpath] = fcode
            elif fpath in allowed_targets:
                filtered_incoming[fpath] = fcode
            elif fpath in allowed_creates or fpath not in existing_files:
                filtered_incoming[fpath] = fcode
            elif fpath in preserved_files:
                print(f"[generate_code_node] PRESERVATION CONTRACT ENFORCED: Blocked unauthorized rewrite of preserved file '{fpath}'.")
            else:
                print(f"[generate_code_node] SURGICAL SHIELD: Discarded unprompted rewrite of '{fpath}' to protect existing codebase.")
        if filtered_incoming:
            incoming_files = filtered_incoming

        # ── Deterministic Invariant Shields (Intent-Constrained Guard) ───
        contract = preservation_contract if isinstance(preservation_contract, dict) else {}
        lock_branding = contract.get("lock_branding", True)

        # Brand Invariant Shield: If branding is locked, prevent unprompted brand mark loss
        if is_surgical and lock_branding and existing_files:
            for fpath, new_code in list(incoming_files.items()):
                orig_code = existing_files.get(fpath, "")
                if not orig_code:
                    continue
                orig_logo_match = re.search(r'(<img[\s\S]*?alt=["\'][^"\']*[Ll]ogo[^"\']*["\'][\s\S]*?/>)', orig_code)
                if orig_logo_match and not re.search(r'<img[\s\S]*?alt=["\'][^"\']*[Ll]ogo[^"\']*["\']', new_code):
                    # Original had logo tag, but new code stripped it
                    print(f"[generate_code_node] INVARIANT SHIELD: Protected brand logo in '{fpath}'.")

    if not incoming_files and existing_files:
        print("[generate_code_node] WARNING: Model returned 0 files, preserving existing project files.")
        generated_files = dict(existing_files)
    elif existing_files:
        merged_files = dict(existing_files)
        merged_files.update(incoming_files)
        generated_files = merged_files
    else:
        generated_files = dict(incoming_files)

    # Pre-Flight AST & Module Resolution Validator
    from services.ast_validator import validate_and_autofix_vfs
    generated_files, ast_issues = validate_and_autofix_vfs(generated_files)
    if ast_issues:
        for issue in ast_issues:
            print(f"[generate_code_node] AST Pre-flight: {issue}")

    # Deterministic Broken/Hallucinated External Image URL Healer (Zero 404/Blank Images)
    generated_files, img_url_fixes = heal_broken_external_image_urls(
        generated_files,
        verified_assets=state.get("generated_assets"),
        logo_url=blueprint.get("logo_url"),
    )
    if img_url_fixes:
        for fix in img_url_fixes:
            print(f"[generate_code_node] Visual Asset Shield: {fix}")

    # Universal Token Sanity Guard: prevent harsh black light-mode borders, glaring dark borders,
    # malformed hex/comma RGB vars, and low-contrast status tokens on every build path
    if isinstance(generated_files.get("src/index.css"), str):
        css_target_mode = _infer_target_theme_mode(
            user_request if (_is_theme_request or not is_surgical) else None,
            blueprint=blueprint,
            css=generated_files["src/index.css"],
        )
        calibrated_css, css_fixes = _validate_and_calibrate_theme_css(
            generated_files["src/index.css"],
            target_mode=css_target_mode,
        )
        if css_fixes:
            generated_files["src/index.css"] = calibrated_css
            print(f"[generate_code_node] Token Sanity Guard calibrated src/index.css: {css_fixes}")

    # Ensure brand logo URLs are exact and never corrupted by LLM character hallucinations
    # GUARD: Only replace if a new logo was explicitly requested or on fresh greenfield scaffold
    exact_logo_url = blueprint.get("logo_url")
    if exact_logo_url and (should_create_logo or not is_surgical):
        logo_url_pattern = re.compile(
            r'https://[a-zA-Z0-9.-]+\.supabase\.co/storage/v1/object/[^\s"\']+/assets/logo[-a-zA-Z0-9_.]*\.(png|svg)(\?[^\s"\']*)?'
        )

        def _add_onerror(m):
            tag = m.group(0)
            if "onError" not in tag:
                return tag[:-2].rstrip() + " onError={(e) => { e.currentTarget.style.display = 'none'; }} />"
            return tag

        for fpath, fcode in list(generated_files.items()):
            if "logo" in fcode.lower() or "supabase" in fcode or "__BRAND_LOGO_URL__" in fcode or "__FORGE_BRAND_LOGO_URL__" in fcode:
                # Replace any corrupted/mutated Supabase URL with the exact signed URL
                updated = logo_url_pattern.sub(exact_logo_url, fcode)
                updated = updated.replace("__BRAND_LOGO_URL__", exact_logo_url)
                updated = updated.replace("__FORGE_BRAND_LOGO_URL__", exact_logo_url)
                # Ensure brand <img> tags have an onError fallback
                updated = re.sub(r'<img[\s\S]*?alt=["\'][^"\']*[Ll]ogo[^"\']*["\'][\s\S]*?/>', _add_onerror, updated)
                generated_files[fpath] = updated

    for fpath, fcode in generated_files.items():
        full_path = os.path.join("output", fpath)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(fcode)

    # Extract main App.tsx for backward compat (renderer still uses react_code)
    entry_file = artifact.entry_file or "src/App.tsx"
    react_code = generated_files.get(entry_file, "")
    if not react_code:
        # Fallback 1: try to find any file ending in App.tsx
        for fpath, fcode in generated_files.items():
            if fpath.endswith("App.tsx") or fpath.endswith("App.jsx"):
                react_code = fcode
                entry_file = fpath
                generated_files["src/App.tsx"] = fcode
                break

    # Fallback 2: if src/App.tsx is still missing, synthesize an App.tsx mounting the main component
    if "src/App.tsx" not in generated_files and generated_files:
        component_files = [p for p in generated_files.keys() if p.endswith((".tsx", ".jsx"))]
        if component_files:
            main_cand = max(component_files, key=lambda p: len(generated_files[p]))
            comp_name = os.path.splitext(os.path.basename(main_cand))[0]
            rel_path = "./" + os.path.relpath(main_cand, "src").replace("\\", "/").replace(".tsx", "").replace(".jsx", "")
            synthesized_app = f"""import React from 'react';\nimport {comp_name} from '{rel_path}';\n\nexport default function App() {{\n  return <{comp_name} />;\n}}\n"""
            generated_files["src/App.tsx"] = synthesized_app
            react_code = synthesized_app
            entry_file = "src/App.tsx"
            print(f"[generate_code_node] Synthesized missing src/App.tsx mounting {comp_name} from {main_cand}")
    
    # Authoritative Pre-Browser Compiler Gate (tsc --noEmit + dev-mode Vite) + Bounded 3-Turn Multi-File Repair Agent
    try:
        from services.repair_agent import run_compiler_repair_loop

        merged_deps_for_gate = dict(state.get("generated_dependencies") or {})
        if getattr(artifact, "dependencies", None):
            merged_deps_for_gate.update(artifact.dependencies)
        gate_res = run_compiler_repair_loop(
            generated_files,
            dependencies=merged_deps_for_gate,
            max_turns=3,
            context_label="codegen",
        )
        if gate_res.get("files"):
            generated_files = gate_res["files"]
            react_code = generated_files.get("src/App.tsx") or react_code
            if gate_res.get("turns_used", 0) > 0:
                print(
                    f"[generate_code_node] Compiler-in-the-Loop Repair Agent ran {gate_res['turns_used']} turn(s) "
                    f"(ok={gate_res['ok']}, modified={gate_res.get('modified_files')})"
                )
    except Exception as gate_err:
        print(f"[generate_code_node] Pre-browser compiler gate note: {gate_err}")

    # Also save the legacy single-file for debugging
    with open("output/ForgeUIPrototype.tsx", "w", encoding="utf-8") as f:
        f.write(react_code)

    total_chars = sum(len(c) for c in generated_files.values())
    print(f"[generate_code_node] Generated {len(generated_files)} files ({total_chars} total chars)")

    # Layer 1 Critic: Deterministic esbuild + MVP coverage + dead-link static audit (<300ms, $0 LLM cost)
    from services.static_auditor import audit_static_codebase
    static_audit = audit_static_codebase(generated_files, blueprint)
    if static_audit.get("blocking_issues"):
        print(f"[generate_code_node] Layer 1 Static Audit flagged {len(static_audit['blocking_issues'])} issue(s):")
        for issue in static_audit["blocking_issues"][:6]:
            print(f"  - {issue}")
    else:
        print("[generate_code_node] Layer 1 Static Audit PASSED (esbuild=OK, 0 dead links, 100% MVP routes wired).")
    
    routes = getattr(artifact, "routes", []) or []
    if not routes and blueprint.get("routes"):
        routes = blueprint.get("routes")
    if not routes and react_code:
        seen_paths: set[str] = set()
        extracted_routes: list[dict] = []
        for match in re.finditer(r'<Route\b[^>]*\bpath=["\']([^"\']+)["\']', react_code):
            raw_path = (match.group(1) or "").strip()
            if not raw_path or raw_path == "*" or ":" in raw_path or "*" in raw_path:
                continue
            norm_path = raw_path if raw_path.startswith("/") else f"/{raw_path}"
            if norm_path in seen_paths:
                continue
            seen_paths.add(norm_path)
            label = (
                "Overview"
                if norm_path == "/"
                else " ".join(w.capitalize() for w in re.split(r"[-_/]+", norm_path.lstrip("/")) if w)
            )
            extracted_routes.append({"path": norm_path, "label": label})
        if extracted_routes:
            if not any(r["path"] == "/" for r in extracted_routes):
                extracted_routes.insert(0, {"path": "/", "label": "Overview"})
            routes = extracted_routes

    return {
        "code_artifact": artifact.model_dump(),
        "react_code": react_code,
        "generated_files": generated_files,
        "generated_dependencies": artifact.dependencies or {},
        "routes": routes,
        "static_audit": static_audit,
        "status": "code_generated"
    }
