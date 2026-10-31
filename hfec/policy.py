"""Recovery policies: one object per mode decides FEC parameters (sender) and whether to use ARQ.

Sender side:   fec_params() -> current (k, n, depth); deadline_guard -> drop NACKed packets
                whose deadline has passed instead of retransmitting them.
Receiver side: uses_arq / deadline_aware / max_nack_tries drive hfec.recovery.decide().

Adaptive policies (BolotFec, HybridAdaptive and its ablations) re-run the FEC controller on
receiver feedback: on_feedback() returns new (k, n, depth) when the controller changes its mind.
"""

from __future__ import annotations

from .config import FecCfg, StreamCfg
from .controller import DEPTHS, FecController
from .estimator import GilbertEstimator

DEFAULT_RTT_MS = 100.0
PROCESSING_MARGIN_MS = 5.0   # mu, as in the receiver (delay variation is inside RTT^)


class Policy:
    name = "base"
    uses_fec = False
    uses_arq = False
    deadline_aware = True     # receiver only NACKs when the retransmission can arrive in time
    deadline_guard = True     # sender drops requests for packets already past their deadline
    max_nack_tries = 5

    def fec_params(self) -> tuple[int, int, int] | None:
        """Current (k, n, depth), or None when FEC is off."""
        return None

    def on_feedback(self, counts, rtt_hat_ms: float | None, srtt_ms: float | None, jitter_ms: float,
                    now_us: int) -> tuple[int, int, int] | None:
        """Sender hook for every FEEDBACK; adaptive policies return new FEC parameters."""
        return None


class PlainUdp(Policy):
    name = "plain"


class FixedFec(Policy):
    """Fixed (k, n) block code with fixed interleaving depth, no retransmissions (UDPspeeder/SRT-like)."""

    name = "fixed_fec"
    uses_fec = True

    def __init__(self, fec: FecCfg) -> None:
        self.fec = fec

    def fec_params(self) -> tuple[int, int, int]:
        return self.fec.k, self.fec.n, self.fec.depth


class ArqOnly(Policy):
    """Naive NACK-based ARQ without deadline checks (ffrdp-like baseline): up to 3 requests per packet."""

    name = "arq"
    uses_arq = True
    deadline_aware = False
    deadline_guard = False
    max_nack_tries = 3


class ArqDeadline(Policy):
    """Deadline-aware ARQ without FEC (SRT-like; ablation): NACK only if the retransmission can make it."""

    name = "arq_dl"
    uses_arq = True


class FecArq(FixedFec):
    """Fixed FEC plus deadline-aware NACKs, no adaptation (ablation: hybrid without the controller)."""

    name = "fec_arq"
    uses_arq = True


class AdaptiveFec(Policy):
    """FEC sized by the controller from an online channel estimate."""

    uses_fec = True
    burst_aware = True
    depths = DEPTHS

    def __init__(self, fec: FecCfg, stream: StreamCfg) -> None:
        self.cfg = fec
        self.params = (fec.k, fec.n, fec.depth)
        self.estimator = GilbertEstimator(fec.est_decay)
        self.controller = FecController(stream.deadline_ms, stream.media_pps, fec.target_loss,
                                        use_arq=self.uses_arq, depths=self.depths)
        self.last_update_us = 0
        self.trace: list[dict] = []

    def fec_params(self) -> tuple[int, int, int]:
        return self.params

    def on_feedback(self, counts, rtt_hat_ms, srtt_ms, jitter_ms, now_us):
        self.estimator.update(counts)
        if self.estimator.observed < self.cfg.warmup_pkts or now_us - self.last_update_us < self.cfg.update_ms * 1000:
            return None
        self.last_update_us = now_us
        ge = self.estimator.ge() if self.burst_aware else self.estimator.bernoulli()
        rtt = rtt_hat_ms or DEFAULT_RTT_MS
        owd = (srtt_ms or DEFAULT_RTT_MS) / 2
        margin = PROCESSING_MARGIN_MS
        ch = self.controller.choose(ge, rtt, owd, margin)
        self.trace.append({"t_us": now_us, "p": ge.p, "r": ge.r, "loss_est": ge.loss, "burst_est": ge.burst_len,
                           "rtt_ms": rtt, "owd_ms": owd, "margin_ms": margin, **ch.as_dict()})
        new = (ch.k, ch.n, ch.depth)
        changed = new != self.params
        self.params = new
        return new if changed else None


class HybridAdaptive(AdaptiveFec):
    """Ours: burst-aware adaptive FEC + interleaving + deadline-aware ARQ, balanced by the model."""

    name = "hybrid"
    uses_arq = True


class BolotFec(AdaptiveFec):
    """Loss-rate-only adaptive FEC (Bolot et al. style): Bernoulli model, no interleaving, no ARQ."""

    name = "bolot"
    burst_aware = False
    depths = (1,)


class HybridNoBurst(HybridAdaptive):
    """Ablation: hybrid that only sees the loss rate (Bernoulli model)."""

    name = "hybrid_noburst"
    burst_aware = False


class HybridNoInterleave(HybridAdaptive):
    """Ablation: hybrid restricted to depth 1."""

    name = "hybrid_nointerleave"
    depths = (1,)


ADAPTIVE = {p.name: p for p in (HybridAdaptive, BolotFec, HybridNoBurst, HybridNoInterleave)}


def make_policy(mode: str, fec: FecCfg, stream: StreamCfg | None = None) -> Policy:
    if mode in ADAPTIVE:
        return ADAPTIVE[mode](fec, stream or StreamCfg())
    if mode == "plain":
        return PlainUdp()
    if mode == "fixed_fec":
        return FixedFec(fec)
    if mode == "arq":
        return ArqOnly()
    if mode == "arq_dl":
        return ArqDeadline()
    if mode == "fec_arq":
        return FecArq(fec)
    raise NotImplementedError(f"mode {mode!r} is implemented in a later stage")
