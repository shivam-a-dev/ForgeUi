# nodes/logo.py
"""
Brand Logo & Visual Asset Generation Node for ForgeUI.

Autonomous node that runs concurrently before codegen:
1. Generates a bespoke geometric SVG brand logo mark via `services.logo_service`.
2. Plans and generates domain-specific AI editorial/product visuals + 4 studio portrait
   avatars in parallel via `services.image_service`, hosting everything on Supabase Storage.
Both tasks execute concurrently (`ThreadPoolExecutor`) so total wall-clock overhead stays ~6s.
"""

import asyncio
import concurrent.futures
import contextvars

from schemas import ForgeState
from services.image_service import generate_visual_assets
from services.logo_service import _parametric_emblem_svg, generate_logo_image


def _run_logo_task(call_args: dict) -> dict | str:
    if asyncio.iscoroutinefunction(generate_logo_image):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    return executor.submit(asyncio.run, generate_logo_image(**call_args)).result()
            return loop.run_until_complete(generate_logo_image(**call_args))
        except RuntimeError:
            return asyncio.run(generate_logo_image(**call_args))
    return generate_logo_image(**call_args)


def generate_logo_node(state: ForgeState) -> dict:
    """
    Generates a bespoke geometric SVG brand mark (when `should_create_logo` is True)
    AND concurrently generates a verified Supabase-hosted `IMAGE_ASSET_MANIFEST` on
    greenfield / full-rebuild runs (preserving established assets on surgical follow-ups).
    """
    blueprint = dict(state.get("blueprint") or {})
    project_id = state.get("project_id") or "default-project"
    existing_logo_url = blueprint.get("logo_url") or state.get("logo_url")
    existing_assets = list(state.get("generated_assets") or [])
    should_create_logo = state.get("should_create_logo")
    user_request = state.get("sanitized_request") or state.get("user_request", "")
    scope = state.get("scope", "scaffold")
    existing_files = state.get("generated_files") or {}
    is_greenfield = (not existing_files) or (scope == "scaffold")

    # Greenfield default: if there is no established logo yet, generate one
    if should_create_logo is None or (not existing_logo_url and not existing_files):
        should_create_logo = True

    # Generate visual assets on greenfield/recreate, or if no verified assets exist yet
    should_generate_assets = is_greenfield or not existing_assets

    if not should_create_logo and not should_generate_assets:
        if existing_logo_url:
            print(f"[generate_logo_node] Preserving established logo & {len(existing_assets)} visual asset(s).")
            blueprint["logo_url"] = existing_logo_url
        return {
            "blueprint": blueprint,
            "logo_url": existing_logo_url,
            "generated_assets": existing_assets,
            "status": "working",
        }

    app_name = blueprint.get("app_name") or ""
    palette_theme = blueprint.get("palette_theme") or ""
    logo_concept = (blueprint.get("logo_concept") or "").strip()
    product_summary = blueprint.get("product_summary") or user_request
    meta = state.get("design_fork_metadata") or {}
    # Only pass an explicit special logo instruction if the user/fork actually requested one
    image_prompt = (meta.get("image_prompt") or "").strip() or None
    image_seed = meta.get("image_seed")
    chosen_logo_url = (meta.get("chosen_logo_url") or "").strip() or None
    reference_visual_language = state.get("reference_visual_language")

    call_args = dict(
        project_id=project_id,
        app_name=app_name,
        palette_theme=palette_theme,
        logo_concept=logo_concept,
        domain=product_summary,
        user_request=user_request,
        custom_prompt=image_prompt,
        selected_archetype=state.get("selected_design_archetype"),
        selected_primary=state.get("selected_design_primary"),
        selected_secondary=state.get("selected_design_secondary"),
        selected_accent=state.get("selected_design_accent"),
        image_seed=image_seed,
        chosen_logo_url=chosen_logo_url,
    )

    try:
        from services.run_manager import run_manager
        run_manager.broadcast_node_progress(
            project_id,
            "generate_logo",
            "Crafting bespoke brand mark & generating verified visual assets...",
        )
    except Exception:
        pass

    logo_result = None
    logo_error = None
    generated_assets = list(existing_assets)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        logo_future = (
            pool.submit(contextvars.copy_context().run, _run_logo_task, call_args)
            if should_create_logo
            else None
        )
        assets_future = (
            pool.submit(
                contextvars.copy_context().run,
                generate_visual_assets,
                project_id,
                user_request,
                blueprint,
                reference_visual_language,
            )
            if should_generate_assets
            else None
        )

        if logo_future is not None:
            try:
                logo_result = logo_future.result()
            except Exception as exc:
                logo_error = exc

        if assets_future is not None:
            try:
                new_assets = assets_future.result()
                if new_assets:
                    generated_assets = new_assets
            except Exception as exc:
                print(f"[generate_logo_node] Visual asset generation warning (continuing gracefully): {exc}")

    # Process logo result (or graceful parametric geometric SVG fallback)
    logo_url = existing_logo_url
    if should_create_logo:
        if logo_error is not None or logo_result is None:
            print(f"[generate_logo_node] Logo generation error: {logo_error}. Using parametric geometric SVG fallback.")
            import urllib.parse
            fallback_name = app_name or "Brand"
            fallback_svg = _parametric_emblem_svg(fallback_name, "orbital_infinity", "#6366F1", "#3B82F6", "#10B981")
            logo_url = f"data:image/svg+xml;utf8,{urllib.parse.quote(fallback_svg)}"
        elif isinstance(logo_result, dict):
            logo_url = logo_result.get("logo_url")
            brand_name = logo_result.get("app_name")
            visual_metaphor = logo_result.get("visual_metaphor")
            if brand_name and (not blueprint.get("app_name") or blueprint.get("app_name") in ("Product", "ForgeUI", "Unknown", "App")):
                blueprint["app_name"] = brand_name
            if visual_metaphor and (not blueprint.get("logo_concept") or should_create_logo):
                blueprint["logo_concept"] = visual_metaphor
            if logo_result.get("image_prompt"):
                blueprint["logo_prompt"] = logo_result.get("image_prompt")
        else:
            logo_url = str(logo_result)

    if logo_url:
        blueprint["logo_url"] = logo_url

    print(
        f"[generate_logo_node] Assets ready: logo={str(logo_url)[:52]}... | "
        f"visual_assets={len(generated_assets)} (app_name: {blueprint.get('app_name')})"
    )
    return {
        "blueprint": blueprint,
        "logo_url": logo_url,
        "previous_logo_url": existing_logo_url,
        "generated_assets": generated_assets,
        "status": "working",
    }
