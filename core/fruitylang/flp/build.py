"""Write a whole FL Studio project: channels, notes, playlist, mixer effects and automation.

FL's scripting API can't place clips, add effects or make automation, but a project file can
hold all of it. We never write a project from nothing: a `Base` is a real .flp (one of FL's own
templates, or the user's project), taken apart into sections. What we don't understand is
carried over byte for byte; `build` swaps in the parts a `Song` names.

Times are in ticks, `ppq` per beat. Layouts were read from FL 20.99-21.2 projects and checked by
loading the result in FL 21.2.2 (see docs/flp-format.md).
"""

from __future__ import annotations

import struct
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from fruitylang.flp import events as E
from fruitylang.flp.events import Event, File

# event ids
TITLE, TEMPO, SONG_MODE, CURRENT_PATTERN = 194, 156, 9, 67
PATTERN, PATTERN_NAME, PATTERN_COLOR, NOTES, REMOTE = 65, 193, 150, 224, 227
CHANNEL, CHAN_TYPE, CHAN_ON, PLUGIN, WRAPPER, NAME, COLOR = 64, 21, 0, 201, 212, 203, 128
STATE, LEVELS, INSERT, SAMPLE, POINTS, CUT = 213, 219, 22, 196, 234, 132
ARRANGEMENT, ARR_NAME, CLIPS, TRACK, TRACK_NAME = 99, 241, 233, 238, 239
MIX_BEFORE = (204, 149, 147, 95, 42)  # name, colour and icon
MIX_ON = 8  # in an insert's flags: it isn't muted
MIX_HEAD, SLOT, MIX_ROUTE, MIX_NAME, MIX_COLOR, MIX_PARAMS = 236, 98, 235, 204, 149, 225

SAMPLER, NATIVE, AUTOMATION = 0, 2, 5
CLIP = struct.Struct("<IHHIHHHHIii")  # 32 bytes; FL 21 adds 28 more
NOTE = struct.Struct("<IHHIHHBBBBBBBB")
MARK, MARK_TOP, MARK_BOTTOM, MARK_NAME, ARR_NOW = 148, 33, 34, 205, 100
MARK_MORE = (46, 45, 168, 101)  # FL 21.2 adds these to each marker when it saves
SIGNATURE = 0x08000000  # a marker at or past this changes the time signature
PLAYLIST = {ARRANGEMENT, ARR_NAME, 36, CLIPS, MARK, MARK_TOP, MARK_BOTTOM, MARK_NAME, TRACK, 43,
            TRACK_NAME, *MARK_MORE}  # what belongs to one arrangement  # fmt: skip
TRACKS = 500
PATTERN_BASE = 20480
LIVE_PATTERN = "FruityLang Live"
WINDOW_OPEN = 1

# automation targets: FL's event ids
MIX = {"volume": 0x1FC0, "pan": 0x1FC1, "stereo": 0x1FC2}
CHAN = {"volume": 0, "pan": 1, "cutoff": 2, "resonance": 3, "pitch": 4}


@dataclass
class Note:
    channel: int  # position in the rack
    start: int
    length: int
    key: int
    velocity: int = 100


@dataclass
class Part:
    name: str
    color: str = ""
    notes: list[Note] = field(default_factory=list[Note])


@dataclass
class Placed:
    part: int  # index into Song.parts, or Song.automation when `automation`
    track: int
    start: int
    length: int
    offset: int = 0
    automation: bool = False
    cut: bool = False  # ends somewhere else than FL would end it by itself
    mute: bool = False


@dataclass
class Channel:
    name: str
    sound: Path | None = None  # a sample, or a .fst preset of any plugin. None = keep the base's
    color: str = ""
    insert: int | None = None
    volume: float | None = None  # 0..1, 0.78 is FL's default
    pan: float | None = None  # -1..1
    cut_self: bool = False
    off: bool = False  # muted
    root: int = 60  # the key that plays a sample at its own pitch


@dataclass
class Fx:
    preset: Path | None  # None: the plugin that's there, only its levels
    name: str = ""
    mix: float = 1.0
    on: bool = True


@dataclass
class Insert:
    name: str | None = None
    color: str = ""
    volume: float | None = None  # 0..1, 0.8 is 0 dB
    pan: float | None = None
    muted: bool | None = None  # None: as it is
    effects: dict[int, Fx | None] = field(default_factory=dict[int, "Fx | None"])  # slot 0-9


