"""What a MIDI file says beyond its notes: the sustain pedal, hits between the steps, bends."""

from __future__ import annotations

import struct

from fruitylang.studio import midi, model


def _file(*events: tuple[int, bytes], channel: int = 0) -> bytes:
    """One track at 480 ticks a beat; events are (tick, message without its channel)."""
    body, now = b"", 0
    for tick, msg in sorted(events, key=lambda e: e[0]):
        delta, now = tick - now, tick
        body += bytes((delta >> 7 | 0x80, delta & 127)) if delta > 127 else bytes((delta,))
        body += bytes((msg[0] | channel,)) + msg[1:]
    body += b"\0\xff\x2f\0"
    head = b"MThd" + struct.pack(">IHHH", 6, 1, 1, 480)
    return head + b"MTrk" + struct.pack(">I", len(body)) + body


def _on(key: int) -> bytes:
    return bytes((0x90, key, 100))


def _off(key: int) -> bytes:
    return bytes((0x80, key, 0))


DOWN, UP = bytes((0xB0, 64, 127)), bytes((0xB0, 64, 0))


def test_the_pedal_holds_what_was_let_go() -> None:
    song = midi.parse(_file((0, DOWN), (0, _on(60)), (120, _off(60)), (240, _on(64)),
                            (480, _on(60)), (600, _off(60)), (960, UP), (1200, _off(64)),
                            (1200, _on(67)), (1320, _off(67))))  # fmt: skip
    got = [(n.tick, n.pitch, n.length) for n in song.parts[0].notes]
    # the first C until it is struck again, the second until the pedal comes up; E is still held
    assert got == [(0, 60, 480), (240, 64, 960), (480, 60, 480), (1200, 67, 120)]


def test_drums_between_the_steps_keep_their_timing() -> None:
    kick = [(t, 36) for t in (0, 480, 960, 1440)]
    hats = [(t, 42) for t in range(0, 480, 60)] + [(480 + t * 160, 42) for t in range(3)]
    events = [e for t, k in kick + hats for e in ((t, _on(k)), (t + 30, _off(k)))]
    rack = [{"index": 0, "name": "Kick"}, {"index": 1, "name": "Hat"}]
    song, _ = midi.add_to(model.Project(), _file(*events, channel=9), rack)
    pat = song.patterns[0]
    assert [i for i, v in enumerate(pat.rows["0"]) if v] == [0, 4, 8, 12]
    assert "1" not in pat.rows
    at = [n[0] for n in pat.roll["1"]]
    assert at == [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5.333, 6.667]
    assert {n[2] for n in pat.roll["1"]} == {model.ROOT}


def test_bends_are_mentioned() -> None:
    bend = bytes((0xE0, 0, 96))
    song = midi.parse(_file((0, _on(60)), (60, bend), (240, _off(60))))
    assert any("bends" in r for r in song.remarks)
    assert midi.parse(_file((0, _on(60)), (240, _off(60)))).remarks == []
