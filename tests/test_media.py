"""Media payload (JPEG + audio slice) and the video source's per-frame audio."""

from pathlib import Path

import numpy as np
import pytest

from hfec.config import StreamCfg
from hfec.media import AUDIO_RATE, pack_av, unpack_av

DEMO = Path(__file__).resolve().parent.parent / "assets" / "demo.mp4"


def test_pack_unpack_roundtrip_and_bare_jpeg():
    jpeg, pcm = b"\xff\xd8jpegdata\xff\xd9", np.arange(-5, 5, dtype="<i2").tobytes()
    assert unpack_av(pack_av(jpeg, pcm, 16000)) == (jpeg, pcm, 16000)
    assert unpack_av(jpeg) == (jpeg, b"", 0)              # a file without audio sends bare JPEGs
    assert unpack_av(b"") == (b"", b"", 0)


def test_video_source_carries_one_frame_of_audio_per_frame():
    pytest.importorskip("cv2")
    pytest.importorskip("av")
    if not DEMO.exists():
        pytest.skip("no demo video: python scripts/make_demo_video.py")
    from hfec.source import VideoFileSource

    src = VideoFileSource(StreamCfg(fps=30), str(DEMO))
    if not src.has_audio:
        pytest.skip("demo video has no audio track: regenerate it with PyAV installed")
    lengths, total = [], 0
    for _ in range(int(src.file_fps) * 12):               # past the end of the 10 s clip: it loops
        jpeg, pcm, rate = unpack_av(src.next_frame().data)
        assert jpeg[:2] == b"\xff\xd8" and rate == AUDIO_RATE
        lengths.append(len(pcm) // 2)
        total += len(pcm) // 2
    per_frame = AUDIO_RATE / src.file_fps
    assert all(abs(n - per_frame) <= 1 for n in lengths)   # contiguous slices, no drift
    assert abs(total - per_frame * len(lengths)) <= 1


def test_audio_rate_follows_the_stream_frame_rate():
    pytest.importorskip("cv2")
    pytest.importorskip("av")
    if not DEMO.exists():
        pytest.skip("no demo video")
    from hfec.source import VideoFileSource

    src = VideoFileSource(StreamCfg(fps=15), str(DEMO))   # file is 30 fps: each slice must last 1/15 s
    _, pcm, rate = unpack_av(src.next_frame().data)
    assert abs((len(pcm) // 2) / rate - 1 / 15) < 1e-3
