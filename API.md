# Control & Metrics API (v1.2)

Interface between the frontend and the system. Implemented in `api/server.py`, tested end to end
in `tests/test_api.py`. A bare-bones reference client is `api/static/test.html`.

```
python -m api.server [--host 127.0.0.1] [--port 8765]
```

| What | Where |
|---|---|
| WebSocket (live push + commands) | `ws://127.0.0.1:8765/ws` |
| WebSocket (received audio, binary) | `ws://127.0.0.1:8765/ws/audio` (section 4a) |
| HTTP API | `http://127.0.0.1:8765/api/...` (CORS: `Access-Control-Allow-Origin: *`) |
| Received video (MJPEG, `source = "video"`) | `http://127.0.0.1:8765/video.mjpg` (use as `<img src>`) |
| Test page | `http://127.0.0.1:8765/` |

Conventions: UTF-8 JSON objects. Times in milliseconds unless the name says otherwise (`t` is in
seconds). Ratios are 0..1, percentages 0..100. `null` means "not defined yet" (e.g. no packets
in the window). `//` comments in the examples are documentation only.

## 1. Model

At most one **session** runs at a time: receiver, impairment proxy and sender processes on local
ports 52000-52002, each pushing telemetry to the server every 200 ms. A session runs until `stop`.
Channel settings change **live**; any other change **restarts** the session (about 0.5-3 s gap,
reported with an `event: restarted`). When a session ends, its final metrics are computed exactly
as in the experiments and saved to `results/live_<session_id>/metrics.json`.

## 2. Client -> server commands

Send over the WebSocket, or `POST /api/control` with the same JSON body. Every command may carry an
`id`; it is echoed in the `ack`.

### `start`: start a session (stops a running one first)
```json
{
  "cmd": "start", "id": 1,
  "config": {
    "mode": "hybrid",          // "plain" | "fixed_fec" | "arq" | "bolot" | "hybrid"
                               // ablations: "arq_dl" | "fec_arq" | "hybrid_noburst" | "hybrid_nointerleave"
    "source": "synthetic",     // "synthetic" | "video"
    "video_path": null,        // video file for source "video"; null = assets/demo.mp4
    "fps": 30,
    "bitrate_kbps": 2000,      // synthetic source only (a video's bitrate is measured from the file)
    "deadline_ms": 150,        // playout budget D
    "target_loss": 0.005,      // controller target for residual packet loss (adaptive modes)
    "seed": 1,                 // loss pattern seed
    "loss_pct": 5.0,           // live: mean loss rate on the data path, 0 <= x < 100
    "burst": true,             // live: false = independent loss, true = Gilbert-Elliott bursts
    "burst_len": 4.0,          // live: mean burst length in packets (>= 1), used when burst = true
    "rtt_ms": 50,              // live: emulated round-trip time (half added in each direction)
    "jitter_ms": 5,            // live: std-dev of extra one-way delay
    "reorder": false           // live: let jitter reorder packets
  }
}
```
Every field is optional; missing fields keep their current value (the defaults above at server start).
Unknown keys, wrong types or out-of-range values are rejected with an error `ack`.

### `set`: change settings
```json
{ "cmd": "set", "id": 2, "params": { "loss_pct": 10, "burst": true, "burst_len": 6, "rtt_ms": 150 } }
```
- Live (no restart): `loss_pct`, `burst`, `burst_len`, `rtt_ms`, `jitter_ms`, `reorder`.
- Restart: `mode`, `source`, `video_path`, `fps`, `bitrate_kbps`, `deadline_ms`, `target_loss`, `seed`.
- Without a running session, `set` only updates the stored config used by the next `start`.

### `stop`
```json
{ "cmd": "stop", "id": 3 }
```
Ends the session gracefully (the sender stops, receiver and proxy drain), then `event: finished`.

### `get_state`
```json
{ "cmd": "get_state", "id": 4 }
```

## 3. Server -> client messages

### `ack`: reply to every command
```json
{ "type": "ack", "id": 2, "ok": true, "error": null }
{ "type": "ack", "id": 5, "ok": false, "error": "unknown config keys: ['bogus']" }
```
Over HTTP the ack is the response body (status 200 if ok, 400 otherwise).

### `state`: on connect and after every command (to all clients)
```json
{
  "type": "state",
  "running": true,
  "session_id": "2026-11-01T10-15-02",          // null when idle
  "config": { "mode": "hybrid", "source": "synthetic", "video_path": null, "fps": 30, "bitrate_kbps": 2000,
              "deadline_ms": 150, "loss_pct": 5.0, "burst": true, "burst_len": 4.0, "rtt_ms": 50,
              "jitter_ms": 5, "reorder": false, "seed": 1, "target_loss": 0.005 },
  "modes": ["plain", "fixed_fec", "arq", "bolot", "hybrid"],
  "ablation_modes": ["arq_dl", "fec_arq", "hybrid_noburst", "hybrid_nointerleave"]
}
```

