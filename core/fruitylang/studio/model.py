"""The studio project: patterns (step grids), lanes and clips. Pure data, no FL."""

from __future__ import annotations

import contextlib
import json
import math
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

STEPS_PER_BAR = 16
MAX_BARS = 512
MAX_PATTERN = 256  # bars: a whole song sung in one go
ROOT = 60  # FL's C5: what a step plays when it has no note of its own

Cell = tuple[int, int]  # (velocity, note); velocity 0 = rest
RollNote = tuple[float, float, int, int]  # (start, length) in 16ths, note, velocity
REST: Cell = (0, ROOT)


def _midi(v: int) -> int:
    return max(0, min(127, int(v)))


class Own(BaseModel):
    """The tempo and key a pattern was made in, and which ones it plays in now (fitting.py)."""

    tempo: float = Field(default=0, ge=0, le=999)  # 0: not known yet
    key: str = ""
    first: float = 0  # a recording: its first beat, in seconds
    asked: bool = False  # a recording: it was listened to, whatever came of it
    beat: float = Field(default=0, ge=0, le=64)  # how long a bar of its own is now; 0: as it lies
    shift: int = Field(default=0, ge=-48, le=48)  # semitones from its own key
    turned: str = ""  # its own key's scale, when the song's key change gave it another
    paced: Literal["", "song", "own", "above"] = ""  # whose tempo was picked for it
    keyed: Literal["", "song", "own", "above"] = ""
    to: float = 0  # "above": the tempo it follows
    room: tuple[float, float] | None = None  # (bars, bars it would be) where another clip is near


