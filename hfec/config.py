"""Configuration dataclasses shared by sender, receiver, proxy and the experiment runner."""

from __future__ import annotations

import argparse
import math
from dataclasses import asdict, dataclass, fields

MODES = ("plain", "fixed_fec", "arq", "bolot", "hybrid")
# ablations: deadline-aware ARQ only; fixed FEC + deadline-aware ARQ; hybrid with a loss-rate-only
# (Bernoulli) channel model; hybrid without interleaving
ABLATION_MODES = ("arq_dl", "fec_arq", "hybrid_noburst", "hybrid_nointerleave")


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
class ImpairCfg:
    """Impairment applied by the proxy to one direction of the path.

    Loss: ``loss_pct`` = 0 -> no loss; ``burst`` False -> independent (Bernoulli) loss;
    ``burst`` True -> simplified Gilbert model with mean loss ``loss_pct`` and mean burst
    length ``burst_len`` packets. Setting ``ge_p`` > 0 instead selects a full 4-parameter
    Gilbert-Elliott channel (ge_p, ge_r, ge_hg, ge_hb) and ignores loss_pct/burst.
    Delay: one-way ``delay_ms`` plus Gaussian jitter with std-dev ``jitter_ms`` (clipped at 0).
    With ``reorder`` False, packets leave in arrival order (later packets wait if needed).
    """
    loss_pct: float = 0.0
    burst: bool = False
    burst_len: float = 4.0
    delay_ms: float = 0.0
    jitter_ms: float = 0.0
    reorder: bool = False
    ge_p: float = 0.0
    ge_r: float = 0.0
    ge_hg: float = 0.0
    ge_hb: float = 1.0
    seed: int = 1


@dataclass
class FecCfg:
    """Fixed-FEC parameters (also the starting point of adaptive modes) and controller settings."""
    k: int = 10
    n: int = 12
    depth: int = 1
    flush_ms: int = 0           # close a partly filled block group after this long; 0 = deadline_ms / 2
    target_loss: float = 0.005  # controller target q* for residual packet loss
    update_ms: int = 500        # how often the adaptive controller re-optimises
    warmup_pkts: int = 300      # packets observed before the first adaptive decision
    est_decay: float = 0.98     # Gilbert estimator forgetting factor per feedback report


@dataclass
class ModeCfg:
    mode: str = "plain"

    def __post_init__(self) -> None:
        if self.mode not in MODES + ABLATION_MODES:
            raise ValueError(f"unknown mode {self.mode!r}; choose from {MODES + ABLATION_MODES}")


def str2bool(text: str) -> bool:
    if text.lower() in ("1", "true", "yes", "on"):
        return True
    if text.lower() in ("0", "false", "no", "off"):
        return False
    raise argparse.ArgumentTypeError(f"expected a boolean, got {text!r}")


def add_dataclass_args(parser: argparse.ArgumentParser, cls, prefix: str = "") -> None:
    """Expose every field of a config dataclass as ``--field-name`` (with its default)."""
    for f in fields(cls):
        default = f.default
        parser.add_argument(
            f"--{prefix}{f.name.replace('_', '-')}",
            dest=f"{prefix.replace('-', '_')}{f.name}",
            type=str2bool if isinstance(default, bool) else type(default),
            default=default,
            help=f"(default: {default})",
        )


def dataclass_from_args(cls, args: argparse.Namespace, prefix: str = ""):
    p = prefix.replace("-", "_")
    return cls(**{f.name: getattr(args, p + f.name) for f in fields(cls)})


def to_dict(cfg) -> dict:
    return asdict(cfg)


def to_cli_args(cfg, prefix: str = "") -> list[str]:
    """Inverse of add_dataclass_args: turn a config into ``--field value`` arguments."""
    out = []
    for key, value in asdict(cfg).items():
        out += [f"--{prefix}{key.replace('_', '-')}", str(value)]
    return out
