"""Encode/decode speed of the FEC codecs on this machine -> report/tables/fec_speed.{csv,md}.

Decode time is for the worst case: m source symbols lost (all parities used).

    python -m experiments.bench_fec
"""

from __future__ import annotations

import csv
import time
from pathlib import Path

import numpy as np

from hfec.fec.rs import get_codec

ROOT = Path(__file__).resolve().parent.parent
SYMBOL = 1223     # 19-byte symbol header + 4-byte app header + 1200-byte payload
CODES = [(4, 1), (10, 1), (10, 2), (8, 4), (10, 5), (16, 4), (16, 8), (32, 16)]


def timeit(fn, min_time=0.3) -> float:
    n, start = 0, time.perf_counter()
    while time.perf_counter() - start < min_time:
        fn()
        n += 1
    return (time.perf_counter() - start) / n


def main() -> None:
    rng = np.random.default_rng(0)
    rows = []
    for k, m in CODES:
        codec = get_codec(k, m)
        src = [rng.integers(0, 256, SYMBOL, dtype=np.uint8) for _ in range(k)]
        par = codec.encode(src)
        received = {i: s for i, s in enumerate(src) if i >= m}
        received.update({k + j: p for j, p in enumerate(par)})
        t_enc = timeit(lambda: codec.encode(src))
        t_dec = timeit(lambda: codec.decode(received))
        rows.append({
            "code": f"({k},{k + m})", "codec": type(codec).__name__, "overhead_pct": round(100 * m / k, 1),
            "encode_us_per_block": round(t_enc * 1e6, 1), "decode_us_per_block": round(t_dec * 1e6, 1),
            "encode_MBps": round(k * SYMBOL / t_enc / 1e6, 1), "decode_MBps": round(k * SYMBOL / t_dec / 1e6, 1),
        })
        print(rows[-1])
    out = ROOT / "report" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "fec_speed.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    (out / "fec_speed.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
