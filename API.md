# Control & Metrics API (DRAFT v0.1)

> Status: **draft** written in Stage 1 so frontend work can start in parallel. The server
> (`api/server.py`) is built in Stage 7. Field names below are already the names used by
> `hfec/metrics.py`; any change before Stage 7 will be listed in the changelog at the bottom.

- Server: `python -m api.server --host 127.0.0.1 --port 8765`
- WebSocket: `ws://127.0.0.1:8765/ws`  (live metrics push + commands)
- HTTP: `http://127.0.0.1:8765/api/...` (same commands, for clients that prefer REST)
- Test page: `http://127.0.0.1:8765/`
- All messages are UTF-8 JSON objects. Times are in milliseconds unless the name says otherwise.
  Ratios are 0..1, percentages are 0..100. A value is `null` when it is not defined yet (e.g. no packets).
- `//` comments in the examples are documentation only; real messages contain no comments.

## 1. Client → server commands

Every command has `cmd`; `id` is optional and echoed back in the `ack`.

### `start`: start a streaming session (stops a running one first)
```json
{
  "cmd": "start", "id": 1,
  "config": {
    "mode": "hybrid",            // "plain" | "fixed_fec" | "arq" | "bolot" | "hybrid"
                                 // ablations: "arq_dl" (deadline-aware ARQ), "fec_arq" (fixed FEC + deadline-aware ARQ),
                                 // "hybrid_noburst" (loss-rate-only model), "hybrid_nointerleave" (depth 1)
    "target_loss": 0.005,        // controller target for residual packet loss (adaptive modes)
    "source": "synthetic",       // "synthetic" | "video"
    "video_path": null,          // file path when source = "video"
    "fps": 30, "bitrate_kbps": 2000,
    "deadline_ms": 150,          // playout budget D
    "loss_pct": 5.0,             // mean loss rate on the data path
    "burst": true,               // false = independent (Bernoulli) loss, true = Gilbert-Elliott
    "burst_len": 4.0,            // mean burst length in packets (used when burst = true)
    "rtt_ms": 50,                // emulated round-trip time (half added in each direction)
    "jitter_ms": 5,              // std-dev of extra one-way delay
    "reorder": false,            // allow jitter to reorder packets
    "seed": 1
  }
}
```
Every field in `config` is optional; missing fields keep their current value (defaults shown above).

### `set`: change parameters of the running session
```json
{ "cmd": "set", "id": 2, "params": { "loss_pct": 10, "burst": true, "burst_len": 6, "rtt_ms": 150 } }
```
- Applied live (no restart): `loss_pct`, `burst`, `burst_len`, `rtt_ms`, `jitter_ms`, `reorder`.
- Applied by restarting sender and receiver (≈ 0.5 s gap, reported as `event: restarted`): `mode`, `deadline_ms`, `fps`, `bitrate_kbps`, `source`, `video_path`.

### `stop`
```json
{ "cmd": "stop", "id": 3 }
```

### `get_state`
```json
{ "cmd": "get_state", "id": 4 }
```
Answered with a `state` message.

## 2. Server → client messages

### `ack`: reply to every command
```json
{ "type": "ack", "id": 2, "ok": true, "error": null }
```

### `state`: sent on connect, on `get_state`, and after every start/stop/set
```json
{
  "type": "state",
  "running": true,
  "session_id": "2026-11-01T10-15-02",
  "config": { "mode": "hybrid", "source": "synthetic", "fps": 30, "bitrate_kbps": 2000,
              "deadline_ms": 150, "loss_pct": 5.0, "burst": true, "burst_len": 4.0,
              "rtt_ms": 50, "jitter_ms": 5, "reorder": false, "video_path": null, "seed": 1 },
  "modes": ["plain", "fixed_fec", "arq", "bolot", "hybrid"]
}
```

