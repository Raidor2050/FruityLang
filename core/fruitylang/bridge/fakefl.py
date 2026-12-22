# The fake modules are dicts of small lambdas named and shaped like FL's own
# (untyped) API, so strict "unknown type" checks don't fit them.
# pyright: reportUnknownLambdaType=false, reportUnknownArgumentType=false
"""FakeFL: an in-memory FL Studio that runs the *real* device script.

FakeFL builds stand-in versions of FL's API modules (``transport``,
``mixer``, ``general``...) backed by a small project model, then loads
``device_FruityLang.py`` and its ``fruity_wire.py`` against them. Frames go
in through ``OnSysEx`` and come out through ``device.midiOutSysex``, exactly
as in FL, so every integration test exercises the shipped script.

Only functions that exist in fl-studio-api-stubs are provided (a test checks
this). Anything FL can't do (set the tempo directly, create channels, place
playlist clips, delete markers) is missing here too, so the script has to use
the same fallbacks it uses in real FL.

FL's own undo is modelled with a configurable ``undo_coverage``, because how
much of a script's edits FL 21 really reverts is unverified. Tests run undo
under every setting.

FL calls script callbacks from its single UI thread. FakeFL does the same
with one worker thread: incoming frames, ``OnIdle`` (every ~10 ms) and
``OnRefresh`` after state changes all run on it.
"""

from __future__ import annotations

import copy
import importlib.util
import math
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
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
    "REC_UpdateValue": 1,
    "REC_GetValue": 2,
    "REC_SetChanged": 128,
    "REC_Plug_Mute": 0x20001F00,
    "REC_Plug_MixLevel": 0x20001F01,
    "REC_Control": 973,
    "HW_Dirty_Mixer_Controls": 4,
    "HW_Dirty_LEDs": 256,
    "HW_Dirty_Names": 16384,
    "UF_None": 0,
    "FFNEP_FindFirst": 0,
    "FFNEP_DontPromptName": 2,
    "FPT_Metronome": 110,
}

CHANGED = ("HW_Dirty_LEDs", "HW_Dirty_Mixer_Controls", "HW_Dirty_Names")
IDLE_INTERVAL = 0.01
STEP_DEFAULTS = {0: 60, 1: 100}  # per-step pitch (C5) and velocity, FakeFL's defaults
DEFAULT_GREY = 0x565148
MIXER_TRACKS = 127  # 0 master, 1-125 inserts, 126 "current"
PLAYLIST_TRACKS = 500
FADER_DB_SCALE = 57.8  # FakeFL's fader curve: 0.8 = 0 dB, 1.0 = +5.6 dB (FL's own is undocumented)


def fader_db(value: float) -> float:
    """FakeFL's volume curve. Monotonic, like FL's; the script finds dB by bisection."""
    if value <= 0:
        return -math.inf
    return FADER_DB_SCALE * math.log10(value / 0.8)


@dataclass
class Channel:
    name: str
    color: int = DEFAULT_GREY
    mixer: int = 0
    volume: float = 0.78125
    pan: float = 0.0
    muted: bool = False
    solo: bool = False
    grid: dict[int, list[bool]] = field(default_factory=dict[int, list[bool]])
    step_params: dict[tuple[int, int, int], int] = field(
        default_factory=dict[tuple[int, int, int], int]
    )
    notes: list[tuple[int, int]] = field(default_factory=list[tuple[int, int]])


@dataclass
class MixerTrack:
    name: str
    color: int = DEFAULT_GREY
    volume: float = 0.8
    pan: float = 0.0
    sep: float = 0.0
    muted: bool = False
    solo: bool = False
    armed: bool = False
    routes: set[int] = field(default_factory=set[int])
    plugins: dict[int, list[list[Any]]] = field(default_factory=dict[int, list[list[Any]]])


@dataclass
class Pattern:
    name: str
    color: int = DEFAULT_GREY
    length: int = 16


@dataclass
class PlaylistTrack:
    name: str
    color: int = DEFAULT_GREY
    muted: bool = False
    solo: bool = False


def _default_mixer() -> list[MixerTrack]:
    tracks = [MixerTrack("Master")]
    tracks += [MixerTrack(f"Insert {i}", routes={0}) for i in range(1, MIXER_TRACKS - 1)]
    tracks.append(MixerTrack("Current"))
    return tracks


