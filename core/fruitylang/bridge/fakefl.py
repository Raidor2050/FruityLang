"""FakeFL: an in-memory FL Studio that runs the *real* device script.

FakeFL builds stand-in versions of FL's API modules (``transport``,
``mixer``, ``general``...) backed by a small project model, then loads
``device_FruityLang.py`` and its ``fruity_wire.py`` against them. Frames go
in through ``OnSysEx`` and come out through ``device.midiOutSysex``, exactly
as in FL, so every integration test exercises the shipped script.

Only functions that exist in fl-studio-api-stubs are provided. Anything FL
can't do (e.g. set the tempo directly) is missing here too, so the script
must use the same fallbacks it uses in real FL.

FL calls script callbacks from its single UI thread. FakeFL does the same
with one worker thread: incoming frames, ``OnIdle`` (every ~10 ms) and
``OnRefresh`` after state changes all run on it.
"""

from __future__ import annotations

import importlib.util
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

from fruitylang.fl_files import DEVICE_SCRIPT, WIRE_MODULE, hardware_dir

# Constants the device script reads from FL's `midi` module. Values match
# fl-studio-api-stubs (checked by tests/test_fakefl.py).
MIDI_CONSTANTS: dict[str, int] = {
    "SONGLENGTH_MS": 0,
    "SONGLENGTH_S": 1,
    "SONGLENGTH_ABSTICKS": 2,
    "SONGLENGTH_BARS": 3,
    "REC_Tempo": 1073741829,
    "REC_UpdateControl": 16,
    "REC_Control": 973,
    "HW_Dirty_LEDs": 256,
    "UF_None": 0,
}

IDLE_INTERVAL = 0.01


@dataclass
class Project:
    """The bits of an FL project FakeFL models."""

    tempo: float = 140.0
    playing: bool = False
    recording: bool = False
    ticks: int = 0
    loop_mode: int = 0  # 0 pattern, 1 song (FL's default for a new project is pattern)
    ppq: int = 96
    pattern: int = 1
    pattern_count: int = 1
    selected_channel: int = 0
    channel_names: list[str] = field(default_factory=lambda: ["Kick", "Clap", "Hat", "Snare"])
    mixer_tracks: int = 127  # 0 = master, 1-125 inserts, 126 current
    hint: str = ""


class FakeEvent:
    """Stand-in for FL's FlMidiMsg, sysex flavour."""

    def __init__(self, sysex: bytes) -> None:
        self.sysex = sysex
        self.handled = False


