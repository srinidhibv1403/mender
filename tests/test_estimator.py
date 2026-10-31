import pytest

from hfec.estimator import LossTracker, RttEstimator


def test_rtt_estimator_converges_and_tracks_variance():
    e = RttEstimator()
    assert e.rtt_hat_ms is None
    e.update(50)
    assert e.srtt_ms == 50 and e.rttvar_ms == 25
    for _ in range(100):
        e.update(50)
    assert e.srtt_ms == pytest.approx(50)
    assert e.rttvar_ms < 0.1
    for x in [40, 60] * 50:
        e.update(x)
    assert e.srtt_ms == pytest.approx(50, abs=2)
    assert e.rtt_hat_ms > e.srtt_ms + 20          # variance shows up in the conservative estimate
    e.update(-1)                                  # ignored
    assert e.samples == 201


def counts_for(pattern, slack=0):
    t = LossTracker(reorder_slack=slack)
    for s, lost in enumerate(pattern):
        if not lost:
            t.on_wire(s)
    return t.take(final=True)


def test_transition_counts():
    #           0  1  2  3  4  5  6  7  8  9
    pattern = [0, 0, 1, 1, 1, 0, 0, 1, 0, 0]
    expected, received, (c00, c01, c10, c11) = counts_for(pattern)
    assert (expected, received) == (10, 6)
    assert (c00, c01, c10, c11) == (3, 2, 2, 2)
    assert c00 + c01 + c10 + c11 == len(pattern) - 1


def test_slack_holds_back_recent_and_reorder_counted():
    t = LossTracker(reorder_slack=3)
    for s in (0, 1, 2, 4, 5, 6, 7):     # 3 missing
        t.on_wire(s)
    expected, received, c = t.take()     # finalises up to 7 - 3 = 4
    assert (expected, received) == (5, 4)
    t.on_wire(3)                         # arrives after being finalised as lost
    assert t.reordered == 1
    t.on_wire(8)
    expected, received, c = t.take(final=True)
    assert (expected, received) == (4, 4) and c[0] == 4   # continuity across intervals: 4->5->6->7->8


def test_burst_statistics_match_markov_mle():
    # bursts of exactly 3 separated by 7 receptions: p = 1/7, r = 1/3
    pattern = ([0] * 7 + [1] * 3) * 200
    _, _, (c00, c01, c10, c11) = counts_for(pattern)
    assert c01 / (c00 + c01) == pytest.approx(1 / 7, rel=0.01)
    assert c10 / (c10 + c11) == pytest.approx(1 / 3, rel=0.01)
