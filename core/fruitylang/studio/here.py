"""Playing without FL Studio: the song's samples and FruityLang's own plugins, through a rack and
a mixer of our own (plugins/src/host.cpp), straight to the speakers.

A VST3 of another maker plays here too (studio/foreign.py), once it has passed its trial. FL's own
plugins only exist inside FL, so here each has a stand-in: an effect of ours set to do the same
(studio/stock.py), or for a synth the sound of ours that is nearest.
"""

from __future__ import annotations

import contextlib
import ctypes
import functools
import io
import itertools
import logging
import math
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fruitylang.studio import assets, foreign, model, stock, suite

log = logging.getLogger("fruitylang.here")

SAMPLES = (".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff")
# one of FL's synths, by what the channel is called -> (group, preset) of The LangLibrary
LIKE = [
    (r"808|\bsub\b", "808"), (r"reese|bass|\blog\b", "Basses"), (r"organ", "Keys"),
    (r"rhodes|epiano|e-?piano|electric|keys?\b", "Keys"), (r"piano|grand", "Pianos"),
    (r"bell|glock|music ?box|chime", "Bells"), (r"marimba|kalimba|mallet|vibra|xylo", "Mallets"),
    (r"pad|choir|string|atmos|ambient", "Pads"), (r"guitar|harp|koto|sitar", "Strings Plucked"),
    (r"pluck|stab", "Plucks"), (r"brass|horn|flute|sax|wind", "Brass and Winds"),
    (r"chord", "Chords"), (r"\barp", "Plucks"), (r"lead|melod|synth|saw", "Leads"),
]  # fmt: skip
# the same by FL's plugin, when neither its name nor its preset says anything
MAKERS = [
    (r"^(drumpad|fpc|fruit kick|ogun percussion|fruity drumsynth live|beepmap)$", "Drums"),
    (r"^(fl keys)$", "Keys"), (r"^(boobass|bassdrum)$", "Basses"),
    (r"^(fl slayer|fruity slayer)$", "Strings Plucked"), (r"^fruity vibrator$", "808"),
]  # fmt: skip
# plugins that only steer others
SILENT = {"midi out", "fruity envelope controller", "fruity keyboard controller", "dashboard",
          "control surface", "layer", "automation clip"}  # fmt: skip
# one drum, by name -> its key in a kit of The LangLibrary (plugins/src/synth.cpp, DRUM_NAMES)
DRUMS = [
    (r"kick|\bbd\b", 0), (r"open ?hat|\bohh?\b", 10), (r"hi-?hats?|\bhats?\b|\bchh?\b|hh", 6),
    (r"clap", 3), (r"snare|\bsd\b", 2), (r"\brim|stick|block|clave", 1), (r"\btoms?\b", 7),
    (r"crash|cymbal|\bride\b", 11), (r"shaker|maraca|tambourine", 8),
    (r"perc|conga|bongo|cowbell", 9),
]  # fmt: skip
STAND = -1  # in a unit's place: the effect that stands in for FL's own (plugins/src/stand.cpp)
CURVED = 12  # straight pieces a bent stretch of automation is cut into

Event = tuple[float, float, int, int, float]


def gain(volume: float | None) -> float:
    """A mixer fader, the way FL's goes: 0.8 is 0 dB, halfway -9.2, all the way up +5.6."""
    v = 0.8 if volume is None else volume
    return math.expm1(3 * max(0.0, v)) / math.expm1(3 * 0.8)


def _pattern_events(pat: model.Pattern) -> list[Event]:
    """(beat, length, channel, key, velocity) of a whole pattern."""
    out: list[Event] = []
    for key, row in pat.rows.items():
        pitch = pat.notes.get(key, [])
        for s, v in enumerate(row[: pat.steps()]):
            if v > 0:
                note = (pitch[s] if s < len(pitch) else 0) or model.ROOT
                out.append((s / 4, 0.25, int(key), note, min(127, v) / 127))
    for key, notes in pat.roll.items():
        for start, length, note, vel in notes:
            if start < pat.steps():
                n = min(length, pat.steps() - start)
                out.append((start / 4, n / 4, int(key), note, min(127, vel) / 127))
    return out


def events(p: model.Project, pattern: str | None = None) -> tuple[list[Event], float]:
    """What sounds, by when it starts, and how many beats there are."""
    if pattern is not None:
        pat = p.pattern(pattern)
        some = swung(sorted(_pattern_events(pat)), p.swing) if pat else []
        return some, pat.bars * 4.0 if pat else 4.0
    off = model.silent_lanes(p.lanes)
    ready = {x.id: _pattern_events(x) for x in p.patterns}
    out: list[Event] = []
    for c in p.clips:
        pat = p.pattern(c.pattern)
        if pat is None or c.mute or c.lane in off:
            continue
        at, end, skip = c.start, c.start + c.bars, c.offset % pat.bars
        taken = recording(p, pat) is not None
        while at < end - 1e-6:  # a clip longer than its pattern plays it again
            n = min(pat.bars - skip, end - at)
            if taken and n < pat.bars - 1e-6:  # cut: it goes on from there (`pieces`)
                at, skip = at + n, 0.0
                continue
            for b, length, ch, key, vel in ready[pat.id]:
                if skip * 4 - 1e-6 <= b < (skip + n) * 4 - 1e-6:
                    room = (skip + n) * 4 - b
                    out.append((at * 4 + b - skip * 4, min(length, room), ch, key, vel))
            at, skip = at + n, 0.0
    return sorted(swung(out, p.swing) + _audio_events(p, off)), p.length() * 4.0


def swung(some: list[Event], swing: float) -> list[Event]:
    """Every second 16th comes late, by half a 16th when `swing` is all the way up."""
    if swing <= 0:
        return some
    out: list[Event] = []
    for at, length, ch, key, vel in some:
        s = at * 4
        if round(s) % 2 and abs(s - round(s)) < 0.02:
            late = swing * 0.125
            out.append((at + late, max(0.03, length - late), ch, key, vel))
        else:
            out.append((at, length, ch, key, vel))
    return out