class FakeFL:
    def __init__(
        self,
        *,
        api_version: int = 33,
        fl_version: str = "Producer Edition v21.2.3 [build 4004]",
        has_json: bool = True,
        missing_wire: bool = False,
        project: Project | None = None,
        script_dir: Path | None = None,
    ) -> None:
        self.api_version = api_version
        self.fl_version = fl_version
        self.has_json = has_json
        self.missing_wire = missing_wire
        self.project = project or Project()
        self.script_dir = script_dir or hardware_dir()
        self.sent: list[bytes] = []  # every frame the script sent, for assertions
        self.rec_events: list[tuple[int, int, int]] = []
        self._on_output: Callable[[bytes], None] | None = None
        self._inbox: queue.Queue[bytes | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._running = False
        self._frozen = threading.Event()
        self._dirty = False
        self._lock = threading.RLock()  # serialises script callbacks
        self.script: Any = None
        self.unhandled: list[bytes] = []
        self.received = 0  # frames that reached FL's input port
        self.undo_points: list[str] = []

    # ── lifecycle ────────────────────────────────────────────────────────

    def connect_output(self, callback: Callable[[bytes], None] | None) -> None:
        self._on_output = callback

    def start(self) -> FakeFL:
        if self._running:
            return self
        self.script = self._load_script()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="FakeFL-UI", daemon=True)
        self._thread.start()
        self._call("OnInit")
        return self

    def stop(self) -> None:
        if not self._running:
            return
        self._call("OnDeInit")
        self._running = False
        self._inbox.put(None)
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None

    def reload_script(self) -> None:
        """What FL does on 'Reload script' or a restart: DeInit, fresh load, Init."""
        with self._lock:
            self._call("OnDeInit")
            self.script = self._load_script()
            self._call("OnInit")

    def freeze(self) -> None:
        """Stop answering (FL busy, crashed or port unlinked)."""
        self._frozen.set()

    def thaw(self) -> None:
        self._frozen.clear()

    # ── MIDI in/out ──────────────────────────────────────────────────────

    def receive(self, sysex: bytes) -> None:
        """A frame arriving on FL's input port."""
        self.received += 1
        self._inbox.put(bytes(sysex))

    def _midi_out_sysex(self, message: bytes | str) -> None:
        data = message.encode("latin-1") if isinstance(message, str) else bytes(message)
        if data[:1] != b"\xf0" or data[-1:] != b"\xf7":
            return  # FL silently ignores malformed sysex
        self.sent.append(data)
        if self._on_output and not self._frozen.is_set():
            self._on_output(data)

    # ── worker ───────────────────────────────────────────────────────────

    def _loop(self) -> None:
        while self._running:
            try:
                item = self._inbox.get(timeout=IDLE_INTERVAL)
            except queue.Empty:
                item = b""
            if item is None:
                break
            if self._frozen.is_set():
                continue  # frames are lost, like a dead port
            if item:
                event = FakeEvent(item)
                self._call("OnSysEx", event)
                if not event.handled:
                    self.unhandled.append(item)
            self._tick()

    def _tick(self) -> None:
        with self._lock:
            if self._dirty:
                self._dirty = False
                self._call("OnRefresh", MIDI_CONSTANTS["HW_Dirty_LEDs"])
            self._call("OnIdle")

    def _call(self, name: str, *args: object) -> None:
        with self._lock:
            fn = getattr(self.script, name, None)
            if fn is not None:
                fn(*args)

    def _changed(self) -> None:
        self._dirty = True

    # ── loading the real script against fake modules ─────────────────────

    def _load_script(self) -> ModuleType:
        fakes = self._build_modules()
        names = [*fakes, "fruity_wire", "json"]
        saved = {n: sys.modules.get(n) for n in names}
        try:
            sys.modules.update(fakes)
            if not self.has_json:
                sys.modules["json"] = None  # type: ignore[assignment]  # makes `import json` fail
            if self.missing_wire:
                sys.modules["fruity_wire"] = None  # type: ignore[assignment]
            else:
                sys.modules["fruity_wire"] = _load_file(
                    f"fruity_wire_{id(self)}", self.script_dir / WIRE_MODULE
                )
            return _load_file(f"device_FruityLang_{id(self)}", self.script_dir / DEVICE_SCRIPT)
        finally:
            for n, mod in saved.items():
                if mod is None:
                    sys.modules.pop(n, None)
                else:
                    sys.modules[n] = mod

    def _build_modules(self) -> dict[str, ModuleType]:
        p = self.project
        changed = self._changed

        def module(name: str, **funcs: object) -> ModuleType:
            m = ModuleType(name)
            m.__dict__.update(funcs)
            return m

        # transport
        def start() -> None:
            p.playing = not p.playing
            changed()

        def stop() -> None:
            p.playing = False
            p.ticks = 0 if p.loop_mode == 0 else p.ticks
            changed()

        def record() -> None:
            p.recording = not p.recording
            changed()

        def get_song_pos(mode: int = -1) -> float | int:
            if mode == MIDI_CONSTANTS["SONGLENGTH_ABSTICKS"]:
                return p.ticks
            if mode == -1:
                return 0.0  # fractional song position isn't modelled
            raise ValueError("FakeFL models only absolute ticks")

        def set_song_pos(position: float | int, mode: int = -1) -> None:
            if mode != MIDI_CONSTANTS["SONGLENGTH_ABSTICKS"]:
                raise ValueError("FakeFL models only absolute ticks")
            p.ticks = int(position)
            changed()

        def set_loop_mode() -> None:
            p.loop_mode = 1 - p.loop_mode
            changed()

        transport = module(
            "transport",
            start=start,
            stop=stop,
            isPlaying=lambda: int(p.playing),
            record=record,
            isRecording=lambda: int(p.recording),
            getSongPos=get_song_pos,
            setSongPos=set_song_pos,
            getLoopMode=lambda: p.loop_mode,
            setLoopMode=set_loop_mode,
        )

        # general
        def process_rec_event(event_id: int, value: int, flags: int) -> int:
            self.rec_events.append((event_id, value, flags))
            if event_id == MIDI_CONSTANTS["REC_Tempo"]:
                if flags & MIDI_CONSTANTS["REC_UpdateControl"]:
                    p.tempo = value / 1000.0
                    changed()
                return int(p.tempo * 1000)
            return 0

        def save_undo(undoName: str, flags: int, update: int = 1) -> None:
            self.undo_points.append(undoName)

        general = module(
            "general",
            getVersion=lambda: self.api_version,
            getRecPPQ=lambda: p.ppq,
            processRECEvent=process_rec_event,
            saveUndo=save_undo,
        )

        mixer = module(
            "mixer",
            getCurrentTempo=lambda asInt=False: int(p.tempo) if asInt else p.tempo * 1000,
            trackCount=lambda: p.mixer_tracks,
        )

        def set_hint(msg: str) -> None:
            p.hint = msg

        def ui_get_version(mode: int = 4) -> str | int:
            return self.fl_version if mode == 4 else 21

        ui = module("ui", setHintMsg=set_hint, getHintMsg=lambda: p.hint, getVersion=ui_get_version)
        channels = module(
            "channels",
            selectedChannel=lambda canBeNone=False, offset=0, indexGlobal=False: p.selected_channel,
            channelCount=lambda globalCount=False: len(p.channel_names),
        )
        patterns = module(
            "patterns",
            patternNumber=lambda: p.pattern,
            patternCount=lambda: p.pattern_count,
        )
        device = module("device", midiOutSysex=self._midi_out_sysex, isAssigned=lambda: 1)
        midi = module("midi", **MIDI_CONSTANTS)
        return {
            "transport": transport,
            "general": general,
            "mixer": mixer,
            "ui": ui,
            "channels": channels,
            "patterns": patterns,
            "device": device,
            "midi": midi,
        }


def _load_file(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"can't load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wait_until(predicate: Callable[[], bool], timeout: float = 1.0) -> bool:
    """Small polling helper for tests (FakeFL is asynchronous, like FL)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()
