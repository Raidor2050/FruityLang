from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge import wire

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("n", [0, 1, 6, 7, 8, 13, 14, 15, 209, 210, 211, 1000])
def test_pack7_roundtrip(n: int) -> None:
    rng = random.Random(n)
    data = bytes(rng.randrange(256) for _ in range(n))
    packed = wire.pack7(data)
    assert all(b < 0x80 for b in packed)
    assert wire.unpack7(packed) == data


def test_pack7_size() -> None:
    assert len(wire.pack7(bytes(wire.RAW_PER_FRAME))) == wire.MAX_PACKED_PER_FRAME


def test_unpack7_rejects_bad_input() -> None:
    with pytest.raises(wire.WireError):
        wire.unpack7(b"\x00")
    with pytest.raises(wire.WireError):
        wire.unpack7(b"\x00\x80")


def test_frame_layout() -> None:
    (frame,) = wire.encode(wire.T_REQUEST, 300, {"op": "transport.play"})
    assert frame[:4] == bytes([0xF0, 0x7D, 0x46, 0x4C])
    assert frame[4] == wire.PROTOCOL_VERSION
    assert frame[5] == wire.T_REQUEST
    assert (frame[6] << 7) | frame[7] == 300
    assert frame[8:10] == bytes([0, 1])
    assert frame[-1] == 0xF7
    assert all(b < 0x80 for b in frame[1:-1])
    assert len(frame) <= 11 + wire.MAX_PACKED_PER_FRAME


def test_large_payload_chunks_and_reassembles() -> None:
    payload = {"names": [f"Channel {i} ✓ ünïcode" for i in range(200)]}
    frames = wire.encode(wire.T_RESPONSE, 7, payload)
    assert len(frames) > 1
    assert all(len(f) <= 11 + wire.MAX_PACKED_PER_FRAME for f in frames)
    r = wire.Reassembler()
    out = [r.feed(f) for f in frames]
    assert out[:-1] == [None] * (len(frames) - 1)
    assert out[-1] == (wire.PROTOCOL_VERSION, wire.T_RESPONSE, 7, payload)
    assert r.pending() == 0


def test_stale_partial_is_discarded_when_a_message_restarts() -> None:
    """MIDI keeps order, so a new chunk 0 means the old partial is dead (e.g. a timeout)."""
    payload = {"x": "y" * 600}
    frames = wire.encode(wire.T_REQUEST, 9, payload)
    r = wire.Reassembler()
    r.feed(frames[0])  # first attempt dies after one chunk
    out = [r.feed(f) for f in frames]  # retry with the same reqId
    assert out[-1] is not None and out[-1][3] == payload


def test_interleaved_messages_reassemble_independently() -> None:
    a = wire.encode(wire.T_RESPONSE, 1, {"x": "a" * 500})
    b = wire.encode(wire.T_RESPONSE, 2, {"x": "b" * 500})
    r = wire.Reassembler()
    done: list[Any] = []
    for fa, fb in zip(a, b, strict=True):
        for f in (fa, fb):
            m = r.feed(f)
            if m:
                done.append(m)
    assert [m[2] for m in done] == [1, 2]


def test_empty_payload() -> None:
    (frame,) = wire.encode(wire.T_PING, 5)
    assert wire.Reassembler().feed(frame) == (wire.PROTOCOL_VERSION, wire.T_PING, 5, None)


def test_rejects_foreign_and_broken_frames() -> None:
    assert not wire.is_ours(bytes([0xF0, 0x00, 0x20, 0x29, 0xF7]))
    with pytest.raises(wire.WireError):
        wire.decode_frame(bytes([0xF0, 0x7D, 0x46, 0x4C, 1, 1, 0, 1, 0, 1]))  # no F7
    with pytest.raises(wire.WireError):
        wire.decode_frame(bytes([0xF0, 0x7D, 0x46, 0x4C, 1, 1, 0, 1, 2, 1, 0xF7]))  # chunk>=chunks
    with pytest.raises(wire.WireError):
        wire.decode_frame(bytes([0xF0, 0x01, 0xF7]))


def test_encode_limits() -> None:
    with pytest.raises(wire.WireError):
        wire.encode(wire.T_REQUEST, wire.MAX_REQ_ID + 1)
    with pytest.raises(wire.WireError):
        wire.encode(wire.T_REQUEST, 1, "x" * (wire.RAW_PER_FRAME * wire.MAX_CHUNKS + 10))


SAMPLES: list[Any] = [
    None,
    True,
    False,
    0,
    -7,
    12345678901234,
    1.5,
    -0.25,
    1e-7,
    "",
    "plain",
    'quote " back \\ slash / tab\t nl\n cr\r bs\b ff\f',
    "ctrl \x01\x1f",
    "ünïcødé ✓ 🎹",
    [],
    {},
    [1, [2, [3]]],
    {"a": {"b": [True, None, "c"]}, "n": 140.0},
]


@pytest.mark.parametrize("value", SAMPLES)
def test_fallback_json_matches_stdlib(value: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wire, "_json", None)
    encoded = wire.dumps(value)
    assert json.loads(encoded) == value
    assert wire.loads(encoded) == value
    assert wire.loads(json.dumps(value)) == value
    assert wire.loads(json.dumps(value, indent=2)) == value


@pytest.mark.parametrize(
    "bad", ["", "{", "[1,", '{"a" 1}', '{"a":1,}x', "tru", '"unterminated', '"\\q"', "{1:2}", "@"]
)
def test_fallback_json_rejects_garbage(bad: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wire, "_json", None)
    with pytest.raises((wire.WireError, ValueError)):
        wire.loads(bad)


def test_fallback_json_rejects_unencodable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wire, "_json", None)
    for bad in (float("nan"), {1: 2}, object()):
        with pytest.raises(wire.WireError):
            wire.dumps(bad)


def test_fl_copy_is_in_sync() -> None:
    src = REPO / "core" / "fruitylang" / "bridge" / "wire.py"
    copy = REPO / "fl" / "Hardware" / "FruityLang" / "fruity_wire.py"
    assert copy.read_bytes() == src.read_bytes(), "run `python tools/sync_fl.py`"
