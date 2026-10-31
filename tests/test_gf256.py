import random

import numpy as np
import pytest

from hfec.fec import gf256 as gf


def test_inverse_of_every_element():
    for a in range(1, 256):
        assert gf.mul(a, gf.inv(a)) == 1
    with pytest.raises(ZeroDivisionError):
        gf.inv(0)


def test_field_axioms_random():
    rng = random.Random(0)
    for _ in range(5000):
        a, b, c = (rng.randrange(256) for _ in range(3))
        assert gf.mul(a, b) == gf.mul(b, a)
        assert gf.mul(a, gf.mul(b, c)) == gf.mul(gf.mul(a, b), c)
        assert gf.mul(a, b ^ c) == gf.mul(a, b) ^ gf.mul(a, c)


def test_mul_table_matches_scalar_mul():
    for a in (0, 1, 2, 3, 0x53, 0xCA, 255):
        for b in range(256):
            assert gf.MUL[a, b] == gf.mul(a, b)


def test_scale_vector():
    v = np.arange(256, dtype=np.uint8)
    assert list(gf.scale(7, v)) == [gf.mul(7, int(x)) for x in v]
    assert gf.scale(1, v) is v


def test_mat_inv():
    rng = random.Random(1)
    for n in (1, 3, 8, 16):
        while True:
            m = [[rng.randrange(256) for _ in range(n)] for _ in range(n)]
            try:
                mi = gf.mat_inv(m)
                break
            except ValueError:
                continue
        for i in range(n):
            for j in range(n):
                acc = 0
                for t in range(n):
                    acc ^= gf.mul(m[i][t], mi[t][j])
                assert acc == int(i == j)
    with pytest.raises(ValueError):
        gf.mat_inv([[1, 2], [1, 2]])