### `metrics`: pushed about every 200 ms while running
`window` covers the last 1 s (good for live charts); `total` covers the whole session.
```json
{
  "type": "metrics",
  "t": 12.4,                         // seconds since session start
  "window": {
    "ontime_pkt_ratio": 0.996, "ontime_frame_ratio": 0.98, "raw_pdr": 0.95,
    "latency_ms": { "mean": 41.2, "p50": 38.0, "p95": 72.5, "p99": 95.1 },
    "jitter_ms": 2.1, "goodput_kbps": 1985.0, "overhead_pct": 18.5,
    "wire_loss": 0.051
  },
  "total": {
    "ontime_pkt_ratio": 0.995, "ontime_frame_ratio": 0.975, "raw_pdr": 0.949,
    "latency_ms": { "mean": 40.8, "p50": 37.6, "p95": 70.9, "p99": 96.0 },
    "jitter_ms": 2.0, "goodput_kbps": 1990.3, "overhead_pct": 17.9, "wire_loss": 0.050,
    "src_pkts": 2604, "frames_sent": 372,
    "retx_sent": 41, "recovered_fec": 92, "recovered_arq": 37, "skipped": 13, "late_retx": 0,
    "useless_retx": 2, "nack_requests": 44, "retx_dropped_late": 3,
    "decisions": { "wait_fec": 60, "nack": 44, "skip": 13 },
    "skip_kind": { "at_detection": 6, "after_nack": 6, "after_fec_wait": 1 },
    "dup_retx_by_via": { "fec": 2 }
  },
  "controller": {                    // null fields for modes that have no controller
    "k": 8, "n": 10, "depth": 2,     // current FEC block and interleaving depth (n = k means no FEC)
    "loss_est": 0.048,               // estimated mean loss rate (p / (p + r))
    "burst_est": 3.7,                // estimated mean burst length (1 / r)
    "p_est": 0.013, "r_est": 0.27,   // Gilbert-Elliott transition probabilities
    "rtt_ms": 52.3,                  // smoothed RTT
    "arq_attempts": 1,               // m: retransmission attempts that fit in the deadline
    "predicted_residual": 0.004      // model-predicted residual loss for the chosen (k, n, depth)
  },
  "channel": {                       // ground truth from the impairment proxy
    "loss_pct": 5.0, "burst": true, "burst_len": 4.0, "rtt_ms": 50, "jitter_ms": 5,
    "measured_loss": 0.051, "measured_burst_len": 3.9
  }
}
```

### `event`
```json
{ "type": "event", "event": "started" }            // also: "stopped", "restarted", "finished"
{ "type": "event", "event": "error", "message": "receiver exited with code 1" }
{ "type": "event", "event": "finished", "result_dir": "results/live_2026-11-01T10-15-02" }
```

## 3. HTTP endpoints

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/state` | the `state` message |
| POST | `/api/control` | any command object from section 1; returns the `ack` |
| GET | `/api/metrics` | the latest `metrics` message (polling alternative to WebSocket) |
| GET | `/api/results/latest` | final per-run metrics JSON of the last finished session |
| GET | `/` | bare-bones test page |

## 4. Metric definitions
See the docstring at the top of `hfec/metrics.py` (on-time ratios, raw PDR, latency, RFC 3550 jitter,
goodput, overhead). `skipped` = source packets that never became usable; `late_retx` = retransmissions
that arrived after their deadline; `useless_retx` = late ones plus retransmissions of packets that
were already usable (e.g. rebuilt by FEC meanwhile); `retx_dropped_late` = NACKed packets the sender
refused to resend because they could no longer arrive in time; `decisions` counts the receiver's
per-packet choices (`wait_fec`, `nack`, `skip`; a packet can be decided more than once);
`skip_kind` says when packets were given up (immediately, after a lost retransmission, or after
waiting for FEC); `dup_retx_by_via` says how already-usable packets that were retransmitted
anyway had become usable (`orig`, `fec`, `arq`).

## Changelog
- v0.1 (Stage 1): first draft.
- v0.2 (Stage 4): ablation modes `arq_dl`, `fec_arq`; `total` gains `useless_retx`, `nack_requests`,
  `retx_dropped_late`, `decisions`.
- v0.3 (Stage 5): modes `bolot`, `hybrid` live; ablations `hybrid_noburst`, `hybrid_nointerleave`;
  config `target_loss`; `total` gains `skip_kind`, `dup_retx_by_via`.
