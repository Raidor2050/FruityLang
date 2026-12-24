"""Small edits to the studio project, as data: what Claude, the API and imports use.

Each edit is ``{"do": "...", ...}``. A list of edits is applied to a copy, so a bad edit
changes nothing. Rows can be written the way people write drums: ``"x...x...x...x..."``.
"""

from __future__ import annotations

import re
import secrets
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fruitylang.studio import arrange, catalog, racks
from fruitylang.studio.model import (
    Automation,
    Clip,
    Effect,
    Instrument,
    Lane,
    Pattern,
    Project,
    Strip,
    Target,
)  # fmt: skip

# tangerine, aqua, orchid, lemon, violet, lime, coral, mint
COLORS = [
    "#ff8a3d", "#4fd8ff", "#ff7ad9", "#ffd84d", "#a98bff", "#a6f04f", "#ff6370", "#4ff0b8",
]  # fmt: skip
VEL = {".": 0, "-": 0, "o": 60, "x": 100, "X": 120}
NAMES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}

TARGETS = {
    "mixer": ("volume", "pan", "stereo"),
    "channel": ("volume", "pan", "cutoff", "resonance", "pitch"),
}

Row = str | list[int]
Notes = list[int | str | None]


class PatternEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "pattern"
    id: str | None = None
    name: str | None = None
    color: str | None = None
    bars: int | None = Field(default=None, ge=1, le=64)
    rows: dict[str, Row | None] = Field(default_factory=dict)
    notes: dict[str, Notes | None] = Field(default_factory=dict)
    # chords and held notes: [start, length, note(s), velocity?] in 16ths
    roll: dict[str, list[list[Any]] | None] = Field(default_factory=dict)


class InstrumentEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "instrument"
    index: int | None = Field(default=None, ge=0, le=500)
    name: str | None = None
    sound: str | None = None
    color: str | None = None
    insert: int | None = Field(default=None, ge=0, le=126)
    volume: float | None = Field(default=None, ge=0, le=1)
    pan: float | None = Field(default=None, ge=-1, le=1)
    cut: bool | None = None
    mute: bool | None = None
    knobs: dict[str, float] | None = None  # one of FruityLang's own plugins: 0 to 1 each


class StripEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "strip"
    insert: int = Field(ge=0, le=126)
    name: str | None = None
    color: str | None = None
    volume: float | None = Field(default=None, ge=0, le=1)
    pan: float | None = Field(default=None, ge=-1, le=1)
    mute: bool | None = None
    solo: bool | None = None


class EffectEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "effect"
    insert: int = Field(ge=0, le=126)
    slot: int | None = Field(default=None, ge=0, le=9)
    effect: str | None = None
    mix: float | None = Field(default=None, ge=0, le=1)
    on: bool | None = None
    knobs: dict[str, float] | None = None


class AutomationEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "automation"
    id: str | None = None
    name: str | None = None
    target: Target | None = None
    points: list[list[float]] | None = None
    lane: int | None = Field(default=None, ge=0, le=63)
    start: float | None = Field(default=None, ge=0)
    bars: float | None = Field(default=None, gt=0)
    mute: bool | None = None


class ClipEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    do: str = "clip"
    id: str | None = None
    pattern: str | None = None
    lane: int | None = Field(default=None, ge=0, le=63)
    start: float | None = Field(default=None, ge=0)
    bars: float | None = Field(default=None, gt=0)
    offset: float | None = Field(default=None, ge=0)
    mute: bool | None = None


def new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(3)


