"""Sender: frame source -> packetiser -> pacer -> UDP socket.

The mode's policy decides what else is queued: parity packets from the FEC block
builder and retransmissions answering NACKs (sent ahead of new data). With a
deadline-aware policy, a requested packet that can no longer reach the receiver
before its deadline (now + RTT/2 > deadline) is dropped instead of retransmitted.
FEEDBACK packets give RTT samples (echoed wire_seq and receiver hold time).

    python -m hfec.sender --dest 127.0.0.1:50001 --mode fixed_fec --fec-k 10 --fec-n 12 --duration-s 10
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter, deque

from . import protocol as P
from .clock import now_us, run
from .config import FecCfg, ModeCfg, StreamCfg, add_dataclass_args, dataclass_from_args
from .estimator import RttEstimator
from .fec.block import BlockBuilder
from .net import Addr, open_udp, parse_addr
from .policy import make_policy
from .source import make_source, packetise
from .telemetry import maybe_start

HISTORY_US = 3_000_000      # how long send times and packets are kept for RTT and retransmission
DEFAULT_RTT_MS = 100.0


async def sleep_until(t: float) -> None:
    """Sleep until loop time ``t`` (seconds, perf_counter clock)."""
    d = t - asyncio.get_running_loop().time()
    if d > 0:
        await asyncio.sleep(d)


class Sender(asyncio.DatagramProtocol):
    def __init__(self, stream: StreamCfg, mode: ModeCfg, dest: Addr, bind: Addr,
                 fec: FecCfg | None = None, telemetry: Addr | None = None, video_path: str | None = None) -> None:
        self.source = make_source(stream, video_path)
        stream = self.source.stream          # a video file sets the real bitrate
        self.stream = stream
        self.telemetry_addr = telemetry
        self.telemetry = None
        self.stop_requested = False
        self.mode = mode
        self.policy = make_policy(mode.mode, fec or FecCfg(), stream)
        self.builder: BlockBuilder | None = None
        params = self.policy.fec_params()
        if params:
            flush_ms = (fec.flush_ms if fec and fec.flush_ms else stream.deadline_ms // 2)
            self.flush_after_us = flush_ms * 1000
            self.builder = BlockBuilder(*params, flush_after_us=self.flush_after_us)
        self.dest = dest
        self.bind = bind
        self.transport: asyncio.DatagramTransport | None = None
        self.queue: deque[P.MediaPacket] = deque()
        self.retx_queue: deque[P.MediaPacket] = deque()
        self.rtt = RttEstimator()
        self.send_times: dict[int, int] = {}            # wire_seq -> send time
        self.sent_order: deque[tuple[int, int]] = deque()   # (send time, wire_seq) for pruning
        self.retx_buffer: dict[int, P.MediaPacket] = {}  # media_seq -> original DATA packet
        self.retx_order: deque[tuple[int, int]] = deque()   # (capture time, media_seq) for pruning
        self.retx_dropped_late = 0
        self.retx_unknown = 0
        self.nack_requests = 0
        self.last_feedback: P.Feedback | None = None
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
        self.rx[type(pkt).__name__] += 1
        if isinstance(pkt, P.Feedback):
            self._on_feedback(pkt)
        elif isinstance(pkt, P.Nack):
            self._on_nack(pkt)

    def error_received(self, exc: Exception) -> None:
        pass

    # --- feedback and retransmission ----------------------------------------------

    def _on_feedback(self, fb: P.Feedback) -> None:
        sent = self.send_times.get(fb.echo_wire_seq)
        if sent is not None:
            self.rtt.update((now_us() - sent - fb.hold_us) / 1000.0)
        self.last_feedback = fb
        params = self.policy.on_feedback((fb.c00, fb.c01, fb.c10, fb.c11), self.rtt.rtt_hat_ms, self.rtt.srtt_ms,
                                         fb.jitter_us / 1000.0, now_us())
        if params and self.builder:
            self.builder.configure(*params, flush_after_us=self.flush_after_us)

    def _on_nack(self, nack: P.Nack) -> None:
        now = now_us()
        owd_us = 1000 * (self.rtt.srtt_ms or DEFAULT_RTT_MS) / 2
        for seq in nack.media_seqs:
            self.nack_requests += 1
            orig = self.retx_buffer.get(seq)
            if orig is None:
                self.retx_unknown += 1
                continue
            if self.policy.deadline_guard and now + owd_us > orig.deadline_us:
                self.retx_dropped_late += 1
                continue
            self.retx_queue.append(P.MediaPacket(
                P.RETX, 0, orig.media_seq, orig.frame_id, orig.capture_ts, orig.deadline_ms, orig.payload,
                orig.flags, orig.depth, orig.block_id, orig.block_idx, orig.k, orig.n))
        if self.retx_queue:
            self._wake.set()

    def _prune(self, now: int) -> None:
        while self.sent_order and now - self.sent_order[0][0] > HISTORY_US:
            self.send_times.pop(self.sent_order.popleft()[1], None)
        while self.retx_order and now - self.retx_order[0][0] > HISTORY_US:
            self.retx_buffer.pop(self.retx_order.popleft()[1], None)

    # --- data path ----------------------------------------------------------------

    def _emit_frame(self) -> None:
        frame = self.source.next_frame()
        capture = now_us()
        if self.builder:
            self.queue.extend(self.builder.poll(capture))
        chunks = packetise(frame, self.stream.payload_size)
        cnt = len(chunks)
        for idx, chunk in enumerate(chunks):
            flags = (P.F_END_OF_FRAME if idx == cnt - 1 else 0) | (P.F_KEYFRAME if frame.keyframe else 0)
            pkt = P.MediaPacket(P.DATA, 0, self.media_seq, frame.frame_id, capture,
                                self.stream.deadline_ms, P.APP_HDR.pack(idx, cnt) + chunk, flags)
            self.queue.append(pkt)
            self.retx_buffer[pkt.media_seq] = pkt
            self.retx_order.append((capture, pkt.media_seq))
            if self.builder:
                self.queue.extend(self.builder.add(pkt, capture))
            self.media_seq += 1
        self.frames_sent += 1
        self.src_pkts += cnt
        self._prune(capture)
        self._wake.set()

    def _send(self, pkt: P.MediaPacket) -> None:
        now = now_us()
        pkt.wire_seq = self.wire_seq
        pkt.rtt_hint = P.rtt_hint_encode(self.rtt.rtt_hat_ms)
        self.wire_seq += 1
        data = pkt.encode()
        self.transport.sendto(data, self.dest)
        self.send_times[pkt.wire_seq] = now
        self.sent_order.append((now, pkt.wire_seq))
        name = P.TYPE_NAMES[pkt.ptype]
        self.pkts[name] += 1
        self.bytes[name] += len(data)

    async def _frame_loop(self) -> None:
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        n_frames = int(self.stream.duration_s * self.stream.fps)
        for i in range(n_frames):
            await sleep_until(t0 + i / self.stream.fps)
            if self.stop_requested:
                break
            self._emit_frame()

    def _pace_gap(self) -> float:
        """Seconds between packets: pacing_factor x (media rate incl. current FEC redundancy)."""
        redundancy = self.builder.n / self.builder.k if self.builder else 1.0
        return 1.0 / (self.stream.media_pps * redundancy * self.stream.pacing_factor)

    async def _pacer(self) -> None:
        """Send queued packets no faster than the pacing rate."""
        loop = asyncio.get_running_loop()
        next_t = loop.time()
        while True:
            if not self.queue and not self.retx_queue:
                self._wake.clear()
                await self._wake.wait()
                next_t = max(next_t, loop.time())
            await sleep_until(next_t)
            self._send(self.retx_queue.popleft() if self.retx_queue else self.queue.popleft())
            next_t += self._pace_gap()

    async def run(self) -> dict:
        self.transport, _ = await open_udp(lambda: self, self.bind)
        self.telemetry = await maybe_start("sender", self.telemetry_addr, self.snapshot, self._on_command)
        pacer = asyncio.create_task(self._pacer())
        try:
            await self._frame_loop()
            if self.builder:
                self.queue.extend(self.builder.flush())
                self._wake.set()
            while self.queue:
                await asyncio.sleep(0.01)
            # stay up long enough to answer NACKs for the last frames
            if self.policy.uses_arq:
                await asyncio.sleep(self.stream.deadline_ms / 1000 + 0.3)
                while self.retx_queue:
                    await asyncio.sleep(0.01)
        finally:
            pacer.cancel()
            self.transport.close()
            if self.telemetry is not None:
                self.telemetry.close()
        return self.summary()

    def _on_command(self, msg: dict) -> None:
        if msg.get("cmd") == "stop":
            self.stop_requested = True

    def snapshot(self) -> dict:
        trace = getattr(self.policy, "trace", None)
        return {
            "mode": self.mode.mode, "frames_sent": self.frames_sent, "src_pkts": self.src_pkts,
            "pkts": dict(self.pkts), "bytes": dict(self.bytes), "nack_requests": self.nack_requests,
            "retx_dropped_late": self.retx_dropped_late, "srtt_ms": self.rtt.srtt_ms,
            "rtt_hat_ms": self.rtt.rtt_hat_ms, "fec": list(self.policy.fec_params() or []),
            "controller": trace[-1] if trace else None, "bitrate_kbps": self.stream.bitrate_kbps,
        }

    def summary(self) -> dict:
        return {
            "role": "sender",
            "mode": self.mode.mode,
            "fec": list(self.policy.fec_params() or []),
            "frames_sent": self.frames_sent,
            "src_pkts": self.src_pkts,
            "duration_s": self.frames_sent / self.stream.fps,
            "pkts": dict(self.pkts),
            "bytes": dict(self.bytes),
            "rx": dict(self.rx),
            "nack_requests": self.nack_requests,
            "retx_dropped_late": self.retx_dropped_late,
            "retx_unknown": self.retx_unknown,
            "srtt_ms": self.rtt.srtt_ms,
            "rtt_hat_ms": self.rtt.rtt_hat_ms,
            "controller_trace": getattr(self.policy, "trace", []),
            "bad_datagrams": self.bad_datagrams,
        }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real-time stream sender")
    ap.add_argument("--dest", default="127.0.0.1:50000", help="receiver or proxy address host:port")
    ap.add_argument("--bind", default="127.0.0.1:0")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--out", help="write summary JSON here")
    add_dataclass_args(ap, StreamCfg)
    add_dataclass_args(ap, FecCfg, prefix="fec-")
    ap.add_argument("--telemetry", help="push live stats to / take commands from this host:port")
    ap.add_argument("--video-path", help="stream this video file (looped) instead of synthetic frames")
    args = ap.parse_args(argv)
    sender = Sender(dataclass_from_args(StreamCfg, args), ModeCfg(args.mode),
                    parse_addr(args.dest), parse_addr(args.bind), dataclass_from_args(FecCfg, args, "fec-"),
                    parse_addr(args.telemetry) if args.telemetry else None, args.video_path)
    summary = run(sender.run())
    text = json.dumps(summary, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
