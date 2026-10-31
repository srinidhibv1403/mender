"""Receiver: UDP socket -> FEC decoding, loss detection and recovery -> playout at capture + D.

Per arriving datagram:
  DATA    usable now; feeds the FEC decoder; a media_seq gap reveals missing packets
  PARITY  feeds the FEC decoder (may rebuild missing DATA -> "via fec")
  RETX    usable if it is not too late ("via arq"); otherwise counted as a late retransmission
Every missing packet goes through hfec.recovery.decide(): wait for FEC, send a NACK, or skip.
Every 100 ms a FEEDBACK packet reports loss-indicator transition counts and an RTT echo.

    python -m hfec.receiver --listen 127.0.0.1:50000 --mode fec_arq --out receiver.json --log packets.csv
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from dataclasses import dataclass

from . import protocol as P
from .clock import now_us, run
from .config import FecCfg
from .estimator import LossTracker
from .fec.block import BlockDecoder
from .metrics import VIA_ARQ, VIA_FEC, VIA_ORIG, ReceiverMetrics
from .net import Addr, open_udp, parse_addr
from .policy import make_policy
from .recovery import NACK, SKIP, WAIT_FEC, SourceRef, decide, estimate_deadline, infer_block

FEEDBACK_INTERVAL_S = 0.1
DEFAULT_RTT_MS = 100.0           # used until the sender's first rtt_hint arrives
PROCESSING_MARGIN_US = 5_000


class FrameState:
    __slots__ = ("capture_us", "deadline_us", "cnt", "got_ontime", "done")

    def __init__(self, capture_us: int, deadline_us: int, cnt: int) -> None:
        self.capture_us = capture_us
        self.deadline_us = deadline_us
        self.cnt = cnt
        self.got_ontime = 0
        self.done = False


@dataclass(slots=True)
class LossRecord:
    seq: int
    deadline_us: int
    detected_us: int
    block_id: int | None = None
    group_last_seq: int = 0
    k: int = 0
    n: int = 0
    depth: int = 1
    tries: int = 0
    waited: bool = False


class Receiver(asyncio.DatagramProtocol):
    def __init__(self, listen: Addr, mode: str = "plain", idle_timeout: float = 2.0,
                 max_runtime: float = 600.0) -> None:
        self.listen = listen
        self.policy = make_policy(mode, FecCfg())
        self.idle_timeout = idle_timeout
        self.max_runtime = max_runtime
        self.m = ReceiverMetrics()
        self.frames: dict[int, FrameState] = {}
        self.available: set[int] = set()   # media_seq values usable at the receiver
        self.decoder = BlockDecoder()
        self.loss_tracker = LossTracker()
        self.losses: dict[int, LossRecord] = {}
        self.decisions: Counter[str] = Counter()
        self.pending_nacks: list[int] = []
        self.nack_seq = 0
        self.report_seq = 0
        self.parity_received = 0
        self.highest_media = -1
        self.last_ref: SourceRef | None = None
        self.first_media: tuple[int, int] | None = None   # (media_seq, arrival) for the source rate
        self.frame_interval_us = 33_333
        self.rtt_ms = DEFAULT_RTT_MS
        self.loss_ewma = 0.0
        self.last_wire = (0, 0)            # (wire_seq, arrival) of the latest datagram, echoed for RTT
        self.first_rx_us: int | None = None
        self.last_rx_us = 0
        self.peer: Addr | None = None      # where feedback/NACKs go (sender or proxy)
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
        self.loss_tracker.on_wire(pkt.wire_seq)
        self.last_wire = (pkt.wire_seq, now)
        if pkt.rtt_hint:
            self.rtt_ms = 2.0 * pkt.rtt_hint

        if pkt.ptype == P.DATA:
            self.m.on_original_transit(now, pkt.capture_ts)
            self._source_available(pkt, now, VIA_ORIG)
            self._detect_gaps(pkt, now)
            recovered = self.decoder.add_source(pkt, now)
        elif pkt.ptype == P.PARITY:
            self.parity_received += 1
            recovered = self.decoder.add_parity(pkt, now)
        else:   # RETX
            if pkt.media_seq in self.available:
                self.m.dup_retx += 1
                return
            if not self._source_available(pkt, now, VIA_ARQ):
                self.m.late_retx += 1
            recovered = self.decoder.add_source(pkt, now)
        for rec in recovered:
            self._source_available(rec, now, VIA_FEC)

    def error_received(self, exc: Exception) -> None:
        pass

    # --- availability and playout -------------------------------------------------

    def _source_available(self, pkt: P.MediaPacket, now: int, via: str) -> bool:
        """Mark a source packet usable; returns True if it made its deadline."""
        if pkt.media_seq in self.available:
            self.m.duplicates += 1
            return False
        self.available.add(pkt.media_seq)
        self.losses.pop(pkt.media_seq, None)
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
        return ontime

    def _playout(self, fs: FrameState) -> None:
        """Called at the frame's playout deadline: the frame is on time iff it is complete."""
        if fs.done:
            return
        fs.done = True
        if fs.got_ontime == fs.cnt:
            self.m.frames_ontime += 1
        else:
            self.m.frames_incomplete += 1

    # --- loss detection and recovery ----------------------------------------------

    def _detect_gaps(self, pkt: P.MediaPacket, now: int) -> None:
        idx, cnt = P.APP_HDR.unpack_from(pkt.payload)
        ref = SourceRef(pkt.media_seq, pkt.deadline_us, pkt.frame_id, idx, cnt, pkt.block_id,
                        pkt.block_idx, pkt.depth, pkt.k, pkt.n, bool(pkt.flags & P.F_FEC))
        if self.first_media is None:
            self.first_media = (pkt.media_seq, now)
        prev = self.last_ref
        if pkt.media_seq <= self.highest_media:
            return                                   # reordered or recovered earlier: nothing new
        if prev is not None and pkt.frame_id > prev.frame_id:
            est = (pkt.deadline_us - prev.deadline_us) / (pkt.frame_id - prev.frame_id)
            self.frame_interval_us = int(0.9 * self.frame_interval_us + 0.1 * est)
        for seq in range(self.highest_media + 1, pkt.media_seq):
            if seq not in self.available and self.highest_media >= 0:
                self._on_missing(seq, prev, ref, now)
        self.highest_media = pkt.media_seq
        self.last_ref = ref

    def _on_missing(self, seq: int, prev: SourceRef | None, nxt: SourceRef, now: int) -> None:
        rec = LossRecord(seq, estimate_deadline(seq, prev, nxt, self.frame_interval_us), now)
        for ref in (nxt, prev):
            info = infer_block(seq, ref) if ref is not None else None
            if info:
                rec.block_id, _, rec.group_last_seq = info
                rec.k, rec.n, rec.depth = ref.k, ref.n, ref.depth
                break
        self.losses[seq] = rec
        self._evaluate(rec, now)

    def _source_rate(self, now: int) -> float:
        """Observed source packets per second."""
        if self.first_media is None or now <= self.first_media[1]:
            return 1000.0
        return max(1.0, (self.highest_media - self.first_media[0]) / ((now - self.first_media[1]) / 1e6))

    def _fec_eta(self, rec: LossRecord, now: int) -> int | None:
        """When the last parity of the packet's block should have arrived, or None if FEC cannot help."""
        if rec.block_id is None or rec.waited or rec.n <= rec.k:
            return None
        if self.decoder.missing(rec.block_id) is not None:
            return None                              # parities already in and the block still not decodable
        lost_in_block = sum(1 for r in self.losses.values() if r.block_id == rec.block_id)
        if lost_in_block > rec.n - rec.k:
            return None
        rate = self._source_rate(now)
        remaining = max(0, rec.group_last_seq - self.highest_media)
        return int(now + (remaining + (rec.n - rec.k) * rec.depth) / rate * 1e6)

    def _evaluate(self, rec: LossRecord, now: int) -> None:
        if rec.seq in self.available:
            self.losses.pop(rec.seq, None)
            return
        fec_eta = self._fec_eta(rec, now)
        arq = self.policy.uses_arq and rec.tries < self.policy.max_nack_tries
        # stage-4 success estimates; stage 5 replaces them with the Gilbert-Elliott model
        lost_in_block = sum(1 for r in self.losses.values() if r.block_id == rec.block_id) if fec_eta else 0
        p_fec = max(0.0, 1.0 - self.loss_ewma * lost_in_block)
        p_arq = 1.0 - self.loss_ewma
        d = decide(now, rec.deadline_us, int(self.rtt_ms * 1000), PROCESSING_MARGIN_US + int(2 * self.m.jitter_us),
                   fec_eta, arq, self.policy.deadline_aware, p_fec, p_arq)
        self.decisions[d.action] += 1
        if d.action == SKIP:
            self.losses.pop(rec.seq, None)
            return
        if d.action == NACK:
            rec.tries += 1
            self._queue_nack(rec.seq)
        elif d.action == WAIT_FEC:
            rec.waited = True
        asyncio.get_running_loop().call_at(d.check_at_us / 1e6, self._recheck, rec.seq)

    def _recheck(self, seq: int) -> None:
        rec = self.losses.get(seq)
        if rec is not None:
            self._evaluate(rec, now_us())

    def _queue_nack(self, seq: int) -> None:
        if not self.pending_nacks:
            asyncio.get_running_loop().call_soon(self._flush_nacks)
        self.pending_nacks.append(seq)

    def _flush_nacks(self) -> None:
        seqs, self.pending_nacks = self.pending_nacks, []
        if not seqs or self.peer is None:
            return
        for i in range(0, len(seqs), 64):
            chunk = seqs[i:i + 64]
            self.transport.sendto(P.Nack(self.nack_seq, chunk).encode(), self.peer)
            self.nack_seq += 1
            self.m.nacks_sent += 1
            self.m.nack_requests += len(chunk)

    # --- feedback -----------------------------------------------------------------

    def _send_feedback(self, now: int) -> None:
        expected, received, c = self.loss_tracker.take()
        if expected:
            self.loss_ewma = 0.8 * self.loss_ewma + 0.2 * (1 - received / expected)
        if self.peer is None:
            return
        wire, arrival = self.last_wire
        fb = P.Feedback(self.report_seq, max(0, self.loss_tracker.highest), expected, received, *c,
                        echo_wire_seq=wire, hold_us=now - arrival, jitter_us=int(self.m.jitter_us))
        self.transport.sendto(fb.encode(), self.peer)
        self.report_seq += 1

    # --- lifecycle ----------------------------------------------------------------

    async def run(self) -> dict:
        self.transport, _ = await open_udp(lambda: self, self.listen)
        port = self.transport.get_extra_info("sockname")[1]
        print(f"READY {port}", flush=True)
        loop = asyncio.get_running_loop()
        start = now_us()
        next_fb = loop.time() + FEEDBACK_INTERVAL_S
        try:
            while True:
                await asyncio.sleep(max(0.0, next_fb - loop.time()))
                next_fb += FEEDBACK_INTERVAL_S
                now = now_us()
                self._send_feedback(now)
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
        return {"role": "receiver", "mode": self.policy.name, "bad_datagrams": self.bad_datagrams,
                "parity_received": self.parity_received, "decode_failures": self.decoder.decode_failures,
                "decisions": dict(self.decisions), "reordered_wire": self.loss_tracker.reordered,
                **self.m.summary()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real-time stream receiver")
    ap.add_argument("--listen", default="127.0.0.1:50000")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--idle-timeout", type=float, default=2.0,
                    help="stop after this many seconds without packets")
    ap.add_argument("--max-runtime", type=float, default=600.0)
    ap.add_argument("--out", help="write summary JSON here")
    ap.add_argument("--log", help="write per-packet CSV here")
    args = ap.parse_args(argv)
    rx = Receiver(parse_addr(args.listen), args.mode, args.idle_timeout, args.max_runtime)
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
