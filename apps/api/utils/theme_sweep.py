# utils/theme_sweep.py
"""
2-Step Seamless Theme Swap Pipeline:
  Step 1 — Generate & deterministically calibrate `src/index.css` (freezing exact
           `:root` RGB tokens, soft calibrated `--border`, semantic status colors,
           and `--chart-1..5`).
  Step 2 — Run the per-file static residue scanner (`find_theme_residue_files`).
           - If 0 files have hardcoded off-theme residue (and no toggle/reference
             redesign is needed), finish immediately with `src/index.css` only.
           - Otherwise, restyle ONLY the flagged files in size-bounded parallel
             batches (max 3 files / ~32k chars per batch) against the frozen CSS
             contract so even 17-file / 230k-char apps restyle cleanly with zero
             truncation and zero dropped logic.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from langchain_core.messages import HumanMessage

from models import coder_model_candidates
from utils.file_block_parser import (
    SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    stream_file_blocks_with_fallbacks,
)
from utils.theme_utils import (
    detect_css_theme_mode,
    find_theme_residue_files,
    infer_target_theme_mode,
    is_palette_color_overhaul,
    validate_and_calibrate_theme_css,
)


def _broadcast_progress(project_id: str | None, message: str) -> None:
    if not project_id:
        return
    try:
        from services.run_manager import run_manager
        run_manager.broadcast_node_progress(project_id, "generate_code", message)
    except Exception:
        pass


def _partition_flagged_files(
    file_paths: list[str],
    existing_files: dict[str, str],
    max_files: int = 3,
    max_chars: int = 32_000,
) -> list[list[str]]:
    """Group flagged files into token-safe batches so no batch risks truncating output."""
    batches: list[list[str]] = []
    cur_batch: list[str] = []
    cur_chars = 0

    for fp in file_paths:
        sz = len(existing_files.get(fp) or "")
        if cur_batch and (len(cur_batch) >= max_files or (cur_chars + sz > max_chars)):
            batches.append(cur_batch)
            cur_batch = []
            cur_chars = 0
        cur_batch.append(fp)
        cur_chars += sz

    if cur_batch:
        batches.append(cur_batch)
    return batches


def _restyle_batch(
    batch_files: list[str],
    existing_files: dict[str, str],
    residue_map: dict[str, list[str]],
    frozen_css: str,
    effective_mode: str,
    user_request: str,
    blueprint: dict[str, Any],
    wants_toggle: bool,
    reference_visual_language: str | None,
    attached_images: list[dict] | None,
    batch_idx: int,
    total_batches: int,
    project_id: str | None,
) -> dict[str, str]:
    """Restyle a single size-bounded batch of flagged files against the frozen `src/index.css` contract."""
    app_name = blueprint.get("app_name") or "the application"
    files_blob = "\n\n".join(
        f"// File: {fp}\n{existing_files[fp]}"
        for fp in batch_files
        if fp in existing_files
    )

    findings_lines = []
    for fp in batch_files:
        hits = residue_map.get(fp) or []
        if hits:
            findings_lines.append(f"- `{fp}`: " + "; ".join(hits))
        else:
            findings_lines.append(f"- `{fp}`: align styling with the new {effective_mode} theme tokens")
    findings_text = "\n".join(findings_lines)

    ref_note = f"\nREFERENCE VISUAL LANGUAGE:\n{reference_visual_language}\n" if reference_visual_language else ""
    toggle_note = (
        "\nTHEME TOGGLE REQUIREMENT: Wire an interactive light/dark theme toggle button in the shared navigation shell "
        "(`Layout.tsx` / `Header.tsx` / `Navbar.tsx`) that toggles the `dark` class on `document.documentElement` and persists to `localStorage`.\n"
        if wants_toggle
        else ""
    )

    mode_guidance = (
        "TARGET MODE = LIGHT:\n"
        "- Replace ALL dark-mode surfaces (`bg-slate-900/950`, `bg-[#0...]`, `bg-white/5`) with crisp semantic light surfaces (`bg-background`, `bg-card`, `bg-muted/60`).\n"
        "- Replace ALL washed-out dark-mode text (`text-emerald-300`, `text-rose-300`, `text-violet-300`, `text-cyan-300`, `text-slate-300`) with high-contrast semantic classes (`bg-success/15 text-success`, `bg-danger/15 text-danger`, `bg-warning/15 text-warning`, `bg-info/15 text-info`, `text-foreground`, `text-muted-foreground`, or crisp `-600`/`-700` shades).\n"
        "- Replace `border-white/10`, `border-black`, `border-slate-900` with subtle `border-border` (cards, table wrappers, table rows, avatar rings).\n"
        "- Update Recharts `<Tooltip contentStyle={{ backgroundColor: 'rgb(var(--card))', borderColor: 'rgb(var(--border))', color: 'rgb(var(--card-foreground))' }} />`, `<CartesianGrid stroke=\"rgb(var(--border))\" />`, axis ticks (`rgb(var(--muted-foreground))`), and series strokes (`rgb(var(--chart-1))` .. `rgb(var(--chart-5))`)."
        if effective_mode == "light"
        else "TARGET MODE = DARK:\n"
        "- Replace ALL hardcoded light surfaces (`bg-white`, `bg-slate-50/100`, `bg-[#f...]`) with refined dark semantic surfaces (`bg-background`, `bg-card`, `bg-muted/50`).\n"
        "- Replace ALL dark-on-light text (`text-slate-800/900`, `text-black`, `text-emerald-700/800`) with crisp dark-mode semantic classes (`text-foreground`, `text-muted-foreground`, `bg-success/15 text-success`, `bg-danger/15 text-danger`, `bg-warning/15 text-warning`, `bg-info/15 text-info`).\n"
        "- Replace `border-slate-200/300` with subtle `border-border`.\n"
        "- Update Recharts tooltips, gridlines, axis ticks, and strokes to use `rgb(var(--card))`, `rgb(var(--border))`, `rgb(var(--muted-foreground))`, and `rgb(var(--chart-1))` .. `rgb(var(--chart-5))`."
    )

    prompt = f"""You are a Senior Frontend Engineer performing a **zero-regression theme migration** on batch {batch_idx}/{total_batches} of `{app_name}`.

