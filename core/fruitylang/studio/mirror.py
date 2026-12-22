"""Whatever changes in FL Studio changes here too.

Two ways to notice, because FL's scripts can't see everything:

* **Live**, a few times a second: names, colours, levels, pans, mutes and routing of channels
  and mixer tracks, pattern names, the tempo.
* **From the project**, once FL says it changed and the hand is off the mouse: notes, steps,
  playlist clips, automation, channels, plugins. FL saves *our own* project file and the new
  save is compared with the last one. The user's own projects are never saved for them: those
  are read when they save.

Only differences between two states of FL are applied, so work done here that FL hasn't got yet
stays as it is.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import json
import logging
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.bridge import rules
from fruitylang.flp import build as B
from fruitylang.flp import facts as F
from fruitylang.studio import model, natives, suite
from fruitylang.studio.edits import COLORS, new_id

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.studio")
SETTLE = 2.0  # quiet this long before FL is asked to save: saving holds FL up
CHANNEL = ("name", "color", "mixer", "volume", "pan", "muted")
STRIP = ("name", "color", "volume", "pan", "muted", "solo", "effects")

Row = dict[str, Any]


def ids_of(song: model.Project, facts: F.Facts, numbers: list[str] | None = None) -> Row:
    """Which of the song's patterns and automations are which in the file just written."""
    numbers = numbers or [str(i + 1) for i in range(len(song.patterns))]
    autos = {a.name: a.id for a in song.all_automation()}
    return {
        "patterns": {n: p.id for n, p in zip(numbers, song.patterns, strict=False)},
        "autos": {
            str(c["id"]): autos[c["name"]]
            for c in facts["channels"]
            if c["kind"] == B.AUTOMATION and c["name"] in autos
        },
        "arrs": {
            str(b["id"]): a.id
            for a, b in zip(song.arrangements, facts["arrangements"], strict=False)
        },
    }


def tiles_of(song: model.Project, facts: F.Facts, ids: Row) -> dict[str, dict[str, str]]:
    """Per arrangement: FL's playlist items -> the song's clips."""
    numbers = {pid: n for n, pid in ids["patterns"].items()}
    ours = {a.id: a for a in song.every()}
    out: dict[str, dict[str, str]] = {}
    for b in facts["arrangements"]:
        arr = ours.get(ids["arrs"].get(str(b["id"]), ""))
        if arr is not None:
            here = {_key(c) for c in b["clips"] if c[0] == "p"}
            tiles = _tiles(song, arr.clips, numbers)
            out[arr.id] = {"|".join(map(str, k)): v for k, v in tiles.items() if k in here}
    return out


# ── one state of FL to the next ────────────────────────────────────────────


def _colour(v: Any) -> str:
    return f"#{int(v) & 0xFFFFFF:06x}"


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return abs(a - b) < 0.002
    return a == b


def _tiles(
    song: model.Project, clips: list[model.Clip], numbers: dict[str, str]
) -> dict[tuple[Any, ...], str]:
    """FL's playlist items for these clips, as the writer lays them out -> clip id."""
    out: dict[tuple[Any, ...], str] = {}
    for c in clips:
        pat, n = song.pattern(c.pattern), numbers.get(c.pattern)
        if pat is None or n is None:
            continue
        at, end, offset = c.start, c.start + c.bars, c.offset % pat.bars
        while at < end - 1e-6:
            size = min(pat.bars - offset, end - at)
            out[(int(n), c.lane, round(at, 2), round(size, 2), round(offset, 2))] = c.id
            at, offset = at + size, 0.0
    return out


def _key(c: list[Any]) -> tuple[Any, ...]:
    return (c[1], c[2], round(c[3], 2), round(c[4], 2), round(c[5], 2))


def _set_notes(pat: model.Pattern, key: str, notes: list[list[float]]) -> None:
    """One channel's notes in one pattern. They stay steps when they still are steps."""
    stepped = key in pat.rows and key not in pat.roll
    pat.rows.pop(key, None)
    pat.notes.pop(key, None)
    pat.roll.pop(key, None)
    if not notes:
        return
    end = max(n[0] for n in notes)
    while pat.bars * 16 <= end and pat.bars < model.MAX_PATTERN:
        pat.bars += 1
    on_grid = all(abs(n[0] - round(n[0])) < 0.02 for n in notes)
    single = len({round(n[0]) for n in notes}) == len(notes)
    short = all(n[1] <= (1.02 if stepped else 0.02) for n in notes)  # FL's own steps have no length
    if on_grid and single and short:
        row, pitch = [0] * pat.steps(), [0] * pat.steps()
        for start, _length, note, velocity in notes:
            row[round(start)] = max(1, int(velocity))
            pitch[round(start)] = 0 if note == model.ROOT else int(note)
        pat.rows[key] = row
        if any(pitch):
            pat.notes[key] = pitch
        return
    pat.roll[key] = [
        (n[0], max(n[1], 0.05) if n[1] else 1.0, int(n[2]), max(1, int(n[3]))) for n in notes
    ]


