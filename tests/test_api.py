"""Control & metrics API end to end: real server, real session processes, a WebSocket/HTTP client."""

import asyncio
import json

import aiohttp
import pytest

from api.server import AUDIO_HDR, serve
from hfec.clock import PreciseLoop, enable_high_res_timer

PORT = 8799
BASE = f"http://127.0.0.1:{PORT}"


def run_loop(coro):
    enable_high_res_timer()
    loop = PreciseLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def with_server(client_fn):
    ready, stop = asyncio.Event(), asyncio.Event()
    server = asyncio.create_task(serve("127.0.0.1", PORT, ready, stop))
    await asyncio.wait_for(ready.wait(), 10)
    try:
        async with aiohttp.ClientSession() as http:
            return await client_fn(http)
    finally:
        stop.set()
        await server


class Client:
    def __init__(self, ws):
        self.ws = ws
        self.messages = []
        self.next_id = 1

    async def recv_until(self, pred, timeout=10.0):
        async def loop():
            while True:
                msg = json.loads((await self.ws.receive()).data)
                self.messages.append(msg)
                if pred(msg):
                    return msg
        return await asyncio.wait_for(loop(), timeout)

    async def command(self, cmd, **body):
        cid = self.next_id
        self.next_id += 1
        await self.ws.send_str(json.dumps({"cmd": cmd, "id": cid, **body}))
        return await self.recv_until(lambda m: m["type"] == "ack" and m["id"] == cid, timeout=40)

    async def metrics(self, pred=lambda m: True, timeout=10.0):
        return await self.recv_until(lambda m: m["type"] == "metrics" and pred(m), timeout)


@pytest.mark.integration
def test_live_session_over_websocket_and_http():
    async def scenario(http):
        async with http.ws_connect(f"{BASE}/ws") as ws:
            c = Client(ws)
            state = await c.recv_until(lambda m: m["type"] == "state")
            assert state["running"] is False and "hybrid" in state["modes"]

            ack = await c.command("start", config={"mode": "hybrid", "loss_pct": 5.0, "burst": True,
                                                   "rtt_ms": 50, "jitter_ms": 2, "deadline_ms": 150})
            assert ack["ok"], ack
            assert any(m.get("event") == "started" for m in c.messages)
            await c.metrics(lambda m: m["window"]["ontime_pkt_ratio"] is not None, timeout=10)
            t0 = c.messages[-1]["t"]
            m = await c.metrics(lambda m: m["t"] > t0 + 2.0)
            assert set(m) >= {"t", "window", "total", "controller", "channel"}
            assert m["window"]["ontime_pkt_ratio"] > 0.8 and m["window"]["latency_ms"]["p95"] > 0
            assert m["total"]["src_pkts"] > 0 and m["controller"]["k"] is not None
            assert m["channel"]["loss_pct"] == 5.0 and m["channel"]["rtt_ms"] == 50
            gaps = [b["t"] - a["t"] for a, b in zip(c.messages, c.messages[1:])
                    if a["type"] == b["type"] == "metrics"]
            assert 0.1 < sum(gaps) / len(gaps) < 0.4          # pushed about every 200 ms

            # live channel change (no restart)
            assert (await c.command("set", params={"loss_pct": 15.0, "burst": False, "rtt_ms": 120}))["ok"]
            m = await c.metrics(lambda m: m["channel"]["loss_pct"] == 15.0)
            assert m["channel"]["burst"] is False and m["channel"]["rtt_ms"] == 120
            assert not any(x.get("event") == "restarted" for x in c.messages)

            # changing the mode restarts the session
            assert (await c.command("set", params={"mode": "arq"}))["ok"]
            assert any(x.get("event") == "restarted" for x in c.messages)
            await c.metrics(lambda m: m["total"].get("src_pkts", 0) > 0)

            # errors are reported, not fatal
            bad = await c.command("set", params={"bogus": 1})
            assert bad["ok"] is False and "bogus" in bad["error"]
            assert (await c.command("set", params={"mode": "nope"}))["ok"] is False

            async with http.get(f"{BASE}/api/state") as r:
                st = await r.json()
                assert st["running"] and st["config"]["mode"] == "arq" and st["config"]["loss_pct"] == 15.0
            async with http.get(f"{BASE}/api/metrics") as r:
                assert (await r.json())["type"] == "metrics"

            assert (await c.command("stop"))["ok"]
            fin = next(x for x in c.messages if x.get("event") == "finished")
            assert fin["result"]["ontime_pkt_ratio"] is not None and fin["result_dir"].startswith("results")

        async with http.get(f"{BASE}/api/results/latest") as r:
            res = await r.json()
            assert res["config"]["mode"] == "arq" and res["frames_sent"] > 0
        async with http.post(f"{BASE}/api/control", json={"cmd": "get_state", "id": 9}) as r:
            assert r.status == 200 and (await r.json())["ok"]
            assert r.headers["Access-Control-Allow-Origin"] == "*"
        async with http.post(f"{BASE}/api/control", json={"cmd": "start", "config": {"loss_pct": 200}}) as r:
            assert r.status == 400

    run_loop(with_server(scenario))


