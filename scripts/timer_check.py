"""Print asyncio sleep accuracy with the default loop vs hfec.clock.PreciseLoop.

    python scripts/timer_check.py
"""

import asyncio
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hfec import clock  # noqa: E402


async def measure(label: str) -> None:
    for d in (0.002, 0.010, 0.025):
        errs = []
        for _ in range(40):
            t = time.perf_counter()
            await asyncio.sleep(d)
            errs.append((time.perf_counter() - t - d) * 1000)
        errs.sort()
        print(f"{label:12s} sleep {d * 1000:4.0f} ms: error p50 {statistics.median(errs):6.2f} ms, "
              f"p95 {errs[int(0.95 * len(errs))]:6.2f} ms, min {errs[0]:6.2f} ms")


if __name__ == "__main__":
    print("loop clock:", time.get_clock_info("monotonic").implementation)
    asyncio.run(measure("default"))
    clock.run(measure("PreciseLoop"))
