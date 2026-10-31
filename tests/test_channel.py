import random
import statistics

import pytest

from hfec.channel import (BernoulliLoss, DelayModel, GilbertElliottLoss, NoLoss, gilbert_params,
                          make_loss_model)
from hfec.config import ImpairCfg

N = 200_000


def runs_of_losses(pattern):
    runs, cur = [], 0
    for lost in pattern:
        if lost:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    return runs


def test_gilbert_params():
    p, r = gilbert_params(0.05, 4)
    assert r == pytest.approx(0.25)
    assert p / (p + r) == pytest.approx(0.05)
    with pytest.raises(ValueError):
        gilbert_params(0.5, 0.5)


def test_bernoulli_rate_and_bursts():
    m = BernoulliLoss(0.1, random.Random(1))
    pat = [m.lost() for _ in range(N)]
    assert sum(pat) / N == pytest.approx(0.1, abs=0.005)
    # independent loss: mean run length 1 / (1 - eps)
    assert statistics.mean(runs_of_losses(pat)) == pytest.approx(1 / 0.9, rel=0.03)


@pytest.mark.parametrize("loss, burst", [(0.02, 2), (0.05, 4), (0.10, 4), (0.20, 8)])
def test_simplified_gilbert_matches_targets(loss, burst):
    p, r = gilbert_params(loss, burst)
    m = GilbertElliottLoss(p, r, 0.0, 1.0, random.Random(7))
    pat = [m.lost() for _ in range(N)]
    assert sum(pat) / N == pytest.approx(loss, rel=0.08)
    assert statistics.mean(runs_of_losses(pat)) == pytest.approx(burst, rel=0.08)


def test_four_parameter_ge_mean_loss():
    m = GilbertElliottLoss(0.02, 0.2, 0.01, 0.7, random.Random(3))
    pat = [m.lost() for _ in range(N)]
    assert sum(pat) / N == pytest.approx(m.mean_loss, rel=0.08)


def test_ground_truth_state_is_reported():
    m = GilbertElliottLoss(0.05, 0.25, 0.0, 1.0, random.Random(5))
    for _ in range(1000):
        assert m.lost() == m.last_bad   # simplified Gilbert: lost iff Bad


def test_same_seed_same_pattern():
    cfg = ImpairCfg(loss_pct=10, burst=True, burst_len=4)
    a = make_loss_model(cfg, random.Random(42))
    b = make_loss_model(cfg, random.Random(42))
    assert [a.lost() for _ in range(5000)] == [b.lost() for _ in range(5000)]


def test_model_selection():
    rng = random.Random(0)
    assert isinstance(make_loss_model(ImpairCfg(), rng), NoLoss)
    assert isinstance(make_loss_model(ImpairCfg(loss_pct=5), rng), BernoulliLoss)
    assert isinstance(make_loss_model(ImpairCfg(loss_pct=5, burst=True), rng), GilbertElliottLoss)
    ge = make_loss_model(ImpairCfg(ge_p=0.01, ge_r=0.3, ge_hg=0.0, ge_hb=0.5), rng)
    assert isinstance(ge, GilbertElliottLoss) and ge.h_b == 0.5


def test_delay_model():
    d = DelayModel(ImpairCfg(delay_ms=25, jitter_ms=5), random.Random(2))
    xs = [d.sample() for _ in range(50_000)]
    assert statistics.mean(xs) == pytest.approx(0.025, rel=0.02)
    assert statistics.stdev(xs) == pytest.approx(0.005, rel=0.05)
    clipped = DelayModel(ImpairCfg(delay_ms=1, jitter_ms=10), random.Random(2))
    assert min(clipped.sample() for _ in range(10_000)) >= 0
    assert DelayModel(ImpairCfg(delay_ms=10), random.Random(2)).sample() == 0.010