def _channels(song: model.Project, old: F.Facts, new: F.Facts, what: list[str]) -> None:
    was = {c["id"]: (i, c) for i, c in enumerate(old["channels"])}
    now = {c["id"]: (i, c) for i, c in enumerate(new["channels"])}
    moved = {str(i): str(now[cid][0]) for cid, (i, _c) in was.items() if cid in now}
    if moved != {k: k for k in moved} or len(moved) != len(was):
        for pat in song.patterns:
            for part in (pat.rows, pat.notes, pat.roll):
                rest = {moved[k]: v for k, v in part.items() if k in moved}  # pyright: ignore
                part.clear()  # pyright: ignore[reportUnknownMemberType]
                part.update(rest)  # pyright: ignore
        for holder in (song, *song.arrangements):
            kept: list[model.Automation] = []
            for a in holder.automation:
                if a.target.on == "channel":
                    if str(a.target.index) not in moved:
                        continue
                    a.target.index = int(moved[str(a.target.index)])
                kept.append(a)
            holder.automation = kept
        rack: dict[int, model.Instrument] = {}
        for i, ins in enumerate(song.rack):
            to = moved.get(str(i))
            if to is not None:
                rack[int(to)] = ins
            elif i >= len(was):  # made here, not in FL yet
                rack[len(now) + i] = ins
        song.rack = [rack[i] for i in sorted(rack)]
        what.append("Channels")
    own = {c["id"] for c in new["channels"] if c["kind"] != B.AUTOMATION}
    last = max([i for cid, (i, _c) in now.items() if cid in own], default=-1)
    for cid, (i, c) in now.items():
        if cid in was:
            before = was[cid][1]
            if i >= len(song.rack):
                continue
            ins = song.rack[i]
            changed = False
            for field in ("name", "color", "insert", "volume", "pan"):
                if not _same(before[field], c[field]) and (c[field] or field != "color"):
                    setattr(ins, field, c[field])
                    changed = True
            state = c.get("state")
            if state and state != before.get("state"):  # one of our own, turned in FL
                ins.sound, ins.knobs, ins.fresh = suite.sound_of(state), dict(state[2]), False
                changed = True
            elif (before["sample"], before["plugin"]) != (c["sample"], c["plugin"]):
                # what FL loaded there itself: the file keeps it, we keep the name of the sample
                ins.sound, ins.source, ins.pitch, ins.fresh = c["sample"], "", 0, False
                changed = True
            if changed:
                what.append(ins.name)
    for cid, (i, c) in now.items():  # in rack order; automation is only listed between channels
        if i > last or (cid in was and i < len(song.rack)):
            continue
        row = model.Instrument(
            name=c["name"] or f"Channel {i + 1}", sound=c["sample"], color=c["color"],
            insert=c["insert"], volume=c["volume"], pan=c["pan"], fresh=False,
        )  # fmt: skip
        if state := c.get("state"):
            row.sound, row.knobs = suite.sound_of(state), dict(state[2])
        song.rack.insert(min(i, len(song.rack)), row)
        if cid not in was:
            what.append(row.name)


def _patterns(song: model.Project, old: F.Facts, new: F.Facts, ids: Row, what: list[str]) -> None:
    index = {str(c["id"]): str(i) for i, c in enumerate(new["channels"])}
    names: dict[str, str] = ids["patterns"]
    for n in {*old["patterns"], *new["patterns"]}:
        a, b = old["patterns"].get(n), new["patterns"].get(n)
        pat = song.pattern(names[n]) if n in names else None
        if b is None or b["name"] == B.LIVE_PATTERN:
            if b is None and pat is not None:
                song.patterns.remove(pat)
                for holder in (song, *song.arrangements):
                    holder.clips = [c for c in holder.clips if c.pattern != pat.id]
                what.append(pat.name)
            continue
        if a is None or (pat is None and n not in names):
            if a is None and not b["notes"] and not b["name"]:
                continue  # FL lists a pattern as soon as it's looked at
            if a == b:
                continue
            pat = model.Pattern(
                id=new_id("p"), name=b["name"] or f"Pattern {n}",
                color=b["color"] or COLORS[int(n) % len(COLORS)], bars=1,
            )  # fmt: skip
            song.patterns.append(pat)
            names[n] = pat.id
            a = {"name": b["name"], "color": b["color"], "notes": {}}
            what.append(pat.name)
        if pat is None:
            continue  # deleted here already
        changed = False
        if a["name"] != b["name"]:
            pat.name, changed = b["name"] or f"Pattern {n}", True
        if a["color"] != b["color"] and b["color"]:
            pat.color, changed = b["color"], True
        for chan in {*a["notes"], *b["notes"]}:
            if a["notes"].get(chan) != b["notes"].get(chan) and chan in index:
                _set_notes(pat, index[chan], b["notes"].get(chan, []))
                changed = True
        if changed:
            what.append(pat.name)


def as_written(old: F.Facts, new: F.Facts) -> F.Facts:
    """`new` without the clips FL only measured again. In files from before 0.9.6 a clip followed
    FL's own idea of its pattern's length (see `facts.reach`), so saving alone made clips longer
    or shorter, and that isn't something anybody did."""

    def reach(facts: F.Facts) -> dict[int, int]:
        return {
            int(n): F.reach((x[0] + x[1]) / 16 for notes in p["notes"].values() for x in notes)
            for n, p in facts["patterns"].items()
        }

    was, now = reach(old), reach(new)
    before = {a["id"]: a["clips"] for a in old["arrangements"]}
    arrs: list[Row] = []
    for a in new["arrangements"]:
        there = {(c[0], c[1], c[2], c[3], c[5]): c[4] for c in before.get(a["id"], [])}
        clips: list[list[Any]] = []
        for c in a["clips"]:
            bars = there.get((c[0], c[1], c[2], c[3], c[5]), c[4])
            size = now.get(c[1])
            if c[0] == "p" and bars != c[4] == size == was.get(c[1]) and not c[5]:
                c = [*c[:4], bars, *c[5:]]
            clips.append(c)
        arrs.append({**a, "clips": sorted(clips)})
    return F.view({**new, "arrangements": arrs}, new["arrangement"])


