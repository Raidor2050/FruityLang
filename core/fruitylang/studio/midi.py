"""Standard MIDI files -> studio patterns and clips. Stdlib only.

Melodic parts become piano-roll notes with their real timing and length; drum parts become steps
on the channels whose names match.
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fruitylang.studio.edits import COLORS, new_id
from fruitylang.studio.model import (
    MAX_BARS,
    STEPS_PER_BAR,
    Clip,
    Instrument,
    Lane,
    Pattern,
    Project,
    RollNote,
)  # fmt: skip
from fruitylang.studio.roles import DRUMS, role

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


@dataclass
class Song:
    ppq: int
    tempo: float | None
    parts: list[Part]
    remarks: list[str] = field(default_factory=list[str])  # what the Studio can't keep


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
    while pos + 8 <= len(data):
        kind, size = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        body = data[pos + 8 : pos + 8 + size]
        pos += 8 + size
        if kind != b"MTrk":
            continue
        try:
            found = _track(body, track, parts, odd)
        except IndexError:
            raise ValueError("this MIDI file is damaged") from None
        tempo = tempo or found
        track += 1
    return Song(division, tempo, [p for p in parts.values() if p.notes], sorted(odd))


def _varlen(b: bytes, i: int) -> tuple[int, int]:
    n = 0
    while True:
        n = (n << 7) | (b[i] & 0x7F)
        i += 1
        if not b[i - 1] & 0x80:
            return n, i


def _track(b: bytes, track: int, parts: dict[tuple[int, int], Part], odd: set[str]) -> float | None:
    i = tick = status = 0
    name = ""
    tempo: float | None = None
    held: dict[tuple[int, int], Note] = {}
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
                part = parts.setdefault((track, ch), Part(name, ch))
                note = Note(tick, b[i] & 0x7F, b[i + 1] & 0x7F)
                part.notes.append(note)
                held[ch, note.pitch] = note
            elif kind in (0x80, 0x90) and (note := held.pop((ch, b[i] & 0x7F), None)):
                note.length = max(1, tick - note.tick)
            i += 1 if kind in (0xC0, 0xD0) else 2
        else:
            raise ValueError("this MIDI file is damaged")
    for (t, _ch), part in parts.items():
        if t == track:
            part.name = name or part.name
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


# a sound for a part nothing in the rack can play: FL's own instruments
SOUNDS = {"bass": "Fruity DX10: E.Bass", "melody": "FL Keys", "other": "FL Keys"}


def add_to(
    project: Project,
    data: bytes,
    channels: list[dict[str, Any]],
    *,
    name: str = "MIDI",
    start: int = 0,
    lane: int = 0,
    grow: bool = False,
) -> tuple[Project, dict[str, Any]]:
    """The project with this MIDI file added as clips from bar `start`, and what happened.

    Melodic parts keep every note (chords, lengths, timing); drums snap to 16th steps. With
    `grow`, a part no channel can play gets an instrument of its own.
    """
    song = parse(data)
    if not song.parts:
        raise ValueError("there are no notes in that MIDI file")
    out = project.model_copy(deep=True)
    rack = [dict(c) for c in channels]
    taken: set[int] = set()
    unplaced = 0
    clips: list[str] = []
    used: list[str] = []
    for part in song.parts:
        drums = part.channel == DRUM_CH
        cells: dict[int, Cells] = {}
        roll: dict[int, list[RollNote]] = {}
        if drums:
            by_role: dict[str, int] = {}
            for c in rack:
                by_role.setdefault(role(str(c["name"])), int(c["index"]))
            for n in part.notes:
                r = GM_DRUMS.get(n.pitch, "perc")
                while r not in by_role and r in FALLBACK:
                    r = FALLBACK[r]
                target = by_role.get(r)
                if target is None:
                    unplaced += 1
                    continue
                row, at = cells.setdefault(target, {}), round(n.tick * 4 / song.ppq)
                row[at] = (max(n.vel, row.get(at, (0, 0))[0]), 0)
        else:
            target = _pick(part, [c for c in rack if int(c["index"]) not in taken], taken)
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
                (round(n.tick * k, 3), max(0.2, round(n.length * k, 3)), n.pitch, n.vel)
                for n in part.notes
            ]
        if not cells and not roll:
            continue
        label = part.name or ("Drums" if drums else name)
        used.append(label)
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


def _add_channel(out: Project, rack: list[dict[str, Any]], part: Part, name: str) -> int | None:
    from fruitylang.studio import catalog

    index = len(out.rack)
    if index != len(rack):  # the rack belongs to a project we didn't build
        return None
    kind = role(part.name)
    if sum(n.pitch for n in part.notes) / len(part.notes) < 48:
        kind = "bass"
    try:
        sound = catalog.sound(SOUNDS.get(kind, "FL Keys"))
    except ValueError:
        return None
    label = (part.name or name)[:40]
    out.rack.append(Instrument(name=label, sound=str(sound), insert=index + 1))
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