@dataclass
class Automation:
    name: str
    points: list[tuple[float, float, float]]  # (beat, value 0..1, tension -1..1)
    param: int
    dest: int
    color: str = "#5d6d7e"


@dataclass
class Arr:
    """One arrangement: a playlist of its own over the song's channels, patterns and mixer."""

    name: str = ""  # "" keeps the base's
    clips: list[Placed] = field(default_factory=list[Placed])
    tracks: list[str] = field(default_factory=list[str])
    off: set[int] = field(default_factory=set[int])  # muted playlist tracks
    marks: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])
    base: int | None = None  # FL's id of the arrangement it was, if FL has it


@dataclass
class Song:
    title: str = "Untitled"
    tempo: float = 130.0
    channels: list[Channel] = field(default_factory=list[Channel])
    parts: list[Part] = field(default_factory=list[Part])
    arrs: list[Arr] = field(default_factory=lambda: [Arr()])
    now: int = 0  # which of them is open
    dropped: set[int] = field(default_factory=set[int])  # ids of automation that was deleted
    inserts: dict[int, Insert] = field(default_factory=dict[int, Insert])
    automation: list[Automation] = field(default_factory=list[Automation])


def mixer_target(insert: int, param: str) -> tuple[int, int]:
    return MIX[param], 0x2000 | insert << 6


def effect_target(insert: int, slot: int, param: int) -> tuple[int, int]:
    return 0x8000 | param, 0x2000 | insert << 6 | slot


def channel_target(channel: int, param: str | int) -> tuple[int, int]:
    """`channel` is the rack position; `build` turns it into FL's id."""
    return (0x8000 | param, channel) if isinstance(param, int) else (CHAN[param], channel)


def _bgr(color: str) -> int:
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return r | g << 8 | b << 16


def _rgb(v: int) -> str:
    return f"#{v & 255:02x}{v >> 8 & 255:02x}{v >> 16 & 255:02x}"


# ── taking a project apart ─────────────────────────────────────────────────


@dataclass
class Base:
    file: File
    head: list[Event]
    parts: dict[int, list[Event]]  # pattern number -> its events, without the 65 marker
    links: list[Event]  # automation and controller links, live between patterns and channels
    channels: list[list[Event]]
    tail: list[Event]  # arrangement and its tracks
    inserts: list[list[Event]]
    end: list[Event]

    @property
    def arrs(self) -> list[list[Event]]:
        return split(self.tail)[1]

    @property
    def now(self) -> int:
        """FL's id of the open arrangement."""
        ids = [a[0].int for a in self.arrs]
        at = next((e.int for e in self.tail if e.id == ARR_NOW), 0)
        return at if at in ids else ids[0]

    @property
    def ids(self) -> list[int]:
        """FL's id of each channel, in rack order."""
        return [c[0].int for c in self.channels]


def split(tail: list[Event]) -> tuple[list[Event], list[list[Event]], list[Event]]:
    """What comes before the arrangements, each arrangement, and what comes after."""
    before: list[Event] = []
    arrs: list[list[Event]] = []
    after: list[Event] = []
    for e in tail:
        if e.id == ARRANGEMENT and not after:
            arrs.append([e])
        elif arrs and not after and e.id in PLAYLIST:
            arrs[-1].append(e)
        else:
            (after if arrs else before).append(e)
    return before, arrs, after


def take_apart(f: File) -> Base:
    ev = f.events
    arr = next((i for i, e in enumerate(ev) if e.id == ARRANGEMENT), None)
    first = next((i for i, e in enumerate(ev) if e.id == CHANNEL), None)
    if arr is None or first is None or not any(e.id == MIX_HEAD for e in ev):
        raise ValueError("this project is from an FL Studio too old to rebuild: save it in FL 21")
    parts: dict[int, list[Event]] = {}
    channels: list[list[Event]] = []
    head: list[Event] = []
    links: list[Event] = []
    current: list[Event] = head
    for i, e in enumerate(ev[:arr]):
        if e.id == PATTERN:
            current = parts.setdefault(e.int, [])
        elif e.id == CHANNEL:
            channels.append([e])
            current = channels[-1]
        elif i < first and parts and e.id in (REMOTE, 226):
            links.append(e)  # comes after the last pattern's notes
        elif i < first and not parts and e.id in (REMOTE, 226):
            links.append(e)
        else:
            current.append(e)
    # mixer: each insert runs from its flags (236), and the name and colour FL puts just before
    # them, to the next one's; the few project-wide events before the first stay behind
    heads = [i for i, e in enumerate(ev) if e.id == MIX_HEAD and i > arr]
    for n, i in enumerate(heads):
        while ev[i - 1].id in MIX_BEFORE:
            i -= 1
        heads[n] = i
    end = next(i for i, e in enumerate(ev) if e.id == MIX_PARAMS)
    cuts = [*heads, end]
    inserts = [ev[a:b] for a, b in pairwise(cuts)]
    return Base(f, head, parts, links, channels, ev[arr : heads[0]], inserts, ev[end:])


