"""Generate a small synthetic demo video (moving shapes + frame counter, with sound) for the video-file source.

    python scripts/make_demo_video.py            # -> assets/demo.mp4 (10 s, 640x360, 30 fps)

With PyAV installed (pip install av) the clip is H.264 + AAC: browsers can play it, and its
soundtrack (a soft note on every beat, a tick on every whole second, in step with the on-screen
counter) makes lost frames audible as gaps. Without PyAV it falls back to OpenCV (MPEG-4, no sound).

Any other video file works too: pass its path as "video_path" when starting a session.
The frame counter makes freezes and concealed frames easy to spot in the received view.
"""

import math
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "assets" / "demo.mp4"
W, H, FPS, SECONDS = 640, 360, 30, 10
AUDIO_RATE = 44_100
NOTES = [261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 440.00, 392.00]   # C major pentatonic, up and down


def draw(i: int) -> np.ndarray:
    t = i / FPS
    img = np.full((H, W, 3), (40, 30, 25), np.uint8)
    for x in range(0, W, 40):
        cv2.line(img, (x, 0), (x, H), (60, 50, 45), 1)
    cx = int(W / 2 + 220 * math.sin(2 * math.pi * t / 4))
    cy = int(H / 2 + 100 * math.sin(2 * math.pi * t / 3))
    cv2.circle(img, (cx, cy), 40, (214, 120, 42), -1)
    cv2.rectangle(img, (int(t * 60) % W, 260), (int(t * 60) % W + 80, 320), (52, 104, 235), -1)
    cv2.putText(img, f"frame {i:04d}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (240, 240, 240), 2)
    cv2.putText(img, f"t = {t:5.2f} s", (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (200, 200, 200), 2)
    return img


def soundtrack() -> np.ndarray:
    """Mono float32 in [-1, 1]: a decaying note every quarter second and a click every second."""
    n = AUDIO_RATE * SECONDS
    t = np.arange(n) / AUDIO_RATE
    out = np.zeros(n, np.float32)
    beat = 0.25
    for k in range(int(SECONDS / beat)):
        a = int(k * beat * AUDIO_RATE)
        tt = t[a:] - k * beat
        f = NOTES[k % len(NOTES)]
        env = np.exp(-tt * 9.0) * np.minimum(1.0, tt * 400)          # 2.5 ms attack, fast decay
        out[a:] += (0.32 * env * (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt))).astype(np.float32)
    for s in range(SECONDS):
        a = s * AUDIO_RATE
        tt = t[a:a + AUDIO_RATE // 20] - s
        out[a:a + len(tt)] += (0.35 * np.exp(-tt * 120) * np.sin(2 * np.pi * 1760 * tt)).astype(np.float32)
    return np.clip(out, -1, 1)


def write_with_pyav(path: Path) -> None:
    import av

    with av.open(str(path), "w") as c:
        vs = c.add_stream("libx264", rate=FPS)
        vs.width, vs.height, vs.pix_fmt = W, H, "yuv420p"
        vs.options = {"crf": "23", "preset": "medium"}
        aus = c.add_stream("aac", rate=AUDIO_RATE, layout="mono")
        for i in range(FPS * SECONDS):
            for pkt in vs.encode(av.VideoFrame.from_ndarray(draw(i), format="bgr24")):
                c.mux(pkt)
        for pkt in vs.encode():
            c.mux(pkt)
        pcm = soundtrack()
        step = 1024                                                       # AAC frame size
        for a in range(0, len(pcm), step):
            frame = av.AudioFrame.from_ndarray(pcm[a:a + step].reshape(1, -1), format="fltp", layout="mono")
            frame.sample_rate = AUDIO_RATE
            frame.pts = a
            for pkt in aus.encode(frame):
                c.mux(pkt)
        for pkt in aus.encode():
            c.mux(pkt)


def write_with_opencv(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(FPS * SECONDS):
        writer.write(draw(i))
    writer.release()


def main(path: Path = OUT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        write_with_pyav(path)
        print("wrote", path, "(H.264 + AAC)")
    except ImportError:
        write_with_opencv(path)
        print("wrote", path, "(MPEG-4, no sound: pip install av for audio)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
