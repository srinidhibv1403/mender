"""Media frame payload for the video-file source: one JPEG picture plus the audio that plays during it.

    b"HFAV" | jpeg_len u32 | sample_rate u32 | JPEG bytes | PCM (signed 16-bit little-endian, mono)

The whole payload is one frame for the protocol: it is packetised, protected by FEC/ARQ and
released at its playout deadline exactly like any other frame, so a lost frame also loses its
slice of sound. A payload without the magic is a bare JPEG (a video file without an audio track).
``sample_rate`` is the rate at which the slice must be played so that it lasts exactly one frame
interval of the stream (it differs from AUDIO_RATE only when the stream fps differs from the file's).
"""

from __future__ import annotations

import struct

import numpy as np

AV_MAGIC = b"HFAV"
AV_HDR = struct.Struct("!4sII")
AUDIO_RATE = 16_000   # Hz, mono: 256 kb/s of PCM next to the video


def pack_av(jpeg: bytes, pcm: bytes = b"", rate: int = 0) -> bytes:
    return AV_HDR.pack(AV_MAGIC, len(jpeg), rate) + jpeg + pcm


def unpack_av(data: bytes) -> tuple[bytes, bytes, int]:
    """(jpeg, pcm, sample_rate); a bare JPEG gives (data, b"", 0)."""
    if data[:4] != AV_MAGIC or len(data) < AV_HDR.size:
        return data, b"", 0
    _, n, rate = AV_HDR.unpack_from(data)
    o = AV_HDR.size
    return data[o:o + n], data[o + n:], rate


def load_audio(path: str, rate: int = AUDIO_RATE) -> np.ndarray | None:
    """The file's first audio track as mono int16 at ``rate`` Hz, or None (no track, or PyAV missing)."""
    try:
        import av
    except ImportError:
        return None
    try:
        with av.open(path) as container:
            if not container.streams.audio:
                return None
            resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
            parts = []
            for frame in container.decode(audio=0):
                parts.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
            parts.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))
    except (av.FFmpegError, ValueError, OSError):
        return None
    return np.concatenate(parts).astype(np.int16) if parts else None
