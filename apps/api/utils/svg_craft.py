# utils/svg_craft.py
"""
Dedicated single-purpose SVG Craft specialist pass for ForgeUI.

When a project blueprint specifies a `visual_metaphor` (e.g. a swimming dolphin,
spaceship, botanical illustration, origami bird), generating anatomically accurate
multi-path cubic-bezier SVG art in the middle of a 10-file React codegen pass often
produces crude 4-path blobs.

This module isolates SVG illustration crafting into a fast, dedicated call with a small
capped thinking budget (~1024 reasoning tokens, ~$0.0005/run) so the model can focus 100%
on proportions, shading, layered gradients, and smooth idle motion, producing a clean
`src/components/VisualMotif.tsx` component that codegen directly imports and animates.
"""

from models import svg_craft_model_candidates
from services.ast_validator import validate_ts_syntax
from utils.file_block_parser import stream_file_blocks_with_fallbacks

SVG_CRAFT_PROMPT = """You are a Principal Vector Illustrator & Motion Designer specializing in editorial, studio-grade SVG illustrations for modern web products (Stripe / Linear / Apple craft level).

YOUR SOLE TASK:
Create ONE clean, self-contained React TypeScript component at `src/components/VisualMotif.tsx` that renders a detailed, anatomically recognizable, gracefully shaded vector illustration for the visual subject below.

SUBJECT / VISUAL METAPHOR:
{visual_metaphor}

ACTIVE PALETTE & ATMOSPHERE:
{palette_theme}

CONTEXT FROM USER REQUEST:
{user_request}

VECTOR ILLUSTRATION CRAFT REQUIREMENTS:
1. PROPORTIONS & ANATOMICAL RECOGNIZABILITY:
   - Think carefully through the exact silhouette, proportions, and viewBox coordinate space (e.g. `viewBox="0 0 360 220"` with generous padding so nothing clips at the edges).
   - Build distinct, recognizable anatomical/structural sub-parts — never a crude 3-path blob or rocket/torpedo shape!
   - For organic creatures/animals (e.g. dolphin, whale, bird): sculpt a graceful streamlined curve for the main torso, distinct tapered snout/beak/head, smooth curved dorsal fin, layered near/far pectoral flippers/wings with depth contrast, sculpted forked tail fluke, contrasting light ventral/belly highlight curve, glossy dorsal specular highlight, and a crisp dark eye with tiny white catchlight.
   - For mechanical/architectural/abstract subjects: build crisp layered geometric depth, bevels, subtle cast shadows, and specular highlights.
2. SHADING & PALETTE HARMONY:
   - Use 3–5 uniquely-ID'd `<linearGradient>` / `<radialGradient>` definitions inside `<defs>` (prefix IDs with `vm-` so they never collide with other SVGs on the page) matching `{palette_theme}`.
   - Use soft layered color stops (deep shadow tone, rich midtone, luminous highlight tone, crisp light belly/accent tone) plus a subtle `<filter>` drop shadow or soft ambient glow.
   - Keep shapes crisp and editorial (avoid muddy blurs or cluttered noise).
3. SUBTLE IDLE MOTION (`framer-motion`):
   - Export:
     `export interface VisualMotifProps { className?: string; animate?: boolean; }`
     `export default function VisualMotif({ className = '', animate = true }: VisualMotifProps)`
     `export { VisualMotif };`
   - Add gentle, organic idle micro-motion via `framer-motion` (e.g. subtle tail/fin flex, gentle breathing/bobbing, or 3–4 tiny subtle trailing accent particles) gated by `animate && !prefersReducedMotion`.
   - Do NOT put `fixed` positioning inside `VisualMotif` — the parent layout controls position, scroll trajectory, and rotation! `VisualMotif` should simply render a responsive `<svg className={...}>` that fills its container cleanly.
4. ZERO SYNTAX ERRORS:
   - Import only `'react'` and `'framer-motion'` (`motion`, `useReducedMotion`).
   - All JSX attributes must be valid camelCase (`stopColor`, `stopOpacity`, `strokeLinecap`, `strokeLinejoin`, `gradientUnits`).

OUTPUT FORMAT (STRICT):
Return ONLY the single `<forge_file>` block below with raw unescaped TypeScript/TSX (no prose outside the tag, no markdown fences inside):

<forge_file path="src/components/VisualMotif.tsx">
// complete component code here
</forge_file>
"""


def craft_visual_motif_component(
    visual_metaphor: str,
    palette_theme: str = "",
    user_request: str = "",
    project_id: str | None = None,
) -> str | None:
    """
    Runs the dedicated SVG Craft pass and returns validated TSX source for
    `src/components/VisualMotif.tsx`, or None if unavailable/invalid.
    """
    metaphor = (visual_metaphor or "").strip()
    if not metaphor:
        return None

    if project_id:
        try:
            from services.run_manager import run_manager
            run_manager.broadcast_node_progress(
                project_id,
                "generate_code",
                "Crafting bespoke vector illustration (src/components/VisualMotif.tsx)...",
            )
        except Exception:
            pass

    prompt = (
        SVG_CRAFT_PROMPT
        .replace("{visual_metaphor}", metaphor)
        .replace("{palette_theme}", palette_theme or "Clean, harmonious modern palette")
        .replace("{user_request}", (user_request or "")[:600])
    )

    try:
        artifact = stream_file_blocks_with_fallbacks(
            svg_craft_model_candidates,
            [{"role": "user", "content": prompt}],
            label_prefix="svg_craft",
            wall_timeout=55.0,
            require_entry_file=False,
        )
        files = artifact.files_dict if hasattr(artifact, "files_dict") else {}
        code = files.get("src/components/VisualMotif.tsx") or next(iter(files.values()), "")
        if not code or "<svg" not in code.lower():
            print("[svg_craft] Output did not contain a valid <svg> component; skipping.")
            return None

        syntax_errs = validate_ts_syntax({"src/components/VisualMotif.tsx": code})
        if syntax_errs:
            print(f"[svg_craft] Syntax validation failed ({syntax_errs}); skipping.")
            return None

        print(f"[svg_craft] Crafted bespoke src/components/VisualMotif.tsx ({len(code)} chars, 0 syntax errors).")
        return code
    except Exception as err:
        print(f"[svg_craft] SVG Craft pass skipped after error: {type(err).__name__}: {str(err)[:180]}")
        return None
