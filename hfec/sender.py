"""Sender: frame source -> packetiser -> pacer -> UDP socket.

Stage 1 implements the plain-UDP data path. FEC, NACK handling and the adaptive
controller plug in here in later stages (they only change what gets queued).

    python -m hfec.sender --dest 127.0.0.1:50000 --mode plain --duration-s 10 --out sender.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter, deque

from . import protocol as P
from .clock import now_us, run
from .config import ModeCfg, StreamCfg, add_dataclass_args, dataclass_from_args
from .net import Addr, open_udp, parse_addr
from .source import SyntheticSource, packetise


async def sleep_until(t: float) -> None:
    """Sleep until loop time ``t`` (seconds, perf_counter clock)."""
    d = t - asyncio.get_running_loop().time()
    if d > 0:
        await asyncio.sleep(d)


class Sender(asyncio.DatagramProtocol):
    def __init__(self, stream: StreamCfg, mode: ModeCfg, dest: Addr, bind: Addr) -> None:
        self.stream = stream
        self.mode = mode
        self.dest = dest
        self.bind = bind
        self.source = SyntheticSource(stream)
        self.transport: asyncio.DatagramTransport | None = None
        self.queue: deque[P.MediaPacket] = deque()
        self._wake = asyncio.Event()
        self.wire_seq = 0
        self.media_seq = 0
        self.frames_sent = 0
        self.src_pkts = 0
        self.pkts: Counter[str] = Counter()
        self.bytes: Counter[str] = Counter()
        self.rx: Counter[str] = Counter()
        self.bad_datagrams = 0

    # --- asyncio.DatagramProtocol -------------------------------------------------

    def datagram_received(self, data: bytes, addr) -> None:
        try:
            pkt = P.decode(data)
        except P.ProtocolError:
            self.bad_datagrams += 1
            return
        # FEEDBACK / NACK handling arrives with stage 4
        self.rx[type(pkt).__name__] += 1

    def error_received(self, exc: Exception) -> None:
        pass

    # --- data path ----------------------------------------------------------------

    def _emit_frame(self) -> None:
        frame = self.source.next_frame()
        capture = now_us()
        chunks = packetise(frame, self.stream.payload_size)
        cnt = len(chunks)
        for idx, chunk in enumerate(chunks):
            flags = (P.F_END_OF_FRAME if idx == cnt - 1 else 0) | (P.F_KEYFRAME if frame.keyframe else 0)
            self.queue.append(P.MediaPacket(
                P.DATA, 0, self.media_seq, frame.frame_id, capture, self.stream.deadline_ms,
                P.APP_HDR.pack(idx, cnt) + chunk, flags))
            self.media_seq += 1
        self.frames_sent += 1
        self.src_pkts += cnt
        self._wake.set()

    def _send(self, pkt: P.MediaPacket) -> None:
        pkt.wire_seq = self.wire_seq
        self.wire_seq += 1
        data = pkt.encode()
        self.transport.sendto(data, self.dest)
        name = P.TYPE_NAMES[pkt.ptype]
        self.pkts[name] += 1
        self.bytes[name] += len(data)

    async def _frame_loop(self) -> None:
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        n_frames = int(self.stream.duration_s * self.stream.fps)
        for i in range(n_frames):
            await sleep_until(t0 + i / self.stream.fps)
            self._emit_frame()

    async def _pacer(self) -> None:
        """Send queued packets no faster than pacing_factor x the nominal media packet rate."""
        loop = asyncio.get_running_loop()
        gap = 1.0 / (self.stream.media_pps * self.stream.pacing_factor)
        next_t = loop.time()
        while True:
            if not self.queue:
                self._wake.clear()
                await self._wake.wait()
                next_t = max(next_t, loop.time())
            await sleep_until(next_t)
            self._send(self.queue.popleft())
            next_t += gap

    async def run(self) -> dict:
        self.transport, _ = await open_udp(lambda: self, self.bind)
        pacer = asyncio.create_task(self._pacer())
        try:
            await self._frame_loop()
            while self.queue:
                await asyncio.sleep(0.01)
        finally:
            pacer.cancel()
            self.transport.close()
        return self.summary()

    def summary(self) -> dict:
        return {
            "role": "sender",
            "mode": self.mode.mode,
            "frames_sent": self.frames_sent,
            "src_pkts": self.src_pkts,
            "duration_s": self.frames_sent / self.stream.fps,
            "pkts": dict(self.pkts),
            "bytes": dict(self.bytes),
            "rx": dict(self.rx),
            "bad_datagrams": self.bad_datagrams,
        }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real-time stream sender")
    ap.add_argument("--dest", default="127.0.0.1:50000", help="receiver or proxy address host:port")
    ap.add_argument("--bind", default="127.0.0.1:0")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--out", help="write summary JSON here")
    add_dataclass_args(ap, StreamCfg)
    args = ap.parse_args(argv)
    sender = Sender(dataclass_from_args(StreamCfg, args), ModeCfg(args.mode),
                    parse_addr(args.dest), parse_addr(args.bind))
    summary = run(sender.run())
    text = json.dumps(summary, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
