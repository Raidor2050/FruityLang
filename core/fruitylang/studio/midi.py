"""Standard MIDI files -> studio patterns and clips. Stdlib only.

Melodic parts become piano-roll notes with their real timing and length, as long as the sustain
pedal held them; drum parts become steps on the channels whose names match, or notes where they
are played between the steps.
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fruitylang.studio import catalog, kits, suite
from fruitylang.studio.edits import COLORS, new_id
from fruitylang.studio.model import (
    MAX_BARS,
    ROOT,
    STEPS_PER_BAR,
    Clip,
    Instrument,
    Lane,
    Pattern,
    Project,
    RollNote,
)  # fmt: skip
from fruitylang.studio.roles import DRUMS, role

ON_STEP = 0.1  # of a 16th: a hit this close to a step is on it
CHUNK = 4  # bars per pattern: long parts become several patterns, repeats share one
DRUM_CH = 9  # General MIDI's drum channel (10, counted from 0)
GM_DRUMS = {
    **dict.fromkeys((35, 36), "kick"), **dict.fromkeys((37, 38, 40), "snare"), 39: "clap",
    **dict.fromkeys((42, 44, 70, 82), "hat"), 46: "openhat",
    **dict.fromkeys((41, 43, 45, 47, 48, 50), "tom"),
    **dict.fromkeys((49, 51, 52, 53, 55, 57, 59), "cymbal"),
}  # fmt: skip
FALLBACK = {"clap": "snare", "cymbal": "openhat", "openhat": "hat", "tom": "perc", "perc": "hat"}

Cells = dict[int, tuple[int, int]]  # step -> (velocity, note)


@dataclass
class Note:
    tick: int
    pitch: int
    vel: int
    length: int = 1


@dataclass
class Part:
    name: str
    channel: int
    notes: list[Note] = field(default_factory=list[Note])
    program: int = 0  # General MIDI's instrument, from 0


@dataclass
class Song:
    ppq: int
    tempo: float | None
    parts: list[Part]
    remarks: list[str] = field(default_factory=list[str])  # what the Studio can't keep
    tempos: list[tuple[int, float]] = field(default_factory=list[tuple[int, float]])  # tick, BPM


def parse(data: bytes) -> Song:
    """Read a .mid file. Raises ValueError when it isn't one."""
    if data[:4] == b"RIFF" and b"MThd" in data[:64]:  # .rmi wrapper
        data = data[data.index(b"MThd") :]
    if data[:4] != b"MThd" or len(data) < 14:
        raise ValueError("that isn't a MIDI file")
    head, _fmt, _n, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000 or division == 0:
        raise ValueError("this MIDI file uses SMPTE time, which FruityLang can't read")
    pos, tempo, track = 8 + head, None, 0
    parts: dict[tuple[int, int], Part] = {}
    odd: set[str] = set()
    tempos: list[tuple[int, float]] = []
    while pos + 8 <= len(data):
        kind, size = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        body = data[pos + 8 : pos + 8 + size]
        pos += 8 + size
        if kind != b"MTrk":
            continue
        try:
            found = _track(body, track, parts, odd, tempos)
        except IndexError:
            raise ValueError("this MIDI file is damaged") from None
        tempo = tempo or found
        track += 1
    kept = [p for p in parts.values() if p.notes]
    return Song(division, tempo, kept, sorted(odd), sorted(tempos))


def _varlen(b: bytes, i: int) -> tuple[int, int]:
    n = 0
    while True:
        n = (n << 7) | (b[i] & 0x7F)
        i += 1
        if not b[i - 1] & 0x80:
            return n, i


