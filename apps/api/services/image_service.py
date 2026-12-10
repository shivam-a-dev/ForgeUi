# services/image_service.py
"""
Parallel AI Visual Asset Engine for ForgeUI.

Plans 3-4 domain-specific visual slots (hero editorial visual, feature/product/case-study
covers, and a 2x2 studio portrait sheet sliced into 4 crisp individual avatars), generates
them in parallel via OpenRouter Image (primary) -> NVIDIA NIM FLUX.1-schnell (fallback),
compresses with Pillow, uploads to Supabase Storage with 1-year signed URLs, and returns
a verified `IMAGE_ASSET_MANIFEST` so generated UIs have real art-directed photography and
zero broken or hallucinated image URLs.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Literal

from PIL import Image
from pydantic import BaseModel, Field
from supabase import create_client

from config import get_settings

settings = get_settings()

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
NVIDIA_FLUX_SCHNELL_URL = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"

# Valid NVIDIA FLUX.1-schnell dimensions (verified against live API 422 schema)
_FLUX_DIMS: dict[str, tuple[int, int]] = {
    "16:9": (1280, 768),
    "4:3": (1024, 768),
    "3:4": (768, 1024),
    "1:1": (1024, 1024),
}


class VisualAssetSlot(BaseModel):
    slot_id: str = Field(
        description="Short snake_case identifier matching the exact card/section, e.g. 'feature_sourcing', 'feature_screening', 'case_study_healthcare', 'hero_workspace'."
    )
    role: Literal["hero", "feature", "product", "card", "editorial"] = Field(
        description="Intended UI placement role."
    )
    aspect_ratio: Literal["16:9", "4:3", "1:1", "3:4"] = Field(
        default="4:3",
        description="Aspect ratio matching the target container (use '4:3' for feature/case-study/course cards, '16:9' for wide hero/editorial banners)."
    )
    usage_hint: str = Field(
        description="Exact card or section title where ONLY this single image should be placed (e.g. 'Sourcing feature card', 'Interviews workflow card', 'Healthcare case study')."
    )
    prompt: str = Field(
        description=(
            "Concrete, domain-authentic editorial or product photography prompt depicting a specific real-world scene/subject "
            "that visually communicates this exact card's meaning (people, real environment, tactile objects, natural lighting, framing, color mood matching the theme). "
            "Must NOT depict abstract 3D geometric blobs or readable UI text/watermarks."
        )
    )


class VisualAssetPlan(BaseModel):
    visual_slots: list[VisualAssetSlot] = Field(
        default_factory=list,
        description=(
            "4 to 6 DISTINCT, domain-authentic visual slots mapped 1-to-1 to concrete cards/sections in the blueprint "
            "(e.g., 4 unique feature/workflow cards + 1-2 case-study/product/hero visuals). Every slot must depict a completely different real-world scene."
        )
    )
    include_avatars: bool = Field(
        default=True,
        description="True when the UI features people (candidates, team members, testimonials, instructors, profiles, reviewers, or authors)."
    )
    avatar_style_prompt: str = Field(
        default="",
        description="Short lighting/mood cue for the 4 studio headshots matching the app palette (e.g. 'warm editorial studio lighting on soft charcoal backdrop')."
    )


def _get_supabase_client():
    return create_client(
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value(),
    )


def _slugify(value: str, fallback: str = "asset") -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", (value or "").strip().lower()).strip("_")
    return cleaned[:32] or fallback


def _is_enabled() -> bool:
    flag = (os.getenv("FORGE_ENABLE_AI_IMAGES", "true") or "true").strip().lower()
    return flag not in ("0", "false", "no", "off")


def _fallback_plan(user_request: str, blueprint: dict) -> VisualAssetPlan:
    """Fast deterministic domain-aware fallback plan with 5 distinct concrete photography scenes."""
    app_name = blueprint.get("app_name") or "Modern Product"
    summary = blueprint.get("product_summary") or user_request or "modern web application"
    palette = blueprint.get("palette_theme") or "modern refined lighting"
    is_dark = any(k in f"{palette} {user_request}".lower() for k in ("dark", "obsidian", "midnight", "charcoal", "black", "noir", "#0", "#1"))
    mood = "moody dark architectural lighting, deep charcoal shadows with warm editorial rim light" if is_dark else "bright airy architectural daylight, clean neutral studio tones"
    no_slop = "authentic real-world 35mm editorial photography, natural candid framing, sharp focus, no text, no words, no letters, no UI screens, no watermarks, not abstract 3D shapes."

    return VisualAssetPlan(
        visual_slots=[
            VisualAssetSlot(
                slot_id="hero_environment",
                role="hero",
                aspect_ratio="16:9",
                usage_hint=f"Primary hero editorial showcase for {app_name}",
                prompt=f"Wide architectural studio environment representing {summary[:140]}, {mood}, {no_slop}",
            ),
            VisualAssetSlot(
                slot_id="feature_card_1",
                role="feature",
                aspect_ratio="4:3",
                usage_hint="Feature card 1 (discovery / workflow intake)",
                prompt=f"Candid editorial photograph of a specialist working focused at a sleek modern desk related to {summary[:120]}, shallow depth of field, {mood}, {no_slop}",
            ),
            VisualAssetSlot(
                slot_id="feature_card_2",
                role="feature",
                aspect_ratio="4:3",
                usage_hint="Feature card 2 (review / analysis / curation)",
                prompt=f"Overhead tactile still-life photograph of curated workspace tools, notebook, and modern hardware symbolizing {summary[:120]}, {mood}, {no_slop}",
            ),
            VisualAssetSlot(
                slot_id="feature_card_3",
                role="feature",
                aspect_ratio="4:3",
                usage_hint="Feature card 3 (team collaboration / conversation)",
                prompt=f"Two colleagues in an authentic engaged conversation inside a contemporary glass meeting room connected to {summary[:120]}, {mood}, {no_slop}",
            ),
            VisualAssetSlot(
                slot_id="case_study_1",
                role="card",
                aspect_ratio="4:3",
                usage_hint="Customer story or secondary showcase card",
                prompt=f"Authentic documentary portrait of a modern team celebrating a milestone in a sunlit design office related to {summary[:120]}, {mood}, {no_slop}",
            ),
        ],
        include_avatars=True,
        avatar_style_prompt=mood,
    )


def plan_visual_assets(
    user_request: str,
    blueprint: dict | None = None,
    reference_visual_language: str | None = None,
) -> VisualAssetPlan:
    """Plans 4-6 distinct, concrete, domain-authentic photography visuals mapped 1-to-1 to blueprint cards plus optional 4 studio portrait avatars."""
    bp = blueprint or {}
    if not _is_enabled():
        return VisualAssetPlan(visual_slots=[], include_avatars=False)

    app_name = bp.get("app_name") or ""
    summary = bp.get("product_summary") or user_request or ""
    palette = bp.get("palette_theme") or ""
    layout_strategy = bp.get("layout_strategy") or ""
    core_features = bp.get("core_features") or []
    sections = bp.get("sections_spec") or bp.get("pages") or []
    mvp_pages = bp.get("mvp_pages") or []
    sections_preview = json.dumps(sections)[:1600] if sections else ""
    features_preview = json.dumps(core_features)[:800] if core_features else ""
    pages_preview = json.dumps(
        [{"path": p.get("path"), "name": p.get("component_name"), "sections": p.get("required_sections")} for p in mvp_pages if isinstance(p, dict)]
    )[:800] if mvp_pages else ""
    ref_preview = (reference_visual_language or "")[:600]

    wants_3d_explicit = any(
        k in f"{user_request} {layout_strategy}".lower()
        for k in ("3d render", "3d sculpture", "isometric 3d", "clay render", "abstract 3d", "spline", "three.js")
    )
    style_rule = (
        "2. CONCRETE DOMAIN PHOTOGRAPHY (CRITICAL — ZERO GENERIC ABSTRACT SLOP):\n"
        "   - Every visual MUST depict a real, recognizable, domain-authentic scene that immediately makes sense beside its card title:\n"
        "     * For SaaS/B2B/ATS/HR/CRM/Productivity: authentic candid photography of real people working, interviewing, reviewing portfolios, collaborating in modern architectural offices, tactile desk details, team onboarding — NEVER generic matte-black 3D cubes, spheres, cylinders, or abstract geometric blobs!\n"
        "     * For E-commerce/Food/Fashion/Hardware: crisp studio product photography of the actual physical product (e.g., espresso pour, tailored coat, aluminum headphones, bicycle detail) — each slot showing a DIFFERENT product or angle.\n"
        "     * For Education/LMS/Health/Travel/Real Estate: real domain environments (lecture studio, clinical research lab, sunlit coastal hotel, modern kitchen interior, etc.).\n"
        "   - NEVER ask the image model to render UI screenshots, charts with numbers, dashboards, whiteboards, or close-ups of printed forms/worksheets/rubrics with readable headings (AI image models garble and misspell printed words). Prefer candid human interactions, architectural environments, and tactile objects with zero typography.\n"
        if not wants_3d_explicit
        else "2. BESPOKE VISUAL DIRECTION: Match the user's requested 3D/sculptural aesthetic while keeping every slot visually distinct and clearly grounded in its card's subject. NEVER render garbled UI screenshots or readable text.\n"
    )

    try:
        from models import reasoning_model

        planner = reasoning_model.with_structured_output(VisualAssetPlan)
        prompt = (
            "You are the Lead Art Director for a world-class product design studio (Stripe / Linear / Airbnb / Apple editorial standard).\n"
            "Plan a cohesive set of 4 to 6 UNIQUE, domain-authentic generated images mapped 1-to-1 to the specific cards, features, and sections of this application "
            "so NO two cards ever share the same image and every image immediately makes sense for its label.\n\n"
            f"USER REQUEST: {user_request[:600]}\n"
            f"APP NAME: {app_name}\n"
            f"PRODUCT SUMMARY: {summary[:450]}\n"
            f"PALETTE / THEME: {palette[:300]}\n"
            f"LAYOUT STRATEGY: {layout_strategy[:400]}\n"
            f"CORE FEATURES: {features_preview}\n"
            f"SECTIONS SPEC: {sections_preview}\n"
            f"MVP PAGES: {pages_preview}\n"
            f"REFERENCE VISUAL LANGUAGE: {ref_preview}\n\n"
            "STRICT ART DIRECTION RULES:\n"
            "1. PLAN 5 OR 6 DISTINCT `visual_slots` MAPPED 1-TO-1 TO ACTUAL CARDS/SECTIONS:\n"
            "   - Inspect `CORE FEATURES` and `SECTIONS SPEC` carefully! If the app has a 4-card feature row (e.g., Sourcing, Screening, Interviews, Offers) or a 3-card case-study/product/course grid, create a DEDICATED, UNIQUE slot for EACH individual card with a clear `slot_id` and `usage_hint` (e.g. `feature_sourcing`, `feature_screening`, `feature_interviews`, `feature_offers`, `case_study_1`, `case_study_2`).\n"
            "   - Only allocate a `role='hero'` slot if the hero genuinely uses photography/editorial artwork (if the hero features an interactive app mockup/dashboard instead, spend ALL 5-6 slots on the feature cards, workflow stages, case studies, and showcase panels so ZERO generated images go unused!).\n"
            "   - Every slot MUST depict a COMPLETELY DIFFERENT subject, camera angle, and environment — NEVER repeat the same objects or composition across slots.\n"
            f"{style_rule}"
            "3. MATCH THE ACTIVE THEME LIGHTING: For dark themes, use moody architectural studio lighting, warm tungsten/amber/cobalt practical accents, and deep rich shadows so photos blend naturally into dark cards (never glaring bright white studio cutouts on dark cards). For light themes, use clean natural daylight and airy editorial tones.\n"
            "4. End every slot prompt with: 'editorial 35mm photography, natural lighting, crisp depth of field, zero text, zero words, zero UI screenshots, zero watermarks' (or matching art-directed style if 3D was requested).\n"
            "5. Set `include_avatars=True` if the app shows people (candidates, team, testimonials, students, authors, customers, recruiters) and provide a matching `avatar_style_prompt`."
        )
        plan = planner.invoke([{"role": "user", "content": prompt}])
        if isinstance(plan, VisualAssetPlan) and plan.visual_slots:
            # Deduplicate slot_ids and allow up to 6 distinct high-impact visual slots
            deduped: list[VisualAssetSlot] = []
            seen_ids: set[str] = set()
            for slot in plan.visual_slots[:6]:
                sid = _slugify(slot.slot_id, f"visual_{len(deduped) + 1}")
                if sid in seen_ids:
                    sid = f"{sid}_{len(deduped) + 1}"
                seen_ids.add(sid)
                slot.slot_id = sid
                deduped.append(slot)
            plan.visual_slots = deduped
            return plan
    except Exception as err:
        print(f"[ImageService] LLM asset planner fallback ({err}).")

    return _fallback_plan(user_request, bp)


def _decode_data_url_or_b64(value: str) -> bytes | None:
    if not value:
        return None
    if value.startswith("data:image/") and "," in value:
        _, b64_part = value.split(",", 1)
        return base64.b64decode(b64_part)
    if value.startswith(("http://", "https://")):
        req = urllib.request.Request(value, headers={"User-Agent": "ForgeUI/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    return base64.b64decode(value)


def _call_google_gemini_image(prompt: str, aspect_ratio: str, model_id: str, timeout: int = 30) -> bytes:
    """Calls Google AI Studio native Gemini image generation (Nano Banana 2 / Nano Banana)."""
    api_key = settings.gemini_api_key.get_secret_value()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}"
    gen_cfg: dict = {"responseModalities": ["IMAGE"]}
    if aspect_ratio in ("16:9", "4:3", "1:1", "3:4"):
        gen_cfg["imageConfig"] = {"aspectRatio": aspect_ratio}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    for cand in (data.get("candidates") or []):
        parts = ((cand.get("content") or {}).get("parts")) or []
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            b64 = inline.get("data") or ""
            if b64:
                return base64.b64decode(b64)

    raise RuntimeError(f"Google AI Studio {model_id} returned no image payload")


def _call_openrouter_image(prompt: str, aspect_ratio: str, model_id: str, timeout: int = 28) -> bytes:
    api_key = settings.openrouter_api_key.get_secret_value()
    payload: dict = {
        "model": model_id,
        "modalities": ["image", "text"],
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": prompt}],
    }
    if aspect_ratio in ("16:9", "4:3", "1:1", "3:4"):
        payload["image_config"] = {"aspect_ratio": aspect_ratio}

    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://forgeui.app",
            "X-Title": "ForgeUI Visual Asset Engine",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    msg = ((data.get("choices") or [{}])[0]).get("message") or {}
    images = msg.get("images") or []
    if images:
        first = images[0]
        if isinstance(first, dict):
            url_val = (first.get("image_url") or {}).get("url") or first.get("url") or ""
            raw = _decode_data_url_or_b64(url_val)
            if raw:
                return raw
        elif isinstance(first, str):
            raw = _decode_data_url_or_b64(first)
            if raw:
                return raw

    # Some providers embed base64 image parts inside message.content list
    content = msg.get("content")
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and part.get("type") in ("image_url", "output_image"):
                url_val = (part.get("image_url") or {}).get("url") or part.get("url") or ""
                raw = _decode_data_url_or_b64(url_val)
                if raw:
                    return raw

    raise RuntimeError(f"OpenRouter {model_id} returned no image payload")


def _call_nvidia_flux(prompt: str, aspect_ratio: str, timeout: int = 18) -> bytes:
    api_key = settings.nv_api_key.get_secret_value()
    width, height = _FLUX_DIMS.get(aspect_ratio, (1024, 768))
    payload = {
        "prompt": prompt,
        "width": width,
        "height": height,
        "steps": 4,
    }
    req = urllib.request.Request(
        NVIDIA_FLUX_SCHNELL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    b64 = ((data.get("artifacts") or [{}])[0]).get("base64") or data.get("image") or ""
    if not b64:
        raise RuntimeError("NVIDIA FLUX.1-schnell returned empty image payload")
    return base64.b64decode(b64)


def _is_valid_visual_image(raw_bytes: bytes) -> bool:
    """Fast Pillow sanity check: verifies image decodes cleanly, has real dimensions, and is not a blank/solid box."""
    try:
        from PIL import ImageStat
        with Image.open(io.BytesIO(raw_bytes)) as img:
            rgb = img.convert("RGB")
            w, h = rgb.size
            if w < 128 or h < 128:
                return False
            # Downsample quickly to check color variance (catches blank/solid black/white outputs)
            thumb = rgb.resize((64, 64), Image.Resampling.BILINEAR)
            stddev = ImageStat.Stat(thumb).stddev
            if max(stddev) < 8.0:
                return False
            return True
    except Exception:
        return False


def _generate_image_bytes(prompt: str, aspect_ratio: str = "16:9") -> tuple[bytes, str]:
    """
    Generates image bytes using direct Paid Google AI Studio first (zero OpenRouter dependency):
    1. Google AI Studio `gemini-3.1-flash-image` (Nano Banana 2 — native aspectRatio)
    2. Google AI Studio `gemini-2.5-flash-image` (Nano Banana fallback)
    3. NVIDIA NIM `black-forest-labs/flux.1-schnell` (secondary provider fallback)
    """
    errors: list[str] = []
    providers = [
        ("google/gemini-3.1-flash-image", lambda: _call_google_gemini_image(prompt, aspect_ratio, "gemini-3.1-flash-image", timeout=30)),
        ("google/gemini-2.5-flash-image", lambda: _call_google_gemini_image(prompt, aspect_ratio, "gemini-2.5-flash-image", timeout=30)),
        ("nvidia/flux.1-schnell", lambda: _call_nvidia_flux(prompt, aspect_ratio, timeout=18)),
    ]
    for label, fn in providers:
        for attempt in range(2):
            try:
                raw = fn()
                if raw and len(raw) > 2048 and _is_valid_visual_image(raw):
                    return raw, label
                errors.append(f"{label}: blank or low-variance image output")
                break
            except Exception as err:
                err_str = str(err)
                # Transient concurrent-reservation 402 or rate-limit 429: brief backoff and 1 retry
                if attempt == 0 and any(code in err_str for code in ("402", "429", "503")):
                    time.sleep(1.5)
                    continue
                errors.append(f"{label}: {err_str}")
                break
    raise RuntimeError("All image providers failed: " + " | ".join(errors))


def _compress_to_jpeg(raw_bytes: bytes, max_dim: int = 1280, quality: int = 85) -> bytes:
    """Normalizes and compresses generated image bytes into a crisp web-ready JPEG."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        if max(w, h) > max_dim:
            scale = max_dim / float(max(w, h))
            rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=quality, optimize=True, progressive=True)
        return out.getvalue()