@functools.lru_cache(maxsize=512)
def _seconds(sound: str) -> float:
    """How long a sample is; 0 when it can't be told."""
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    try:
        return float(soundfile.info(str(assets.real_path(sound))).duration)  # pyright: ignore
    except Exception:
        return 0.0


def recording(p: model.Project, pat: model.Pattern) -> int | None:
    """The channel of a pattern that is one long recording, started once: a take, a sung line."""
    if len(pat.rows) + len(pat.roll) != 1:
        return None
    notes = _pattern_events(pat)
    if len(notes) != 1:
        return None
    at, _, ch, key, _ = notes[0]
    if at > 1e-6 or key != model.ROOT or ch >= len(p.rack):
        return None
    sound = p.rack[ch].sound
    if not sound.lower().endswith(SAMPLES):
        return None
    bars = _seconds(sound) * (p.tempo or 130) / 240
    return ch if bars > max(1.0, pat.bars * 0.6) else None


class Piece(model.Outside):
    channel: int = -1  # the rack's channel it is a part of


def pieces(p: model.Project) -> list[Piece]:
    """Clips that show only a part of a recording: split, or trimmed at either end. Those begin
    in the middle of the sound and stop with the clip, so they play as audio does."""
    out: list[Piece] = []
    for c in p.clips:
        pat = p.pattern(c.pattern)
        ch = recording(p, pat) if pat else None
        if pat is None or ch is None:
            continue
        r = p.rack[ch]
        at, end, skip = c.start, c.start + c.bars, c.offset % pat.bars
        while at < end - 1e-6:
            n = min(pat.bars - skip, end - at)
            if n < pat.bars - 1e-6:
                out.append(
                    Piece(
                        name=pat.name, lane=c.lane, start=at, bars=n, mute=c.mute or r.mute,
                        sound=r.sound, offset=skip, volume=0.78 if r.volume is None else r.volume,
                        pan=r.pan or 0.0, insert=r.insert or 0, channel=ch,
                    )
                )  # fmt: skip
            at, skip = at + n, 0.0
    return out


def bend(tension: float, x: float) -> float:
    """How far along a stretch of automation is, the way the playlist draws it."""
    if tension > 0:
        return x ** (1 + tension * 4)
    return 1 - (1 - x) ** (1 - tension * 4) if tension < 0 else x


def finer(dots: list[float], step: float = 0.08) -> list[float]:
    """The same line with more points on it: one knob of FL's moves several of ours, and none of
    those in a straight line."""
    out = dots[:2]
    for i in range(2, len(dots), 2):
        a, u, b, v = dots[i - 2 : i + 2]
        n = max(1, math.ceil(abs(v - u) / step))
        out += [x for k in range(1, n + 1) for x in (a + (b - a) * k / n, u + (v - u) * k / n)]
    return out


def curve(some: list[model.Automation]) -> list[float]:
    """(beat, value) pairs of everything that moves one knob, clip after clip. Between two clips
    the knob stays where the first left it, as in FL."""
    out: list[tuple[float, float]] = []
    for a in sorted(some, key=lambda a: a.start):
        at, end = a.start * 4, (a.start + a.bars) * 4
        dots = [(at + b, v, t) for b, v, t in sorted(a.points)]
        if out:
            out = [d for d in out if d[0] < at]
            if out:
                out.append((at, out[-1][1]))
        for (b0, v0, _), (b1, v1, t) in itertools.pairwise(dots):
            if b0 >= end:
                break
            steps = CURVED if t else 1
            for k in range(steps + 1):
                x = k / steps
                b, v = b0 + (b1 - b0) * x, v0 + (v1 - v0) * bend(t, x)
                if b > end:  # cut off by the end of its clip
                    if out and out[-1][0] < end:
                        was = out[-1]
                        part = (end - was[0]) / max(1e-9, b - was[0])
                        out.append((end, was[1] + (v - was[1]) * part))
                    break
                out.append((b, v))
        if len(dots) == 1:
            out.append(dots[0][:2])
    return [x for d in out for x in d]


def audio_clips(p: model.Project) -> list[model.Outside]:
    """Audio that lies on the playlist itself, as FL's projects have it."""
    return [*(o for o in p.outside if o.sound and not o.automation), *pieces(p)]


def _audio_events(p: model.Project, off: set[int]) -> list[Event]:
    """Each is one note as long as its clip."""
    return [
        (o.start * 4, o.bars * 4, len(p.rack) + i, model.ROOT, 1.0)
        for i, o in enumerate(audio_clips(p))
        if not o.mute and o.lane not in off
    ]


RINGS = 15.0  # the most a song goes on sounding after its last bar, in seconds
GONE = 0.0004  # -68 dB: nobody hears the end of it