USER THEME REQUEST:
{user_request}
{ref_note}{toggle_note}
FROZEN NEW DESIGN SYSTEM (`src/index.css` — ALREADY UPDATED & CALIBRATED, DO NOT RE-EMIT `src/index.css`):
```css
{frozen_css[:3500]}
```

{mode_guidance}

DETECTED THEME RESIDUE IN THIS BATCH (fix EVERY item cleanly):
{findings_text}

STRICT PRESERVATION RULES:
1. Keep 100% of existing exports, component names, TypeScript interfaces, React hooks, state mutations, routes, KPI cards, charts, tables, forms, copy, and data entries intact.
2. ONLY migrate colors, surfaces, borders, badges, avatars, gradients, and chart/SVG colors to match the new theme with crisp WCAG AA contrast (>= 4.5:1 text, soft borders).
3. Emit COMPLETE updated code ONLY for these assigned files: {batch_files}

CURRENT SOURCE CODE FOR THIS BATCH:
{files_blob}

{SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS}
"""

    if attached_images:
        content_parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img in attached_images[:2]:
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"},
            })
        messages = [HumanMessage(content=content_parts)]
    else:
        messages = [{"role": "user", "content": prompt}]

    def _on_file(path: str, count: int, elapsed: float):
        _broadcast_progress(project_id, f"Theme Sweep: Restyled {path} ({elapsed:.0f}s)...")

    artifact = stream_file_blocks_with_fallbacks(
        coder_model_candidates,
        messages,
        label_prefix=f"theme_sweep_b{batch_idx}",
        wall_timeout=95.0,
        require_entry_file=False,
        on_file_streamed=_on_file if project_id else None,
    )
    return {
        fp: code
        for fp, code in (artifact.files_dict or {}).items()
        if fp in batch_files and isinstance(code, str) and code.strip()
    }


def run_theme_swap_pipeline(
    *,
    user_request: str,
    existing_files: dict[str, str],
    blueprint: dict[str, Any],
    wants_toggle: bool = False,
    reference_visual_language: str | None = None,
    attached_images: list[dict] | None = None,
    project_id: str | None = None,
) -> dict[str, str]:
    """
    Execute the 2-Step Frozen CSS + Parallel Batched TSX Residue Sweep.
    Returns a dict of ONLY the updated files (always includes `src/index.css`).
    """
    t0 = time.time()
    existing_css = existing_files.get("src/index.css") or ""
    target_mode = infer_target_theme_mode(user_request, blueprint=None, css=None)
    palette_overhaul = is_palette_color_overhaul(user_request) or bool(attached_images)
    app_name = blueprint.get("app_name") or "the application"

    _broadcast_progress(project_id, "Theme Step 1/2: Generating & calibrating design tokens in src/index.css...")

    toggle_css_rule = (
        "- Include BOTH `:root` (default active mode) and `.dark` (companion dark-mode tokens) so the theme toggle switches cleanly."
        if wants_toggle
        else "- Emit ONLY `:root` calibrated for the requested active theme (do NOT add an unused `.dark` block)."
    )
    ref_block = f"\nREFERENCE VISUAL LANGUAGE:\n{reference_visual_language}\n" if reference_visual_language else ""

    css_prompt = f"""You are a Principal Design Systems Engineer updating `src/index.css` for `{app_name}` to fulfill a theme/color change request.