def _slice_2x2_avatar_sheet(raw_bytes: bytes, size: int = 384, quality: int = 86) -> list[bytes]:
    """Slices a 2x2 studio portrait grid into 4 clean square headshots with slight seam inset."""
    results: list[bytes] = []
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        half_w, half_h = w // 2, h // 2
        pad_x = max(4, int(half_w * 0.04))
        pad_y = max(4, int(half_h * 0.04))
        quadrants = [
            (pad_x, pad_y, half_w - pad_x, half_h - pad_y),
            (half_w + pad_x, pad_y, w - pad_x, half_h - pad_y),
            (pad_x, half_h + pad_y, half_w - pad_x, h - pad_y),
            (half_w + pad_x, half_h + pad_y, w - pad_x, h - pad_y),
        ]
        for box in quadrants:
            crop = rgb.crop(box)
            cw, ch = crop.size
            side = min(cw, ch)
            left = (cw - side) // 2
            top = (ch - side) // 2
            square = crop.crop((left, top, left + side, top + side)).resize(
                (size, size), Image.Resampling.LANCZOS
            )
            out = io.BytesIO()
            square.save(out, format="JPEG", quality=quality, optimize=True)
            results.append(out.getvalue())
    return results


def _upload_asset_jpeg(project_id: str, slot_id: str, jpeg_bytes: bytes) -> str:
    """Uploads an optimized JPEG asset to Supabase Storage and returns a 1-year signed URL."""
    supabase = _get_supabase_client()
    ts = int(time.time() * 1000)
    safe_slot = _slugify(slot_id, "visual")
    cloud_path = f"projects/{project_id}/assets/{safe_slot}-{ts}.jpg"
    supabase.storage.from_(settings.supabase_bucket).upload(
        cloud_path,
        jpeg_bytes,
        {"content-type": "image/jpeg", "upsert": "true", "cache-control": "31536000"},
    )
    signed_res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(
        cloud_path,
        expires_in=86400 * 365,
    )
    url = signed_res.get("signedURL") or signed_res.get("signed_url")
    if not url:
        raise RuntimeError(f"Supabase create_signed_url returned empty URL for {cloud_path}")
    return url


