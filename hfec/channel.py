"""Channel models used by the impairment proxy: packet loss and delay.

Gilbert-Elliott (GE) model: a two-state Markov chain, Good (G) and Bad (B).
Per packet: lose it with probability h_G (in G) or h_B (in B), then move
G->B with probability p or B->G with probability r. The simplified Gilbert
model (h_G = 0, h_B = 1) has mean loss  eps = p / (p + r)  and mean burst
length  1 / r, so a target (eps, L) maps to  r = 1/L,  p = eps r / (1 - eps).
"""

from __future__ import annotations

import random

from .config import ImpairCfg


def gilbert_params(loss: float, burst_len: float) -> tuple[float, float]:
    """(p, r) of a simplified Gilbert channel with mean loss ``loss`` (0..1) and mean burst ``burst_len``."""
    if not 0 <= loss < 1:
        raise ValueError("loss must be in [0, 1)")
    if burst_len < 1:
        raise ValueError("burst_len must be >= 1")
    r = 1.0 / burst_len
    p = loss * r / (1.0 - loss)
    if p > 1:
        raise ValueError(f"loss {loss} with burst length {burst_len} needs p > 1")
    return p, r


class LossModel:
    last_bad = False   # ground truth: was the last packet sent in the Bad state (GE only)

    def lost(self) -> bool:
        raise NotImplementedError


class NoLoss(LossModel):
    def lost(self) -> bool:
        return False


class BernoulliLoss(LossModel):
    def __init__(self, p: float, rng: random.Random) -> None:
        self.p = p
        self.rng = rng

    def lost(self) -> bool:
        return self.rng.random() < self.p


class GilbertElliottLoss(LossModel):
    def __init__(self, p: float, r: float, h_g: float, h_b: float, rng: random.Random) -> None:
        self.p, self.r, self.h_g, self.h_b = p, r, h_g, h_b
        self.rng = rng
        pi_b = p / (p + r) if p + r > 0 else 0.0
        self.bad = rng.random() < pi_b   # start in the stationary distribution

    @property
    def mean_loss(self) -> float:
        pi_b = self.p / (self.p + self.r)
        return (1 - pi_b) * self.h_g + pi_b * self.h_b

    def lost(self) -> bool:
        self.last_bad = self.bad
        lost = self.rng.random() < (self.h_b if self.bad else self.h_g)
        if self.bad:
            self.bad = self.rng.random() >= self.r
        else:
            self.bad = self.rng.random() < self.p
        return lost


def make_loss_model(cfg: ImpairCfg, rng: random.Random) -> LossModel:
    if cfg.ge_p > 0:
        return GilbertElliottLoss(cfg.ge_p, cfg.ge_r, cfg.ge_hg, cfg.ge_hb, rng)
    loss = cfg.loss_pct / 100.0
    if loss <= 0:
        return NoLoss()
    if cfg.burst:
        p, r = gilbert_params(loss, cfg.burst_len)
        return GilbertElliottLoss(p, r, 0.0, 1.0, rng)
    return BernoulliLoss(loss, rng)


class DelayModel:
    """One-way delay in seconds: delay + N(0, jitter), clipped at 0."""

    def __init__(self, cfg: ImpairCfg, rng: random.Random) -> None:
        self.delay = cfg.delay_ms / 1000.0
        self.jitter = cfg.jitter_ms / 1000.0
        self.rng = rng

    def sample(self) -> float:
        if self.jitter <= 0:
            return self.delay
        return max(0.0, self.rng.gauss(self.delay, self.jitter))
