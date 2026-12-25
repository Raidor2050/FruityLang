"""Short examples as sound, for Create's talks: made with FruityLang's own plugins, beside the song.

Each part gets a plugin of its own that is in no rack, runs through its notes as fast as it can
and goes again. So the open song isn't touched, and it can go on playing meanwhile.
"""

from __future__ import annotations

import ctypes
import io
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from fruitylang.studio import suite

RATE = 44100
BLOCK = 512  # samples between two looks at a moving knob
TAIL = 1.6  # seconds a sound may ring on
LOUD, TOP = -20.0, -1.2  # every example is about as loud, in LUFS, with its peaks under this
KEEP = 24  # examples kept in memory
PIECES = {"kick": 0, "rim": 1, "snare": 2, "clap": 3, "snap": 4, "hat": 6, "tom": 7, "shaker": 8,
          "perc": 9, "open": 10, "crash": 11, "conga": 9, "clave": 1, "ride": 11}  # fmt: skip

Note = tuple[float, float, int, float]  # beat, beats long, key, how hard (0 to 1)
Knobs = dict[str, Any]  # as a person would say them: {"f_cut": 600, "a_wave": "Saw"}


@dataclass(frozen=True)
class Fx:
    plugin: str
    preset: str = ""
    knobs: Knobs = field(default_factory=dict[str, Any])


@dataclass(frozen=True)
class Part:
    """One sound and what it plays."""

    sound: str  # "Studio Grand" of The LangLibrary, or "Trapdoor: Haunted Bell"
    notes: tuple[Note, ...]
    knobs: Knobs = field(default_factory=dict[str, Any])
    fx: tuple[Fx, ...] = ()
    gain: float = 0.0  # dB, against the other parts
    pan: float = 0.0
    moves: tuple[tuple[str, tuple[tuple[float, float], ...]], ...] = ()  # knob: (beat, value)...
    shut: float = 0.0  # beats after each note at which the door closes on it, effects and all


@dataclass(frozen=True)
class Take:
    """What is heard in one go. An example has one, or a few to compare."""

    label: str
    parts: tuple[Part, ...]
    tempo: float = 100.0
    before: str = ""  # what is said just before it
    beats: float = 0.0  # 0: until the last note ends
    fx: tuple[Fx, ...] = ()  # on all of it together


def able() -> bool:
    return suite.dll() is not None


# ── plugins and knobs ────────────────────────────────────────────────────


def _find(name: str) -> tuple[int, int]:
    """(plugin, preset) of a sound or an effect by its name."""
    plugin, _, preset = name.partition(": ") if ": " in name else ("The LangLibrary", "", name)
    for i, p in enumerate(suite.plugins()):
        if p["name"] == plugin:
            if not preset:
                return i, 0
            for n, s in enumerate(p["presets"]):
                if s["name"] == preset:
                    return i, n
    raise ValueError(f"there's no sound called {name}")


def turned(knob: dict[str, Any], value: Any) -> float:
    """A knob's place, 0 to 1, for a value in its own unit (the other way round from defs.cpp)."""
    if knob["kind"] == "list":
        names = str(knob["list"]).split(",")
        return names.index(str(value)) / max(1, len(names) - 1)
    lo, hi, v = float(knob["lo"]), float(knob["hi"]), float(value)
    if knob["kind"] == "exp":
        x = math.log(max(v, 1e-9) / lo) / math.log(hi / lo)
    else:
        x = (v - lo) / (hi - lo)
        x = max(0.0, x) ** (1 / 3) if knob["kind"] == "cube" else x
    return max(0.0, min(1.0, x))


def _unit(name: str, knobs: Knobs) -> tuple[Any, dict[str, tuple[int, dict[str, Any]]]]:
    d, (i, preset) = suite.dll(), _find(name)
    ids = {k["id"]: (n, k) for n, k in enumerate(suite.plugins()[i]["params"])}
    unit = d.lang_new(i, float(RATE))
    d.lang_preset(unit, preset)
    for k, v in knobs.items():
        d.lang_turn(unit, ids[k][0], turned(ids[k][1], v))
    return unit, ids


# ── making the sound ─────────────────────────────────────────────────────


def _ends(notes: tuple[Note, ...]) -> float:
    return max((n[0] + n[1] for n in notes), default=0.0)


def _part(p: Part, tempo: float, size: int) -> Any:
    """A part, dry: (2, size) floats."""
    import numpy as np

    d, f = suite.dll(), ctypes.POINTER(ctypes.c_float)
    left, right = np.zeros(size, np.float32), np.zeros(size, np.float32)
    beat = 60 / tempo * RATE
    does: list[tuple[int, int, int, float]] = []  # (sample, 0 = let go first, key, how hard)
    for at, long, key, vel in p.notes:
        start = max(0, round(at * beat))
        end = max(start + 64, round((at + long) * beat) - 32)
        does += [(start, 1, key, vel), (end, 0, key, 0.0)]
    does.sort()
    unit, ids = _unit(p.sound, p.knobs)
    try:
        now = n = 0
        while now < size:
            while n < len(does) and does[n][0] <= now:
                d.lang_note(unit, does[n][2], does[n][3])
                n += 1
            for knob, line in p.moves:
                at = float(np.interp(now / beat, [b for b, _ in line], [v for _, v in line]))
                d.lang_turn(unit, ids[knob][0], turned(ids[knob][1], at))
            to = min(size, now + BLOCK if p.moves else size, does[n][0] if n < len(does) else size)
            d.lang_run(unit, left[now:].ctypes.data_as(f), right[now:].ctypes.data_as(f),
                       to - now, tempo, now / beat, 1)  # fmt: skip
            now = to
    finally:
        d.lang_free(unit)
    return np.stack([left, right])


