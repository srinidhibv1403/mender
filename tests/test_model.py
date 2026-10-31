import math
import random

import numpy as np
import pytest

from hfec import model as M
from hfec.channel import GilbertElliottLoss


def test_step_matrix():
    ge = M.GE.from_loss_burst(0.05, 4)
    for d in (1, 2, 5, 50):
        P = M.step_matrix(ge, d)
        assert np.allclose(P.sum(axis=1), 1)
        assert np.allclose(P, np.linalg.matrix_power(M.step_matrix(ge, 1), d))
    far = M.step_matrix(ge, 500)
    assert far[0, 1] == pytest.approx(ge.pi_b) and far[1, 1] == pytest.approx(ge.pi_b)


def test_ge_properties():
    ge = M.GE.from_loss_burst(0.1, 5)
    assert ge.loss == pytest.approx(0.1) and ge.burst_len == pytest.approx(5)
    b = M.GE.bernoulli(0.07)
    assert b.loss == pytest.approx(0.07) and 1 - b.p - b.r == pytest.approx(0)


def test_bernoulli_counts_are_binomial():
    eps = 0.1
    dists = M.loss_count_dists(M.GE.bernoulli(eps), 12)
    for n in (1, 5, 12):
        binom = [math.comb(n, j) * eps ** j * (1 - eps) ** (n - j) for j in range(n + 1)]
        assert np.allclose(dists[n][: n + 1], binom)


@pytest.mark.parametrize("d", [1, 3])
def test_loss_count_distribution_sums_and_mean(d):
    ge = M.GE(0.02, 0.3, 0.01, 0.8)
    dists = M.loss_count_dists(ge, 20, d)
    assert np.allclose(dists.sum(axis=1), 1)
    for n in (1, 7, 20):
        assert (dists[n] * np.arange(21)).sum() == pytest.approx(n * ge.loss)


def test_bursts_make_large_loss_counts_likelier():
    eps = 0.05
    burst = M.loss_count_dists(M.GE.from_loss_burst(eps, 6), 12)
    iid = M.loss_count_dists(M.GE.bernoulli(eps), 12)
    assert M.p_at_most(burst, 12, 2) < M.p_at_most(iid, 12, 2)
    assert burst[12][0] > iid[12][0]          # ... and zero losses too (losses cluster)


def simulate_q_fec(ge, k, n, d, slots=300_000, seed=0):
    """Monte Carlo: d interleaved blocks per group, members d slots apart; fraction of unrecovered sources."""
    ch = GilbertElliottLoss(ge.p, ge.r, ge.h_g, ge.h_b, random.Random(seed))
    lost_src = total_src = 0
    group = n * d
    for _ in range(slots // group):
        losses = [ch.lost() for _ in range(group)]
        for b in range(d):
            members = losses[b::d]                      # slot j of the group belongs to block j mod d
            if sum(members) > n - k:
                lost_src += sum(members[:k])
            total_src += k
    return lost_src / total_src


@pytest.mark.parametrize("eps, burst, k, n, d", [
    (0.05, 1.05, 10, 12, 1), (0.05, 4, 10, 12, 1), (0.05, 4, 8, 12, 2), (0.10, 6, 8, 14, 4), (0.02, 3, 6, 8, 1),
])
def test_q_fec_matches_monte_carlo(eps, burst, k, n, d):
    ge = M.GE.bernoulli(eps) if burst < 1.1 else M.GE.from_loss_burst(eps, burst)
    analytic = M.q_fec(M.loss_count_dists(ge, n, d), k, n)
    sim = simulate_q_fec(ge, k, n, d)
    # the analytic formula assumes losses are spread evenly over source and parity positions
    assert sim == pytest.approx(analytic, rel=0.25, abs=3e-4)


def test_interleaving_reduces_residual_under_bursts():
    ge = M.GE.from_loss_burst(0.05, 4)
    q = [M.q_fec(M.loss_count_dists(ge, 12, d), 8, 12) for d in (1, 2, 4, 8)]
    assert q == sorted(q, reverse=True) and q[-1] < q[0] / 3


def test_residual_table_matches_q_fec():
    dists = M.loss_count_dists(M.GE.from_loss_burst(0.05, 4), 24, 2)
    tab = M.residual_table(dists)
    for n in range(1, 25):
        for k in range(1, n + 1):
            assert tab[n][n - k + 1] == pytest.approx(M.q_fec(dists, k, n), abs=1e-15)


def test_cond_loss():
    ge = M.GE.from_loss_burst(0.05, 4)
    assert M.cond_loss(ge, 1) == pytest.approx(1 - ge.r)          # stay in Bad
    assert M.cond_loss(ge, 1000) == pytest.approx(ge.loss)         # correlation forgotten
    assert M.cond_loss(M.GE.bernoulli(0.05), 3) == pytest.approx(0.05)
    assert M.cond_loss(M.GE(0.0, 1.0), 5) == 0.0


def test_arq_attempts_and_overhead():
    assert M.arq_attempts(150, 25, 10, 50, 10) == 1
    assert M.arq_attempts(300, 25, 10, 50, 10) == 3                # capped
    assert M.arq_attempts(150, 75, 10, 150, 10) == 0
    assert M.hybrid_residual(0.05, 0.1, 0.05, 0) == 0.05
    assert M.hybrid_residual(0.05, 0.1, 0.05, 2) == pytest.approx(0.05 * 0.1 * 0.05)
    assert M.hybrid_overhead(10, 12, 0.05, 0.1, 0.05, 0) == pytest.approx(0.2)
    assert M.hybrid_overhead(10, 10, 0.05, 0.1, 0.05, 2) == pytest.approx(0.05 * (1 + 0.1))
