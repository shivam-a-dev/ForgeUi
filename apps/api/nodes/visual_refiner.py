# nodes/visual_refiner.py
"""
Visual Refiner Node for ForgeUI.

Dedicated aesthetic repair specialist:
When visual_critic detects visual, layout, contrast, responsive, or styling defects,
this node refines the target components using the reasoning model.
Unlike syntax_fixer (which only patches compile/import syntax errors), visual_refiner
operates with full design system context to elevate aesthetic polish, fix alignment,
and resolve mobile/theme issues without breaking application logic.
"""

import json
import os
import re
from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime
from models import design_model_candidates
from schemas import ForgeState, MultiFileArtifact, ProjectContext
from services.ast_validator import (
    extract_data_contract_context,
    heal_broken_external_image_urls,
    validate_and_autofix_vfs,
    validate_ts_syntax,
)
from services.content_inventory import format_inventory
from services.image_service import format_asset_manifest_for_prompt
from services.version_history import get_version
from utils.file_block_parser import (
    SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    stream_file_blocks_with_fallbacks,
)

VISUAL_REFINER_PROMPT = """You are a Senior Design Systems Architect and Lead Frontend Engineer for ForgeUI.
The Visual Critic and Browser QA Agent evaluated the rendered UI prototype and identified specific visual, styling, or responsive flaws.

YOUR MISSION:
Refine and elevate the styling, layout, theme tokens, and component structure in the target file(s) to completely resolve the issues below, while maintaining 100% of the existing project's identity (`app_name`, branding), functional state, hooks, mock data, and business logic.

PROJECT BLUEPRINT (Product Identity, Domain & Core Features):
{blueprint}

USER'S REQUEST:
{user_request}

CRITIC REPAIR INSTRUCTIONS:
{repair_instructions}

SPECIFIC ISSUES DETECTED:
{issues_list}

ACTIVE THEME & PALETTE:
{palette_theme}

CORE DESIGN & REFINEMENT DIRECTIVES:
1. PRESERVE PRODUCT IDENTITY, LOGIC & FEATURES:
   - Retain the project's established `app_name`, domain metrics, state, hooks, handlers, tabs, forms, and mock data defined in the Project Blueprint and current target files.
   - Never replace the product's `app_name` or domain content with the literal text/topic of a reference screenshot unless the user explicitly requested cloning that product.
   - Never delete, simplify, or replace working components with empty placeholders or mock comments.
2. VISUAL POLISH & ELEVATION:
   - Ensure cohesive card surfaces, borders, and typography hierarchy.
   - Use the project's design tokens from `src/index.css` (`bg-background`, `bg-card`, `text-foreground`, `border-border`, `bg-primary`, etc.) for theme harmony.
   - Fix any text wrapping in navigation (use `whitespace-nowrap truncate`).
   - Ensure header elements, inputs, and action buttons have distinct spacing (`gap-3 sm:gap-4`) and never collide.
3. RESPONSIVE DESIGN (375px Mobile & 1280px Desktop):
   - Replace fixed column layouts with responsive stacks: `grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3` or `flex flex-col md:flex-row`.
   - Prevent horizontal scrolling: ensure no element exceeds viewport width (use `max-w-full`, `overflow-x-clip`).
   - If mobile navigation or drawer is mentioned, ensure the toggle button opens a clean slide-over drawer with backdrop overlay.
4. ZERO SYNTAX CORRUPTION & OPINIONATED STACK ONLY:
   - Return COMPLETE, working TypeScript/TSX code for the modified files.
   - Ensure all JSX tags, parentheses, and template literal backticks match cleanly.
   - Use ONLY `lucide-react` for icons (NEVER import `@heroicons/react`, `react-icons`, or uninstalled npm packages).
   - Allowed external packages ONLY: `react`, `react-dom`, `react-router-dom`, `lucide-react`, `recharts`, `framer-motion`, `date-fns`, `clsx`, `tailwind-merge`, `@tanstack/react-table`, `canvas-confetti`.

CURRENT TARGET FILES:
{target_files_context}

Return ONLY the refined files using the `<forge_meta>` and `<forge_file path="...">...</forge_file>` output format below."""


