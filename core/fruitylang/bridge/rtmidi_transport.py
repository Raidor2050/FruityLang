"""Virtual-MIDI transport: WinMM on Windows, python-rtmidi elsewhere.

The daemon writes to **FruityLang Out** (FL's input) and reads from
**FruityLang In** (FL's output).

* Windows: the ports come from loopMIDI (or Windows MIDI Services loopback).
  WinMM can't create virtual ports, so if they're missing we say how to fix it.
* macOS / Linux: rtmidi creates virtual ports with those names if they don't exist.

python-rtmidi ships no type information, so it's handled as ``Any`` here.
"""

from __future__ import annotations

import contextlib
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from fruitylang.bridge import wire

OUT_PORT = "FruityLang Out"  # daemon -> FL
IN_PORT = "FruityLang In"  # FL -> daemon


class PortsMissing(RuntimeError):
    def __init__(self, missing: list[str]) -> None:
        names = " and ".join(f"'{m}'" for m in missing)
        if sys.platform == "win32":
            hint = f"Create {names} in loopMIDI (tobias-erichsen.de/software/loopmidi.html)."
        else:
            hint = f"Couldn't create {names}. Is another app holding them?"
        super().__init__(f"MIDI port {names} not found. {hint}")
        self.missing = missing


def load_rtmidi() -> Any:
    """What opens MIDI ports: Windows' own on Windows (see winmm.py for why), else python-rtmidi."""
    if sys.platform == "win32":
        from fruitylang.bridge import winmm

        return winmm
    import rtmidi  # pyright: ignore

    return rtmidi


def find_port(ports: list[str], name: str) -> int | None:
    """Index of the port whose name matches ``name``.

    Windows appends an index to port names ("FruityLang Out 1"), so an exact
    match wins, then a prefix match.
    """
    for i, p in enumerate(ports):
        if p == name:
            return i
    for i, p in enumerate(ports):
        if p.startswith(name):
            return i
    return None


def list_ports(rtmidi: Any | None = None) -> tuple[list[str], list[str]]:
    """(input port names, output port names) as rtmidi sees them."""
    rt = rtmidi or load_rtmidi()
    midi_in, midi_out = rt.MidiIn(), rt.MidiOut()
    try:
        return list(midi_in.get_ports()), list(midi_out.get_ports())
    finally:
        midi_in.delete()
        midi_out.delete()


def dead_ports(wait: float = 0.6) -> list[str]:
    """Our loopMIDI ports that exist but pass nothing on.

    loopMIDI can cut a port off (it shows no sign of it), and everything then looks connected
    while FL hears nothing. Each port should hand back what's written to it, so write a short
    message nobody acts on and see if it returns. (Never a SysEx: see wire.Box.)
    """
    rt = load_rtmidi()
    dead: list[str] = []
    for name in (OUT_PORT, IN_PORT):
        midi_in, midi_out = rt.MidiIn(), rt.MidiOut()
        heard = threading.Event()

        def back(_event: Any, _data: Any, heard: threading.Event = heard) -> None:
            heard.set()

        try:
            source = find_port(midi_in.get_ports(), name)
            sink = find_port(midi_out.get_ports(), name)
            if source is None or sink is None:
                continue  # missing, not dead
            midi_in.ignore_types(False, False, False)
            midi_in.set_callback(back)
            midi_in.open_port(source)
            midi_out.open_port(sink)
            midi_out.send_message([0xAF, 0x7F, 0x00])
            if not heard.wait(wait):
                dead.append(name)
        except OSError:
            continue  # someone has it to themselves, as FL does with its output: not dead
        finally:
            midi_in.close_port()
            midi_out.close_port()
            midi_in.delete()
            midi_out.delete()
    return dead


FRAME_GAP = 0.02
"""Minimum seconds between SysEx frames sent to FL.

Only for scripts from before 0.8.0 and systems without shared memory. A SysEx that arrives
before FL has given back the last one's buffer freezes FL for good (see wire.Box). A gap makes
that rare but can't rule it out, which is why nothing else goes this way any more.
"""


class RtMidiTransport:
    def __init__(
        self,
        *,
        out_name: str = OUT_PORT,
        in_name: str = IN_PORT,
        rtmidi: Any | None = None,
        allow_virtual: bool | None = None,
        frame_gap: float = FRAME_GAP,
    ) -> None:
        self.frame_gap = frame_gap
        self._last_send = 0.0
        self._send_lock = threading.Lock()
        self.out_name = out_name
        self.in_name = in_name
        self._rt = rtmidi
        self.allow_virtual = sys.platform != "win32" if allow_virtual is None else allow_virtual
        self._in: Any = None
        self._out: Any = None
        self._on_frame: Callable[[bytes], None] | None = None
        self.box: wire.Box | None = None
        with contextlib.suppress(Exception):  # not Windows: SysEx does it all
            self.box = wire.Box()

    def open(self, on_frame: Callable[[bytes], None]) -> None:
        self._on_frame = on_frame
        rt = self._rt or load_rtmidi()
        midi_out, midi_in = rt.MidiOut(), rt.MidiIn()
        out_idx = find_port(list(midi_out.get_ports()), self.out_name)
        in_idx = find_port(list(midi_in.get_ports()), self.in_name)
        missing = [n for n, i in ((self.out_name, out_idx), (self.in_name, in_idx)) if i is None]
        if missing and not self.allow_virtual:
            midi_out.delete()
            midi_in.delete()
            raise PortsMissing(missing)
        if out_idx is None:
            midi_out.open_virtual_port(self.out_name)
        else:
            midi_out.open_port(out_idx)
        if in_idx is None:
            midi_in.open_virtual_port(self.in_name)
        else:
            midi_in.open_port(in_idx)
        midi_in.ignore_types(sysex=False, timing=True, active_sense=True)
        midi_in.set_callback(self._callback)
        self._out, self._in = midi_out, midi_in

    def _callback(self, event: tuple[list[int], float], _data: object = None) -> None:
        message, _delta = event
        if self._on_frame and message and message[0] == 0xF0:
            self._on_frame(bytes(message))

    def send(self, frame: bytes) -> None:
        if self._out is None:
            raise PortsMissing([self.out_name])
        with self._send_lock:  # heartbeat and requests share the port: pace them together
            wait = (
                self._last_send + self.frame_gap - time.perf_counter()
            )  # monotonic is ~16 ms on Windows
            if wait > 0:
                time.sleep(wait)
            self._out.send_message(list(frame))
            self._last_send = time.perf_counter()

    def signal(self, slot: int, low: int) -> None:
        if self._out is None:
            raise PortsMissing([self.out_name])
        with self._send_lock:
            self._out.send_message([wire.TO_FL, slot, low])

    def close(self) -> None:
        for port in (self._in, self._out):
            if port is not None:
                port.close_port()
                port.delete()
        self._in = self._out = None

    def reopen(self) -> None:
        on_frame = self._on_frame
        self.close()
        if on_frame is not None:
            self.open(on_frame)
