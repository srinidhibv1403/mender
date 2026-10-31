import pytest

from hfec.recovery import NACK, SKIP, WAIT_FEC, SourceRef, decide, estimate_deadline, infer_block

MS = 1000
MARGIN = 10 * MS


def d(now, deadline, rtt, fec_eta, arq=True, aware=True, p_fec=1.0, p_arq=1.0, p_need=1.0):
    return decide(now * MS, deadline * MS, rtt * MS, MARGIN, None if fec_eta is None else fec_eta * MS,
                  arq, aware, p_fec, p_arq, p_need)


@pytest.mark.parametrize("args, action, check_at", [
    # FEC arrives in time and a NACK would still fit afterwards -> wait (free), check after FEC
    ((0, 150, 40, 30), WAIT_FEC, 40),
    # FEC in time, NACK only possible now -> pick the likelier; tie goes to FEC
    ((0, 150, 100, 60), WAIT_FEC, 70),
    # ... and ARQ when it is clearly more reliable and FEC alone misses the reliability target
    ((0, 150, 100, 60, True, True, 0.3, 0.95), NACK, 110),
    ((0, 150, 100, 60, True, True, 0.85, 0.95, 0.9), NACK, 110),
    # FEC good enough for the target: stay with the free option even if ARQ is a bit likelier
    ((0, 150, 100, 60, True, True, 0.92, 0.95, 0.9), WAIT_FEC, 70),
    # no FEC chance, NACK fits -> NACK, re-check one RTT later
    ((0, 150, 100, None), NACK, 110),
    # NACK cannot make it: now + RTT + margin >= deadline -> skip
    ((0, 150, 140, None), SKIP, None),
    ((50, 150, 90, None), SKIP, None),
    # FEC too late, NACK too late -> skip
    ((0, 100, 95, 95), SKIP, None),
    # FEC too late but NACK fits -> NACK
    ((0, 150, 50, 145), NACK, 60),
    # FEC only (no ARQ in this mode): wait if in time, skip otherwise
    ((0, 150, 10, 50, False), WAIT_FEC, 60),
    ((0, 150, 10, 145, False), SKIP, None),
])
def test_decision_table(args, action, check_at):
    out = d(*args)
    assert out.action == action
    assert out.check_at_us == (None if check_at is None else check_at * MS)


def test_naive_arq_ignores_deadline():
    out = d(0, 150, 400, None, arq=True, aware=False)
    assert out.action == NACK and out.check_at_us == 410 * MS


def test_never_requests_data_that_would_be_late():
    for now in range(0, 150, 5):
        for rtt in range(5, 200, 5):
            out = d(now, 150, rtt, None)
            if out.action == NACK:
                assert now + rtt + MARGIN / MS < 150


def ref(seq, block_idx, offset, depth=2, k=4, n=6, group=3, frame_id=10, idx=0, cnt=7, deadline=1_000_000):
    return SourceRef(seq, deadline, frame_id, idx, cnt, (group << 8) | offset, block_idx, depth, k, n, True)


def test_infer_block_interleaved():
    # group 3, depth 2, k 4: sources start at media_seq 100; seq 105 is j=5 -> block offset 1, index 2
    r = ref(seq=105, block_idx=2, offset=1)
    assert infer_block(102, r) == ((3 << 8) | 0, 1, 107)
    assert infer_block(100, r) == ((3 << 8) | 0, 0, 107)
    assert infer_block(107, r) == ((3 << 8) | 1, 3, 107)
    assert infer_block(108, r) is None and infer_block(99, r) is None   # other groups
    assert infer_block(102, SourceRef(105, 0, 0, 0, 1)) is None          # not FEC protected


def test_estimate_deadline():
    fi = 33_333
    prev = ref(seq=20, block_idx=0, offset=0, frame_id=2, idx=3, cnt=7, deadline=200_000)
    nxt = ref(seq=40, block_idx=0, offset=0, frame_id=5, idx=2, cnt=7, deadline=300_000)
    assert estimate_deadline(39, prev, nxt, fi) == 300_000      # same frame as nxt (idx 0..1 of frame 5)
    assert estimate_deadline(38, prev, nxt, fi) == 300_000
    assert estimate_deadline(21, prev, nxt, fi) == 200_000      # rest of prev's frame (idx 4..6)
    assert estimate_deadline(23, prev, nxt, fi) == 200_000
    assert estimate_deadline(24, prev, nxt, fi) == 233_333      # first wholly lost frame (seqs 24..30)
    assert estimate_deadline(30, prev, nxt, fi) == 233_333
    assert estimate_deadline(31, prev, nxt, fi) == 266_666      # second wholly lost frame (31..37)
    assert estimate_deadline(37, prev, nxt, fi) == 266_666
    assert estimate_deadline(5, None, nxt, fi) == 300_000 - fi
