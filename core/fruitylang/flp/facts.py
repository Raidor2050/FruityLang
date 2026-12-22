"""What a project file says, as plain data that two saves of it can be compared by.

`build.read` makes a song out of a project; this keeps FL's own numbers (channel ids, pattern
numbers), so that a later save can be matched with an earlier one: what moved, what's new,
what's gone. Times are in 16ths for notes and in bars for clips.
"""

from __future__ import annotations

import math
import struct
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from fruitylang.flp import build as B
from fruitylang.flp import events as E

Facts = dict[str, Any]
MUTED = 0x2000  # in a playlist clip's flags


def _text(events: list[E.Event], eid: int) -> str:
    return next((e.text for e in events if e.id == eid), "")


def _points(data: bytes) -> list[list[float]]:
    """[beat, value, tension]: the reverse of `build._points`."""
    if len(data) < 21:
        return []
    n = struct.unpack_from("<I", data, 17)[0]
    out: list[list[float]] = []
    beat = 0.0
    for i in range(min(n, 4096)):
        if 21 + i * 24 + 24 > len(data):
            break
        step, value, tension, _ = struct.unpack_from("<ddfI", data, 21 + i * 24)
        beat += step
        out.append([round(beat, 4), round(value, 4), round(tension, 4)])
    return out


def _state(events: list[E.Event]) -> list[Any] | None:
    """[plugin, preset, knobs] when it is one of FruityLang's own plugins (studio/suite.py)."""
    data = next((e.data for e in events if e.id == B.STATE and b"LANG1 " in e.data), None)
    if data is None:
        return None
    from fruitylang.studio import suite

    got = suite.read_state(data)
    return list(got) if got else None


def _states(events: list[E.Event]) -> dict[str, list[Any]]:
    """The same per mixer slot. A slot's plugin comes before its marker."""
    out: dict[str, list[Any]] = {}
    slot, mine = 0, list[E.Event]()
    for e in events:
        mine.append(e)
        if e.id == B.SLOT:
            if state := _state(mine):
                out[str(slot)] = state
            slot, mine = slot + 1, []
    return out


def _channel(events: list[E.Event]) -> dict[str, Any]:
    levels = next((e.data for e in events if e.id == B.LEVELS and len(e.data) == 24), None)
    pan, volume = struct.unpack_from("<2I", levels) if levels else (6400, 10000)
    kind = next((e.int for e in events if e.id == B.CHAN_TYPE), 0)
    insert = next((e.int for e in events if e.id == B.INSERT), 0)
    color = next((e.int for e in events if e.id == B.COLOR), None)
    out: dict[str, Any] = {
        "id": events[0].int,
        "kind": kind,
        "name": _text(events, B.NAME) or _text(events, B.PLUGIN),
        "plugin": _text(events, B.PLUGIN),
        "sample": _text(events, B.SAMPLE),
        "color": B._rgb(color) if color is not None else "",  # pyright: ignore[reportPrivateUsage]
        "insert": insert if 0 <= insert < 127 else 0,
        "volume": round(volume / 12800, 4),
        "pan": round(pan / 6400 - 1, 3),
    }
    if state := _state(events):
        out["state"] = state
    elif kind == B.NATIVE:
        out["mark"] = next((zlib.crc32(e.data) for e in events if e.id == B.STATE), 0)
    if kind == B.AUTOMATION:
        points = next((e.data for e in events if e.id == B.POINTS), b"")
        out["points"] = _points(points)
    return out


def _muted(events: list[E.Event]) -> bool:
    flags = next((e.data for e in events if e.id == B.MIX_HEAD and len(e.data) >= 8), None)
    return flags is not None and not flags[4] & B.MIX_ON


def _effects(events: list[E.Event]) -> dict[str, str]:
    """Plugin name per mixer slot. A slot's plugin comes before its marker."""
    out: dict[str, str] = {}
    name, slot = "", 0
    for e in events:
        if e.id in (B.PLUGIN, B.NAME) and e.text:
            name = e.text if e.id == B.NAME or not name else name
        elif e.id == B.SLOT:
            if name:
                out[str(slot)] = name
            name, slot = "", slot + 1
    return out


def _marks(events: list[E.Event]) -> dict[str, int]:
    """Per slot a number that changes when a knob of its plugin does."""
    out: dict[str, int] = {}
    slot = 0
    for e in events:
        if e.id == B.STATE:
            out[str(slot)] = zlib.crc32(e.data)
        elif e.id == B.SLOT:
            slot += 1
    return out