def _clips(song: model.Project, old: F.Facts, new: F.Facts, ids: Row, what: list[str]) -> None:
    names: dict[str, str] = ids["patterns"]
    was = [c for c in old["clips"] if c[0] == "p"]
    now = [c for c in new["clips"] if c[0] == "p"]
    if sorted(map(tuple, was)) != sorted(map(tuple, now)):  # pyright: ignore
        owner = {tuple(k.split("|")): v for k, v in ids["tiles"].get(song.arrangement, {}).items()}
        a, b = {_key(c): c for c in was}, {_key(c): c for c in now}
        touched = {owner.get(tuple(map(str, k))) for k in a if k not in b or a[k][6] != b[k][6]} - {
            None
        }
        free = {c.id: c for c in song.clips if c.id in touched}
        keep = [c for k, c in b.items() if k in a and owner.get(tuple(map(str, k))) in touched]
        fresh = [c for k, c in b.items() if k not in a]
        song.clips = [c for c in song.clips if c.id not in touched]
        runs: list[model.Clip] = []
        for _p, n, lane, start, bars, offset, mute in sorted([*keep, *fresh]):
            pat = song.pattern(names.get(str(n), ""))
            if pat is None:
                continue
            last = next(
                (
                    r for r in runs
                    if r.pattern == pat.id and r.lane == lane and r.mute == mute
                    and abs(r.start + r.bars - start) < 0.01 and offset == 0
                    and abs((r.bars + r.offset) % pat.bars) < 0.01
                ), None,
            )  # fmt: skip
            if last is not None:
                last.bars = round(last.bars + bars, 4)
                continue
            runs.append(
                model.Clip(
                    id="", pattern=pat.id, lane=min(lane, 499), start=start, bars=bars,
                    offset=offset, mute=mute,
                )
            )  # fmt: skip
        for run in runs:  # a moved clip is still the same clip
            same = next(
                (c for c in free.values() if c.pattern == run.pattern and c.bars == run.bars),
                next((c for c in free.values() if c.pattern == run.pattern), None),
            )
            run.id = free.pop(same.id).id if same is not None else new_id("c")
        song.clips += runs
        what.append("Playlist")
    _tracks(song, old, new, what)


def _tracks(song: model.Project, old: F.Facts, new: F.Facts, what: list[str]) -> None:
    high = max([c[2] for c in new["clips"]], default=0) + 1
    for i in range(len(song.lanes), min(500, max(high, len(new["tracks"])))):
        song.lanes.append(model.Lane(name=f"Track {i + 1}"))
    blank = {"name": "", "on": True}
    off = model.silent_lanes(song.lanes)
    for i in range(min(len(song.lanes), max(len(old["tracks"]), len(new["tracks"])))):
        a = old["tracks"][i] if i < len(old["tracks"]) else blank
        b = new["tracks"][i] if i < len(new["tracks"]) else blank
        if a["name"] != b["name"]:
            song.lanes[i].name = b["name"] or f"Track {i + 1}"
            what.append(song.lanes[i].name)
        if a["on"] != b["on"] and b["on"] == (i in off):  # not just our own solo coming back
            for j, lane in enumerate(song.lanes):  # what our solo hid stays hidden in FL
                lane.mute, lane.solo = j in off, False
            off = off ^ {i}
            song.lanes[i].mute = not b["on"]
            what.append(song.lanes[i].name)


def _automation(song: model.Project, old: F.Facts, new: F.Facts, ids: Row, what: list[str]) -> None:
    was = {str(c["id"]): c for c in old["channels"] if c["kind"] == B.AUTOMATION}
    now = {str(c["id"]): c for c in new["channels"] if c["kind"] == B.AUTOMATION}

    def spots(facts: F.Facts, cid: str) -> list[Any]:
        return [c[2:] for c in facts["clips"] if c[0] == "c" and str(c[1]) == cid]

    for cid, aid in dict(ids["autos"]).items():
        a = next((x for x in song.automation if x.id == aid), None)
        if a is None or cid not in was:
            continue
        there = spots(new, cid) if cid in now else []
        if not there and spots(old, cid):
            song.automation.remove(a)
            if any(spots(F.view(new, x["id"]), cid) for x in new["arrangements"]):
                del ids["autos"][cid]  # it moved to another arrangement: FL's own from now on
            what.append(a.name)
            continue
        if cid not in now:
            continue
        changed = False
        if was[cid]["name"] != now[cid]["name"]:
            a.name, changed = now[cid]["name"], True
        points = now[cid]["points"]
        if was[cid]["points"] != points and len(points) >= 2:
            a.points = [(p[0], p[1], max(-1.0, min(1.0, p[2]))) for p in points]
            changed = True
        if spots(old, cid) != there and there:
            lane, start, bars, _offset, mute = there[0]
            a.lane, a.start, a.bars, a.mute, changed = lane, start, bars, mute, True
        if changed:
            what.append(a.name)


