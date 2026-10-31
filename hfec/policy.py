"""Recovery policies: one object per mode decides FEC parameters (sender) and whether to use ARQ.

Sender side:   fec_params() -> current (k, n, depth); deadline_guard -> drop NACKed packets
                whose deadline has passed instead of retransmitting them.
Receiver side: uses_arq / deadline_aware / max_nack_tries drive hfec.recovery.decide().

BolotFec and HybridAdaptive (with the controller) arrive in stage 5.
"""

from __future__ import annotations

from .config import FecCfg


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


def make_policy(mode: str, fec: FecCfg) -> Policy:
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
