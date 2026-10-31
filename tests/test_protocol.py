import struct

import pytest

from hfec import protocol as P


def make_media(**kw):
    base = dict(ptype=P.DATA, wire_seq=7, media_seq=1234, frame_id=41,
                capture_ts=987_654_321_012, deadline_ms=150, payload=b"\x00\x01hello",
                flags=P.F_END_OF_FRAME | P.F_FEC, depth=4, block_id=99, block_idx=3, k=8, n=10)
    base.update(kw)
    return P.MediaPacket(**base)


@pytest.mark.parametrize("ptype", [P.DATA, P.PARITY, P.RETX])
def test_media_roundtrip(ptype):
    pkt = make_media(ptype=ptype)
    data = pkt.encode()
    assert len(data) == 36 + len(pkt.payload)
    assert P.decode(data) == pkt


def test_media_header_is_network_byte_order():
    data = make_media(wire_seq=0x01020304, media_seq=0x0A0B0C0D).encode()
    assert data[0] == P.VERSION and data[1] == P.DATA
    assert data[4:8] == b"\x01\x02\x03\x04"
    assert data[8:12] == b"\x0a\x0b\x0c\x0d"
    assert struct.unpack("!Q", data[16:24])[0] == 987_654_321_012
    assert struct.unpack("!H", data[34:36])[0] == 7


def test_max_field_values():
    pkt = make_media(wire_seq=2**32 - 1, media_seq=2**32 - 1, frame_id=2**32 - 1,
                     capture_ts=2**64 - 1, deadline_ms=2**16 - 1, block_id=2**32 - 1,
                     block_idx=255, k=255, n=255, depth=255)
    assert P.decode(pkt.encode()) == pkt


def test_deadline_us():
    assert make_media(capture_ts=1_000_000, deadline_ms=150).deadline_us == 1_150_000


def test_feedback_roundtrip():
    fb = P.Feedback(report_seq=5, highest_wire_seq=1000, expected=210, received=200,
                    c00=180, c01=10, c10=9, c11=11, echo_wire_seq=999, hold_us=1500, jitter_us=800)
    data = fb.encode()
    assert len(data) == 48
    assert P.decode(data) == fb


def test_nack_roundtrip_and_grouping():
    seqs = [100, 101, 105, 116, 117, 500]
    entries = P.nack_entries(seqs)
    # 100..116 fit in one (pid, blp) entry; 117 starts a new one; 500 another
    assert entries[0][0] == 100 and len(entries) == 3
    nack = P.Nack(nack_seq=3, media_seqs=seqs)
    out = P.decode(nack.encode())
    assert out.nack_seq == 3 and out.media_seqs == sorted(seqs)


def test_nack_duplicates_removed():
    assert P.decode(P.Nack(1, [5, 5, 6]).encode()).media_seqs == [5, 6]


@pytest.mark.parametrize("data, msg", [
    (b"", "too short"),
    (b"\x00\x01" + b"\x00" * 40, "bad version"),
    (bytes([P.VERSION, 99]), "unknown packet type"),
    (bytes([P.VERSION, P.DATA]) + b"\x00" * 10, "truncated media header"),
    (bytes([P.VERSION, P.FEEDBACK]) + b"\x00" * 10, "bad feedback length"),
    (bytes([P.VERSION, P.NACK, 0, 2, 0, 0, 0, 0]) + b"\x00" * 6, "bad NACK length"),
])
def test_malformed(data, msg):
    with pytest.raises(P.ProtocolError, match=msg):
        P.decode(data)


def test_payload_length_mismatch():
    data = make_media().encode() + b"extra"
    with pytest.raises(P.ProtocolError, match="payload length"):
        P.decode(data)
