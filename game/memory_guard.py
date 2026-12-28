"""GC-PERF-MEM-001: keep long running processes small.

Memory is billed by the minute. A fresh process needs about 80 MB, but glibc keeps what Python freed, so the same
process holds several times that after a few days. ``tick`` hands free memory back to the system every few minutes and
reports a process that is still too big, so that its owner can replace it. Linux only, does nothing elsewhere.
"""

from __future__ import annotations

import ctypes
import os
import time
from typing import Optional

TRIM_EVERY_SEC = 300.0
MIN_AGE_SEC = 1800.0  # a process that is big right after its start is never restarted in a loop
DEFAULT_MAX_MB = {"web": 220, "worker": 160}

_started = time.monotonic()
_trimmed = _started


def rss_mb() -> float:
    """Resident memory of this process, 0 where the system does not tell."""
    try:
        with open("/proc/self/statm", encoding="ascii") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576
    except (OSError, ValueError, IndexError, AttributeError):
        return 0.0


def trim() -> None:
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (OSError, TypeError, AttributeError):
        pass  # not glibc


def max_mb(role: str) -> int:
    """``GC_WEB_MAX_RSS_MB`` / ``GC_WORKER_MAX_RSS_MB``, 0 = never replace the process."""
    try:
        return max(0, int(os.environ.get(f"GC_{role.upper()}_MAX_RSS_MB", "") or DEFAULT_MAX_MB[role]))
    except ValueError:
        return DEFAULT_MAX_MB[role]


def tick(role: str, *, now: Optional[float] = None) -> float:
    """Call between two pieces of work. Returns the size in MB when the process should be replaced, else 0."""
    global _trimmed
    at = time.monotonic() if now is None else now
    if at - _trimmed < TRIM_EVERY_SEC:
        return 0.0
    _trimmed = at
    trim()
    size, limit = rss_mb(), max_mb(role)
    print(f"[memory] {role} pid={os.getpid()} rss_mb={size:.0f} limit_mb={limit}", flush=True)
    return size if limit and size > limit and at - _started >= MIN_AGE_SEC else 0.0