### `metrics`: every 200 ms while a session runs
`window` covers the last 1 s (for live charts), `total` the whole session so far.
```json
{
  "type": "metrics",
  "t": 12.4,                              // seconds since the session started
  "session_id": "2026-11-01T10-15-02",
  "window": {
    "ontime_pkt_ratio": 0.996,            // source packets usable by their deadline / packets due
    "ontime_frame_ratio": 0.98,           // complete frames at playout / frames due (incl. wholly lost)
    "raw_pdr": 0.95,                      // originals that arrived / packets sent (approximate live)
    "overhead_pct": 18.5,                 // (parity + retransmission bytes) / data bytes
    "wire_loss": 0.051,                   // fraction dropped by the proxy (ground truth)
    "goodput_kbps": 1985.0,               // media bytes delivered on time
    "jitter_ms": 2.1,                     // RFC 3550 interarrival jitter (current value)
    "latency_ms": { "mean": 41.2, "p50": 38.0, "p95": 72.5, "p99": 95.1 }   // capture -> usable
  },
  "total": {
    "ontime_pkt_ratio": 0.995, "ontime_frame_ratio": 0.975, "raw_pdr": 0.949, "overhead_pct": 17.9,
    "wire_loss": 0.050, "goodput_kbps": 1990.3, "jitter_ms": 2.1,
    "latency_ms": null,                   // whole-session percentiles: see the final result
    "src_pkts": 2604, "frames_sent": 372, "frames_lost": 1,
    "recovered_fec": 92, "recovered_arq": 37,
    "not_ontime": 13,                     // packets due that were not usable in time
    "retx_sent": 41, "retx_dropped_late": 3,   // NACKed packets the sender refused: too late
    "late_retx": 0,                       // retransmissions that arrived after the deadline
    "useless_retx": 2,                    // late ones + retransmissions of packets already usable
    "nack_requests": 44,
    "decisions": { "wait_fec": 60, "nack": 44, "skip": 13 },     // receiver's per-packet choices
    "skip_kind": { "at_detection": 6, "after_nack": 6, "after_fec_wait": 1 }
  },
  "controller": {
    "k": 8, "n": 10, "depth": 2,          // current FEC block and interleaving depth (n = k: no FEC)
    "loss_est": 0.048,                    // estimated mean loss p / (p + r)        (adaptive modes)
    "burst_est": 3.7,                     // estimated mean burst length 1 / r       (adaptive modes)
    "p_est": 0.013, "r_est": 0.27,        // Gilbert-Elliott transition probabilities (adaptive modes)
    "rtt_ms": 52.3,                       // RTT used for deadline decisions (SRTT + 4 RTTVAR)
    "arq_attempts": 1,                    // retransmission attempts that fit the deadline (adaptive)
    "predicted_residual": 0.004           // model-predicted residual loss            (adaptive modes)
  },
  "channel": {                            // what the proxy is doing (ground truth)
    "loss_pct": 5.0, "burst": true, "burst_len": 4.0, "rtt_ms": 50, "jitter_ms": 5,
    "measured_loss": 0.051, "measured_burst_len": 3.9
  },
  "video": { "frames_shown": 361, "frames_concealed": 11, "audio": true }   // only when source = "video";
                                          // audio: the received frames carry sound
}
```
Notes:
- `controller` fields marked "adaptive modes" are `null` for `plain`, `fixed_fec`, `arq`, `arq_dl`,
  `fec_arq`; `k`, `n`, `depth` are `null` for modes without FEC. Until the adaptive controller has
  seen enough packets (~1.5 s) it shows the starting code (10, 12, 1) and `null` estimates.
- On-time ratios are counted at each frame's playout deadline, so they lag real time by `deadline_ms`
  and have no in-flight bias. Lost frames assume the previous frame's packet count.
- The first second of a session can show noisy ratios (few packets).

### `event`
```json
{ "type": "event", "event": "started", "session_id": "2026-11-01T10-15-02" }
{ "type": "event", "event": "restarted", "session_id": "2026-11-01T10-16-40", "changed": ["mode"] }
{ "type": "event", "event": "finished", "result_dir": "results/live_2026-11-01T10-15-02", "result": { ... } }
{ "type": "event", "event": "error", "message": "a session process exited unexpectedly" }
```
`result` is the final result object (section 5), or `null` if the session could not be evaluated.

