"""Analytical model of FEC + ARQ under Gilbert-Elliott (burst) loss.  Report Ch 7.

Channel  GE(p, r, h_G, h_B): states G/B, P(G->B) = p, P(B->G) = r, loss probability h_s in state s.
         pi_B = p / (p + r),  eps = pi_G h_G + pi_B h_B,  mean burst 1/r (simplified Gilbert).
         d-step transition matrix  P^d = Pi + lam^d (I - Pi),  lam = 1 - p - r.
         A memoryless (Bernoulli eps) channel is GE(p = eps, r = 1 - eps): lam = 0.

Block    k source + (n - k) parity packets of an MDS code, consecutive members d wire
         slots apart (interleaving depth d). The block decodes iff at most n - k are lost.
         P_n(j) = P(j of n members lost) by the forward recursion
             f_s(m+1, j) = sum_u f_u(m, .) P^d[u, s] (h_s [j-1] + (1 - h_s) [j]),
         and the residual loss per source packet after FEC (systematic code) is
             q_fec = (1/k) sum_{j > n-k} P_n(j) j (k/n) = (1/n) sum_{j > n-k} j P_n(j).

ARQ      A retransmission leaves ~RTT after the loss, i.e. Delta = RTT x wire rate slots later;
         its loss probability is rho = P(loss at t+Delta | loss at t). With m attempts that fit
         in the deadline the residual is  q = q_fec rho eps^(m-1)  (q = q_fec if m = 0) and the
         overhead  O = (n-k)/k + q_fec (1 + rho + rho eps + ... , m terms).

Delay    The block (group) spans n d source-packet times: tau_fec = n d / R. FEC is usable only
         if OWD + tau_fec + mu <= D. RTT here is the conservative RTT^ = SRTT + 4 RTTVAR, so the
         margin mu only covers processing (5 ms). ARQ attempts after waiting tau_w for FEC:
             m = floor((D - OWD - tau_w - mu) / (RTT + mu)).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GE:
    p: float
    r: float
    h_g: float = 0.0
    h_b: float = 1.0

    @classmethod
    def bernoulli(cls, eps: float) -> "GE":
        return cls(p=eps, r=1.0 - eps)

    @classmethod
    def from_loss_burst(cls, eps: float, burst_len: float) -> "GE":
        r = 1.0 / burst_len
        return cls(p=eps * r / (1.0 - eps), r=r)

    @property
    def pi_b(self) -> float:
        s = self.p + self.r
        return self.p / s if s > 0 else 0.0

    @property
    def loss(self) -> float:
        return (1 - self.pi_b) * self.h_g + self.pi_b * self.h_b

    @property
    def burst_len(self) -> float:
        return 1.0 / self.r if self.r > 0 else math.inf


def step_matrix(ge: GE, d: int) -> np.ndarray:
    """d-step transition matrix [[GG, GB], [BG, BB]]."""
    pb = ge.pi_b
    pg = 1 - pb
    lam = (1 - ge.p - ge.r) ** d
    return np.array([[pg + lam * pb, pb - lam * pb],
                     [pg - lam * pg, pb + lam * pg]])


def loss_count_dists(ge: GE, n_max: int, d: int = 1) -> np.ndarray:
    """Row n (0..n_max) = distribution of the number of losses among n block members d slots apart."""
    P = step_matrix(ge, d)
    h = np.array([ge.h_g, ge.h_b])
    out = np.zeros((n_max + 1, n_max + 1))
    out[0, 0] = 1.0
    pi = np.array([1 - ge.pi_b, ge.pi_b])
    f = np.zeros((2, n_max + 1))          # f[s, j]: state of the last member, j losses so far
    for m in range(1, n_max + 1):
        prior = pi[:, None] * out[0][None, :] if m == 1 else P.T @ f   # state of member m before emission
        f = np.zeros_like(prior)
        f += prior * (1 - h)[:, None]                 # member m received
        f[:, 1:] += prior[:, :-1] * h[:, None]        # member m lost
        out[m] = f.sum(axis=0)
    return out


def q_fec(dists: np.ndarray, k: int, n: int) -> float:
    """Residual loss per source packet of a systematic (k, n) block (dists from loss_count_dists)."""
    pn = dists[n][: n + 1]
    j = np.arange(n + 1)
    return float((pn[n - k + 1:] * j[n - k + 1:]).sum() / n)


def residual_table(dists: np.ndarray) -> list[list[float]]:
    """tab[n][t] = (1/n) sum_{j >= t} j P_n(j), so q_fec(k, n) = tab[n][n - k + 1] (fast lookups)."""
    n_max = dists.shape[0] - 1
    weighted = dists * np.arange(n_max + 1)[None, :]
    tails = np.cumsum(weighted[:, ::-1], axis=1)[:, ::-1]
    tails = np.concatenate([tails, np.zeros((n_max + 1, 1))], axis=1)
    return [[0.0] * (n_max + 2)] + [(tails[n] / n).tolist() for n in range(1, n_max + 1)]


def cond_loss(ge: GE, delta: int) -> float:
    """P(loss at t + delta | loss at t). (Plain floats: called for every controller candidate.)"""
    eps = ge.loss
    if eps <= 0:
        return 0.0
    pb = ge.pi_b
    pg = 1 - pb
    lam = (1 - ge.p - ge.r) ** max(1, delta)
    post_g, post_b = pg * ge.h_g / eps, pb * ge.h_b / eps
    # rows of the delta-step matrix applied to the emission vector (h_G, h_B)
    from_g = (pg + lam * pb) * ge.h_g + (pb - lam * pb) * ge.h_b
    from_b = (pg - lam * pg) * ge.h_g + (pb + lam * pg) * ge.h_b
    return post_g * from_g + post_b * from_b


def p_at_most(dists: np.ndarray, n: int, j_max: int) -> float:
    """P(at most j_max losses among n members)."""
    if j_max < 0:
        return 0.0
    return float(dists[n][: min(n, j_max) + 1].sum())


def arq_attempts(deadline_ms: float, owd_ms: float, wait_ms: float, rtt_ms: float, margin_ms: float,
                 cap: int = 3) -> int:
    return max(0, min(cap, math.floor((deadline_ms - owd_ms - wait_ms - margin_ms) / (rtt_ms + margin_ms))))


def hybrid_residual(qf: float, rho: float, eps: float, m: int) -> float:
    return qf if m == 0 else qf * rho * eps ** (m - 1)


def hybrid_overhead(k: int, n: int, qf: float, rho: float, eps: float, m: int) -> float:
    retx, p_send = 0.0, qf
    for i in range(m):
        retx += p_send
        p_send *= rho if i == 0 else eps
    return (n - k) / k + retx
