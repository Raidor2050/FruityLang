"""RtMidiTransport against a stand-in rtmidi module (no real ports needed)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from fruitylang.bridge.client import BridgeClient
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.bridge.rtmidi_transport import (
    PortsMissing,
    RtMidiTransport,
    find_port,
    list_ports,
)


class _Port:
    def __init__(self, bus: _Bus, kind: str) -> None:
        self.bus, self.kind = bus, kind
        self.opened: str | None = None
        self.callback: Callable[..., None] | None = None
        self.sent: list[list[int]] = []
        self.ignored: dict[str, bool] = {}
        self.deleted = False

    def get_ports(self) -> list[str]:
        return list(self.bus.ports)

    def open_port(self, i: int) -> None:
        self.opened = self.bus.ports[i]
        self.bus.open.append(self)

    def open_virtual_port(self, name: str) -> None:
        self.opened = f"virtual:{name}"
        self.bus.open.append(self)

    def close_port(self) -> None:
        if self in self.bus.open:
            self.bus.open.remove(self)
        self.opened = None

    def delete(self) -> None:
        self.deleted = True

    def ignore_types(self, **kw: bool) -> None:
        self.ignored = kw

    def set_callback(self, cb: Callable[..., None]) -> None:
        self.callback = cb

    def send_message(self, msg: list[int]) -> None:
        self.sent.append(msg)
        self.bus.on_send(self, msg)


class _Bus:
    """A fake rtmidi module. Optionally wires output -> a FakeFL -> input."""

    __version__ = "fake"

    def __init__(self, ports: list[str], fl: FakeFL | None = None) -> None:
        self.ports = ports
        self.open: list[_Port] = []
        self.fl = fl
        if fl:
            fl.connect_output(self._from_fl)
            fl.start()

    def MidiIn(self) -> _Port:
        return _Port(self, "in")

    def MidiOut(self) -> _Port:
        return _Port(self, "out")

    def on_send(self, _port: _Port, msg: list[int]) -> None:
        if self.fl:
            self.fl.receive(bytes(msg))

    def _from_fl(self, frame: bytes) -> None:
        for p in self.open:
            if p.kind == "in" and p.callback:
                p.callback((list(frame), 0.0), None)


WIN_PORTS = ["Microsoft GS Wavetable Synth 0", "FruityLang Out 1", "FruityLang In 2"]


def test_find_port_prefers_exact_then_prefix() -> None:
    assert find_port(["FruityLang Out 2", "FruityLang Out"], "FruityLang Out") == 1
    assert find_port(["x", "FruityLang In 3"], "FruityLang In") == 1
    assert find_port(["x"], "FruityLang In") is None


def test_full_roundtrip_over_fake_ports() -> None:
    fl = FakeFL()
    bus = _Bus(WIN_PORTS, fl)
    client = BridgeClient(RtMidiTransport(rtmidi=bus, allow_virtual=False), timeout=0.5)
    try:
        link = client.connect()
        assert link.api == 33
        client.call("transport.set_tempo", {"bpm": 150})
        assert fl.project.tempo == 150
        opened = sorted(p.opened or "" for p in bus.open)
        assert opened == ["FruityLang In 2", "FruityLang Out 1"]
        midi_in = next(p for p in bus.open if p.kind == "in")
        assert midi_in.ignored["sysex"] is False
    finally:
        client.close()
        fl.stop()
    assert bus.open == []


def test_missing_ports_on_windows_explains_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "win32")
    bus = _Bus(["Microsoft GS Wavetable Synth 0"])
    with pytest.raises(PortsMissing) as e:
        RtMidiTransport(rtmidi=bus, allow_virtual=False).open(lambda _f: None)
    assert e.value.missing == ["FruityLang Out", "FruityLang In"]
    assert "loopMIDI" in str(e.value)


def test_missing_ports_elsewhere_become_virtual() -> None:
    bus = _Bus([])
    t = RtMidiTransport(rtmidi=bus, allow_virtual=True)
    t.open(lambda _f: None)
    assert sorted(p.opened or "" for p in bus.open) == [
        "virtual:FruityLang In",
        "virtual:FruityLang Out",
    ]
    t.close()


def test_callback_filters_non_sysex_and_reopen_keeps_listener() -> None:
    got: list[bytes] = []
    bus = _Bus(WIN_PORTS)
    t = RtMidiTransport(rtmidi=bus, allow_virtual=False)
    t.open(got.append)
    midi_in = next(p for p in bus.open if p.kind == "in")
    assert midi_in.callback is not None
    midi_in.callback(([0x90, 60, 100], 0.0), None)  # note-on: ignored
    midi_in.callback(([0xF0, 0x7D, 0xF7], 0.0), None)
    assert got == [bytes([0xF0, 0x7D, 0xF7])]
    t.reopen()
    midi_in = next(p for p in bus.open if p.kind == "in")
    assert midi_in.callback is not None
    midi_in.callback(([0xF0, 0x01, 0xF7], 0.0), None)
    assert got[-1] == bytes([0xF0, 0x01, 0xF7])
    t.close()


def test_send_before_open_raises() -> None:
    with pytest.raises(PortsMissing):
        RtMidiTransport(rtmidi=_Bus([])).send(b"\xf0\xf7")


def test_list_ports() -> None:
    ins, outs = list_ports(_Bus(WIN_PORTS))
    assert ins == outs == WIN_PORTS


def test_real_rtmidi_imports() -> None:
    from fruitylang.bridge.rtmidi_transport import load_rtmidi

    rt: Any = load_rtmidi()
    assert hasattr(rt, "MidiIn") and hasattr(rt, "MidiOut")


def test_frames_are_paced() -> None:
    """FL froze on back-to-back multi-frame requests; frames must be >= frame_gap apart."""
    import itertools
    import time

    from fruitylang.bridge.rtmidi_transport import RtMidiTransport

    sent: list[float] = []

    class Out:
        def send_message(self, _msg: list[int]) -> None:
            sent.append(time.perf_counter())

    t = RtMidiTransport(frame_gap=0.01)
    t._out = Out()  # pyright: ignore[reportPrivateUsage]
    for _ in range(4):
        t.send(b"\xf0\x7d\xf7")
    gaps = [b - a for a, b in itertools.pairwise(sent)]
    assert all(g >= 0.009 for g in gaps), gaps