## 4a. Received audio (`/ws/audio`)

With `source = "video"` and a video file that has a sound track (PyAV installed), every frame
carries the audio that plays during it: the sender packs `b"HFAV" | jpeg_len u32 | sample_rate u32 |
JPEG | PCM` (16 kHz mono, signed 16-bit little-endian; see `hfec/media.py`) and the protocol treats
that payload as one frame, so the sound gets exactly the same FEC/ARQ protection and deadline as the
picture. The server forwards each played-out frame's slice to every client of `/ws/audio`, in
playout order, as one binary message:

```
frame_id u32 | ok u8 | sample_rate u32 | samples u32 | PCM (2 * samples bytes, only when ok = 1)
```
(header fields in network byte order). `ok = 0` is a frame that missed its deadline: play
`samples` of silence, so the gap is audible and the timeline stays in step. `sample_rate` makes a
slice last exactly one frame interval of the stream (16000 Hz when the stream fps equals the file's).
The socket sends nothing until a video session with sound is running; client messages are ignored.

## 4. HTTP endpoints

| Method | Path | Result |
|---|---|---|
| GET | `/api/state` | the `state` message |
| POST | `/api/control` | body: any command; returns its `ack` (400 on error) |
| GET | `/api/metrics` | the latest `metrics` message (`null` when idle) |
| GET | `/api/results/latest` | final result of the last finished session (`null` if none) |
| GET | `/api/video/latest.jpg` | latest complete, on-time received frame (404 if none) |
| GET | `/video.mjpg` | MJPEG stream of received frames (concealed frames are skipped: the image freezes) |
| POST | `/api/video/upload` | raw file body, header `X-Filename: clip.mp4`; saves to `assets/uploads/` and returns `{ok, error, video_path, name, bytes, fps, frames, width, height}` (400 on a bad type, an undecodable file, or more than 500 MB). Pass `video_path` to `start`/`set` with `source: "video"` |
| GET | `/api/video/source` | the configured source video file, for side-by-side playback; `?default=1` always gives `assets/demo.mp4` (only files under `assets/`; 404 otherwise) |
| GET | `/api/video/source.mjpg` | the source video decoded with OpenCV and streamed as MJPEG at its frame rate (max 30 fps), looped; works for codecs browsers cannot play. Same `?default=1`, plus `?path=` (an uploaded `video_path`) and `?width=` (default 320, like the sender) |
| GET | `/` | test page |

## 5. Final result (`finished.result`, `/api/results/latest`)
```json
{
  "session_id": "2026-11-01T10-15-02",
  "config": { ... },                      // as in `state`
  "ontime_pkt_ratio": 0.995, "ontime_frame_ratio": 0.975, "raw_pdr": 0.949, "wire_loss": 0.05,
  "latency_ms": { "mean": 40.8, "p50": 37.6, "p95": 70.9, "p99": 96.0, "max": 140.2 },
  "jitter_ms": 2.0, "goodput_kbps": 1990.3, "overhead_pct": 17.9,
  "retx_sent": 41, "recovered_fec": 92, "recovered_arq": 37, "skipped": 13, "late_retx": 0,
  "useless_retx": 2, "nack_requests": 44, "retx_dropped_late": 3,
  "decisions": { "wait_fec": 60, "nack": 44, "skip": 13 },
  "frames_sent": 372, "src_pkts": 2604,
  "channel": { "loss_rate": 0.05, "mean_burst_len": 3.9 },
  "result_dir": "results/live_2026-11-01T10-15-02"
}
```
`skipped` = source packets that never became usable. Metric definitions: docstring of `hfec/metrics.py`.

## Changelog
- v1.2: received audio: `/ws/audio`, `metrics.video.audio`, the `HFAV` frame payload (section 4a).
- v1.1: video upload (`POST /api/video/upload`) and source playback (`GET /api/video/source`, `GET /api/video/source.mjpg`).
- v1.0 (Stage 7): implemented. Changes from the drafts: `start`/`set` accept `target_loss` and `seed`;
  `state` adds `ablation_modes`, `session_id` is `null` when idle; `metrics` adds `session_id` and
  `video`; `total.latency_ms` is `null` (percentiles are in the final result); `total` reports
  `not_ontime` and `frames_lost` (the final result keeps `skipped`); events carry `session_id`,
  `changed`, `result`; video endpoints added. The RTT safety margin no longer adds the RFC 3550
  jitter (it was double-counting delay variation already inside SRTT + 4 RTTVAR).
- v0.3 (Stage 5), v0.2 (Stage 4), v0.1 (Stage 1): drafts.