def _run_visual_slot(project_id: str, slot: VisualAssetSlot) -> dict:
    t0 = time.time()
    raw, provider = _generate_image_bytes(slot.prompt, aspect_ratio=slot.aspect_ratio)
    jpeg = _compress_to_jpeg(raw, max_dim=1280 if slot.role == "hero" else 1024, quality=85)
    url = _upload_asset_jpeg(project_id, slot.slot_id, jpeg)
    elapsed = time.time() - t0
    print(f"[ImageService] Generated '{slot.slot_id}' ({slot.aspect_ratio}, {len(jpeg)//1024}KB) via {provider} in {elapsed:.1f}s.")
    return {
        "slot_id": _slugify(slot.slot_id),
        "role": slot.role,
        "aspect_ratio": slot.aspect_ratio,
        "usage_hint": slot.usage_hint,
        "url": url,
        "provider": provider,
    }


def _run_avatar_sheet(project_id: str, avatar_style_prompt: str) -> list[dict]:
    t0 = time.time()
    style_cue = avatar_style_prompt.strip() or "clean neutral studio lighting, soft charcoal backdrop"
    prompt = (
        f"A crisp 2x2 photo contact sheet grid of 4 distinct, realistic, modern professional headshots "
        f"(diverse ages, ethnicities, and genders; friendly confident expressions; shoulders-up portraits centered in each quadrant). "
        f"Consistent {style_cue}, 85mm portrait lens, sharp focus, editorial LinkedIn/company team photography. "
        f"Edge-to-edge quadrants with NO borders, NO frames, NO white margins, NO labels, NO text, NO watermarks."
    )
    raw, provider = _generate_image_bytes(prompt, aspect_ratio="1:1")
    crops = _slice_2x2_avatar_sheet(raw, size=384, quality=86)
    avatar_roles = [
        ("avatar_1", "Portrait avatar 1 (candidate, team member, or testimonial)"),
        ("avatar_2", "Portrait avatar 2 (candidate, team member, or testimonial)"),
        ("avatar_3", "Portrait avatar 3 (candidate, team member, or testimonial)"),
        ("avatar_4", "Portrait avatar 4 (candidate, team member, or testimonial)"),
    ]
    hosted: list[dict] = []
    for (slot_id, hint), jpeg in zip(avatar_roles, crops):
        url = _upload_asset_jpeg(project_id, slot_id, jpeg)
        hosted.append({
            "slot_id": slot_id,
            "role": "avatar",
            "aspect_ratio": "1:1",
            "usage_hint": hint,
            "url": url,
            "provider": provider,
        })
    print(f"[ImageService] Generated & sliced 4 studio portrait avatars via {provider} in {time.time() - t0:.1f}s.")
    return hosted


