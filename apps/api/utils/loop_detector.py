# utils/loop_detector.py
"""
Loop detection for the visual critic ↔ codegen repair cycle.

Classifies the repair loop into one of three states:
- CONVERGING: Issues are shrinking or changing (agent is making progress)
- STUCK: Issues are identical or near-identical across iterations (jitter loop)
- HARD_CAP: Absolute maximum reached regardless of progress
"""

from enum import Enum
from difflib import SequenceMatcher


class LoopState(str, Enum):
    CONVERGING = "converging"
    STUCK = "stuck"
    HARD_CAP = "hard_cap"


def _normalize(text: str) -> str:
    """Normalize text for fuzzy comparison (lowercase, collapse whitespace)."""
    return " ".join(text.lower().split())


def _similarity(a: str, b: str) -> float:
    """Return 0.0–1.0 similarity ratio between two strings."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def detect_loop(
    current_issues: list[str],
    current_repair_instructions: str,
    previous_issues: list[str],
    previous_repair_instructions: str,
    attempt: int,
    soft_cap: int = 5,
    hard_cap: int = 8,
    similarity_threshold: float = 0.82,
) -> LoopState:
    """
    Determine whether the repair loop is converging, stuck, or at hard cap.

    Args:
        current_issues: Issues found by the current critic evaluation.
        current_repair_instructions: Repair instructions from current eval.
        previous_issues: Issues from the previous critic evaluation.
        previous_repair_instructions: Repair instructions from previous eval.
        attempt: Current attempt number (1-indexed).
        soft_cap: After this many attempts, only continue if converging.
        hard_cap: Absolute max — stop regardless of progress.
        similarity_threshold: If avg similarity exceeds this, consider "stuck".

    Returns:
        LoopState indicating whether to continue, stop, or force-stop.
    """
    # Hard cap is unconditional
    if attempt >= hard_cap:
        return LoopState.HARD_CAP

    # Before soft cap, always allow retries (give the agent a fair chance)
    if attempt < soft_cap:
        return LoopState.CONVERGING

    # After soft cap: check if the agent is actually making progress
    # Compare issues lists
    current_str = " | ".join(sorted(current_issues))
    previous_str = " | ".join(sorted(previous_issues))
    issues_sim = _similarity(current_str, previous_str)

    # Compare repair instructions
    instructions_sim = _similarity(
        current_repair_instructions, previous_repair_instructions
    )

    # If both issues AND instructions are very similar → stuck
    avg_similarity = (issues_sim + instructions_sim) / 2.0
    if avg_similarity >= similarity_threshold:
        return LoopState.STUCK

    # Issue count shrinking = convergence signal
    if len(current_issues) < len(previous_issues):
        return LoopState.CONVERGING

    # Issues are different enough = agent is trying new things
    return LoopState.CONVERGING