USER THEME REQUEST:
{user_request}
{ref_block}
CURRENT `src/index.css`:
```css
{existing_css[:6000]}
```

REQUIREMENTS FOR THE UPDATED `src/index.css`:
1. Define ALL `:root` color tokens as **space-separated RGB triplets** (e.g. `255 255 255`, NEVER `#hex` or `rgba()`):
   - Surfaces & Text: `--background`, `--foreground`, `--card`, `--card-foreground`, `--muted`, `--muted-foreground`, `--border`, `--ring`
   - Brand & Accents: `--primary`, `--primary-foreground`, `--secondary`, `--secondary-foreground`, `--accent`, `--accent-foreground`, `--destructive`, `--destructive-foreground`
   - Semantic Status (high contrast both as `bg-<status>/15 text-<status>` AND solid `bg-<status> text-<status>-foreground`):
     `--success`, `--success-foreground`, `--warning`, `--warning-foreground`, `--danger`, `--danger-foreground`, `--info`, `--info-foreground`
   - Charts: `--chart-1`, `--chart-2`, `--chart-3`, `--chart-4`, `--chart-5`
   - Typography & Shape: `--radius`, `--font-sans`, `--font-heading`, `--font-mono`
2. BORDER CALIBRATION (CRITICAL):
   - For a LIGHT theme, `--border` MUST be soft and subtle (e.g. `226 232 240` or warm `229 224 216`) — NEVER dark slate or black!
   - For a DARK theme, `--border` MUST be subtle dark slate (e.g. `38 45 64`) — NEVER solid white!
3. Also update EVERY custom CSS utility class in `src/index.css` (e.g. `.glass-panel`, `.card-glow`, `.bg-grid`, scrollbars, gradients, shadows) so ZERO dark/light remnants from the old theme survive in CSS!
4. {toggle_css_rule}
5. Return ONLY `src/index.css` inside a single `<forge_file path="src/index.css">` block.

{SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS}
"""

    if attached_images:
        css_parts: list[dict[str, Any]] = [{"type": "text", "text": css_prompt}]
        for img in attached_images[:2]:
            css_parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{img.get('mime_type', 'image/png')};base64,{img['b64']}"},
            })
        css_messages = [HumanMessage(content=css_parts)]
    else:
        css_messages = [{"role": "user", "content": css_prompt}]

    css_artifact = stream_file_blocks_with_fallbacks(
        coder_model_candidates,
        css_messages,
        label_prefix="theme_step1_css",
        wall_timeout=60.0,
        require_entry_file=False,
    )
    raw_new_css = (css_artifact.files_dict or {}).get("src/index.css") or existing_css
    calibrated_css, css_fixes = validate_and_calibrate_theme_css(raw_new_css, target_mode=target_mode)
    if css_fixes:
        print(f"[theme_sweep] Token Sanity Guard calibrated src/index.css: {css_fixes}")

    effective_mode = detect_css_theme_mode(calibrated_css)
    if effective_mode == "unknown":
        effective_mode = target_mode if target_mode in ("light", "dark") else "light"

    updated_files: dict[str, str] = {"src/index.css": calibrated_css}

    # ── STEP 2: Static Residue Scan across existing codebase ────────────────────
    residue_map = find_theme_residue_files(
        existing_files,
        target_mode=effective_mode,
        is_palette_overhaul=palette_overhaul,
    )
    flagged_paths = list(residue_map.keys())

    # If user requested a theme toggle, ensure the shared shell/header is included so the toggle button gets wired
    if wants_toggle:
        for shell_cand in (
            "src/components/Layout.tsx",
            "src/components/Header.tsx",
            "src/components/TopBar.tsx",
            "src/components/Navbar.tsx",
            "src/App.tsx",
        ):
            if shell_cand in existing_files:
                if shell_cand not in flagged_paths:
                    flagged_paths.insert(0, shell_cand)
                break

    # For visual design-reference redesigns, ensure all UI TSX files adopt the reference's card/surface styling
    if attached_images:
        for fp in sorted(existing_files.keys()):
            if fp.endswith((".tsx", ".jsx")) and fp not in flagged_paths and not fp.endswith("main.tsx"):
                flagged_paths.append(fp)

    if not flagged_paths:
        print(
            f"[theme_sweep] Fast path! 0 TSX residue files detected for {effective_mode} theme "
            f"({time.time() - t0:.1f}s total, src/index.css-only)."
        )
        return updated_files

    batches = _partition_flagged_files(flagged_paths, existing_files, max_files=3, max_chars=32_000)
    print(
        f"[theme_sweep] Step 2 launching {len(batches)} parallel batch(es) across {len(flagged_paths)} "
        f"flagged file(s) for {effective_mode} theme: {batches}"
    )
    _broadcast_progress(
        project_id,
        f"Theme Step 2/2: Updating {len(flagged_paths)} file(s) across {len(batches)} parallel batch(es)...",
    )

    import contextvars

    max_workers = min(3, len(batches))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(
                contextvars.copy_context().run,
                _restyle_batch,
                batch,
                existing_files,
                residue_map,
                calibrated_css,
                effective_mode,
                user_request,
                blueprint,
                wants_toggle,
                reference_visual_language,
                attached_images,
                idx,
                len(batches),
                project_id,
            ): batch
            for idx, batch in enumerate(batches, 1)
        }
        for fut in as_completed(futures):
            batch = futures[fut]
            try:
                batch_res = fut.result()
                updated_files.update(batch_res)
            except Exception as batch_err:
                print(f"[theme_sweep] Batch {batch} failed (keeping original files for this batch): {batch_err}")

    # Guarantee frozen calibrated CSS is preserved
    updated_files["src/index.css"] = calibrated_css
    print(
        f"[theme_sweep] Seamless theme swap complete in {time.time() - t0:.1f}s: "
        f"updated {len(updated_files)} file(s) ({effective_mode} mode)."
    )
    return updated_files