def generate_visual_assets(
    project_id: str,
    user_request: str,
    blueprint: dict | None = None,
    reference_visual_language: str | None = None,
) -> list[dict]:
    """
    End-to-end visual asset orchestrator:
    Plans domain-specific visual slots and generates + hosts them all in parallel (~6-8s wall clock).
    """
    if not _is_enabled():
        print("[ImageService] AI image generation disabled via FORGE_ENABLE_AI_IMAGES.")
        return []

    t_start = time.time()
    plan = plan_visual_assets(user_request, blueprint=blueprint, reference_visual_language=reference_visual_language)
    if not plan.visual_slots and not plan.include_avatars:
        return []

    assets: list[dict] = []
    avatar_assets: list[dict] = []
    selected_slots = plan.visual_slots[:6]
    # Keep concurrency at 3 so OpenRouter never rejects parallel slots with concurrent credit-hold 402s
    max_workers = min(3, len(selected_slots) + (1 if plan.include_avatars else 0))

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        future_map = {}
        for idx, slot in enumerate(selected_slots):
            future_map[pool.submit(_run_visual_slot, project_id, slot)] = ("slot", idx, slot.slot_id)
        if plan.include_avatars:
            future_map[pool.submit(_run_avatar_sheet, project_id, plan.avatar_style_prompt)] = ("avatars", 99, "avatar_sheet")

        indexed_slots: list[tuple[int, dict]] = []
        for fut in as_completed(future_map):
            kind, idx, label = future_map[fut]
            try:
                res = fut.result()
                if kind == "slot" and isinstance(res, dict):
                    indexed_slots.append((idx, res))
                elif kind == "avatars" and isinstance(res, list):
                    avatar_assets.extend(res)
            except Exception as err:
                print(f"[ImageService] Asset '{label}' skipped due to error: {err}")

        indexed_slots.sort(key=lambda pair: pair[0])
        assets = [item for _, item in indexed_slots] + avatar_assets

    print(
        f"[ImageService] Visual Asset Manifest ready: {len(assets)} hosted asset(s) "
        f"({len(assets) - len(avatar_assets)} editorial/product + {len(avatar_assets)} avatars) in {time.time() - t_start:.1f}s."
    )
    return assets