class Here:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._units: dict[str, tuple[int, int, suite.Knobs, Any]] = {}  # where -> what is there
        # where -> (another maker's plugin and the state it was given, knobs since, its unit)
        self._others: dict[str, tuple[tuple[foreign.Ref, str], suite.Knobs, Any]] = {}
        self._waves: dict[str, Any] = {}
        # where one of FL's effects is -> its preset, its name, its knobs as FL numbers them
        self._native: dict[str, tuple[str, str, suite.Knobs]] = {}
        # where one of FL's synths is -> it, its preset, its knobs, and where ours start
        self._likes: dict[str, tuple[str, str, suite.Knobs, suite.Knobs]] = {}
        self._drums: dict[int, int] = {}
        self._places: dict[tuple[int, int], int] = {}  # (mixer track, slot) -> which effect of it
        self._tracks = self._buses = 0
        self.curved = True  # automation goes with the song, not with one pattern of it
        self._shown = ""  # the plugin that is being tried, not in the song
        self.mic = -1  # the mixer track the microphone goes through (through.py), -1: none
        self.emptied: Callable[[], None] = lambda: None  # told after the rack was used and left

    @property
    def able(self) -> bool:
        return suite.dll() is not None

    # ── what is loaded ────────────────────────────────────────────────────

    def _unit(self, at: str, i: int, preset: int, knobs: suite.Knobs) -> Any:
        """The plugin at a place in the song, as it should be now. Knobs move without a break."""
        d, had = suite.dll(), self._units.get(at)
        self._drop_other(at)
        if had is None or had[0] != i:
            if had:
                d.lang_free(had[3])
            unit = d.lang_stand(48000.0) if i == STAND else d.lang_new(i, 48000.0)
            none: suite.Knobs = {}
            had = (i, -1, none, unit)
        unit, ids = had[3], self.ids(i)
        if had[1] != preset or any(k not in knobs for k in had[2]):
            d.lang_preset(unit, preset)
            for k, v in knobs.items():
                if k in ids:
                    d.lang_turn(unit, ids[k], v)
        else:
            for k, v in knobs.items():
                if k in ids and had[2].get(k) != v:
                    d.lang_turn(unit, ids[k], v)
        self._units[at] = (i, preset, dict(knobs), unit)
        return unit

    def _drop_other(self, at: str) -> None:
        if at in self._others:
            suite.dll().lang_free(self._others.pop(at)[2])

    def _other(self, at: str, ref: foreign.Ref, knobs: suite.Knobs, state: str) -> Any:
        """Another maker's plugin at a place in the song: made once, its state given again only
        when that changes, knobs turned as they move."""
        had = self._others.get(at)
        fresh: suite.Knobs = {}
        if at in self._units:
            suite.dll().lang_free(self._units.pop(at)[3])
        if had is None or had[0] != (ref, state):
            if had and had[0][0] == ref and state:  # the same plugin, another state: given it
                foreign.load(had[2], state)
                had = ((ref, state), fresh, had[2])
            else:
                if had:
                    suite.dll().lang_free(had[2])
                unit = foreign.open_unit(ref, state)
                if unit is None:
                    self._others.pop(at, None)
                    return None
                had = ((ref, state), fresh, unit)
        for k, v in knobs.items():
            if had[1].get(k) != v:
                with contextlib.suppress(ValueError):
                    foreign.turn(had[2], int(k), v)
        self._others[at] = (had[0], dict(knobs), had[2])
        return had[2]

    def other(self, at: str, p: model.Project) -> Any:
        """The unit of another maker's plugin at "ch:3" or "fx:2:0", loaded if it isn't yet:
        for its knobs and its window, whether the song plays here or in FL."""
        with self.lock:
            sound, knobs, state = self.item(at, p)
            ref = foreign.what(sound) if sound else None
            if ref is None:
                return None
            got = self._others.get(at)
            if got and got[0][0] == ref:
                return got[2]
            if foreign.info(ref, wait=True) is None:
                return None
            return self._other(at, ref, knobs, state)

    def kept(self, at: str, state: str) -> None:
        """The song took the state its unit has now: nothing to give it back."""
        with self.lock:
            had = self._others.get(at)
            if had:
                self._others[at] = ((had[0][0], state), {}, had[2])

    @staticmethod
    def item(at: str, p: model.Project) -> tuple[str, suite.Knobs, str]:
        """(sound, knobs, state) of a channel or a mixer slot."""
        kind, *where = at.split(":")
        try:
            if kind == "ch":
                ins = p.rack[int(where[0])]
                return ins.sound, ins.knobs, ins.state
            fx = p.mixer[where[0]].effects.get(where[1])
            return (fx.preset, fx.knobs, fx.state) if fx else ("", {}, "")
        except (IndexError, KeyError, ValueError):
            return "", {}, ""

    @staticmethod
    def ids(i: int) -> dict[str, int]:
        if i == STAND:
            return {k[0]: n for n, k in enumerate(suite.stands())}
        return {k["id"]: n for n, k in enumerate(suite.plugins()[i]["params"])}

    def _wave(self, sound: str, skip: float = 0.0) -> Any:
        """A sound file, ready to play; without its first `skip` seconds."""
        spot = f"{sound}|{skip:.4f}" if skip > 0 else sound
        if spot in self._waves:
            return self._waves[spot]
        import numpy as np
        import soundfile  # pyright: ignore[reportMissingTypeStubs]

        got = None
        try:
            path = assets.real_path(sound)
            data = assets.audio(path) if path.suffix.lower() == ".wav" else path.read_bytes()
            raw, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore
            raw = raw[min(len(raw) - 2, round(skip * rate)) :] if skip > 0 else raw
            left = np.ascontiguousarray(raw[:, 0], np.float32)
            right = np.ascontiguousarray(raw[:, min(1, raw.shape[1] - 1)], np.float32)
            f = ctypes.POINTER(ctypes.c_float)
            got = suite.dll().lang_wave(
                left.ctypes.data_as(f), right.ctypes.data_as(f), len(left), float(rate)
            )
        except Exception as e:
            log.info("%s can't be played here: %s", sound, e)
        self._waves[spot] = got
        return got

    @staticmethod
    def like(name: str, sound: str) -> tuple[int, int, int | None] | None:
        """The sound of ours that is nearest to one only FL can make: (plugin, preset, key when it
        is one drum). None: it makes no sound in FL either."""
        plugin, preset = stock.what(sound) or ("", "")
        if plugin in SILENT:
            return None
        lib = suite.plugins()[0]
        maker = next((g for pattern, g in MAKERS if re.match(pattern, plugin)), "")
        # what the channel is called says it best, then the preset, its folder and the plugin
        texts = [name, *reversed(preset.split("/")), Path(sound).stem]
        for text in (t.lower().replace("_", " ") for t in texts if t):
            group = next((g for pattern, g in LIKE if re.search(pattern, text)), "")
            group = "" if maker == "Drums" else group
            drum = next((k for pattern, k in DRUMS if re.search(pattern, text)), None)
            if drum is not None and not group:
                group = "Drums"
            if group:
                break
        else:
            group = maker or ("Leads" if plugin else "Pianos")
            drum = 0 if plugin == "fruit kick" else None
        n = next((n for n, s in enumerate(lib["presets"]) if s["group"] == group), 0)
        return 0, n, drum if group == "Drums" else None

    def plays(self, ins: model.Instrument) -> bool:
        """Does it sound here exactly as it will in FL?"""
        s = ins.sound
        return s.lower().endswith(SAMPLES) or suite.what(s) is not None or foreign.plays(s)

    def sounds(self, p: model.Project) -> bool:
        """Has every channel that plays something a sound here, its own or one that is like it?
        A channel FL made itself has none we know of."""
        used = {int(k) for x in p.patterns for part in (x.rows, x.roll) for k, v in part.items()
                if any(v)}  # fmt: skip
        return all(i < len(p.rack) and bool(p.rack[i].sound) for i in used)

    def load(self, p: model.Project) -> None:
        """The song's channels and mixer. While it plays, only what changed changes."""
        d = suite.dll()
        with self.lock:
            keep: set[str] = set()
            natives: dict[str, tuple[str, str, suite.Knobs]] = {}
            moving: dict[tuple[int, int], Any] = {}  # (mixer track, slot) -> its unit, its place
            likes: dict[str, tuple[str, str, suite.Knobs, suite.Knobs]] = {}
            drums: dict[int, int] = {}  # channel -> the one key it plays
            clips = audio_clips(p)  # the playlist's own audio, each on a channel past the rack
            many = len(p.rack) + len(clips)
            rows = (suite.TrackIn * max(1, many))()
            top = max([0, *(int(r.insert or 0) for r in p.rack), *(int(k) for k in p.mixer),
                       *(c.insert for c in clips), self.mic])  # fmt: skip
            for r, c in zip(rows[len(p.rack) :], clips, strict=False):
                skip = c.offset * 240 / (p.tempo or 130)
                r.wave, r.holds, r.vol = self._wave(c.sound, skip), 1, c.volume
                r.pan, r.bus = c.pan, c.insert
            for i, ins in enumerate(p.rack):
                r, at = rows[i], f"ch:{i}"
                if ins.sound.lower().endswith(SAMPLES):
                    r.wave = self._wave(ins.sound)
                    r.holds = 0
                elif ins.sound and (ref := self._other_ref(ins.sound, True)):
                    r.play = self._other(at, ref, ins.knobs, ins.state)
                    if r.play:
                        keep.add(at)
                elif ins.sound:
                    ours = suite.what(ins.sound)
                    near = None if ours else self.like(ins.name, ins.sound)
                    if near is not None and near[2] is not None:
                        drums[i] = 60 + near[2]
                    n, preset = ours or (near[:2] if near else (-1, 0))
                    turned = ins.knobs if ours else {}
                    if near is not None and (w := stock.what(ins.sound)):
                        likes[at] = (*w, dict(ins.knobs), self.at_rest(n, preset))
                        turned = stock.synth(*likes[at])
                    if n >= 0 and suite.plugins()[n]["kind"] == "instrument":
                        r.play = self._unit(at, n, preset, turned)
                        keep.add(at)
                r.mute = int(ins.mute)
                r.vol = 0.78 if ins.volume is None else ins.volume
                r.pan, r.bus, r.cut = ins.pan or 0.0, int(ins.insert or 0), int(ins.cut)
            buses = (suite.BusIn * (top + 1))()
            held: list[Any] = []
            for b in range(top + 1):
                s = p.mixer.get(str(b))
                units: list[Any] = []
                mixes: list[float] = []
                for slot in sorted((s.effects if s else {}), key=int):
                    fx = s.effects[slot] if s else None
                    if fx is None or not fx.on:
                        continue
                    at = f"fx:{b}:{slot}"
                    if ref := self._other_ref(fx.preset, False):
                        unit = self._other(at, ref, fx.knobs, fx.state)
                        if unit:
                            units.append(unit)
                            mixes.append(fx.mix)
                            keep.add(at)
                            moving[(b, int(slot))] = (unit, len(units) - 1)
                        continue
                    ours, knobs = suite.what(fx.preset), fx.knobs
                    if ours is None:  # one of FL's: ours that does the same, or nothing
                        near = stock.stand(fx.preset, fx.name, fx.knobs)
                        if near is None:
                            continue
                        ours, knobs = (self.number(near[0]), 0), near[1]
                        natives[at] = (fx.preset, fx.name, dict(fx.knobs))
                    if ours[0] != STAND and suite.plugins()[ours[0]]["kind"] != "effect":
                        continue
                    units.append(self._unit(at, *ours, knobs))
                    mixes.append(fx.mix)
                    keep.add(at)
                    moving[(b, int(slot))] = (units[-1], len(units) - 1)
                fx_in = (ctypes.c_void_p * max(1, len(units)))(*units)
                mix_in = (ctypes.c_float * max(1, len(mixes)))(*mixes)
                held += [fx_in, mix_in]
                buses[b].fx = ctypes.cast(fx_in, ctypes.POINTER(ctypes.c_void_p))
                buses[b].mix = ctypes.cast(mix_in, ctypes.POINTER(ctypes.c_float))
                buses[b].many = len(units)
                buses[b].vol = gain(s.volume if s else None)
                buses[b].pan = (s.pan if s else None) or 0.0
                buses[b].mute = int(bool(p.silent(str(b))))
            d.lang_rack(rows, many, buses, top + 1)
            self._native, self._likes, self._drums = natives, likes, drums
            self._places = {k: v[1] for k, v in moving.items()}
            self._tracks, self._buses = len(p.rack), top + 1
            self._curves(p, moving)
            for at in [k for k in self._units if k not in keep and k[:3] in ("ch:", "fx:")]:
                d.lang_free(self._units.pop(at)[3])
            for at in [k for k in self._others if k not in keep]:
                d.lang_free(self._others.pop(at)[2])

    @staticmethod
    def at_rest(i: int, preset: int = 0) -> suite.Knobs:
        """Where a unit has its knobs before any is turned."""
        if i == STAND:
            return {str(r[0]): float(r[4]) for r in suite.stands()}
        p = suite.plugins()[i]
        return {**{k["id"]: float(k["def"]) for k in p["params"]}, **p["presets"][preset]["v"]}

    @staticmethod
    def number(plugin: str) -> int:
        if plugin == "stand":
            return STAND
        return next(i for i, x in enumerate(suite.plugins()) if x["id"] == plugin)

    def _curves(self, p: model.Project, moving: dict[tuple[int, int], Any]) -> None:
        """The song's automation. A knob of one of FL's effects moves every knob of ours that
        comes from it."""
        off = model.silent_lanes(p.lanes)
        by: dict[tuple[str, int, int, str], list[model.Automation]] = {}
        for a in p.automation if self.curved else ():
            t = a.target
            if a.points and not a.mute and a.lane not in off:
                by.setdefault((t.on, t.index, t.slot or 0, str(t.param)), []).append(a)
        rows: list[tuple[int, int, int, Any, float, list[float]]] = []
        for (on, i, slot, param), some in by.items():
            dots = curve(some)
            name = param.lower()
            if on == "channel" and i < len(p.rack) and name in ("volume", "pan"):
                r = p.rack[i]
                rest = (0.78 if r.volume is None else r.volume) if name == "volume" else r.pan or 0
                if name == "pan":
                    dots[1::2] = [v * 2 - 1 for v in dots[1::2]]
                rows.append((int(name == "pan"), i, 0, None, rest, dots))
            elif on == "mixer" and i < self._buses and name in ("volume", "pan"):
                s = p.mixer.get(str(i)) or model.Strip()
                if name == "volume":
                    dots[1::2] = [gain(v) for v in dots[1::2]]
                    rows.append((2, i, 0, None, gain(s.volume), dots))
                else:
                    dots[1::2] = [v * 2 - 1 for v in dots[1::2]]
                    rows.append((3, i, 0, None, s.pan or 0.0, dots))
            elif on == "effect" and (i, slot) in moving:
                strip = p.mixer.get(str(i))
                fx = strip.effects.get(str(slot)) if strip else None
                if fx is not None:
                    rows += self._moved(fx, moving[(i, slot)][0], param, dots)
            elif on == "channel" and i < len(p.rack) and param.isdigit():
                rows += self._moved_sound(p.rack[i], f"ch:{i}", param, dots)
        d = suite.dll()
        made = (suite.CurveIn * max(1, len(rows)))()
        held: list[Any] = []
        for c, (kind, i, slot, unit, rest, dots) in zip(made, rows, strict=False):
            flat = (ctypes.c_double * max(2, len(dots)))(*dots)
            held.append(flat)
            c.kind, c.index, c.slot, c.what, c.rest = kind, i, slot, unit, rest
            c.many, c.points = len(dots) // 2, ctypes.cast(flat, ctypes.POINTER(ctypes.c_double))
        d.lang_curves(made, len(rows))

    def _moved_sound(
        self, ins: model.Instrument, at: str, param: str, dots: list[float]
    ) -> list[tuple[int, int, int, Any, float, list[float]]]:
        """The same for a knob of a channel's instrument."""
        if at in self._others or (at in self._units and at not in self._likes):
            unit = self._others[at][2] if at in self._others else self._units[at][3]
            fx = model.Effect(name=ins.name, preset=ins.sound, knobs=ins.knobs)
            return self._moved(fx, unit, param, dots)
        if at not in self._likes:
            return []
        key, preset, knobs, start = self._likes[at]  # one of FL's: ours that plays for it
        had, dots = self._units[at], finer(dots)
        ids, now = self.ids(had[0]), stock.synth(key, preset, knobs, start)
        seen = [stock.synth(key, preset, {**knobs, param: v}, start) for v in dots[1::2]]
        out: list[tuple[int, int, int, Any, float, list[float]]] = []
        for k in {k for s in (now, *seen) for k in s if k in ids}:
            rest = now.get(k, start.get(k, 0.0))
            line = [s.get(k, start.get(k, 0.0)) for s in seen]
            if any(abs(v - rest) > 1e-5 for v in line):
                flat = [x for b, v in zip(dots[::2], line, strict=True) for x in (b, v)]
                out.append((5, 0, ids[k], had[3], rest, flat))
        return out

    def _moved(
        self, fx: model.Effect, unit: Any, param: str, dots: list[float]
    ) -> list[tuple[int, int, int, Any, float, list[float]]]:
        """Which knobs of the unit that plays here move when FL's knob `param` does."""
        ours = suite.what(fx.preset)
        if ours is not None:  # the same knob on both sides
            knobs = suite.plugins()[ours[0]]["params"]
            n = int(param)
            if not 0 < n < len(knobs):
                return []
            start = {**{k["id"]: k["def"] for k in knobs},
                     **suite.plugins()[ours[0]]["presets"][ours[1]]["v"], **fx.knobs}  # fmt: skip
            return [(5, 0, n, unit, float(start[knobs[n]["id"]]), dots)]
        ref = foreign.what(fx.preset)
        if ref is not None:  # knobs by their own numbers; the song knows their place in its list
            knobs = (foreign.info(ref) or {}).get("params", [])
            k = next((k for k in knobs if str(k["index"]) == param), None)
            if k is None:
                return []
            rest = fx.knobs.get(str(k["id"]), foreign.value(unit, int(k["id"])))
            number = ctypes.c_int(int(k["id"])).value  # some have the top bit set
            return [(6, 0, number, unit, float(rest), dots)]
        now = stock.stand(fx.preset, fx.name, fx.knobs)
        if now is None:
            return []
        i, dots = self.number(now[0]), finer(dots)
        ids, first = self.ids(i), self.at_rest(i)
        seen = [stock.stand(fx.preset, fx.name, {**fx.knobs, param: v}) for v in dots[1::2]]
        out: list[tuple[int, int, int, Any, float, list[float]]] = []
        for k in {k for s in (now, *seen) if s for k in s[1]}:
            rest = now[1].get(k, first[k])
            line = [s[1].get(k, first[k]) if s else rest for s in seen]
            if any(abs(v - rest) > 1e-5 for v in line):
                flat = [x for b, v in zip(dots[::2], line, strict=True) for x in (b, v)]
                out.append((5, 0, ids[k], unit, rest, flat))
        return out

    @staticmethod
    def _other_ref(sound: str, instrument: bool) -> foreign.Ref | None:
        """Another maker's plugin of that kind that plays here."""
        ref = foreign.what(sound)
        c = foreign.info(ref) if ref else None
        return ref if c is not None and bool(c.get("instrument")) == instrument else None

    def song(
        self,
        p: model.Project,
        pattern: str | None,
        span: tuple[float, float] | None,
        loop: bool,
        tempo: float,
    ) -> None:
        notes, end = events(p, pattern)
        a, b = span or (0.0, end)
        one = self._drums
        flat = [float(x) for at, n, ch, key, v in notes for x in (at, n, ch, one.get(ch, key), v)]
        suite.dll().lang_song(
            (ctypes.c_double * max(1, len(flat)))(*flat), len(notes), a, b, tempo, int(loop)
        )

    # ── sounding ──────────────────────────────────────────────────────────

    def play(self, beat: float) -> None:
        suite.dll().lang_play(beat, 1)

    def stop(self) -> None:
        suite.dll().lang_play(0.0, 0)

    def cut(self) -> None:
        """FL has the music now: stop, and nothing rings on, no echo and no reverb."""
        suite.dll().lang_cut()

    # ── the sound card, the metronome, keyboards ──────────────────────────

    def metro(self, on: bool, loud: float = 0.7) -> None:
        """`loud`: 0 to 1, 0.7 as it always was."""
        suite.dll().lang_click((loud / 0.7) ** 2)
        suite.dll().lang_metro(int(on))

    @staticmethod
    def speakers() -> list[dict[str, str]]:
        buf = ctypes.create_string_buffer(16384)
        suite.dll().lang_speakers(buf, len(buf))
        rows = [x.split("\t", 1) for x in buf.value.decode("utf-8", "replace").splitlines()]
        return [{"id": r[0], "name": r[1]} for r in rows if len(r) == 2]

    @staticmethod
    def speaker(which: str) -> None:
        """Play on these speakers; "" is whatever Windows has chosen, also when that changes."""
        suite.dll().lang_speaker(which)

    @staticmethod
    def health() -> tuple[float, float]:
        """How much of its time the sound takes (1: all of it), and ms to the speakers."""
        two = (ctypes.c_float * 2)()
        suite.dll().lang_health(two)
        return float(two[0]), float(two[1])

    @staticmethod
    def keyboards(on: bool = True) -> list[str]:
        """Open every MIDI keyboard there is now. Asking again costs nothing."""
        buf = ctypes.create_string_buffer(4096)
        suite.dll().lang_midi(int(on), buf, len(buf))
        return [x for x in buf.value.decode("utf-8", "replace").split("\n") if x]

    def keyboard_to(self, track: int) -> None:
        """The channel a keyboard plays, sounding before anyone else hears of it. -1: none."""
        suite.dll().lang_midi_to(track, self._drums.get(track, -1))

    @staticmethod
    def wait_played(ms: int) -> bool:
        """Sleep until something is played on a keyboard, or for so long."""
        return bool(suite.dll().lang_midi_wait(ms))

    @staticmethod
    def played() -> list[tuple[float, int, int, int]]:
        """What came from the keyboards since the last look: (ms ago, status, number, value)."""
        buf = (ctypes.c_double * 1024)()
        n = suite.dll().lang_midi_take(buf, 256)
        return [(buf[i], int(buf[i + 1]), int(buf[i + 2]), int(buf[i + 3]))
                for i in range(0, n * 4, 4)]  # fmt: skip

    @staticmethod
    def decks(port: int) -> bool:
        """Is that MIDI port (its place in `keyboards`) a DJ controller?"""
        return bool(suite.dll().lang_midi_decks(port))

    @staticmethod
    def owned(port: int, still: bool, rows: list[tuple[int, int]]) -> None:
        """(status, number) of what is linked on a MIDI port, so it plays no notes. `still`:
        nothing on it does, it has knobs and buttons only."""
        flat = [(s & 255) << 8 | n & 127 for s, n in rows]
        suite.dll().lang_midi_own(
            port, int(still), (ctypes.c_int * max(1, len(flat)))(*flat), len(flat)
        )

    @staticmethod
    def light(port: int, rows: list[list[int]]) -> int:
        """Messages to a controller's lights: [status, number, value] each."""
        flat = bytes(max(0, min(255, int(b))) for r in rows for b in r[:3])
        return int(suite.dll().lang_midi_send(port, flat, len(flat) // 3))

    def rest(self) -> None:
        """Nothing here to play any more: the speakers are free."""
        with self.lock:
            suite.dll().lang_rack((suite.TrackIn * 1)(), 0, (suite.BusIn * 1)(), 0)
            self._tracks = 0

    def now(self) -> tuple[float, list[float], list[float]]:
        """The beat (below 0: over), and the peaks of the channels and the mixer tracks."""
        t, b = (ctypes.c_float * max(1, self._tracks))(), (ctypes.c_float * max(1, self._buses))()
        beat = suite.dll().lang_now(t, self._tracks, b, self._buses)
        return beat, list(t), list(b)

    def hit(self, track: int, key: int, velocity: float) -> None:
        suite.dll().lang_hit(track, self._drums.get(track, key), velocity)

    def turn(self, at: str, knob: str, value: float) -> bool:
        """Move a knob at once; the song remembers it when the page saves."""
        with self.lock:
            other = self._others.get(at)
            if other is not None:
                with contextlib.suppress(ValueError):
                    other[1][knob] = value
                    foreign.turn(other[2], int(knob), value)
                    return True
                return False
            had = self._units.get(at)
            if had is not None and at in self._native:
                return self._turn_native(at, had, knob, value)
            if had is not None and at in self._likes:
                key, preset, knobs, start = self._likes[at]
                knobs[knob] = value
                for k, v in stock.synth(key, preset, knobs, start).items():
                    if had[2].get(k) != v:
                        had[2][k] = v
                        suite.dll().lang_turn(had[3], self.ids(had[0])[k], v)
                return True
            n = self.ids(had[0]).get(knob) if had else None
            if had is None or n is None:
                return False
            had[2][knob] = value
            suite.dll().lang_turn(had[3], n, value)
            return True

    def level(self, to: str, index: int, what: str, value: float, slot: int = 0) -> None:
        """A volume or a pan (0 to 1) moved right now, without the whole song again."""
        kind = {"ch volume": 0, "ch pan": 1, "mix volume": 2, "mix pan": 3, "fx mix": 4}.get(
            f"{to} {what}"
        )
        if kind is None:
            return
        value = max(0.0, min(1.0, value))
        value = gain(value) if kind == 2 else value * 2 - 1 if kind in (1, 3) else value
        with self.lock:
            place = self._places.get((index, slot), -1) if kind == 4 else 0
            suite.dll().lang_level(kind, index, place, value)

    def _turn_native(self, at: str, had: Any, knob: str, value: float) -> bool:
        """A knob of one of FL's: ours that stand in for it move along."""
        preset, name, knobs = self._native[at]
        knobs[knob] = value
        near = stock.stand(preset, name, knobs)
        if near is None or self.number(near[0]) != had[0]:
            return False
        ids, first = self.ids(had[0]), self.at_rest(had[0])
        gone = {k: first[k] for k in had[2] if k not in near[1]}
        for k, v in {**gone, **near[1]}.items():
            if had[2].get(k) != v:
                had[2][k] = v
                suite.dll().lang_turn(had[3], ids[k], v)
        return True

    def scope(self, at: str) -> bytes:
        """What its picture is drawn from: the wave, how loud, and what the sound is doing."""
        had = self._units.get(at)
        unit = had[3] if had else (self._others[at][2] if at in self._others else None)
        if unit is None:
            return b""
        wave, level = (ctypes.c_float * 512)(), (ctypes.c_float * 11)()
        suite.dll().lang_scope(unit, wave, 512, level)
        return bytes(level) + bytes(wave)

    # ── trying a plugin that isn't in the song ────────────────────────────

    def show(self, plugin: str, preset: int, knobs: suite.Knobs) -> None:
        i = next(n for n, p in enumerate(suite.plugins()) if p["id"] == plugin)
        d = suite.dll()
        with self.lock:
            fresh = self._shown != plugin
            unit = self._unit(
                "try", i, max(0, min(preset, len(suite.plugins()[i]["presets"]) - 1)), knobs
            )
            self._shown = plugin
            if suite.plugins()[i]["kind"] == "effect":
                under = self._unit("under", 0, 0, {})  # a grand piano
                if fresh:
                    d.lang_live(under, unit)
            elif fresh:
                d.lang_live(unit, None)

    def unshow(self) -> None:
        with self.lock:
            if self._shown:
                self._shown = ""
                suite.dll().lang_live(None, None)
                for at in ("try", "under"):
                    if at in self._units:
                        suite.dll().lang_free(self._units.pop(at)[3])

    def key(self, note: int, velocity: float) -> None:
        with self.lock:
            had = self._units.get("under" if "under" in self._units else "try")
            if had and self._shown:
                suite.dll().lang_note(had[3], note, velocity)

    def demo(self, on: bool, tempo: float = 120) -> None:
        """A few bars that suit what is being tried, round and round."""
        with self.lock:
            had = self._units.get("try")
            if had is None or not self._shown:
                return
            i, preset = had[0], had[1]
            p = suite.plugins()[i]
            notes = (
                groove(p, preset)
                if on and p["id"] == "beatmaker"
                else tune(p["presets"][preset]["group"] if p["kind"] == "instrument" else "Effects")
                if on
                else []
            )
            flat = [float(x) for n in notes for x in n]
            suite.dll().lang_phrase(
                (ctypes.c_float * max(1, len(flat)))(*flat), len(notes), 16.0, tempo, 0
            )

    def render(
        self, p: model.Project, tempo: float, rate: int = 44100,
        tell: Callable[[float], None] = lambda _: None, *, bare: bool = False,
    ) -> Any:  # fmt: skip
        """The whole song as audio, without FL: (frames, 2). It goes on until its last echo is gone;
        what still sounds after RINGS seconds is faded out. `bare`: nothing holds it under full,
        so parts made one by one add up to the whole."""
        import numpy as np

        d = suite.dll()
        with self.lock:
            self.stop()
            self.rest()
            d.lang_rate(float(rate))  # the speakers let go, or both would pull at it
            _, end = events(p)
            n, lag = math.ceil((end * 60 / tempo + 3) * rate), 0
            some: list[Any] = [np.zeros((0, 2), np.float32)]
            f = ctypes.POINTER(ctypes.c_float)
            try:
                self.curved = True
                self.load(p)
                self.song(p, None, None, False, tempo)
                lag = int(d.lang_lag())  # plugins that look ahead hand it back late
                d.lang_bare(int(bare))
                self.play(0.0)
                at, last = 0, n + round((RINGS - 3) * rate)
                while at < last + lag:
                    over = at >= n + lag  # the song is over: half a second more, while it's heard
                    if over and float(np.abs(some[-1][-rate // 2 :]).max(initial=0)) < GONE:
                        break
                    size = rate // 2 if over else min(rate * 5, n + lag - at)
                    left, right = np.zeros(size, np.float32), np.zeros(size, np.float32)
                    d.lang_render(left.ctypes.data_as(f), right.ctypes.data_as(f), size)
                    some.append(np.stack([left, right], axis=1))
                    at += size
                    tell(min(1.0, at / (n + lag)))
                if at >= last + lag:
                    fade = np.cos(np.linspace(0, math.pi / 2, 5 * rate, dtype=np.float32)) ** 2
                    tail = np.concatenate(some[-20:])  # the last five seconds are in these
                    tail[-len(fade) :] *= fade[-len(tail) :, None]
                    some[-20:] = [tail]
            finally:
                d.lang_bare(0)
                self.stop()
                self.rest()
                d.lang_rate(0.0)
                self.emptied()
            return np.concatenate(some)[lag:]


def groove(p: dict[str, Any], preset: int) -> list[tuple[float, float, int, float]]:
    """Four bars for Beatmaker: a beat on its pads and a bassline that slides, as its layout
    has them."""
    k = next(k for k in p["params"] if k["id"] == "layout")
    layout = round(p["presets"][preset]["v"].get("layout", k["def"]) * 2)  # kit and bass, kit, bass
    out: list[tuple[float, float, int, float]] = []
    if layout != 2:
        for bar in range(4):
            at = bar * 4.0
            out += [(at + b, 0.2, 36, 0.95) for b in (0, 1.5, 2.75 if bar % 2 else 2.5)]
            out += [(at + b, 0.2, 39 if bar == 3 and b == 3 else 38, 0.95) for b in (1, 3)]
            hats = [n for n in range(16) if n != 14]
            out += [(at + n / 4, 0.1, 42, 0.8 if n % 2 == 0 else 0.55) for n in hats]
            out += [(at + 3.5, 0.3, 46, 0.7)]
            if bar == 3:
                out += [(at + 3.5 + n / 8, 0.05, 42, 0.5 + n / 10) for n in range(4)]
    if layout != 1:
        shift = 24 if layout == 0 else 0  # C4 and up sounds two octaves down
        roots = [33, 29, 36, 31]
        for bar, root in enumerate(roots):
            out += [(bar * 4.0, 1.4, root + shift, 0.9), (bar * 4 + 1.5, 0.6, root + shift, 0.8)]
            out += [(bar * 4 + 2.5, 1.2, root + shift, 0.9)]
            out += [(bar * 4 + 3.4, 0.5, root + 7 + shift, 0.85)]  # held over: it slides up
    return out


def tune(group: str) -> list[tuple[float, float, int, float]]:
    """(beat, length, key, velocity): four bars to hear a sound with. Plain scales and chords."""
    minor = [(57, 60, 64), (53, 57, 60), (60, 64, 67), (55, 59, 62)]
    if group == "Drums":
        beat = [(b, 36, 0.95) for b in range(16) if b % 4 in (0, 2)]
        beat += [(b + 0.75, 36, 0.8) for b in (2, 10)]
        beat += [(b, 38, 0.95) for b in range(16) if b % 2]
        beat += [(b / 2, 42, 0.8 if b % 2 else 0.55) for b in range(32)]
        return [(at, 0.2, key, vel) for at, key, vel in beat]
    if group in (
        "808",
        "Subs",
        "Basses",
        "Log Drums",
        "Glides",
        "Growls",
        "Impacts",
        "Rumbles",
        "Wobbles",
    ):
        steps = [(0, 1.4), (1.5, 0.4), (2.5, 0.9), (3.5, 0.4)]
        return [
            (bar * 4 + at, n, chord[0] - 24, 0.9)
            for bar, chord in enumerate(minor)
            for at, n in steps
        ]
    if group in ("Rolls", "Braams", "Pulses", "Ambience"):  # held: they play by themselves
        low = {"Pulses": 12, "Ambience": 0}.get(group, 24)
        return [(bar * 4, 3.9, chord[0] - low, 0.9) for bar, chord in enumerate(minor)]
    if group == "War Drums":
        beat = [(0, 0.95), (1.5, 0.7), (2, 0.9), (3.5, 0.6), (3.75, 0.75)]
        return [(bar * 4 + at, 0.4, 33, hard) for bar in range(4) for at, hard in beat]
    if group in ("Leads", "Plucks", "Arps", "Mallets", "Bells", "Strings Plucked", "Guitars",
                 "Short Notes", "Solos", "Percussion"):  # fmt: skip
        line = [0, 1, 2, 1, 0, 2, 1, 2]
        return [
            (bar * 4 + k / 2, 0.45, chord[line[k]] + 12, 0.85 if k % 2 == 0 else 0.65)
            for bar, chord in enumerate(minor)
            for k in range(8)
        ]
    if group in ("Pads", "Strings", "Choir", "Orchestra", "Brass and Winds"):
        return [(bar * 4, 3.9, key, 0.75) for bar, chord in enumerate(minor) for key in chord]
    hits = [(0, 1.4), (1.5, 0.9), (3, 0.8)]
    return [
        (bar * 4 + at, n, key, 0.8)
        for bar, chord in enumerate(minor)
        for at, n in hits
        for key in (*chord, chord[0] - 12)
    ]
