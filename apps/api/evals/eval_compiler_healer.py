"""
Tier 2 Evaluation: Deterministic AST Self-Healer & Real Vite Compiler Regression Suite.

Runs 10 real-world LLM codegen failure fixtures at $0 LLM cost through:
  1. Baseline raw Vite production build (`build_vite_bundle` BEFORE healing)
  2. TypeScript semantic diagnostic check (`validate_ts_semantics`)
  3. ForgeUI's deterministic VFS self-healer (`validate_and_autofix_vfs`)
  4. Post-heal Vite production build (`build_vite_bundle` AFTER healing)

Produces hard quantitative proof of compile-rate lift, semantic bug detection
(TDZ / undeclared `cn`), CSS token normalization, and healing latency in milliseconds.
"""

from __future__ import annotations

import copy
import re
import statistics
import time
from typing import Any
from unittest.mock import patch

from evals.datasets import COMPILER_HEALER_FIXTURES
from services.ast_validator import validate_and_autofix_vfs, validate_ts_semantics
from services.vite_builder import build_vite_bundle


def run_tier2() -> dict[str, Any]:
    print("\n=== TIER 2: Deterministic Compiler & Self-Healing Regression Eval ($0) ===")
    cases: list[dict[str, Any]] = []
    heal_latencies_ms: list[float] = []
    vite_latencies_ms: list[float] = []

    raw_compile_passes = 0
    healed_compile_passes = 0
    expected_fail_fixtures = 0
    recovered_from_fail = 0
    semantic_cases_total = 0
    semantic_cases_caught = 0
    all_expectations_met = 0

    for fixture in COMPILER_HEALER_FIXTURES:
        fid = fixture["id"]
        raw_files = copy.deepcopy(fixture["files"])

        # 1. Baseline RAW Vite build (no self-healing, no auto-installing disallowed packages)
        with patch("services.vite_builder._ensure_extra_packages", lambda pkgs: None):
            raw_build = build_vite_bundle(raw_files, force_rebuild=True)
        raw_ok = bool(raw_build.get("ok"))
        if raw_ok:
            raw_compile_passes += 1

        # 2. Pre-heal TS Semantic diagnostics (catches TDZ TS2448 & undeclared cn TS2304)
        raw_semantics = validate_ts_semantics(raw_files)
        raw_sem_count = sum(len(v) for v in raw_semantics.values())

        # 3. Run ForgeUI deterministic VFS healer
        t_heal = time.perf_counter()
        healed_files, repairs = validate_and_autofix_vfs(copy.deepcopy(raw_files))
        heal_ms = round((time.perf_counter() - t_heal) * 1000, 1)
        heal_latencies_ms.append(heal_ms)

        # 4. Post-heal TS Semantic diagnostics
        healed_semantics = validate_ts_semantics(healed_files)
        healed_sem_count = sum(len(v) for v in healed_semantics.values())

        # 5. Post-heal real Vite production build
        t_vite = time.perf_counter()
        healed_build = build_vite_bundle(healed_files, force_rebuild=True)
        vite_ms = round((time.perf_counter() - t_vite) * 1000, 1)
        vite_latencies_ms.append(vite_ms)
        healed_ok = bool(healed_build.get("ok"))
        if healed_ok:
            healed_compile_passes += 1

        if fixture.get("expect_raw_vite_fail"):
            expected_fail_fixtures += 1
            if not raw_ok and healed_ok:
                recovered_from_fail += 1

        # Verify expectations
        checks: list[tuple[str, bool]] = []
        if fixture.get("expect_raw_vite_fail"):
            checks.append(("raw_failed_as_expected", not raw_ok))
        if fixture.get("expect_healed_vite_pass"):
            checks.append(("healed_vite_compiled", healed_ok))
        if fixture.get("expect_semantic_catch"):
            semantic_cases_total += 1
            caught = raw_sem_count > 0
            if caught:
                semantic_cases_caught += 1
            checks.append(("semantic_bug_caught", caught))
        if fixture.get("expect_healed_semantic_clean"):
            checks.append(("healed_semantic_clean", healed_sem_count == 0))
        if fixture.get("expect_css_normalized"):
            css = healed_files.get("src/index.css", "")
            normalized_ok = (
                bool(re.search(r"--background:\s*15\s+23\s+42", css))
                and bool(re.search(r"--foreground:\s*248\s+250\s+252", css))
                and "#" not in css
            )
            checks.append(("css_tokens_normalized_to_rgb", normalized_ok))

        passed = all(ok for _, ok in checks)
        if passed:
            all_expectations_met += 1

        cases.append({
            "id": fid,
            "failure_mode": fixture["failure_mode"],
            "raw_vite_ok": raw_ok,
            "raw_vite_error": (raw_build.get("error") or "")[:220],
            "raw_semantic_diagnostics": raw_sem_count,
            "healed_vite_ok": healed_ok,
            "healed_vite_error": (healed_build.get("error") or "")[:220],
            "healed_semantic_diagnostics": healed_sem_count,
            "repairs_applied": repairs,
            "heal_ms": heal_ms,
            "vite_build_ms": vite_ms,
            "checks": dict(checks),
            "passed": passed,
        })

        status = "PASS" if passed else "FAIL"
        print(
            f"  [Healer {status}] {fid}: raw_vite={'OK' if raw_ok else 'FAIL'} -> "
            f"healed_vite={'OK' if healed_ok else 'FAIL'} | "
            f"sem={raw_sem_count}->{healed_sem_count} | heal={heal_ms}ms | repairs={len(repairs)}"
        )

    total = len(cases)
    raw_compile_rate = round((raw_compile_passes / total) * 100, 1) if total else 0.0
    healed_compile_rate = round((healed_compile_passes / total) * 100, 1) if total else 0.0
    recovery_rate = (
        round((recovered_from_fail / expected_fail_fixtures) * 100, 1)
        if expected_fail_fixtures
        else 100.0
    )
    semantic_catch_rate = (
        round((semantic_cases_caught / semantic_cases_total) * 100, 1)
        if semantic_cases_total
        else 100.0
    )

    return {
        "total_fixtures": total,
        "all_expectations_passed": all_expectations_met,
        "expectation_pass_rate_pct": round((all_expectations_met / total) * 100, 1) if total else 0.0,
        "raw_vite_compile_passes": raw_compile_passes,
        "raw_vite_compile_rate_pct": raw_compile_rate,
        "healed_vite_compile_passes": healed_compile_passes,
        "healed_vite_compile_rate_pct": healed_compile_rate,
        "compile_rate_lift_pts": round(healed_compile_rate - raw_compile_rate, 1),
        "broken_build_recovery_rate_pct": recovery_rate,
        "semantic_runtime_trap_catch_rate_pct": semantic_catch_rate,
        "heal_latency_ms": {
            "mean": round(statistics.mean(heal_latencies_ms), 1) if heal_latencies_ms else 0.0,
            "max": round(max(heal_latencies_ms), 1) if heal_latencies_ms else 0.0,
        },
        "vite_build_latency_ms": {
            "mean": round(statistics.mean(vite_latencies_ms), 1) if vite_latencies_ms else 0.0,
        },
        "cases": cases,
    }
