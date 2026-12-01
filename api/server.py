"""Control & metrics server for the frontend. The JSON formats are specified in API.md.

    python -m api.server [--host 127.0.0.1] [--port 8765]

  WebSocket  /ws                  live `metrics` every 200 ms, `state`, `event`, `ack`; accepts commands
  HTTP       GET  /api/state      POST /api/control     GET /api/metrics     GET /api/results/latest
             GET  /video.mjpg     (MJPEG stream of the received video; source = "video")
  WebSocket  /ws/audio            binary: the received audio, one message per played-out frame
             GET  /api/video/latest.jpg
             POST /api/video/upload   (raw file body, X-Filename header) -> video_path for `start`/`set`
             GET  /api/video/source   the current source video file (assets/ only), for side-by-side playback
             GET  /api/video/source.mjpg   the same, decoded by OpenCV and streamed as MJPEG (any codec)
             GET  /               bare-bones test page (api/static/test.html)

A session runs the same three processes as the experiments (receiver, impairment proxy,
sender) on fixed local ports, each pushing telemetry to this server over UDP. Channel
settings change live through the proxy's control port; changing anything else restarts the
session. When a session stops, its final metrics are computed exactly as in the experiments.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import struct
import sys
import time
from collections import deque
from pathlib import Path

from aiohttp import WSMsgType, web

from hfec.clock import now_us, run
from hfec.config import ABLATION_MODES, MODES
from hfec.metrics import final_metrics
from hfec.net import open_udp
from hfec.media import unpack_av
from hfec.telemetry import FRAME_HDR, FRAME_MAGIC

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
ASSETS = ROOT / "assets"
DEFAULT_VIDEO = ASSETS / "demo.mp4"
UPLOADS = ASSETS / "uploads"
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
PUSH_INTERVAL_S = 0.2
WINDOW_S = 1.0
RECEIVER_PORT = 52000   # proxy: +1, proxy control: +2
# /ws/audio message: frame_id u32 | ok u8 | sample_rate u32 | samples u32 | PCM s16le mono (only when ok)
AUDIO_HDR = struct.Struct("!IBII")

DEFAULTS = {
    "mode": "hybrid", "source": "synthetic", "video_path": None, "fps": 30, "bitrate_kbps": 2000,
    "deadline_ms": 150, "loss_pct": 5.0, "burst": True, "burst_len": 4.0, "rtt_ms": 50, "jitter_ms": 5,
    "reorder": False, "seed": 1, "target_loss": 0.005,
}
TYPES = {"mode": str, "source": str, "video_path": (str, type(None)), "fps": (int, float),
         "bitrate_kbps": (int, float), "deadline_ms": (int, float), "loss_pct": (int, float), "burst": bool,
         "burst_len": (int, float), "rtt_ms": (int, float), "jitter_ms": (int, float), "reorder": bool,
         "seed": int, "target_loss": (int, float)}
LIVE_KEYS = {"loss_pct", "burst", "burst_len", "rtt_ms", "jitter_ms", "reorder"}


class CommandError(ValueError):
    pass


def safe_upload_name(name: str) -> str:
    """Keep only a plain, short file name: no directories, no odd characters."""
    stem, ext = Path(name or "video").stem, Path(name or "").suffix.lower()
    if ext not in VIDEO_EXTS:
        raise CommandError(f"unsupported video type {ext or '(none)'!r}; use one of {sorted(VIDEO_EXTS)}")
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in stem)[:60].strip("_") or "video"
    return f"{time.strftime('%Y%m%d-%H%M%S')}_{stem}{ext}"


def probe_video(path: Path) -> dict:
    """Check that OpenCV can decode the file; return its basic properties."""
    try:
        import cv2
    except ImportError as e:
        raise CommandError("opencv-python is not installed (pip install opencv-python)") from e
    cap = cv2.VideoCapture(str(path))
    try:
        ok, _ = cap.read()
        if not ok:
            raise CommandError("the file could not be decoded as a video")
        return {"fps": round(cap.get(cv2.CAP_PROP_FPS) or 0, 2), "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0),
                "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0), "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)}
    finally:
        cap.release()


def validate(params: dict) -> dict:
    unknown = set(params) - set(DEFAULTS)
    if unknown:
        raise CommandError(f"unknown config keys: {sorted(unknown)}")
    for k, v in params.items():
        if not isinstance(v, TYPES[k]) or (TYPES[k] is not bool and isinstance(v, bool)):
            raise CommandError(f"{k} has the wrong type: {v!r}")
    if "mode" in params and params["mode"] not in MODES + ABLATION_MODES:
        raise CommandError(f"unknown mode {params['mode']!r}")
    if "source" in params and params["source"] not in ("synthetic", "video"):
        raise CommandError("source must be 'synthetic' or 'video'")
    if not 0 <= params.get("loss_pct", 0) < 100:
        raise CommandError("loss_pct must be in [0, 100)")
    if params.get("burst_len", 1) < 1:
        raise CommandError("burst_len must be >= 1")
    for k in ("rtt_ms", "jitter_ms", "deadline_ms", "fps", "bitrate_kbps"):
        if params.get(k, 1) < 0:
            raise CommandError(f"{k} must be >= 0")
    return params


def proxy_params(cfg: dict) -> tuple[dict, dict]:
    """Forward and reverse impairment for the proxy (RTT split evenly; feedback path loss-free)."""
    common = {"delay_ms": cfg["rtt_ms"] / 2, "jitter_ms": cfg["jitter_ms"], "reorder": cfg["reorder"]}
    fwd = {**common, "loss_pct": cfg["loss_pct"], "burst": cfg["burst"], "burst_len": cfg["burst_len"]}
    return fwd, {**common, "loss_pct": 0.0}


class Session:
    """One run of receiver + proxy + sender with live telemetry."""

    def __init__(self, cfg: dict, telemetry_port: int) -> None:
        self.cfg = dict(cfg)
        self.id = time.strftime("%Y-%m-%dT%H-%M-%S")
        self.dir = ROOT / "results" / f"live_{self.id}"
        self.telemetry = f"127.0.0.1:{telemetry_port}"
        self.procs: dict[str, asyncio.subprocess.Process] = {}
        self.t0_us = 0
        self.stopping = False

    async def _spawn(self, role: str, *args: str, ready: bool = True) -> None:
        proc = await asyncio.create_subprocess_exec(sys.executable, "-m", f"hfec.{role}", *args, cwd=ROOT,
                                                    stdout=asyncio.subprocess.PIPE)
        self.procs[role] = proc
        if ready:
            line = (await asyncio.wait_for(proc.stdout.readline(), 15)).decode()
            if not line.startswith("READY"):
                raise RuntimeError(f"{role} failed to start: {line!r}")

    async def start(self) -> None:
        c = self.cfg
        self.dir.mkdir(parents=True, exist_ok=True)
        video = c["source"] == "video"
        video_path = c["video_path"] or str(DEFAULT_VIDEO)
        if video and not Path(video_path).exists():
            raise CommandError(f"video file not found: {video_path} (python scripts/make_demo_video.py makes one)")
        port = RECEIVER_PORT
        fwd, rev = proxy_params(c)
        await self._spawn("receiver", "--listen", f"127.0.0.1:{port}", "--mode", c["mode"],
                          "--target-loss", str(c["target_loss"]), "--max-runtime", "86400",
                          "--out", str(self.dir / "receiver.json"), "--telemetry", self.telemetry,
                          *(["--video-out"] if video else []))
        proxy_args = []
        for prefix, params in (("fwd-", fwd), ("rev-", rev)):
            for k, v in {**params, "seed": c["seed"]}.items():
                proxy_args += [f"--{prefix}{k.replace('_', '-')}", str(v)]
        await self._spawn("proxy", "--listen", f"127.0.0.1:{port + 1}", "--forward", f"127.0.0.1:{port}",
                          "--control", f"127.0.0.1:{port + 2}", "--max-runtime", "86400",
                          "--out", str(self.dir / "proxy.json"), "--telemetry", self.telemetry, *proxy_args)
        self.t0_us = now_us()
        await self._spawn("sender", "--dest", f"127.0.0.1:{port + 1}", "--mode", c["mode"],
                          "--duration-s", "86400", "--deadline-ms", str(int(c["deadline_ms"])),
                          "--fps", str(float(c["fps"])), "--bitrate-kbps", str(float(c["bitrate_kbps"])),
                          "--seed", str(c["seed"]), "--fec-target-loss", str(c["target_loss"]),
                          "--out", str(self.dir / "sender.json"), "--telemetry", self.telemetry,
                          *(["--video-path", video_path] if video else []), ready=False)

    async def proxy_set(self, params: dict) -> None:
        fwd, rev = proxy_params(params)
        loop = asyncio.get_running_loop()
        for direction, p in (("fwd", fwd), ("rev", rev)):
            reply = loop.create_future()

            class _Reply(asyncio.DatagramProtocol):
                def datagram_received(self, data, addr):
                    if not reply.done():
                        reply.set_result(json.loads(data))

            transport, _ = await open_udp(_Reply, ("127.0.0.1", 0))
            try:
                msg = {"cmd": "set", "dir": direction, "params": p}
                transport.sendto(json.dumps(msg).encode(), ("127.0.0.1", RECEIVER_PORT + 2))
                result = await asyncio.wait_for(reply, 2)
            finally:
                transport.close()
            if not result.get("ok"):
                raise CommandError(f"proxy rejected settings: {result.get('error')}")
        self.cfg.update(params)

    def alive(self) -> bool:
        return bool(self.procs) and all(p.returncode is None for p in self.procs.values())

    async def stop(self, sender_addr, graceful: bool = True) -> dict | None:
        """Ask the sender to finish, let receiver and proxy drain, then compute the final metrics."""
        self.stopping = True
        if not graceful:
            for proc in self.procs.values():
                if proc.returncode is None:
                    proc.kill()
        elif sender_addr is not None and self.procs.get("sender") and self.procs["sender"].returncode is None:
            transport, _ = await open_udp(asyncio.DatagramProtocol, ("127.0.0.1", 0))
            transport.sendto(json.dumps({"cmd": "stop"}).encode(), sender_addr)
            transport.close()
        for role in ("sender", "receiver", "proxy"):
            proc = self.procs.get(role)
            if proc is None:
                continue
            try:
                await asyncio.wait_for(proc.wait(), 15)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
        try:
            sender = json.loads((self.dir / "sender.json").read_text())
            receiver = json.loads((self.dir / "receiver.json").read_text())
            proxy = json.loads((self.dir / "proxy.json").read_text())
        except (OSError, ValueError):
            return None
        metrics = {"session_id": self.id, "config": self.cfg, **final_metrics(sender, receiver),
                   "channel": {"loss_rate": proxy["fwd"]["loss_rate"], "mean_burst_len": proxy["fwd"]["mean_burst_len"]},
                   "result_dir": str(self.dir.relative_to(ROOT))}
        (self.dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
        return metrics


def _diff(cur: dict | None, base: dict | None, key: str) -> float:
    if cur is None or cur.get(key) is None:
        return 0.0
    return cur[key] - ((base or {}).get(key) or 0)


def _ratio(a: float, b: float) -> float | None:
    return a / b if b > 0 else None


class Server:
    def __init__(self) -> None:
        self.cfg = dict(DEFAULTS)
        self.session: Session | None = None
        self.latest: dict[str, dict] = {}         # role -> latest stats
        self.addrs: dict[str, tuple] = {}         # role -> telemetry source address
        self.history: deque = deque()             # (t, snapshot) for window differences
        self.last_metrics: dict | None = None
        self.last_result: dict | None = None
        self.clients: set[web.WebSocketResponse] = set()
        self.lock = asyncio.Lock()
        self.telemetry_port = 0
        self.frame: bytes | None = None
        self.frame_event = asyncio.Event()
        self.video_counts = {"frames_shown": 0, "frames_concealed": 0}
        self.audio_clients: set[web.WebSocketResponse] = set()
        self.audio_rate = 0          # sample rate of the received audio (0: no audio track seen)
        self.audio_samples = 0       # samples per frame, used for the silence of a lost frame

    # --- telemetry from the processes -----------------------------------------------

    def on_datagram(self, data: bytes, addr) -> None:
        if data[:3] == FRAME_MAGIC:
            _, frame_id, ok = FRAME_HDR.unpack_from(data)
            pcm = b""
            if ok:
                self.frame, pcm, rate = unpack_av(data[FRAME_HDR.size:])
                if rate:
                    self.audio_rate, self.audio_samples = rate, len(pcm) // 2
                self.video_counts["frames_shown"] += 1
                self.frame_event.set()
                self.frame_event = asyncio.Event()
            else:
                self.video_counts["frames_concealed"] += 1
            self.push_audio(frame_id, bool(ok and pcm), pcm)
            return
        try:
            msg = json.loads(data)
        except ValueError:
            return
        self.latest[msg["role"]] = msg["stats"]
        self.addrs[msg["role"]] = addr

    # --- messages --------------------------------------------------------------------

    def state(self) -> dict:
        return {"type": "state", "running": self.session is not None, "session_id": self.session and self.session.id,
                "config": self.cfg, "modes": list(MODES), "ablation_modes": list(ABLATION_MODES)}

    def _block(self, cur: dict, base: dict | None, dt: float) -> dict:
        tx, rx, px = cur.get("sender"), cur.get("receiver"), cur.get("proxy")
        btx = (base or {}).get("sender")
        brx = (base or {}).get("receiver")
        bpx = (base or {}).get("proxy")
        out = {
            "ontime_pkt_ratio": _ratio(_diff(rx, brx, "src_ontime_due"), _diff(rx, brx, "src_due")),
            "ontime_frame_ratio": _ratio(_diff(rx, brx, "frames_ontime"), _diff(rx, brx, "frames_due")),
            "raw_pdr": None, "overhead_pct": None, "wire_loss": None, "goodput_kbps": None,
            "jitter_ms": rx and rx["jitter_ms"],
        }
        if rx and tx:
            out["raw_pdr"] = _ratio(_diff(rx, brx, "src_received_orig"), _diff(tx, btx, "src_pkts"))
        if tx:
            def b(snap, name):
                return ((snap or {}).get("bytes") or {}).get(name, 0)
            data = b(tx, "DATA") - b(btx, "DATA")
            extra = b(tx, "PARITY") + b(tx, "RETX") - b(btx, "PARITY") - b(btx, "RETX")
            out["overhead_pct"] = 100 * extra / data if data > 0 else None
        if px:
            out["wire_loss"] = _ratio(_diff(px["fwd"], (bpx or {}).get("fwd"), "dropped"),
                                      _diff(px["fwd"], (bpx or {}).get("fwd"), "packets_in"))
        if rx and dt > 0:
            out["goodput_kbps"] = _diff(rx, brx, "media_bytes_ontime") * 8 / 1000 / dt
        return out

    def build_metrics(self) -> dict:
        now = time.monotonic()
        snap = {k: v for k, v in self.latest.items()}
        self.history.append((now, snap))
        while len(self.history) > 2 and now - self.history[1][0] >= WINDOW_S:
            self.history.popleft()
        base_t, base = self.history[0]
        t = (now_us() - self.session.t0_us) / 1e6
        tx, rx, px = snap.get("sender"), snap.get("receiver"), snap.get("proxy")
        window = self._block(snap, base, now - base_t)
        window["latency_ms"] = rx and rx.get("latency_window_ms")
        total = self._block(snap, None, max(t, 1e-3))
        total["latency_ms"] = None   # whole-session percentiles: see the final result
        if rx:
            total.update({
                "recovered_fec": rx["recovered_fec"], "recovered_arq": rx["recovered_arq"],
                "not_ontime": rx["src_due"] - rx["src_ontime_due"], "late_retx": rx["late_retx"],
                "useless_retx": rx["late_retx"] + rx["dup_retx"], "nack_requests": rx["nack_requests"],
                "decisions": rx["decisions"], "skip_kind": rx["skip_kind"], "frames_lost": rx["frames_lost"]})
        if tx:
            total.update({"src_pkts": tx["src_pkts"], "frames_sent": tx["frames_sent"],
                          "retx_sent": tx["pkts"].get("RETX", 0), "retx_dropped_late": tx["retx_dropped_late"]})
        controller = None
        if tx:
            c = tx.get("controller")
            fec = tx.get("fec") or []
            controller = {
                "k": c["k"] if c else (fec[0] if fec else None), "n": c["n"] if c else (fec[1] if fec else None),
                "depth": c["depth"] if c else (fec[2] if fec else None),
                "loss_est": c and c["loss_est"], "burst_est": c and c["burst_est"], "p_est": c and c["p"],
                "r_est": c and c["r"], "rtt_ms": (c and c["rtt_ms"]) or tx.get("rtt_hat_ms"),
                "arq_attempts": c and c["arq_attempts"], "predicted_residual": c and c["residual"],
            }
        channel = None
        if px:
            f = px["fwd"]
            channel = {"loss_pct": f["config"]["loss_pct"], "burst": f["config"]["burst"],
                       "burst_len": f["config"]["burst_len"], "rtt_ms": 2 * f["config"]["delay_ms"],
                       "jitter_ms": f["config"]["jitter_ms"],
                       "measured_loss": _ratio(f["dropped"], f["packets_in"]),
                       "measured_burst_len": _ratio(f["burst_packets"], f["bursts"])}
        msg = {"type": "metrics", "t": round(t, 3), "session_id": self.session.id, "window": window,
               "total": total, "controller": controller, "channel": channel}
        if self.session.cfg["source"] == "video":
            msg["video"] = {**self.video_counts, "audio": self.audio_rate > 0}
        return msg

    async def broadcast(self, msg: dict) -> None:
        text = json.dumps(msg)
        for ws in list(self.clients):
            try:
                await ws.send_str(text)
            except (ConnectionError, RuntimeError):
                self.clients.discard(ws)

    async def event(self, name: str, **extra) -> None:
        await self.broadcast({"type": "event", "event": name, **extra})

    async def push_loop(self) -> None:
        while True:
            await asyncio.sleep(PUSH_INTERVAL_S)
            s = self.session
            if s is None or s.stopping:
                continue
            if not s.alive() and not self.lock.locked():
                await self.event("error", message="a session process exited unexpectedly")
                async with self.lock:
                    await self._stop()
                continue
            if self.latest:
                self.last_metrics = self.build_metrics()
                await self.broadcast(self.last_metrics)

    # --- commands --------------------------------------------------------------------

    async def _start(self) -> None:
        self.latest.clear()
        self.addrs.clear()
        self.history.clear()
        self.video_counts = {"frames_shown": 0, "frames_concealed": 0}
        self.audio_rate = self.audio_samples = 0
        self.frame = None
        self.session = Session(self.cfg, self.telemetry_port)
        try:
            await self.session.start()
        except Exception:
            failed, self.session = self.session, None
            await failed.stop(None, graceful=False)
            raise

    async def _stop(self) -> dict | None:
        s, self.session = self.session, None
        if s is None:
            return None
        result = await s.stop(self.addrs.get("sender"))
        if result is not None:
            self.last_result = result
        await self.event("finished", result_dir=result and result["result_dir"], result=result)
        return result

    async def command(self, msg: dict) -> dict:
        """Run one command; returns the ack. State/event messages are broadcast as side effects."""
        cid = msg.get("id")
        try:
            async with self.lock:
                cmd = msg.get("cmd")
                if cmd == "start":
                    cfg = {**self.cfg, **validate(dict(msg.get("config") or {}))}
                    if self.session is not None:
                        await self._stop()
                    self.cfg = cfg
                    await self._start()
                    await self.event("started", session_id=self.session.id)
                elif cmd == "set":
                    params = validate(dict(msg.get("params") or {}))
                    restart = set(params) - LIVE_KEYS
                    self.cfg.update(params)
                    if self.session is not None:
                        if restart:
                            await self._stop()
                            await self._start()
                            await self.event("restarted", session_id=self.session.id, changed=sorted(restart))
                        else:
                            await self.session.proxy_set(self.cfg)
                elif cmd == "stop":
                    await self._stop()
                elif cmd != "get_state":
                    raise CommandError(f"unknown command {cmd!r}")
            await self.broadcast(self.state())
            return {"type": "ack", "id": cid, "ok": True, "error": None}
        except (CommandError, RuntimeError) as exc:
            return {"type": "ack", "id": cid, "ok": False, "error": str(exc)}

    # --- HTTP / WebSocket handlers -------------------------------------------------------

    def push_audio(self, frame_id: int, ok: bool, pcm: bytes) -> None:
        """Forward one played-out frame's audio; a lost frame becomes a silence of the same length."""
        if not self.audio_clients or not self.audio_rate:
            return
        n = len(pcm) // 2 if ok else self.audio_samples
        msg = AUDIO_HDR.pack(frame_id, int(ok), self.audio_rate, n) + (pcm if ok else b"")
        for ws in list(self.audio_clients):
            asyncio.ensure_future(self._send_bytes(ws, msg))

    async def _send_bytes(self, ws: web.WebSocketResponse, msg: bytes) -> None:
        try:
            await ws.send_bytes(msg)
        except (ConnectionError, RuntimeError):
            self.audio_clients.discard(ws)

    async def audio_ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self.audio_clients.add(ws)
        try:
            async for _ in ws:      # nothing to receive; keeps the socket open until the client leaves
                pass
        finally:
            self.audio_clients.discard(ws)
        return ws

    async def ws_handler(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self.clients.add(ws)
        await ws.send_str(json.dumps(self.state()))
        if self.last_metrics and self.session:
            await ws.send_str(json.dumps(self.last_metrics))
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                try:
                    msg = json.loads(m.data)
                except ValueError:
                    await ws.send_str(json.dumps({"type": "ack", "id": None, "ok": False, "error": "invalid JSON"}))
                    continue
                await ws.send_str(json.dumps(await self.command(msg)))
        finally:
            self.clients.discard(ws)
        return ws

    async def http_control(self, request: web.Request) -> web.Response:
        try:
            msg = await request.json()
        except ValueError:
            return web.json_response({"type": "ack", "id": None, "ok": False, "error": "invalid JSON"}, status=400)
        ack = await self.command(msg)
        return web.json_response(ack, status=200 if ack["ok"] else 400)

    async def mjpeg(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame",
                                           "Cache-Control": "no-cache"})
        await resp.prepare(request)
        try:
            while True:
                await self.frame_event.wait()
                if self.frame:
                    await resp.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(self.frame)).encode() + b"\r\n\r\n" + self.frame + b"\r\n")
        except (ConnectionError, asyncio.CancelledError):
            pass
        return resp

    def app(self) -> web.Application:
        @web.middleware
        async def cors(request, handler):
            if request.method == "OPTIONS":
                resp = web.Response()
            else:
                resp = await handler(request)
            if not resp.prepared:
                resp.headers["Access-Control-Allow-Origin"] = "*"
                resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Filename"
                resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            return resp

        async def get_state(request):
            return web.json_response(self.state())

        async def get_metrics(request):
            return web.json_response(self.last_metrics if self.session else None)

        async def get_result(request):
            return web.json_response(self.last_result)

        async def get_frame(request):
            if not self.frame:
                return web.Response(status=404)
            return web.Response(body=self.frame, content_type="image/jpeg")

        async def options(request):
            return web.Response()

        async def upload_video(request):
            try:
                name = safe_upload_name(request.headers.get("X-Filename", ""))
            except CommandError as e:
                return web.json_response({"ok": False, "error": str(e)}, status=400)
            UPLOADS.mkdir(parents=True, exist_ok=True)
            dest, size = UPLOADS / name, 0
            try:
                with dest.open("wb") as f:
                    async for chunk in request.content.iter_chunked(1 << 16):
                        size += len(chunk)
                        if size > MAX_UPLOAD_BYTES:
                            raise CommandError(f"file too large (limit {MAX_UPLOAD_BYTES // 2**20} MB)")
                        f.write(chunk)
                if size == 0:
                    raise CommandError("empty upload")
                info = probe_video(dest)
            except CommandError as e:
                dest.unlink(missing_ok=True)
                return web.json_response({"ok": False, "error": str(e)}, status=400)
            return web.json_response({"ok": True, "error": None, "video_path": str(dest), "name": name,
                                      "bytes": size, **info})

        def source_path(request) -> Path | None:
            """Source video for previews: ?default=1, ?path=..., or the configured one. Only files under
            assets/ are served, so a request can never expose other local files."""
            if request.query.get("default"):
                chosen = None
            else:
                chosen = request.query.get("path") or self.cfg.get("video_path")
            path = Path(chosen or DEFAULT_VIDEO).resolve()
            if not path.is_file() or not path.is_relative_to(ASSETS.resolve()):
                return None
            return path

        async def source_video(request):
            path = source_path(request)
            return web.FileResponse(path) if path else web.Response(status=404)

        async def source_mjpeg(request):
            # Decoded with OpenCV, so any codec the sender can read also previews in the browser.
            path = source_path(request)
            if not path:
                return web.Response(status=404)
            try:
                import cv2
            except ImportError:
                return web.Response(status=501, text="opencv-python is not installed")
            cap = cv2.VideoCapture(str(path))
            fps = min(30.0, cap.get(cv2.CAP_PROP_FPS) or 30.0)
            width = max(64, min(1280, int(request.query.get("width", 320))))

            def next_jpeg() -> bytes | None:
                ok, img = cap.read()
                if not ok:                                   # loop, like the sender does
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, img = cap.read()
                    if not ok:
                        return None
                h, w = img.shape[:2]
                img = cv2.resize(img, (width, max(1, round(h * width / w))))
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                return buf.tobytes() if ok else None

            resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame",
                                               "Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*"})
            await resp.prepare(request)
            loop = asyncio.get_running_loop()
            try:
                while True:
                    t0 = loop.time()
                    jpg = await asyncio.to_thread(next_jpeg)
                    if jpg is None:
                        break
                    await resp.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                    await asyncio.sleep(max(0.0, 1 / fps - (loop.time() - t0)))
            except (ConnectionError, asyncio.CancelledError):
                pass
            finally:
                cap.release()
            return resp

        async def index(request):
            return web.FileResponse(STATIC / "test.html")

        app = web.Application(middlewares=[cors])
        app.router.add_get("/ws", self.ws_handler)
        app.router.add_get("/ws/audio", self.audio_ws)
        app.router.add_get("/api/state", get_state)
        app.router.add_post("/api/control", self.http_control)
        app.router.add_route("OPTIONS", "/api/control", options)
        app.router.add_get("/api/metrics", get_metrics)
        app.router.add_get("/api/results/latest", get_result)
        app.router.add_get("/api/video/latest.jpg", get_frame)
        app.router.add_get("/video.mjpg", self.mjpeg)
        app.router.add_post("/api/video/upload", upload_video)
        app.router.add_route("OPTIONS", "/api/video/upload", options)
        app.router.add_get("/api/video/source", source_video)
        app.router.add_get("/api/video/source.mjpg", source_mjpeg)
        app.router.add_get("/", index)
        return app


async def serve(host: str, port: int, ready: asyncio.Event | None = None, stop: asyncio.Event | None = None) -> None:
    server = Server()
    transport, _ = await open_udp(lambda: _Telemetry(server), ("127.0.0.1", 0))
    server.telemetry_port = transport.get_extra_info("sockname")[1]
    runner = web.AppRunner(server.app())
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    pusher = asyncio.create_task(server.push_loop())
    print(f"control server on http://{host}:{port}/  (WebSocket ws://{host}:{port}/ws)", flush=True)
    if ready is not None:
        ready.set()
    try:
        await (stop.wait() if stop is not None else asyncio.Event().wait())
    finally:
        pusher.cancel()
        async with server.lock:
            await server._stop()
        await runner.cleanup()
        transport.close()


class _Telemetry(asyncio.DatagramProtocol):
    def __init__(self, server: Server) -> None:
        self.server = server

    def datagram_received(self, data, addr) -> None:
        self.server.on_datagram(data, addr)

    def error_received(self, exc) -> None:
        pass


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Control & metrics server (see API.md)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)
    try:
        run(serve(args.host, args.port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