def generate_custom_visual_assets(
    project_id: str,
    slots: list[dict],
    include_avatars: bool = False,
    avatar_style_prompt: str = "",
) -> list[dict]:
    """
    On-demand parallel image generator called directly by `builder_agent` for the exact
    cards/sections it designs (up to 6 unique domain visuals + optional 4 studio portraits).
    """
    if not _is_enabled():
        return []
    if not slots and not include_avatars:
        return []

    t_start = time.time()
    parsed_slots: list[VisualAssetSlot] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate((slots or [])[:6]):
        if not isinstance(raw, dict):
            continue
        prompt = str(raw.get("prompt") or "").strip()
        if not prompt:
            continue
        sid = _slugify(str(raw.get("slot_id") or f"visual_{idx + 1}"), f"visual_{idx + 1}")
        if sid in seen_ids:
            sid = f"{sid}_{idx + 1}"
        seen_ids.add(sid)
        role = str(raw.get("role") or "feature").strip().lower()
        if role not in ("hero", "feature", "product", "card", "editorial"):
            role = "feature"
        ar = str(raw.get("aspect_ratio") or "4:3").strip()
        if ar not in ("16:9", "4:3", "1:1", "3:4"):
            ar = "4:3"
        usage_hint = str(raw.get("usage_hint") or sid).strip()
        # Append crisp no-text/no-slop photography guard unless already specified
        if "no text" not in prompt.lower() and "zero text" not in prompt.lower():
            prompt = (
                f"{prompt.rstrip('.')}. Authentic editorial photography, crisp natural lighting, "
                f"zero text, zero words, zero letters, zero UI screenshots, zero watermarks."
            )
        parsed_slots.append(
            VisualAssetSlot(
                slot_id=sid,
                role=role,  # type: ignore[arg-type]
                aspect_ratio=ar,  # type: ignore[arg-type]
                usage_hint=usage_hint,
                prompt=prompt,
            )
        )

    assets: list[dict] = []
    avatar_assets: list[dict] = []
    max_workers = min(3, len(parsed_slots) + (1 if include_avatars else 0))

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        future_map = {}
        for idx, slot in enumerate(parsed_slots):
            future_map[pool.submit(_run_visual_slot, project_id, slot)] = ("slot", idx, slot.slot_id)
        if include_avatars:
            future_map[pool.submit(_run_avatar_sheet, project_id, avatar_style_prompt)] = ("avatars", 99, "avatar_sheet")

        indexed_slots: list[tuple[int, dict]] = []
        for fut in as_completed(future_map):
            kind, idx, label = future_map[fut]
            try:
                res = fut.result()
                if kind == "slot" and isinstance(res, dict):
                    indexed_slots.append((idx, res))
                elif kind == "avatars" and isinstance(res, list):
                    avatar_assets.extend(res)
            except Exception as err:
                print(f"[ImageService] On-demand asset '{label}' skipped: {err}")

        indexed_slots.sort(key=lambda pair: pair[0])
        assets = [item for _, item in indexed_slots] + avatar_assets

    print(
        f"[ImageService] On-demand batch ready: {len(assets)} asset(s) "
        f"({len(assets) - len(avatar_assets)} visuals + {len(avatar_assets)} avatars) in {time.time() - t_start:.1f}s."
    )
    return assets


