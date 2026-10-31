"""FEC blocks on top of the erasure codecs: symbol framing, interleaving and decoding.

Symbol of a source packet (what FEC protects; built on both sides from header + payload)::

    media_seq u32 | frame_id u32 | capture_ts u64 | flags u8 | payload_len u16 | payload
    (19-byte prefix, zero-padded to the longest symbol of the block)

so a recovered symbol gives back the complete DATA packet, not just its payload.

Interleaving with depth d: the sender keeps d blocks open at once and deals consecutive
source packets round-robin across them (packet j -> block j mod d). Source packets go
on the wire immediately, in their original order; when the group of d*k sources is
complete, the parities of all d blocks are sent interleaved (P0 of every block, then
P1, ...). A loss burst of length L therefore costs each block at most ceil(L / d)
symbols, at the price of a block spanning n*d packets on the wire.
"""

from __future__ import annotations

import struct

import numpy as np

from .. import protocol as P
from .rs import get_codec

SYM_HDR = struct.Struct("!IIQBH")


def to_symbol(pkt: P.MediaPacket) -> bytes:
    return SYM_HDR.pack(pkt.media_seq, pkt.frame_id, pkt.capture_ts, pkt.flags, len(pkt.payload)) + pkt.payload


def _padded(sym: bytes, length: int) -> np.ndarray:
    arr = np.zeros(length, dtype=np.uint8)
    arr[: len(sym)] = np.frombuffer(sym, dtype=np.uint8)
    return arr


class BlockBuilder:
    """Sender side: assigns source packets to interleaved (k, n) blocks and makes parity packets."""

    def __init__(self, k: int, n: int, depth: int = 1, flush_after_us: int = 0) -> None:
        self.next_group = 0
        self.group: list[list[P.MediaPacket]] | None = None
        self.group_ids: list[int] = []
        self.group_start_us = 0
        self.pos = 0
        self.configure(k, n, depth, flush_after_us)

    def configure(self, k: int, n: int, depth: int = 1, flush_after_us: int = 0) -> None:
        """New parameters take effect at the next group (block boundary)."""
        if not (1 <= k <= n <= 255) or not 1 <= depth <= 255:
            raise ValueError(f"invalid FEC parameters k={k} n={n} depth={depth}")
        self.pending = (k, n, depth, flush_after_us)
        if self.group is None:
            self.k, self.n, self.depth, self.flush_after_us = self.pending

    def add(self, pkt: P.MediaPacket, now_us: int) -> list[P.MediaPacket]:
        """Tag ``pkt`` with its block; returns parity packets if this completes the group."""
        if self.group is None:
            self.k, self.n, self.depth, self.flush_after_us = self.pending
            self.group = [[] for _ in range(self.depth)]
            self.group_ids = [(self.next_group << 8) | off for off in range(self.depth)]
            self.next_group += 1
            self.group_start_us = now_us
            self.pos = 0
        members = self.group[self.pos % self.depth]
        pkt.block_id = self.group_ids[self.pos % self.depth]
        pkt.block_idx = len(members)
        pkt.k, pkt.n, pkt.depth = self.k, self.n, self.depth
        pkt.flags |= P.F_FEC
        members.append(pkt)
        self.pos += 1
        if self.pos == self.k * self.depth:
            return self.flush()
        return []

    def poll(self, now_us: int) -> list[P.MediaPacket]:
        """Close a group that has been open too long (slow or paused source)."""
        if self.group is not None and self.flush_after_us and now_us - self.group_start_us >= self.flush_after_us:
            return self.flush()
        return []

    def flush(self) -> list[P.MediaPacket]:
        """Close the current group (possibly with fewer than k sources per block) and return its parities."""
        if self.group is None:
            return []
        m = self.n - self.k
        per_block = []
        for block_id, members in zip(self.group_ids, self.group):
            if members and m > 0:
                per_block.append(self._parities(block_id, members, m))
        self.group = None
        out = []
        for j in range(m):                       # interleave: P_j of every block, then P_{j+1}
            out += [parities[j] for parities in per_block]
        return out

    def _parities(self, block_id: int, members: list[P.MediaPacket], m: int) -> list[P.MediaPacket]:
        syms = [to_symbol(p) for p in members]
        length = max(len(s) for s in syms)
        k = len(members)
        coded = get_codec(k, m).encode([_padded(s, length) for s in syms])
        first = members[0]
        return [P.MediaPacket(P.PARITY, 0, 0, members[-1].frame_id, min(p.capture_ts for p in members),
                              first.deadline_ms, c.tobytes(), P.F_FEC, self.depth, block_id, k + j, k, k + m)
                for j, c in enumerate(coded)]