def outside(song: model.Project, facts: F.Facts, ids: Row) -> list[model.Outside]:
    """What's on FL's playlist that this song doesn't hold: audio clips, FL's own automation."""
    here = {a.id for a in song.automation}
    ours = {cid for cid, aid in ids["autos"].items() if aid in here}
    chans = {c["id"]: c for c in facts["channels"]}
    out: list[model.Outside] = []
    for kind, number, lane, start, bars, offset, mute in facts["clips"]:
        c = chans.get(number)
        if kind != "c" or c is None or str(number) in ours or bars <= 0:
            continue
        out.append(
            model.Outside(name=c["name"], color=c["color"], lane=lane, start=start, bars=bars,
                          mute=mute, automation=c["kind"] == B.AUTOMATION,
                          sound="" if c["kind"] == B.AUTOMATION else c["sample"],
                          offset=max(0.0, offset), volume=max(0.0, min(1.0, c["volume"])),
                          pan=max(-1.0, min(1.0, c["pan"])), insert=c["insert"])
        )  # fmt: skip
    return out[:400]


def _soloed(song: model.Project) -> bool:
    return any(s.solo for s in song.mixer.values())


def _mixer(song: model.Project, old: F.Facts, new: F.Facts, what: list[str]) -> None:
    for i, b in new["inserts"].items():
        a = old["inserts"].get(i)
        if a is None or all(a[k] == b[k] for k in b if k in a and k != "marks"):
            continue  # `marks`: a knob, see `turned`
        s = song.mixer.setdefault(i, model.Strip(fresh=False))
        if a.get("muted", b["muted"]) != b["muted"] and not _soloed(song):
            s.mute = b["muted"]
        for field in ("name", "color", "volume", "pan"):
            if not _same(a[field], b[field]) and (b[field] or field in ("volume", "pan")):
                setattr(s, field, b[field])
        for slot in {*a["effects"], *b["effects"]}:
            if a["effects"].get(slot) != b["effects"].get(slot):
                s.effects.pop(slot, None)  # FL's own now: its name comes from FL
                if made := natives.made_in_fl(str(b["effects"].get(slot) or "")):
                    s.effects[slot] = made  # one we know: its knobs come next, see `turned`
        for slot, (mix, on) in b.get("mix", {}).items():
            fx = s.effects.get(slot)
            if fx and [mix, on] != a.get("mix", {}).get(slot, [mix, on]):
                fx.mix, fx.on = mix, on
        for slot, state in b.get("states", {}).items():
            if state != a.get("states", {}).get(slot):
                was = s.effects.get(slot)
                s.effects[slot] = model.Effect(
                    name=suite.plugins()[state[0]]["name"], preset=suite.sound_of(state),
                    knobs=dict(state[2]), mix=was.mix if was else 1.0, on=was.on if was else True,
                    fresh=False,
                )  # fmt: skip
        what.append(b["name"] or ("Master" if i == "0" else f"Insert {i}"))


def turned(old: F.Facts, new: F.Facts) -> list[str]:
    """Where a plugin's settings aren't what they were: "fx:3:0", "ch:2"."""
    out: list[str] = []
    for i, b in new["inserts"].items():
        a = old["inserts"].get(i, {}).get("marks")
        if a is not None:
            out += [f"fx:{i}:{n}" for n, v in b.get("marks", {}).items() if a.get(n) != v]
    was = {c["id"]: c.get("mark") for c in old["channels"]}
    for i, c in enumerate(new["channels"]):
        if was.get(c["id"]) is not None and c.get("mark") != was[c["id"]]:
            out.append(f"ch:{i}")
    return out


def _arrangements(
    song: model.Project, old: F.Facts, new: F.Facts, ids: Row, what: list[str]
) -> None:
    """Each of FL's arrangements in turn: what's on it, its name, and which one is open."""
    was = {a["id"]: a for a in old["arrangements"]}
    now = {a["id"]: a for a in new["arrangements"]}
    names: dict[str, str] = ids["arrs"]
    shown = song.arrangement
    for aid, b in now.items():
        a, ours = was.get(aid), names.get(str(aid))
        if a is None:  # made in FL
            ours = new_id("arr")
            row = model.Arrangement(id=ours, name=b["name"][:60] or "Arrangement")
            song.arrangements.append(row)
            names[str(aid)] = ours
            what.append(row.name)
        row = next((x for x in song.arrangements if x.id == ours), None)
        if row is None or ours is None:
            continue  # deleted here, FL doesn't know yet
        if a is not None and a["name"] and a["name"] != b["name"] and b["name"]:
            row.name = b["name"][:60]
            what.append(row.name)
        song.show(ours)
        one, two = F.view(old, aid), F.view(new, aid)
        _automation(song, one, two, ids, what)
        _clips(song, one, two, ids, what)
        extra = outside(song, two, ids)
        if extra != song.outside:
            song.outside = extra
            what.append("Playlist")
        if (a or {}).get("marks", []) != b["marks"]:
            end = max(song.length(), 1)
            ends = [m[0] for m in b["marks"][1:]] + [end]
            song.sections = [
                model.Section(name=name[:40] or "Part", start=at, bars=max(1.0, to - at))
                for (at, name), to in zip(b["marks"], ends, strict=True) if at < model.MAX_BARS
            ]  # fmt: skip
            what.append("Sections")
    for aid in was.keys() - now.keys():
        ours = names.pop(str(aid), None)
        gone = next((x for x in song.arrangements if x.id == ours), None)
        if gone is None or len(song.arrangements) < 2:
            continue
        rest = next(x.id for x in song.arrangements if x is not gone)
        if song.arrangement == gone.id:
            song.show(rest)
        song.arrangements = [x for x in song.arrangements if x.id != gone.id]
        what.append(gone.name)
    if old["arrangement"] != new["arrangement"]:
        shown = names.get(str(new["arrangement"]), shown)
        what.extend(x.name for x in song.arrangements if x.id == shown)
    if any(x.id == shown for x in song.arrangements):
        song.show(shown)


