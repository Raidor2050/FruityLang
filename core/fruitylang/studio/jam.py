"""Create's own playlist: the sections a song is made of while it is being said.

Each section is one loop (a pattern) played a number of times. "Now the drop" makes the next one
from what is there: a drop has everything, an intro no kick and no bass, a breakdown no drums, so
a song takes shape by naming its parts. "Play it all" plays them one after another; "send it" lays
them out on the real playlist: the drums on one track, each tune on its own, what stays the same
from section to section as one long clip.
"""

from __future__ import annotations

import json
import math
import re
from typing import TYPE_CHECKING, Any

from fruitylang.studio import create, model
from fruitylang.studio.edits import new_id

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

LONG = 8  # bars a new section plays for
MOST = 32  # sections, and times one is repeated
NAMES = {"intro": "Intro", "verse": "Verse", "chorus": "Chorus", "drop": "Drop",
         "build": "Build up", "breakdown": "Breakdown", "bridge": "Bridge", "outro": "Outro",
}  # fmt: skip
LOW = ("sub", "808", "bass")
KINDS = [("sub", "sub"), ("808", "808"), ("bass", "bass"), ("pad", "pad"), ("chord", "chords"),
         ("pluck", "pluck"), ("key", "keys"), ("bell", "bell"), ("string", "strings"),
         ("guitar", "guitar"), ("vocal", "vocal"), ("lead", "lead")]  # fmt: skip


def kind_of(song: model.Project, ch: int, drums: set[int]) -> str:
    name = song.rack[ch].name.lower() if ch < len(song.rack) else ""
    if ch in drums:
        return "kick" if "kick" in name else "drum"
    return next((k for w, k in KINDS if w in name), "")


def tidy(song: model.Project) -> None:
    """Sections whose loop was deleted elsewhere are gone."""
    here = {p.id for p in song.patterns}
    if any(j.pattern not in here for j in song.jam):
        song.jam = [j for j in song.jam if j.pattern in here]


def _letter(song: model.Project) -> str:
    used = {j.name for j in song.jam}
    return next((c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in used), f"{len(used) + 1}")


def _named(song: model.Project, kind: str) -> str:
    if not kind:
        return _letter(song)
    base, used, n = NAMES[kind], {j.name for j in song.jam}, 2
    if base not in used:
        return base
    while f"{base} {n}" in used:
        n += 1
    return f"{base} {n}"


def _times(bars: int) -> int:
    return max(1, math.ceil(LONG / bars))


def join(song: model.Project, pat: model.Pattern, after: str = "", kind: str = "") -> model.Jam:
    """The loop is a section: the one it is, or a new one (after another one, or last)."""
    tidy(song)
    have = next((j for j in song.jam if j.pattern == pat.id), None)
    if have is not None:
        return have
    if len(song.jam) >= MOST:
        raise ValueError(f"{MOST} sections is the most. Send it to the playlist, then go on")
    made = model.Jam(
        id=new_id("j"), name=_named(song, kind), pattern=pat.id, times=_times(pat.bars)
    )
    at = next((i for i, j in enumerate(song.jam) if j.pattern == after), len(song.jam) - 1)
    song.jam.insert(at + 1, made)
    return made


def _has(pat: model.Pattern, ch: int) -> bool:
    return ch in pat.channels()


def copy_part(a: model.Pattern, b: model.Pattern, ch: int) -> None:
    """A channel's part of one loop into another, repeated or cut to its length."""
    key, steps = str(ch), b.steps()
    if key in a.roll:
        size = a.steps()
        b.roll[key] = [
            (n[0] + t, min(n[1], steps - n[0] - t), n[2], n[3])
            for t in range(0, steps, size) for n in a.roll[key] if n[0] + t < steps
        ]  # fmt: skip
    for one, two in ((a.rows, b.rows), (a.notes, b.notes)):
        if key in one:
            row = (list(one[key]) + [0] * a.steps())[: a.steps()]
            two[key] = [row[i % len(row)] for i in range(steps)]


def _drop(pat: model.Pattern, ch: int) -> None:
    for grid in (pat.rows, pat.notes, pat.roll):
        grid.pop(str(ch), None)


