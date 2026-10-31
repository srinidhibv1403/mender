"""Metric collection (receiver side) and the per-run summary that merges sender and receiver.

Definitions (used verbatim in the report, Ch 8):
  on-time packet ratio  = source packets usable by their deadline / source packets sent
  on-time frame ratio   = frames whose every packet was usable by the frame deadline / frames sent
  raw PDR               = original source packets that arrived (any time, before recovery) / source packets sent
  latency               = time a source packet became usable (arrival, FEC decode or retransmission) - capture time
  jitter                = RFC 3550 interarrival jitter over original DATA packets (capture timestamp as RTP ts)
  goodput               = media bytes of on-time source packets / stream duration
  overhead              = (parity bytes + retransmission bytes) / original data bytes  (whole datagrams)
  useless retransmissions = retransmissions that arrived after the deadline or for a packet already usable
"""

from __future__ import annotations

import csv
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# how a source packet became available at the receiver
VIA_ORIG = "orig"
VIA_FEC = "fec"
VIA_ARQ = "arq"

CSV_FIELDS = ("media_seq", "frame_id", "capture_us", "deadline_us", "avail_us", "via", "ontime")


@dataclass
class ReceiverMetrics:
    wire_received: int = 0
    wire_highest: int = -1
    src_received_orig: int = 0
    src_ontime: int = 0
    src_late: int = 0
    recovered_fec: int = 0
    recovered_arq: int = 0
    late_retx: int = 0          # retransmissions that arrived after the deadline
    dup_retx: int = 0           # retransmissions of packets that were already usable
    dup_retx_by_via: Counter = field(default_factory=Counter)   # ... broken down by how they became usable
    nacks_sent: int = 0         # NACK datagrams
    nack_requests: int = 0      # media packets requested in them
    duplicates: int = 0
    frames_seen: int = 0
    frames_ontime: int = 0
    frames_incomplete: int = 0
    media_bytes_ontime: int = 0
    # counted at each frame's playout deadline, so live ratios have no in-flight bias
    src_due: int = 0            # source packets whose deadline has passed (lost frames estimated)
    src_ontime_due: int = 0     # ... of which usable in time
    frames_due: int = 0
    frames_lost: int = 0        # frames of which no packet ever became usable
    jitter_us: float = 0.0
    latencies_us: list[int] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    recent: deque = field(default_factory=deque)    # (avail_us, latency_us) of the last second, for live views
    _prev_transit: int | None = None

    def on_wire(self, wire_seq: int) -> None:
        self.wire_received += 1
        if wire_seq > self.wire_highest:
            self.wire_highest = wire_seq

    def on_original_transit(self, arrival_us: int, capture_us: int) -> None:
        """RFC 3550 section 6.4.1 interarrival jitter."""
        transit = arrival_us - capture_us
        if self._prev_transit is not None:
            self.jitter_us += (abs(transit - self._prev_transit) - self.jitter_us) / 16.0
        self._prev_transit = transit

    def on_source_available(self, media_seq: int, frame_id: int, capture_us: int,
                            deadline_us: int, avail_us: int, via: str, media_len: int) -> bool:
        """Record the first time a source packet became usable. Returns True if on time."""
        ontime = avail_us <= deadline_us
        if ontime:
            self.src_ontime += 1
            self.media_bytes_ontime += media_len
        else:
            self.src_late += 1
        if via == VIA_ORIG:
            self.src_received_orig += 1
        elif via == VIA_FEC:
            self.recovered_fec += 1
        elif via == VIA_ARQ:
            self.recovered_arq += 1
        self.latencies_us.append(avail_us - capture_us)
        self.recent.append((avail_us, avail_us - capture_us))
        self.rows.append((media_seq, frame_id, capture_us, deadline_us, avail_us, via, int(ontime)))
        return ontime

    def summary(self) -> dict:
        lat = np.asarray(self.latencies_us, dtype=float) / 1000.0
        pct = (lambda q: float(np.percentile(lat, q))) if lat.size else (lambda q: None)
        return {
            "wire_received": self.wire_received,
            "wire_highest": self.wire_highest,
            "src_received_orig": self.src_received_orig,
            "src_ontime": self.src_ontime,
            "src_late": self.src_late,
            "recovered_fec": self.recovered_fec,
            "recovered_arq": self.recovered_arq,
            "late_retx": self.late_retx,
            "dup_retx": self.dup_retx,
            "dup_retx_by_via": dict(self.dup_retx_by_via),
            "nacks_sent": self.nacks_sent,
            "nack_requests": self.nack_requests,
            "duplicates": self.duplicates,
            "frames_seen": self.frames_seen,
            "frames_ontime": self.frames_ontime,
            "frames_incomplete": self.frames_incomplete,
            "media_bytes_ontime": self.media_bytes_ontime,
            "jitter_ms": self.jitter_us / 1000.0,
            "latency_ms": {
                "mean": float(lat.mean()) if lat.size else None,
                "p50": pct(50), "p95": pct(95), "p99": pct(99),
                "max": float(lat.max()) if lat.size else None,
            },
        }

    def live(self, now_us: int) -> dict:
        """Cheap snapshot for telemetry: cumulative counters plus latency over the last second."""
        while self.recent and now_us - self.recent[0][0] > 1_000_000:
            self.recent.popleft()
        lat = np.fromiter((x[1] for x in self.recent), dtype=float) / 1000.0
        window = {"mean": float(lat.mean()), "p50": float(np.percentile(lat, 50)),
                  "p95": float(np.percentile(lat, 95)), "p99": float(np.percentile(lat, 99))} if lat.size else None
        return {
            "src_due": self.src_due, "src_ontime_due": self.src_ontime_due, "frames_due": self.frames_due,
            "frames_ontime": self.frames_ontime, "frames_lost": self.frames_lost,
            "src_received_orig": self.src_received_orig, "recovered_fec": self.recovered_fec,
            "recovered_arq": self.recovered_arq, "late_retx": self.late_retx, "dup_retx": self.dup_retx,
            "nack_requests": self.nack_requests, "media_bytes_ontime": self.media_bytes_ontime,
            "wire_received": self.wire_received, "jitter_ms": self.jitter_us / 1000.0, "latency_window_ms": window,
        }

    def write_csv(self, path: str | Path) -> None:
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(CSV_FIELDS)
            w.writerows(sorted(self.rows))


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def final_metrics(sender: dict, receiver: dict) -> dict:
    """Merge sender and receiver summaries into the metrics reported per run."""
    src_pkts = sender["src_pkts"]
    bytes_by = sender["bytes"]
    overhead = _ratio(bytes_by.get("PARITY", 0) + bytes_by.get("RETX", 0), bytes_by.get("DATA", 0))
    wire_sent = sum(sender["pkts"].values())
    return {
        "ontime_pkt_ratio": _ratio(receiver["src_ontime"], src_pkts),
        "ontime_frame_ratio": _ratio(receiver["frames_ontime"], sender["frames_sent"]),
        "raw_pdr": _ratio(receiver["src_received_orig"], src_pkts),
        "wire_loss": 1 - receiver["wire_received"] / wire_sent if wire_sent else None,
        "latency_ms": receiver["latency_ms"],
        "jitter_ms": receiver["jitter_ms"],
        "goodput_kbps": receiver["media_bytes_ontime"] * 8 / 1000 / sender["duration_s"],
        "overhead_pct": 100 * overhead if overhead is not None else None,
        "retx_sent": sender["pkts"].get("RETX", 0),
        "recovered_fec": receiver["recovered_fec"],
        "recovered_arq": receiver["recovered_arq"],
        "skipped": src_pkts - receiver["src_ontime"] - receiver["src_late"],
        "late_retx": receiver["late_retx"],
        "useless_retx": receiver["late_retx"] + receiver["dup_retx"],
        "nack_requests": receiver["nack_requests"],
        "retx_dropped_late": sender.get("retx_dropped_late", 0),
        "decisions": receiver.get("decisions", {}),
        "frames_sent": sender["frames_sent"],
        "src_pkts": src_pkts,
    }