@dataclass
class Project:
    """The bits of an FL project FakeFL models."""

    tempo: float = 140.0
    playing: bool = False
    recording: bool = False
    ticks: int = 0
    metronome: bool = False
    loop_mode: int = 0  # 0 pattern, 1 song (FL's default for a new project is pattern)
    ppq: int = 96
    pattern: int = 1
    selected_channel: int = 0
    channel_names: list[str] = field(default_factory=lambda: ["Kick", "Clap", "Hat", "Snare"])
    hint: str = ""
    channels: list[Channel] = field(default_factory=list[Channel])
    mixer: list[MixerTrack] = field(default_factory=_default_mixer)
    patterns: list[Pattern] = field(default_factory=lambda: [Pattern("Pattern 1")])
    playlist: list[PlaylistTrack] = field(
        default_factory=lambda: [PlaylistTrack(f"Track {i}") for i in range(1, PLAYLIST_TRACKS + 1)]
    )
    markers: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])
    window: int | None = None
    selected_playlist: int | None = None
    shown: list[tuple[str, int, int]] = field(default_factory=list[tuple[str, int, int]])
    presets: dict[tuple[int, int], int] = field(default_factory=dict[tuple[int, int], int])
    selection: list[int] = field(default_factory=lambda: [-1, -1])  # playlist loop range, ticks
    live: int = -1

    def __post_init__(self) -> None:
        if not self.channels:
            self.channels = [Channel(n) for n in self.channel_names]

    @property
    def pattern_count(self) -> int:
        return len(self.patterns)

    @property
    def mixer_tracks(self) -> int:
        return len(self.mixer)


DEMO_CHANNELS = (
    "Kick", "Clap", "Hat", "Snare", "Open Hat", "Perc",
    "Sampler", "Sampler #2", "Sampler #3", "Sampler #4",
)  # fmt: skip


def demo_project() -> Project:
    """A project with enough channels for examples/trap-starter.fruity (10 in the rack)."""
    return Project(channel_names=list(DEMO_CHANNELS))


class UndoCoverage(StrEnum):
    """How much of a script's edits FakeFL's undo reverts (FL 21's real behaviour is unverified)."""

    ALL = "all"  # everything we model
    NAMES = "names"  # names and colours only
    NONE = "none"  # undo history moves, but nothing reverts


UNDOABLE = ("tempo", "channels", "mixer", "patterns", "playlist", "markers")