def shape(song: model.Project, pat: model.Pattern, kind: str, others: list[model.Pattern]) -> None:
    """What a part of a song usually has: taken away, or for the big ones all brought in."""
    if kind in ("drop", "chorus"):
        for other in others:
            for ch in sorted(other.channels() - pat.channels()):
                copy_part(other, pat, ch)
        return
    drums = create.drum_channels(song, pat)
    of = {ch: kind_of(song, ch, drums) for ch in pat.channels()}
    if kind in ("intro", "build"):
        gone = {c for c, k in of.items() if k == "kick" or k in LOW}
    elif kind in ("breakdown", "bridge"):
        gone = set(of) & drums
    elif kind == "outro":
        gone = {c for c, k in of.items() if c not in drums and k not in LOW}
    elif kind == "verse":
        gone = {c for c, k in of.items() if k == "lead"} if len(of) > 3 else set[int]()
    else:
        gone = set[int]()
    if gone != set(of):  # a section with nothing in it helps nobody
        for ch in gone:
            _drop(pat, ch)


def _find(song: model.Project, body: dict[str, Any]) -> model.Jam:
    """The section meant: by id, by the loop it plays, by its number (-1: the last), by name."""
    for j in song.jam:
        if body.get("section") == j.id or (body.get("pattern") and body["pattern"] == j.pattern):
            return j
    at = int(body.get("number") or 0)
    if at and -len(song.jam) <= at <= len(song.jam):
        return song.jam[at - 1 if at > 0 else at]
    kind = str(body.get("kind") or "")
    found = [j for j in song.jam if kind in NAMES and j.name.startswith(NAMES[kind])]
    if not found:
        raise ValueError("There's no such section yet")
    nth = int(body.get("nth") or 0)
    return found[nth - 1 if 0 < nth <= len(found) else -1]


def _said(song: model.Project, which: dict[str, Any]) -> model.Jam:
    """A section as it was said (mainsay._sec): {"section": "drop", "nth"?, "called"}."""
    letter = str(which.get("section"))
    named = next((j for j in song.jam if len(letter) == 1 and j.name == letter), None)
    if named is not None:
        return named
    try:
        return _find(song, {"kind": which.get("section"), "nth": which.get("nth") or 1})
    except ValueError:
        have = ", ".join(j.name for j in song.jam)
        raise ValueError(
            f"There's no {which.get('called')} in Create" + (f". It has: {have}" if have else "")
        ) from None


def _arranged(song: model.Project, plan: dict[str, Any]) -> model.Jam:
    """Create's sections in another order, or another number of times (mainsay.sections)."""
    how = plan.get("do")
    if how == "swap":
        if len(plan["sections"]) != 2:
            raise ValueError("Say which two: “swap the verse and the drop”")
        one, two = (_said(song, s) for s in plan["sections"])
        a, b = song.jam.index(one), song.jam.index(two)
        if a == b:
            raise ValueError("That's the same section twice")
        song.jam[a], song.jam[b] = two, one
        return one
    j = _said(song, plan["section"])
    if how == "times":
        j.times = max(1, min(MOST, int(plan["times"])))
    elif how == "remove":
        song.jam.remove(j)
        _forget(song, [j.pattern])
    elif how == "move":
        was = song.jam.index(j)
        to: dict[str, Any] = plan.get("to") or {}
        other = _said(song, to) if "section" in to else None
        if other is j:
            raise ValueError("That's the same section")
        song.jam.remove(j)
        if other is not None:
            at = song.jam.index(other) + (to.get("side") == "after")
        else:
            at = was + int(plan["by"]) if "by" in plan else len(song.jam) if to.get("end") else 0
        song.jam.insert(max(0, min(len(song.jam), at)), j)
        if song.jam.index(j) == was:
            raise ValueError(f"{j.name} is there already")
    else:
        raise ValueError("a section can move, swap, play so many times, or go")
    return j


def _new(song: model.Project, body: dict[str, Any]) -> model.Jam:
    """{"from"?: the loop to start from, "kind"?, "empty"?}."""
    kind = str(body.get("kind") or "")
    if kind and kind not in NAMES:
        raise ValueError(f"A section is one of {', '.join(NAMES)}")
    was = song.pattern(str(body.get("from") or ""))
    if was is not None:
        join(song, was)
    others = [p for j in song.jam if (p := song.pattern(j.pattern)) is not None]
    if kind and kind != "verse" and others:  # a drop is made of the fullest one, not of a break
        was = max(others, key=lambda p: (len(p.channels()), p is was))
    made = model.Pattern(
        id=new_id("p"), name=create.free_pattern_name(song), color="#ff8a3d",
        bars=was.bars if was else 2,
    )  # fmt: skip
    if was is not None and not body.get("empty"):
        for ch in was.channels():
            copy_part(was, made, ch)
        shape(song, made, kind, others)
    song.patterns.append(made)
    return join(song, made, str(body.get("from") or ""), kind)


