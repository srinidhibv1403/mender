import itertools
import random

import numpy as np
import pytest

from hfec.fec.rs import RSCodec, get_codec
from hfec.fec.xor import XorCodec


def random_sources(k, length=64, seed=0):
    rng = np.random.default_rng(seed)
    return [rng.integers(0, 256, length, dtype=np.uint8) for _ in range(k)]


def check_all_patterns(k, m, patterns):
    codec = get_codec(k, m)
    src = random_sources(k, seed=k * 100 + m)
    symbols = src + codec.encode(src)
    for keep in patterns:
        rec = codec.decode({i: symbols[i] for i in keep})
        assert sorted(rec) == [i for i in range(k) if i not in keep]
        for i, v in rec.items():
            assert np.array_equal(v, src[i])


@pytest.mark.parametrize("k, m", [(4, 1), (4, 2), (6, 3), (8, 2), (8, 4), (5, 5)])
def test_exhaustive_erasures(k, m):
    """Every pattern of exactly k received symbols out of n decodes (MDS property)."""
    check_all_patterns(k, m, list(itertools.combinations(range(k + m), k)))


@pytest.mark.parametrize("k, m", [(10, 2), (12, 6), (16, 8), (32, 16)])
def test_random_erasures_large(k, m):
    rng = random.Random(k)
    patterns = [rng.sample(range(k + m), k + rng.randrange(m + 1)) for _ in range(150)]
    check_all_patterns(k, m, patterns)


def test_too_many_erasures_fail_cleanly():
    codec = RSCodec(6, 2)
    src = random_sources(6)
    symbols = src + codec.encode(src)
    with pytest.raises(ValueError):
        codec.decode({i: symbols[i] for i in (0, 1, 2, 6, 7)})   # 5 < k


def test_nothing_missing():
    codec = RSCodec(4, 2)
    src = random_sources(4)
    assert codec.decode({i: s for i, s in enumerate(src)}) == {}


def test_first_parity_row_is_xor():
    assert RSCodec(7, 3).parity_rows[0] == [1] * 7
    src = random_sources(7)
    xor = np.bitwise_xor.reduce(np.stack(src))
    assert np.array_equal(RSCodec(7, 3).encode(src)[0], xor)
    assert np.array_equal(XorCodec(7).encode(src)[0], xor)


def test_xor_codec():
    codec = get_codec(5, 1)
    assert isinstance(codec, XorCodec)
    src = random_sources(5)
    p = codec.encode(src)[0]
    rec = codec.decode({0: src[0], 1: src[1], 3: src[3], 4: src[4], 5: p})
    assert np.array_equal(rec[2], src[2])
    with pytest.raises(ValueError):
        codec.decode({0: src[0], 1: src[1], 4: src[4], 5: p})


def test_invalid_parameters():
    with pytest.raises(ValueError):
        RSCodec(0, 2)
    with pytest.raises(ValueError):
        RSCodec(200, 100)
