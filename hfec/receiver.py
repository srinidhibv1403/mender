"""Receiver: UDP socket -> FEC decoding, loss detection and recovery -> playout at capture + D.

Per arriving datagram:
  DATA    usable now; feeds the FEC decoder; a media_seq gap reveals missing packets
  PARITY  feeds the FEC decoder (may rebuild missing DATA -> "via fec")
  RETX    usable if it is not too late ("via arq"); otherwise counted as a late retransmission
Every missing packet goes through hfec.recovery.decide(): wait for FEC, send a NACK, or skip.
Minimal NACK set: a block that lost L sources but has m parities (or that, once its parities are
in, still lacks s symbols) only needs L - m (or s) retransmissions; FEC rebuilds the rest. So a
missing packet is NACKed only while the retransmissions already in flight do not cover the
shortfall; otherwise it waits for FEC. Success probabilities for decide() come from the receiver's
own Gilbert-Elliott estimate (same transition counts it reports to the sender).
Tail losses: a frame's packet count is in each payload header, so the last packets of a frame
can be declared missing before the next frame reveals the gap (~1 frame interval later). To
avoid false alarms when the sender's pacer is merely backed up, a tail packet is declared lost
only when the wire shows it: datagrams sent after the frame's last received packet have
arrived and the wire_seq numbers in between have gaps (the path is FIFO). Otherwise the check
is repeated a little later.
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
from .estimator import GilbertEstimator, LossTracker
from .model import cond_loss, loss_count_dists, p_at_most
from .fec.block import BlockDecoder
from .metrics import VIA_ARQ, VIA_FEC, VIA_ORIG, ReceiverMetrics
from .net import Addr, open_udp, parse_addr
from .policy import make_policy
from .recovery import NACK, SKIP, WAIT_FEC, SourceRef, decide, estimate_deadline, infer_block

FEEDBACK_INTERVAL_S = 0.1
DEFAULT_RTT_MS = 100.0           # used until the sender's first rtt_hint arrives
PROCESSING_MARGIN_US = 5_000
MAX_FEC_WAITS = 3
TAIL_GUARD_US = 3_000
TAIL_CHECKS = 4
RECENT_WIRE = 4096
LOSS_RECORD_TTL_US = 5_000_000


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
    waits: int = 0
    nack_until: int = 0      # when the retransmission of the latest NACK is expected
    skipped: bool = False    # kept (until it expires) so the block's shortfall stays correct


class Receiver(asyncio.DatagramProtocol):
    def __init__(self, listen: Addr, mode: str = "plain", idle_timeout: float = 2.0,
                 max_runtime: float = 600.0, target_loss: float = FecCfg.target_loss) -> None:
        self.listen = listen
        self.policy = make_policy(mode, FecCfg())
        self.target_loss = target_loss
        self.idle_timeout = idle_timeout
        self.max_runtime = max_runtime
        self.m = ReceiverMetrics()
        self.frames: dict[int, FrameState] = {}
        self.available: set[int] = set()   # media_seq values usable at the receiver
        self.avail_via: dict[int, str] = {}  # how each became usable (orig / fec / arq)
        self.recent_wire: set[int] = set()    # wire_seq numbers received recently (tail-loss evidence)
        self.decoder = BlockDecoder()
        self.loss_tracker = LossTracker()
        self.losses: dict[int, LossRecord] = {}
        self.decisions: Counter[str] = Counter()
        self.skip_kind: Counter[str] = Counter()   # when the SKIP happened (report: why packets were lost)
        self.pending_nacks: list[int] = []
        self.nack_seq = 0
        self.report_seq = 0
        self.parity_received = 0
        self.highest_media = -1
        self.last_ref: SourceRef | None = None
        self.first_media: tuple[int, int] | None = None   # (media_seq, arrival) for the source rate
        self.frame_interval_us = 33_333
        self.rtt_ms = DEFAULT_RTT_MS
        self.ge_est = GilbertEstimator()
        self.first_wire: tuple[int, int] | None = None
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
        self.recent_wire.add(pkt.wire_seq)
        self.recent_wire.discard(pkt.wire_seq - RECENT_WIRE)
        self.last_wire = (pkt.wire_seq, now)
        if self.first_wire is None:
            self.first_wire = (pkt.wire_seq, now)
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
                self.m.dup_retx_by_via[self.avail_via[pkt.media_seq]] += 1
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
        self.avail_via[pkt.media_seq] = via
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
            if seq not in self.available and seq not in self.losses and self.highest_media >= 0:
                self._on_missing(seq, prev, ref, now)
        self.highest_media = pkt.media_seq
        self.last_ref = ref
        if idx < cnt - 1:   # frame not complete yet: watch for its tail
            self._schedule_tail_check(ref, pkt.wire_seq, pkt.media_seq + cnt - 1 - idx, now, 0)

    def _schedule_tail_check(self, ref: SourceRef, ref_wire: int, last_seq: int, now: int, attempt: int) -> None:
        due = now + (last_seq - ref.media_seq) / self._wire_rate(now) * 1e6 + TAIL_GUARD_US
        asyncio.get_running_loop().call_at(due / 1e6, self._tail_check, ref, ref_wire, last_seq, attempt)

    def _tail_check(self, ref: SourceRef, ref_wire: int, last_seq: int, attempt: int) -> None:
        now = now_us()
        missing = [s for s in range(ref.media_seq + 1, last_seq + 1)
                   if s not in self.available and s not in self.losses]
        if not missing or self.highest_media > ref.media_seq:
            return                       # complete, or a later packet arrived and gap detection took over
        top = self.loss_tracker.highest
        wire_gaps = sum(1 for w in range(ref_wire + 1, top) if w not in self.recent_wire)
        # FIFO path: the tail packets were sent right after ref, so only gaps after ref can be them
        for seq in missing[:wire_gaps]:
            self._on_missing(seq, ref, ref, now)
        if len(missing) > wire_gaps and attempt + 1 < TAIL_CHECKS:
            self._schedule_tail_check(ref, ref_wire, last_seq, now, attempt + 1)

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

    def _wire_rate(self, now: int) -> float:
        if self.first_wire is None or now <= self.first_wire[1]:
            return 1000.0
        return max(1.0, (self.loss_tracker.highest - self.first_wire[0]) / ((now - self.first_wire[1]) / 1e6))

    def _fec_plan(self, rec: LossRecord, now: int, rho: float) -> tuple[int | None, float]:
        """(time FEC can rebuild ``rec``, probability it does), or (None, 0) if ``rec`` must be NACKed/skipped.

        Implements the minimal NACK set: FEC is credited with the block's parities plus the
        retransmissions already in flight; only a shortfall beyond that makes this packet NACK.
        """
        if rec.block_id is None or rec.n <= rec.k or rec.waits >= MAX_FEC_WAITS:
            return None, 0.0
        block = [r for r in self.losses.values() if r.block_id == rec.block_id]
        inflight = [r for r in block if r is not rec and r.nack_until > now]
        inflight_eta = max((r.nack_until for r in inflight), default=0)
        p_inflight = (1.0 - rho) ** len(inflight)
        if self.decoder.missing(rec.block_id) is not None:
            # parities are in: the block lacks k - have symbols; only in-flight retransmissions can help
            shortfall = rec.k - self.decoder.symbol_count(rec.block_id)
            if not inflight or shortfall > len(inflight):
                return None, 0.0
            return inflight_eta, p_inflight
        m = rec.n - rec.k
        if len(block) - m > len(inflight):
            return None, 0.0
        rate = self._source_rate(now)
        remaining = max(0, rec.group_last_seq - self.highest_media)
        parity_eta = int(now + (remaining + m * rec.depth) / rate * 1e6)
        # still-unseen members of this block: its remaining sources and the m parities
        unseen = -(-remaining // rec.depth) + m
        tolerable = m - len(block) + len(inflight)
        p_fec = p_at_most(loss_count_dists(self.ge_est.ge(), unseen, rec.depth), unseen, tolerable) * p_inflight
        return max(parity_eta, inflight_eta), p_fec

    def _evaluate(self, rec: LossRecord, now: int) -> None:
        if rec.seq in self.available:
            self.losses.pop(rec.seq, None)
            return
        ge = self.ge_est.ge()
        rho = cond_loss(ge, round(self.rtt_ms / 1000 * self._wire_rate(now)))
        fec_eta, p_fec = self._fec_plan(rec, now, rho)
        arq = self.policy.uses_arq and rec.tries < self.policy.max_nack_tries
        eps = ge.loss
        p_need = 1.0 - self.target_loss / eps if eps > self.target_loss else 0.0
        d = decide(now, rec.deadline_us, int(self.rtt_ms * 1000), PROCESSING_MARGIN_US + int(2 * self.m.jitter_us),
                   fec_eta, arq, self.policy.deadline_aware, p_fec, 1.0 - rho, p_need)
        self.decisions[d.action] += 1
        if d.action == SKIP:
            rec.skipped = True
            self.skip_kind["after_nack" if rec.tries else "after_fec_wait" if rec.waits else "at_detection"] += 1
            return
        check_at = d.check_at_us
        if d.action == NACK:
            # retransmissions of one batch leave the sender's pacer one after another
            check_at += int(len(self.pending_nacks) / self._wire_rate(now) * 1e6)
            rec.tries += 1
            rec.nack_until = check_at
            self._queue_nack(rec.seq)
        elif d.action == WAIT_FEC:
            rec.waits += 1
        asyncio.get_running_loop().call_at(check_at / 1e6, self._recheck, rec.seq)

    def _recheck(self, seq: int) -> None:
        rec = self.losses.get(seq)
        if rec is not None and not rec.skipped:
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
        self.ge_est.update(c)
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
                for seq in [s for s, r in self.losses.items() if now - r.detected_us > LOSS_RECORD_TTL_US]:
                    del self.losses[seq]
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
                "decisions": dict(self.decisions), "skip_kind": dict(self.skip_kind), "reordered_wire": self.loss_tracker.reordered,
                **self.m.summary()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real-time stream receiver")
    ap.add_argument("--listen", default="127.0.0.1:50000")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--idle-timeout", type=float, default=2.0,
                    help="stop after this many seconds without packets")
    ap.add_argument("--max-runtime", type=float, default=600.0)
    ap.add_argument("--target-loss", type=float, default=FecCfg.target_loss)
    ap.add_argument("--out", help="write summary JSON here")
    ap.add_argument("--log", help="write per-packet CSV here")
    args = ap.parse_args(argv)
    rx = Receiver(parse_addr(args.listen), args.mode, args.idle_timeout, args.max_runtime, args.target_loss)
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