def merge(
    song: model.Project, old: F.Facts, new: F.Facts, ids: Row
) -> tuple[model.Project, Row, list[str]]:
    """`song` with what changed in FL between `old` and `new`, and the names of what did."""
    song = song.model_copy(deep=True)
    ids = {**ids, **{k: dict(ids[k]) for k in ("patterns", "autos", "arrs", "tiles")}}
    what: list[str] = []
    if abs(old["tempo"] - new["tempo"]) > 0.001:
        song.tempo = max(10.0, min(522.0, new["tempo"]))
        what.append("Tempo")
    _channels(song, old, new, what)
    _patterns(song, old, new, ids, what)
    _mixer(song, old, new, what)
    _arrangements(song, old, new, ids, what)
    ids["tiles"] = tiles_of(song, new, ids)
    return model.Project.model_validate(song.model_dump()), ids, list(dict.fromkeys(what))


# ── watching FL ────────────────────────────────────────────────────────────


def hands_off() -> float:
    """Seconds since the mouse or keyboard was last used; 0 while a mouse button is held."""
    if sys.platform != "win32":
        return 60.0
    import ctypes
    from ctypes import wintypes

    class Last(ctypes.Structure):
        _fields_ = (("size", wintypes.UINT), ("time", wintypes.DWORD))

    user = ctypes.WinDLL("user32")
    if any(user.GetAsyncKeyState(button) & 0x8000 for button in (1, 2, 4)):
        return 0.0
    last = Last(ctypes.sizeof(Last), 0)
    user.GetLastInputInfo(ctypes.byref(last))
    return ((ctypes.WinDLL("kernel32").GetTickCount() - last.time) & 0xFFFFFFFF) / 1000


def put_back(before: model.Project, after: model.Project) -> bool:
    """Clips and automation that went missing between the two return. True when any did."""
    lists = [(before, after)]
    there = {a.id: a for a in after.arrangements}
    lists += [(a, there[a.id]) for a in before.arrangements if a.id in there]  # type: ignore[list-item]
    found = False
    for was, now in lists:
        for kind in ("clips", "automation"):
            have: list[Any] = getattr(now, kind)
            ids = {x.id for x in have}
            lost = [x for x in getattr(was, kind) if x.id not in ids]
            have.extend(x.model_copy(deep=True) for x in lost)
            found = found or bool(lost)
    return found