def row_cells(row: Row, steps: int) -> list[int]:
    """``"x..."`` or velocities; a short row repeats to fill the pattern."""
    if isinstance(row, str):
        text = re.sub(r"[\s|]", "", row)
        bad = {c for c in text if c not in VEL}
        if bad:
            raise ValueError(f"rows use x X o and '.', not {' '.join(sorted(bad))}")
        cells = [VEL[c] for c in text]
    else:
        cells = [max(0, min(127, v)) for v in row]
    if not cells:
        return [0] * steps
    return (cells * (steps // len(cells) + 1))[:steps]


def note_number(v: int | str | None) -> int:
    """MIDI number from 60 or FL's name for it, ``C5`` (0 = no note of its own)."""
    if v is None or v == "":
        return 0
    if isinstance(v, int):
        return max(0, min(127, v))
    m = re.fullmatch(r"([a-gA-G])([#b]?)(\d+)", v.strip())
    if not m:
        raise ValueError(f"'{v}' isn't a note: use 60 or C5 (FL's middle C)")
    n = NAMES[m[1].lower()] + {"#": 1, "b": -1, "": 0}[m[2]] + 12 * int(m[3])
    if not 0 <= n <= 127:
        raise ValueError(f"'{v}' is out of range (C0 to G10)")
    return n


def _resize(p: Pattern, bars: int) -> None:
    old = p.steps()
    p.bars = bars
    if bars < old // 16:
        for k, notes in p.roll.items():
            p.roll[k] = [n for n in notes if n[0] < p.steps()]
    else:  # a longer pattern repeats its notes too
        for k, notes in p.roll.items():
            again = range(bars * 16 // old + 1)
            p.roll[k] = [
                (s + r * old, ln, n, v) for r in again for s, ln, n, v in notes
                if s + r * old < p.steps()
            ]  # fmt: skip
    for rows in (p.rows, p.notes):
        for k, row in rows.items():
            full = (row + [0] * old)[:old]
            rows[k] = (full * (p.steps() // old + 1))[: p.steps()]


def _pattern(proj: Project, e: PatternEdit) -> None:
    p = proj.pattern(e.id) if e.id else None
    if p is None:
        n = len(proj.patterns)
        p = Pattern(
            id=e.id or new_id("p"),
            name=e.name or f"Pattern {n + 1}",
            color=e.color or COLORS[n % len(COLORS)],
            bars=e.bars or 1,
        )
        proj.patterns.append(p)
    else:
        if e.bars and e.bars != p.bars:
            _resize(p, e.bars)
        p.name = e.name or p.name
        p.color = e.color or p.color
    for key in [*e.rows, *e.notes, *e.roll]:
        if not key.isdigit():
            raise ValueError(f"rows are keyed by FL channel number, not '{key}'")
    for k, row in e.rows.items():
        cells = row_cells(row, p.steps()) if row else []
        if any(cells):
            p.rows[k] = cells
        else:
            p.rows.pop(k, None)
            p.notes.pop(k, None)
    for k, notes in e.notes.items():
        if not notes:
            p.notes.pop(k, None)
            continue
        nums = [note_number(v) for v in notes]
        nums = (nums * (p.steps() // len(nums) + 1))[: p.steps()]
        p.notes[k] = nums
        if k not in e.rows and k not in p.rows:  # notes alone mean "play these"
            p.rows[k] = [100 if n else 0 for n in nums]
    for k, notes in e.roll.items():
        if not notes:
            p.roll.pop(k, None)
            continue
        out: list[tuple[float, float, int, int]] = []
        for n in notes:
            if len(n) < 3:
                raise ValueError("a roll note is [start, length, note or notes, velocity]")
            vel = int(n[3]) if len(n) > 3 else 100
            for key in n[2] if isinstance(n[2], list) else [n[2]]:  # pyright: ignore[reportUnknownVariableType]
                if 0 <= float(n[0]) < p.steps():
                    out.append((float(n[0]), max(0.1, float(n[1])), note_number(key), vel))  # pyright: ignore[reportUnknownArgumentType]
        p.roll[k] = sorted(out)
        p.rows.pop(k, None)  # a channel is written one way or the other
        p.notes.pop(k, None)


def _instrument(proj: Project, e: InstrumentEdit) -> None:
    n = len(proj.rack)
    index = n if e.index is None else e.index
    if index > n:
        raise ValueError(f"the next free channel is {n}")
    sound = catalog.sound(e.sound) if e.sound else None
    if index == n:
        if sound is None:
            raise ValueError("a new channel needs a sound")
        name = e.name or sound.stem
        proj.rack.append(
            Instrument(
                name=name, sound=str(sound), insert=e.insert if e.insert is not None else n + 1
            )
        )
    ins = proj.rack[index]
    if sound is not None:
        ins.sound = str(sound)
        ins.source, ins.pitch = "", 0  # any re-pitching belonged to the old sound
        ins.knobs = {}
        ins.name = e.name or (sound.stem if index < n else ins.name)
    for key in ("name", "color", "insert", "volume", "pan", "cut", "mute"):
        v = getattr(e, key)
        if v is not None:
            setattr(ins, key, v)
    if e.knobs is not None:
        ins.knobs = {**ins.knobs, **{k: max(0.0, min(1.0, v)) for k, v in e.knobs.items()}}


def _strip(proj: Project, e: StripEdit) -> None:
    s = proj.mixer.setdefault(str(e.insert), Strip())
    for key in ("name", "color", "volume", "pan", "mute"):
        v = getattr(e, key)
        if v is not None:
            setattr(s, key, v)
    if e.solo is not None:
        if e.insert == 0:
            raise ValueError("the master can't be soloed")
        s.solo = e.solo
        for insert in {*(str(r.insert or 0) for r in proj.rack), *proj.mixer} - {"0"}:
            other = proj.mixer.setdefault(insert, Strip(fresh=False))
            other.mute = bool(other.mute)  # known from here on, so it can come back after


def _effect(proj: Project, e: EffectEdit) -> None:
    s = proj.mixer.setdefault(str(e.insert), Strip(fresh=False))
    slot = e.slot
    if slot is None:
        slot = next((i for i in range(10) if s.effects.get(str(i)) is None), None)
        if slot is None:
            raise ValueError(f"insert {e.insert} has no free slot")
    old = s.effects.get(str(slot))
    if e.effect:
        preset = catalog.effect(e.effect)
        old = Effect(name=catalog.plugin_of(preset), preset=str(preset))
        s.effects[str(slot)] = old
    if old is None:
        raise ValueError(f"slot {slot} of insert {e.insert} is empty: name an effect")
    if e.mix is not None:
        old.mix = e.mix
    if e.on is not None:
        old.on = e.on
    if e.knobs is not None:
        old.knobs = {**old.knobs, **{k: max(0.0, min(1.0, v)) for k, v in e.knobs.items()}}


def _automation(proj: Project, e: AutomationEdit) -> None:
    a = next((a for a in proj.automation if e.id and a.id == e.id), None)
    points = None
    if e.points is not None:
        if len(e.points) < 2 or any(len(p) < 2 for p in e.points):
            raise ValueError("automation needs two or more points: [beat, value 0-1, tension]")
        points = [(p[0], max(0.0, min(1.0, p[1])), p[2] if len(p) > 2 else 0.0) for p in e.points]
    if a is None:
        if e.target is None or points is None:
            raise ValueError("new automation needs a target and points")
        a = Automation(id=e.id or new_id("a"), target=e.target, points=points)
        names = {x.name for x in proj.all_automation()}
        base = e.name or f"{e.target.on} {e.target.index} {e.target.param}"
        a.name = next(n for n in (base, *(f"{base} {i}" for i in range(2, 999))) if n not in names)
        a.bars = max(1, round(points[-1][0] / 4 + 0.49))
        a.lane = len(proj.lanes) if e.lane is None else e.lane
        proj.automation.append(a)
    for key in ("name", "target", "lane", "start", "bars", "mute"):
        v = getattr(e, key)
        if v is not None:
            setattr(a, key, v)
    if points is not None:
        a.points = points
    t = a.target
    if t.on == "effect" and (t.slot is None or not isinstance(t.param, int)):
        raise ValueError("an effect target needs a slot and a param number (see plugin_params)")
    if t.on != "effect" and isinstance(t.param, str) and t.param not in TARGETS[t.on]:
        raise ValueError(f"{t.on} targets: {', '.join(TARGETS[t.on])}")
    while len(proj.lanes) <= a.lane:
        proj.lanes.append(Lane(name=f"Track {len(proj.lanes) + 1}"))


def _named(proj: Project, ref: str) -> Pattern | None:
    """A pattern by id, or by name when only one is called that."""
    same = [p for p in proj.patterns if p.name.casefold() == ref.casefold()]
    return proj.pattern(ref) or (same[0] if len(same) == 1 else None)


def _clip(proj: Project, e: ClipEdit) -> None:
    c = next((c for c in proj.clips if e.id and c.id == e.id), None)
    pat = _named(proj, e.pattern) if e.pattern is not None else None
    if e.pattern is not None and pat is None:
        raise ValueError(f"there's no pattern '{e.pattern}'")
    if c is None:
        if pat is None:
            raise ValueError("a new clip needs a pattern")
        c = Clip(
            id=e.id or new_id("c"),
            pattern=pat.id,
            lane=e.lane or 0,
            start=e.start or 0,
            bars=e.bars or pat.bars,
            offset=e.offset or 0,
            mute=bool(e.mute),
        )
        proj.clips.append(c)
    else:
        for key in ("pattern", "lane", "start", "bars", "offset", "mute"):
            v = getattr(e, key)
            if v is not None:
                setattr(c, key, v)
    while len(proj.lanes) <= c.lane:
        proj.lanes.append(Lane(name=f"Track {len(proj.lanes) + 1}"))


def _drop(items: list[Any], wanted: Any, what: str) -> None:
    hit = next((x for x in items if x.id == wanted), None)
    if hit is None:
        raise ValueError(f"there's no {what} '{wanted}'")
    items.remove(hit)


def _one(proj: Project, e: dict[str, Any]) -> None:
    match e.get("do"):
        case "pattern":
            _pattern(proj, PatternEdit.model_validate(e))
        case "clip":
            _clip(proj, ClipEdit.model_validate(e))
        case "delete_pattern":
            _drop(proj.patterns, e.get("id"), "pattern")
            for holder in (proj, *proj.arrangements):
                holder.clips = [c for c in holder.clips if c.pattern != e.get("id")]
        case "delete_clip":
            _drop(proj.clips, e.get("id"), "clip")
        case "clear_clips":
            proj.clips = []
        case "lane":
            i = int(e.get("index", -1))
            if not 0 <= i < len(proj.lanes):
                raise ValueError(f"there's no track {i}")
            proj.lanes[i].name = str(e.get("name") or proj.lanes[i].name)
            proj.lanes[i].mute = bool(e.get("mute", proj.lanes[i].mute))
            proj.lanes[i].solo = bool(e.get("solo", proj.lanes[i].solo))
            proj.lanes[i].color = str(e.get("color", proj.lanes[i].color))
        case "remove_channel":
            racks.remove(proj, int(e.get("index", -1)))
        case "move_channel":
            racks.move(proj, int(e.get("index", -1)), int(e["to"]))
        case "copy_channel":
            racks.duplicate(proj, int(e.get("index", -1)))
        case "move_effect" | "copy_effect":
            slot = e.get("to_slot")
            to = int(e.get("to_insert", e["insert"])), None if slot is None else int(slot)
            at = int(e["insert"]), int(e["slot"])
            racks.effect(proj, at, to, copy=e["do"] == "copy_effect")
        case "loop":
            proj.loop = bool(e.get("on", True))
            if "bars" in e:  # 0 bars: the whole song again
                n = int(e["bars"] or 0)
                proj.span = (max(0, int(e.get("start", 0))), n) if n > 0 else None
        case "instrument":
            _instrument(proj, InstrumentEdit.model_validate(e))
        case "strip":
            _strip(proj, StripEdit.model_validate(e))
        case "effect":
            _effect(proj, EffectEdit.model_validate(e))
        case "remove_effect":
            strip = proj.mixer.setdefault(str(int(e["insert"])), Strip(fresh=False))
            strip.effects[str(int(e["slot"]))] = None
        case "automation":
            _automation(proj, AutomationEdit.model_validate(e))
        case "delete_automation":
            _drop(proj.automation, e.get("id"), "automation")
        case "song":
            proj.name = str(e.get("name") or proj.name)
            proj.tempo = float(e["tempo"]) if e.get("tempo") else proj.tempo
            proj.key = str(e.get("key") or proj.key)
            proj.swing = float(e.get("swing", proj.swing))
            proj.genre = str(e.get("genre") or proj.genre)
        case "arrange":
            arrange.act(proj, e, lambda: {str(i): r.name for i, r in enumerate(proj.rack)})
        case other:
            raise ValueError(
                f"unknown edit '{other}': use pattern, delete_pattern, clip, delete_clip, "
                "clear_clips, lane, loop, song, instrument, remove_channel, move_channel, "
                "copy_channel, strip, effect, remove_effect, move_effect, copy_effect, "
                "automation, delete_automation or arrange"
            )


def apply(project: Project, edits: list[dict[str, Any]]) -> Project:
    """A changed copy of the project. Raises ValueError naming the edit that failed."""
    out = project.model_copy(deep=True)
    for n, e in enumerate(edits, 1):
        try:
            _one(out, e)
        except ValidationError as err:
            first = err.errors()[0]
            where = ".".join(str(x) for x in first["loc"])
            raise ValueError(f"edit {n}: {where}: {first['msg']}") from None
        except ValueError as err:
            raise ValueError(f"edit {n}: {err}") from None
    return Project.model_validate(out.model_dump())


def diff(a: Project, b: Project) -> dict[str, Any]:
    """Which patterns and clips differ: the Studio lights these up."""
    pa, pb = {p.id: p for p in a.patterns}, {p.id: p for p in b.patterns}
    ca, cb = {c.id: c for c in a.clips}, {c.id: c for c in b.clips}
    return {
        "patterns": [i for i, p in pb.items() if pa.get(i) != p],
        "automation": [x.id for x in b.automation if x not in a.automation],
        "channels": [i for i, x in enumerate(b.rack) if i >= len(a.rack) or a.rack[i] != x],
        "strips": [i for i, x in b.mixer.items() if a.mixer.get(i) != x],
        "clips": [i for i, c in cb.items() if ca.get(i) != c],
        "removed": len(pa.keys() - pb.keys()) + len(ca.keys() - cb.keys()),
    }
