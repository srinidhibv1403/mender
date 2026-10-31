"""FEC/ARQ controller: picks (k, n, depth) for the current channel, RTT and deadline.  Report Ch 7.

    minimise   O(k, n, d) = (n-k)/k + expected retransmissions per source packet
    subject to q(k, n, d) <= q*                       (residual loss after FEC and ARQ)
               OWD + tau_fec(n, d) + mu <= D          (FEC must finish before the deadline)
               O <= O_max

over k in {4, 6, 8, 10, 12, 16}, n - k in {0..8}, d in {1, 2, 4, 8} (plus "no FEC", n = k).
If no candidate meets q*, the one with the lowest q is used. Formulas: hfec/model.py.

Nothing here hard-codes an RTT threshold: when RTT << D, many ARQ attempts fit, q* is met
with n = k and FEC is off; as RTT approaches D the attempts vanish and FEC takes over, with
the depth growing with the burst length. A Bolot-style controller is the same optimiser fed a
Bernoulli (loss-rate-only) channel, with d = 1 and no ARQ.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import model as M

KS = (4, 6, 8, 10, 12, 16)
MAX_PARITY = 8
DEPTHS = (1, 2, 4, 8)


@dataclass(frozen=True)
class Choice:
    k: int
    n: int
    depth: int
    arq_attempts: int
    residual: float
    overhead: float
    tau_fec_ms: float
    delay_ok: bool

    def same_code(self, other: "Choice | None") -> bool:
        return other is not None and (self.k, self.n, self.depth) == (other.k, other.n, other.depth)

    def as_dict(self) -> dict:
        return asdict(self)


class FecController:
    def __init__(self, deadline_ms: float, src_pps: float, target: float = 0.005, use_arq: bool = True,
                 depths: tuple[int, ...] = DEPTHS, ks: tuple[int, ...] = KS, max_parity: int = MAX_PARITY,
                 max_overhead: float = 1.0, hysteresis: float = 0.1) -> None:
        self.deadline_ms = deadline_ms
        self.src_pps = src_pps
        self.target = target
        self.use_arq = use_arq
        self.depths = depths
        self.ks = ks
        self.max_parity = max_parity
        self.max_overhead = max_overhead
        self.hysteresis = hysteresis
        self.current: Choice | None = None

    def evaluate(self, ge: M.GE, rtt_ms: float, owd_ms: float, margin_ms: float) -> list[Choice]:
        """All candidates with their predicted residual loss, overhead and delay feasibility."""
        n_max = max(self.ks) + self.max_parity
        eps = ge.loss
        # "no FEC" (n = k): a single candidate, written as (1, 1, 1)
        out = [self._candidate(ge, eps, 1, 1, 1, M.residual_table(M.loss_count_dists(ge, 1)),
                               rtt_ms, owd_ms, margin_ms)]
        for d in self.depths:
            tab = M.residual_table(M.loss_count_dists(ge, n_max, d))
            for k in self.ks:
                for m in range(1, self.max_parity + 1):
                    out.append(self._candidate(ge, eps, k, k + m, d, tab, rtt_ms, owd_ms, margin_ms))
        return out

    def _candidate(self, ge, eps, k, n, d, tab, rtt_ms, owd_ms, margin_ms) -> Choice:
        qf = tab[n][n - k + 1]
        if n > k:
            tau = 1000.0 * n * d / self.src_pps
            delay_ok = owd_ms + tau + margin_ms <= self.deadline_ms
        else:
            tau = 2000.0 / self.src_pps     # loss detection: about two packet times
            delay_ok = True
        m = M.arq_attempts(self.deadline_ms, owd_ms, tau, rtt_ms, margin_ms) if self.use_arq else 0
        wire_pps = self.src_pps * n / k
        rho = M.cond_loss(ge, round(rtt_ms / 1000.0 * wire_pps))
        return Choice(k, n, d, m, M.hybrid_residual(qf, rho, eps, m),
                      M.hybrid_overhead(k, n, qf, rho, eps, m), tau, delay_ok)

    def choose(self, ge: M.GE, rtt_ms: float, owd_ms: float, margin_ms: float) -> Choice:
        cands = [c for c in self.evaluate(ge, rtt_ms, owd_ms, margin_ms) if c.delay_ok]
        good = [c for c in cands if c.residual <= self.target and c.overhead <= self.max_overhead]
        if good:
            best = min(good, key=lambda c: (c.overhead, c.tau_fec_ms))
        else:
            capped = [c for c in cands if c.overhead <= self.max_overhead] or cands
            best = min(capped, key=lambda c: (c.residual, c.overhead))
        # hysteresis: keep the current code while it still meets the target and is not clearly worse
        cur = next((c for c in cands if c.same_code(self.current)), None)
        if cur is not None and not best.same_code(cur):
            if cur.residual <= self.target and cur.overhead <= self.max_overhead \
                    and best.overhead > (1 - self.hysteresis) * cur.overhead:
                best = cur
            elif not good and cur.residual <= best.residual * (1 + self.hysteresis):
                best = cur
        self.current = best
        return best