class FakeShort:
    """A short MIDI message, as OnMidiIn gets it."""

    def __init__(self, status: int, data1: int, data2: int) -> None:
        self.status, self.data1, self.data2 = status, data1, data2
        self.handled = False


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
        undo_coverage: UndoCoverage = UndoCoverage.ALL,
        title: str = "Untitled - FL Studio 21",
        loopback: bool = False,
    ) -> None:
        self.loopback = loopback  # FL's output also routed into its own input (a misroute)
        self.api_version = api_version
        self.fl_version = fl_version
        self.has_json = has_json
        self.missing_wire = missing_wire
        self.project = project or Project()
        self.script_dir = script_dir or hardware_dir()
        self.undo_coverage = undo_coverage
        self.title = title
        self.sent: list[bytes] = []  # every frame the script sent, for assertions
        self.rec_events: list[tuple[int, int, int]] = []
        self.rec_values: dict[int, int] = {}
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
        self.undo_history: list[tuple[str, dict[str, Any]]] = []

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

    def user_edit(self, what: str = "User edit") -> None:
        """Simulate the user doing something undoable in FL by hand."""
        with self._lock:
            self.undo_history.append((what, self._undo_snapshot()))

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
        if self.loopback and self._running:
            self._inbox.put(data)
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
            if len(item) == 3:
                self._call("OnMidiIn", FakeShort(*item))
            elif item:
                event = FakeEvent(item)
                self._call("OnSysEx", event)
                if not event.handled:
                    self.unhandled.append(item)
            self._tick()

    def _tick(self) -> None:
        with self._lock:
            if self._dirty:
                self._dirty = False
                self._call("OnRefresh", sum(MIDI_CONSTANTS[f] for f in CHANGED))
            self._call("OnIdle")

    def _call(self, name: str, *args: object) -> None:
        with self._lock:
            fn = getattr(self.script, name, None)
            if fn is not None:
                fn(*args)

    def _changed(self) -> None:
        self._dirty = True

    # ── undo model ───────────────────────────────────────────────────────

    def _undo_snapshot(self) -> dict[str, Any]:
        return {k: copy.deepcopy(getattr(self.project, k)) for k in UNDOABLE}

    def _undo_up(self) -> int:
        if not self.undo_history:
            return 0
        _name, snap = self.undo_history.pop()
        p = self.project
        if self.undo_coverage is UndoCoverage.ALL:
            for k, v in snap.items():
                setattr(p, k, v)
        elif self.undo_coverage is UndoCoverage.NAMES:
            for kind in ("channels", "mixer", "patterns", "playlist"):
                for now, old in zip(getattr(p, kind), snap[kind], strict=False):
                    now.name, now.color = old.name, old.color
        self._changed()
        return 1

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
        mods = {
            "transport": self._transport(),
            "general": self._general(),
            "mixer": self._mixer(),
            "channels": self._channels(),
            "patterns": self._patterns(),
            "playlist": self._playlist(),
            "arrangement": self._arrangement(),
            "plugins": self._plugins(),
            "ui": self._ui(),
            "device": _module("device", midiOutSysex=self._midi_out_sysex, isAssigned=lambda: 1),
            "midi": _module("midi", **MIDI_CONSTANTS),
        }
        return mods

    # Every fake below is a plain function named like FL's, so a test can check each
    # one against the stubs. Indexes are checked like FL's would be (IndexError).

    def _transport(self) -> ModuleType:
        p, changed = self.project, self._changed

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

        def getSongPos(mode: int = -1) -> float | int:
            if mode == MIDI_CONSTANTS["SONGLENGTH_ABSTICKS"]:
                return p.ticks
            if mode == -1:
                return 0.0  # fractional song position isn't modelled
            raise ValueError("FakeFL models only absolute ticks")

        def setSongPos(position: float | int, mode: int = -1) -> None:
            if mode != MIDI_CONSTANTS["SONGLENGTH_ABSTICKS"]:
                raise ValueError("FakeFL models only absolute ticks")
            p.ticks = int(position)
            changed()

        def setLoopMode() -> None:
            p.loop_mode = 1 - p.loop_mode
            changed()

        def globalTransport(command: int, value: int, *_: int) -> None:
            if command == MIDI_CONSTANTS["FPT_Metronome"] and value:
                p.metronome = not p.metronome
                changed()

        return _module(
            "transport",
            globalTransport=globalTransport,
            start=start,
            stop=stop,
            isPlaying=lambda: int(p.playing),
            record=record,
            isRecording=lambda: int(p.recording),
            getSongPos=getSongPos,
            setSongPos=setSongPos,
            getLoopMode=lambda: p.loop_mode,
            setLoopMode=setLoopMode,
        )

    def _general(self) -> ModuleType:
        p, changed = self.project, self._changed

        def processRECEvent(eventId: int, value: int, flags: int) -> int:
            self.rec_events.append((eventId, value, flags))
            if eventId == MIDI_CONSTANTS["REC_Tempo"]:
                if flags & MIDI_CONSTANTS["REC_UpdateControl"]:
                    p.tempo = value / 1000.0
                    changed()
                return int(p.tempo * 1000)
            if flags & MIDI_CONSTANTS["REC_UpdateValue"]:
                self.rec_values[eventId] = value
            return self.rec_values.get(eventId, 0)

        def saveUndo(undoName: str, flags: int, update: bool = True) -> None:
            self.undo_points.append(undoName)
            self.undo_history.append((undoName, self._undo_snapshot()))

        return _module(
            "general",
            getVersion=lambda: self.api_version,
            getRecPPQ=lambda: p.ppq,
            getUseMetronome=lambda: p.metronome,
            getChangedFlag=lambda: 0,
            processRECEvent=processRECEvent,
            saveUndo=saveUndo,
            undoUp=self._undo_up,
            getUndoHistoryCount=lambda: len(self.undo_history),
            getUndoHistoryLast=lambda: 0,
            safeToEdit=lambda: True,
        )

    def _mixer(self) -> ModuleType:
        p, changed = self.project, self._changed

        def t(index: int) -> MixerTrack:
            if not 0 <= index < len(p.mixer):
                raise IndexError("mixer track out of range")
            return p.mixer[index]

        def setter(attr: str, convert: Callable[[Any], Any] = lambda v: v) -> Callable[..., None]:
            def set_(index: int, value: Any, pickupMode: int = 0) -> None:
                setattr(t(index), attr, convert(value))
                changed()

            return set_

        def getTrackVolume(index: int, mode: int = 0) -> float:
            v = t(index).volume
            return fader_db(v) if mode else v

        def muteTrack(index: int, value: int = -1) -> None:
            track = t(index)
            track.muted = (not track.muted) if value == -1 else bool(value)
            changed()

        def soloTrack(index: int, value: int = -1, mode: int = -1) -> None:
            track = t(index)
            track.solo = (not track.solo) if value == -1 else bool(value)
            changed()

        def armTrack(index: int) -> None:
            t(index).armed = not t(index).armed
            changed()

        def setRouteTo(index: int, destIndex: int, value: bool, updateUI: bool = False) -> None:
            t(destIndex)
            (t(index).routes.add if value else t(index).routes.discard)(destIndex)

        def getCurrentTempo(asInt: bool = False) -> int | float:
            return int(p.tempo) if asInt else p.tempo * 1000

        def focusEditor(index: int, slot: int) -> None:
            t(index)
            p.shown.append(("mixer", index, slot))

        return _module(
            "mixer",
            getCurrentTempo=getCurrentTempo,
            trackCount=lambda: len(p.mixer),
            getTrackName=lambda index: t(index).name,
            setTrackName=setter("name"),
            getTrackColor=lambda index: t(index).color,
            setTrackColor=setter("color", int),
            getTrackVolume=getTrackVolume,
            getTrackPeaks=lambda index, mode: t(index).volume if p.playing else 0.0,
            setTrackVolume=setter("volume", float),
            getTrackPan=lambda index: t(index).pan,
            setTrackPan=setter("pan", float),
            getTrackStereoSep=lambda index: t(index).sep,
            setTrackStereoSep=setter("sep", float),
            isTrackMuted=lambda index: t(index).muted,
            muteTrack=muteTrack,
            isTrackSolo=lambda index: t(index).solo,
            soloTrack=soloTrack,
            isTrackArmed=lambda index: t(index).armed,
            armTrack=armTrack,
            getRouteSendActive=lambda index, destIndex: destIndex in t(index).routes,
            setRouteTo=setRouteTo,
            afterRoutingChanged=changed,
            setTrackNumber=lambda index, flags=0: t(index),
            getTrackPluginId=lambda index, plugIndex=0: (index << 6 | plugIndex) << 16,
            focusEditor=focusEditor,
        )

    def _channels(self) -> ModuleType:
        p, changed = self.project, self._changed

        def c(index: int) -> Channel:
            if not 0 <= index < len(p.channels):
                raise IndexError("channel out of range")
            return p.channels[index]

        def set_attr(attr: str) -> Callable[..., None]:
            def set_(index: int, value: Any, *_: Any, **__: Any) -> None:
                setattr(c(index), attr, value)
                changed()

            return set_

        def toggle(attr: str) -> Callable[..., None]:
            def flip(index: int, *_: Any, **__: Any) -> None:
                setattr(c(index), attr, not getattr(c(index), attr))
                changed()

            return flip

        def grid(index: int) -> list[bool]:
            return c(index).grid.setdefault(p.pattern, [False] * 16)

        def getGridBit(index: int, position: int, useGlobalIndex: bool = False) -> bool:
            g = c(index).grid.get(p.pattern, [])  # reading never creates a grid
            return g[position] if position < len(g) else False

        def setGridBit(
            index: int, position: int, value: bool, useGlobalIndex: bool = False
        ) -> None:
            g = grid(index)
            g.extend([False] * (position + 1 - len(g)))
            g[position] = bool(value)
            if not any(g):
                c(index).grid.pop(p.pattern, None)  # an empty grid is no grid, as in FL
            changed()

        def setStepParameterByIndex(
            index: int, patNum: int, step: int, param: int, value: int, useGlobalIndex: bool = False
        ) -> None:
            params = c(index).step_params
            if value == STEP_DEFAULTS[param]:
                params.pop((patNum, step, param), None)  # back to default = unset, like FL
            else:
                params[(patNum, step, param)] = value

        def getCurrentStepParam(
            index: int, step: int, param: int, useGlobalIndex: bool = False
        ) -> int:
            return c(index).step_params.get((p.pattern, step, param), STEP_DEFAULTS[param])

        def selectOneChannel(index: int, useGlobalIndex: bool = False) -> None:
            c(index)
            p.selected_channel = index
            changed()

        def midiNoteOn(indexGlobal: int, note: int, velocity: int, channel: int = -1) -> None:
            c(indexGlobal).notes.append((note, velocity))

        def showCSForm(index: int, show: int = -1) -> None:
            c(index)
            p.shown.append(("channel", index, -1))

        return _module(
            "channels",
            channelCount=lambda globalCount=False: len(p.channels),
            selectedChannel=lambda canBeNone=False, offset=0, indexGlobal=False: p.selected_channel,
            getChannelName=lambda index, useGlobalIndex=False: c(index).name,
            setChannelName=set_attr("name"),
            getChannelColor=lambda index, useGlobalIndex=False: c(index).color,
            setChannelColor=set_attr("color"),
            getChannelVolume=lambda index, mode=False, useGlobalIndex=False: c(index).volume,
            setChannelVolume=set_attr("volume"),
            getChannelPan=lambda index, useGlobalIndex=False: c(index).pan,
            setChannelPan=set_attr("pan"),
            getTargetFxTrack=lambda index, useGlobalIndex=False: c(index).mixer,
            setTargetFxTrack=set_attr("mixer"),
            isChannelMuted=lambda index, useGlobalIndex=False: c(index).muted,
            muteChannel=toggle("muted"),
            isChannelSolo=lambda index, useGlobalIndex=False: c(index).solo,
            soloChannel=toggle("solo"),
            selectOneChannel=selectOneChannel,
            getGridBit=getGridBit,
            setGridBit=setGridBit,
            getCurrentStepParam=getCurrentStepParam,
            setStepParameterByIndex=setStepParameterByIndex,
            getChannelIndex=lambda index: index,  # no channel groups in FakeFL
            midiNoteOn=midiNoteOn,
            showCSForm=showCSForm,
        )

    def _patterns(self) -> ModuleType:
        p, changed = self.project, self._changed

        def pat(index: int) -> Pattern:
            if not 1 <= index <= len(p.patterns):
                raise IndexError("pattern out of range")
            return p.patterns[index - 1]

        def jumpToPattern(index: int) -> None:
            while len(p.patterns) < index:  # FL creates patterns when you jump past the end
                p.patterns.append(Pattern(f"Pattern {len(p.patterns) + 1}"))
            p.pattern = index
            changed()

        def setPatternName(index: int, name: str) -> None:
            pat(index).name = name
            changed()

        def setPatternColor(index: int, color: int) -> None:
            pat(index).color = color
            changed()

        def findFirstNextEmptyPat(flags: int, x: int = -1, y: int = -1) -> None:
            for n, _ in enumerate(p.patterns, 1):
                if not any(ch.grid.get(n) and any(ch.grid[n]) for ch in p.channels):
                    p.pattern = n
                    break
            else:
                p.patterns.append(Pattern(f"Pattern {len(p.patterns) + 1}"))
                p.pattern = len(p.patterns)
            changed()

        return _module(
            "patterns",
            patternNumber=lambda: p.pattern,
            patternCount=lambda: len(p.patterns),
            getPatternName=lambda index: pat(index).name,
            setPatternName=setPatternName,
            getPatternColor=lambda index: pat(index).color,
            setPatternColor=setPatternColor,
            getPatternLength=lambda index: pat(index).length,
            jumpToPattern=jumpToPattern,
            findFirstNextEmptyPat=findFirstNextEmptyPat,
        )

    def _playlist(self) -> ModuleType:
        p, changed = self.project, self._changed

        def tr(index: int) -> PlaylistTrack:
            if not 1 <= index <= len(p.playlist):
                raise IndexError("playlist track out of range")
            return p.playlist[index - 1]

        def set_attr(attr: str) -> Callable[[int, Any], None]:
            def set_(index: int, value: Any) -> None:
                setattr(tr(index), attr, value)
                changed()

            return set_

        def toggle(attr: str) -> Callable[..., None]:
            def flip(index: int, value: int = -1, *_: Any) -> None:
                track = tr(index)
                setattr(track, attr, (not getattr(track, attr)) if value == -1 else bool(value))
                changed()

            return flip

        def selectTrack(index: int) -> None:
            tr(index)
            p.selected_playlist = index

        return _module(
            "playlist",
            trackCount=lambda: len(p.playlist),
            getTrackName=lambda index: tr(index).name,
            setTrackName=set_attr("name"),
            getTrackColor=lambda index: tr(index).color,
            setTrackColor=set_attr("color"),
            isTrackMuted=lambda index: tr(index).muted,
            muteTrack=toggle("muted"),
            isTrackSolo=lambda index: tr(index).solo,
            soloTrack=toggle("solo"),
            selectTrack=selectTrack,
        )

    def _arrangement(self) -> ModuleType:
        p, changed = self.project, self._changed

        def addAutoTimeMarker(time: int, name: str) -> None:
            p.markers.append((int(time), name))
            p.markers.sort(key=lambda m: m[0])
            changed()

        def getMarkerName(index: int) -> str:
            return p.markers[index][1] if 0 <= index < len(p.markers) else ""

        def jumpToMarker(delta: int, select: bool) -> None:
            later = [m for m in p.markers if m[0] > p.ticks]
            earlier = [m for m in p.markers if m[0] < p.ticks]
            if delta > 0 and later:
                p.ticks = later[0][0]
            elif delta < 0 and earlier:
                p.ticks = earlier[-1][0]
            changed()

        def liveSelection(time: int, end: bool) -> None:
            if end:
                p.selection[1] = int(time)
            else:
                p.selection[0] = p.live = int(time)

        return _module(
            "arrangement",
            liveSelection=liveSelection,
            selectionStart=lambda: p.selection[0],
            selectionEnd=lambda: p.selection[1],
            liveSelectionStart=lambda: p.live,
            currentTime=lambda snap: p.ticks,
            addAutoTimeMarker=addAutoTimeMarker,
            getMarkerName=getMarkerName,
            jumpToMarker=jumpToMarker,
        )

    def _plugins(self) -> ModuleType:
        p = self.project

        def params(index: int, slotIndex: int) -> list[list[Any]]:
            return p.mixer[index].plugins.get(slotIndex, [])

        def setParamValue(
            value: float,
            paramIndex: int,
            index: int,
            slotIndex: int = -1,
            pickupMode: int = 0,
            useGlobalIndex: bool = False,
        ) -> None:
            params(index, slotIndex)[paramIndex][1] = float(value)

        def preset(by: int) -> Callable[..., None]:
            def step(index: int, slotIndex: int = -1, useGlobalIndex: bool = False) -> None:
                params(index, slotIndex)
                p.presets[(index, slotIndex)] = p.presets.get((index, slotIndex), 0) + by

            return step

        return _module(
            "plugins",
            getPluginName=lambda index, slotIndex=-1, useGlobalIndex=False: "Fake Plugin",
            nextPreset=preset(1),
            prevPreset=preset(-1),
            isValid=lambda index, slotIndex=-1, useGlobalIndex=False: bool(
                params(index, slotIndex)
            ),
            getParamCount=lambda index, slotIndex=-1, useGlobalIndex=False: len(
                params(index, slotIndex)
            ),
            getParamName=lambda paramIndex, index, slotIndex=-1, useGlobalIndex=False: params(
                index, slotIndex
            )[paramIndex][0],
            getParamValue=lambda paramIndex, index, slotIndex=-1, useGlobalIndex=False: params(
                index, slotIndex
            )[paramIndex][1],
            setParamValue=setParamValue,
        )

    def _ui(self) -> ModuleType:
        p = self.project

        def setHintMsg(msg: str) -> None:
            p.hint = msg

        def getVersion(mode: int = 4) -> str | int:
            return self.fl_version if mode == 4 else 21

        def showWindow(index: int) -> None:
            p.window = index

        return _module(
            "ui",
            setHintMsg=setHintMsg,
            getHintMsg=lambda: p.hint,
            getVersion=getVersion,
            getProgTitle=lambda: self.title,
            showWindow=showWindow,
            setFocused=showWindow,
        )


def _module(name: str, **funcs: object) -> ModuleType:
    m = ModuleType(name)
    m.__dict__.update(funcs)
    return m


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
