"""End-to-end adaptive modes through the impairment proxy (several seconds per run)."""

import json

import pytest

from experiments.run_one import path_impairments, run_one
from hfec.config import StreamCfg


def run(tmp_path, mode, port, rtt, deadline, loss=5.0, burst=True):
    stream = StreamCfg(duration_s=6.0, deadline_ms=deadline)
    fwd, rev = path_impairments(loss_pct=loss, burst=burst, burst_len=4, rtt_ms=rtt, jitter_ms=1)
    m = run_one(stream, mode, tmp_path / mode, port=port, fwd=fwd, rev=rev)
    trace = json.loads((tmp_path / mode / "sender.json").read_text())["controller_trace"]
    return m, trace


@pytest.mark.integration
def test_hybrid_uses_arq_when_rtt_is_small(tmp_path):
    m, trace = run(tmp_path, "hybrid", 50940, rtt=20, deadline=150)
    assert trace, "controller never ran"
    assert trace[-1]["n"] == trace[-1]["k"]            # FEC switched off
    assert m["recovered_arq"] > 0 and m["late_retx"] == 0
    assert m["ontime_pkt_ratio"] > 0.985
    assert m["overhead_pct"] < 15


@pytest.mark.integration
def test_hybrid_switches_to_fec_when_rtt_approaches_deadline(tmp_path):
    m, trace = run(tmp_path, "hybrid", 50950, rtt=140, deadline=150)
    assert trace[-1]["n"] > trace[-1]["k"] and trace[-1]["arq_attempts"] == 0
    assert m["recovered_fec"] > 0 and m["retx_sent"] == 0


@pytest.mark.integration
def test_bolot_adapts_redundancy_without_interleaving_or_arq(tmp_path):
    m, trace = run(tmp_path, "bolot", 50960, rtt=50, deadline=150)
    assert trace and all(t["depth"] == 1 for t in trace)
    assert m["retx_sent"] == 0 and m["recovered_fec"] > 0
    assert trace[-1]["burst_est"] < 1.2                 # sees the channel as memoryless
