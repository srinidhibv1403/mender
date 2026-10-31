"""End-to-end: real sender and receiver processes over loopback UDP, no impairment."""

import pytest

from experiments.run_one import run_one
from hfec.config import StreamCfg


@pytest.mark.integration
def test_plain_udp_loopback_all_on_time(tmp_path):
    stream = StreamCfg(duration_s=3.0, deadline_ms=150)
    m = run_one(stream, "plain", tmp_path, port=50990)
    assert m["frames_sent"] == 90
    assert m["src_pkts"] == 90 * stream.pkts_per_frame
    assert m["wire_loss"] == 0
    assert m["raw_pdr"] == 1.0
    assert m["ontime_pkt_ratio"] == 1.0
    assert m["ontime_frame_ratio"] == 1.0
    assert m["overhead_pct"] == 0
    assert m["latency_ms"]["p99"] < 50
    assert (tmp_path / "packets.csv").exists()
