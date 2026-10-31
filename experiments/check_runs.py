"""Flag runs whose timing was disturbed (the laptop slept, stalled, or ran on battery).

A healthy run never has a source packet usable later than its deadline plus a few RTTs (a stall shows
latencies of seconds or minutes), and the proxy releases delayed packets within about 1.5 ms of their
due time (p95). On battery, Windows coalesces timers and that lateness grows to about 12 ms, which
adds delay the experiment did not ask for. Flagged runs can be deleted (--delete) and rerun with the
resumable sweep.

    python -m experiments.check_runs expA_loss expB_rtt_deadline [--delete]
"""

import argparse
import json
import shutil
from pathlib import Path

RESULTS = Path("results")
MAX_LATENCY_MS = 2000.0      # far above any deadline (<= 300 ms) plus retransmission tries
MAX_TIMER_LATE_MS = 3.0      # proxy release lateness p95; healthy runs measure about 1.5 ms


def bad_runs(exp: str) -> list[tuple[Path, str]]:
    out = []
    for d in sorted((RESULTS / exp).iterdir()):
        if not d.is_dir():
            continue
        f = d / "metrics.json"
        if not f.exists():
            out.append((d, "no metrics.json"))
            continue
        m = json.loads(f.read_text(encoding="utf-8"))
        lat = (m.get("latency_ms") or {}).get("max")
        late = (m.get("channel") or {}).get("release_lateness_p95_ms")
        if lat is not None and lat > MAX_LATENCY_MS:
            out.append((d, f"max latency {lat:.0f} ms"))
        elif late is not None and late > MAX_TIMER_LATE_MS:
            out.append((d, f"proxy timer late {late:.1f} ms (p95)"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("experiments", nargs="+")
    ap.add_argument("--delete", action="store_true", help="delete flagged runs so the sweep reruns them")
    args = ap.parse_args()
    total = 0
    for exp in args.experiments:
        for d, why in bad_runs(exp):
            total += 1
            print(f"{exp}/{d.name}: {why}")
            if args.delete:
                shutil.rmtree(d)
    print(f"{total} flagged run(s)" + (" deleted" if args.delete and total else ""))


if __name__ == "__main__":
    main()
