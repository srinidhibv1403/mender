"""The proxy relaying real UDP datagrams over loopback (in-process, a few seconds)."""

import asyncio
import struct
import time

import pytest

from hfec.clock import PreciseLoop, enable_high_res_timer
from hfec.config import ImpairCfg
from hfec.net import open_udp
from hfec.proxy import Proxy

PKT = struct.Struct("!Iq")   # sequence number, send time (perf_counter ns)


class Collector(asyncio.DatagramProtocol):
    def __init__(self):
        self.got = []   # (seq, one-way delay seconds)

    def datagram_received(self, data, addr):
        seq, sent_ns = PKT.unpack_from(data)
        self.got.append((seq, (time.perf_counter_ns() - sent_ns) / 1e9))
        self.last_addr = addr


async def blast(fwd: ImpairCfg, rev: ImpairCfg, n: int, pps: float, reply: bool = False):
    sink = Collector()
    sink_t, _ = await open_udp(lambda: sink, ("127.0.0.1", 0))
    proxy = Proxy(("127.0.0.1", 0), sink_t.get_extra_info("sockname"), fwd, rev, control=("127.0.0.1", 0))
    ports = await proxy.start()
    src = Collector()
    src_t, _ = await open_udp(lambda: src, ("127.0.0.1", 0))
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    for i in range(n):
        await asyncio.sleep(max(0.0, t0 + i / pps - loop.time()))
        src_t.sendto(PKT.pack(i, time.perf_counter_ns()), ("127.0.0.1", ports["front"]))
    await asyncio.sleep(0.3 + fwd.delay_ms / 1000 + 4 * fwd.jitter_ms / 1000)
    if reply:
        for i in range(50):
            sink_t.sendto(PKT.pack(i, time.perf_counter_ns()), sink.last_addr)
        await asyncio.sleep(0.3 + rev.delay_ms / 1000)
    stats = proxy.stats()
    proxy.close()
    sink_t.close()
    src_t.close()
    return sink.got, src.got, stats, proxy


def run_loop(coro):
    enable_high_res_timer()
    loop = PreciseLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def test_loss_and_delay_through_sockets():
    fwd = ImpairCfg(loss_pct=10, burst=True, burst_len=3, delay_ms=20)
    got, _, stats, _ = run_loop(blast(fwd, ImpairCfg(), n=3000, pps=1000))
    s = stats["fwd"]
    assert s["packets_in"] == 3000
    assert len(got) == 3000 - s["dropped"]             # every admitted packet arrives
    assert s["loss_rate"] == pytest.approx(0.10, abs=0.04)
    delays = sorted(d for _, d in got)
    assert delays[len(delays) // 2] == pytest.approx(0.020, abs=0.003)
    assert s["release_lateness_ms"]["p95"] < 3


def test_fifo_when_reorder_off_and_reorder_when_on():
    cfg = ImpairCfg(delay_ms=10, jitter_ms=8)
    got, _, _, _ = run_loop(blast(cfg, ImpairCfg(), n=1000, pps=1000))
    seqs = [s for s, _ in got]
    assert seqs == sorted(seqs)
    got, _, _, _ = run_loop(blast(ImpairCfg(delay_ms=10, jitter_ms=8, reorder=True), ImpairCfg(), n=1000, pps=1000))
    seqs = [s for s, _ in got]
    assert seqs != sorted(seqs)


def test_reverse_path_and_control():
    got_fwd, got_rev, stats, proxy = run_loop(blast(ImpairCfg(), ImpairCfg(delay_ms=5), n=100, pps=500, reply=True))
    assert len(got_fwd) == 100
    assert len(got_rev) == 50 and stats["rev"]["packets_in"] == 50
    assert proxy.handle_command({"cmd": "set", "dir": "both", "params": {"loss_pct": 100.0}}) == {"ok": True}
    assert proxy.fwd.cfg.loss_pct == 100.0 and proxy.rev.cfg.loss_pct == 100.0
    assert proxy.fwd.admit(0.0, b"\xa1\x01") is None
    with pytest.raises(ValueError):
        proxy.handle_command({"cmd": "set", "params": {"bogus": 1}})
