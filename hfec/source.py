"""Traffic sources. A source produces frames; the sender packetises them.

``SyntheticSource`` is the default for experiments: constant bitrate frames at a
fixed frame rate with deterministic content, so the receiver can verify every
byte (important later for checking FEC reconstruction).
``VideoFileSource`` is for the live demo: frames of a video file (looped),
downscaled and JPEG-encoded, together with the file's audio for the same interval
(see ``hfec.media``), so the receiver can show, and play, what actually arrived.
Each source exposes ``stream``: the stream config with the bitrate it really produces.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, replace

import numpy as np

from .config import StreamCfg
from .media import AUDIO_RATE, load_audio, pack_av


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
        self.stream = cfg
        self.next_id = 0

    def next_frame(self) -> Frame:
        fid = self.next_id
        self.next_id += 1
        size = self.cfg.frame_bytes
        key = bool(self.cfg.keyframe_interval) and fid % self.cfg.keyframe_interval == 0
        if key:
            size = int(size * self.cfg.keyframe_scale)
        return Frame(fid, synthetic_bytes(fid, size), key)


class VideoFileSource:
    """Frames from a video file (looped at the end), resized to ``width`` and JPEG-encoded (OpenCV),
    each carrying the file's audio for that frame (PyAV), when the file has an audio track."""

    def __init__(self, cfg: StreamCfg, path: str, width: int = 320, quality: int = 60, audio: bool = True) -> None:
        import cv2

        self.cv2 = cv2
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise ValueError(f"cannot open video file {path!r}")
        self.width = width
        self.quality = quality
        self.next_id = 0
        self.file_fps = self.cap.get(cv2.CAP_PROP_FPS) or cfg.fps
        self.audio = load_audio(path) if audio else None
        # played at this rate, one frame's slice of sound lasts exactly one frame interval of the stream
        self.audio_rate = round(AUDIO_RATE * cfg.fps / self.file_fps)
        self.pos = 0                     # index of the next frame within the file
        self.cur = 0                     # index of the frame just read
        # the bitrate the encoder really produces, so pacing and the controller use the right rate
        sizes = [len(self._payload()) for _ in range(30)]
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        self.pos = 0
        self.stream = replace(cfg, bitrate_kbps=statistics.mean(sizes) * 8 * cfg.fps / 1000)

    @property
    def has_audio(self) -> bool:
        return self.audio is not None

    def _read(self):
        ok, img = self.cap.read()
        if not ok:                       # end of file: loop
            self.cap.set(self.cv2.CAP_PROP_POS_FRAMES, 0)
            self.pos = 0
            ok, img = self.cap.read()
            if not ok:
                raise ValueError("video file has no readable frames")
        self.cur = self.pos
        self.pos += 1
        return img

    def _audio_slice(self) -> bytes:
        """PCM for the frame just read: file time [cur, cur + 1) / file_fps, silence past the track's end."""
        a = round(self.cur * AUDIO_RATE / self.file_fps)
        b = round((self.cur + 1) * AUDIO_RATE / self.file_fps)
        chunk = self.audio[a:b]
        if len(chunk) < b - a:
            chunk = np.pad(chunk, (0, b - a - len(chunk)))
        return chunk.astype("<i2").tobytes()

    def _payload(self) -> bytes:
        jpeg = self._encode(self._read())
        if self.audio is None:
            return jpeg
        return pack_av(jpeg, self._audio_slice(), self.audio_rate)

    def _encode(self, img) -> bytes:
        h, w = img.shape[:2]
        img = self.cv2.resize(img, (self.width, max(1, round(h * self.width / w))))
        ok, buf = self.cv2.imencode(".jpg", img, [self.cv2.IMWRITE_JPEG_QUALITY, self.quality])
        return buf.tobytes()

    def next_frame(self) -> Frame:
        fid = self.next_id
        self.next_id += 1
        return Frame(fid, self._payload())


def make_source(cfg: StreamCfg, video_path: str | None = None):
    return VideoFileSource(cfg, video_path) if video_path else SyntheticSource(cfg)


def packetise(frame: Frame, payload_size: int) -> list[bytes]:
    """Split a frame into chunks of at most ``payload_size`` bytes (at least one chunk)."""
    d = frame.data
    return [d[i:i + payload_size] for i in range(0, len(d), payload_size)] or [b""]
