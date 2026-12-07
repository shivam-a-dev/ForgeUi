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
        description="Short snake_case identifier, e.g. 'hero_showcase', 'feature_pipeline', 'product_espresso'."
    )
    role: Literal["hero", "feature", "product", "card", "editorial"] = Field(
        description="Intended UI placement role."
    )
    aspect_ratio: Literal["16:9", "4:3", "1:1", "3:4"] = Field(
        default="16:9",
        description="Aspect ratio matching the target container."
    )
    usage_hint: str = Field(
        description="Short description of where this image belongs in the UI (e.g. 'Hero editorial backdrop', 'Case study card 1 cover')."
    )
    prompt: str = Field(
        description=(
            "Rich art-directed image generation prompt tailored to the product domain and theme mood "
            "(lighting, materials, composition, color palette). Must specify clean photography/3D studio visual with NO readable text or watermarks."
        )
    )


class VisualAssetPlan(BaseModel):
    visual_slots: list[VisualAssetSlot] = Field(
        default_factory=list,
        description="2 to 3 high-impact bespoke photography or 3D studio visuals (1 hero + 1-2 domain feature/product/card covers)."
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
    """Fast deterministic domain-aware fallback plan if the LLM planner fails."""
    app_name = blueprint.get("app_name") or "Modern Product"
    summary = blueprint.get("product_summary") or user_request or "modern web application"
    palette = blueprint.get("palette_theme") or "modern refined lighting"
    is_dark = any(k in f"{palette} {user_request}".lower() for k in ("dark", "obsidian", "midnight", "charcoal", "black", "noir", "#0", "#1"))
    mood = "moody dark studio lighting, deep charcoal and subtle warm rim light" if is_dark else "bright airy architectural daylight, clean neutral studio backdrop"

    return VisualAssetPlan(
        visual_slots=[
            VisualAssetSlot(
                slot_id="hero_visual",
                role="hero",
                aspect_ratio="16:9",
                usage_hint=f"Primary hero showcase visual for {app_name}",
                prompt=(
                    f"Editorial studio photography representing {summary[:160]}, {mood}, "
                    f"ultra-crisp depth of field, contemporary design studio aesthetic, minimalist composition, "
                    f"no text, no words, no letters, no watermark."
                ),
            ),
            VisualAssetSlot(
                slot_id="feature_cover_1",
                role="feature",
                aspect_ratio="4:3",
                usage_hint="Primary feature or case-study card cover image",
                prompt=(
                    f"High-craft architectural and tactile detail photography inspired by {summary[:140]}, {mood}, "
                    f"sleek materials, subtle glass and matte surfaces, editorial magazine quality, "
                    f"no text, no logos, no watermark."
                ),
            ),
            VisualAssetSlot(
                slot_id="feature_cover_2",
                role="card",
                aspect_ratio="4:3",
                usage_hint="Secondary showcase or workspace collaboration cover image",
                prompt=(
                    f"Authentic candid modern studio workspace scene related to {summary[:140]}, {mood}, "
                    f"natural framing, shallow depth of field, crisp 35mm editorial photography, "
                    f"no text, no screen gibberish, no watermark."
                ),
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
    """Plans 2-3 high-impact bespoke photography/3D visuals plus an optional 4-portrait studio avatar set."""
    bp = blueprint or {}
    if not _is_enabled():
        return VisualAssetPlan(visual_slots=[], include_avatars=False)

    app_name = bp.get("app_name") or ""
    summary = bp.get("product_summary") or user_request or ""
    palette = bp.get("palette_theme") or ""
    sections = bp.get("sections_spec") or bp.get("pages") or []
    sections_preview = json.dumps(sections)[:900] if sections else ""
    ref_preview = (reference_visual_language or "")[:600]

    try:
        from models import reasoning_model

        planner = reasoning_model.with_structured_output(VisualAssetPlan)
        prompt = (
            "You are the Art Director for a product design studio (Linear / Stripe / Apple / Outcrowd craft).\n"
            "Plan a cohesive set of REAL generated images for the web application below so the UI never relies on "
            "lucide icons as fake illustrations, blank placeholder boxes, or unverified external stock URLs.\n\n"
            f"USER REQUEST: {user_request[:500]}\n"
            f"APP NAME: {app_name}\n"
            f"PRODUCT SUMMARY: {summary[:400]}\n"
            f"PALETTE / THEME: {palette[:300]}\n"
            f"SECTIONS / PAGES: {sections_preview}\n"
            f"REFERENCE VISUAL LANGUAGE: {ref_preview}\n\n"
            "RULES:\n"
            "1. Plan EXACTLY 2 or 3 bespoke `visual_slots`:\n"
            "   - Slot 1 (`role='hero'`, `aspect_ratio='16:9'`): A striking editorial hero visual or product environment matching the exact domain and light/dark theme mood.\n"
            "   - Slots 2-3 (`role='feature'` / `'product'` / `'card'`, `aspect_ratio='4:3'` or `'16:9'`): Concrete domain photography or sculptural 3D studio renders for product cards, case studies, course covers, or feature showcase panels.\n"
            "2. NEVER ask the image model to render UI screenshots with text, dashboards with numbers, or logos — AI image models garble tiny text. Instead, prompt for **clean editorial photography, physical product shots, authentic people collaborating, architectural environments, or sleek abstract tactile 3D sculptures**.\n"
            "3. End every slot prompt with: 'clean composition, studio editorial quality, no text, no words, no watermarks'.\n"
            "4. Set `include_avatars=True` if the app shows people (candidates, team, testimonials, students, authors, customers, recruiters) and provide a matching `avatar_style_prompt`."
        )
        plan = planner.invoke([{"role": "user", "content": prompt}])
        if isinstance(plan, VisualAssetPlan) and plan.visual_slots:
            plan.visual_slots = plan.visual_slots[:3]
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


def _call_openrouter_image(prompt: str, aspect_ratio: str, model_id: str, timeout: int = 28) -> bytes:
    api_key = settings.openrouter_api_key.get_secret_value()
    payload: dict = {
        "model": model_id,
        "modalities": ["image", "text"],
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


def _generate_image_bytes(prompt: str, aspect_ratio: str = "16:9") -> tuple[bytes, str]:
    """
    Generates image bytes using the verified multi-provider cascade:
    1. OpenRouter `google/gemini-3.1-flash-lite-image` (~5-6s, native aspect_ratio)
    2. OpenRouter `google/gemini-2.5-flash-image` (~7s fallback)
    3. NVIDIA NIM `black-forest-labs/flux.1-schnell` (secondary provider fallback)
    """
    errors: list[str] = []
    providers = [
        ("openrouter/gemini-3.1-flash-lite-image", lambda: _call_openrouter_image(prompt, aspect_ratio, "google/gemini-3.1-flash-lite-image", timeout=28)),
        ("openrouter/gemini-2.5-flash-image", lambda: _call_openrouter_image(prompt, aspect_ratio, "google/gemini-2.5-flash-image", timeout=30)),
        ("nvidia/flux.1-schnell", lambda: _call_nvidia_flux(prompt, aspect_ratio, timeout=18)),
    ]
    for label, fn in providers:
        try:
            raw = fn()
            if raw and len(raw) > 2048:
                return raw, label
        except Exception as err:
            errors.append(f"{label}: {err}")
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
    max_workers = min(4, len(plan.visual_slots) + (1 if plan.include_avatars else 0))

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        future_map = {}
        for idx, slot in enumerate(plan.visual_slots[:3]):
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


def format_asset_manifest_for_prompt(assets: list[dict] | None) -> str:
    """Formats verified Supabase-hosted visual assets into a strict codegen prompt contract."""
    if not assets:
        return ""

    lines = [
        "VERIFIED VISUAL ASSET MANIFEST (PRE-GENERATED AI ARTWORK & PORTRAITS — HOSTED ON PERMANENT CDN):",
        "Use these EXACT verified `url` strings in your `<img>` tags and data files (`src/lib/data.ts`).",
        "STRICT VISUAL RULES:",
        "- Use the `hero` / `feature` / `product` / `card` URLs for hero showcases, product/course/case-study thumbnails, and editorial feature panels (`object-cover w-full h-full` inside clean framed containers with `onError` fallback).",
        "- Use the `avatar` URLs (`avatar_1`..`avatar_4`) for ALL people: candidate cards, team members, testimonials, reviewers, instructors, and user profiles (pair every avatar with a real full name, role, and realistic metadata).",
        "- NEVER invent or guess external `images.unsplash.com/photo-...`, `source.unsplash.com`, or placeholder URLs — ONLY use URLs from this manifest or `BRAND LOGO URL`.",
        "- NEVER draw fake gray skeleton loading bars (`bg-white/10 h-2 w-24 rounded`) or generic gradient circles pretending to be names/avatars inside UI mockups or cards. Render real candidate/user names, titles, metrics, and the real portrait avatars below.",
        "- NEVER substitute a `lucide-react` icon inside a giant box where a real photo belongs.",
        "",
    ]
    for item in assets:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        lines.append(
            f"- `{item.get('slot_id', 'asset')}` | role=`{item.get('role', 'card')}` | aspect=`{item.get('aspect_ratio', '16:9')}` | "
            f"use for: {item.get('usage_hint', 'visual slot')}\n"
            f"  URL: \"{item['url']}\""
        )
    return "\n".join(lines)
