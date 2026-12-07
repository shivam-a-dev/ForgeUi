# nodes/router.py
"""
Scope & Intent Router Node for ForgeUI.

The single traffic controller of the generation pipeline:
1. Detects multimodal Vision-to-Code requests (attached screenshots).
2. Classifies follow-up requests on existing projects (patch vs evolve vs scaffold rebuild).
3. Routes clean execution paths to:
   - 'patch' (surgical modifications or reference-driven visual redesigns)
   - 'evolve' (architectural feature extensions)
   - 'planner' (fresh greenfield projects or total rebuilds)
   - 'generate_code' (direct vision replication on greenfield projects)
"""

import json
from langgraph.types import Command
from langchain_core.messages import HumanMessage, SystemMessage
from models import fast_model, reasoning_model
from prompts import CHANGE_ANALYZER_PROMPT, SCOPE_CLASSIFIER_PROMPT, SCREENSHOT_INTENT_PROMPT
from services.content_inventory import extract_content_inventory
from services.version_history import get_version, summarize_version_history
from utils.theme_utils import (
    find_theme_residue_files,
    infer_target_theme_mode,
    is_palette_color_overhaul,
    uses_design_tokens,
    wants_theme_toggle,
)
from schemas import (
    ChangeAnalysis,
    ChangeImpact,
    ChangeRequest,
    ChangeStrategyDecision,
    ForgeState,
    PreservationContract,
    ProjectBlueprint,
    ScopeDecision,
    ScreenshotIntentClassification,
)

change_analyzer_model = fast_model.with_structured_output(ChangeAnalysis)
multimodal_change_analyzer = reasoning_model.with_structured_output(ChangeAnalysis)
classifier_model = fast_model.with_structured_output(ScopeDecision)
greenfield_image_classifier = reasoning_model.with_structured_output(ScreenshotIntentClassification)


