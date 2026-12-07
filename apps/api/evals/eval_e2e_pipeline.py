"""
Tier 3 Evaluation: Full End-to-End LangGraph Pipeline + Playwright Visual Quality Benchmark.

Runs the real production LangGraph workflow (`graph.stream`) in `mode="build"` on
the Golden Prompt suite and measures:
  - Pass@1 Vite Compile Rate & Post-Repair Final Compile Rate
  - Zero-Runtime-Error Rate (Playwright console & uncaught page errors)
  - Static Auditor Pass Rate (esbuild bundle + dead-link route graph + MVP completeness)
  - DOM & Accessibility Hygiene (desktop/mobile horizontal overflow, broken images, axe-core)
  - Vision Critic Rubric Scores (completeness, visual_craft, interactivity 1-10)
    AND quantitative Refiner Score Lift (initial pass -> final pass)
  - Per-Stage Latency breakdown + real token usage & estimated USD cost per app
"""

from __future__ import annotations

import re
import statistics
import time
import uuid
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from evals.datasets import E2E_GOLDEN_PROMPTS
from graph import graph
from models import reset_model_tier, set_model_tier
from schemas import ProjectContext
from services.static_auditor import audit_static_codebase
from services.vite_builder import build_vite_bundle


# Approximate blended OpenRouter pricing for DeepSeek V4.1 Flash / GLM-5.3 Flash
# (Free NVIDIA Nemotron utility calls are priced at $0.00)
_PAID_INPUT_PER_M = 0.15
_PAID_OUTPUT_PER_M = 0.45


class TokenUsageCallback(BaseCallbackHandler):
    """Captures actual token usage across all LLM invocations in a graph run."""

    def __init__(self) -> None:
        self.llm_calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.paid_prompt_tokens = 0
        self.paid_completion_tokens = 0
        self.models_seen: dict[str, int] = {}

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        self.llm_calls += 1
        model_name = ""
        in_tok = 0
        out_tok = 0

        llm_output = getattr(response, "llm_output", None) or {}
        if isinstance(llm_output, dict):
            model_name = str(llm_output.get("model_name") or llm_output.get("model") or "")
            tu = llm_output.get("token_usage") or llm_output.get("usage") or {}
            if isinstance(tu, dict):
                in_tok = int(tu.get("prompt_tokens") or tu.get("input_tokens") or 0)
                out_tok = int(tu.get("completion_tokens") or tu.get("output_tokens") or 0)

        # Fallback: inspect generation_info / message usage_metadata (LangChain 0.3+ / 1.x)
        if (in_tok == 0 and out_tok == 0) and getattr(response, "generations", None):
            for gen_list in response.generations:
                for gen in gen_list:
                    msg = getattr(gen, "message", None)
                    um = getattr(msg, "usage_metadata", None) if msg else None
                    rm = getattr(msg, "response_metadata", None) if msg else None
                    if not model_name and isinstance(rm, dict):
                        model_name = str(rm.get("model_name") or rm.get("model") or "")
                    if isinstance(um, dict):
                        in_tok += int(um.get("input_tokens") or 0)
                        out_tok += int(um.get("output_tokens") or 0)

        self.prompt_tokens += in_tok
        self.completion_tokens += out_tok
        is_free_model = "nemotron" in model_name.lower() or "groq" in model_name.lower()
        if not is_free_model:
            self.paid_prompt_tokens += in_tok
            self.paid_completion_tokens += out_tok

        key = model_name or "unknown"
        self.models_seen[key] = self.models_seen.get(key, 0) + 1

    @property
    def estimated_cost_usd(self) -> float:
        cost = (
            (self.paid_prompt_tokens / 1_000_000.0) * _PAID_INPUT_PER_M
            + (self.paid_completion_tokens / 1_000_000.0) * _PAID_OUTPUT_PER_M
        )
        return round(cost, 5)


def _extract_routes_count(files: dict[str, str], state_routes: list[Any] | None) -> int:
    if state_routes:
        return len(state_routes)
    app_code = files.get("src/App.tsx", "")
    matches = re.findall(r"<Route\b[^>]*\bpath=[\"']([^\"']+)[\"']", app_code)
    unique = {m for m in matches if m and m != "*"}
    return max(len(unique), 1 if app_code else 0)