def _track(
    b: bytes,
    track: int,
    parts: dict[tuple[int, int], Part],
    odd: set[str],
    tempos: list[tuple[int, float]],
) -> float | None:
    i = tick = status = 0
    name = ""
    tempo: float | None = None
    held: dict[tuple[int, int], Note] = {}
    pedal: set[int] = set()  # the channels whose sustain pedal is down
    rung: dict[tuple[int, int], Note] = {}  # let go, but the pedal keeps them sounding
    programs: dict[int, int] = {}
    bent: set[int] = set()
    while i < len(b):
        delta, i = _varlen(b, i)
        tick += delta
        if b[i] & 0x80:
            status = b[i]
            i += 1
        if status == 0xFF:  # meta: name, tempo, end of track
            kind = b[i]
            size, i = _varlen(b, i + 1)
            text = b[i : i + size]
            i += size
            if kind == 0x03 and not name:
                name = text.decode("utf-8", "replace").strip("\x00 ")
            elif kind == 0x51 and size == 3:
                bpm = round(60_000_000 / max(1, int.from_bytes(text, "big")), 2)
                if tempo is not None and abs(bpm - tempo) > 0.5:
                    odd.add("It changes tempo along the way; the first one is used throughout")
                tempo = bpm if tempo is None else tempo
                tempos.append((tick, 60_000_000 / max(1, int.from_bytes(text, "big"))))
            elif kind == 0x58 and size >= 2 and text[0] / (1 << min(text[1], 6)) != 1:
                odd.add(f"It's in {text[0]}/{1 << min(text[1], 6)}; bars here are 4/4")
            elif kind == 0x2F:
                break
        elif status in (0xF0, 0xF7):  # SysEx: skip
            size, i = _varlen(b, i)
            i += size
        elif status >= 0x80:
            kind, ch = status & 0xF0, status & 0x0F
            if kind == 0x90 and b[i + 1]:
                part = parts.setdefault((track, ch), Part(name, ch, program=programs.get(ch, 0)))
                note = Note(tick, b[i] & 0x7F, b[i + 1] & 0x7F)
                part.notes.append(note)
                for some in (held, rung):  # struck again: what sounded of it ends here
                    if old := some.pop((ch, note.pitch), None):
                        old.length = max(1, tick - old.tick)
                held[ch, note.pitch] = note
            elif kind in (0x80, 0x90) and (note := held.pop((ch, b[i] & 0x7F), None)):
                note.length = max(1, tick - note.tick)
                if ch in pedal:
                    rung[ch, note.pitch] = note
            elif kind == 0xB0 and b[i] == 64 and ch != DRUM_CH:
                if b[i + 1] >= 64:
                    pedal.add(ch)
                else:
                    pedal.discard(ch)
                    for key in [k for k in rung if k[0] == ch]:
                        note = rung.pop(key)
                        note.length = max(1, tick - note.tick)
            elif kind == 0xE0 and abs((b[i + 1] << 7 | b[i]) - 8192) > 200:
                bent.add(ch)
            elif kind == 0xC0:
                programs[ch] = b[i] & 0x7F
            i += 1 if kind in (0xC0, 0xD0) else 2
        else:
            raise ValueError("this MIDI file is damaged")
    for note in rung.values():  # the pedal never came up
        note.length = max(1, tick - note.tick)
    for (t, ch), part in parts.items():
        if t == track:
            part.name = name or part.name
            if ch in bent:
                odd.add("It bends the pitch of some notes; here they stay straight")
    return tempo


def _pick(part: Part, channels: list[dict[str, Any]], taken: set[int]) -> int | None:
    """The FL channel a melodic part should play: by name, by role, then any free synth."""
    pitched = [c for c in channels if role(str(c["name"])) not in DRUMS]
    low = part.name.lower()
    want = role(part.name)
    if want in ("other", "melody") and sum(n.pitch for n in part.notes) / len(part.notes) < 48:
        want = "bass"
    tests: list[Callable[[str], bool]] = [
        lambda n: bool(low) and n.lower() == low,
        lambda n: want != "other" and role(n) == want,
        lambda n: role(n) != "bass",
        lambda n: True,
    ]
    for test in tests:
        for c in pitched:
            if int(c["index"]) not in taken and test(str(c["name"])):
                return int(c["index"])
    return int(pitched[0]["index"]) if pitched else None


# a sound for a part nothing in the rack can play: The LangLibrary's, by General MIDI's families
# of eight instruments (pianos, bells, organs, guitars, basses, ...)
FAMILIES = ("Studio Grand", "Music Box", "Sunday Organ", "Nylon Guitar", "Slap Bass",
            "Dusk Strings", "Silk Choir", "Big Horns", "Reed Solo", "Flute Dreams",
            "Stadium Saw", "Warm Analog", "Northern Lights", "Island Kalimba", "Warm Marimba",
            "Breath of Glass")  # fmt: skip
SPECIAL = {4: "Velvet Rhodes", 5: "Dream Electric", 11: "Glass Bells", 12: "Warm Marimba",
           25: "Steel Strum", 26: "Muted Pluck", 32: "Upright", 38: "Neon Bass", 39: "Warm Sub",
           45: "Muted Pluck", 46: "Concert Harp", 62: "Synth Brass", 63: "Synth Brass",
           80: "Lonely Square", 108: "Thumb Piano"}  # fmt: skip
