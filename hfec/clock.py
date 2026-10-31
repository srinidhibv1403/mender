"""High-resolution time and event-loop helpers.

All timestamps in the system are integer microseconds from ``now_us()``.
``time.perf_counter`` is backed by QueryPerformanceCounter on Windows and
CLOCK_MONOTONIC on Linux; both are system-wide, so sender, proxy and receiver
processes on the same host share one clock (needed for deadline accounting).

On Windows, asyncio's default loop clock is ``time.monotonic`` which uses
GetTickCount64 (15.6 ms resolution), and the OS timer tick is also 15.6 ms.
That makes 2 ms sleeps take ~16 ms and lets timers fire up to 15 ms early.
``run()`` fixes both: it raises the OS timer resolution to 1 ms and uses a
loop whose clock is ``perf_counter``. Measured error: ~0.5 ms p50, ~1.2 ms p95.
"""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Awaitable, TypeVar

T = TypeVar("T")


def now_us() -> int:
    """Current time in integer microseconds (system-wide monotonic clock)."""
    return time.perf_counter_ns() // 1000


def now_s() -> float:
    """Current time in float seconds on the same clock as ``now_us``."""
    return time.perf_counter()


def _base_loop_cls():
    if sys.platform == "win32":
        return asyncio.ProactorEventLoop
    return asyncio.SelectorEventLoop


class PreciseLoop(_base_loop_cls()):
    """Event loop that schedules timers on ``perf_counter`` instead of ``monotonic``."""

    def __init__(self) -> None:
        super().__init__()
        self._clock_resolution = 1e-3

    def time(self) -> float:  # noqa: D401 - asyncio API
        return time.perf_counter()


_timer_period_set = False


def enable_high_res_timer() -> None:
    """Ask Windows for a 1 ms timer tick (no-op elsewhere). Safe to call twice."""
    global _timer_period_set
    if sys.platform == "win32" and not _timer_period_set:
        import ctypes

        ctypes.windll.winmm.timeBeginPeriod(1)
        _timer_period_set = True


def run(main: Awaitable[T]) -> T:
    """Run a coroutine on a PreciseLoop (use instead of ``asyncio.run``)."""
    enable_high_res_timer()
    loop = PreciseLoop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(main)
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            asyncio.set_event_loop(None)
            loop.close()
