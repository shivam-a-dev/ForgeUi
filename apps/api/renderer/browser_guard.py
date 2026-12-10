# renderer/browser_guard.py
"""
Production Concurrency & Isolation Guards for Playwright Chromium.

1. `acquire_playwright_slot()`: Process-wide BoundedSemaphore capping simultaneous
   Chromium instances (`PLAYWRIGHT_MAX_CONCURRENCY`, default 2) so concurrent user
   generations never OOM a Railway/Docker container.
2. `create_run_temp_dir()`: Per-run isolated TemporaryDirectory so concurrent users
   never overwrite each other's screenshots or collide with directory cleanup.
"""

from __future__ import annotations

from contextlib import contextmanager
import os
import re
import tempfile
import threading
import time
from typing import Iterator

_MAX_CONCURRENCY = max(1, int(os.getenv("PLAYWRIGHT_MAX_CONCURRENCY", "2") or "2"))
_PLAYWRIGHT_SEMAPHORE = threading.BoundedSemaphore(_MAX_CONCURRENCY)


@contextmanager
def acquire_playwright_slot(label: str = "playwright", timeout_s: float = 90.0) -> Iterator[None]:
    """Acquire a bounded Chromium concurrency slot before launching Playwright."""
    t0 = time.time()
    acquired = _PLAYWRIGHT_SEMAPHORE.acquire(timeout=timeout_s)
    if not acquired:
        raise TimeoutError(
            f"[BrowserGuard] Timed out after {timeout_s:.0f}s waiting for Playwright slot ({label}, max={_MAX_CONCURRENCY})."
        )
    waited = time.time() - t0
    if waited >= 0.5:
        print(f"[BrowserGuard] Acquired Playwright slot for '{label}' after waiting {waited:.1f}s (max={_MAX_CONCURRENCY}).")
    try:
        yield
    finally:
        _PLAYWRIGHT_SEMAPHORE.release()


def create_run_temp_dir(project_id: str = "run") -> tempfile.TemporaryDirectory[str]:
    """Create a per-run isolated temporary directory for screenshots and audit artifacts."""
    safe_pid = re.sub(r"[^a-zA-Z0-9_-]+", "", (project_id or "run"))[:16] or "run"
    return tempfile.TemporaryDirectory(prefix=f"forge-{safe_pid}-")