FL_SOUNDS = {"bass": "Fruity DX10: E.Bass"}  # where FruityLang's plugins aren't installed
KIT = {"kick": "kick", "snare": "snare", "clap": "clap", "hat": "hat", "openhat": "open",
       "tom": "tom", "cymbal": "ride", "perc": "perc"}  # fmt: skip


def instrument(part: Part) -> str:
    return SPECIAL.get(part.program) or FAMILIES[part.program // 8]


def _sound(part: Part, kind: str) -> Path:
    name = instrument(part)
    if kind == "bass" and not 32 <= part.program <= 39:
        name = "Upright"
    if suite.plugins():
        return catalog.sound(f"The LangLibrary: {name}")
    return catalog.sound(FL_SOUNDS.get(kind, "FL Keys"))


def add_to(
    project: Project,
    data: bytes,
    channels: list[dict[str, Any]],
    *,
    name: str = "MIDI",
    start: int = 0,
    lane: int = 0,
    grow: bool = False,
    own: bool = False,
    up: int = 0,
    tracks: list[str] | None = None,
    only: set[str] | None = None,
) -> tuple[Project, dict[str, Any]]:
    """The project with this MIDI file added as clips from bar `start`, and what happened.

    Melodic parts keep every note (chords, lengths, timing). Drums become 16th steps, and a drum
    with hits between the steps (rolls, triplets, a human hand) keeps its timing as notes. With
    `grow`, a part no channel can play gets an instrument of its own; with `own` every
    part does. `up` moves all but the drums that many semitones.
    `tracks` names a playlist track for each part of the file; parts of one name share it, and
    `only` keeps the ones with these names.
    """
    song = parse(data)
    if tracks and only is not None:
        keep = [i for i, t in enumerate(tracks[: len(song.parts)]) if t in only]
        song.parts, tracks = [song.parts[i] for i in keep], [tracks[i] for i in keep]
    if not song.parts:
        raise ValueError("there are no notes in that MIDI file")
    out = project.model_copy(deep=True)
    rack = [dict(c) for c in channels]
    taken: set[int] = set()
    unplaced = 0
    clips: list[str] = []
    used: list[str] = []
    rows: dict[str, tuple[str, dict[int, Cells], dict[int, list[RollNote]]]] = {}
    names = [p.name for p in song.parts]
    by_role: dict[str, int] = {}
    if not own:
        for c in rack:
            by_role.setdefault(role(str(c["name"])), int(c["index"]))
    for i, part in enumerate(song.parts):
        if part.channel != DRUM_CH and names.count(part.name) > 1:  # all of them the song's name
            part.name = instrument(part)
        drums = part.channel == DRUM_CH
        cells: dict[int, Cells] = {}
        roll: dict[int, list[RollNote]] = {}
        if drums:
            if grow:
                _add_drums(out, rack, by_role, {GM_DRUMS.get(n.pitch, "perc") for n in part.notes})
            hits: dict[int, list[Note]] = {}
            for n in part.notes:
                r = GM_DRUMS.get(n.pitch, "perc")
                while r not in by_role and r in FALLBACK:
                    r = FALLBACK[r]
                target = by_role.get(r)
                if target is None:
                    unplaced += 1
                    continue
                hits.setdefault(target, []).append(n)
            for target, some in hits.items():
                at = {n.tick: n.tick * 4 / song.ppq for n in some}
                if all(abs(x - round(x)) < ON_STEP for x in at.values()):
                    row = cells.setdefault(target, {})
                    for n in some:
                        step = round(at[n.tick])
                        row[step] = (max(n.vel, row.get(step, (0, 0))[0]), 0)
                    continue
                loud: dict[int, int] = {}
                for n in some:  # two of the kit on one channel at once are one hit
                    loud[n.tick] = max(n.vel, loud.get(n.tick, 0))
                roll[target] = [(round(at[t], 3), 0.5, ROOT, v) for t, v in sorted(loud.items())]
        else:
            free = [] if own else [c for c in rack if int(c["index"]) not in taken]
            target = _pick(part, free, taken)
            if target is None and grow:
                target = _add_channel(out, rack, part, name)
            if target is None:
                target = _pick(part, rack, set())
            if target is None:
                unplaced += len(part.notes)
                continue
            taken.add(target)
            k = 4 / song.ppq
            roll[target] = [
                (round(n.tick * k, 3), max(0.2, round(n.length * k, 3)), _moved(n.pitch, up), n.vel)
                for n in part.notes
            ]
        if not cells and not roll:
            continue
        label = part.name or ("Drums" if drums else name)
        used.append(label)
        if tracks:
            label = tracks[i]
        _, all_cells, all_roll = rows.setdefault(label if tracks else str(i), (label, {}, {}))
        for ch, row in cells.items():
            all_cells.setdefault(ch, {}).update(row)
        for ch, notes in roll.items():
            all_roll.setdefault(ch, []).extend(notes)
    order = [t for t in ("Drums", "Bass", "Chords", "Melody") if t in rows] if tracks else rows
    for label, cells, roll in (rows[k] for k in order):
        while len(out.lanes) <= lane:
            out.lanes.append(Lane(name=f"Track {len(out.lanes) + 1}"))
        if out.lanes[lane].name == f"Track {lane + 1}":
            out.lanes[lane].name = label[:24]
        clips += place(out, cells, roll, label, start, lane)
        lane += 1
    if not used:
        raise ValueError(
            "FL has no channel that can play these notes. Add a synth or drum sounds first."
        )
    return out, {"parts": used, "clips": clips, "tempo": song.tempo, "unplaced": unplaced,
                 "remarks": song.remarks}  # fmt: skip


def _moved(pitch: int, up: int) -> int:
    return pitch + up if 0 <= pitch + up <= 127 else pitch


def _add_drums(
    out: Project, rack: list[dict[str, Any]], have: dict[str, int], want: set[str]
) -> None:
    """A channel of our own kit for every drum nothing in the rack can play."""
    genre = out.genre if out.genre in kits.GENRES else "house"
    for r in (x for x in KIT if x in want and x not in have):
        index = len(out.rack)
        if index != len(rack):
            return
        try:
            sound = kits.piece(genre, KIT[r])
        except OSError:
            return
        name = {"openhat": "Open hat"}.get(r, r.title())
        out.rack.append(Instrument(name=name, sound=str(sound), insert=min(126, index + 1)))
        rack.append({"index": index, "name": name})
        have[r] = index


def _add_channel(out: Project, rack: list[dict[str, Any]], part: Part, name: str) -> int | None:
    index = len(out.rack)
    if index != len(rack):  # the rack belongs to a project we didn't build
        return None
    kind = role(part.name)
    if sum(n.pitch for n in part.notes) / len(part.notes) < 48:
        kind = "bass"
    try:
        sound = _sound(part, kind)
    except ValueError:
        return None
    label = (part.name or name)[:40]
    out.rack.append(Instrument(name=label, sound=str(sound), insert=min(126, index + 1)))
    rack.append({"index": index, "name": label})
    return index


def place(
    out: Project,
    cells: dict[int, Cells],
    roll: dict[int, list[RollNote]],
    label: str,
    start: int,
    lane: int,
) -> list[str]:
    """Cut a part into 4-bar patterns (repeats share one) and lay them out as clips."""
    ends = [max(v) / STEPS_PER_BAR for v in cells.values()]
    ends += [n[0] / STEPS_PER_BAR for notes in roll.values() for n in notes]
    bars = min(int(max(ends)) + 1, MAX_BARS - start)
    color = COLORS[len({p.color for p in out.patterns}) % len(COLORS)]
    seen: dict[str, str] = {}
    ids: list[str] = []
    for b0 in range(0, bars, CHUNK):
        size = min(CHUNK, bars - b0)
        p = Pattern(id=new_id("p"), name=label[:24], color=color, bars=size)
        lo, hi = b0 * STEPS_PER_BAR, (b0 + size) * STEPS_PER_BAR
        for ch, row in cells.items():
            got = [row.get(lo + i, (0, 0))[0] for i in range(p.steps())]
            if any(got):
                p.rows[str(ch)] = got
        for ch, notes in roll.items():
            mine = [(round(s - lo, 3), ln, n, v) for s, ln, n, v in notes if lo <= s < hi]
            if mine:
                p.roll[str(ch)] = mine
        if not p.rows and not p.roll:
            continue
        key = p.model_dump_json(exclude={"id", "name"})
        if key not in seen:
            seen[key] = p.id
            if len(seen) > 1:
                p.name = f"{label[:21]} {len(seen)}"
            out.patterns.append(p)
        clip = Clip(id=new_id("c"), pattern=seen[key], lane=lane, start=start + b0, bars=size)
        out.clips.append(clip)
        ids.append(clip.id)
    return ids
