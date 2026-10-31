"""Validate the impairment proxy: configured vs measured loss, burst length and delay.

Sends numbered, timestamped datagrams through a real proxy over loopback and measures
at the sink. Writes report/tables/proxy_validation.{csv,md} (Ch 8 experimental setup;
the figure is drawn in stage 6 with the other plots).

    python -m experiments.validate_proxy
"""

from __future__ import annotations

import asyncio
import csv
import statistics
import struct
import time
from pathlib import Path

from hfec.clock import run
from hfec.config import ImpairCfg
from hfec.net import open_udp
from hfec.proxy import Proxy

ROOT = Path(__file__).resolve().parent.parent
PKT = struct.Struct("!Iq")   # sequence number, send time (perf_counter ns)


class Sink(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.got: dict[int, float] = {}

    def datagram_received(self, data, addr) -> None:
        seq, sent_ns = PKT.unpack_from(data)
        self.got[seq] = (time.perf_counter_ns() - sent_ns) / 1e6


async def measure(cfg: ImpairCfg, n: int, pps: float) -> dict:
    sink = Sink()
    sink_t, _ = await open_udp(lambda: sink, ("127.0.0.1", 0))
    proxy = Proxy(("127.0.0.1", 0), sink_t.get_extra_info("sockname"), cfg, ImpairCfg())
    ports = await proxy.start()
    src_t, _ = await open_udp(asyncio.DatagramProtocol, ("127.0.0.1", 0))
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    for i in range(n):
        await asyncio.sleep(max(0.0, t0 + i / pps - loop.time()))
        src_t.sendto(PKT.pack(i, time.perf_counter_ns()) + bytes(1200), ("127.0.0.1", ports["front"]))
    await asyncio.sleep(0.5 + (cfg.delay_ms + 5 * cfg.jitter_ms) / 1000)
    stats = proxy.stats()["fwd"]
    proxy.close()
    sink_t.close()
    src_t.close()

    lost = [i not in sink.got for i in range(n)]
    runs, cur = [], 0
    for x in lost:
        if x:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    delays = sorted(sink.got.values())
    return {
        "measured_loss_pct": 100 * sum(lost) / n,
        "measured_burst_len": statistics.mean(runs) if runs else 0.0,
        "measured_delay_ms": statistics.mean(delays),
        "measured_jitter_ms": statistics.stdev(delays) if len(delays) > 1 else 0.0,
        "delay_p99_ms": delays[int(0.99 * (len(delays) - 1))],
        "timer_lateness_p95_ms": stats["release_lateness_ms"]["p95"],
    }


def target_burst(cfg: ImpairCfg) -> float:
    if cfg.loss_pct <= 0:
        return 0.0
    return cfg.burst_len if cfg.burst else 1 / (1 - cfg.loss_pct / 100)


CASES = (
    # loss: Bernoulli vs Gilbert bursts, 10 000 packets each
    [(f"loss {l}% random", ImpairCfg(loss_pct=l, delay_ms=25), 10_000, 2000) for l in (2, 5, 10, 20)]
    + [(f"loss {l}% burst L=4", ImpairCfg(loss_pct=l, burst=True, burst_len=4, delay_ms=25), 10_000, 2000)
       for l in (2, 5, 10, 20)]
    # delay and jitter, 2 000 packets each at ~the stream's packet rate
    + [(f"delay {d} ms jitter {j} ms", ImpairCfg(delay_ms=d, jitter_ms=j, reorder=True), 2000, 400)
       for d in (5, 25, 75) for j in (0, 5, 10)]
    + [("delay 25 ms jitter 5 ms FIFO", ImpairCfg(delay_ms=25, jitter_ms=5), 2000, 400)]
)


async def main_async() -> list[dict]:
    rows = []
    for label, cfg, n, pps in CASES:
        m = await measure(cfg, n, pps)
        row = {"case": label, "packets": n, "pps": pps,
               "cfg_loss_pct": cfg.loss_pct, "cfg_burst_len": round(target_burst(cfg), 2),
               "cfg_delay_ms": cfg.delay_ms, "cfg_jitter_ms": cfg.jitter_ms,
               **{k: round(v, 3) for k, v in m.items()}}
        print(row, flush=True)
        rows.append(row)
    return rows


def main() -> None:
    rows = run(main_async())
    out = ROOT / "report" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "proxy_validation.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    (out / "proxy_validation.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {out / 'proxy_validation.csv'}")


if __name__ == "__main__":
    main()