# ── small event helpers ────────────────────────────────────────────────────


def _put(events: list[Event], new: Event, after: Iterable[int] = ()) -> None:
    """Replace the event with this id, or add it after the first of `after` that exists."""
    for i, e in enumerate(events):
        if e.id == new.id:
            events[i] = new
            return
    for a in after:
        for i, e in enumerate(events):
            if e.id == a:
                events.insert(i + 1, new)
                return
    events.append(new)


def _without(events: list[Event], *ids: int) -> list[Event]:
    return [e for e in events if e.id not in ids]


def _levels(c: Channel, old: bytes) -> Event:
    pan, vol, *rest = struct.unpack("<6I", old)
    if c.volume is not None:
        vol = round(max(0.0, min(1.0, c.volume)) * 12800)
    if c.pan is not None:
        pan = round((max(-1.0, min(1.0, c.pan)) + 1) * 6400)
    return Event(LEVELS, struct.pack("<6I", pan, vol, *rest))


# ── channels ───────────────────────────────────────────────────────────────


def _preset(path: Path) -> list[Event]:
    """A preset's events with names as UTF-16. FL before 12 wrote them as ANSI, and FL reads the
    names in a project by the *project's* version: copied raw, the plugin can't be found."""
    return [E.text(e.id, e.text) if 192 <= e.id < 209 else e for e in E.load(path).events]


def _plugin(events: list[Event], insert: int = 0, slot: int = 0) -> list[Event]:
    """What makes a channel or mixer slot this plugin: its name, wrapper and state.

    The wrapper starts with where the plugin sat (insert, slot), and has its window flags at 16.
    """
    out = [e for e in events if e.id in (PLUGIN, WRAPPER, STATE)]
    for i, e in enumerate(out):
        if e.id == WRAPPER and len(e.data) >= 20:
            flags = struct.unpack_from("<I", e.data, 16)[0] & ~WINDOW_OPEN
            at = struct.pack("<II", insert, slot)
            out[i] = Event(WRAPPER, at + e.data[8:16] + struct.pack("<I", flags) + e.data[20:])
    return out


def _new_channel(c: Channel, iid: int, blank: list[Event]) -> list[Event]:
    """A channel from FL's own blank Sampler, turned into the wanted sound."""
    sound = c.sound
    out = _without([Event(e.id, e.data) for e in blank], SAMPLE, STATE, POINTS)
    if sound is not None and sound.suffix.lower() == ".fst":
        own = _preset(sound)
        plugin = _plugin(own)
        kind = next((e.int for e in own if e.id == CHAN_TYPE), NATIVE if plugin else SAMPLER)
        # a channel preset also has envelopes, filter and so on: take the ones FL still lays out
        # the same way, in place of the blank channel's
        for eid in {e.id for e in own} - {PLUGIN, WRAPPER, STATE, NAME, INSERT, CHAN_TYPE, CHAN_ON}:
            theirs = [e for e in own if e.id == eid]
            slots = [i for i, e in enumerate(out) if e.id == eid]
            for at, e in zip(slots, theirs, strict=False):
                if len(out[at].data) == len(e.data):
                    out[at] = e
        for eid in (SAMPLE, POINTS):
            out += [e for e in own if e.id == eid]
        if plugin:
            out = _without(out, PLUGIN, WRAPPER, CHAN_TYPE)
            at = next(i for i, e in enumerate(out) if e.id == 209)
            lead = [e for e in plugin if e.id != STATE]
            state = [e for e in plugin if e.id == STATE]
            out = [E.byte(CHAN_TYPE, kind), *lead, *out[:at], *state, *out[at:]]
        else:
            _put(out, E.byte(CHAN_TYPE, kind))
    elif sound is not None:
        out.append(E.text(SAMPLE, str(sound)))
    return [E.word(CHANNEL, iid), *_without(out, CHANNEL)]


