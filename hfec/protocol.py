"""Wire format. All multi-byte fields are big-endian (network byte order, ``struct`` "!").

Every datagram starts with ``version`` (u8) and ``type`` (u8).

Media packets (DATA, PARITY, RETX) use a fixed 36-byte header::

    off size field        notes
    0   1    version      0xA1
    1   1    type         1 DATA, 2 PARITY, 3 RETX
    2   1    flags        bit0 end-of-frame, bit1 keyframe, bit2 FEC-protected
    3   1    depth        interleaving depth d of the block
    4   4    wire_seq     transmission order; every datagram on the data path gets one
    8   4    media_seq    source packet number (0 for parity)
    12  4    frame_id
    16  8    capture_ts   sender clock, microseconds; deadline = capture_ts + deadline_ms
    24  2    deadline_ms  playout budget D
    26  4    block_id     (group << 8) | offset: the d blocks interleaved together form a group
    30  1    block_idx    0..k-1 source, k..n-1 parity
    31  1    k
    32  1    n
    33  1    rtt_hint     sender's RTT estimate (SRTT + 4 RTTVAR) in 2 ms units; 0 = unknown
    34  2    payload_len

A source packet's position in its group is  j = block_idx * depth + offset,  so the
receiver can place a *missing* media_seq s in its block: s belongs to the group whose
first source is  media_seq - j  and, if inside it, to block offset (s - start) mod depth.
    36  ...  payload

FEEDBACK (receiver -> sender, periodic)::

    0 version | 1 type=4 | 2 reserved u16
    4 report_seq u32 | 8 highest_wire_seq u32 | 12 expected u32 | 16 received u32
    20 c00 | 24 c01 | 28 c10 | 32 c11       (loss-indicator transitions on wire_seq, this interval)
    36 echo_wire_seq u32 | 40 hold_us u32    (RTT: sender looks up send time of echo_wire_seq)
    44 jitter_us u32                         (RFC 3550 interarrival jitter estimate)

NACK (receiver -> sender), RFC 4585 generic-NACK style entries::

    0 version | 1 type=5 | 2 count u16 | 4 nack_seq u32
    then count x (pid u32, blp u16): pid is a lost media_seq, bit i of blp means pid+i+1 is lost too.

Media payload format (inside DATA/RETX payload, like an RTP payload header; FEC protects it too)::

    0 frame_pkt_idx u16 | 2 frame_pkt_cnt u16 | 4 media bytes
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Iterable

VERSION = 0xA1

# packet types
DATA = 1
PARITY = 2
RETX = 3
FEEDBACK = 4
NACK = 5

TYPE_NAMES = {DATA: "DATA", PARITY: "PARITY", RETX: "RETX", FEEDBACK: "FEEDBACK", NACK: "NACK"}
MEDIA_TYPES = (DATA, PARITY, RETX)

# flags
F_END_OF_FRAME = 0x01
F_KEYFRAME = 0x02
F_FEC = 0x04

MEDIA_HDR = struct.Struct("!BBBBIIIQHIBBBBH")
FEEDBACK_FMT = struct.Struct("!BBHIIIIIIIIIII")
NACK_HDR = struct.Struct("!BBHI")
NACK_ENTRY = struct.Struct("!IH")

APP_HDR = struct.Struct("!HH")

assert MEDIA_HDR.size == 36
assert FEEDBACK_FMT.size == 48

MAX_NACK_ENTRIES = 200


class ProtocolError(ValueError):
    """Raised for datagrams that are truncated, have a bad version or an unknown type."""


@dataclass(slots=True)
class MediaPacket:
    ptype: int
    wire_seq: int
    media_seq: int
    frame_id: int
    capture_ts: int
    deadline_ms: int
    payload: bytes = b""
    flags: int = 0
    depth: int = 1
    block_id: int = 0
    block_idx: int = 0
    k: int = 0
    n: int = 0
    rtt_hint: int = 0

    @property
    def deadline_us(self) -> int:
        return self.capture_ts + self.deadline_ms * 1000

    def encode(self) -> bytes:
        return MEDIA_HDR.pack(
            VERSION, self.ptype, self.flags, self.depth,
            self.wire_seq, self.media_seq, self.frame_id,
            self.capture_ts, self.deadline_ms,
            self.block_id, self.block_idx, self.k, self.n, self.rtt_hint,
            len(self.payload),
        ) + self.payload


@dataclass(slots=True)
class Feedback:
    report_seq: int
    highest_wire_seq: int
    expected: int
    received: int
    c00: int
    c01: int
    c10: int
    c11: int
    echo_wire_seq: int
    hold_us: int
    jitter_us: int

    def encode(self) -> bytes:
        return FEEDBACK_FMT.pack(
            VERSION, FEEDBACK, 0,
            self.report_seq, self.highest_wire_seq, self.expected, self.received,
            self.c00, self.c01, self.c10, self.c11,
            self.echo_wire_seq, self.hold_us, self.jitter_us,
        )


@dataclass(slots=True)
class Nack:
    nack_seq: int
    media_seqs: list[int]

    def encode(self) -> bytes:
        entries = nack_entries(self.media_seqs)
        if len(entries) > MAX_NACK_ENTRIES:
            raise ProtocolError("too many NACK entries")
        out = [NACK_HDR.pack(VERSION, NACK, len(entries), self.nack_seq)]
        out += [NACK_ENTRY.pack(pid, blp) for pid, blp in entries]
        return b"".join(out)


def group_of(block_id: int) -> tuple[int, int]:
    """(group number, offset within the group) of a block id."""
    return block_id >> 8, block_id & 0xFF


def rtt_hint_encode(rtt_ms: float | None) -> int:
    if rtt_ms is None:
        return 0
    return max(1, min(255, round(rtt_ms / 2)))


def nack_entries(seqs: Iterable[int]) -> list[tuple[int, int]]:
    """Group sorted media sequence numbers into (pid, blp) entries."""
    entries: list[tuple[int, int]] = []
    for s in sorted(set(seqs)):
        if entries:
            pid, blp = entries[-1]
            off = s - pid - 1
            if 0 <= off < 16:
                entries[-1] = (pid, blp | (1 << off))
                continue
        entries.append((s, 0))
    return entries


def expand_nack_entries(entries: Iterable[tuple[int, int]]) -> list[int]:
    out = []
    for pid, blp in entries:
        out.append(pid)
        out += [pid + i + 1 for i in range(16) if blp >> i & 1]
    return out


def packet_type(data: bytes) -> int:
    if len(data) < 2:
        raise ProtocolError("datagram too short")
    if data[0] != VERSION:
        raise ProtocolError(f"bad version 0x{data[0]:02x}")
    return data[1]


def decode(data: bytes) -> MediaPacket | Feedback | Nack:
    """Decode any datagram of this protocol; raises ProtocolError on malformed input."""
    ptype = packet_type(data)
    if ptype in MEDIA_TYPES:
        if len(data) < MEDIA_HDR.size:
            raise ProtocolError("truncated media header")
        (_, _, flags, depth, wire_seq, media_seq, frame_id, capture_ts, deadline_ms,
         block_id, block_idx, k, n, rtt_hint, plen) = MEDIA_HDR.unpack_from(data)
        payload = data[MEDIA_HDR.size:]
        if len(payload) != plen:
            raise ProtocolError(f"payload length {len(payload)} != header {plen}")
        return MediaPacket(ptype, wire_seq, media_seq, frame_id, capture_ts, deadline_ms,
                           bytes(payload), flags, depth, block_id, block_idx, k, n, rtt_hint)
    if ptype == FEEDBACK:
        if len(data) != FEEDBACK_FMT.size:
            raise ProtocolError("bad feedback length")
        return Feedback(*FEEDBACK_FMT.unpack(data)[3:])
    if ptype == NACK:
        if len(data) < NACK_HDR.size:
            raise ProtocolError("truncated NACK header")
        _, _, count, nack_seq = NACK_HDR.unpack_from(data)
        if len(data) != NACK_HDR.size + count * NACK_ENTRY.size:
            raise ProtocolError("bad NACK length")
        entries = [NACK_ENTRY.unpack_from(data, NACK_HDR.size + i * NACK_ENTRY.size)
                   for i in range(count)]
        return Nack(nack_seq, expand_nack_entries(entries))
    raise ProtocolError(f"unknown packet type {ptype}")