def _identify_refinement_targets(
    repair_instructions: str,
    issues: list[str],
    generated_files: dict[str, str],
    affected_files: list[str] | None = None,
    is_redesign: bool = False,
    reference_visual_language: str | None = None,
    is_surgical_patch: bool = False,
) -> list[str]:
    """
    Identifies which files should be modified to resolve the visual critique.
    When `is_surgical_patch` is True, strictly stays inside the patch scope and
    never fans out to unrelated shell/theme/App.tsx files.
    """
    if not generated_files:
        return []

    combined_text = f"{repair_instructions}\n" + "\n".join(issues)
    targets: list[str] = []

    # 1. Direct file path citations (e.g. "FILE: src/components/Sidebar.tsx" or "in src/App.tsx")
    for fpath in generated_files:
        if fpath in combined_text:
            targets.append(fpath)

    # 2. Match component names in text (e.g. "Sidebar", "Header", "Navbar", "Overview")
    for fpath in generated_files:
        if fpath in targets or not fpath.endswith((".tsx", ".jsx")):
            continue
        basename = fpath.rsplit("/", 1)[-1].replace(".tsx", "").replace(".jsx", "")
        if re.search(rf"\b{re.escape(basename)}\b", combined_text, re.IGNORECASE):
            targets.append(fpath)

    # 3. During reference redesigns or theme mismatches, include .tsx files still holding discordant surface classes
    #    (NEVER fan out to unrelated theme files during a surgical patch!)
    combined_lower = combined_text.lower()
    if not is_surgical_patch:
        theme_or_redesign = is_redesign or any(
            kw in combined_lower for kw in ["theme", "light", "dark", "pastel", "surface", "palette", "reference", "visual language"]
        )
        if theme_or_redesign:
            ref_lower = (reference_visual_language or combined_text).lower()
            wants_light = any(k in ref_lower for k in ["light", "white", "pastel", "lilac", "lavender", "cream", "#f", "#e"])
            wants_dark = any(k in ref_lower for k in ["dark", "obsidian", "midnight", "charcoal", "#0", "#1"]) and not wants_light
            for fpath, code in generated_files.items():
                if not fpath.endswith((".tsx", ".jsx")) or fpath in targets or not isinstance(code, str):
                    continue
                if wants_light and any(dc in code for dc in ["bg-slate-950", "bg-zinc-950", "bg-slate-900", "bg-[#0"]):
                    targets.append(fpath)
                elif wants_dark and any(lc in code for lc in ["bg-white", "bg-slate-50", "bg-[#f", "bg-[#F"]):
                    targets.append(fpath)

    # 4. Use affected_files if still empty (or include them on surgical patches)
    if affected_files and (not targets or is_surgical_patch):
        for fpath in affected_files:
            if fpath in generated_files and fpath not in targets:
                targets.append(fpath)

    # 5. If mobile, theme, completeness, animation, or global layout issue, ensure App.tsx and shell components are included
    #    (Skipped during surgical patches so we never touch unrelated shell/App files.)
    if not is_surgical_patch and (
        not targets or any(
            kw in combined_lower
            for kw in ["theme", "mobile", "layout", "drawer", "overflow", "sidebar", "navbar", "header", "missing", "stub", "section", "animation", "motion", "incomplete"]
        )
    ):
        if "src/App.tsx" in generated_files and "src/App.tsx" not in targets:
            targets.append("src/App.tsx")
        for fpath in generated_files:
            if any(k in fpath.lower() for k in ["header", "sidebar", "navbar", "overview"]):
                if fpath not in targets and len(targets) < 6:
                    targets.append(fpath)

    # 6. Default fallback to App.tsx or first file
    if not targets:
        targets = ["src/App.tsx"] if "src/App.tsx" in generated_files else [next(iter(generated_files))]

    return targets[:6]


