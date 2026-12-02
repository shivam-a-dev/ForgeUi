# utils/contact_sheet.py
"""
Pillow Multi-Page Contact Sheet Builder for ForgeUI's Layer 3 Vision Critic.

Stitches all secondary route screenshots (desktop pages, nested detail views,
mid-scroll captures, mobile viewport) into a crisp, labeled 2-column grid image
so the Vision Critic inspects 100% of an app's 6-9 pages in 1-2 vision images
without dropping later routes or blowing up vision token costs.
"""

import base64
import io
import math
import os
from typing import Any


def build_labeled_contact_sheet(
    screenshots: list[dict[str, Any]],
    output_path: str | None = "output/critic_contact_sheet.png",
    cols: int = 2,
    tile_width: int = 640,
    tile_height: int = 400,
    header_height: int = 34,
    padding: int = 16,
) -> dict[str, Any] | None:
    """
    Create a crisp labeled PNG contact sheet from a list of screenshot dicts
    (`[{"name": str, "b64": str, "path": str}, ...]`).

    Returns `{"name": "all_routes_contact_sheet", "b64": str, "path": str | None, "included": list[str]}`
    or `None` if Pillow is unavailable or screenshots is empty.
    """
    if not screenshots:
        return None

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    loaded: list[tuple[str, Any]] = []
    for s in screenshots:
        name = s.get("name") or "view"
        img = None
        b64_data = s.get("b64")
        path = s.get("path")
        try:
            if b64_data:
                img = Image.open(io.BytesIO(base64.b64decode(b64_data))).convert("RGB")
            elif path and os.path.exists(path):
                img = Image.open(path).convert("RGB")
        except Exception:
            continue
        if img is not None:
            loaded.append((name, img))

    if not loaded:
        return None

    actual_cols = min(cols, len(loaded))
    rows = math.ceil(len(loaded) / actual_cols)

    cell_w = tile_width
    cell_h = tile_height + header_height
    canvas_w = padding + actual_cols * (cell_w + padding)
    canvas_h = padding + rows * (cell_h + padding)

    canvas = Image.new("RGB", (canvas_w, canvas_h), (15, 23, 42))
    draw = ImageDraw.Draw(canvas)

    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
    except Exception:
        try:
            font = ImageFont.load_default(size=15)
        except Exception:
            font = ImageFont.load_default()

    included_names: list[str] = []
    for idx, (name, img) in enumerate(loaded):
        r = idx // actual_cols
        c = idx % actual_cols
        x = padding + c * (cell_w + padding)
        y = padding + r * (cell_h + padding)

        # Header bar
        draw.rectangle([x, y, x + cell_w, y + header_height], fill=(30, 41, 59))
        label = f"{idx + 1}. {name}"
        draw.text((x + 12, y + 8), label, fill=(241, 245, 249), font=font)

        # Fit screenshot inside tile preserving aspect ratio (important for 375x812 mobile shots!)
        src_w, src_h = img.size
        scale = min(tile_width / max(1, src_w), tile_height / max(1, src_h))
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        # Matte background inside tile cell
        draw.rectangle([x, y + header_height, x + cell_w, y + cell_h], fill=(2, 6, 23))
        paste_x = x + (tile_width - new_w) // 2
        paste_y = y + header_height + (tile_height - new_h) // 2
        canvas.paste(resized, (paste_x, paste_y))

        # Subtle tile border
        draw.rectangle([x, y, x + cell_w, y + cell_h], outline=(51, 65, 85), width=2)
        included_names.append(name)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    png_bytes = buf.getvalue()
    b64_out = base64.b64encode(png_bytes).decode("utf-8")

    saved_path = None
    if output_path:
        try:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(png_bytes)
            saved_path = output_path
        except Exception:
            pass

    return {
        "name": "all_routes_contact_sheet",
        "b64": b64_out,
        "path": saved_path,
        "included": included_names,
    }