class Pattern(BaseModel):
    id: str
    name: str = "Pattern"
    color: str = "#8cff5a"
    bars: int = Field(1, ge=1, le=MAX_PATTERN)
    # FL channel index (as text, JSON keys) -> velocity per step (0 = off, 1-127 = on)
    rows: dict[str, list[int]] = Field(default_factory=dict)
    # FL channel index -> MIDI note per step (0 = the channel's root, C5 = 60). One voice.
    notes: dict[str, list[int]] = Field(default_factory=dict)
    # FL channel index -> free notes: chords, any start and length (the piano roll)
    roll: dict[str, list[RollNote]] = Field(default_factory=dict)
    # FL channel index -> its own length in 16ths, when that is shorter than the pattern. Its rounds
    # are written out in rows, notes and roll: the page keeps them alike (web/lengths.js)
    lens: dict[str, int] = Field(default_factory=dict)
    made: str = ""  # set on patterns the arranger made: what they held then
    genre: str = ""  # the genre that brought it, and what it held then (see `blend`)
    # a song looked up on the Reference screen that this was sketched from: title, artist,
    # key (its own), to (the key written in), tempo, genre, video, part
    source: dict[str, str] = Field(default_factory=dict)
    # hummed: wav (the recording), twin (the pattern that plays it, or the notes of one that
    # does), voice ("1" on the one that plays it)
    hum: dict[str, str] = Field(default_factory=dict)
    own: Own = Field(default_factory=Own)

    @field_validator("color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("color must be #rrggbb")
        return v

    def steps(self) -> int:
        return self.bars * STEPS_PER_BAR

    def bar(self, offset: int) -> dict[int, list[Cell]]:
        """(velocity, note) per step for one bar of this pattern, per channel."""
        lo = (offset % self.bars) * STEPS_PER_BAR
        pad = [0] * self.steps()
        out: dict[int, list[Cell]] = {}
        for key, row in self.rows.items():
            vel = (row + pad)[lo : lo + STEPS_PER_BAR]
            if any(vel):
                pitch = (self.notes.get(key, []) + pad)[lo : lo + STEPS_PER_BAR]
                out[int(key)] = [
                    (_midi(v), _midi(n) or ROOT) if v > 0 else REST
                    for v, n in zip(vel, pitch, strict=True)
                ]
        # the live player has one voice per step: a chord sounds its top note there
        for key, notes in self.roll.items():
            row = out.get(int(key), [REST] * STEPS_PER_BAR)
            for start, _len, note, vel in notes:
                at = round(start) - lo
                if 0 <= at < STEPS_PER_BAR and (row[at][0] == 0 or note > row[at][1]):
                    row[at] = (_midi(vel), _midi(note))
            if any(v for v, _ in row):
                out[int(key)] = row
        return out

    def channels(self) -> set[int]:
        return {int(k) for k in (*self.rows, *self.roll)}

    def plain(self, samples: set[int]) -> bool:
        """Can a step sequencer play all of it? One note at a time per channel, on the grid, and
        short: except on `samples`, which ring out however long a note is."""
        for key, notes in self.roll.items():
            starts = [n[0] for n in notes]
            if len(set(starts)) < len(starts) or any(not float(s).is_integer() for s in starts):
                return False
            if int(key) not in samples and any(n[1] > 1.01 for n in notes):
                return False
        return True


class Lane(BaseModel):
    name: str = "Track"
    mute: bool = False
    solo: bool = False
    color: str = Field(default="", pattern=r"^(#[0-9a-fA-F]{6})?$")
    insert: int = Field(
        default=0, ge=0, le=126
    )  # where its recordings go in the mixer; 0: anywhere
    plays: int | None = Field(default=None, ge=0)  # the channel its I button records


def silent_lanes(lanes: list[Lane]) -> set[int]:
    """The tracks that don't sound: muted ones, and while any is soloed, all the others."""
    alone = any(x.solo for x in lanes)
    return {i for i, x in enumerate(lanes) if x.mute or (alone and not x.solo)}


class Clip(BaseModel):
    id: str
    pattern: str
    lane: int = Field(ge=0)
    start: float = Field(ge=0, lt=MAX_BARS)  # bar
    bars: float = Field(1, gt=0, le=MAX_BARS)
    offset: float = Field(default=0, ge=0)  # bars into the pattern where it begins
    mute: bool = False


class Instrument(BaseModel):
    """One channel of FL's rack, as the Studio built it. Its position is its number."""

    name: str
    sound: str = ""  # a sample or plugin preset; empty = whatever the project already has there
    color: str = ""
    insert: int | None = Field(default=None, ge=0, le=126)
    volume: float | None = Field(default=None, ge=0, le=1)
    pan: float | None = Field(default=None, ge=-1, le=1)
    source: str = ""  # the recording as it was, when `sound` is a re-pitched copy
    pitch: int = Field(default=0, ge=-24, le=24)
    stretch: float = Field(default=1, ge=0.25, le=4)  # and how much longer that copy is
    cut: bool = False  # a new note stops the last one (808s, hats)
    mute: bool = False
    solo: bool = False
    held: bool = False  # was it muted before another one was soloed?
    knobs: dict[str, float] = Field(
        default_factory=dict
    )  # one of our plugins: moved from its preset; another maker's VST3: by param id
    state: str = ""  # another maker's VST3: its whole state (base64), the knobs move from it
    late: dict[str, float] = Field(default_factory=dict)  # knobs FL's copy doesn't have yet
    fresh: bool = True  # changed since FL last opened the project


class Effect(BaseModel):
    name: str
    preset: str
    mix: float = Field(default=1.0, ge=0, le=1)
    on: bool = True
    knobs: dict[str, float] = Field(default_factory=dict)
    state: str = ""  # another maker's VST3, as on Instrument
    late: dict[str, float] = Field(default_factory=dict)
    fresh: bool = True


class Strip(BaseModel):
    """A mixer insert: 0 is the master."""

    name: str | None = None
    color: str = ""
    volume: float | None = Field(default=None, ge=0, le=1)  # 0.8 = 0 dB
    pan: float | None = Field(default=None, ge=-1, le=1)
    effects: dict[str, Effect | None] = Field(default_factory=dict)  # slot "0"-"9"
    mute: bool | None = None  # None: as FL has it
    solo: bool = False
    fresh: bool = True


class Target(BaseModel):
    """What an automation clip moves."""

    on: Literal["mixer", "channel", "effect"]
    index: int = Field(ge=0)
    slot: int | None = Field(default=None, ge=0, le=9)
    param: str | int


class Automation(BaseModel):
    id: str
    name: str = "Automation"
    target: Target
    points: list[tuple[float, float, float]]  # (beat, value 0..1, tension -1..1)
    lane: int = Field(default=0, ge=0)
    start: float = Field(default=0, ge=0, lt=MAX_BARS)
    bars: float = Field(default=4, gt=0, le=MAX_BARS)
    mute: bool = False


class Outside(BaseModel):
    """Something on FL's playlist that lives only there: an audio clip, or FL's own automation."""

    name: str
    color: str = ""
    lane: int = Field(ge=0)
    start: float = Field(ge=0)
    bars: float = Field(gt=0)
    mute: bool = False
    automation: bool = False
    # an audio clip plays here too: its file, from where in it (bars), and how its channel stands
    sound: str = ""
    offset: float = 0.0
    volume: float = 0.78
    pan: float = 0.0
    insert: int = 0


def _lanes(n: int) -> list[Lane]:
    return [Lane(name=f"Track {i + 1}") for i in range(n)]


class Section(BaseModel):
    """A named stretch of an arrangement. FL shows it as a time marker."""

    name: str = Field(default="Part", max_length=40)
    start: float = Field(ge=0, lt=MAX_BARS)
    bars: float = Field(gt=0, le=MAX_BARS)


class Link(BaseModel):
    """A knob, fader, key or button of a MIDI controller, and what it does (web/learn.js)."""

    id: str = Field(max_length=40)
    dev: str = Field(default="", max_length=200)  # the controller's name; "": any
    kind: Literal["cc", "note", "bend", "prog", "start"] = "cc"
    ch: int = Field(default=0, ge=-1, le=15)  # -1: any channel
    n: int = Field(default=0, ge=0, le=127)
    to: str = Field(default="", max_length=200)  # "mix:3:volume", "knob:ch:0:cutoff", "do:play"
    name: str = Field(default="", max_length=120)
    lo: float = Field(default=0, ge=0, le=1)
    hi: float = Field(default=1, ge=0, le=1)  # below `lo`: turned round
    curve: float = Field(default=0, ge=-1, le=1)
    smooth: int = Field(default=0, ge=0, le=2000)  # ms
    take: Literal["", "scale", "pickup", "jump"] = ""  # "": as its controller is set
    turns: Literal["", "abs", "twos", "offset", "sign"] = ""  # how an endless knob counts
    press: Literal["", "flip", "hold", "follow"] = ""


class Jam(BaseModel):
    """A section on the Create tab's own playlist: a loop and how many times it plays."""

    id: str
    name: str = Field(default="A", max_length=40)
    pattern: str
    times: int = Field(default=1, ge=1, le=32)


HELD = ("lanes", "clips", "automation", "outside", "sections", "take")


class Arrangement(BaseModel):
    """One of the song's playlists, like FL's arrangements. The open one's content lives in the
    project itself, so its entry here holds only the name."""

    id: str
    name: str = Field(default="Arrangement", max_length=60)
    lanes: list[Lane] = Field(default_factory=list[Lane])
    clips: list[Clip] = Field(default_factory=list[Clip])
    automation: list[Automation] = Field(default_factory=list[Automation])
    outside: list[Outside] = Field(default_factory=list[Outside])
    sections: list[Section] = Field(default_factory=list[Section])
    take: str = ""  # what the shuffler made: it only writes over its own, untouched work


class Step(BaseModel):
    """One of a template's first steps."""

    text: str = Field(max_length=200)
    does: str = Field(default="", max_length=80)  # "rec:Lead vocal", see temps.js
    done: bool = False


class Temp(BaseModel):
    """The template a song was started from, and how far its first steps are."""

    id: str = Field(max_length=40)
    name: str = Field(default="", max_length=60)
    steps: list[Step] = Field(default_factory=list[Step], max_length=20)


class Project(BaseModel):
    version: int = 1
    name: str = "Untitled"
    patterns: list[Pattern] = Field(default_factory=list[Pattern])
    lanes: list[Lane] = Field(default_factory=lambda: _lanes(8))
    clips: list[Clip] = Field(default_factory=list[Clip])
    loop: bool = True
    span: tuple[int, int] | None = None  # the bars that loop: (first, how many). None: all
    tempo: float | None = Field(default=None, ge=10, le=522)
    swing: float = Field(default=0.0, ge=0, le=1)  # every second 16th late, all the way up by half
    key: str = ""
    original_key: str = ""  # the key it was in before it was moved
    rack: list[Instrument] = Field(default_factory=list[Instrument])
    mixer: dict[str, Strip] = Field(default_factory=dict)
    automation: list[Automation] = Field(default_factory=list[Automation])
    outside: list[Outside] = Field(default_factory=list[Outside])
    sections: list[Section] = Field(default_factory=list[Section])
    take: str = ""
    genre: str = ""  # whose arrangements suit it
    arrangements: list[Arrangement] = Field(default_factory=list[Arrangement])
    arrangement: str = ""  # the open one
    jam: list[Jam] = Field(default_factory=list[Jam])  # what Create is making (jam.py)
    links: list[Link] = Field(default_factory=list[Link], max_length=2000)  # MIDI, for this song
    temp: Temp | None = None  # the template it was started from (temps.py)
    base: str = ""  # the .flp this song is built on ("" = a blank project)
    linked: str = ""  # the .flp FruityLang last wrote and opened in FL
    built: str = ""  # what it held, to tell whether FL is up to date

    @model_validator(mode="after")
    def _one_is_open(self) -> Project:
        if not self.arrangements:
            self.arrangements = [Arrangement(id="arr1", name="Arrangement 1")]
        if all(a.id != self.arrangement for a in self.arrangements):
            self.arrangement = self.arrangements[0].id
        return self

    def every(self) -> list[Arrangement]:
        """All arrangements with their content, the open one included."""
        return [
            a.model_copy(update={k: getattr(self, k) for k in HELD})
            if a.id == self.arrangement else a
            for a in self.arrangements
        ]  # fmt: skip

    def show(self, aid: str) -> None:
        """Open another arrangement; the one that was open is put back as it is."""
        if aid == self.arrangement:
            return
        there = next((a for a in self.arrangements if a.id == aid), None)
        if there is None:
            raise ValueError(f"there's no arrangement '{aid}'")
        self.arrangements = self.every()
        for k in HELD:
            setattr(self, k, getattr(there, k))
        self.lanes = self.lanes or _lanes(8)
        self.arrangement = aid
        i = next(i for i, a in enumerate(self.arrangements) if a.id == aid)
        self.arrangements[i] = Arrangement(id=aid, name=there.name)

    def all_automation(self) -> list[Automation]:
        return [x for a in self.every() for x in a.automation]

    def pattern(self, pid: str) -> Pattern | None:
        return next((p for p in self.patterns if p.id == pid), None)

    def looped(self) -> tuple[int, int]:
        """The bars that repeat: from, up to (and without)."""
        if self.span and self.span[0] < self.length():  # a shorter song may have left it behind
            first, n = self.span
            return first, first + max(1, n)
        return 0, self.length()

    def length(self) -> int:
        """Song length in bars (at least 1)."""
        return math.ceil(max([x.start + x.bars for x in self._lying()] or [1]))

    def _lying(self) -> list[Clip | Automation | Outside]:
        return [*self.clips, *self.automation, *(o for o in self.outside if o.sound)]

    def channels(self) -> set[int]:
        return {c for p in self.patterns for c in p.channels()}

    def silent(self, insert: str) -> bool | None:
        """Is that mixer track off: muted, or another one is soloed? None: as FL has it."""
        s = self.mixer.get(insert)
        if s is not None and s.mute:
            return True
        if insert != "0" and any(x.solo for x in self.mixer.values()):
            return not (s is not None and s.solo)
        return None if s is None else s.mute

    def song_bar(self, bar: int) -> dict[int, list[Cell]]:
        """Everything that sounds in one song bar, merged per channel (loudest step wins)."""
        merged: dict[int, list[Cell]] = {}
        off = silent_lanes(self.lanes)
        for clip in self.clips:
            if clip.mute or not clip.start < bar + 1 or clip.start + clip.bars <= bar:
                continue
            if clip.lane in off:
                continue
            pat = self.pattern(clip.pattern)
            if pat is None:
                continue
            for ch, cells in _sounding(pat, clip, bar).items():
                row = merged.setdefault(ch, [REST] * STEPS_PER_BAR)
                merged[ch] = [a if a[0] >= b[0] else b for a, b in zip(row, cells, strict=True)]
        return merged


def _sounding(pat: Pattern, clip: Clip, bar: int) -> dict[int, list[Cell]]:
    """One song bar of a clip."""
    first = bar - clip.start + clip.offset
    if first == int(first) and first >= 0 and clip.start + clip.bars >= bar + 1:
        return pat.bar(int(first))
    out: dict[int, list[Cell]] = {}  # starts or ends inside the bar: step by step
    whole = [pat.bar(i) for i in range(pat.bars)]
    for s in range(STEPS_PER_BAR):
        at = bar + s / STEPS_PER_BAR - clip.start
        if not -1e-6 <= at < clip.bars - 1e-6:
            continue
        step = round((at + clip.offset) * STEPS_PER_BAR) % pat.steps()
        for ch, cells in whole[step // STEPS_PER_BAR].items():
            out.setdefault(ch, [REST] * STEPS_PER_BAR)[s] = cells[step % STEPS_PER_BAR]
    return out


def _mark(was: Instrument | Effect | None, now: Instrument | Effect) -> None:
    """Fresh: FL has to load it again. One of FL's own that only had knobs turned hasn't changed
    in the file we write; those are turned in FL by hand, so to say (`late`, natives.py)."""
    from fruitylang.studio import stock

    skip = {"fresh", "late", "solo", "held"}
    if was is None or was.model_dump(exclude={*skip, "knobs"}) != now.model_dump(
        exclude={*skip, "knobs"}
    ):
        now.fresh, now.late = True, {}
        return
    now.fresh, now.late = was.fresh, dict(was.late)
    if was.knobs == now.knobs:
        return
    sound = now.sound if isinstance(now, Instrument) else now.preset
    w = stock.what(sound, now.name)
    gone = was.knobs.keys() - now.knobs.keys()
    first = stock.values(*w, {}) if w and (not gone or stock.known(*w)) else None
    if first is None:
        now.fresh, now.late = True, {}
        return
    now.late |= {k: v for k, v in now.knobs.items() if was.knobs.get(k) != v}
    now.late |= {k: first[k] for k in gone if k in first}


def mark_changes(old: Project, new: Project) -> None:
    """Note what FL's copy of the project lacks (`fresh`), so the next build writes only that."""
    for i, ins in enumerate(new.rack):
        _mark(old.rack[i] if i < len(old.rack) else None, ins)
    for key in {*old.mixer, *new.mixer}:
        a, b = old.mixer.get(key, Strip(fresh=False)), new.mixer.setdefault(key, Strip(fresh=False))
        levels = {"fresh", "effects"}
        b.fresh = a.fresh or a.model_dump(exclude=levels) != b.model_dump(exclude=levels)
        for slot in {*a.effects, *b.effects}:
            x, y = a.effects.get(slot), b.effects.get(slot)
            if y is None:
                b.effects[slot] = None  # gone here: take it out of FL too
            else:
                _mark(x, y)


def starter(kit: str = "") -> Project:
    """A first project: one 4-on-the-floor pattern placed on the first track. `kit`: what plays
    it, or the sounds of the project FL has open."""
    kick = [100 if i % 4 == 0 else 0 for i in range(STEPS_PER_BAR)]
    return Project(
        rack=[Instrument(name="Drums", sound=kit, insert=1)] if kit else [],
        patterns=[Pattern(id="p1", name="Beat", bars=1, rows={"0": kick})],
        clips=[Clip(id="c1", pattern="p1", lane=0, start=0, bars=4)],
    )


def load(path: Path) -> Project:
    try:
        return Project.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except OSError:
        return starter()
    except ValueError:  # damaged: keep it aside, never overwrite someone's work
        with contextlib.suppress(OSError):
            path.replace(path.with_suffix(".damaged.json"))
        return starter()


def save(project: Project, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(project.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(path)


def as_json(project: Project) -> dict[str, Any]:
    return project.model_dump()