class Mirror:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.file = studio.path.with_name("fl-state.json")  # FL's state when last in step
        self.touched = 0.0  # when the Studio itself last sent FL something
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.RLock()
        self._live: Row | None = None
        self._live_of = ""
        self._looked = 0.0  # when `_live` was read
        self._rev = 0  # FL's own count of changes at that moment
        self._changed: int | None = None  # FL has unsaved changes. None: ask
        self._short = True  # FL's script can answer in a few words
        self._news: list[Any] = []
        self._synced: dict[str, str] = {}  # what the window's button was last told
        self.loads = 0  # how many projects FL has opened, as last seen
        self._front = True  # FL's window was in front at the last look
        self._wake = threading.Event()
        self._ended = 0.0  # when the last look was done
        self._since: float | None = None  # FL has had unsaved changes since
        self._next = 0.0
        self._told = ""
        self._mtime = 0
        self._knobs: list[str] = []  # where FL's file says knobs were turned
        self._unsure = False  # found out of step at the start: take FL's changes, delete nothing

    # ── the last state both agreed on ─────────────────────────────────────

    def remember(self, song: model.Project, path: Path, facts: F.Facts, ids: Row) -> None:
        with self._lock:
            self._keep(path, facts, {**ids, "tiles": tiles_of(song, facts, ids)})

    def wrote(self, song: model.Project, path: Path, data: bytes) -> None:
        """This song was just written to `path`: that's where both are in step."""
        facts = F.parse(data)
        self.remember(song, path, facts, ids_of(song, facts))

    def moved(self, old: Path, new: Path) -> None:
        """FL has `new` open: what both agreed on last is measured against that file from now."""
        with self._lock:
            last = self._last(old)
            if last:
                # While we were watching, FL saved a new version: all of it is its doing. On the
                # first look it isn't known which of the two is newer.
                self._unsure = self._mtime == 0
                self._keep(new, last["facts"], last["ids"])
                self._mtime = 0  # and it has to be read

    def brought(self, song: model.Project, path: Path, facts: F.Facts) -> model.Project:
        """A project of the user's own, as it was when it was read."""
        numbers = [
            n for n, p in facts["patterns"].items() if p["notes"] and p["name"] != B.LIVE_PATTERN
        ]
        ids: Row = {
            "patterns": dict(zip(numbers, [p.id for p in song.patterns], strict=False)),
            "autos": {},
            "arrs": {
                str(b["id"]): a.id
                for a, b in zip(song.arrangements, facts["arrangements"], strict=True)
            },
        }
        shown = song.arrangement
        for b in facts["arrangements"]:
            song.show(ids["arrs"][str(b["id"])])
            there = F.view(facts, b["id"])
            _tracks(song, {**there, "tracks": []}, there, [])
            song.outside = outside(song, there, ids)
        song.show(shown)
        self.remember(song, path, facts, ids)
        return song

    def dropped(self, song: model.Project) -> set[int]:
        """Automation that was deleted here and is still in FL's copy."""
        path = self.path()
        last = self._last(path) if path else None
        here = {a.id for a in song.all_automation()}
        return (
            {int(n) for n, aid in last["ids"]["autos"].items() if aid not in here}
            if last
            else set()
        )

    def arrangements(self, song: model.Project) -> dict[str, int] | None:
        """Which of FL's arrangements is which of the song's, when that's known."""
        path = self.path()
        last = self._last(path) if path else None
        if last is None:
            return None
        here = {a.id for a in song.arrangements}
        return {aid: int(n) for n, aid in last["ids"]["arrs"].items() if aid in here}

    def number(self, pid: str) -> int | None:
        """FL's number for one of the song's patterns, when that's known."""
        path = self.path()
        last = self._last(path) if path else None
        there: dict[str, str] = last["ids"]["patterns"] if last else {}
        return next((int(n) for n, i in there.items() if i == pid), None)

    def named(self, number: int) -> str | None:
        """The song's pattern with that number in FL."""
        path = self.path()
        last = self._last(path) if path else None
        pid = last["ids"]["patterns"].get(str(number)) if last else None
        return pid if pid and self.studio.project.pattern(pid) else None

    def _keep(self, path: Path, facts: F.Facts, ids: Row) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        doc = {"path": str(path), "facts": facts, "ids": ids}
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        tmp.replace(self.file)
        with contextlib.suppress(OSError):
            self._mtime = path.stat().st_mtime_ns

    def _last(self, path: Path) -> Row | None:
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads(self.file.read_text(encoding="utf-8"))
            if Path(doc["path"]) == path:
                return self._upgraded(doc)
        return None

    def _upgraded(self, doc: Row) -> Row:
        """Notes from before songs had more than one arrangement."""
        facts, ids = doc["facts"], doc["ids"]
        if "arrs" not in ids:
            arr = {k: facts[k] for k in ("clips", "tracks")}
            facts.update(arrangement=0, arrangements=[{"id": 0, "name": "", "marks": [], **arr}])
            now = self.studio.project.arrangements[0].id
            ids.update(arrs={"0": now}, tiles={now: ids.get("tiles", {})})
        return doc

    # ── from the project file ─────────────────────────────────────────────

    def path(self) -> Path | None:
        """The file this song and FL share: ours, or the project it was brought in from."""
        p = self.studio.project
        for name in (p.linked, p.base):
            if name and Path(name).is_file():
                return Path(name)
        return None

    def take(self) -> list[str]:
        """Read the shared file and bring in what FL changed since last time."""
        studio = self.studio
        with studio.lock, self._lock:
            path = self.path()  # in here: a new file may just have been written
            if path is None:
                return []
            mtime = path.stat().st_mtime_ns
            new = F.load(path)
            last = self._last(path)
            if last is None:  # from before this was kept: start from here
                song = studio.project
                if song.linked:
                    self.remember(song, path, new, ids_of(song, new))
                return []
            new = as_written(last["facts"], new)
            if new == last["facts"]:
                self._mtime = mtime
                return []
            was_current = not studio.files.stale()
            done = studio.hand.saved(mtime / 1e9)
            seen = studio.hand.without_ours(last["facts"], new, last["ids"])
            song, ids, what = merge(studio.project, last["facts"], seen, last["ids"])
            # nobody clears a whole playlist in FL while they work here: that's an FL that opened
            # something else, or saved before it had the song. The clips stay
            wiped = bool(studio.project.clips) and not song.clips
            if self._unsure or wiped:
                self._unsure = False
                if put_back(studio.project, song):
                    was_current = False  # FL lacks those: it gets them with the next build
            self._keep(path, new, ids)
            self._mtime = mtime
            self._knobs += turned(last["facts"], new)
            if was_current and song.linked:
                if done:  # the file has all of it
                    song.built = studio.files.fingerprint(song)
                else:
                    studio.hand.agreed(song)
            if not what:
                if song.built != studio.project.built:
                    studio.project.built = song.built
                    model.save(studio.project, studio.path)
                return []
            studio.adopt(song)
        studio.player.refresh()
        self._say(what)
        return what

    def pull(self) -> None:
        """Before the project is written again: nothing made in FL may be lost."""
        files, engine = self.studio.files, self.studio.engine
        path = self.path()
        if path is None or engine.fake or not engine.live:
            return
        if self.studio.project.linked and files.ours():
            path = files.newest(path)
            files.save_in_fl(path)
            path = self.path() or path
        if path.stat().st_mtime_ns != self._mtime:
            self.take()
        if self._knobs and files.ours():  # a plugin that is written again keeps them
            some, self._knobs = self._knobs, []
            self.studio.natives.listen(some, busy=True)

    def _say(self, what: list[str]) -> None:
        names = what[:3]
        more = f" and {len(what) - 3} more" if len(what) > 3 else ""
        text = f"From FL: {', '.join(names)}{more}" if what else ""
        self.studio.engine.emit("studio", {"event": "fl", "what": what, "text": text})

    # ── live ──────────────────────────────────────────────────────────────

    def _look(self, full: bool = True) -> Row | None:
        """What FL's scripts can see of the project. Unless `full`, FL only answers in a few words
        when nothing changed since the last look."""
        raw = self.studio.engine.raw
        ask: Row = {"playlist": min(60, len(self.studio.project.lanes)), "count": self._count()}
        if self._short:
            last = self._live
            ask["seen"] = 0 if full or last is None else self._rev
            try:
                seen: Row = raw("project.look", ask) or {}
            except Exception as e:
                if getattr(e, "code", "") != "unsupported":
                    raise
                self._short = False  # FL still runs a script from before 0.10.0
                return self._look(full)
            loads = int(seen.get("loads") or 0)
            if loads != self.loads:  # opened again: FL has what the file has
                self.loads = loads
                self.studio.hand.forget()
            self._changed = int(seen.get("changed") or 0)
            self._rev = int(seen.get("rev") or 0)
            if "channels" not in seen:
                now = {k: seen[k] for k in ("tempo", "playing", "loop")}
                return {**(last or {}), **now}
            strips: list[Row] = seen["strips"]
        else:
            got: Row = raw("project.snapshot", {**ask, "mixer": 0}) or {}
            seen = {**got, **got["state"]}
            strips = raw("mixer.strips", {"count": ask["count"]}) or []
            self._changed = None
        return {
            "tempo": seen.get("tempo"),
            "playing": seen.get("playing"),
            "loop": seen.get("loop"),
            "channels": [{k: c.get(k) for k in CHANNEL} for c in seen["channels"]],
            "strips": {str(s["index"]): {k: s.get(k) for k in STRIP} for s in strips},
            "patterns": {
                str(p["index"]): {"name": p["name"], "color": p["color"]} for p in seen["patterns"]
            },
            "tracks": {str(t["index"]): t["name"] for t in seen["playlist"]},
        }

    def _count(self) -> int:
        p = self.studio.project
        used = [*(int(k) for k in p.mixer), *(r.insert or 0 for r in p.rack), 14]
        return min(127, max(used) + 2)

    def live(self, *, mine: bool, full: bool = True) -> list[str]:
        """Compare what FL's scripts can see with the last look. `mine`: FL has this song."""
        now = self._look(full)
        self.studio.turns.heard(now or {})  # in case FL didn't say it by itself
        song = self.studio.project
        of = song.linked or song.base or song.name
        before, self._live = self._live, now
        since, self._looked = self._looked, time.monotonic()
        if now is None or before is None or self._live_of != of:
            self._live_of = of
            return []
        self._mode(before, now, since)
        same = {
            k: before[k] == now[k] for k in ("tempo", "channels", "strips", "patterns", "tracks")
        }
        if all(same.values()):
            return []
        if time.monotonic() - self.touched < 1.2:  # a fader held here: FL is only following
            self._live, self._rev = before, 0  # and the next look brings all of it again
            return []
        what: list[str] = []
        if mine:
            with self.studio.lock:
                current = not self.studio.files.stale()
                song = self.studio.project.model_copy(deep=True)
                self._apply(song, before, now, what)
                if song != self.studio.project:
                    if current and song.linked:  # in FL's memory; its file says so once saved
                        self.studio.hand.agreed(song)
                    self.studio.adopt(song)
        self._say(what)
        return what

    def _mode(self, before: Row, now: Row, since: float) -> None:
        """FL's own pattern/song switch was clicked. Our player flips it too: that says nothing."""
        player = self.studio.player
        if before["loop"] != now["loop"] and not player.playing and player.moved < since:
            self.studio.engine.emit("studio", {"event": "mode", "mode": now["loop"]})

    def _apply(self, song: model.Project, before: Row, now: Row, what: list[str]) -> None:
        if before["tempo"] != now["tempo"] and now["tempo"]:
            song.tempo = max(10.0, min(522.0, float(now["tempo"])))
            what.append("Tempo")
        if len(before["channels"]) == len(now["channels"]):
            for ins, a, b in zip(song.rack, before["channels"], now["channels"], strict=False):
                for field, name in (
                    ("name", "name"), ("color", "color"), ("mixer", "insert"),
                    ("volume", "volume"), ("pan", "pan"),
                ):  # fmt: skip
                    if a[field] != b[field] and b[field] is not None:
                        setattr(ins, name, _colour(b[field]) if field == "color" else b[field])
                if a != b:
                    what.append(str(b["name"]))
        for i, b in now["strips"].items():
            a = before["strips"].get(i)
            if a is None or a == b:
                continue
            s = song.mixer.setdefault(i, model.Strip(fresh=False))
            for field in ("name", "color", "volume", "pan"):
                if a[field] != b[field] and b[field] is not None:
                    setattr(s, field, _colour(b[field]) if field == "color" else b[field])
            if a["muted"] != b["muted"] and b["muted"] is not None and not _soloed(song):
                s.mute = b["muted"]
            what.append(str(b["name"]))
        for n, name in now["tracks"].items():
            if before["tracks"].get(n, name) != name and int(n) <= len(song.lanes):
                song.lanes[int(n) - 1].name = name or f"Track {n}"
                what.append(song.lanes[int(n) - 1].name)
        path = self.path()
        last = self._last(path) if path else None
        names: dict[str, str] = last["ids"]["patterns"] if last else {}
        for n, b in now["patterns"].items():
            a, pat = before["patterns"].get(n), song.pattern(names.get(n, ""))
            if a is None or a == b or pat is None:
                continue
            pat.name = b["name"] or pat.name
            if a["color"] != b["color"]:
                pat.color = _colour(b["color"])
            what.append(pat.name)

    # ── the loop ──────────────────────────────────────────────────────────

    def start(self) -> None:
        if self._thread is None:
            self.studio.engine.on_event(self.heard)
            self._thread = threading.Thread(target=self._run, name="fl-mirror", daemon=True)
            self._thread.start()

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def heard(self, name: str, event: Row) -> None:
        """FL said something changed: look now, not at the next round."""
        if name in ("ready", "linked", "fl_started"):
            self._short = True  # maybe another script than before
        if name != "state":
            return
        state: Row = event.get("data") or {}
        self.studio.turns.heard(state)
        news = [state.get(k) for k in ("rev", "loop", "playing", "tempo", "counts")]
        if news != self._news:
            self._news = news
            self._wake.set()

    def _rest(self) -> None:
        """Until it's worth looking again. FL says when something changes; it doesn't say
        everything, so it's also looked at now and then."""
        if not self.studio.engine.live:
            self._stop.wait(1.0)
            return
        calm = self._changed == 0 and time.monotonic() - self.touched > 5
        if self._wake.wait(rules.CALM if calm else rules.BUSY):
            self._stop.wait(max(rules.GATHER, self._ended + rules.APART - time.monotonic()))
            self._wake.clear()

    def _run(self) -> None:
        swept = 0.0
        while not self._stop.is_set():
            self._rest()
            if self._stop.is_set():
                return
            full = time.monotonic() - swept > rules.SWEEP
            swept = time.monotonic() if full else swept
            try:
                self.step(full=full)
            except Exception as e:  # FL busy, loading or closing: look again in a moment
                log.debug("mirror: %s", e)
                self._stop.wait(1.0)
            self._ended = time.monotonic()
            self.tell_sync()

    def step(self, *, full: bool = True) -> None:
        """One look at FL."""
        studio = self.studio
        if not studio.engine.live:  # FruityLang by itself: a song that is handed over isn't watched
            self._live = None
            return
        files = studio.files
        files.skip_boxes()
        if files.busy or studio.engine.link() is None:
            self._live = None
            if not files.busy and not studio.engine.detect_fl():
                studio.hand.forget()
            return
        song = studio.project
        title = files.title()
        ours = bool(song.linked) and title == song.name
        theirs = not song.linked and bool(song.base) and title == Path(song.base).stem
        player = studio.player
        stepping = player.playing and not player.in_fl and not player.alone
        if not stepping:  # the live player is busy writing steps: nobody else's changes
            self.live(mine=ours or theirs or studio.engine.fake, full=full)
        if studio.engine.fake:
            return
        if not ours and not theirs:
            studio.hand.forget()
            self._other(title)
            return
        self._told = title
        path = self.path()
        if path is None or stepping:
            return
        path = files.newest(path) if ours else path
        if path.stat().st_mtime_ns != self._mtime:  # saved in FL, or the first look
            time.sleep(0.15)
            self.take()
        if ours:
            studio.natives.pay()
            self._ask(path)
            self._catch_up()
        if self._knobs and (player.alone or not player.playing):
            some, self._knobs = self._knobs, []
            studio.natives.listen(some)

    def tell_sync(self) -> None:
        """The window's sync button: said again whenever it's something else."""
        s = self.studio
        try:
            now = s.files.sync_state()
        except Exception as e:  # FL is closing
            log.debug("sync: %s", e)
            return
        if now != self._synced:
            self._synced = now
            s.emit({"event": "sync", **now})

    def _ask(self, path: Path) -> None:
        """Have FL save our file once it has changes and a quiet moment."""
        files, now = self.studio.files, time.monotonic()
        changed = self._changed  # it came along with the look
        if changed is None:
            changed = int(files.info().get("changed") or 0)
        if not changed:  # 2: changed, and FL made a backup
            self._since = None
            return
        if self._since is None:
            self._since = now
        idle = hands_off()
        quiet = SETTLE * (3 if (self._live or {}).get("playing") else 1)
        waited = now - self._since > 15 and idle > 0  # typing elsewhere doesn't hold it up
        if now - self.studio.faces.used < 5:
            return  # a plugin's knobs are being turned: only a save would show that
        if now < self._next or not (idle >= quiet or waited):
            return
        began = time.monotonic()
        saved = files.save_in_fl(path)
        took = time.monotonic() - began
        # a project full of heavy plugins takes long to save: then ask less often
        self._next = time.monotonic() + max(3.0, took * 20) + (0 if saved else 10)
        self._since = None
        if saved:
            self.take()

    def _catch_up(self) -> None:
        """The user went over to FL, and the song here is newer: FL gets it now, not once play is
        pressed there."""
        front, self._front = self._front, self.studio.files.in_front()
        if not self._front or front:
            return
        self.studio.hand.settle()
        if not self.studio.files.stale():
            return
        p = self.studio.player  # FL opening a file doesn't disturb what plays here
        if (p.playing and not p.alone) or time.monotonic() - self.touched < 0.3:
            self._front = False  # look again
            return
        self.studio.files.sync()

    def _other(self, title: str) -> None:
        """FL has a different project open: offer to bring it in, once."""
        if title == self._told or title == self.studio.tryouts.tape.name:
            return
        self._told = title
        path = self.studio.files.current_file() if title else None
        if path is not None:
            self.studio.engine.emit(
                "studio", {"event": "fl_project", "name": path.stem, "path": str(path)}
            )
