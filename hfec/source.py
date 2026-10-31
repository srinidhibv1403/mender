"""Traffic sources. A source produces frames; the sender packetises them.

``SyntheticSource`` is the default for experiments: constant bitrate frames at a
fixed frame rate with deterministic content, so the receiver can verify every
byte (important later for checking FEC reconstruction).
A video-file source for the demo is added in a later stage.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .config import StreamCfg


@dataclass(slots=True)
class Frame:
    frame_id: int
    data: bytes
    keyframe: bool = False


def synthetic_bytes(frame_id: int, size: int) -> bytes:
    """Deterministic frame content: a function of frame_id only."""
    return random.Random(frame_id).randbytes(size)


class SyntheticSource:
    def __init__(self, cfg: StreamCfg) -> None:
        self.cfg = cfg
        self.next_id = 0

    def next_frame(self) -> Frame:
        fid = self.next_id
        self.next_id += 1
        size = self.cfg.frame_bytes
        key = bool(self.cfg.keyframe_interval) and fid % self.cfg.keyframe_interval == 0
        if key:
            size = int(size * self.cfg.keyframe_scale)
        return Frame(fid, synthetic_bytes(fid, size), key)


def packetise(frame: Frame, payload_size: int) -> list[bytes]:
    """Split a frame into chunks of at most ``payload_size`` bytes (at least one chunk)."""
    d = frame.data
    return [d[i:i + payload_size] for i in range(0, len(d), payload_size)] or [b""]
