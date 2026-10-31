# Loss-Adaptive, Deadline-Aware Hybrid FEC/ARQ for Real-Time Streams over UDP

Network Programming AAT (23CS7PCNWP), B.M.S. College of Engineering.

Live media/sensor frames are sent over UDP with a playout deadline. The system combines
forward error correction (Reed–Solomon / XOR parity, interleaved across frames) and
NACK-based retransmission. It picks per packet whichever recovery still meets the deadline,
and sizes the FEC from an online Gilbert–Elliott burst-loss estimate and an analytical
RTT/deadline model.

## Status

| Stage | Content | State |
|---|---|---|
| 0 | scaffold, high-resolution clock | done |
| 1 | packet format, plain UDP sender/receiver, playout deadline metrics | done |
| 2 | impairment proxy (Bernoulli / Gilbert–Elliott loss, delay, jitter) | done |
| 3 | FEC codec (GF(256), XOR, Reed–Solomon), fixed-FEC mode | done |
| 4 | feedback, ARQ with deadline check, recovery engine | done |
| 5 | GE estimator, analytical model, adaptive controller, Bolot baseline | done |
| 6 | metrics, experiment runner, plots | done |
| 7 | control/metrics API (see `API.md`), test page | done |
| 8 | full experiments A, B, C, E (657 runs), all figures and tables | done |
| 9 | report (`final docs/`), built from the results | draft: team names, USNs to fill in |

## Setup (Windows, Python 3.11)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```powershell
# unit + integration tests
python -m pytest

# one run: sender -> impairment proxy -> receiver over loopback, results in results/<name>/
python -m experiments.run_one --mode plain --duration-s 10 --deadline-ms 150 `
    --loss-pct 10 --burst true --burst-len 4 --rtt-ms 50 --jitter-ms 5

# fixed FEC: RS(10,12), interleaving depth 1 (change with --fec-k/--fec-n/--fec-depth)
python -m experiments.run_one --mode fixed_fec --fec-k 10 --fec-n 12 --fec-depth 1 --loss-pct 5 --rtt-ms 50

# ARQ: naive (arq), deadline-aware (arq_dl), fixed FEC + deadline-aware ARQ (fec_arq)
python -m experiments.run_one --mode arq --loss-pct 5 --rtt-ms 150 --deadline-ms 150

# adaptive modes: ours (hybrid) and the loss-rate-only baseline (bolot); target residual loss q*
python -m experiments.run_one --mode hybrid --fec-target-loss 0.005 --loss-pct 5 --burst true --rtt-ms 50

# model checks: analytic vs Monte Carlo, controller decision maps -> report/tables/
python -m experiments.model_check

# proxy validation table (configured vs measured) -> report/tables/proxy_validation.*
python -m experiments.validate_proxy

# FEC codec speed table -> report/tables/fec_speed.*
python -m experiments.bench_fec

# or start the processes by hand (proxy settings can be changed live on its UDP control port)
python -m hfec.receiver --listen 127.0.0.1:50000
python -m hfec.proxy --listen 127.0.0.1:50001 --forward 127.0.0.1:50000 --fwd-loss-pct 5 --fwd-delay-ms 25 --rev-delay-ms 25
python -m hfec.sender --dest 127.0.0.1:50001 --duration-s 10

# experiments: YAML sweeps (parallel, resumable) -> results/<name>/summary.csv
python -m experiments.sweep experiments/configs/expA_loss.yaml --workers 4         # ~32 min
python -m experiments.sweep experiments/configs/expB_rtt_deadline.yaml --workers 4 # ~24 min
python -m experiments.sweep experiments/configs/expC_adapt.yaml --workers 4        # ~3 min
python -m experiments.sweep experiments/configs/expE_ablation.yaml --workers 4     # ~13 min
python -m experiments.sweep experiments/configs/smoke.yaml --duration 5            # pipeline check

# flag runs with disturbed timing (sleep, stalls, battery power); --delete, then rerun the sweep
python -m experiments.check_runs expA_loss expB_rtt_deadline expC_adapt expE_ablation

# all report figures (report/figures/F*.png|pdf) and tables (report/tables/T*.csv|md|tex)
python -m experiments.plot

# report: drawings, live-dashboard screenshot, Word document (+ TOC update and PDF via Word)
python -m report.diagrams
python scripts/screenshot_dashboard.py
python -m report.build_report
powershell -ExecutionPolicy Bypass -File report\finalize_word.ps1 "final docs\NP_AAT_Report_Hybrid_FEC_ARQ.docx"

# live demo: control/metrics server + test page at http://127.0.0.1:8765/ (frontend API: API.md)
python scripts/make_demo_video.py        # once: creates assets/demo.mp4 for source = "video"
python -m api.server

# check timer accuracy on this machine
python scripts/timer_check.py
```

## Layout

```
hfec/         core package: protocol, clock, net, source, sender, receiver, metrics, channel, proxy, policy,
              estimator (RTT, loss transitions, Gilbert), model (analytical), controller, recovery (decisions)
hfec/fec/     GF(256) arithmetic, XOR and Cauchy Reed–Solomon codecs, interleaved block builder/decoder
experiments/  run_one.py (one run), sweeps, run checks, plotting
api/          control/metrics server (WebSocket + HTTP, see API.md) and the bare-bones test page
tests/        pytest suite
scripts/      helper scripts (timer check, demo video, dashboard screenshot)
report/       figures, tables, diagrams, and the Word report builder
final docs/   the generated report (.docx and .pdf)
API.md        JSON interface for the frontend
```

## Timing notes (Windows)

asyncio's default clock on Windows is `GetTickCount64` (15.6 ms resolution), so a 2 ms sleep takes
~16 ms. All processes run on `hfec.clock.PreciseLoop` (a `perf_counter` clock plus `timeBeginPeriod(1)`),
which brings the sleep error down to about 0.5 ms (p50) and 1.2 ms (p95). `scripts/timer_check.py` shows both.

Run experiments **on mains power with sleep disabled**. On battery, Windows coalesces timers and the
proxy releases delayed packets about 12 ms late (p95) instead of about 1.5 ms; `experiments/check_runs.py`
flags such runs. Sweep ports start at 41000, below Windows' dynamic port range (49152-65535).
