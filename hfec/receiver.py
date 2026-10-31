"""Receiver: UDP socket -> per-packet availability tracking -> playout at capture + D.

Original DATA and PARITY packets feed the FEC block decoder; recovered packets count as
"via fec". Loss detection with the deadline-aware recovery engine and feedback are
added in stage 4.

    python -m hfec.receiver --listen 127.0.0.1:50000 --out receiver.json --log packets.csv
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from . import protocol as P
from .clock import now_us, run
from .fec.block import BlockDecoder
from .metrics import VIA_FEC, VIA_ORIG, ReceiverMetrics
from .net import Addr, open_udp, parse_addr


class FrameState:
    __slots__ = ("capture_us", "deadline_us", "cnt", "got_ontime", "done")

    def __init__(self, capture_us: int, deadline_us: int, cnt: int) -> None:
        self.capture_us = capture_us
        self.deadline_us = deadline_us
        self.cnt = cnt
        self.got_ontime = 0
        self.done = False


class Receiver(asyncio.DatagramProtocol):
    def __init__(self, listen: Addr, idle_timeout: float = 2.0, max_runtime: float = 600.0) -> None:
        self.listen = listen
        self.idle_timeout = idle_timeout
        self.max_runtime = max_runtime
        self.m = ReceiverMetrics()
        self.frames: dict[int, FrameState] = {}
        self.available: set[int] = set()   # media_seq values usable at the receiver
        self.decoder = BlockDecoder()
        self.parity_received = 0
        self.first_rx_us: int | None = None
        self.last_rx_us = 0
        self.peer: Addr | None = None      # where feedback goes (sender or proxy)
        self.bad_datagrams = 0
        self.transport: asyncio.DatagramTransport | None = None

    # --- asyncio.DatagramProtocol -------------------------------------------------

    def datagram_received(self, data: bytes, addr) -> None:
        now = now_us()
        try:
            pkt = P.decode(data)
        except P.ProtocolError:
            self.bad_datagrams += 1
            return
        if not isinstance(pkt, P.MediaPacket):
            return
        if self.first_rx_us is None:
            self.first_rx_us = now
        self.last_rx_us = now
        self.peer = addr
        self.m.on_wire(pkt.wire_seq)
        if pkt.ptype == P.DATA:
            self.m.on_original_transit(now, pkt.capture_ts)
            self._source_available(pkt, now, VIA_ORIG)
            recovered = self.decoder.add_source(pkt, now)
        elif pkt.ptype == P.PARITY:
            self.parity_received += 1
            recovered = self.decoder.add_parity(pkt, now)
        else:
            recovered = []
        for rec in recovered:
            self._source_available(rec, now, VIA_FEC)

    def error_received(self, exc: Exception) -> None:
        pass

    # --- availability and playout -------------------------------------------------

    def _source_available(self, pkt: P.MediaPacket, now: int, via: str) -> None:
        if pkt.media_seq in self.available:
            self.m.duplicates += 1
            return
        self.available.add(pkt.media_seq)
        _, cnt = P.APP_HDR.unpack_from(pkt.payload)
        fs = self.frames.get(pkt.frame_id)
        if fs is None:
            fs = self.frames[pkt.frame_id] = FrameState(pkt.capture_ts, pkt.deadline_us, cnt)
            self.m.frames_seen += 1
            asyncio.get_running_loop().call_at(fs.deadline_us / 1e6, self._playout, fs)
        ontime = self.m.on_source_available(
            pkt.media_seq, pkt.frame_id, pkt.capture_ts, pkt.deadline_us, now, via,
            len(pkt.payload) - P.APP_HDR.size)
        if ontime:
            fs.got_ontime += 1

    def _playout(self, fs: FrameState) -> None:
        """Called at the frame's playout deadline: the frame is on time iff it is complete."""
        if fs.done:
            return
        fs.done = True
        if fs.got_ontime == fs.cnt:
            self.m.frames_ontime += 1
        else:
            self.m.frames_incomplete += 1

    # --- lifecycle ----------------------------------------------------------------

    async def run(self) -> dict:
        self.transport, _ = await open_udp(lambda: self, self.listen)
        port = self.transport.get_extra_info("sockname")[1]
        print(f"READY {port}", flush=True)
        start = now_us()
        try:
            while True:
                await asyncio.sleep(0.1)
                now = now_us()
                self.decoder.expire(now - 5_000_000)
                if (now - start) / 1e6 > self.max_runtime:
                    break
                if self.first_rx_us is not None and (now - self.last_rx_us) / 1e6 > self.idle_timeout:
                    break
        finally:
            self.transport.close()
        for fs in self.frames.values():
            self._playout(fs)
        return self.summary()

    def summary(self) -> dict:
        return {"role": "receiver", "bad_datagrams": self.bad_datagrams, "parity_received": self.parity_received,
                "decode_failures": self.decoder.decode_failures, **self.m.summary()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real-time stream receiver")
    ap.add_argument("--listen", default="127.0.0.1:50000")
    ap.add_argument("--idle-timeout", type=float, default=2.0,
                    help="stop after this many seconds without packets")
    ap.add_argument("--max-runtime", type=float, default=600.0)
    ap.add_argument("--out", help="write summary JSON here")
    ap.add_argument("--log", help="write per-packet CSV here")
    args = ap.parse_args(argv)
    rx = Receiver(parse_addr(args.listen), args.idle_timeout, args.max_runtime)
    summary = run(rx.run())
    if args.log:
        rx.m.write_csv(args.log)
    text = json.dumps(summary, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    else:
        print(text, file=sys.stdout)


if __name__ == "__main__":
    main()
