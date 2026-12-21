"""The heavy work of the server (building a replay from a log: 100-250 MB while it runs) is let through at most `SLOTS` at a time, and the memory it freed is
given back to the system right after (glibc's `malloc_trim`).

Without this the memory of the Cloud Run instance only grew (2026-12-20: 13% -> 72% of 1 GiB in 5.5 h): glibc keeps the peak of the builds that ran together.
Measured on Linux (Python 3.12, 6 clients building / uploading at once, 72 tables): 1,080 MB as it was, 660 MB with 2 slots, 540 MB with 2 slots and the trim
(flat). A build beyond the slots waits for one to end (production had 3 or 4 at once 4 times in 13 h). `HEAVY_SLOTS` (env) changes the number.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import functools
import os
import threading

SLOTS = max(1, int(os.environ.get("HEAVY_SLOTS", "2")))
_gate = threading.BoundedSemaphore(SLOTS)


def _malloc_trim():
    try:
        name = ctypes.util.find_library("c")
        libc = ctypes.CDLL(name) if name else None
        return libc.malloc_trim if libc is not None and hasattr(libc, "malloc_trim") else None   # (glibc only: Windows / macOS have none)
    except OSError:
        return None


_trim = _malloc_trim()


def trim() -> None:
    if _trim is not None:
        try:
            _trim(0)
        except Exception:                                                   # noqa: BLE001 (never fails a request)
            pass


def gated(fn):
    """`fn` run inside the gate, the memory given back after it. Call it on a worker thread only (it blocks while the slots are taken)."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        with _gate:
            try:
                return fn(*args, **kwargs)
            finally:
                trim()
    return run
