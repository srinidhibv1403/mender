"""Configuration dataclasses shared by sender, receiver, proxy and the experiment runner."""

from __future__ import annotations

import argparse
import math
from dataclasses import asdict, dataclass, fields

MODES = ("plain", "fixed_fec", "arq", "bolot", "hybrid")


@dataclass
class StreamCfg:
    fps: float = 30.0
    bitrate_kbps: float = 2000.0
    payload_size: int = 1200          # max media bytes per packet (excl. app header)
    deadline_ms: int = 150            # playout budget D, measured from capture
    duration_s: float = 20.0
    pacing_factor: float = 2.0        # pacer runs this many times faster than the media packet rate
    keyframe_interval: int = 0        # 0 = pure CBR; otherwise every Nth frame is keyframe_scale x larger
    keyframe_scale: float = 3.0
    seed: int = 1

    @property
    def frame_bytes(self) -> int:
        return int(self.bitrate_kbps * 1000 / 8 / self.fps)

    @property
    def pkts_per_frame(self) -> int:
        return max(1, math.ceil(self.frame_bytes / self.payload_size))

    @property
    def media_pps(self) -> float:
        """Nominal source packet rate R (packets/s), before redundancy."""
        return self.pkts_per_frame * self.fps


@dataclass
class ModeCfg:
    mode: str = "plain"

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"unknown mode {self.mode!r}; choose from {MODES}")


def add_dataclass_args(parser: argparse.ArgumentParser, cls, prefix: str = "") -> None:
    """Expose every field of a config dataclass as ``--field-name`` (with its default)."""
    for f in fields(cls):
        default = f.default
        parser.add_argument(
            f"--{prefix}{f.name.replace('_', '-')}",
            dest=f"{prefix.replace('-', '_')}{f.name}",
            type=type(default),
            default=default,
            help=f"(default: {default})",
        )


def dataclass_from_args(cls, args: argparse.Namespace, prefix: str = ""):
    p = prefix.replace("-", "_")
    return cls(**{f.name: getattr(args, p + f.name) for f in fields(cls)})


def to_dict(cfg) -> dict:
    return asdict(cfg)
