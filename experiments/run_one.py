"""Run one experiment: start the receiver, then the sender, collect and merge their summaries.

    python -m experiments.run_one --mode plain --duration-s 10 --deadline-ms 150

Stage 1 connects sender -> receiver directly; the impairment proxy is inserted in stage 2.
Writes results/<name>/{sender,receiver,metrics}.json and packets.csv.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from hfec.config import StreamCfg, add_dataclass_args, dataclass_from_args, to_dict
from hfec.metrics import final_metrics

ROOT = Path(__file__).resolve().parent.parent


def _module(name: str, *args: str) -> list[str]:
    return [sys.executable, "-m", name, *args]


def _stream_args(stream: StreamCfg) -> list[str]:
    out = []
    for key, value in to_dict(stream).items():
        out += [f"--{key.replace('_', '-')}", str(value)]
    return out


def run_one(stream: StreamCfg, mode: str, out_dir: Path, port: int = 50000) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rx = subprocess.Popen(
        _module("hfec.receiver", "--listen", f"127.0.0.1:{port}",
                "--out", str(out_dir / "receiver.json"), "--log", str(out_dir / "packets.csv"),
                "--max-runtime", str(stream.duration_s + 30)),
        cwd=ROOT, stdout=subprocess.PIPE, text=True)
    line = rx.stdout.readline()
    if not line.startswith("READY"):
        rx.kill()
        raise RuntimeError(f"receiver failed to start: {line!r}")
    tx = subprocess.run(
        _module("hfec.sender", "--dest", f"127.0.0.1:{port}", "--mode", mode,
                "--out", str(out_dir / "sender.json"), *_stream_args(stream)),
        cwd=ROOT)
    if tx.returncode != 0:
        rx.kill()
        raise RuntimeError("sender failed")
    if rx.wait(timeout=stream.duration_s + 60) != 0:
        raise RuntimeError("receiver failed")
    sender = json.loads((out_dir / "sender.json").read_text())
    receiver = json.loads((out_dir / "receiver.json").read_text())
    metrics = {"mode": mode, "stream": to_dict(stream), **final_metrics(sender, receiver)}
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Run one sender/receiver experiment")
    ap.add_argument("--mode", default="plain")
    ap.add_argument("--port", type=int, default=50000)
    ap.add_argument("--name", default=None, help="results sub-folder (default: timestamped)")
    add_dataclass_args(ap, StreamCfg)
    args = ap.parse_args(argv)
    stream = dataclass_from_args(StreamCfg, args)
    name = args.name or time.strftime(f"{args.mode}_%Y%m%d_%H%M%S")
    metrics = run_one(stream, args.mode, ROOT / "results" / name, args.port)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
