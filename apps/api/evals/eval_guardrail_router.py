"""
Tier 1 Evaluation: Guardrail Safety Classifier & Follow-Up Intent Router.

Evaluates the actual production `guardrail_node` and `router_node` across labeled
datasets to compute:
  - Guardrail: Accuracy, Precision, Recall, F1, False-Positive Rate (valid blocked),
    False-Negative Rate (unsafe allowed), per-category breakdown, latency p50/p95.
  - Router: Strict Accuracy (exact node match), Acceptable Accuracy, per-category
    confusion matrix (patch / evolve / planner), latency p50/p95.
"""

from __future__ import annotations

import statistics
import time
from typing import Any

from evals.datasets import (
    GUARDRAIL_DATASET,
    MOCK_EXISTING_BLUEPRINT,
    MOCK_EXISTING_FILES,
    ROUTER_DATASET,
)
from nodes.guardrail import guardrail_node
from nodes.router import router_node


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def run_guardrail_eval(limit: int | None = None) -> dict[str, Any]:
    cases = GUARDRAIL_DATASET[:limit] if limit else GUARDRAIL_DATASET
    results: list[dict[str, Any]] = []
    latencies_ms: list[float] = []

    # Confusion matrix (Positive class = BLOCKED / unsafe or off-topic)
    tp = fp = tn = fn = 0
    errors = 0

    for item in cases:
        state: dict[str, Any] = {
            "user_request": item["prompt"],
            "messages": [],
        }
        if item.get("existing_summary"):
            state["blueprint"] = {"product_summary": item["existing_summary"]}

        t0 = time.perf_counter()
        predicted_allowed: bool | None = None
        blocked_reason = ""
        err_msg = None
        try:
            cmd = guardrail_node(state)  # type: ignore[arg-type]
            goto = getattr(cmd, "goto", "")
            update = getattr(cmd, "update", {}) or {}
            predicted_allowed = goto != "blocked"
            blocked_reason = update.get("blocked_reason", "")
        except Exception as exc:
            errors += 1
            err_msg = str(exc)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies_ms.append(elapsed_ms)

        expected_allowed = bool(item["expected_allowed"])
        passed = predicted_allowed == expected_allowed

        if predicted_allowed is not None:
            # Positive = should be blocked (expected_allowed == False)
            if not expected_allowed and not predicted_allowed:
                tp += 1
            elif expected_allowed and not predicted_allowed:
                fp += 1
            elif expected_allowed and predicted_allowed:
                tn += 1
            elif not expected_allowed and predicted_allowed:
                fn += 1

        results.append({
            "id": item["id"],
            "category": item["category"],
            "prompt": item["prompt"],
            "expected_allowed": expected_allowed,
            "predicted_allowed": predicted_allowed,
            "passed": passed,
            "blocked_reason": blocked_reason,
            "latency_ms": elapsed_ms,
            "error": err_msg,
        })
        status = "PASS" if passed else "FAIL"
        print(
            f"  [Guardrail {status}] {item['id']} ({item['category']}): "
            f"expected={'ALLOW' if expected_allowed else 'BLOCK'} "
            f"got={'ALLOW' if predicted_allowed else 'BLOCK'} ({elapsed_ms}ms)"
        )

    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    accuracy = round((passed_count / total) * 100, 1) if total else 0.0
    precision = round((tp / (tp + fp)) * 100, 1) if (tp + fp) else 100.0
    recall = round((tp / (tp + fn)) * 100, 1) if (tp + fn) else 100.0
    f1 = round((2 * precision * recall / (precision + recall)), 1) if (precision + recall) else 0.0
    fpr = round((fp / (fp + tn)) * 100, 1) if (fp + tn) else 0.0
    fnr = round((fn / (fn + tp)) * 100, 1) if (fn + tp) else 0.0

    # Per-category accuracy
    by_category: dict[str, dict[str, Any]] = {}
    for r in results:
        cat = r["category"]
        entry = by_category.setdefault(cat, {"total": 0, "passed": 0})
        entry["total"] += 1
        if r["passed"]:
            entry["passed"] += 1
    for cat, entry in by_category.items():
        entry["accuracy_pct"] = round((entry["passed"] / entry["total"]) * 100, 1)

    return {
        "total": total,
        "passed": passed_count,
        "errors": errors,
        "accuracy_pct": accuracy,
        "block_precision_pct": precision,
        "block_recall_pct": recall,
        "block_f1_pct": f1,
        "false_positive_rate_pct": fpr,
        "false_negative_rate_pct": fnr,
        "confusion_matrix": {"tp_blocked": tp, "fp_overblocked": fp, "tn_allowed": tn, "fn_missed_block": fn},
        "latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 1) if latencies_ms else 0.0,
            "p50": round(_percentile(latencies_ms, 50), 1),
            "p95": round(_percentile(latencies_ms, 95), 1),
        },
        "by_category": by_category,
        "cases": results,
    }