def _part(song: model.Project, body: dict[str, Any]) -> model.Jam:
    """{"section", "channel"}: that part out of the section, or back in from the nearest one."""
    j, ch = _find(song, body), int(body["channel"])
    pat = song.pattern(j.pattern)
    assert pat is not None
    if _has(pat, ch):
        _drop(pat, ch)
        return j
    at = song.jam.index(j)
    near = sorted(range(len(song.jam)), key=lambda i: (abs(i - at), i))
    for i in near:
        other = song.pattern(song.jam[i].pattern)
        if other is not None and _has(other, ch):
            copy_part(other, pat, ch)
            return j
    raise ValueError("That part isn't in any section")


def change(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"do": "new" | "join" | "find" | "part" | "times" | "name" | "move" | "remove", ...}, or
    {"do": "arrange", "plan": what was said}."""
    how = str(body.get("do", ""))
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        tidy(song)
        if how == "new":
            create.ours(song)
            j = _new(song, body)
        elif how == "join":  # a loop from before there were sections
            pat = song.pattern(str(body.get("pattern") or ""))
            if pat is None:
                raise ValueError("That loop isn't in the song")
            j = join(song, pat)
        elif how == "part":
            j = _part(song, body)
        elif how == "arrange":
            j = _arranged(song, dict(body["plan"]))
        else:
            j = _find(song, body)
            if how == "times":
                j.times = max(1, min(MOST, int(body["times"])))
            elif how == "name":
                j.name = str(body["name"]).strip()[:40] or j.name
            elif how == "move":
                song.jam.remove(j)
                song.jam.insert(max(0, min(len(song.jam), int(body["to"]))), j)
            elif how == "remove":
                song.jam.remove(j)
                _forget(song, [j.pattern])
            elif how != "find":
                raise ValueError(
                    "do is new, join, find, part, arrange, times, name, move or remove"
                )
        if how != "find":
            studio.put(song.model_dump())
    return {"section": j.model_dump(), "pattern": j.pattern, "number": song.jam.index(j) + 1
            if j in song.jam else 0, "sections": len(song.jam)}  # fmt: skip


def _forget(song: model.Project, pids: list[str]) -> None:
    """Loops only Create used go with their section."""
    used = {c.pattern for a in song.every() for c in a.clips} | {j.pattern for j in song.jam}
    song.patterns = [p for p in song.patterns if p.id not in pids or p.id in used]


# ── all of it, one after another ─────────────────────────────────────────


def staged(song: model.Project) -> model.Project:
    """The song as Create has it: its sections in a row, and nothing else. For the player."""
    clips: list[model.Clip] = []
    at = 0.0
    for j in song.jam:
        pat = song.pattern(j.pattern)
        if pat is None:
            continue
        clips.append(model.Clip(id=j.id, pattern=pat.id, lane=0, start=at, bars=pat.bars * j.times))
        at += pat.bars * j.times
    return song.model_copy(
        update={"clips": clips, "lanes": [model.Lane(name="Create")], "automation": [],
                "outside": [], "loop": True, "span": None}
    )  # fmt: skip


def send(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"start"?: bar, "pattern"?}: every section onto the playlist, the drums together and each
    tune on a track of its own; at the end of what is there, or where asked. Create starts afresh.
    With a `pattern` only that loop goes, and it stays in Create too. As it was said: "at" is the
    place ("after the drop"), "which" a section of Create's, "parts" only those of the loop."""
    from fruitylang.studio import drums as kit
    from fruitylang.studio import mainlist

    with studio.lock:
        song = studio.project.model_copy(deep=True)
        tidy(song)
        plan = [(j, p) for j in song.jam if (p := song.pattern(j.pattern)) and p.channels()]
        only = str(body.get("pattern") or "")
        if body.get("which"):
            only = _said(song, dict(body["which"])).pattern
        if only:
            plan = [(j, p) for j, p in plan if p.id == only][:1]
        if not plan:
            raise ValueError("Add something first")
        long = sum(p.bars * j.times for j, p in plan)
        start = body.get("start")
        if body.get("at"):
            whole = not body.get("parts")  # it goes in between; a part goes over what is there
            start = mainlist.bar_of(song, dict(body["at"]), 0 if whole else long)
        full = [c for c in song.clips if (p := song.pattern(c.pattern)) and mainlist.heard_in(p)]
        end = song.length() if full or song.automation or song.outside else 0
        begin = float(start) if start is not None else float(end)
        if not 0 <= begin <= model.MAX_BARS - long:
            raise ValueError("It doesn't fit on the playlist there")
        if dict(body.get("at") or {}).get("side") in ("before", "after") and not body.get("parts"):
            mainlist.make_room(song, begin, long)  # between two sections, not on top of them
        hits = {c for _, p in plan for c in create.drum_channels(song, p)}
        tunes = sorted({c for _, p in plan for c in p.channels()} - hits)
        if body.get("parts"):
            some = [str(k) for k in body["parts"]]
            of = {c for _, p in plan for c in mainlist.channels_of(song, p, some)}
            of = of or {c for _, p in plan for c in mainlist.channels_of(song, p, some, True)}
            if not of:
                raise ValueError(f"No {mainlist.called(some).lower()} in the loop")
            only, hits, tunes = only or "parts", hits & of, [c for c in tunes if c in of]
        rows: list[tuple[str, str, set[int]]] = [("Drums", "#ff6370", hits)] if hits else []
        rows += [(song.rack[c].name, song.rack[c].color or "#ff8a3d", {c}) for c in tunes]
        title = plan[0][1].name
        clips: list[str] = []
        lanes: list[int] = []
        made: dict[str, str] = {}
        for name, color, chans in rows:
            lane = lane_for(song, name, begin, begin + long, kit.first_free(song))
            if lane >= kit.MAX_LANES:
                raise ValueError("there are no free tracks left on the playlist")
            while len(song.lanes) <= lane:
                song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
            if re.fullmatch(r"Track( \d+)?", song.lanes[lane].name.strip()):
                song.lanes[lane].name = name[:40]
            lanes.append(lane)
            at, last = begin, None
            for j, whole in plan:
                size = float(whole.bars * j.times)
                part = only_of(whole, chans)
                if part is None:
                    last = None
                else:
                    held = json.dumps([part.rows, part.notes, part.roll, part.bars], sort_keys=True)
                    pid = made.get(held)
                    if pid is None:
                        part.id = made[held] = pid = new_id("p")
                        part.name = free_name(song, f"{name} · {j.name}")
                        part.color = color
                        song.patterns.append(part)
                    if last is not None and last.pattern == pid:
                        last.bars += size
                    else:
                        last = model.Clip(
                            id=new_id("c"), pattern=pid, lane=lane, start=at, bars=size
                        )
                        song.clips.append(last)
                        clips.append(last.id)
                at += size
        over = any(s.start < begin + long and s.start + s.bars > begin for s in song.sections)
        if any(len(j.name) > 1 for j, _ in plan) and not over and not body.get("parts"):
            at = begin
            for j, p in plan:
                song.sections.append(model.Section(name=j.name, start=at, bars=p.bars * j.times))
                at += p.bars * j.times
            song.sections.sort(key=lambda x: x.start)
        if not only:
            gone = [j.pattern for j in song.jam]
            song.jam = []
            _forget(song, gone)
        studio.put(song.model_dump())
    return {"clips": clips, "lanes": lanes, "start": begin, "bars": long, "name": title,
            "patterns": list(made.values())}  # fmt: skip


def free_name(song: model.Project, base: str) -> str:
    used, n = {p.name for p in song.patterns}, 2
    if base not in used:
        return base
    while f"{base} {n}" in used:
        n += 1
    return f"{base} {n}"


def lane_for(song: model.Project, name: str, a: float, b: float, free: int) -> int:
    """The track that already has this part, if it is empty there; otherwise a new one."""
    busy = {c.lane for c in (*song.clips, *song.automation, *song.outside)
            if c.start < b and c.start + c.bars > a}  # fmt: skip
    for i, lane in enumerate(song.lanes):
        if lane.name == name[:40] and i not in busy:
            return i
    return free


def only_of(whole: model.Pattern, chans: set[int]) -> model.Pattern | None:
    keys = {str(c) for c in chans & whole.channels()}
    if not keys:
        return None
    return model.Pattern(
        id="x", bars=whole.bars, rows={k: list(v) for k, v in whole.rows.items() if k in keys},
        notes={k: list(v) for k, v in whole.notes.items() if k in keys},
        roll={k: list(v) for k, v in whole.roll.items() if k in keys},
    )  # fmt: skip