def visual_refiner_node(state: ForgeState, runtime: Runtime[ProjectContext] = None) -> dict:
    """
    Refines visual styling, layout, theme, and responsiveness of target files
    based on the Visual Critic's evaluation.
    """
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) or state.get("project_id")
    generated_files = dict(state.get("generated_files") or {})
    if not generated_files:
        print("[visual_refiner] No files available to refine. Skipping.")
        return {"status": "code_generated"}

    critique = state.get("critique") or {}
    issues = critique.get("issues", []) if isinstance(critique, dict) else []
    repair_instructions = critique.get("repair_instructions", "") if isinstance(critique, dict) else ""
    repair_tickets = critique.get("repair_tickets", []) if isinstance(critique, dict) else []
    blueprint = state.get("blueprint") or {}
    bp_str = json.dumps(blueprint, indent=2) if blueprint else "No blueprint provided"
    user_request = state.get("sanitized_request") or state.get("user_request", "")
    palette_theme = blueprint.get("palette_theme") or "Modern Responsive Theme"
    static_audit = state.get("static_audit") or {}

    is_follow_up = bool(
        state.get("delta_plan")
        or state.get("scope") in ("patch", "evolve")
        or state.get("mode") == "iterate"
    )
    is_redesign = bool(is_follow_up and state.get("image_intent") == "design_reference")
    change_req = state.get("change_request") or {}
    is_theme_change_turn = bool(
        is_redesign
        or change_req.get("affects_theme")
        or change_req.get("intent_domain") == "theme_styling"
    )
    is_surgical_patch = bool(
        state.get("scope") == "patch"
        and generated_files
        and not is_redesign
        and not is_theme_change_turn
    )
    preservation_contract = state.get("preservation_contract") or {}
    reference_visual_language = state.get("reference_visual_language")

    # ── Mode A: Targeted Missing-Page / Dead-Link Recovery (0 full rewrite!) ──
    # NEVER run missing-page synthesis during a surgical patch — only on full/evolve builds.
    mvp_pages = blueprint.get("mvp_pages") or []
    pages_to_build = []
    if not is_surgical_patch:
        missing_from_audit = ((static_audit.get("mvp_coverage") or {}).get("missing_pages") or [])
        missing_ticket_paths = {
            t.get("file_path") for t in repair_tickets
            if isinstance(t, dict) and t.get("ticket_type") == "missing_page" and t.get("file_path")
        }
        seen_build_paths: set[str] = set()
        for mp in missing_from_audit:
            fp = mp.get("file_path")
            if fp and fp not in seen_build_paths:
                pages_to_build.append(mp)
                seen_build_paths.add(fp)
        for mp in mvp_pages:
            fp = mp.get("file_path")
            if fp and fp in missing_ticket_paths and fp not in seen_build_paths:
                pages_to_build.append(mp)
                seen_build_paths.add(fp)

    if pages_to_build:
        from utils.phased_codegen import build_targeted_pages, synthesize_deterministic_app_tsx
        print(f"[visual_refiner] Mode A: Building {len(pages_to_build)} missing/stub MVP page(s): {[p['file_path'] for p in pages_to_build]}")
        try:
            built = build_targeted_pages(
                pages_to_build=pages_to_build,
                existing_files=generated_files,
                blueprint=blueprint,
                user_request=user_request,
                extra_instructions=f"\nCRITIC NOTES:\n{repair_instructions}",
                project_id=project_id,
                label_prefix="visual_refiner:page_builder",
            )
            for fp, fc in built.items():
                generated_files[fp] = fc
            if mvp_pages:
                generated_files["src/App.tsx"] = synthesize_deterministic_app_tsx(mvp_pages, generated_files)
        except Exception as pb_err:
            print(f"[visual_refiner] Mode A targeted page build warning: {pb_err}")

    # Prioritize exact file paths cited in structured Layer 3 RepairTickets
    ticket_targets = [
        t["file_path"] for t in repair_tickets
        if isinstance(t, dict) and t.get("file_path") in generated_files and t.get("ticket_type") != "missing_page"
    ]
    inferred_targets = _identify_refinement_targets(
        repair_instructions=repair_instructions,
        issues=issues,
        generated_files=generated_files,
        affected_files=state.get("affected_files"),
        is_redesign=is_redesign,
        reference_visual_language=reference_visual_language,
        is_surgical_patch=is_surgical_patch,
    )
    allowed_patch_files: set[str] = set()
    if is_surgical_patch:
        contract_allowed = (
            preservation_contract.get("allowed_to_modify")
            if isinstance(preservation_contract, dict)
            else None
        ) or []
        allowed_patch_files.update(fp for fp in contract_allowed if fp in generated_files)
        allowed_patch_files.update(fp for fp in (state.get("affected_files") or []) if fp in generated_files)
        allowed_patch_files.update(ticket_targets)
        # If a chart/data token fix is needed, allow src/lib/data.ts when explicitly cited
        if "src/lib/data.ts" in generated_files and (
            "data.ts" in repair_instructions or "CHART_COLORS" in repair_instructions
            or any("chart" in str(i).lower() for i in issues)
        ):
            allowed_patch_files.add("src/lib/data.ts")

    raw_targets = list(dict.fromkeys(ticket_targets + inferred_targets))
    if is_surgical_patch and allowed_patch_files:
        scoped_targets = [fp for fp in raw_targets if fp in allowed_patch_files]
        target_paths = (scoped_targets or list(allowed_patch_files))[:4]
    else:
        target_paths = raw_targets[:6]

    # Append structured per-file ticket details into repair_instructions for surgical clarity
    if repair_tickets:
        ticket_lines = [
            f"- [{t.get('ticket_type', 'fix').upper()}] {t.get('file_path')}: {t.get('description')} -> FIX: {t.get('exact_fix')}"
            for t in repair_tickets
            if isinstance(t, dict)
        ]
        if ticket_lines:
            repair_instructions = (
                (repair_instructions + "\n\nSTRUCTURED PER-FILE REPAIR TICKETS:\n" + "\n".join(ticket_lines)).strip()
            )

    print(f"[visual_refiner] Refining visual styling in target file(s): {target_paths}...")

    # Build context for target files
    target_contexts = []
    for fpath in target_paths:
        code = generated_files.get(fpath, "")
        target_contexts.append(f"// File: {fpath}\n```tsx\n{code}\n```")
    target_files_str = "\n\n".join(target_contexts)

    issues_str = "\n".join(f"- {issue}" for issue in issues) if issues else "General aesthetic refinement requested."

    prompt = (
        VISUAL_REFINER_PROMPT
        .replace("{blueprint}", bp_str)
        .replace("{user_request}", user_request)
        .replace("{repair_instructions}", repair_instructions or "Elevate visual design and resolve layout defects.")
        .replace("{issues_list}", issues_str)
        .replace("{palette_theme}", palette_theme)
        .replace("{target_files_context}", target_files_str)
    )
    if is_surgical_patch:
        prompt += (
            f"\n\nSTRICT SURGICAL PATCH MODE:\n"
            f"Fix ONLY the specific issue requested by the user (`{user_request}`) inside the target file(s): {target_paths}.\n"
            f"Do NOT rewrite unrelated sections, theme tokens, navigation shells, or mobile layouts that the user did not ask to modify.\n"
            f"If editing chart or bar colors, NEVER pass bare `var(--chart-1)` into inline styles or Recharts props when `src/index.css` defines RGB triplets — ALWAYS use `rgb(var(--chart-1))` or explicit hex colors.\n"
        )

    data_contract = extract_data_contract_context({
        fp: fc for fp, fc in generated_files.items() if fp not in target_paths
    })
    if data_contract:
        prompt += (
            f"\n\nREAD-ONLY DATA & TYPE DEFINITIONS (USE EXACT PROPERTY NAMES FROM THESE INTERFACES — DO NOT MODIFY OR RETURN):\n"
            f"```ts\n{data_contract}\n```\n"
        )

    inventory_text = format_inventory(state.get("content_inventory"))
    if inventory_text:
        prompt += (
            f"\n\nMANDATORY CONTENT INVENTORY (MUST ALL BE PRESENT IN THE OUTPUT):\n"
            f"Every item listed below is part of this product and must remain present in the rendered UI (restyled as needed, never deleted or replaced with reference topics):\n"
            f"{inventory_text}\n"
        )

    refiner_assets_text = format_asset_manifest_for_prompt(state.get("generated_assets"))
    if refiner_assets_text:
        prompt += f"\n\n{refiner_assets_text}\n"

    # Provide original source from the previous version in history if any content was lost
    version_history = state.get("version_history") or []
    restore_version = state.get("restore_version")
    prev_entry = (
        get_version(version_history, restore_version)
        if restore_version
        else (version_history[-1] if version_history else None)
    )
    if prev_entry and prev_entry.get("generated_files"):
        prev_files = prev_entry["generated_files"]
        prev_snippets = [
            f"// Previous version (v{prev_entry['version']}) {fp}:\n```tsx\n{prev_files[fp][:10000]}\n```"
            for fp in target_paths
            if fp in prev_files and prev_files[fp] != generated_files.get(fp)
        ]
        if prev_snippets:
            prompt += (
                f"\n\nPREVIOUS VERSION SOURCE CODE (USE THIS TO RESTORE ANY MISSING CHARTS, KPI CARDS, TABLES, OR SECTIONS):\n"
                + "\n\n".join(prev_snippets)
                + "\n"
            )

    attached_images = state.get("attached_images") or []
    reference_visual_language = state.get("reference_visual_language")
    try:
        if attached_images:
            if is_redesign:
                ref_lang = f"\nExtracted Reference Visual Language:\n{reference_visual_language}\n" if reference_visual_language else ""
                prompt += (
                    f"\n\nUSER REFERENCE SCREENSHOTS (VISUAL LANGUAGE ONLY — DO NOT COPY REFERENCE CONTENT):\n"
                    f"The user attached {len(attached_images)} reference screenshot(s). "
                    f"Adopt ONLY their visual styling (color palette, light/dark surface tones, border radii, shadows, typography, spacing, and layout grammar) into {blueprint.get('app_name', 'the existing application')}.\n"
                    f"{ref_lang}"
                    f"Keep 100% of {blueprint.get('app_name', 'the application')}'s own domain content, metrics, and features. Never copy the reference screenshot's unrelated topics or widgets.\n"
                )
            else:
                prompt += (
                    f"\n\nUSER ATTACHED REFERENCE IMAGE(S) ({len(attached_images)}):\n"
                    f"Use the attached image(s) alongside the Project Blueprint and Critic Repair Instructions to ensure the UI faithfully fulfills both the domain content and requested visual/interactive quality.\n"
                )
            prompt += "\n\n" + SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS
            content_parts = [{"type": "text", "text": prompt}]
            for img in attached_images:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                    }
                })
            messages = [HumanMessage(content=content_parts)]
            print(f"[visual_refiner] Streaming multimodal refiner with {len(attached_images)} reference image(s)...")
        else:
            prompt += "\n\n" + SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS
            messages = [{"role": "user", "content": prompt}]

        def _on_refined_file(path: str, count: int, elapsed: float):
            if not project_id:
                return
            try:
                from services.run_manager import run_manager
                run_manager.broadcast_node_progress(
                    project_id,
                    "visual_refiner",
                    f"Refined {path} ({count} file{'s' if count != 1 else ''}, {elapsed:.0f}s)...",
                )
            except Exception:
                pass

        try:
            artifact: MultiFileArtifact = stream_file_blocks_with_fallbacks(
                design_model_candidates,
                messages,
                label_prefix="visual_refiner",
                wall_timeout=90.0,
                require_entry_file=False,
                on_file_streamed=_on_refined_file if project_id else None,
            )
        except Exception as mm_err:
            if attached_images:
                print(f"[visual_refiner] Multimodal refiner failed ({mm_err}); retrying text-only...")
                artifact = stream_file_blocks_with_fallbacks(
                    design_model_candidates,
                    [{"role": "user", "content": prompt}],
                    label_prefix="visual_refiner:text",
                    wall_timeout=90.0,
                    require_entry_file=False,
                    on_file_streamed=_on_refined_file if project_id else None,
                )
            else:
                raise
        incoming_files = artifact.files_dict if hasattr(artifact, "files_dict") else {}
        if not incoming_files and isinstance(getattr(artifact, "files", None), dict):
            incoming_files = artifact.files
        elif not incoming_files and isinstance(getattr(artifact, "files", None), list):
            incoming_files = {
                f.path: f.content for f in artifact.files if hasattr(f, "path")
            }

        if not incoming_files:
            print("[visual_refiner] No files returned from refinement model. Keeping existing files.")
            return {
                "generated_files": generated_files,
                "react_code": generated_files.get("src/App.tsx") or state.get("react_code") or "",
                "status": "code_generated",
            }

        # Validate incoming files with TypeScript AST syntax validator
        syntax_errors = validate_ts_syntax(incoming_files)
        updated_files = dict(generated_files)
        permitted_surgical_set = set(target_paths) | allowed_patch_files

        for fpath, fcode in incoming_files.items():
            # SURGICAL SHIELD: On surgical patches, block unauthorized rewrites of untouched files
            if is_surgical_patch and fpath in generated_files and fpath not in permitted_surgical_set:
                print(
                    f"[visual_refiner] SURGICAL SHIELD: Blocked unauthorized rewrite of untouched file '{fpath}' "
                    f"(allowed: {sorted(permitted_surgical_set)})."
                )
                continue

            if fpath in syntax_errors:
                print(f"[visual_refiner] Refined file '{fpath}' produced syntax error: {syntax_errors[fpath]}. Discarding bad file.")
                continue

            # Anti-truncation guard: if refined file dropped > 35% of code length, discard
            orig_code = generated_files.get(fpath, "")
            if orig_code and len(fcode) < len(orig_code) * 0.65:
                print(f"[visual_refiner] Refined file '{fpath}' lost significant code ({len(fcode)} vs {len(orig_code)} chars). Preserving original to prevent degradation.")
                continue

            updated_files[fpath] = fcode
            print(f"[visual_refiner] Successfully refined visual styling of '{fpath}' ({len(fcode)} chars).")

        # Run full VFS pre-flight healing (dual export normalization, lucide icon verification, prop fallbacks)
        updated_files, vfs_issues = validate_and_autofix_vfs(updated_files)
        for v_iss in vfs_issues:
            print(f"[visual_refiner] VFS Post-Refinement Heal: {v_iss}")

        updated_files, img_fixes = heal_broken_external_image_urls(
            updated_files,
            verified_assets=state.get("generated_assets"),
            logo_url=blueprint.get("logo_url") or state.get("logo_url"),
        )
        for img_fix in img_fixes:
            print(f"[visual_refiner] Visual Asset Shield: {img_fix}")

        # Run Token Sanity Guard on src/index.css so visual refinement never introduces harsh borders or malformed RGB tokens
        if isinstance(updated_files.get("src/index.css"), str):
            from utils.theme_utils import validate_and_calibrate_theme_css
            calibrated_css, css_fixes = validate_and_calibrate_theme_css(updated_files["src/index.css"])
            if css_fixes:
                updated_files["src/index.css"] = calibrated_css
                print(f"[visual_refiner] Token Sanity Guard calibrated src/index.css: {css_fixes}")

        # Authoritative Transactional Compiler Gate (tsc --noEmit + dev-mode Vite) + 2-Turn Self-Healing
        from services.repair_agent import run_compiler_repair_loop
        from services.vite_builder import build_vite_bundle
        deps = dict(state.get("generated_dependencies") or {})
        gate_res = run_compiler_repair_loop(
            updated_files,
            dependencies=deps,
            max_turns=2,
            context_label="visual_refiner",
        )
        if gate_res.get("ok"):
            updated_files = gate_res["files"]
        else:
            prev_build = build_vite_bundle(generated_files, deps)
            if prev_build.get("ok"):
                err_preview = str((gate_res.get("gate") or {}).get("formatted_report") or "")[:200]
                print(
                    f"[visual_refiner] Transactional Compiler Gate REJECTED refiner patch "
                    f"({err_preview}). Preserving last working build."
                )
                return {
                    "generated_files": generated_files,
                    "react_code": generated_files.get("src/App.tsx") or state.get("react_code") or "",
                    "render_error": None,
                    "status": "code_generated",
                }
            updated_files = gate_res.get("files") or updated_files

        from services.static_auditor import audit_static_codebase
        refreshed_static = audit_static_codebase(updated_files, blueprint)
        print(
            f"[visual_refiner] Post-refinement Layer 1 Static Audit: passed={refreshed_static.get('passed')}, "
            f"issues={len(refreshed_static.get('blocking_issues') or [])}"
        )

        return {
            "generated_files": updated_files,
            "react_code": updated_files.get("src/App.tsx") or state.get("react_code") or "",
            "static_audit": refreshed_static,
            "render_error": None,
            "status": "code_generated",
        }

    except Exception as refiner_err:
        print(f"[visual_refiner] Visual refinement invocation failed: {refiner_err}. Preserving working files.")
        return {
            "generated_files": generated_files,
            "react_code": generated_files.get("src/App.tsx") or state.get("react_code") or "",
            "status": "code_generated",
        }