def _dress(events: list[Event], c: Channel) -> list[Event]:
    """Name, colour, levels and mixer routing."""
    if c.name:
        _put(events, E.text(NAME, c.name), (WRAPPER, PLUGIN, CHAN_TYPE))
    if c.color:
        _put(events, E.dword(COLOR, _bgr(c.color)), (155, NAME))
    if c.off:
        _put(events, E.byte(CHAN_ON, 0), (CHANNEL,))
    if c.insert is not None:
        _put(events, E.byte(INSERT, c.insert), (70, LEVELS))
    if c.volume is not None or c.pan is not None:
        old = next((e.data for e in events if e.id == LEVELS and len(e.data) == 24), None)
        if old:
            _put(events, _levels(c, old))
    if c.cut_self:
        group = 1 + events[0].int
        _put(events, E.dword(CUT, group | group << 16), (215,))
    return events


# two points and FL's own defaults for everything after them
_AUTO_HEAD = bytes.fromhex("0100000000000000010400000003000000")
_AUTO_TAIL = bytes.fromhex(
    "01000000ffffffffffffffffffffffffffffffff800000008000000000000000800000000500000003000000"
    "010000000000000000000000000000000000f03f00000000000000000100000000000000ffffffffffffffff"
    "ffffffff9166000000000000000000000000000000000000"
)


def _points(a: Automation) -> Event:
    pts = sorted(a.points)
    out, last = bytearray(_AUTO_HEAD + struct.pack("<I", len(pts))), 0.0
    for n, (beat, value, tension) in enumerate(pts):
        step = beat - last if n else 0.0
        out += struct.pack("<ddfI", step, max(0.0, min(1.0, value)), tension, 0)
        last = beat if n else pts[0][0]
    return Event(POINTS, bytes(out) + _AUTO_TAIL)


def _automation(a: Automation, iid: int, blank: list[Event]) -> tuple[list[Event], Event]:
    body = _without([Event(e.id, e.data) for e in blank], SAMPLE, STATE, CHANNEL)
    _put(body, E.byte(CHAN_TYPE, AUTOMATION))
    _put(body, E.text(NAME, a.name))
    _put(body, E.dword(COLOR, _bgr(a.color)))
    _put(body, E.byte(41, 1))
    _put(body, E.byte(INSERT, 0))
    levels = struct.pack("<6I", 0, 12800, 0, 256, 0, 0)  # range 0..100 %
    _put(body, Event(LEVELS, levels))
    i = next(i for i, e in enumerate(body) if e.id == 32)
    body.insert(i, _points(a))
    link = struct.pack("<HHIHHII", 0, iid, 0, a.param, a.dest, 8, 0x1D5)
    return [E.word(CHANNEL, iid), *body], Event(REMOTE, link)


# ── playlist and mixer ─────────────────────────────────────────────────────


def _clip(p: Placed, item: int, n: int, size: int) -> bytes:
    if p.automation or not (p.offset or p.cut):
        lo, hi = -1082130432, -1082130432  # -1.0 as a float: the whole thing
    else:
        lo, hi = p.offset, p.offset + p.length
    head = CLIP.pack(
        p.start, PATTERN_BASE, item, max(1, p.length), TRACKS - 1 - p.track, 0, 120,
        0x40 | (0x3000 if p.mute else 0),
        0x80806440, lo, hi,
    )  # fmt: skip
    if size == 32:
        return head
    return head + struct.pack("<I16xfI", n, 1.0, 0)


def _switched(e: Event, on: bool) -> Event:
    """An insert's flags, with its mute light on or off."""
    flags = struct.unpack_from("<I", e.data, 4)[0]
    flags = flags | MIX_ON if on else flags & ~MIX_ON
    return Event(MIX_HEAD, e.data[:4] + struct.pack("<I", flags) + e.data[8:])