def router_node(state: ForgeState) -> Command:
    req = state.get("sanitized_request", "") or state.get("user_request", "")
    existing_bp = state.get("blueprint")
    existing_code = state.get("react_code")
    existing_files = state.get("generated_files") or {}
    has_existing = bool(existing_bp or existing_code or existing_files)
    attached_images = state.get("attached_images") or []

    # ── 1. Greenfield Image Request: Classify literal clone vs creative expansion ──
    greenfield_image_intent = None
    greenfield_image_reasoning = None
    if not has_existing and len(attached_images) > 0:
        try:
            intent_prompt = (
                f"This is a BRAND NEW project with no existing code yet.\n"
                f"User Request: {req}\n\n"
                f"Classify whether the user wants:\n"
                f"- 'vision_clone': a faithful 1:1 recreation/clone of the exact screenshot UI as-is, OR\n"
                f"- 'design_reference': to expand, reimagine, animate, restyle, or build a rich interactive product experience inspired by / based on the content in the image."
            )
            content_parts = [{"type": "text", "text": intent_prompt}]
            for img in attached_images:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"}
                })
            classification: ScreenshotIntentClassification = greenfield_image_classifier.invoke([
                SystemMessage(content=SCREENSHOT_INTENT_PROMPT),
                HumanMessage(content=content_parts),
            ])
            greenfield_image_intent = "vision_clone" if classification.intent == "vision_clone" else "design_reference"
            greenfield_image_reasoning = classification.reasoning
        except Exception as e:
            print(f"[router_node] Greenfield image intent classification fallback: {e}")
            # Default to planning-driven design_reference when a substantive prompt accompanies the image
            greenfield_image_intent = "design_reference" if len(req.strip()) > 35 else "vision_clone"
            greenfield_image_reasoning = "Fallback classification based on prompt specificity."

        print(f"[router_node] Greenfield image intent: '{greenfield_image_intent}' ({greenfield_image_reasoning})")

        if greenfield_image_intent == "vision_clone":
            print(f"[router_node] Greenfield Vision-to-Code clone ({len(attached_images)} images). Routing to generate_code.")
            blueprint_data = ProjectBlueprint(
                product_summary=f"Multimodal Vision-to-Code replication of {len(attached_images)} reference UI image(s): {req}",
                target_users=[],
                pages=["Main View"],
                core_features=[req],
                design_direction=["Faithful replication of reference UI screenshot with user customizations"],
                technical_notes=["Multimodal Vision-to-Code generation"],
                unresolved_questions=[],
            ).model_dump()

            return Command(
                goto="generate_code",
                update={
                    "scope": "vision_replicate",
                    "blueprint": blueprint_data,
                    "image_intent": "vision_clone",
                    "image_intent_reasoning": greenfield_image_reasoning,
                    "status": "code_generated",
                },
            )

    # ── 2. Follow-Up Revisions on Existing Projects (Unified Multimodal Semantic Analysis) ──
    if has_existing:
        file_tree = list(existing_files.keys()) if existing_files else ["src/App.tsx"]
        bp_context = json.dumps(existing_bp, indent=2) if existing_bp and isinstance(existing_bp, dict) else "Unknown"
        version_history = state.get("version_history") or []
        history_summary = summarize_version_history(version_history)

        analyzer_prompt = (
            f"Existing Project Blueprint:\n{bp_context}\n\n"
            f"Project File Tree:\n{file_tree}\n\n"
        )
        if history_summary:
            analyzer_prompt += f"Version History (oldest first):\n{history_summary}\n\n"
        analyzer_prompt += f"User Request:\n{req}"
        if attached_images:
            analyzer_prompt += (
                f"\n\nAttached Screenshots: {len(attached_images)} image(s) provided. "
                f"Inspect the attached image(s) in the context of the Existing Project Blueprint and User Request "
                f"to determine image_intent ('bug_report', 'design_reference', or 'vision_clone') and full ChangeAnalysis."
            )

        try:
            if attached_images:
                content_parts = [{"type": "text", "text": analyzer_prompt}]
                for img in attached_images:
                    content_parts.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"
                        },
                    })
                analysis: ChangeAnalysis = multimodal_change_analyzer.invoke([
                    SystemMessage(content=CHANGE_ANALYZER_PROMPT),
                    HumanMessage(content=content_parts),
                ])
            else:
                analysis: ChangeAnalysis = change_analyzer_model.invoke([
                    {"role": "system", "content": CHANGE_ANALYZER_PROMPT},
                    {"role": "user", "content": analyzer_prompt},
                ])
            scope_decision = analysis.scope_decision
            print(
                f"[router_node] Strategy: '{analysis.strategy.strategy.upper()}' (score: {analysis.strategy.impact_score}/10, "
                f"risk: {analysis.strategy.regression_risk}, image_intent: {analysis.image_intent})\n"
                f"              Preserving: {len(analysis.contract.preserve)} items | Allowed modify: {analysis.contract.allowed_to_modify}"
            )
        except Exception as e:
            print(f"[router_node] Change analysis fallback: {e}")
            all_ui = [f for f in existing_files.keys() if f.endswith((".tsx", ".jsx"))] or ["src/App.tsx"]
            if attached_images:
                # Never fall back to a text-only classifier without the attached image
                scope_decision = ScopeDecision(
                    scope="patch",
                    reason="Multimodal fallback: adapting attached reference across UI components",
                    affected_files=all_ui,
                    feature_summary=req,
                    should_create_logo=False,
                )
            else:
                try:
                    scope_decision = classifier_model.invoke([
                        {"role": "system", "content": SCOPE_CLASSIFIER_PROMPT},
                        {"role": "user", "content": analyzer_prompt},
                    ])
                except Exception:
                    scope_decision = ScopeDecision(
                        scope="patch",
                        reason="Defaulted to surgical patch on existing project",
                        affected_files=["src/App.tsx"],
                        feature_summary=req,
                        should_create_logo=False,
                    )

            analysis = ChangeAnalysis(
                request=ChangeRequest(
                    intent=req,
                    intent_domain="theme_styling" if attached_images else "interaction",
                    target_files=scope_decision.affected_files or ["src/App.tsx"],
                    affects_theme=bool(attached_images),
                    affects_branding=bool(scope_decision.should_create_logo),
                ),
                impact=ChangeImpact(affected_files=scope_decision.affected_files or ["src/App.tsx"]),
                strategy=ChangeStrategyDecision(
                    strategy="surgical" if scope_decision.scope == "patch" else "refactor" if scope_decision.scope == "evolve" else "recreate",
                    impact_score=2 if scope_decision.scope == "patch" else 5,
                    regression_risk="low" if scope_decision.scope == "patch" else "medium",
                    rationale=scope_decision.reason or "Fallback strategy selection",
                ),
                contract=PreservationContract(
                    preserve=[f for f in existing_files.keys() if f not in (scope_decision.affected_files or ["src/App.tsx"])],
                    allowed_to_modify=scope_decision.affected_files or ["src/App.tsx"],
                    allowed_to_create=[],
                    forbidden_changes=[],
                    lock_theme=not bool(attached_images),
                    lock_branding=not bool(scope_decision.should_create_logo),
                ),
                scope_decision=scope_decision,
                image_intent="design_reference" if attached_images else None,
                image_intent_reasoning="Fallback multimodal classification on existing project",
            )

        image_intent = analysis.image_intent
        image_intent_reasoning = analysis.image_intent_reasoning
        has_url_ref = any(isinstance(img, dict) and img.get("is_url_reference") for img in attached_images)
        if attached_images and not image_intent:
            image_intent = "design_reference" if (analysis.request.affects_theme or has_url_ref) else "bug_report"
        pre_extracted_ref_lang = state.get("reference_visual_language")
        if image_intent == "design_reference":
            combined_ref = [p for p in (pre_extracted_ref_lang, analysis.reference_visual_language) if p]
            reference_visual_language = "\n\n".join(combined_ref) if combined_ref else None
        else:
            reference_visual_language = None

        # ── Version-aware restore: bring back real code from an earlier version instead of re-inventing it ──
        restore_version = None
        restore_mode = None
        restore_files: dict = {}
        latest_version = version_history[-1]["version"] if version_history else None
        restore_entry = get_version(version_history, analysis.restore_from_version)
        if restore_entry and restore_entry["version"] != latest_version and restore_entry.get("generated_files"):
            restore_version = restore_entry["version"]
            restore_mode = analysis.restore_mode or "content_into_current_design"
            restore_files = dict(restore_entry["generated_files"])
            print(f"[router_node] Restore requested from v{restore_version} (mode: {restore_mode}).")

            if restore_mode == "full_revert":
                return Command(
                    goto="generate_code",
                    update={
                        "scope": "patch",
                        "affected_files": list(restore_files.keys()),
                        "should_create_logo": False,
                        "feature_summary": f"Revert to v{restore_version}",
                        "blueprint": restore_entry.get("blueprint") or existing_bp,
                        "restore_version": restore_version,
                        "restore_mode": restore_mode,
                        "image_intent": None,
                        "image_intent_reasoning": None,
                        "reference_visual_language": None,
                        "content_inventory": None,
                        "verification_contract": None,
                        "preservation_contract": {
                            "preserve": [],
                            "allowed_to_modify": list(restore_files.keys()),
                            "allowed_to_create": [],
                            "forbidden_changes": [],
                            "lock_theme": False,
                            "lock_branding": False,
                        },
                        "status": "code_generated",
                    },
                )

        # Only route an existing project to full vision_replicate clone if the LLM explicitly determined
        # both image_intent == 'vision_clone' AND strategy == 'recreate' (scope == 'scaffold')
        if attached_images and image_intent == "vision_clone" and scope_decision.scope == "scaffold":
            print(f"[router_node] Explicit scratch vision clone requested on existing project. Routing to generate_code.")
            blueprint_data = ProjectBlueprint(
                product_summary=f"Multimodal Vision-to-Code replication of {len(attached_images)} reference UI image(s): {req}",
                target_users=[],
                pages=["Main View"],
                core_features=[req],
                design_direction=["Faithful replication of reference UI screenshot with user customizations"],
                technical_notes=["Multimodal Vision-to-Code generation"],
                unresolved_questions=[],
            ).model_dump()
            return Command(
                goto="generate_code",
                update={
                    "scope": "vision_replicate",
                    "blueprint": blueprint_data,
                    "image_intent": "vision_clone",
                    "image_intent_reasoning": image_intent_reasoning,
                    "status": "code_generated",
                },
            )

        # Ensure that when theme/styling or design_reference is active, all UI component files are eligible for styling updates
        is_theme_req = bool(
            analysis.request.affects_theme
            or analysis.request.intent_domain == "theme_styling"
            or image_intent == "design_reference"
        )
        is_brand_req = bool(
            analysis.request.affects_branding
            or analysis.request.intent_domain == "branding"
            or scope_decision.should_create_logo
        )

        if image_intent == "design_reference":
            all_ui_files = [f for f in existing_files.keys() if f.endswith((".tsx", ".jsx"))] or ["src/App.tsx"]
            if "src/index.css" not in all_ui_files:
                all_ui_files.append("src/index.css")
            scope_decision.scope = "patch"
            scope_decision.affected_files = all_ui_files
            if analysis.contract:
                analysis.contract.allowed_to_modify = all_ui_files
                analysis.contract.preserve = [f for f in existing_files.keys() if f not in all_ui_files]
        elif is_theme_req and scope_decision.scope != "scaffold":
            req_lower = req.lower()
            has_structural_or_feature_ask = bool(
                analysis.request.architectural_change
                or analysis.request.behavioral_change
                or scope_decision.scope == "evolve"
                or analysis.request.intent_domain not in ("theme_styling",)
                or any(
                    kw in req_lower
                    for kw in (
                        "add ", "section", "page", "tab", "gamif", "animat", "motion",
                        "overhaul", "plain", "appealing", "apealing",
                        "interactive", "layout", "cohort", "catalog", "all course",
                    )
                )
            )
            if not has_structural_or_feature_ask:
                target_mode = infer_target_theme_mode(req)
                palette_overhaul = is_palette_color_overhaul(req)
                residue_files = list(
                    find_theme_residue_files(
                        existing_files,
                        target_mode=target_mode,
                        is_palette_overhaul=palette_overhaul,
                    ).keys()
                )
                theme_targets = ["src/index.css"] + residue_files
                if wants_theme_toggle(req):
                    for shell_cand in (
                        "src/components/Layout.tsx",
                        "src/components/Header.tsx",
                        "src/components/TopBar.tsx",
                        "src/components/Navbar.tsx",
                        "src/App.tsx",
                    ):
                        if shell_cand in existing_files and shell_cand not in theme_targets:
                            theme_targets.append(shell_cand)
                            break
                theme_targets = list(dict.fromkeys(theme_targets))
                scope_decision.scope = "patch"
                scope_decision.affected_files = theme_targets
                if analysis.contract:
                    analysis.contract.allowed_to_modify = theme_targets
                    analysis.contract.preserve = [f for f in existing_files.keys() if f not in theme_targets]
            else:
                # Broad visual overhaul or mixed feature + styling update: unlock all UI files + index.css
                all_ui_files = [
                    f for f in existing_files.keys()
                    if f.endswith((".tsx", ".jsx", ".ts"))
                ] or ["src/App.tsx"]
                theme_targets = list(dict.fromkeys(list(scope_decision.affected_files or []) + all_ui_files + ["src/index.css"]))
                if analysis.request.architectural_change or analysis.request.behavioral_change or any(
                    kw in req_lower for kw in ("add ", "section", "page", "gamif", "cohort", "all course", "catalog")
                ):
                    scope_decision.scope = "evolve"
                scope_decision.affected_files = theme_targets
                if analysis.contract:
                    analysis.contract.allowed_to_modify = theme_targets
                    analysis.contract.preserve = [f for f in existing_files.keys() if f not in theme_targets]
                    analysis.contract.lock_routes = False

        # Restoring lost content into the current design: every UI file (current + restore source) is eligible
        if restore_version and restore_mode == "content_into_current_design":
            restore_targets = sorted({
                f for f in list(existing_files.keys()) + list(restore_files.keys())
                if f.endswith((".tsx", ".jsx"))
            }) or ["src/App.tsx"]
            scope_decision.scope = "patch"
            scope_decision.affected_files = restore_targets
            if analysis.contract:
                analysis.contract.allowed_to_modify = restore_targets
                analysis.contract.allowed_to_create = [f for f in restore_files if f not in existing_files]
                analysis.contract.preserve = [f for f in existing_files.keys() if f not in restore_targets]

        # Ensure parent-child layout sync when Sidebar is targeted
        affects_sidebar = any(
            "sidebar" in str(c).lower()
            for c in (analysis.request.target_components + analysis.request.target_files + (scope_decision.affected_files or []))
        )
        if affects_sidebar and analysis.request.intent_domain in ("interaction", "layout"):
            for cand in ["src/App.tsx", "src/components/Sidebar.tsx"]:
                if cand in existing_files and cand not in scope_decision.affected_files:
                    scope_decision.affected_files.append(cand)
                if analysis.contract and cand in existing_files:
                    if cand not in analysis.contract.allowed_to_modify:
                        analysis.contract.allowed_to_modify.append(cand)
                    if cand in analysis.contract.preserve:
                        analysis.contract.preserve.remove(cand)

        if analysis.contract:
            analysis.contract.lock_theme = not is_theme_req
            analysis.contract.lock_branding = not is_brand_req

        verification_contract_data = (
            analysis.verification_contract.model_dump()
            if getattr(analysis, "verification_contract", None)
            else {
                "feature": scope_decision.feature_summary or req,
                "interactions": [],
                "assertions": [
                    {"description": "No runtime exceptions or render errors", "expected": "zero errors"}
                ],
                "visual_checks": [f"Verify {req} visually"],
                "viewports": ["1280x800", "375x812"],
            }
        )

        # Content inventory: a model-derived must-keep checklist for broad rewrites
        # (reference redesigns, theme overhauls, restores). Used by codegen, refiner and critic.
        content_inventory = None
        if restore_version and restore_mode == "content_into_current_design":
            content_inventory = extract_content_inventory(restore_files, existing_bp)
        elif (image_intent == "design_reference" or is_theme_req) and scope_decision.scope != "scaffold":
            content_inventory = extract_content_inventory(existing_files, existing_bp)

        update_payload = {
            "scope": scope_decision.scope,
            "affected_files": scope_decision.affected_files or ["src/App.tsx"],
            "should_create_logo": scope_decision.should_create_logo,
            "feature_summary": scope_decision.feature_summary or req,
            "change_request": analysis.request.model_dump(),
            "change_impact": analysis.impact.model_dump(),
            "change_strategy": analysis.strategy.model_dump(),
            "preservation_contract": analysis.contract.model_dump(),
            "verification_contract": verification_contract_data,
            "image_intent": image_intent,
            "image_intent_reasoning": image_intent_reasoning,
            "reference_visual_language": reference_visual_language,
            "content_inventory": content_inventory,
            "restore_version": restore_version,
            "restore_mode": restore_mode,
            "status": "planning",
        }

        if scope_decision.scope == "patch":
            return Command(goto="patch", update=update_payload)
        elif scope_decision.scope == "evolve":
            return Command(goto="evolve", update=update_payload)
        # If 'scaffold', falls through to full greenfield planner

    # ── 3. Greenfield Direct Build Mode (reads raw user prompt directly — zero telephone game) ──
    if state.get("mode") == "build":
        print(f"[router_node] Greenfield direct build mode for '{req[:60]}'. Routing to generate_logo.")
        return Command(
            goto="generate_logo",
            update={
                "scope": "scaffold",
                "blueprint": {},
                "should_create_logo": True,
                "image_intent": greenfield_image_intent,
                "image_intent_reasoning": greenfield_image_reasoning,
                "status": "working",
            },
        )

    # ── 4. Greenfield Planning: Only invoke multi-worker RAG swarm when non-image docs (PDF/TXT PRDs) exist.
    # Otherwise route directly to `synthesize` (1 coherent brief on the primary model — no lossy telephone game).
    attached_files = state.get("attached_files") or []
    image_exts = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp")
    has_doc_files = any(not str(f).lower().endswith(image_exts) for f in attached_files)
    if has_doc_files:
        print("[router_node] Project documents attached. Routing to planner for document research.")
        return Command(
            goto="planner",
            update={
                "scope": "scaffold",
                "image_intent": greenfield_image_intent,
                "image_intent_reasoning": greenfield_image_reasoning,
                "status": "planning",
            },
        )

    print("[router_node] Routing directly to synthesize (single-hop coherent blueprint).")
    return Command(
        goto="synthesize",
        update={
            "scope": "scaffold",
            "should_create_logo": True,
            "image_intent": greenfield_image_intent,
            "image_intent_reasoning": greenfield_image_reasoning,
            "status": "synthesizing",
        },
    )
