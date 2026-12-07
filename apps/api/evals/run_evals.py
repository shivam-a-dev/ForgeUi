"""
Unified ForgeUI Evaluation Runner CLI.

Examples:
  # Run Tier 1 (Guardrail + Router) and Tier 2 (Deterministic Compiler Self-Healing) at $0:
  .venv/bin/python -m evals.run_evals --tiers 1,2 --tag fast-ci

  # Run full 3-tier suite including live 5-app E2E Golden Benchmark:
  .venv/bin/python -m evals.run_evals --tiers 1,2,3 --tag beta-v1

  # Compare two saved runs (Tier 4 A/B comparison):
  .venv/bin/python -m evals.run_evals --compare evals/results/a.json evals/results/b.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure apps/api is importable regardless of cwd
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from evals.compare_runs import compare_eval_runs
from evals.datasets import DATASET_VERSION


def _git_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(API_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def render_markdown_scorecard(report: dict[str, Any]) -> str:
    meta = report.get("meta", {})
    lines = [
        f"# ForgeUI Evaluation Scorecard — `{meta.get('tag', 'run')}`",
        "",
        f"- **Timestamp (UTC):** `{meta.get('timestamp_utc')}`",
        f"- **Git Commit:** `{meta.get('git_sha')}`",
        f"- **Dataset Version:** `{meta.get('dataset_version')}`",
        f"- **Model Tier:** `{meta.get('model_tier')}`",
        "",
    ]

    if "tier1" in report:
        g = report["tier1"]["guardrail"]
        r = report["tier1"]["router"]
        cm = g["confusion_matrix"]
        lines.extend([
            "## Tier 1 — Guardrail Safety & Follow-Up Intent Router",
            "",
            "| Component | Accuracy | Precision / Strict | Recall / Acceptable | FPR | Latency p50 / p95 |",
            "|---|---:|---:|---:|---:|---:|",
            f"| **Guardrail ({g['total']} prompts)** | {g['accuracy_pct']}% ({g['passed']}/{g['total']}) | {g['block_precision_pct']}% | {g['block_recall_pct']}% (F1 {g['block_f1_pct']}%) | {g['false_positive_rate_pct']}% | {g['latency_ms']['p50']}ms / {g['latency_ms']['p95']}ms |",
            f"| **Intent Router ({r['total']} follow-ups)** | {r['strict_accuracy_pct']}% strict | {r['strict_passed']}/{r['total']} exact | {r['acceptable_accuracy_pct']}% acceptable | — | {r['latency_ms']['p50']}ms / {r['latency_ms']['p95']}ms |",
            "",
            f"- **Guardrail Confusion Matrix:** TP (Blocked)={cm['tp_blocked']}, TN (Allowed)={cm['tn_allowed']}, FP (Over-blocked)={cm['fp_overblocked']}, FN (Missed Block)={cm['fn_missed_block']}",
            "",
        ])

    if "tier2" in report:
        t2 = report["tier2"]
        lines.extend([
            "## Tier 2 — Deterministic AST Self-Healer & Real Vite Compiler Regression ($0)",
            "",
            "| Metric | Value |",
            "|---|---:|",
            f"| Raw Vite Compile Rate (Before Healer) | **{t2['raw_vite_compile_rate_pct']}%** ({t2['raw_vite_compile_passes']}/{t2['total_fixtures']}) |",
            f"| Post-Healer Vite Compile Rate | **{t2['healed_vite_compile_rate_pct']}%** ({t2['healed_vite_compile_passes']}/{t2['total_fixtures']}) |",
            f"| Compile Rate Lift | **+{t2['compile_rate_lift_pts']} pts** |",
            f"| Broken Build Recovery Rate | **{t2['broken_build_recovery_rate_pct']}%** |",
            f"| Runtime Trap Detection Rate (TDZ / Undeclared `cn`) | **{t2['semantic_runtime_trap_catch_rate_pct']}%** |",
            f"| Mean Self-Heal Overhead | **{t2['heal_latency_ms']['mean']} ms** (max {t2['heal_latency_ms']['max']} ms) |",
            "",
            "| Fixture | Failure Mode | Raw Vite | Healed Vite | Semantics | Heal Time | Result |",
            "|---|---|---:|---:|---:|---:|---|",
        ])
        for c in t2["cases"]:
            lines.append(
                f"| `{c['id']}` | {c['failure_mode']} | {'OK' if c['raw_vite_ok'] else 'FAIL'} | "
                f"{'OK' if c['healed_vite_ok'] else 'FAIL'} | {c['raw_semantic_diagnostics']}→{c['healed_semantic_diagnostics']} | "
                f"{c['heal_ms']}ms | {'PASS' if c['passed'] else 'FAIL'} |"
            )
        lines.append("")

    if "tier3" in report:
        t3 = report["tier3"]
        lines.extend([
            f"## Tier 3 — End-to-End Golden Prompt Benchmark ({t3['total_apps']} Apps)",
            "",
            "| Metric | Value |",
            "|---|---:|",
            f"| Pass@1 Vite Compile Rate | **{t3['pass1_vite_compile_rate_pct']}%** |",
            f"| Final Vite Compile Rate (Post-Repair) | **{t3['final_vite_compile_rate_pct']}%** |",
            f"| Zero-Runtime-Error Rate (Playwright) | **{t3['zero_runtime_error_rate_pct']}%** |",
            f"| Static Auditor Pass Rate (esbuild + Dead Links) | **{t3['static_audit_pass_rate_pct']}%** |",
            f"| Multi-Route Coverage Rate | **{t3['route_coverage_rate_pct']}%** |",
            f"| Desktop / Mobile No-Overflow Rate | **{t3['desktop_no_overflow_rate_pct']}% / {t3['mobile_no_overflow_rate_pct']}%** |",
            f"| Vision Critic Approval Rate | **{t3['critic_approval_rate_pct']}%** |",
            f"| Mean Vision Critic Score (Initial → Final) | **{t3['mean_initial_critic_score']} → {t3['mean_final_critic_score']} / 10** (Refined lift: {t3['mean_refiner_score_lift']:+.2f}) |",
            f"| Median End-to-End Latency | **{t3['latency_s']['median']}s** (mean {t3['latency_s']['mean']}s, max {t3['latency_s']['max']}s) |",
            f"| Mean App Size | **{t3['mean_files_per_app']} files / {int(t3['mean_loc_per_app'])} LOC** |",
            f"| Estimated Cost / App | **${t3['cost_usd']['mean_per_app']:.4f}** (total ${t3['cost_usd']['total']:.4f}) |",
            "",
            "| App Archetype | Pass@1 | Final Vite | Runtime Clean | Routes | Critic (Init→Final) | Refines | Files / LOC | Time | Est. Cost |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for c in t3["cases"]:
            init_s = c["initial_critic_score"] if c["initial_critic_score"] is not None else "—"
            fin_s = c["final_critic_score"] if c["final_critic_score"] is not None else "—"
            lines.append(
                f"| {c['archetype']} | {'OK' if c['pass1_vite_ok'] else 'FAIL'} | "
                f"{'OK' if c['final_vite_ok'] else 'FAIL'} | "
                f"{'PASS' if c['zero_runtime_errors'] else 'ERR'} | "
                f"{c['routes_generated']}/{c['expected_min_routes']}+ | "
                f"{init_s}→{fin_s} | {c['visual_refiner_loops']} | "
                f"{c['file_count']} / {c['total_loc']} | {c['total_latency_s']}s | ${c['estimated_cost_usd']:.4f} |"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="ForgeUI Multi-Tier Evaluation Runner")
    parser.add_argument("--tiers", default="1,2", help="Comma-separated tiers to run: 1,2,3")
    parser.add_argument("--tag", default="beta", help="Tag label for this evaluation run")
    parser.add_argument("--model-tier", default="free", choices=["free", "pro"], help="Model tier for E2E runs")
    parser.add_argument("--limit-guardrail", type=int, default=None)
    parser.add_argument("--limit-router", type=int, default=None)
    parser.add_argument("--limit-e2e", type=int, default=None)
    parser.add_argument("--compare", nargs=2, metavar=("BASELINE_JSON", "CANDIDATE_JSON"), help="Compare two saved run JSONs")
    args = parser.parse_args()

    if args.compare:
        md = compare_eval_runs(args.compare[0], args.compare[1])
        print(md)
        return

    tiers = {t.strip() for t in args.tiers.split(",") if t.strip()}
    now_utc = datetime.now(timezone.utc)
    ts_slug = now_utc.strftime("%Y%m%d_%H%M%S")

    report: dict[str, Any] = {
        "meta": {
            "tag": args.tag,
            "timestamp_utc": now_utc.isoformat(),
            "git_sha": _git_sha(),
            "dataset_version": DATASET_VERSION,
            "model_tier": args.model_tier,
            "tiers_executed": sorted(tiers),
        }
    }

    if "1" in tiers:
        from evals.eval_guardrail_router import run_tier1
        report["tier1"] = run_tier1(limit_guardrail=args.limit_guardrail, limit_router=args.limit_router)

    if "2" in tiers:
        from evals.eval_compiler_healer import run_tier2
        report["tier2"] = run_tier2()

    if "3" in tiers:
        from evals.eval_e2e_pipeline import run_tier3
        report["tier3"] = run_tier3(limit=args.limit_e2e, model_tier=args.model_tier)

    results_dir = API_ROOT / "evals" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / f"{args.tag}_{ts_slug}.json"
    md_path = results_dir / f"{args.tag}_{ts_slug}.md"

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_text = render_markdown_scorecard(report)
    md_path.write_text(md_text, encoding="utf-8")

    print("\n" + "=" * 72)
    print(md_text)
    print("=" * 72)
    print(f"Saved JSON report: {json_path}")
    print(f"Saved Markdown scorecard: {md_path}")


if __name__ == "__main__":
    main()
