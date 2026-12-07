"""
Tier 4 Evaluation: Side-by-Side A/B Benchmark Run Comparator.

Compares any two saved ForgeUI evaluation JSON artifacts (`baseline` vs `candidate`)
to quantify regressions or improvements across prompts, model stacks, or AST healers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _get_nested(data: dict[str, Any], path: str) -> Any:
    cur: Any = data
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


_METRICS: list[tuple[str, str, str, bool]] = [
    # (label, json_path, unit, higher_is_better)
    ("Guardrail Accuracy", "tier1.guardrail.accuracy_pct", "%", True),
    ("Guardrail Block F1", "tier1.guardrail.block_f1_pct", "%", True),
    ("Guardrail False Positive Rate", "tier1.guardrail.false_positive_rate_pct", "%", False),
    ("Router Strict Accuracy", "tier1.router.strict_accuracy_pct", "%", True),
    ("Compiler Healer Raw Compile Rate", "tier2.raw_vite_compile_rate_pct", "%", True),
    ("Compiler Healer Post-Heal Compile Rate", "tier2.healed_vite_compile_rate_pct", "%", True),
    ("Broken Build Recovery Rate", "tier2.broken_build_recovery_rate_pct", "%", True),
    ("E2E Pass@1 Compile Rate", "tier3.pass1_vite_compile_rate_pct", "%", True),
    ("E2E Final Compile Rate", "tier3.final_vite_compile_rate_pct", "%", True),
    ("E2E Zero-Runtime-Error Rate", "tier3.zero_runtime_error_rate_pct", "%", True),
    ("E2E Static Audit Pass Rate", "tier3.static_audit_pass_rate_pct", "%", True),
    ("E2E Critic Approval Rate", "tier3.critic_approval_rate_pct", "%", True),
    ("E2E Mean Final Critic Score", "tier3.mean_final_critic_score", "/10", True),
    ("E2E Median Latency", "tier3.latency_s.median", "s", False),
    ("E2E Mean Cost / App", "tier3.cost_usd.mean_per_app", "$", False),
]


def compare_eval_runs(baseline_path: str | Path, candidate_path: str | Path) -> str:
    b_data = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    c_data = json.loads(Path(candidate_path).read_text(encoding="utf-8"))

    b_tag = b_data.get("meta", {}).get("tag", Path(baseline_path).stem)
    c_tag = c_data.get("meta", {}).get("tag", Path(candidate_path).stem)

    lines = [
        f"# ForgeUI A/B Evaluation Comparison: `{b_tag}` vs `{c_tag}`",
        "",
        f"| Metric | Baseline (`{b_tag}`) | Candidate (`{c_tag}`) | Delta | Verdict |",
        "|---|---:|---:|---:|---|",
    ]

    for label, key_path, unit, higher_better in _METRICS:
        bv = _get_nested(b_data, key_path)
        cv = _get_nested(c_data, key_path)
        if bv is None and cv is None:
            continue

        def _fmt(v: Any) -> str:
            if v is None:
                return "—"
            if unit == "$":
                return f"${v:.4f}"
            return f"{v}{unit}"

        if isinstance(bv, (int, float)) and isinstance(cv, (int, float)):
            diff = round(cv - bv, 4)
            sign = "+" if diff > 0 else ""
            delta_str = f"{sign}${diff:.4f}" if unit == "$" else f"{sign}{round(diff, 2)}{unit}"
            if abs(diff) < 1e-6:
                verdict = "No change"
            elif (diff > 0 and higher_better) or (diff < 0 and not higher_better):
                verdict = "Improved"
            else:
                verdict = "Regressed"
        else:
            delta_str = "—"
            verdict = "—"

        lines.append(f"| {label} | {_fmt(bv)} | {_fmt(cv)} | {delta_str} | {verdict} |")

    return "\n".join(lines) + "\n"
