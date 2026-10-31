"""Screenshot of the test page during a live session, for the report (report/figures/F0_live_dashboard.png).

Starts the API server, starts a hybrid session with the demo video at 5% burst loss, opens the test
page in headless Microsoft Edge, waits for the charts to fill, and captures the page through the
Chrome DevTools protocol.

    python scripts/make_demo_video.py        # once, if assets/demo.mp4 is missing
    python scripts/screenshot_dashboard.py [--seconds 40]
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "figures" / "F0_live_dashboard.png"
API = "http://127.0.0.1:8765"
DEBUG_PORT = 9333
EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]
SESSION = {"mode": "hybrid", "source": "video", "loss_pct": 5.0, "burst": True, "burst_len": 4.0,
           "rtt_ms": 50, "jitter_ms": 2, "deadline_ms": 150}


async def wait_http(http: aiohttp.ClientSession, url: str, timeout: float = 20.0):
    for _ in range(int(timeout * 4)):
        try:
            async with http.get(url) as r:
                if r.status == 200:
                    return await r.json(content_type=None)
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(0.25)
    raise TimeoutError(url)


async def main(seconds: float) -> None:
    edge = next((p for p in EDGE if p.exists()), None)
    if edge is None:
        sys.exit("Microsoft Edge not found")
    server = subprocess.Popen([sys.executable, "-m", "api.server"], cwd=ROOT)
    profile = tempfile.mkdtemp(prefix="hfec-edge-")
    browser = None
    try:
        async with aiohttp.ClientSession() as http:
            await wait_http(http, f"{API}/api/state")
            async with http.post(f"{API}/api/control", json={"cmd": "start", "config": SESSION}) as r:
                ack = await r.json()
                if not ack["ok"]:
                    sys.exit(f"start failed: {ack['error']}")
            browser = subprocess.Popen([str(edge), "--headless=new", f"--remote-debugging-port={DEBUG_PORT}",
                                        f"--user-data-dir={profile}", "--window-size=1280,1000",
                                        "--hide-scrollbars", "about:blank"])
            targets = await wait_http(http, f"http://127.0.0.1:{DEBUG_PORT}/json")
            page = next(t for t in targets if t["type"] == "page")
            async with http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0) as ws:
                ids = iter(range(1, 1000))

                async def call(method: str, **params):
                    i = next(ids)
                    await ws.send_str(json.dumps({"id": i, "method": method, "params": params}))
                    while True:
                        msg = json.loads((await ws.receive()).data)
                        if msg.get("id") == i:
                            return msg.get("result", {})

                await call("Emulation.setDeviceMetricsOverride", width=1280, height=1000, deviceScaleFactor=1.5,
                           mobile=False)
                await call("Page.navigate", url=f"{API}/")
                await asyncio.sleep(seconds)
                shot = await call("Page.captureScreenshot", format="png")
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_bytes(base64.b64decode(shot["data"]))
            print("screenshot", OUT)
            async with http.post(f"{API}/api/control", json={"cmd": "stop"}) as r:
                await r.json()
    finally:
        if browser:
            browser.terminate()
        server.terminate()
        server.wait(10)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=40.0)
    asyncio.run(main(ap.parse_args().seconds))
