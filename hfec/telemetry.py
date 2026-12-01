"""Live telemetry between the sender/receiver/proxy processes and the control server (api/server.py).

Each process, when started with ``--telemetry host:port``, opens one extra UDP socket and

  * pushes a JSON snapshot every 200 ms:  {"role": "sender", "t_us": ..., "stats": {...}}
  * accepts JSON commands on the same socket, e.g. {"cmd": "stop"} (sender: end the stream)
  * (receiver with --video-out) sends played-out video frames as binary datagrams:
        b"FRM" | frame_id u32 | status u8 (1 = complete and on time, 0 = concealed) | frame payload
    (the payload is a JPEG, or a JPEG plus its audio slice: see hfec.media)

All of it is optional: without --telemetry the processes behave exactly as in the experiments.
"""

from __future__ import annotations

import asyncio
import json
import struct
from typing import Callable

from .clock import now_us
from .net import Addr, open_udp

INTERVAL_S = 0.2
FRAME_MAGIC = b"FRM"
FRAME_HDR = struct.Struct("!3sIB")
MAX_DATAGRAM = 65_000


class Telemetry(asyncio.DatagramProtocol):
    def __init__(self, role: str, collector: Addr, snapshot: Callable[[], dict],
                 on_command: Callable[[dict], None] | None = None) -> None:
        self.role = role
        self.collector = collector
        self.snapshot = snapshot
        self.on_command = on_command
        self.transport: asyncio.DatagramTransport | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self.transport, _ = await open_udp(lambda: self, ("127.0.0.1", 0))
        self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while True:
            self.push()
            await asyncio.sleep(INTERVAL_S)

    def push(self) -> None:
        msg = {"role": self.role, "t_us": now_us(), "stats": self.snapshot()}
        self.transport.sendto(json.dumps(msg).encode(), self.collector)

    def send_frame(self, frame_id: int, ok: bool, jpeg: bytes) -> None:
        if len(jpeg) + FRAME_HDR.size <= MAX_DATAGRAM:
            self.transport.sendto(FRAME_HDR.pack(FRAME_MAGIC, frame_id, int(ok)) + jpeg, self.collector)

    def datagram_received(self, data: bytes, addr) -> None:
        if self.on_command is None:
            return
        try:
            self.on_command(json.loads(data))
        except (ValueError, KeyError):
            pass

    def error_received(self, exc: Exception) -> None:
        pass

    def close(self) -> None:
        if self.transport is not None:
            self.push()            # final snapshot
            self.transport.close()
        if self._task is not None:
            self._task.cancel()


async def maybe_start(role: str, collector: Addr | None, snapshot, on_command=None) -> Telemetry | None:
    if collector is None:
        return None
    t = Telemetry(role, collector, snapshot, on_command)
    await t.start()
    return t
