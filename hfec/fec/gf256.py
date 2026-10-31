"""Arithmetic in GF(2^8) with the primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D).

Addition is XOR. Multiplication uses log/antilog tables; ``MUL[c]`` is a 256-entry
lookup table for "multiply by c", so a whole packet is scaled with one numpy
fancy-index (``MUL[c][payload]``), which keeps the Python codec fast.
"""

from __future__ import annotations

import numpy as np

POLY = 0x11D

EXP = [0] * 512
LOG = [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = _x
    LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= POLY
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]

MUL = np.zeros((256, 256), dtype=np.uint8)
for _a in range(1, 256):
    for _b in range(1, 256):
        MUL[_a, _b] = EXP[LOG[_a] + LOG[_b]]


def mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return EXP[LOG[a] + LOG[b]]


def inv(a: int) -> int:
    if a == 0:
        raise ZeroDivisionError("0 has no inverse in GF(256)")
    return EXP[255 - LOG[a]]


def div(a: int, b: int) -> int:
    return mul(a, inv(b))


def scale(c: int, v: np.ndarray) -> np.ndarray:
    """c * v for a uint8 vector v."""
    if c == 1:
        return v
    return MUL[c][v]


def mat_inv(m: list[list[int]]) -> list[list[int]]:
    """Inverse of a square matrix over GF(256) by Gauss-Jordan elimination."""
    n = len(m)
    a = [row[:] + [int(i == j) for j in range(n)] for i, row in enumerate(m)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if a[r][col]), None)
        if pivot is None:
            raise ValueError("matrix is singular")
        a[col], a[pivot] = a[pivot], a[col]
        f = inv(a[col][col])
        a[col] = [mul(f, x) for x in a[col]]
        for r in range(n):
            if r != col and a[r][col]:
                g = a[r][col]
                a[r] = [x ^ mul(g, y) for x, y in zip(a[r], a[col])]
    return [row[n:] for row in a]


def mat_vec(m: list[list[int]], vecs: list[np.ndarray]) -> list[np.ndarray]:
    """Rows of m applied to a list of equal-length uint8 vectors: out_i = sum_j m[i][j] * vecs[j]."""
    out = []
    for row in m:
        acc = np.zeros_like(vecs[0])
        for c, v in zip(row, vecs):
            if c:
                acc ^= scale(c, v)
        out.append(acc)
    return out
