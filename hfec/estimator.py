"""Online estimators.

RttEstimator      Jacobson/Karels smoothed RTT (RFC 6298 gains) used for NACK deadline checks.
LossTracker       receiver side: turns arriving wire_seq numbers into the per-interval counts
                  of loss-indicator transitions (c00, c01, c10, c11) carried in FEEDBACK.
                  These are the sufficient statistics of a two-state Markov loss chain,
                  consumed by the Gilbert-Elliott estimator (stage 5).
"""

from __future__ import annotations


class RttEstimator:
    ALPHA = 1 / 8
    BETA = 1 / 4

    def __init__(self) -> None:
        self.srtt_ms: float | None = None
        self.rttvar_ms = 0.0
        self.samples = 0

    def update(self, sample_ms: float) -> None:
        if sample_ms < 0:
            return
        if self.srtt_ms is None:
            self.srtt_ms = sample_ms
            self.rttvar_ms = sample_ms / 2
        else:
            self.rttvar_ms = (1 - self.BETA) * self.rttvar_ms + self.BETA * abs(self.srtt_ms - sample_ms)
            self.srtt_ms = (1 - self.ALPHA) * self.srtt_ms + self.ALPHA * sample_ms
        self.samples += 1

    @property
    def rtt_hat_ms(self) -> float | None:
        """Conservative RTT for deadline checks: SRTT + 4 RTTVAR."""
        if self.srtt_ms is None:
            return None
        return self.srtt_ms + 4 * self.rttvar_ms


class LossTracker:
    """Loss indicator x_s (1 = wire_seq s lost) and its transition counts.

    Sequence numbers more than ``reorder_slack`` below the highest one seen are
    final: a late arrival beyond that is treated as lost (and counted as reordered).
    """

    def __init__(self, reorder_slack: int = 3) -> None:
        self.slack = reorder_slack
        self.highest = -1
        self.received: set[int] = set()
        self.frontier = 0          # next wire_seq to finalise
        self.prev: int | None = None
        self.counts = [0, 0, 0, 0]   # c00, c01, c10, c11 since the last take()
        self.expected = 0
        self.got = 0
        self.reordered = 0

    def on_wire(self, wire_seq: int) -> None:
        if wire_seq < self.frontier:
            self.reordered += 1
            return
        self.received.add(wire_seq)
        if wire_seq > self.highest:
            self.highest = wire_seq

    def _finalise(self, upto: int) -> None:
        for s in range(self.frontier, upto + 1):
            x = 0 if s in self.received else 1
            self.received.discard(s)
            self.expected += 1
            self.got += 1 - x
            if self.prev is not None:
                self.counts[2 * self.prev + x] += 1
            self.prev = x
        self.frontier = max(self.frontier, upto + 1)

    def take(self, final: bool = False) -> tuple[int, int, list[int]]:
        """Finalise what is safe, return (expected, received, [c00, c01, c10, c11]) and reset."""
        self._finalise(self.highest if final else self.highest - self.slack)
        out = (self.expected, self.got, self.counts)
        self.expected = self.got = 0
        self.counts = [0, 0, 0, 0]
        return out
