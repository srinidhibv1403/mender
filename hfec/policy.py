"""Recovery policies: one object per mode decides FEC parameters (sender) and whether to use ARQ.

Stage 3 has PlainUdp and FixedFec. ArqOnly arrives in stage 4; BolotFec and
HybridAdaptive (with the controller) in stage 5.
"""

from __future__ import annotations

from .config import FecCfg


class Policy:
    name = "base"
    uses_fec = False
    uses_arq = False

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


def make_policy(mode: str, fec: FecCfg) -> Policy:
    if mode == "plain":
        return PlainUdp()
    if mode == "fixed_fec":
        return FixedFec(fec)
    raise NotImplementedError(f"mode {mode!r} is implemented in a later stage")
