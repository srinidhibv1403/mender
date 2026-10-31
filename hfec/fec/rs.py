"""Systematic Reed-Solomon erasure code over GF(256) built from a Cauchy matrix.

A (k, n) block has k source symbols and m = n - k parity symbols. The generator is
[I_k ; C] where C is an m x k Cauchy matrix C[j][i] = 1 / (x_j + y_i), x_j = k + j,
y_i = i. Every square submatrix of a Cauchy matrix is non-singular, so any k of the
n symbols recover the block (MDS). Columns are scaled so that the first parity row
is all ones: parity 0 is then the plain XOR of the sources (scaling a column by a
non-zero constant keeps every submatrix non-singular).

With m = 1 this is exactly single-parity XOR FEC, so ``get_codec`` returns the
cheaper ``XorCodec`` (same symbols, no matrix work).
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from . import gf256 as gf
from .xor import XorCodec

MAX_N = 255


class RSCodec:
    def __init__(self, k: int, m: int) -> None:
        if k < 1 or m < 1 or k + m > MAX_N:
            raise ValueError(f"invalid code k={k} m={m}")
        self.k, self.m = k, m
        cauchy = [[gf.inv((k + j) ^ i) for i in range(k)] for j in range(m)]
        col_scale = [gf.inv(cauchy[0][i]) for i in range(k)]
        self.parity_rows = [[gf.mul(cauchy[j][i], col_scale[i]) for i in range(k)] for j in range(m)]

    def generator_row(self, idx: int) -> list[int]:
        """Row of [I; C] for symbol ``idx`` (0..k-1 source, k..n-1 parity)."""
        if idx < self.k:
            return [int(i == idx) for i in range(self.k)]
        return self.parity_rows[idx - self.k]

    def encode(self, sources: list[np.ndarray]) -> list[np.ndarray]:
        """m parity symbols for k equal-length uint8 source symbols."""
        assert len(sources) == self.k
        return gf.mat_vec(self.parity_rows, sources)

    def decode(self, received: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
        """Recover the missing source symbols from any >= k received symbols (index -> data).

        Returns {source index: symbol} for the sources missing from ``received``.
        Raises ValueError if fewer than k symbols are given.
        """
        missing = [i for i in range(self.k) if i not in received]
        if not missing:
            return {}
        if len(received) < self.k:
            raise ValueError(f"need {self.k} symbols, have {len(received)}")
        # prefer source symbols (identity rows) so the matrix to invert is mostly identity
        use = sorted(received)[: self.k]
        inverse = gf.mat_inv([self.generator_row(i) for i in use])
        rows = [inverse[i] for i in missing]
        recovered = gf.mat_vec(rows, [received[i] for i in use])
        return dict(zip(missing, recovered))


@lru_cache(maxsize=256)
def get_codec(k: int, m: int):
    return XorCodec(k) if m == 1 else RSCodec(k, m)