def _extract_dom_hygiene(evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(evidence, dict):
        return {
            "console_errors_count": 0,
            "desktop_horizontal_overflow": False,
            "mobile_horizontal_overflow": False,
            "broken_images": 0,
            "axe_critical": 0,
            "axe_serious": 0,
            "screenshots_captured": 0,
        }

    console_errors = evidence.get("console_errors") or []
    dom_reports = evidence.get("dom_reports") or []
    screenshots = evidence.get("screenshots") or []

    desktop_overflow = False
    mobile_overflow = False
    broken_images = 0
    axe_critical = 0
    axe_serious = 0

    for rep in dom_reports:
        if not isinstance(rep, dict):
            continue
        state_name = str(rep.get("state") or "").lower()
        has_ov = bool(rep.get("has_horizontal_page_overflow"))
        if "mobile" in state_name:
            mobile_overflow = mobile_overflow or has_ov
        else:
            desktop_overflow = desktop_overflow or has_ov

        bi = rep.get("broken_images", 0)
        if isinstance(bi, list):
            broken_images = max(broken_images, len(bi))
        elif isinstance(bi, int):
            broken_images = max(broken_images, bi)

        axe = rep.get("axe_audit") or rep.get("axe_report") or {}
        if isinstance(axe, dict):
            axe_critical = max(axe_critical, int(axe.get("critical_count") or 0))
            axe_serious = max(axe_serious, int(axe.get("serious_count") or 0))

    return {
        "console_errors_count": len(console_errors),
        "console_errors_sample": [str(e)[:180] for e in console_errors[:3]],
        "desktop_horizontal_overflow": desktop_overflow,
        "mobile_horizontal_overflow": mobile_overflow,
        "broken_images": broken_images,
        "axe_critical": axe_critical,
        "axe_serious": axe_serious,
        "screenshots_captured": len(screenshots),
    }


def evaluate_single_prompt(
    item: dict[str, Any],
    model_tier: str = "free",
) -> dict[str, Any]:
    pid = f"eval-{item['id']}-{uuid.uuid4().hex[:6]}"
    print(f"\n  [E2E START] {item['id']} ({item['archetype']}) | project={pid}")

    initial_state: dict[str, Any] = {
        "project_id": pid,
        "user_request": item["prompt"],
        "mode": "build",
        "messages": [],
        "attached_files": [],
        "attached_images": [],
        "repair_attempts": 0,
    }

    usage_cb = TokenUsageCallback()
    node_latencies_s: dict[str, float] = {}
    critic_passes: list[dict[str, Any]] = []
    render_passes = 0
    pass1_render_error: str | None = None
    pass1_files: dict[str, str] | None = None

    # Accumulate latest state snapshot across stream updates
    latest_files: dict[str, str] = {}
    latest_blueprint: dict[str, Any] = {}
    latest_routes: list[Any] = []
    latest_evidence: dict[str, Any] | None = None
    latest_render_error: str | None = None
    latest_critique: dict[str, Any] | None = None
    repair_loops = 0
    syntax_fix_loops = 0
    fatal_error: str | None = None

    tier_token = set_model_tier(model_tier)
    t_run_start = time.perf_counter()
    t_step = t_run_start

    try:
        for chunk in graph.stream(
            initial_state,  # type: ignore[arg-type]
            config={"callbacks": [usage_cb], "recursion_limit": 45},
            context=ProjectContext(project_id=pid),
            stream_mode="updates",
        ):
            now = time.perf_counter()
            step_dur = round(now - t_step, 2)
            t_step = now

            if not isinstance(chunk, dict):
                continue

            for node_name, update in chunk.items():
                node_latencies_s[node_name] = round(node_latencies_s.get(node_name, 0.0) + step_dur, 2)
                if not isinstance(update, dict):
                    continue

                if update.get("generated_files"):
                    latest_files = dict(update["generated_files"])
                    if pass1_files is None:
                        pass1_files = dict(latest_files)
                if update.get("blueprint"):
                    latest_blueprint = update["blueprint"]
                if update.get("routes"):
                    latest_routes = update["routes"]
                if "visual_evidence" in update and update["visual_evidence"] is not None:
                    latest_evidence = update["visual_evidence"]
                if "render_error" in update:
                    latest_render_error = update["render_error"]

                if node_name == "render_ui":
                    render_passes += 1
                    if render_passes == 1:
                        pass1_render_error = update.get("render_error")

                elif node_name == "visual_refiner":
                    repair_loops += 1
                elif node_name == "syntax_fixer":
                    syntax_fix_loops += 1

                elif node_name == "visual_critic":
                    crit = update.get("critique")
                    if isinstance(crit, dict):
                        latest_critique = crit
                        comp = int(crit.get("completeness_score") or 0)
                        craft = int(crit.get("visual_craft_score") or 0)
                        inter = int(crit.get("interactivity_and_motion_score") or 0)
                        scores = [s for s in (comp, craft, inter) if s > 0]
                        mean_s = round(statistics.mean(scores), 2) if scores else 0.0
                        tickets = crit.get("repair_tickets") or []
                        blocking = sum(
                            1 for t in tickets
                            if isinstance(t, dict) and t.get("severity") == "blocking"
                        )
                        critic_passes.append({
                            "pass": len(critic_passes) + 1,
                            "completeness": comp,
                            "visual_craft": craft,
                            "interactivity": inter,
                            "mean_score": mean_s,
                            "is_approved": bool(crit.get("is_approved")),
                            "blocking_tickets": blocking,
                            "issues_count": len(crit.get("issues") or []),
                        })

                print(f"    -> {node_name} ({step_dur}s)")
    except Exception as exc:
        fatal_error = f"{type(exc).__name__}: {exc}"
        print(f"  [E2E ERROR] {item['id']}: {fatal_error}")
    finally:
        reset_model_tier(tier_token)

    total_latency_s = round(time.perf_counter() - t_run_start, 2)

    # Independent objective compiler verification (Pass@1 vs Final)
    pass1_vite_ok = False
    if pass1_files:
        p1_build = build_vite_bundle(pass1_files)
        pass1_vite_ok = bool(p1_build.get("ok"))

    final_vite_ok = False
    final_vite_err = ""
    if latest_files:
        fin_build = build_vite_bundle(latest_files)
        final_vite_ok = bool(fin_build.get("ok"))
        final_vite_err = (fin_build.get("error") or "")[:240]

    # Independent Static Codebase Audit (esbuild + dead links + MVP pages)
    static_audit = (
        audit_static_codebase(latest_files, latest_blueprint)
        if latest_files
        else {"passed": False, "esbuild_errors": ["No files generated"], "dead_links": [], "missing_mvp_pages": []}
    )

    dom_hygiene = _extract_dom_hygiene(latest_evidence)
    routes_count = _extract_routes_count(latest_files, latest_routes)
    route_target_met = routes_count >= int(item.get("expected_min_routes", 1))
    total_loc = sum(len((code or "").splitlines()) for code in latest_files.values())

    zero_runtime_errors = (
        final_vite_ok
        and not latest_render_error
        and dom_hygiene["console_errors_count"] == 0
    )

    initial_critic_mean = critic_passes[0]["mean_score"] if critic_passes else None
    final_critic_mean = critic_passes[-1]["mean_score"] if critic_passes else None
    critic_score_lift = (
        round(final_critic_mean - initial_critic_mean, 2)
        if (initial_critic_mean is not None and final_critic_mean is not None and len(critic_passes) > 1)
        else 0.0
    )

    result = {
        "id": item["id"],
        "archetype": item["archetype"],
        "project_id": pid,
        "fatal_error": fatal_error,
        "pass1_vite_ok": pass1_vite_ok,
        "pass1_render_error": (str(pass1_render_error)[:200] if pass1_render_error else None),
        "final_vite_ok": final_vite_ok,
        "final_vite_error": final_vite_err or None,
        "final_render_error": (str(latest_render_error)[:200] if latest_render_error else None),
        "zero_runtime_errors": zero_runtime_errors,
        "static_audit": {
            "passed": bool(static_audit.get("passed")),
            "esbuild_errors_count": len(static_audit.get("esbuild_errors") or []),
            "dead_links_count": len(static_audit.get("dead_links") or []),
            "missing_mvp_pages_count": len(static_audit.get("missing_mvp_pages") or []),
        },
        "dom_hygiene": dom_hygiene,
        "routes_generated": routes_count,
        "expected_min_routes": item.get("expected_min_routes", 1),
        "route_target_met": route_target_met,
        "file_count": len(latest_files),
        "total_loc": total_loc,
        "render_passes": render_passes,
        "visual_refiner_loops": repair_loops,
        "syntax_fixer_loops": syntax_fix_loops,
        "critic_passes": critic_passes,
        "initial_critic_score": initial_critic_mean,
        "final_critic_score": final_critic_mean,
        "critic_score_lift": critic_score_lift,
        "critic_approved": bool(latest_critique.get("is_approved")) if isinstance(latest_critique, dict) else False,
        "total_latency_s": total_latency_s,
        "node_latencies_s": node_latencies_s,
        "tokens": {
            "llm_calls": usage_cb.llm_calls,
            "prompt_tokens": usage_cb.prompt_tokens,
            "completion_tokens": usage_cb.completion_tokens,
            "paid_prompt_tokens": usage_cb.paid_prompt_tokens,
            "paid_completion_tokens": usage_cb.paid_completion_tokens,
            "models_seen": usage_cb.models_seen,
        },
        "estimated_cost_usd": usage_cb.estimated_cost_usd,
    }

    print(
        f"  [E2E DONE] {item['id']}: pass@1={'OK' if pass1_vite_ok else 'FAIL'} | "
        f"final_vite={'OK' if final_vite_ok else 'FAIL'} | "
        f"runtime_clean={zero_runtime_errors} | "
        f"critic={initial_critic_mean}->{final_critic_mean} (approved={result['critic_approved']}) | "
        f"files={len(latest_files)} ({total_loc} LOC) | "
        f"time={total_latency_s}s | est_cost=${usage_cb.estimated_cost_usd:.4f}"
    )
    return result


def run_tier3(limit: int | None = None, model_tier: str = "free") -> dict[str, Any]:
    prompts = E2E_GOLDEN_PROMPTS[:limit] if limit else E2E_GOLDEN_PROMPTS
    print(f"\n=== TIER 3: End-to-End Golden Prompt Benchmark ({len(prompts)} apps, tier={model_tier}) ===")
    cases = [evaluate_single_prompt(item, model_tier=model_tier) for item in prompts]
    total = len(cases)

    pass1_rate = round(sum(1 for c in cases if c["pass1_vite_ok"]) / total * 100, 1) if total else 0.0
    final_compile_rate = round(sum(1 for c in cases if c["final_vite_ok"]) / total * 100, 1) if total else 0.0
    zero_runtime_rate = round(sum(1 for c in cases if c["zero_runtime_errors"]) / total * 100, 1) if total else 0.0
    static_audit_rate = round(sum(1 for c in cases if c["static_audit"]["passed"]) / total * 100, 1) if total else 0.0
    route_cov_rate = round(sum(1 for c in cases if c["route_target_met"]) / total * 100, 1) if total else 0.0
    critic_approval_rate = round(sum(1 for c in cases if c["critic_approved"]) / total * 100, 1) if total else 0.0
    no_desktop_overflow_rate = (
        round(sum(1 for c in cases if not c["dom_hygiene"]["desktop_horizontal_overflow"]) / total * 100, 1)
        if total else 0.0
    )
    no_mobile_overflow_rate = (
        round(sum(1 for c in cases if not c["dom_hygiene"]["mobile_horizontal_overflow"]) / total * 100, 1)
        if total else 0.0
    )

    init_scores = [c["initial_critic_score"] for c in cases if c["initial_critic_score"] is not None]
    final_scores = [c["final_critic_score"] for c in cases if c["final_critic_score"] is not None]
    refined_lifts = [c["critic_score_lift"] for c in cases if len(c["critic_passes"]) > 1]
    latencies = [c["total_latency_s"] for c in cases]
    costs = [c["estimated_cost_usd"] for c in cases]

    return {
        "model_tier": model_tier,
        "total_apps": total,
        "pass1_vite_compile_rate_pct": pass1_rate,
        "final_vite_compile_rate_pct": final_compile_rate,
        "zero_runtime_error_rate_pct": zero_runtime_rate,
        "static_audit_pass_rate_pct": static_audit_rate,
        "route_coverage_rate_pct": route_cov_rate,
        "critic_approval_rate_pct": critic_approval_rate,
        "desktop_no_overflow_rate_pct": no_desktop_overflow_rate,
        "mobile_no_overflow_rate_pct": no_mobile_overflow_rate,
        "mean_initial_critic_score": round(statistics.mean(init_scores), 2) if init_scores else None,
        "mean_final_critic_score": round(statistics.mean(final_scores), 2) if final_scores else None,
        "mean_refiner_score_lift": round(statistics.mean(refined_lifts), 2) if refined_lifts else 0.0,
        "apps_refined": len(refined_lifts),
        "latency_s": {
            "mean": round(statistics.mean(latencies), 1) if latencies else 0.0,
            "median": round(statistics.median(latencies), 1) if latencies else 0.0,
            "max": round(max(latencies), 1) if latencies else 0.0,
        },
        "cost_usd": {
            "total": round(sum(costs), 5),
            "mean_per_app": round(statistics.mean(costs), 5) if costs else 0.0,
        },
        "mean_files_per_app": round(statistics.mean(c["file_count"] for c in cases), 1) if cases else 0.0,
        "mean_loc_per_app": round(statistics.mean(c["total_loc"] for c in cases), 0) if cases else 0.0,
        "cases": cases,
    }