def _levels(data: bytes) -> dict[int, dict[str, float]]:
    out: dict[int, dict[str, float]] = {}
    for at in range(0, len(data) // 12 * 12, 12):
        _, what, group, dest, value = struct.unpack_from("<IBBHi", data, at)
        if group == 0x1F and dest & 0x2000 and not dest & 0x3F and what in (0xC0, 0xC1):
            row = out.setdefault((dest & 0x1FFF) >> 6, {})
            if what == 0xC0:
                row["volume"] = round(value / 16000, 4)
            else:
                row["pan"] = round(value / 6400, 3)
    return out


def _mixes(data: bytes) -> dict[int, dict[str, list[Any]]]:
    """Per insert and slot: how much of the effect is mixed in, and whether it's on."""
    out: dict[int, dict[str, list[Any]]] = {}
    for at in range(0, len(data) // 12 * 12, 12):
        _, what, group, dest, value = struct.unpack_from("<IBBHi", data, at)
        if group == 0x1F and dest & 0x2000 and dest & 0x3F < 10 and what in (0, 1):
            slots = out.setdefault((dest & 0x1FFF) >> 6, {})
            row = slots.setdefault(str(dest & 0x3F), [1.0, True])
            row[1 - what] = bool(value) if what == 0 else round(value / 12800, 4)
    return out


def _arrangement(events: list[E.Event], size: int, bar: float) -> dict[str, Any]:
    clips: list[list[Any]] = []
    tracks: list[dict[str, Any]] = []
    marks: list[list[Any]] = []
    for e in events:
        if e.id == B.TRACK:
            on = e.data[12] if len(e.data) > 12 else 1
            tracks.append({"name": "", "on": bool(on)})
        elif e.id == B.TRACK_NAME and tracks:
            tracks[-1]["name"] = e.text
        elif e.id == B.MARK:
            marks.append([e.int, ""])
        elif e.id == B.MARK_NAME and marks:
            marks[-1][1] = e.text
        elif e.id == B.CLIPS:
            for i in range(0, len(e.data) // size * size, size):
                start, _b, item, length, row, _g, _x, flags, _y, lo, _hi = B.CLIP.unpack_from(
                    e.data, i
                )
                offset = lo if 0 < lo < 1 << 28 else 0
                kind, number = (
                    ("p", item - B.PATTERN_BASE) if item > B.PATTERN_BASE else ("c", item)
                )
                clips.append(
                    [
                        kind, number, max(0, B.TRACKS - 1 - row), round(start / bar, 4),
                        round(length / bar, 4), round(offset / bar, 4), bool(flags & MUTED),
                    ]
                )  # fmt: skip
    while tracks and not tracks[-1]["name"] and tracks[-1]["on"]:
        tracks.pop()
    return {
        "id": events[0].int,
        "name": _text(events, B.ARR_NAME),
        "clips": sorted(clips),
        "tracks": tracks,
        "marks": sorted([round(at / bar, 4), name] for at, name in marks if at < B.SIGNATURE),
    }


def reach(ends: Iterable[float]) -> int:
    """How many bars FL takes a pattern for, from where its notes end (in bars). It doesn't go by
    the length you gave it: a last note that rings over the bar line makes it a bar longer, and
    empty bars at the end don't count. Clips left to follow their pattern get that length as soon
    as FL saves (checked in FL 21.2)."""
    return max(1, math.ceil(max(ends, default=0.0) - 0.002))


def view(facts: Facts, aid: int) -> Facts:
    """The same facts with another arrangement's playlist (an empty one when FL hasn't it)."""
    arr = next((a for a in facts["arrangements"] if a["id"] == aid), None)
    return {**facts, "clips": arr["clips"] if arr else [], "tracks": arr["tracks"] if arr else []}


def facts(base: B.Base) -> Facts:
    step, bar = base.file.ppq / 4, base.file.ppq * 4
    patterns: dict[str, Any] = {}
    for n, events in sorted(base.parts.items()):
        color = next((e.int for e in events if e.id == B.PATTERN_COLOR), None)
        notes: dict[str, list[list[float]]] = {}
        for e in events:
            if e.id != B.NOTES:
                continue
            for i in range(0, len(e.data) // 24 * 24, 24):
                pos, _f, chan, length, key, *_ = B.NOTE.unpack_from(e.data, i)
                notes.setdefault(str(chan), []).append(
                    [round(pos / step, 3), round(length / step, 3), key, e.data[i + 21]]
                )
        patterns[str(n)] = {
            "name": _text(events, B.PATTERN_NAME),
            "color": B._rgb(color) if color is not None else "",  # pyright: ignore[reportPrivateUsage]
            "notes": {k: sorted(v) for k, v in notes.items()},
        }

    size = B._clip_size(base)  # pyright: ignore[reportPrivateUsage]
    arrs = [_arrangement(a, size, bar) for a in base.arrs]
    now = next(a for a in arrs if a["id"] == base.now)

    params = next((e.data for e in base.end if e.id == B.MIX_PARAMS), b"")
    levels, mixes = _levels(params), _mixes(params)
    inserts: dict[str, Any] = {}
    for i, events in enumerate(base.inserts):
        color = next((e.int for e in events if e.id == B.MIX_COLOR), None)
        effects = _effects(events)
        inserts[str(i)] = {
            "name": _text(events, B.MIX_NAME),
            "color": B._rgb(color) if color is not None else "",  # pyright: ignore[reportPrivateUsage]
            "volume": levels.get(i, {}).get("volume", 0.8),
            "pan": levels.get(i, {}).get("pan", 0.0),
            "muted": _muted(events),
            "effects": effects,
            "mix": {n: v for n, v in mixes.get(i, {}).items() if n in effects},
            **({"states": s} if (s := _states(events)) else {}),
            "marks": _marks(events),
        }
    return {
        "tempo": next((e.int / 1000 for e in base.head if e.id == B.TEMPO), 130.0),
        "channels": [_channel(c) for c in base.channels],
        "patterns": patterns,
        "clips": now["clips"],  # of the open arrangement
        "tracks": now["tracks"],
        "arrangements": arrs,
        "arrangement": now["id"],
        "inserts": inserts,
    }


def load(path: Path) -> Facts:
    return facts(B.take_apart(E.load(path)))


def parse(data: bytes) -> Facts:
    return facts(B.take_apart(E.parse(data)))
