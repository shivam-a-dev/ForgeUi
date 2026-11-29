# nodes/logo.py
"""
Logo Generation Node for ForgeUI.

Autonomous node that generates a bespoke, domain-relevant brand logo image asset
when requested by the LLM (Stitch/Lovable benchmark), uploads to Supabase storage,
and attaches the resulting CDN URL to the ProjectBlueprint before code generation begins.
"""

import asyncio
from schemas import ForgeState
from services.logo_service import generate_logo_image


def generate_logo_node(state: ForgeState) -> dict:
    """
    Executes logo generation when the LLM planner or scope classifier decides
    a custom brand logo should be created (should_create_logo = True).
    Otherwise preserves established brand assets.
    """
    blueprint = dict(state.get("blueprint") or {})
    project_id = state.get("project_id") or "default-project"
    existing_logo_url = blueprint.get("logo_url") or state.get("logo_url")
    should_create_logo = state.get("should_create_logo")
    user_request = state.get("user_request", "") or state.get("sanitized_request", "")

    # Greenfield default: if there is no established logo yet, generate one
    if should_create_logo is None or (not existing_logo_url and not state.get("generated_files")):
        should_create_logo = True

    # 1. If the LLM decided NOT to create or change the logo, preserve existing logo or skip
    if not should_create_logo:
        if existing_logo_url:
            print(f"[generate_logo_node] Preserving established logo: {existing_logo_url[:60]}...")
            blueprint["logo_url"] = existing_logo_url
        return {
            "blueprint": blueprint,
            "logo_url": existing_logo_url,
            "status": "working",
        }

    # 2. LLM decided to create a bespoke brand logo image
    app_name = blueprint.get("app_name") or ""
    palette_theme = blueprint.get("palette_theme") or ""
    logo_concept = blueprint.get("logo_concept") or ""
    product_summary = blueprint.get("product_summary") or user_request
    meta = state.get("design_fork_metadata") or {}
    image_prompt = (meta.get("image_prompt") or "").strip() or logo_concept or product_summary or user_request
    image_seed = meta.get("image_seed")
    chosen_logo_url = (meta.get("chosen_logo_url") or "").strip() or None

    print(f"[generate_logo_node] Generating logo image for '{(app_name or product_summary)[:60]}'...")
    try:
        call_args = dict(
            project_id=project_id,
            app_name=app_name,
            palette_theme=palette_theme,
            logo_concept=logo_concept,
            domain=product_summary,
            user_request=user_request,
            custom_prompt=image_prompt,
            image_seed=image_seed,
            chosen_logo_url=chosen_logo_url,
        )

        if asyncio.iscoroutinefunction(generate_logo_image):
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        result = executor.submit(
                            asyncio.run,
                            generate_logo_image(**call_args)
                        ).result()
                else:
                    result = loop.run_until_complete(
                        generate_logo_image(**call_args)
                    )
            except RuntimeError:
                result = asyncio.run(
                    generate_logo_image(**call_args)
                )
        else:
            result = generate_logo_image(**call_args)

        if isinstance(result, dict):
            logo_url = result.get("logo_url")
            brand_name = result.get("app_name")
            visual_metaphor = result.get("visual_metaphor")
            if brand_name and (not blueprint.get("app_name") or blueprint.get("app_name") in ("Product", "ForgeUI", "Unknown", "App")):
                blueprint["app_name"] = brand_name
            if visual_metaphor and (not blueprint.get("logo_concept") or should_create_logo):
                blueprint["logo_concept"] = visual_metaphor
        else:
            logo_url = str(result)

        blueprint["logo_url"] = logo_url
        if isinstance(result, dict) and result.get("image_prompt"):
            blueprint["logo_prompt"] = result.get("image_prompt")
        print(f"[generate_logo_node] Logo image ready: {str(logo_url)[:60]}... (app_name: {blueprint.get('app_name')})")
        return {
            "blueprint": blueprint,
            "logo_url": logo_url,
            "previous_logo_url": existing_logo_url,
            "status": "working",
        }

    except Exception as e:
        print(f"[generate_logo_node] Logo image generation failed: {e}. Falling back to inline initials SVG.")
        import urllib.parse
        from services.logo_service import _initials_logo_svg
        fallback_name = app_name or "Brand"
        fallback_svg = _initials_logo_svg(fallback_name, "#6366F1", "#3B82F6")
        fallback_url = f"data:image/svg+xml;utf8,{urllib.parse.quote(fallback_svg)}"
        blueprint["logo_url"] = fallback_url
        return {
            "blueprint": blueprint,
            "logo_url": fallback_url,
            "previous_logo_url": existing_logo_url,
            "status": "working",
        }
