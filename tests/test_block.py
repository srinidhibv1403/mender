import random

import pytest

from hfec import protocol as P
from hfec.fec.block import BlockBuilder, BlockDecoder


def source(seq, size=None, rng=random.Random(0)):
    size = size if size is not None else rng.randrange(1, 1205)
    return P.MediaPacket(P.DATA, 0, seq, seq // 7, 1_000_000 + seq, 150, rng.randbytes(size),
                         P.F_END_OF_FRAME if seq % 7 == 6 else 0)


def build(builder, n_src, start=0):
    """Returns the wire order: sources immediately, parities when a group completes."""
    wire = []
    for s in range(start, start + n_src):
        pkt = source(s)
        wire.append(pkt)
        wire += builder.add(pkt, now_us=0)
    return wire


def receive(wire, lost_positions):
    dec = BlockDecoder()
    got = {}
    for pos, pkt in enumerate(wire):
        if pos in lost_positions:
            continue
        if pkt.ptype == P.DATA:
            got[pkt.media_seq] = pkt
            recovered = dec.add_source(pkt, 0)
        else:
            recovered = dec.add_parity(pkt, 0)
        for r in recovered:
            got[r.media_seq] = r
    return got


def same(a, b):
    return (a.media_seq, a.frame_id, a.capture_ts, a.flags, a.payload) == \
           (b.media_seq, b.frame_id, b.capture_ts, b.flags, b.payload)


def test_interleaved_layout():
    wire = build(BlockBuilder(4, 6, depth=2), 8)
    assert [p.ptype for p in wire] == [P.DATA] * 8 + [P.PARITY] * 4
    assert [p.block_id for p in wire[:8]] == [0, 1] * 4            # round-robin over 2 blocks
    assert [p.block_idx for p in wire[:8]] == [0, 0, 1, 1, 2, 2, 3, 3]
    assert [(p.block_id, p.block_idx) for p in wire[8:]] == [(0, 4), (1, 4), (0, 5), (1, 5)]
    assert all(p.flags & P.F_FEC and p.k == 4 and p.n == 6 and p.depth == 2 for p in wire)


def test_burst_recovered_only_with_interleaving():
    burst = {2, 3, 4, 5}                       # 4 consecutive sources lost
    plain = build(BlockBuilder(4, 6, depth=1), 8)
    got = receive(plain, {1, 2, 3, 4})        # block 0 loses 3 > m = 2
    assert len([s for s in range(8) if s in got]) < 8
    inter = build(BlockBuilder(4, 6, depth=2), 8)
    got = receive(inter, burst)                # each block loses 2 = m
    assert sorted(got) == list(range(8))
    for pkt in inter[:8]:
        assert same(got[pkt.media_seq], pkt)


@pytest.mark.parametrize("seed", range(20))
def test_random_losses_recover_iff_enough_symbols(seed):
    rng = random.Random(seed)
    k, n, d = 6, 9, 2
    wire = build(BlockBuilder(k, n, depth=d), k * d)
    lost = set(rng.sample(range(len(wire)), rng.randrange(0, 7)))
    got = receive(wire, lost)
    for b in range(d):
        members = [i for i, p in enumerate(wire) if p.block_id == b]
        ok = len([i for i in members if i not in lost]) >= k
        srcs = [wire[i] for i in members if wire[i].ptype == P.DATA]
        if ok:
            assert all(same(got[p.media_seq], p) for p in srcs)


def test_partial_group_flush_uses_actual_k():
    b = BlockBuilder(4, 6, depth=2)
    wire = build(b, 3)
    assert b.poll(now_us=10) == []                       # flush_after_us = 0 means only explicit flush
    wire += b.flush()
    par = [p for p in wire if p.ptype == P.PARITY]
    assert sorted((p.block_id, p.k, p.n) for p in par) == [(0, 2, 4), (0, 2, 4), (1, 1, 3), (1, 1, 3)]
    got = receive(wire, {0, 2})                          # both sources of block 0
    assert sorted(got) == [0, 1, 2]


def test_flush_timer():
    b = BlockBuilder(10, 12, flush_after_us=50_000)
    b.add(source(0), now_us=0)
    assert b.poll(now_us=49_999) == []
    assert len(b.poll(now_us=50_000)) == 2


def test_reconfigure_applies_at_group_boundary():
    b = BlockBuilder(4, 5)
    b.add(source(0), 0)
    b.configure(2, 4, depth=1)
    first = build(b, 3, start=1)
    assert [p.k for p in first if p.ptype == P.PARITY] == [4]
    second = build(b, 2, start=4)
    assert all(p.k == 2 and p.n == 4 for p in second)
    assert [p.ptype for p in second].count(P.PARITY) == 2


def test_parity_before_k_known_and_late_sources():
    """Decoder copes with any arrival order."""
    wire = build(BlockBuilder(4, 6), 4)
    got = receive(list(reversed(wire)), {5})
    assert sorted(got) == [0, 1, 2, 3]