def format_asset_manifest_for_prompt(assets: list[dict] | None) -> str:
    """Formats verified Supabase-hosted visual assets into a strict 1-to-1 codegen prompt contract."""
    if not assets:
        return ""

    visual_items = [a for a in assets if isinstance(a, dict) and a.get("url") and a.get("role") != "avatar"]
    avatar_items = [a for a in assets if isinstance(a, dict) and a.get("url") and a.get("role") == "avatar"]

    lines = [
        "VERIFIED VISUAL ASSET MANIFEST (PRE-GENERATED REAL EDITORIAL PHOTOGRAPHY & PORTRAITS — HOSTED ON PERMANENT CDN):",
        "Use these EXACT verified `url` strings in your `<img>` tags and data files (`src/lib/data.ts`).",
        "STRICT VISUAL ASSIGNMENT RULES (ZERO DUPLICATE CARD IMAGES):",
        "- 1-TO-1 UNIQUE CARD MAPPING (MANDATORY): Assign EACH `feature`/`card`/`product`/`editorial`/`hero` URL to AT MOST ONE card/section matching its `use for:` description. NEVER repeat or copy-paste the same visual URL across 2, 3, or 4 sibling feature/case-study cards!",
        "- USE EVERY MATCHED VISUAL SLOT: Do not leave curated manifest URLs unused while repeating another URL multiple times.",
        "- IF YOU RENDER MORE CARDS THAN PHOTO SLOTS: Do NOT duplicate a manifest photo URL onto extra cards — instead give additional cards rich structured UI previews, live charts, or crisp metric layouts so every card looks distinct and intentional.",
        "- PORTRAIT AVATARS: Use `avatar_1`..`avatar_4` for people (candidates, team members, testimonials, reviewers, instructors) paired with realistic human names and roles.",
        "- NEVER invent or guess external `images.unsplash.com/photo-...`, `source.unsplash.com`, or placeholder URLs — ONLY use URLs from this manifest or `BRAND LOGO URL`.",
        "- NEVER draw fake gray skeleton loading bars (`bg-white/10 h-2 w-24 rounded`) pretending to be text/names inside UI mockups, and frame every photo cleanly (`object-cover w-full h-full`, `onError` fallback).",
        "",
    ]
    if visual_items:
        lines.append("UNIQUE FEATURE / CARD / HERO VISUALS (USE EACH URL ONCE — MATCH BY `use for:`):")
        for item in visual_items:
            lines.append(
                f"- `{item.get('slot_id', 'asset')}` | role=`{item.get('role', 'card')}` | aspect=`{item.get('aspect_ratio', '4:3')}` | "
                f"use for: {item.get('usage_hint', 'visual slot')}\n"
                f"  URL: \"{item['url']}\""
            )
    if avatar_items:
        lines.append("")
        lines.append("STUDIO PORTRAIT AVATARS (FOR CANDIDATES, TEAM MEMBERS & TESTIMONIALS):")
        for item in avatar_items:
            lines.append(
                f"- `{item.get('slot_id', 'avatar')}` | role=`avatar` | aspect=`1:1` | "
                f"use for: {item.get('usage_hint', 'portrait avatar')}\n"
                f"  URL: \"{item['url']}\""
            )
    return "\n".join(lines)
