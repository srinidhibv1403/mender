"""End-to-end ARQ behaviour through the impairment proxy (a few seconds per run)."""

import pytest

from experiments.run_one import path_impairments, run_one
from hfec.config import StreamCfg


def run(tmp_path, mode, port, loss=5.0, rtt=50.0, deadline=150, burst=False):
    stream = StreamCfg(duration_s=4.0, deadline_ms=deadline)
    fwd, rev = path_impairments(loss_pct=loss, burst=burst, rtt_ms=rtt, jitter_ms=1)
    return run_one(stream, mode, tmp_path / mode, port=port, fwd=fwd, rev=rev)


@pytest.mark.integration
def test_arq_recovers_when_rtt_is_small(tmp_path):
    m = run(tmp_path, "arq", 50900, rtt=20)
    assert m["recovered_arq"] > 0
    assert m["ontime_pkt_ratio"] > 0.99
    assert m["wire_loss"] > 0.02


@pytest.mark.integration
def test_naive_arq_wastes_late_retransmissions_deadline_aware_does_not(tmp_path):
    naive = run(tmp_path, "arq", 50910, rtt=150, deadline=150)
    aware = run(tmp_path, "arq_dl", 50920, rtt=150, deadline=150)
    assert naive["late_retx"] > 10                      # retransmissions that could never be on time
    assert aware["late_retx"] == 0 and aware["retx_sent"] == 0
    assert aware["decisions"].get("skip", 0) > 0
    assert aware["ontime_pkt_ratio"] >= naive["ontime_pkt_ratio"] - 0.01


@pytest.mark.integration
def test_fec_and_arq_cooperate(tmp_path):
    m = run(tmp_path, "fec_arq", 50930, burst=True, rtt=50)
    assert m["recovered_fec"] > 0 and m["recovered_arq"] > 0
    assert m["late_retx"] == 0
    assert m["ontime_pkt_ratio"] > 0.985