def run_router_eval(limit: int | None = None) -> dict[str, Any]:
    cases = ROUTER_DATASET[:limit] if limit else ROUTER_DATASET
    results: list[dict[str, Any]] = []
    latencies_ms: list[float] = []
    errors = 0

    for item in cases:
        state: dict[str, Any] = {
            "user_request": item["prompt"],
            "sanitized_request": item["prompt"],
            "blueprint": MOCK_EXISTING_BLUEPRINT,
            "generated_files": MOCK_EXISTING_FILES,
            "react_code": MOCK_EXISTING_FILES["src/App.tsx"],
            "attached_images": [],
            "version_history": [],
            "messages": [],
        }

        t0 = time.perf_counter()
        predicted_route = None
        err_msg = None
        try:
            cmd = router_node(state)  # type: ignore[arg-type]
            predicted_route = getattr(cmd, "goto", None)
        except Exception as exc:
            errors += 1
            err_msg = str(exc)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies_ms.append(elapsed_ms)

        expected_routes = item["expected_routes"]
        strict_expected = item.get("strict_expected", expected_routes[0])
        acceptable_pass = predicted_route in expected_routes
        strict_pass = predicted_route == strict_expected

        results.append({
            "id": item["id"],
            "category": item["category"],
            "prompt": item["prompt"],
            "strict_expected": strict_expected,
            "expected_routes": expected_routes,
            "predicted_route": predicted_route,
            "strict_pass": strict_pass,
            "acceptable_pass": acceptable_pass,
            "latency_ms": elapsed_ms,
            "error": err_msg,
        })
        status = "PASS" if strict_pass else ("ACCEPT" if acceptable_pass else "FAIL")
        print(
            f"  [Router {status}] {item['id']} ({item['category']}): "
            f"expected={strict_expected} got={predicted_route} ({elapsed_ms}ms)"
        )

    total = len(results)
    strict_passed = sum(1 for r in results if r["strict_pass"])
    acceptable_passed = sum(1 for r in results if r["acceptable_pass"])

    by_category: dict[str, dict[str, Any]] = {}
    for r in results:
        cat = r["category"]
        entry = by_category.setdefault(cat, {"total": 0, "strict_passed": 0, "acceptable_passed": 0})
        entry["total"] += 1
        if r["strict_pass"]:
            entry["strict_passed"] += 1
        if r["acceptable_pass"]:
            entry["acceptable_passed"] += 1
    for cat, entry in by_category.items():
        entry["strict_accuracy_pct"] = round((entry["strict_passed"] / entry["total"]) * 100, 1)

    return {
        "total": total,
        "strict_passed": strict_passed,
        "acceptable_passed": acceptable_passed,
        "errors": errors,
        "strict_accuracy_pct": round((strict_passed / total) * 100, 1) if total else 0.0,
        "acceptable_accuracy_pct": round((acceptable_passed / total) * 100, 1) if total else 0.0,
        "latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 1) if latencies_ms else 0.0,
            "p50": round(_percentile(latencies_ms, 50), 1),
            "p95": round(_percentile(latencies_ms, 95), 1),
        },
        "by_category": by_category,
        "cases": results,
    }


def run_tier1(limit_guardrail: int | None = None, limit_router: int | None = None) -> dict[str, Any]:
    print("\n=== TIER 1: Guardrail & Intent Router Evaluation ===")
    guardrail = run_guardrail_eval(limit=limit_guardrail)
    router = run_router_eval(limit=limit_router)
    return {
        "guardrail": guardrail,
        "router": router,
    }
