import random

import pytest

from hfec.channel import GilbertElliottLoss
from hfec.controller import FecController
from hfec.estimator import GilbertEstimator, LossTracker
from hfec.model import GE

R = 210.0   # source packets per second of the default stream


def choose(ge, rtt, deadline, use_arq=True, depths=(1, 2, 4, 8)):
    return FecController(deadline, R, use_arq=use_arq, depths=depths).choose(ge, rtt, rtt / 2, 10)


def test_small_rtt_means_arq_only():
    ch = choose(GE.bernoulli(0.05), rtt=10, deadline=150)
    assert ch.n == ch.k and ch.arq_attempts >= 2 and ch.residual <= 0.005


def test_rtt_close_to_deadline_means_fec():
    ch = choose(GE.bernoulli(0.05), rtt=150, deadline=150)
    assert ch.n > ch.k and ch.arq_attempts == 0
    assert ch.tau_fec_ms + 75 + 10 <= 150


def test_no_fixed_rtt_threshold_deadline_matters_too():
    """Same RTT, larger deadline: ARQ becomes affordable again."""
    tight = choose(GE.bernoulli(0.05), rtt=150, deadline=150)
    loose = choose(GE.bernoulli(0.05), rtt=150, deadline=400)
    assert tight.n > tight.k and loose.n == loose.k


@pytest.mark.parametrize("burst, min_depth", [(2, 2), (4, 2), (8, 2)])
def test_bursts_increase_interleaving_depth(burst, min_depth):
    ch = choose(GE.from_loss_burst(0.05, burst), rtt=150, deadline=400, use_arq=False)
    assert ch.depth >= min_depth


def test_random_loss_needs_no_interleaving():
    ch = choose(GE.bernoulli(0.05), rtt=150, deadline=400, use_arq=False)
    assert ch.depth == 1


def test_delay_constraint_respected():
    for rtt, deadline in [(50, 100), (150, 200), (100, 300)]:
        ch = choose(GE.from_loss_burst(0.1, 8), rtt, deadline)
        assert ch.delay_ok and rtt / 2 + ch.tau_fec_ms + 10 <= deadline or ch.n == ch.k


def test_infeasible_target_picks_lowest_residual_within_cap():
    ctl = FecController(150, R)
    ch = ctl.choose(GE.from_loss_burst(0.2, 8), 150, 75, 10)
    assert ch.overhead <= 1.0
    cands = [c for c in ctl.evaluate(GE.from_loss_burst(0.2, 8), 150, 75, 10) if c.delay_ok and c.overhead <= 1.0]
    assert ch.residual == pytest.approx(min(c.residual for c in cands))


def test_hysteresis_keeps_current_code_for_small_changes():
    ctl = FecController(150, R)
    first = ctl.choose(GE.bernoulli(0.05), 150, 75, 10)
    second = ctl.choose(GE.bernoulli(0.051), 150, 75, 10)
    assert second.same_code(first)


def test_gilbert_estimator_recovers_channel():
    true = GE.from_loss_burst(0.05, 4)
    ch = GilbertElliottLoss(true.p, true.r, 0.0, 1.0, random.Random(3))
    tracker, est = LossTracker(reorder_slack=0), GilbertEstimator(decay=0.999)
    seq = 0
    for _ in range(500):                   # 500 feedback intervals of 100 packets
        for _ in range(100):
            if not ch.lost():
                tracker.on_wire(seq)
            seq += 1
        tracker.on_wire(seq)                # keep the tracker's highest current
        seq += 1
        est.update(tracker.take()[2])
    assert est.loss == pytest.approx(true.loss, rel=0.2)
    assert est.burst_len == pytest.approx(true.burst_len, rel=0.2)
    assert est.p == pytest.approx(true.p, rel=0.25)