def _insert(events: list[Event], want: Insert, number: int) -> list[Event]:
    slots: list[list[Event]] = [[] for _ in range(10)]
    head: list[Event] = []
    rest: list[Event] = []
    pending: list[Event] = []
    seen = 0
    for e in events:  # a slot's plugin comes before its 98 marker
        if e.id == SLOT:
            slots[min(seen, 9)] = pending
            pending, seen = [], seen + 1
        elif seen >= 10 or (seen == 0 and e.id in (MIX_HEAD, *MIX_BEFORE)):
            (rest if seen else head).append(e)
        else:
            pending.append(e)
    if want.name is not None:
        _put(head, E.text(MIX_NAME, want.name), (MIX_HEAD,))
    if want.color:
        _put(head, E.dword(MIX_COLOR, _bgr(want.color)), (MIX_HEAD,))
    if want.muted is not None:
        head = [_switched(e, not want.muted) if e.id == MIX_HEAD else e for e in head]
    for i, fx in want.effects.items():
        if fx is None:
            slots[i] = []
            continue
        if fx.preset is None:
            continue
        events = _preset(fx.preset)
        plugin = _plugin(events, number, i)
        own = {e.id: e for e in events if e.id in (155, COLOR)}
        name = [E.text(NAME, fx.name)] if fx.name else []
        slots[i] = [
            *(e for e in plugin if e.id != STATE),
            *name,
            own.get(155, E.dword(155, 0)),
            own.get(COLOR, E.dword(COLOR, 5656904)),
            E.byte(41, 0),
            *(e for e in plugin if e.id == STATE),
        ]
    out = list(head)
    for i, s in enumerate(slots):
        out += [*s, E.word(SLOT, i)]
    return out + rest