@pytest.mark.integration
def test_video_source_frames_reach_the_browser_endpoint():
    async def scenario(http):
        async with http.ws_connect(f"{BASE}/ws") as ws:
            c = Client(ws)
            ack = await c.command("start", config={"mode": "hybrid", "source": "video", "loss_pct": 5.0})
            if not ack["ok"] and "not found" in ack["error"]:
                pytest.skip("no demo video: python scripts/make_demo_video.py")
            assert ack["ok"], ack
            m = await c.metrics(lambda m: m.get("video", {}).get("frames_shown", 0) > 20, timeout=15)
            assert m["video"]["frames_shown"] > 20
            async with http.get(f"{BASE}/api/video/latest.jpg") as r:
                assert r.status == 200 and (await r.read())[:2] == b"\xff\xd8"   # JPEG
            if m["video"].get("audio"):                      # the demo clip has a soundtrack (PyAV installed)
                async with http.ws_connect(f"{BASE}/ws/audio") as aws:
                    got = []
                    while len(got) < 30:
                        msg = await asyncio.wait_for(aws.receive(), 5)
                        got.append(AUDIO_HDR.unpack_from(msg.data) + (len(msg.data) - AUDIO_HDR.size,))
                assert any(g[1] for g in got), "no audio received"
                for fid, good, rate, n, body in got:
                    assert rate > 0 and n > 0 and body == (2 * n if good else 0)
                ids = [g[0] for g in got]
                assert ids == sorted(ids)                    # played out in order
            assert (await c.command("stop"))["ok"]

    run_loop(with_server(scenario))


def test_video_upload_and_source_endpoints():
    """Upload: a decodable video is stored under assets/uploads; bad names and bad data are refused."""
    from pathlib import Path

    demo = Path(__file__).resolve().parent.parent / "assets" / "demo.mp4"
    if not demo.exists():
        pytest.skip("assets/demo.mp4 missing")
    pytest.importorskip("cv2")

    uploaded = []

    async def client(http):
        async with http.post(f"{BASE}/api/video/upload", data=b"not a video", headers={"X-Filename": "x.exe"}) as r:
            assert r.status == 400 and "unsupported" in (await r.json())["error"]
        async with http.post(f"{BASE}/api/video/upload", data=b"garbage" * 100, headers={"X-Filename": "bad.mp4"}) as r:
            assert r.status == 400 and "decoded" in (await r.json())["error"]
        async with http.post(f"{BASE}/api/video/upload", data=demo.read_bytes(),
                             headers={"X-Filename": "../../evil name.mp4"}) as r:
            body = await r.json()
            assert r.status == 200 and body["ok"], body
            saved = Path(body["video_path"])
            uploaded.append(saved)
            assert saved.parent.name == "uploads" and saved.exists() and ".." not in saved.name
            assert body["width"] > 0 and body["frames"] > 0
        async with http.get(f"{BASE}/api/video/source") as r:          # default demo.mp4
            assert r.status == 200 and len(await r.read()) == demo.stat().st_size
        async with http.post(f"{BASE}/api/control", json={"cmd": "set", "params": {"video_path": str(saved)}}) as r:
            assert (await r.json())["ok"]
        async with http.get(f"{BASE}/api/video/source") as r:
            assert r.status == 200
        async with http.post(f"{BASE}/api/control", json={"cmd": "set", "params": {"video_path": "C:/Windows/win.ini"}}) as r:
            assert (await r.json())["ok"]
        async with http.get(f"{BASE}/api/video/source") as r:          # outside assets/: refused
            assert r.status == 404
        async with http.get(f"{BASE}/api/video/source?default=1") as r:
            assert r.status == 200 and len(await r.read()) == demo.stat().st_size
        async with http.get(f"{BASE}/api/video/source.mjpg?path={saved}") as r:    # decoded preview stream
            assert r.status == 200 and r.headers["Content-Type"].startswith("multipart/x-mixed-replace")
            chunk = await r.content.read(4096)
            assert b"--frame" in chunk and b"image/jpeg" in chunk
        async with http.get(f"{BASE}/api/video/source.mjpg?path=C:/Windows/win.ini") as r:
            assert r.status == 404

    try:
        run_loop(with_server(client))
    finally:  # after the server stops, so no preview stream still holds the file open (Windows)
        for f in uploaded:
            f.unlink(missing_ok=True)