class _BlockState:
    __slots__ = ("k", "n", "depth", "deadline_ms", "symbols", "created_us", "done")

    def __init__(self, now_us: int) -> None:
        self.k: int | None = None   # known once a parity arrives (it carries the actual k)
        self.n = 0
        self.depth = 1
        self.deadline_ms = 0
        self.symbols: dict[int, bytes] = {}
        self.created_us = now_us
        self.done = False


class BlockDecoder:
    """Receiver side: collects symbols per block and rebuilds missing source packets."""

    def __init__(self) -> None:
        self.blocks: dict[int, _BlockState] = {}
        self.decode_failures = 0

    def _state(self, block_id: int, now_us: int) -> _BlockState:
        st = self.blocks.get(block_id)
        if st is None:
            st = self.blocks[block_id] = _BlockState(now_us)
        return st

    def add_source(self, pkt: P.MediaPacket, now_us: int) -> list[P.MediaPacket]:
        """Register an available source packet (original, retransmitted or recovered)."""
        if not pkt.flags & P.F_FEC:
            return []
        st = self._state(pkt.block_id, now_us)
        st.symbols.setdefault(pkt.block_idx, to_symbol(pkt))
        return self._try_decode(pkt.block_id, st)

    def add_parity(self, pkt: P.MediaPacket, now_us: int) -> list[P.MediaPacket]:
        st = self._state(pkt.block_id, now_us)
        st.k, st.n, st.depth, st.deadline_ms = pkt.k, pkt.n, pkt.depth, pkt.deadline_ms
        st.symbols.setdefault(pkt.block_idx, pkt.payload)
        return self._try_decode(pkt.block_id, st)

    def symbol_count(self, block_id: int) -> int:
        st = self.blocks.get(block_id)
        return len(st.symbols) if st else 0

    def missing(self, block_id: int) -> list[int] | None:
        """Source indices still missing in a block (None if k is not known yet)."""
        st = self.blocks.get(block_id)
        if st is None or st.k is None:
            return None
        return [i for i in range(st.k) if i not in st.symbols]

    def _try_decode(self, block_id: int, st: _BlockState) -> list[P.MediaPacket]:
        if st.done or st.k is None:
            return []
        missing = [i for i in range(st.k) if i not in st.symbols]
        if not missing:
            st.done = True
            return []
        if len(st.symbols) < st.k:
            return []
        length = max(len(s) for s in st.symbols.values())
        try:
            recovered = get_codec(st.k, st.n - st.k).decode(
                {i: _padded(s, length) for i, s in st.symbols.items()})
        except ValueError:
            self.decode_failures += 1
            return []
        st.done = True
        out = []
        for idx, arr in recovered.items():
            sym = arr.tobytes()
            media_seq, frame_id, capture_ts, flags, plen = SYM_HDR.unpack_from(sym)
            payload = sym[SYM_HDR.size: SYM_HDR.size + plen]
            st.symbols[idx] = sym
            out.append(P.MediaPacket(P.DATA, 0, media_seq, frame_id, capture_ts, st.deadline_ms, payload,
                                     flags, st.depth, block_id, idx, st.k, st.n))
        return out

    def expire(self, older_than_us: int) -> None:
        """Forget blocks created before ``older_than_us`` (their deadlines have passed)."""
        for bid in [b for b, st in self.blocks.items() if st.created_us < older_than_us]:
            del self.blocks[bid]
