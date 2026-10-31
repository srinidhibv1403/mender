"""Generate a small synthetic demo video (moving shapes + frame counter) for the video-file source.

    python scripts/make_demo_video.py            # -> assets/demo.mp4 (10 s, 640x360, 30 fps)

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


def main(path: Path = OUT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(FPS * SECONDS):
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
        writer.write(img)
    writer.release()
    print("wrote", path)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
