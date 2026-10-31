"""Stage 6 pipeline: YAML sweep -> parallel runs -> summary.csv -> figures and tables."""

import shutil

import pandas as pd
import pytest
import yaml

from experiments import plot, sweep
from experiments.run_one import ROOT

CFG = {
    "name": "pytest_pipeline",
    "base": {"duration_s": 3, "deadline_ms": 150, "rtt_ms": 50, "jitter_ms": 1, "burst": True, "burst_len": 4},
    "seeds": [1, 2],
    "grid": {"loss_pct": [0, 5], "mode": ["plain", "hybrid"]},
}


@pytest.mark.integration
def test_sweep_summary_and_plots(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(CFG))
    exp_dir = ROOT / "results" / CFG["name"]
    shutil.rmtree(exp_dir, ignore_errors=True)
    try:
        sweep.main([str(cfg_path), "--workers", "4"])
        df = pd.read_csv(exp_dir / "summary.csv")
        assert len(df) == 8 and set(df["mode"]) == {"plain", "hybrid"}
        assert {"ontime_pkt_ratio", "overhead_pct", "latency_ms.p95", "param.seed"} <= set(df.columns)
        assert (df[df["fwd.loss_pct"] == 0]["ontime_pkt_ratio"] > 0.99).all()

        # resumable: a second invocation has nothing left to do
        sweep.main([str(cfg_path), "--workers", "4"])
        assert len(pd.read_csv(exp_dir / "summary.csv")) == 8

        monkeypatch.setattr(plot, "FIG", tmp_path / "fig")
        monkeypatch.setattr(plot, "OUT_TAB", tmp_path / "tab")
        plot.main(["--expA", CFG["name"], "--expB", "none", "--expC", "none", "--expE", "none", "--only", "F8", "F9", "F11", "F12", "F13", "F14", "F17", "T3"])
        for name in ("F8_ontime_vs_loss", "F9_overhead_vs_loss", "F11_latency_cdf", "F12_jitter_vs_loss",
                     "F13_goodput_vs_loss", "F14_recovery_breakdown", "F17_efficiency_frontier"):
            assert (tmp_path / "fig" / f"{name}.png").stat().st_size > 10_000
            assert (tmp_path / "fig" / f"{name}.pdf").exists()
        t3 = pd.read_csv(tmp_path / "tab" / "T3_main_results.csv")
        assert set(t3["mode"]) == {"Hybrid (ours)", "Plain UDP"}
        assert (tmp_path / "tab" / "T3_main_results.tex").exists()
    finally:
        shutil.rmtree(exp_dir, ignore_errors=True)


def test_expand_and_run_ids():
    runs = sweep.expand(CFG)
    assert len(runs) == 8 and all(r["duration_s"] == 3 for r in runs)
    ids = {sweep.run_id(r, list(CFG["grid"])) for r in runs}
    assert len(ids) == 8 and "loss_pct=5__mode=hybrid__seed=2" in ids