def _mix_params(data: bytes, inserts: dict[int, Insert]) -> bytes:
    """The mixer's numbers live in one table: 12-byte records (insert, slot, what, value)."""
    out = bytearray(data)
    index: dict[tuple[int, int], int] = {}
    for at in range(0, len(out) // 12 * 12, 12):
        _, what, group, dest, _v = struct.unpack_from("<IBBHi", out, at)
        if group == 0x1F:
            index[(what, dest)] = at

    def put(what: int, dest: int, value: int) -> None:
        at = index.get((what, dest))
        if at is not None:
            struct.pack_into("<i", out, at + 8, value)

    for n, ins in inserts.items():
        dest = 0x2000 | n << 6
        if ins.volume is not None:
            put(0xC0, dest, round(max(0.0, min(1.0, ins.volume)) * 16000))
        if ins.pan is not None:
            put(0xC1, dest, round(max(-1.0, min(1.0, ins.pan)) * 6400))
        for slot, fx in ins.effects.items():
            if fx is not None:
                put(0, dest | slot, int(fx.on))
                put(1, dest | slot, round(max(0.0, min(1.0, fx.mix)) * 12800))
    return bytes(out)


def _arrangements(
    song: Song, base: Base, blank: Base, autos: list[int], gone: set[int]
) -> list[Event]:
    """Every arrangement: our clips, plus what isn't a pattern or ours in the base."""
    before, theirs, after = split(base.tail)
    there = {a[0].int: a for a in theirs}
    plain = split(blank.tail)[1][0]
    new_size = _clip_size(base)
    home: dict[int, set[int]] = {}  # our automation -> the arrangements it's placed in
    for n, arr in enumerate(song.arrs):
        for c in arr.clips:
            if c.automation:
                home.setdefault(autos[c.part], set()).add(n)
    out = list(before)
    for n, arr in enumerate(song.arrs):
        own = there.get(arr.base) if arr.base is not None else None
        # FL wants them numbered 0, 1, 2 in order: with a gap it won't open the project
        fl_id = n
        events = own or plain
        old = next((e.data for e in events if e.id == CLIPS), b"") if own else b""
        kept: list[bytes] = []
        for i in range(0, len(old), new_size):
            item = struct.unpack_from("<H", old, i + 6)[0]
            # automation of ours is placed again below, but FL may also have it elsewhere
            copied = item in home and n not in home[item]
            if item <= PATTERN_BASE and (item not in gone or copied):
                kept.append(old[i : i + new_size])
        placed = [
            _clip(c, autos[c.part] if c.automation else PATTERN_BASE + 1 + c.part, k, new_size)
            for k, c in enumerate(arr.clips, len(kept) + 1)
        ]
        clips = sorted([*kept, *placed], key=lambda b: struct.unpack_from("<I", b)[0])
        out.append(E.word(ARRANGEMENT, fl_id))
        track, named, marking = 0, False, False
        for e in events[1:]:
            if e.id == MARK:  # time signatures stay, names are ours
                marking = e.int < SIGNATURE
            if e.id in (MARK, MARK_TOP, MARK_BOTTOM, MARK_NAME, *MARK_MORE):
                if not marking:
                    out.append(e)
                continue
            if e.id == ARR_NAME and arr.name:
                e = E.text(ARR_NAME, arr.name)
            elif e.id == CLIPS:
                out.append(Event(CLIPS, b"".join(clips)))
                for at, name in arr.marks:
                    out += [E.dword(MARK, at), E.byte(MARK_TOP, 4), E.byte(MARK_BOTTOM, 4),
                            E.text(MARK_NAME, name)]  # fmt: skip
                continue
            elif e.id == TRACK:
                named = track < len(arr.tracks) and bool(arr.tracks[track])
                if track < len(arr.tracks) and len(e.data) > 12:
                    e = Event(TRACK, e.data[:12] + bytes([track not in arr.off]) + e.data[13:])
                out.append(e)
                if named:
                    out.append(E.text(TRACK_NAME, arr.tracks[track]))
                track += 1
                continue
            elif e.id == TRACK_NAME and named:
                continue
            out.append(e)
    now = E.word(ARR_NOW, song.now)
    return [*out, *(now if e.id == ARR_NOW else e for e in after)]


# ── putting it together ────────────────────────────────────────────────────


def build(song: Song, base: Base, blank: Base) -> bytes:
    """The project file. `blank` is FL's empty template: the pattern for new channels.

    Channels: `song.channels[i]` is rack position i. One with a sound is made new (replacing
    what the base had there); one without keeps the base's channel. The base's other channels,
    its audio clips and its automation stay.
    """
    ppq = base.file.ppq
    sampler = blank.channels[0]
    racks = [list(c) for c in base.channels]
    used = set(base.ids)

    def fresh() -> int:
        n = next(i for i in range(60000) if i not in used)
        used.add(n)
        return n

    def kind(events: list[Event]) -> int:
        return next((e.int for e in events if e.id == CHAN_TYPE), 0)

    for i, c in enumerate(song.channels):
        if i < len(racks) and c.sound is not None and kind(racks[i]) == AUTOMATION:
            racks.insert(i, _dress(_new_channel(c, fresh(), sampler), c))  # it moves one down
        elif i < len(racks):
            if c.sound is not None:
                racks[i] = _new_channel(c, racks[i][0].int, sampler)
            racks[i] = _dress(racks[i], c)
        else:
            racks.append(_dress(_new_channel(c, fresh(), sampler), c))
    ids = [r[0].int for r in racks]

    links = list(base.links)
    autos: list[int] = []
    # automation made earlier by us is found by name and keeps its place in the rack
    ours = {a.name for a in song.automation}
    made = {
        next((e.text for e in r if e.id == NAME), ""): i
        for i, r in enumerate(racks)
        if kind(r) == AUTOMATION
    }
    gone = {racks[i][0].int for name, i in made.items() if name in ours} | song.dropped
    links = [e for e in links if e.id != REMOTE or struct.unpack("<H", e.data[2:4])[0] not in gone]
    for a in song.automation:
        dest = a.dest
        if dest < 0x2000:  # a channel: rack position -> FL's id
            if dest >= len(ids):
                raise ValueError(f"'{a.name}' automates channel {dest}, which isn't there")
            dest = ids[dest]
        at = made.pop(a.name, None)
        iid = fresh() if at is None else racks[at][0].int
        events, link = _automation(
            Automation(a.name, a.points, a.param, dest, a.color), iid, sampler
        )
        if at is None:
            racks.append(events)
        else:
            racks[at] = events
        links.append(link)
        autos.append(iid)

    # song header
    head = [Event(e.id, e.data) for e in base.head]
    _put(head, E.dword(TEMPO, round(song.tempo * 1000)))
    _put(head, E.text(TITLE, song.title))
    _put(head, E.byte(SONG_MODE, 1))
    _put(head, E.word(CURRENT_PATTERN, 1))

    parts: list[Event] = []
    for n, p in enumerate(song.parts, 1):
        rows: list[bytes] = []
        for x in sorted(p.notes, key=lambda x: (x.start, x.key)):
            if x.channel >= len(ids):
                continue
            rows.append(
                NOTE.pack(
                    x.start, 0x4000, ids[x.channel], max(1, x.length), x.key, 0,
                    120, 0, 64, 0, 64, max(1, min(127, x.velocity)), 128, 128,
                )
            )  # fmt: skip
        parts += [E.word(PATTERN, n)]
        if rows:
            parts.append(Event(NOTES, b"".join(rows)))
    names: list[Event] = []
    for n, p in enumerate(song.parts, 1):
        names += [E.word(PATTERN, n), E.text(PATTERN_NAME, p.name)]
        if p.color:
            names.append(E.dword(PATTERN_COLOR, _bgr(p.color)))

    tail = _arrangements(song, base, blank, autos, gone)
    inserts = [
        _insert(ev, song.inserts[i], i) if i in song.inserts else ev
        for i, ev in enumerate(base.inserts)
    ]
    end = [
        Event(e.id, _mix_params(e.data, song.inserts)) if e.id == MIX_PARAMS else e
        for e in base.end
    ]
    events = [
        *head, *parts, *links, *(e for r in racks for e in r), *names,
        *tail, *(e for i in inserts for e in i), *end,
    ]  # fmt: skip
    return E.dump(File(0, len(racks), ppq, events))


def _clip_size(base: Base) -> int:
    """60 bytes from FL 21 on (20.99 betas included), 32 before."""
    ver = next((e.text for e in base.file.events if e.id == 199), "21")
    major, minor = (int(x) for x in [*ver.split("."), "0"][:2])
    return 60 if major > 20 or (major == 20 and minor >= 99) else 32


# ── reading a project back ─────────────────────────────────────────────────


def read(base: Base) -> Song:
    """What the Studio can show and edit of a project."""
    size = _clip_size(base)
    ids = {iid: i for i, iid in enumerate(base.ids)}
    tempo = next((e.int / 1000 for e in base.head if e.id == TEMPO), 130.0)
    title = next((e.text for e in base.head if e.id == TITLE), "") or "Untitled"
    song = Song(title=title, tempo=tempo)
    for ch in base.channels:
        c = Channel(name="")
        for e in ch:
            if e.id == NAME:
                c.name = e.text
            elif e.id == COLOR:
                c.color = _rgb(e.int)
            elif e.id == INSERT:
                c.insert = e.int if e.int < 127 else 0
        song.channels.append(c)
    numbers = {
        n: ev
        for n, ev in sorted(base.parts.items())
        if any(e.id == NOTES and e.data for e in ev)
        and next((e.text for e in ev if e.id == PATTERN_NAME), "") != LIVE_PATTERN
    }
    order = {n: i for i, n in enumerate(numbers)}
    for n, ev in numbers.items():
        p = Part(name=f"Pattern {n}")
        for e in ev:
            if e.id == PATTERN_NAME:
                p.name = e.text
            elif e.id == PATTERN_COLOR:
                p.color = _rgb(e.int)
            elif e.id == NOTES:
                for i in range(0, len(e.data) // 24 * 24, 24):
                    pos, _f, chan, length, key, *_r = NOTE.unpack_from(e.data, i)
                    if chan in ids:
                        p.notes.append(Note(ids[chan], pos, length, key, e.data[i + 21]))
        song.parts.append(p)
    song.arrs = []
    for k, events in enumerate(base.arrs):
        arr = Arr(next((e.text for e in events if e.id == ARR_NAME), ""), base=events[0].int)
        song.now = k if events[0].int == base.now else song.now
        data = next((e.data for e in events if e.id == CLIPS), b"")
        for i in range(0, len(data) // size * size, size):
            start, _b, item, length, row, *_x = CLIP.unpack_from(data, i)
            n = item - PATTERN_BASE
            if n in order:
                lo = _x[-2]
                offset = lo if 0 < lo < 1 << 28 else 0
                track = max(0, TRACKS - 1 - row)
                arr.clips.append(Placed(order[n], track, start, length, offset))
        song.arrs.append(arr)
    for i, ins in enumerate(base.inserts):
        name = next((e.text for e in ins if e.id == MIX_NAME), None)
        if name:
            song.inserts[i] = Insert(name=name)
    return song