def _through(x: Any, fx: Fx, tempo: float) -> Any:
    import numpy as np

    d, f = suite.dll(), ctypes.POINTER(ctypes.c_float)
    left, right = (np.ascontiguousarray(c, np.float32).copy() for c in x)
    unit, _ = _unit(f"{fx.plugin}: {fx.preset}", fx.knobs)
    kind = next((str(p["tag"]) for p in suite.plugins() if p["name"] == fx.plugin), "")
    try:
        if "Dynamics" in kind:  # as in the middle of a song: the first hit is not a surprise to it
            n = int(np.flatnonzero(np.abs(left) >= 0.1 * np.abs(left).max())[-1]) + 1
            a, b = left[:n].copy(), right[:n].copy()
            d.lang_run(unit, a.ctypes.data_as(f), b.ctypes.data_as(f), len(a), tempo, 0.0, 1)
        d.lang_run(unit, left.ctypes.data_as(f), right.ctypes.data_as(f), len(left), tempo, 0.0, 1)
    finally:
        d.lang_free(unit)
    return np.stack([left, right])


def _doors(p: Part, tempo: float, size: int) -> Any:
    import numpy as np

    open_, beat, ease = np.zeros(size, np.float32), 60 / tempo * RATE, round(0.012 * RATE)
    for at, *_ in p.notes:
        a, b = round(at * beat), min(size, round((at + p.shut) * beat))
        open_[a:b] = 1
        n = len(open_[b : b + ease])
        open_[b : b + ease] = np.linspace(1, 0, ease, dtype=np.float32)[:n]
    return open_


def mixed(take: Take, dry: dict[str, Any] | None = None) -> Any:
    """All of a take: (2, frames), as loud as it comes out. `dry`: parts that were played before,
    for the next take of the same example."""
    import numpy as np

    beats = take.beats or max(_ends(p.notes) for p in take.parts)
    size = math.ceil((beats * 60 / take.tempo + TAIL) * RATE)
    out = np.zeros((2, size), np.float32)
    for p in take.parts:
        same = repr((p.sound, p.notes, p.knobs, p.moves, take.tempo, size))
        x = dry[same] if dry and same in dry else _part(p, take.tempo, size)
        if dry is not None:
            dry[same] = x
        for fx in p.fx:
            x = _through(x, fx, take.tempo)
        if p.shut:
            x = x * _doors(p, take.tempo, size)
        side = np.array([[min(1.0, 1 - p.pan)], [min(1.0, 1 + p.pan)]], np.float32)
        out += x * side * 10 ** (p.gain / 20)
    for fx in take.fx:
        out = _through(out, fx, take.tempo)
    n = min(size, round(0.35 * RATE))
    out[:, -n:] *= np.linspace(1, 0, n, dtype=np.float32) ** 2
    return out


def levels(some: list[Any], together: bool) -> list[Any]:
    """Every take as loud as the others, or the louder really is better. `together`: how loud they
    are is what the example is about, so they only move as one."""
    import numpy as np

    met = [suite.measure(x[0], x[1], RATE) for x in some]
    ups = [min(LOUD - m[0], TOP - m[1]) for m in met]
    if together:
        ups = [min(ups)] * len(ups)
    else:
        lands = min(m[0] + up for m, up in zip(met, ups, strict=True))
        ups = [lands - m[0] for m in met]
    return [np.clip(x * 10 ** (up / 20), -1, 1) for x, up in zip(some, ups, strict=True)]


def wav(x: Any) -> bytes:
    """Without the silence around it, as a small file."""
    import numpy as np
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    loud = np.flatnonzero(np.abs(x).max(axis=0) > 4e-4)
    x = x[:, max(0, int(loud[0]) - 96) : int(loud[-1]) + 1] if len(loud) else x[:, :1]
    buf = io.BytesIO()
    soundfile.write(buf, x.T, RATE, format="WAV", subtype="PCM_16")  # pyright: ignore[reportUnknownMemberType]
    return buf.getvalue()


# ── kept for a while ─────────────────────────────────────────────────────

_made: OrderedDict[str, list[bytes]] = OrderedDict()
_lock = threading.Lock()


def files(key: str, takes: tuple[Take, ...], together: bool = False) -> list[bytes]:
    """The takes of an example as WAV files. Made once, then kept while others are asked for."""
    if not able():
        raise ValueError("FruityLang's plugins need Windows")
    with _lock:
        if key not in _made:
            dry: dict[str, Any] = {}
            _made[key] = [wav(x) for x in levels([mixed(t, dry) for t in takes], together)]
            while len(_made) > KEEP:
                _made.popitem(last=False)
        _made.move_to_end(key)
        return _made[key]
