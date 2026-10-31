"""Run one experiment: start receiver and impairment proxy, then the sender; merge their summaries.

    python -m experiments.run_one --mode plain --duration-s 10 --loss-pct 5 --burst true --rtt-ms 50

Path: sender -> proxy(front) ... proxy(back) -> receiver, with feedback relayed the other way.
Writes results/<name>/{sender,receiver,proxy,metrics}.json, packets.csv and channel.csv
(ground truth loss/state per forward datagram).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

from hfec.config import (FecCfg, ImpairCfg, StreamCfg, add_dataclass_args, dataclass_from_args, str2bool,
                         to_cli_args, to_dict)
from hfec.metrics import final_metrics

ROOT = Path(__file__).resolve().parent.parent


def _module(name: str, *args: str) -> list[str]:
    return [sys.executable, "-m", name, *args]


def _start(cmd: list[str]) -> subprocess.Popen:
    """Start a process that prints a READY line once its sockets are bound."""
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    if not line.startswith("READY"):
        proc.kill()
        raise RuntimeError(f"{cmd[2]} failed to start: {line!r}")
    return proc


def path_impairments(loss_pct=0.0, burst=False, burst_len=4.0, rtt_ms=0.0, jitter_ms=0.0,
                     reorder=False, rev_loss_pct=0.0, seed=1) -> tuple[ImpairCfg, ImpairCfg]:
    """Forward/reverse impairments from experiment-level knobs (RTT split evenly)."""
    fwd = ImpairCfg(loss_pct=loss_pct, burst=burst, burst_len=burst_len, delay_ms=rtt_ms / 2,
                    jitter_ms=jitter_ms, reorder=reorder, seed=seed)
    rev = replace(fwd, loss_pct=rev_loss_pct)
    return fwd, rev


def run_one(stream: StreamCfg, mode: str, out_dir: Path, port: int = 50000,
            fwd: ImpairCfg | None = None, rev: ImpairCfg | None = None, fec: FecCfg | None = None) -> dict:
    """Ports used: port (receiver), port+1 (proxy front), port+2 (proxy control)."""
    fwd = fwd or ImpairCfg()
    rev = rev or ImpairCfg()
    fec = fec or FecCfg()
    out_dir.mkdir(parents=True, exist_ok=True)
    limit = str(stream.duration_s + 30)
    procs = []
    try:
        procs.append(_start(_module(
            "hfec.receiver", "--listen", f"127.0.0.1:{port}", "--mode", mode, "--max-runtime", limit,
            "--target-loss", str(fec.target_loss),
            "--out", str(out_dir / "receiver.json"), "--log", str(out_dir / "packets.csv"))))
        procs.append(_start(_module(
            "hfec.proxy", "--listen", f"127.0.0.1:{port + 1}", "--forward", f"127.0.0.1:{port}",
            "--control", f"127.0.0.1:{port + 2}", "--max-runtime", limit,
            "--out", str(out_dir / "proxy.json"), "--log", str(out_dir / "channel.csv"),
            *to_cli_args(fwd, "fwd-"), *to_cli_args(rev, "rev-"))))
        tx = subprocess.run(_module(
            "hfec.sender", "--dest", f"127.0.0.1:{port + 1}", "--mode", mode,
            "--out", str(out_dir / "sender.json"), *to_cli_args(stream), *to_cli_args(fec, "fec-")), cwd=ROOT)
        if tx.returncode != 0:
            raise RuntimeError("sender failed")
        for p in procs:
            if p.wait(timeout=stream.duration_s + 60) != 0:
                raise RuntimeError(f"{p.args[2]} exited with code {p.returncode}")
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
    sender = json.loads((out_dir / "sender.json").read_text())
    receiver = json.loads((out_dir / "receiver.json").read_text())
    proxy = json.loads((out_dir / "proxy.json").read_text())
    metrics = {
        "mode": mode, "stream": to_dict(stream), "fec": to_dict(fec), "fwd": to_dict(fwd), "rev": to_dict(rev),
        **final_metrics(sender, receiver),
        "channel": {"loss_rate": proxy["fwd"]["loss_rate"], "mean_burst_len": proxy["fwd"]["mean_burst_len"],
                    "applied_delay_ms": proxy["fwd"]["applied_delay_ms"]},
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Run one sender/proxy/receiver experiment")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--port", type=int, default=50000)
    ap.add_argument("--name", default=None, help="results sub-folder (default: timestamped)")
    ap.add_argument("--loss-pct", type=float, default=0.0)
    ap.add_argument("--burst", type=str2bool, default=False)
    ap.add_argument("--burst-len", type=float, default=4.0)
    ap.add_argument("--rtt-ms", type=float, default=0.0)
    ap.add_argument("--jitter-ms", type=float, default=0.0)
    ap.add_argument("--reorder", type=str2bool, default=False)
    ap.add_argument("--rev-loss-pct", type=float, default=0.0)
    add_dataclass_args(ap, StreamCfg)
    add_dataclass_args(ap, FecCfg, prefix="fec-")
    args = ap.parse_args(argv)
    stream = dataclass_from_args(StreamCfg, args)
    fwd, rev = path_impairments(args.loss_pct, args.burst, args.burst_len, args.rtt_ms, args.jitter_ms,
                                args.reorder, args.rev_loss_pct, stream.seed)
    name = args.name or time.strftime(f"{args.mode}_%Y%m%d_%H%M%S")
    metrics = run_one(stream, args.mode, ROOT / "results" / name, args.port, fwd, rev,
                      dataclass_from_args(FecCfg, args, "fec-"))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
