"""Deadline-aware per-packet recovery decision (receiver side). Pure functions, no I/O.

For a missing source packet with playout deadline T, at time t, with RTT estimate
RTT^, safety margin mu, and an estimated time t_fec by which the parities of its
block should have arrived (None if FEC cannot help), the cheapest option that can
still meet T is chosen:

  fec_ok         = t_fec is known and t_fec + mu <= T
  nack_now_ok    = t + RTT^ + mu < T
  nack_later_ok  = t_fec + mu + RTT^ + mu < T     (NACK still possible after waiting for FEC)

  1. fec_ok and (nack_later_ok or not nack_now_ok)  -> WAIT for FEC (free); re-check at t_fec + mu
  2. fec_ok and nack_now_ok (only one of the two fits) -> FEC is free, so WAIT if it is reliable
         enough for the target (p_fec >= p_need = 1 - q*/eps) or at least as likely as ARQ;
         otherwise NACK
  3. nack_now_ok                                     -> NACK; re-check at t + RTT^ + mu
  4. otherwise                                       -> SKIP (conceal; never request late data)

The naive ARQ baseline (deadline_aware=False) always NACKs and re-checks after RTT^.
"""

from __future__ import annotations

from dataclasses import dataclass

WAIT_FEC = "wait_fec"
NACK = "nack"
SKIP = "skip"


@dataclass(frozen=True, slots=True)
class Decision:
    action: str
    check_at_us: int | None   # when to look at this packet again (None = never)
    reason: str


def decide(now_us: int, deadline_us: int, rtt_us: int, margin_us: int, fec_eta_us: int | None,
           arq: bool, deadline_aware: bool = True, p_fec: float = 1.0, p_arq: float = 1.0,
           p_need: float = 1.0) -> Decision:
    if arq and not deadline_aware:
        return Decision(NACK, now_us + rtt_us + margin_us, "naive arq")
    fec_ok = fec_eta_us is not None and fec_eta_us + margin_us <= deadline_us
    nack_now_ok = arq and now_us + rtt_us + margin_us < deadline_us
    nack_later_ok = fec_ok and arq and fec_eta_us + 2 * margin_us + rtt_us < deadline_us
    if fec_ok and (nack_later_ok or not nack_now_ok):
        return Decision(WAIT_FEC, fec_eta_us + margin_us,
                        "fec in time, nack still possible after" if nack_later_ok else "fec in time, nack too late")
    if fec_ok and nack_now_ok:
        if p_fec >= min(p_arq, p_need):
            return Decision(WAIT_FEC, fec_eta_us + margin_us, "fec reliable enough")
        return Decision(NACK, now_us + rtt_us + margin_us, "arq needed for reliability")
    if nack_now_ok:
        return Decision(NACK, now_us + rtt_us + margin_us, "nack in time")
    return Decision(SKIP, None, "neither fec nor arq can meet the deadline")


@dataclass(slots=True)
class SourceRef:
    """What the receiver remembers about a received source packet, to reason about its neighbours."""
    media_seq: int
    deadline_us: int
    frame_id: int
    frame_pkt_idx: int
    frame_pkt_cnt: int
    block_id: int = 0
    block_idx: int = 0
    depth: int = 1
    k: int = 0
    n: int = 0
    fec: bool = False


def infer_block(missing_seq: int, ref: SourceRef) -> tuple[int, int, int] | None:
    """(block_id, block_idx, last media_seq of the group) of a missing source packet,
    if it is in the same FEC group as ``ref``."""
    if not ref.fec:
        return None
    group, offset = ref.block_id >> 8, ref.block_id & 0xFF
    start = ref.media_seq - (ref.block_idx * ref.depth + offset)
    j = missing_seq - start
    if not 0 <= j < ref.k * ref.depth:
        return None
    return (group << 8) | (j % ref.depth), j // ref.depth, start + ref.k * ref.depth - 1


def estimate_deadline(missing_seq: int, prev: SourceRef | None, nxt: SourceRef, frame_interval_us: int) -> int:
    """Playout deadline of a missing packet, from its received neighbours.

    Exact when it shares a frame with either neighbour (known from the frame index/count
    in the payload header). Otherwise it lies in a wholly lost frame between them; assuming
    those frames have as many packets as prev's frame (constant bitrate), it belongs to lost
    frame number (missing_seq - first_lost) // packets_per_frame + 1 after prev's frame.
    """
    if missing_seq >= nxt.media_seq - nxt.frame_pkt_idx:
        return nxt.deadline_us
    if prev is not None:
        first_lost = prev.media_seq + (prev.frame_pkt_cnt - 1 - prev.frame_pkt_idx) + 1
        if missing_seq < first_lost:
            return prev.deadline_us
        offset = (missing_seq - first_lost) // max(1, prev.frame_pkt_cnt) + 1
        return min(prev.deadline_us + offset * frame_interval_us, nxt.deadline_us - frame_interval_us)
    return nxt.deadline_us - frame_interval_us
