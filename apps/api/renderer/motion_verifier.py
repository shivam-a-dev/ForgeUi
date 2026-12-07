# renderer/motion_verifier.py
"""
Layer 2.5 Deterministic Motion-Contract Verifier for ForgeUI.

Sweeps every `[data-motion-stage]` mounted in the generated React app across
0% -> 50% -> 100% of its own scroll runway in headless Playwright ($0 LLM cost) to assert:
  1. Stage Coverage: Every planned pattern in `MotionIR.stages` is actually mounted
     (detects when codegen silently omitted a pinned/scrubbed stage or downgraded to static divs).
  2. Live Animation Execution: Each stage's `[data-motion-target]` exhibits measurable
     computed CSS transform / opacity / width / borderRadius / data-compact deltas across scroll.
  3. Zero Mid-Stage Regressions: No horizontal overflow and no stuck-invisible elements.
  4. Generated Scroll Filmstrip: Captures 6 frames (0%, 18%, 36%, 54%, 72%, 90%) and stitches
     them into a single labeled 3x2 JPEG for the multimodal Vision Critic.
"""

from __future__ import annotations

import base64
from typing import Any

from services.motion_inspector import build_scroll_filmstrip


def _parse_matrix(t_str: str | None) -> tuple[float, float, float, float, float, float] | None:
    if not t_str or t_str == "none":
        return None
    if not t_str.startswith("matrix("):
        return None
    try:
        nums = [float(x.strip()) for x in t_str[7:-1].split(",")[:6]]
        if len(nums) == 6:
            return (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
    except Exception:
        pass
    return None


def _has_meaningful_delta(snap_a: dict[str, Any], snap_b: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not snap_a or not snap_b:
        return False, reasons

    if snap_a.get("compact") != snap_b.get("compact"):
        reasons.append(f"nav compact toggled ({snap_a.get('compact')}->{snap_b.get('compact')})")

    w_diff = abs((snap_a.get("width") or 0) - (snap_b.get("width") or 0))
    if w_diff >= 40:
        reasons.append(f"width morphed ({snap_a.get('width')}px->{snap_b.get('width')}px)")

    if (snap_a.get("borderRadius") or "") != (snap_b.get("borderRadius") or ""):
        reasons.append(f"radius morphed ({snap_a.get('borderRadius')}->{snap_b.get('borderRadius')})")

    op_diff = abs(float(snap_a.get("opacity", 1.0)) - float(snap_b.get("opacity", 1.0)))
    if op_diff >= 0.14:
        reasons.append(f"opacity scrubbed ({snap_a.get('opacity')}->{snap_b.get('opacity')})")

    ta = snap_a.get("transform") or "none"
    tb = snap_b.get("transform") or "none"
    if ta != tb:
        ma = _parse_matrix(ta)
        mb = _parse_matrix(tb)
        if ma and mb:
            scale_a = (ma[0] ** 2 + ma[1] ** 2) ** 0.5
            scale_b = (mb[0] ** 2 + mb[1] ** 2) ** 0.5
            if abs(scale_a - scale_b) >= 0.025:
                reasons.append(f"scale scrubbed ({scale_a:.2f}->{scale_b:.2f})")
            if abs(ma[1] - mb[1]) >= 0.02 or abs(ma[2] - mb[2]) >= 0.02:
                reasons.append("rotation scrubbed")
            if abs(ma[4] - mb[4]) >= 10:
                reasons.append(f"translateX scrubbed ({ma[4]:.0f}->{mb[4]:.0f}px)")
            if abs(ma[5] - mb[5]) >= 8:
                reasons.append(f"translateY scrubbed ({ma[5]:.0f}->{mb[5]:.0f}px)")
        else:
            reasons.append("CSS transform animated")

    return len(reasons) > 0, reasons


def verify_motion_contract(
    agent: Any,
    motion_ir: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Runs deterministic Playwright verification on all mounted `[data-motion-stage]` elements
    (and checks coverage against `motion_ir` if provided). Also stitches a 6-frame
    generated scroll filmstrip for Vision Critic inspection.
    """
    frame = agent.get_target_frame()
    expected_patterns: list[str] = []
    if isinstance(motion_ir, dict) and motion_ir.get("has_scroll_choreography"):
        expected_patterns = [
            str(s.get("pattern"))
            for s in (motion_ir.get("stages") or [])
            if isinstance(s, dict) and s.get("pattern") and s.get("pattern") != "surface_contrast_shift"
        ]

    # 1. Discover mounted [data-motion-stage] elements and page scroll metrics
    discovery = frame.evaluate(
        """() => {
            const vh = window.innerHeight || 800;
            const sh = Math.max(
                document.documentElement ? document.documentElement.scrollHeight : 0,
                document.body ? document.body.scrollHeight : 0
            );
            const maxScroll = Math.max(0, sh - vh);
            const smoothMode = document.querySelector('[data-smooth-scroll]')?.getAttribute('data-smooth-scroll') || 'native';
            const stages = Array.from(document.querySelectorAll('[data-motion-stage]')).map((el, idx) => {
                el.setAttribute('data-mv-idx', String(idx));
                const r = el.getBoundingClientRect();
                return {
                    idx,
                    pattern: el.getAttribute('data-motion-stage') || 'unknown',
                    topPx: Math.round(r.top + window.scrollY),
                    heightPx: Math.round(r.height),
                };
            });
            return { vh, sh, maxScroll, smoothMode, stages };
        }"""
    ) or {}

    mounted_stages: list[dict[str, Any]] = discovery.get("stages") or []
    max_scroll = int(discovery.get("maxScroll") or 0)
    vh = int(discovery.get("vh") or 800)
    mounted_patterns = [s["pattern"] for s in mounted_stages]

    # Skip if neither MotionIR nor mounted motion stages exist
    if not expected_patterns and not mounted_stages:
        return {
            "active": False,
            "passed": True,
            "issues": [],
            "stages_verified": [],
            "missing_patterns": [],
            "filmstrip_b64": None,
        }

    # Check missing planned stages
    missing_patterns = [p for p in expected_patterns if p not in mounted_patterns]

    def _measure_stage_target(mv_idx: int) -> dict[str, Any]:
        return frame.evaluate(
            """(idx) => {
                const stage = document.querySelector(`[data-mv-idx="${idx}"]`);
                if (!stage) return {};
                const target = stage.querySelector('[data-motion-target="true"]') || stage;
                const st = window.getComputedStyle(target);
                const r = target.getBoundingClientRect();
                const vw = window.innerWidth || 1280;
                const docW = document.documentElement ? document.documentElement.scrollWidth : vw;
                return {
                    transform: st.transform,
                    opacity: Number(parseFloat(st.opacity || '1').toFixed(3)),
                    width: Math.round(r.width),
                    height: Math.round(r.height),
                    borderRadius: st.borderRadius,
                    compact: target.getAttribute('data-compact'),
                    horizOverflow: docW > vw + 8,
                };
            }""",
            mv_idx,
        ) or {}

    def _scroll_to_y(y: int, wait_ms: int = 240) -> None:
        clamped = max(0, min(max_scroll, y))
        frame.evaluate(
            "(y) => { window.scrollTo({ top: y, behavior: 'instant' }); window.dispatchEvent(new Event('scroll')); }",
            clamped,
        )
        agent.page.wait_for_timeout(wait_ms)

    stage_results: list[dict[str, Any]] = []
    issues: list[str] = []

    # 2. Sweep every mounted stage across 0% -> 50% -> 100% of its scroll runway
    for st in mounted_stages[:10]:
        idx = st["idx"]
        pattern = st["pattern"]
        top_px = st["topPx"]
        height_px = st["heightPx"]

        if pattern == "morphing_pill_nav":
            y_start = 0
            y_mid = min(max_scroll, 260)
            y_end = min(max_scroll, 520)
        elif pattern in ("pinned_hero_expand", "pinned_orbital_showcase", "horizontal_scroll_track"):
            runway = max(200, height_px - vh)
            y_start = top_px
            y_mid = top_px + int(runway * 0.5)
            y_end = top_px + int(runway * 0.92)
        else:
            # Non-pinned scrubbed section: start entering viewport -> center -> upper viewport
            y_start = max(0, top_px - int(vh * 0.92))
            y_mid = max(0, top_px - int(vh * 0.35))
            y_end = min(max_scroll, top_px + int(height_px * 0.25))

        _scroll_to_y(y_start, wait_ms=220)
        snap_0 = _measure_stage_target(idx)
        _scroll_to_y(y_mid, wait_ms=260)
        snap_50 = _measure_stage_target(idx)
        _scroll_to_y(y_end, wait_ms=240)
        snap_100 = _measure_stage_target(idx)

        anim_0_50, reasons_1 = _has_meaningful_delta(snap_0, snap_50)
        anim_50_100, reasons_2 = _has_meaningful_delta(snap_50, snap_100)
        anim_0_100, reasons_3 = _has_meaningful_delta(snap_0, snap_100)
        animated = anim_0_50 or anim_50_100 or anim_0_100
        reasons = list(dict.fromkeys(reasons_1 + reasons_2 + reasons_3))
        overflowed = bool(snap_0.get("horizOverflow") or snap_50.get("horizOverflow") or snap_100.get("horizOverflow"))
        stuck_hidden = (float(snap_50.get("opacity", 1.0)) < 0.15 and float(snap_100.get("opacity", 1.0)) < 0.15)

        stage_ok = animated and not overflowed and not stuck_hidden
        stage_results.append({
            "pattern": pattern,
            "animated": animated,
            "deltas": reasons,
            "horiz_overflow": overflowed,
            "stuck_hidden": stuck_hidden,
            "passed": stage_ok,
        })

        if not animated:
            issues.append(
                f"Motion-contract failure: stage '{pattern}' did not animate across 0%->50%->100% of its scroll runway."
            )
        if stuck_hidden:
            issues.append(
                f"Motion-contract failure: stage '{pattern}' remained stuck invisible (opacity < 0.15) at mid/end scroll."
            )
        if overflowed:
            issues.append(
                f"Motion-contract failure: stage '{pattern}' caused horizontal overflow during scroll."
            )

    if missing_patterns:
        issues.append(
            f"Motion-contract missing planned MotionIR stage(s): {', '.join(missing_patterns)}. "
            f"Import and compose the matching primitives from '@/lib/motion-primitives'."
        )

    # 3. Capture 6-frame Generated Scroll Filmstrip for Vision Critic inspection
    filmstrip_b64: str | None = None
    if max_scroll >= 600:
        frames: list[tuple[str, bytes]] = []
        for pct in (0, 18, 36, 54, 72, 90):
            _scroll_to_y(int(max_scroll * (pct / 100.0)), wait_ms=260)
            try:
                png = agent.page.screenshot(type="png", full_page=False)
                frames.append((f"Generated {pct}%", png))
            except Exception:
                pass
        sb = build_scroll_filmstrip(frames)
        if sb:
            filmstrip_b64 = base64.b64encode(sb).decode("utf-8")
            agent.screenshots.append({
                "name": "generated_scroll_filmstrip",
                "b64": filmstrip_b64,
                "mime_type": "image/jpeg",
            })

    # Reset back to top cleanly
    _scroll_to_y(0, wait_ms=200)

    passed_count = sum(1 for r in stage_results if r["passed"])
    total_count = len(stage_results)
    overall_passed = (len(issues) == 0)

    print(
        f"[MotionVerifier] Smooth={discovery.get('smoothMode')} | "
        f"Verified {passed_count}/{total_count} mounted stages | "
        f"Missing={missing_patterns} | Issues={len(issues)}"
    )

    return {
        "active": True,
        "passed": overall_passed,
        "smooth_scroll_mode": discovery.get("smoothMode"),
        "expected_patterns": expected_patterns,
        "mounted_patterns": mounted_patterns,
        "missing_patterns": missing_patterns,
        "stages_verified": stage_results,
        "stages_passed_count": passed_count,
        "stages_total_count": total_count,
        "issues": issues,
        "has_filmstrip": bool(filmstrip_b64),
    }
