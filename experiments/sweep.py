"""Parameter sweeps: expand a YAML grid into runs, execute them in parallel, collect a summary.

    python -m experiments.sweep experiments/configs/expA_loss.yaml --workers 4
    python -m experiments.sweep experiments/configs/smoke.yaml --seeds 1 --duration 5

YAML format::

    name: expA_loss
    description: free text
    base:                      # fixed settings for every run (any run parameter, see below)
      duration_s: 20
      rtt_ms: 50
    seeds: [1, 2, 3, 4, 5]     # each grid point is repeated once per seed (same seed = same loss pattern)
    grid:                      # cartesian product
      mode: [plain, hybrid]
      loss_pct: [0, 5, 10]
    schedule:                  # optional: forward impairment changes during the run (see run_one)
      - {t: 10, loss_pct: 5}

Run parameters: ``mode``; stream fields (duration_s, deadline_ms, fps, bitrate_kbps, ...);
path knobs (loss_pct, burst, burst_len, rtt_ms, jitter_ms, reorder, rev_loss_pct); FEC fields
with a ``fec_`` prefix (fec_k, fec_n, fec_depth, fec_target_loss, ...).

Runs are resumable: a run whose metrics.json exists is skipped. Each worker uses its own block
of UDP ports. Results: results/<name>/<run_id>/... and results/<name>/summary.csv (one row per run).
"""

from __future__ import annotations

import argparse
import itertools
import json
import queue
import re
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import fields
from pathlib import Path

import pandas as pd
import yaml

from experiments.run_one import ROOT, path_impairments, run_one
from hfec.config import FecCfg, StreamCfg

PATH_KNOBS = ("loss_pct", "burst", "burst_len", "rtt_ms", "jitter_ms", "reorder", "rev_loss_pct")
STREAM_FIELDS = {f.name for f in fields(StreamCfg)}
FEC_FIELDS = {f.name for f in fields(FecCfg)}
# below Windows' dynamic port range (49152-65535): ports there can be taken by other programs at any time
BASE_PORT = 41000
PORT_STRIDE = 10


def expand(cfg: dict, seeds: list[int] | None = None) -> list[dict]:
    """All runs of an experiment: base settings + one grid point + one seed."""
    grid = cfg.get("grid", {})
    keys = list(grid)
    runs = []
    for values in itertools.product(*(grid[k] for k in keys)):
        point = dict(zip(keys, values))
        for seed in seeds or cfg.get("seeds", [1]):
            runs.append({**cfg.get("base", {}), **point, "seed": seed})
    return runs


def run_id(params: dict, grid_keys: list[str]) -> str:
    parts = [f"{k}={params[k]}" for k in grid_keys] + [f"seed={params['seed']}"]
    return re.sub(r"[^A-Za-z0-9=._-]+", "_", "__".join(parts))


def execute(params: dict, out_dir: Path, port: int, schedule: list[dict] | None) -> dict:
    unknown = set(params) - STREAM_FIELDS - set(PATH_KNOBS) - {"mode"} - {f"fec_{f}" for f in FEC_FIELDS}
    if unknown:
        raise ValueError(f"unknown run parameters {sorted(unknown)}")
    stream = StreamCfg(**{k: v for k, v in params.items() if k in STREAM_FIELDS})
    fec = FecCfg(**{k[4:]: v for k, v in params.items() if k.startswith("fec_")})
    fwd, rev = path_impairments(**{k: params[k] for k in PATH_KNOBS if k in params}, seed=stream.seed)
    return run_one(stream, params["mode"], out_dir, port, fwd, rev, fec, schedule)


def flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        elif isinstance(v, list):
            out[key] = json.dumps(v)
        else:
            out[key] = v
    return out


def summarise(exp_dir: Path, runs: list[tuple[str, dict]]) -> pd.DataFrame:
    rows = []
    for rid, params in runs:
        path = exp_dir / rid / "metrics.json"
        if path.exists():
            m = json.loads(path.read_text())
            rows.append({"run_id": rid, **{f"param.{k}": v for k, v in params.items()}, **flatten(m)})
    df = pd.DataFrame(rows)
    df.to_csv(exp_dir / "summary.csv", index=False)
    return df


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Run a parameter sweep from a YAML file")
    ap.add_argument("config")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=None, help="only use the first N seeds")
    ap.add_argument("--duration", type=float, default=None, help="override duration_s (smoke tests)")
    ap.add_argument("--filter", action="append", default=[], help="key=value: only matching runs")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    cfg = yaml.safe_load(Path(args.config).read_text())
    seeds = cfg.get("seeds", [1])[: args.seeds] if args.seeds else None
    runs = expand(cfg, seeds)
    if args.duration:
        runs = [{**r, "duration_s": args.duration} for r in runs]
    for f in args.filter:
        k, v = f.split("=", 1)
        runs = [r for r in runs if str(r.get(k)) == v]
    grid_keys = list(cfg.get("grid", {}))
    exp_dir = ROOT / "results" / cfg["name"]
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    todo = [(run_id(r, grid_keys), r) for r in runs]
    pending = [(rid, r) for rid, r in todo if not (exp_dir / rid / "metrics.json").exists()]
    est = len(pending) * (max(r.get("duration_s", 20) for _, r in todo) + 6) / max(1, args.workers) / 60
    print(f"{cfg['name']}: {len(todo)} runs, {len(todo) - len(pending)} done, {len(pending)} to go "
          f"(~{est:.0f} min with {args.workers} workers)", flush=True)
    if args.dry_run:
        for rid, _ in pending[:20]:
            print("  ", rid)
        return

    ports: queue.Queue[int] = queue.Queue()
    for i in range(args.workers):
        ports.put(BASE_PORT + PORT_STRIDE * i)
    failures = []

    def job(rid: str, params: dict) -> str:
        port = ports.get()
        try:
            for attempt in range(2):
                try:
                    execute(params, exp_dir / rid, port, cfg.get("schedule"))
                    return rid
                except Exception:
                    if attempt == 1:
                        raise
                    time.sleep(1)
        finally:
            ports.put(port)

    t0 = time.time()
    with ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(job, rid, p): rid for rid, p in pending}
        for i, fut in enumerate(as_completed(futures), 1):
            rid = futures[fut]
            try:
                fut.result()
                status = "ok"
            except Exception:
                failures.append(rid)
                (exp_dir / f"FAILED_{rid}.txt").write_text(traceback.format_exc())
                status = "FAILED"
            print(f"[{i}/{len(pending)}] {status} {rid} ({(time.time() - t0) / 60:.1f} min)", flush=True)
    df = summarise(exp_dir, todo)
    print(f"summary: {len(df)} runs -> {exp_dir / 'summary.csv'}; failures: {len(failures)}")


if __name__ == "__main__":
    main()
