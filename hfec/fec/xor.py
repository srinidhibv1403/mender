"""Single-parity XOR erasure code (the m = 1 case of the Reed-Solomon codec)."""

from __future__ import annotations

import numpy as np


class XorCodec:
    """Single parity: p = s_0 ^ s_1 ^ ... ^ s_{k-1}; recovers any one erasure."""

    m = 1

    def __init__(self, k: int) -> None:
        self.k = k

    def encode(self, sources: list[np.ndarray]) -> list[np.ndarray]:
        acc = np.zeros_like(sources[0])
        for s in sources:
            acc ^= s
        return [acc]

    def decode(self, received: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
        missing = [i for i in range(self.k) if i not in received]
        if not missing:
            return {}
        if len(missing) > 1 or self.k not in received:
            raise ValueError("XOR recovers exactly one missing source given the parity")
        acc = received[self.k].copy()
        for i in range(self.k):
            if i != missing[0]:
                acc ^= received[i]
        return {missing[0]: acc}
