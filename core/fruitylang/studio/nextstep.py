# ruff: noqa: E501 -- sentences
"""What to do next: reads the song on the main playlist and says what would finish it.

Every check looks at the song as it plays (nextsong.py) and says what it saw there, why that
matters, and what can be done: a change that one Undo takes back, or the place to go to. A check
that isn't sure stays quiet, and what a genre does differently on purpose is no fault. `look` is
the list, best first; `look` with {"fix": id} does the change of one of them.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from fruitylang.paths import fruity_home
from fruitylang.studio import (
    arrange,
    dress,
    edits,
    fitting,
    genres,
    jam,
    keys,
    knowledge,
    mainlist,
    making,
    mixing,
    model,
    scores,
    songs,
    suite,
)  # fmt: skip
from fruitylang.studio import patterns as re
from fruitylang.studio.nextsong import OUTSIDE, Part, Song, bars, clock, names

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.next")

STAGES = ("idea", "build", "arrange", "mix", "master", "export")
SHARE = {"idea": 0.1, "build": 0.25, "arrange": 0.3, "mix": 0.2, "master": 0.05, "export": 0.1}
CLUB = {"house", "trance", "techno", "dnb", "garage", "afrohouse", "amapiano", "disco", "dubstep", "futurebass", "jersey"}  # fmt: skip
LOOSE = {"lofi", "cinematic", "boombap", "rnb"}  # soft changes suit these: no push for builds
BY_HAND = {"lofi", "boombap", "rnb", "disco", "afrobeats", "amapiano", "cinematic", "reggaeton"}
# these carry on without chords, or without a tune, on many a record
NO_CHORDS = {"techno", "dubstep", "phonk", "jersey", "trap", "drill", "dnb"}
NO_TUNE = {"techno", "lofi", "house", "afrohouse", "amapiano", "dubstep", "boombap", "dnb"}
LONGEST = {"lofi": 5, "trap": 6, "drill": 6, "phonk": 6, "jersey": 6, "boombap": 7, "rnb": 7, "reggaeton": 7,
           "afrobeats": 8, "futurebass": 8, "synthwave": 9, "dubstep": 9, "garage": 9}  # fmt: skip
QUIET, CLIPS = -18.0, -0.1  # LUFS: turned up by nobody below this; dBTP
MIN_SECONDS = 30  # a play counts from here on (Spotify)
EDGE = 1e-6
BIG = r"chorus|hook|drop|peak|climax|main"

Fix = Callable[["Desk"], None]
Show = dict[str, Any]


@dataclass
class Step:
    id: str
    stage: str
    weight: float  # what comes first
    cost: float  # how much of its stage it leaves open, 0 to 1
    saw: str
    why: str
    label: str = ""  # its button
    fix: Fix | None = None
    how: str = (
        ""  # or something the page does: mix, save, export, measure, send, fit, create, genres
    )
    with_: dict[str, Any] = field(default_factory=dict[str, Any])  # what that needs
    show: Show = field(default_factory=dict[str, Any])
    soft: bool = False  # in the list, but never by itself
    about: str = ""  # what it is about: put off for this, not for the next

    def told(self) -> dict[str, Any]:
        act = None
        if self.label:
            act = {"label": self.label, "how": self.how or "fix", **self.with_}
        key = f"{self.id}:{self.about}" if self.about else self.id
        return {"id": self.id, "key": key, "stage": self.stage, "saw": self.saw, "why": self.why,
                "act": act, "show": self.show or None, "soft": self.soft}  # fmt: skip


class Desk:
    """A copy of the song to change: what Create's and the playlist's own tools ask of a studio."""

    def __init__(self, song: model.Project) -> None:
        self.lock, self.project = threading.RLock(), song.model_copy(deep=True)

    def put(self, doc: dict[str, Any], **_how: Any) -> dict[str, Any]:
        self.project = model.Project.model_validate(doc)
        return {}

    def key(self) -> str:
        return self.project.key

    @property
    def studio(self) -> Studio:
        return cast("Studio", self)


# ── changes ───────────────────────────────────────────────────────────────


def take_out(chans: set[int], a: float, b: float) -> Fix:
    """These channels don't play in these bars; everything else goes on as it was."""

    def run(d: Desk) -> None:
        was, song = d.project.model_copy(deep=True), d.project
        with_them = {p.id for p in song.patterns if mainlist.heard_in(p) & chans}
        work = mainlist._Work(song, {}, {})  # pyright: ignore[reportPrivateUsage]
        for at in (a, b):
            work.cut(at, {c.id for c in song.clips if c.pattern in with_them})
        made: dict[str, str] = {}
        keep: list[model.Clip] = []
        for c in song.clips:
            pat = song.pattern(c.pattern)
            if pat is None or c.pattern not in with_them or not a - EDGE <= c.start < b - EDGE:
                keep.append(c)
                continue
            rest = mainlist.heard_in(pat) - chans
            if not rest:
                continue
            if pat.id not in made:
                new = jam.only_of(pat, rest)
                assert new is not None
                new.id, new.color = edits.new_id("p"), pat.color
                new.name, new.own = jam.free_name(song, pat.name), pat.own.model_copy()
                song.patterns.append(new)
                made[pat.id] = new.id
            c.pattern = made[pat.id]
            keep.append(c)
        song.clips = keep
        mainlist._tidy(song, was)  # pyright: ignore[reportPrivateUsage]

    return run


def _all(some: list[Fix]) -> Fix:
    def run(d: Desk) -> None:
        for f in some:
            f(d)

    return run


def _plan(plan: dict[str, Any]) -> Fix:
    """Something the main playlist does when it is told to (mainlist.py)."""

    def run(d: Desk) -> None:
        mainlist.act(d.studio, {"plan": plan})

    return run


def _effect(ch: int, key: str, amount: float = 1) -> Fix:
    def run(d: Desk) -> None:
        if not dress.turn(d.project, ch, key, amount):
            raise ValueError("Nothing to change")
        while amount <= -9 and dress.turn(d.project, ch, key, amount):
            pass

    return run


def _notes(ch: int, to: Callable[[int], int]) -> Fix:
    """Every note of a channel, wherever it plays, becomes another one."""

    def run(d: Desk) -> None:
        for pat in d.project.patterns:
            k = str(ch)
            if k in pat.roll:
                pat.roll[k] = [(a, n, to(p), v) for a, n, p, v in pat.roll[k]]
            if any(pat.rows.get(k, [])):
                row, pitch = pat.rows[k], pat.notes.get(k, [])
                pat.notes[k] = [
                    to((pitch[i] if i < len(pitch) else 0) or model.ROOT) if v else 0
                    for i, v in enumerate(row)
                ]

    return run


def _drop_clips(gone: set[str]) -> Fix:
    def run(d: Desk) -> None:
        was = d.project.model_copy(deep=True)
        d.project.clips = [c for c in d.project.clips if c.id not in gone]
        mainlist._tidy(d.project, was)  # pyright: ignore[reportPrivateUsage]

    return run


# ── the checks ────────────────────────────────────────────────────────────

Check = Callable[[Song], Iterator[Step]]
CHECKS: list[Check] = []


def check(f: Check) -> Check:
    CHECKS.append(f)
    return f


def _at(h: Song, a: float, b: float, chans: set[int] | None = None) -> Show:
    """The clips there, on the playlist."""
    ids = [
        c.id for c in h.clips
        if c.start < b - EDGE and c.start + c.bars > a + EDGE
        and (chans is None or h.has[c.pattern].keys() & chans)
    ]  # fmt: skip
    return {"view": "playlist", "bar": int(a), "bars": max(1, math.ceil(b - a)), "clips": ids[:40]}


def _strip(h: Song, ch: int) -> Show:
    return {"view": "mixer", "insert": h.song.rack[ch].insert or 0, "ch": ch}


def _loops(h: Song) -> int:
    """Bars of the loop when the song is only one loop going round, or no longer than one."""
    n = h.end - h.first
    same = [h.same[b] for b in range(h.first, h.end)]
    for size in (1, 2, 4, 8):
        if n > size and all(same[i] == same[i - size] for i in range(size, n)):
            return size
    # up to eight bars, and nobody comes in or leaves on the way
    return n if n <= 8 and len({frozenset(h.music(b)) for b in range(h.first, h.end)}) == 1 else 0


def _whole(h: Song) -> bool:
    """Is it a song by now, not a loop? Then how it is put together can be looked at."""
    return h.end - h.first >= 16 and not _loops(h)


@check
def _solo(h: Song) -> Iterator[Step]:
    """Solo hides everything else, in the export as well."""
    lanes = [i for i, x in enumerate(h.song.lanes) if x.solo]
    strips = [k for k, s in h.song.mixer.items() if s.solo]
    chans = [i for i, r in enumerate(h.song.rack) if r.solo]
    if not (lanes or strips or chans):
        return
    who = [h.song.lanes[i].name for i in lanes]
    who += [h.song.mixer[k].name or f"mixer track {k}" for k in strips]
    who += [h.song.rack[i].name for i in chans]

    def run(d: Desk) -> None:
        for x in d.project.lanes:
            x.solo = False
        for s in d.project.mixer.values():
            s.solo = False
        if any(r.solo for r in d.project.rack):
            for r in d.project.rack:
                r.mute, r.solo, r.held = r.held, False, False

    where: Show = (
        {"view": "playlist", "lanes": lanes} if lanes
        else {"view": "mixer", "insert": int(strips[0])} if strips
        else {"view": "rack", "ch": chans[0]}
    )  # fmt: skip
    yield Step("solo", "arrange", 98, 0.15, f"Solo is still on for {names(who)}",
               "Everything else is silent, and it would be in the finished file too.",
               "Solo off", run, show=where, about=names(who))  # fmt: skip


@check
def _nothing(h: Song) -> Iterator[Step]:
    """An empty playlist, one with nothing on it that sounds, or a loop that waits elsewhere."""
    if h.sounding:
        return
    song = h.song
    if song.clips and any(h.has.get(c.pattern) for c in song.clips):
        n = sum(bool(h.has.get(c.pattern)) for c in song.clips)
        if any(x.solo for x in [*song.lanes, *song.rack, *song.mixer.values()]):
            return  # that is the reason, and it is said already
        yield Step("silent", "idea", 97, 1, f"{n} clip{'s'[: n != 1]} on the playlist, and all of it is muted",
                   "Nothing would be heard, here or in a finished file.", "Turn it all on", _unmute_all,
                   show={"view": "playlist", "lanes": [i for i, x in enumerate(song.lanes) if x.mute]})  # fmt: skip
        return
    made = [p for j in song.jam if (p := song.pattern(j.pattern)) and mainlist.heard_in(p)]
    if made:
        n = len({c for p in made for c in mainlist.heard_in(p)})
        yield Step("send", "idea", 96, 0.4, f"{made[0].name} is in Create, {n} part{'s'[: n != 1]}, and the main playlist is empty",
                   "The song grows on the main playlist. Your loop stays in Create as well." if len(made) == 1
                   else f"The song grows there. All {len(made)} sections go, one after the other.",
                   "Put it there", how="send", with_={"pattern": made[0].id} if len(made) == 1 else {}, show={"view": "create"})  # fmt: skip
        return
    loose = [p for p in song.patterns if mainlist.heard_in(p) and not p.id.startswith(arrange.MADE)]
    if loose:
        best = max(loose, key=lambda p: (len(mainlist.heard_in(p)), p.bars))
        yield Step("place", "idea", 96, 0.4, f"{best.name} has notes, but the playlist is empty",
                   "Only what lies on the playlist is part of the song.", f"Place {best.name}", _place(best.id),
                   show={"view": "playlist", "pattern": best.id})  # fmt: skip
        return
    yield Step("empty", "idea", 95, 1, "Nothing here yet",
               "Say or hum an idea in Create, or start from a style and make it yours.",
               "Open Create", how="create", show={"view": "genres"})  # fmt: skip


def _unmute_all(d: Desk) -> None:
    for x in [*d.project.lanes, *d.project.clips, *d.project.rack]:
        x.mute = False
    for r in d.project.rack:
        r.volume = 0.78 if r.volume == 0 else r.volume
    for s in d.project.mixer.values():
        s.mute = False if s.mute else s.mute
        s.volume = 0.8 if s.volume == 0 else s.volume


def _place(pid: str) -> Fix:
    def run(d: Desk) -> None:
        song = d.project
        pat = song.pattern(pid)
        if pat is None:
            raise ValueError("That pattern is gone")
        size = pat.bars * math.ceil(8 / pat.bars)
        lane = jam.lane_for(song, pat.name, 0, size, 0)
        while len(song.lanes) <= lane:
            song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
        song.clips.append(model.Clip(id=edits.new_id("c"), pattern=pid, lane=lane, start=0, bars=size))  # fmt: skip

    return run


# ── building: is everything there? ────────────────────────────────────────


def _span(h: Song) -> dict[str, Any]:
    """Where a new part belongs: with the full stretch of a song, or all along a loop."""
    n, top = h.end, h.peak()
    if n < 24 or top < 2:
        return {"from": 0, "to": max(1, n)}
    full = [b for b in h.sounding if len(h.music(b)) >= top * 0.6]
    a, b = full[0] // 4 * 4, min(n, math.ceil((full[-1] + 1) / 4) * 4)
    return {"from": a, "to": b}


def _more(h: Song, part: str, called: str, saw: str, why: str, weight: float, cost: float,
          soft: bool = False) -> Step:  # fmt: skip
    w = _span(h)
    return Step(f"no-{part}", "build", weight, cost, saw, why, f"Add {called}",
                _plan({"act": "add", "parts": [part], "window": w}), show={"view": "create", "say": f"add {called}"}, soft=soft)  # fmt: skip


@check
def _parts_missing(h: Song) -> Iterator[Step]:
    """What a song of this kind has and this one hasn't. Recordings may hold anything: with one on
    the playlist nothing is missed."""
    if not h.sounding or not h.song.rack:
        return
    drums, bass, chords, melody = (h.of(g) for g in ("drums", "bass", "chords", "melody"))
    voice, audio = h.of("voice"), h.of("audio")
    tunes = [*chords, *melody]
    if voice and len(h.parts) == len(voice):
        key = h.song.key
        yield Step("voice-alone", "build", 88, 0.8, f"Only {names(p.name for p in voice)} so far, {h.end} bars",
                   "A voice alone is a take. A few chords under it make it a song."
                   if key else "A voice alone is a take. A beat under it makes it a song.",
                   "Add chords" if key else "Add a beat",
                   _plan({"act": "add", "parts": ["chords" if key else "drums"], "window": {"from": 0, "to": h.end}}),
                   show={"view": "create"})  # fmt: skip
        return
    if audio:
        return
    g, one = h.style or "", len(h.parts)
    only = (
        f"{names(p.name for p in h.parts.values() if p.group != 'fx')}: that's all there is so far"
    )
    if drums and not bass and not tunes:
        if voice or h.genre == "techno":
            return
        yield _more(h, "bass", "a bass", f"A beat with {len(drums)} sound{'s'[: len(drums) != 1]}, and no notes yet",
                    "A bass line turns a beat into the start of a song, and tells you its key.", 87, 0.6)  # fmt: skip
        return
    low = [n for p in tunes for n in p.notes]
    lowest = sum(n[2] < 45 for n in low) > 0.12 * len(low) if low else False
    if not bass and tunes and not lowest and (drums or h.genre) and h.genre != "cinematic":
        yield _more(h, "bass", "a bass", f"{only}. Nothing plays below" if one <= 2 else f"{one} parts, and none of them is a bass",
                    "Without low notes a song sounds thin, however good the rest is.", 84, 0.35)  # fmt: skip
    if not drums and h.genre and h.genre not in ("cinematic",) and tunes:
        soft = h.genre in ("lofi", "rnb")
        yield _more(h, "drums", "drums", f"{'An' if g[0] in 'AEIO' else 'A'} {g} song with no drums yet",
                    "The beat is what makes it that style, and what the rest leans on.", 86, 0.4, soft)  # fmt: skip
    stacks = [p for p in bass if len(p.notes) >= 2 * len({n[0] for n in p.notes})]
    if drums and bass and not tunes and not voice:
        soft = h.genre in ("techno", "phonk", "dnb", "dubstep")
        yield _more(h, "chords", "chords", f"Drums and {names(p.name for p in bass)}, and nothing on top yet",
                    "Chords give it a mood. They are written to fit your bass.", 83, 0.45, soft)  # fmt: skip
    elif (
        not chords
        and not stacks
        and len(melody) == 1
        and h.genre not in NO_CHORDS
        and (drums or bass)
    ):
        yield _more(h, "chords", "chords", f"{melody[0].name} is on its own: there are no chords",
                    "Chords under a tune say how it should feel. They are written to fit it.", 78, 0.25)  # fmt: skip
    if chords and not melody and not voice and drums and h.genre and h.genre not in NO_TUNE:
        yield _more(h, "lead", "a lead", f"{names(p.name for p in chords)} and no tune: no lead, no voice",
                    "A tune is what people remember and sing back. Or hum your own in Create.", 74, 0.25)  # fmt: skip


@check
def _other_key(h: Song) -> Iterator[Step]:
    """A part in another key than all the others, or a song that isn't in the key it says."""
    if not h.song.key:
        return
    try:
        root, name = keys.tidy(h.song.key)
    except ValueError:
        return
    fine: set[int] = fitting.scale(h.song.key) | (
        {(root + 11) % 12} if name != "major" else set[int]()
    )
    tunes = [p for p in h.tunes() if len(p.notes) >= 6]
    if len(tunes) < 2:
        return

    def weigh(notes: list[tuple[float, float, int, int]]) -> list[float]:
        out = [0.0] * 12
        for n in notes:
            out[n[2] % 12] += min(8.0, n[1])
        return out

    def inside(w: list[float], move: int = 0) -> float:
        return sum(x for n, x in enumerate(w) if (n + move) % 12 in fine) / (sum(w) or 1)

    heavy = {p.ch: weigh(p.notes) for p in tunes}
    every = [sum(x, 0.0) for x in zip(*heavy.values(), strict=True)]
    share = {ch: inside(w) for ch, w in heavy.items()}
    for p in sorted(tunes, key=lambda p: share[p.ch]):
        if share[p.ch] > 0.66:
            break
        rest = [a - b for a, b in zip(every, heavy[p.ch], strict=True)]
        if inside(rest) < 0.93 or sum(x > 0 for x in heavy[p.ch]) < 3:
            continue
        out = sum((n[2] % 12) not in fine for n in p.notes)
        move = min(
            (m for m in range(-6, 7) if inside(heavy[p.ch], m) >= 0.95), key=abs, default=None
        )

        def to(n: int, move: int | None = move) -> int:
            if move is None:  # the nearest note that belongs
                return min(range(n - 2, n + 3), key=lambda k: (k % 12 not in fine, abs(k - n)))
            return max(0, min(127, n + move))

        yield Step("other-key", "build", 85, 0.3, f"{p.name}: {out} of its {len(p.notes)} notes are outside {h.song.key}",
                   "All the other parts are in that key, so this one rubs against them.",
                   f"Bring it into {h.song.key}", _notes(p.ch, to), show={"view": "roll", "ch": p.ch, **_pattern(h, p)}, about=p.name)  # fmt: skip
        return
    if inside(every) < 0.8:
        both = [keys.spell(r, s) for r in range(12) for s in ("minor", "major")]
        got = {k: sum(every[n] for n in fitting.scale(k)) for k in both}
        best = max(both, key=lambda k: got[k])
        if got[best] >= 0.97 * sum(every):

            def named(d: Desk) -> None:
                d.project.key = best

            yield Step("key-name", "build", 60, 0.05, f"The song says {h.song.key}, but its notes are {best}",
                       "New parts, and recordings that are matched to it, would go to the wrong key.",
                       f"Call it {best}", named, show={"view": "key"}, about=best)  # fmt: skip


def _pattern(h: Song, p: Part) -> dict[str, Any]:
    pid = next((c.pattern for c in h.clips if p.ch in h.has[c.pattern]), "")
    return {"pattern": pid} if pid else {}


@check
def _recordings(h: Song) -> Iterator[Step]:
    """Audio clips at another tempo, or in another key, than the song. Only what was listened to
    already: that is done when a clip is first matched, or by its menu."""
    song, off, now = h.song, dict[str, list[str]](), float(h.song.tempo or 120)
    for pid in sorted(h.audio):
        pat = h.pats[pid]
        mine = [c.id for c in h.clips if c.pattern == pid]
        if not mine or (not pat.own.tempo and not pat.own.key):
            continue
        own = fitting.fold(pat.own.tempo, now) if pat.own.tempo else 0.0
        tempo, key = fitting.sounds(song, pat)
        plays = fitting.fold(tempo, now) if tempo else (0.0 if pat.own.beat else own)
        about = pat.name
        if plays and abs(plays / now - 1) > 0.012 and pat.own.paced != "own":
            off.setdefault("tempo", []).append(about)
            yield Step("fit-tempo", "build", 82, 0.25, f"{about} runs at {plays:.0f} BPM, the song at {now:.0f}",
                       "They drift apart after a bar or two.", f"Match it to {now:.0f}", how="fit",
                       with_={"clips": mine, "tempo": "song"}, show={"view": "playlist", "clips": mine}, about=about)  # fmt: skip
        if key and song.key and pat.own.keyed != "own" and h.tunes():
            apart = len(fitting.scale(key) - fitting.scale(song.key))
            if apart >= 2:
                yield Step("fit-key", "build", 81, 0.2, f"{about} sounds like {key}, the song is in {song.key}",
                           f"{apart} of its notes aren't in the song's key.", f"Bring it into {song.key}", how="fit",
                           with_={"clips": mine, "key": "song"}, show={"view": "playlist", "clips": mine}, about=about)  # fmt: skip


@check
def _by_hand(h: Song) -> Iterator[Step]:
    """Every note as loud as the next, or no swing, in a style that is played by people."""
    if h.genre not in BY_HAND or (_loops(h) and len(h.parts) < 3):
        return
    same = [p for p in h.parts.values() if p.group in ("chords", "melody", "drums") and len(p.notes) >= 12
            and p.kind not in ("kick", "snare", "clap") and len({n[3] for n in p.notes}) == 1]  # fmt: skip
    if same:
        chans = {p.ch for p in same}

        def run(d: Desk) -> None:
            did, ids = 0, {c.pattern for c in d.project.clips}
            for pid in [p.id for p in d.project.patterns if p.id in ids]:
                pat = d.project.pattern(pid)
                some = sorted(mainlist.heard_in(pat) & chans) if pat else []
                if some:
                    knowledge_change(d, pid, some, "human")
                    did += 1
            if not did:
                raise ValueError("Nothing to change")

        yield Step("same-loud", "build", 40, 0.08, f"{names(p.name for p in same)}: every note is just as loud as the next",
                   f"{h.style} is played by hand. Small differences bring it to life.", "Play it like a person", run,
                   show={"view": "roll", "ch": same[0].ch, **_pattern(h, same[0])}, about=names(p.name for p in same))  # fmt: skip
    want = genres.BY_ID[h.genre].swing
    if want >= 0.15 and not h.song.swing:
        late = [n[0] for p in h.parts.values() for n in p.notes if math.floor(n[0] + 0.02) % 2 == 1]
        if len(late) >= 8 and all(abs(x - round(x)) < 0.01 for x in late):

            def swing(d: Desk) -> None:
                d.project.swing = round(want, 2)

            yield Step("straight", "build", 42, 0.08, f"No swing: all {len(late)} in-between sixteenths are dead straight",
                       f"{h.style} leans on late ones. It's what makes heads nod.", "Add some swing", swing,
                       show={"view": "swing"})  # fmt: skip


def knowledge_change(d: Desk, pid: str, chans: list[int], how: str) -> None:
    """One of Create's changes, on one pattern of the copy."""
    from fruitylang.studio import create

    create.change(d.studio, {"pattern": pid, "do": how, "channels": chans, "seed": 1})


# ── arranging: is it a song? ──────────────────────────────────────────────


def _shortest(h: Song) -> int:
    """Bars of the shortest song of that genre that FruityLang knows."""
    return min((sum(p.bars for p in arrange.parse(f)) for f in scores.forms(h.genre).values()), default=0)  # fmt: skip


@check
def _one_loop(h: Song) -> Iterator[Step]:
    size = _loops(h)
    n = h.end - h.first
    real = [p for p in h.parts.values() if p.group not in ("fx",)]
    if not size or len(real) < 2:
        return
    if h.of("voice") and n > 8:  # somebody sings over the loop: that is the song
        return
    round_ = f"One {size} bar loop, {n // size} times round" if n > size else f"One loop of {size} bar{'s'[: size != 1]}"  # fmt: skip
    able = len(real) >= 3 and bool(h.tunes()) and not (h.of("audio", "voice"))
    shape = "intro, verse, chorus and ending" if h.genre in ("trap", "drill", "boombap", "rnb", "reggaeton", "afrobeats", "synthwave", "disco", "futurebass", "") else "intro, build, drop, breakdown and ending"  # fmt: skip
    if h.genre == "lofi":
        shape = "intro, loops, a breather and an ending"

    def run(d: Desk) -> None:
        d.project = edits.apply(d.project, [{"do": "arrange", "how": "shuffle", "seed": 1}])

    yield Step("one-loop", "arrange", 76, 1, f"{round_}: {names(p.name for p in real)}",
               f"All the parts are there at once. A song lets them come and go: {shape}." if able
               else "Copy it along, and leave something out at the start and the end.",
               "Arrange it" if able else "", run if able else None, show={"view": "arrange"})  # fmt: skip


def _limit(h: Song) -> int:
    return 32 if h.genre in CLUB or not h.of("drums") else 24


@check
def _same_long(h: Song) -> Iterator[Step]:
    """A long stretch where the very same thing goes round. A recording over it is a change."""
    if not _whole(h):
        return
    best = (0, 0)
    for size in (1, 2, 4, 8):
        a = h.first
        for b in range(h.first + size, h.end + 1):
            if b < h.end and h.same[b] == h.same[b - size] and h.same[b]:
                continue
            if b - a > best[1] - best[0]:
                best = (a, b)
            a = b - size + 1 if b < h.end else b
            a = max(a, h.first)
    a, b = best
    if b - a < _limit(h):
        return
    here = h.plays(a, b - a)
    drums = here & h.chans("drums")
    tops = [p.ch for g in ("melody", "chords", "drums") for p in h.of(g) if p.ch in here]
    if len(here) < 2:
        return
    if drums and here - drums:
        chans, each = drums, 1
        ends = [e for e in range(a + 16, b + 1, 16)] or [b]
        spans = [(e - each, e) for e in ends]
        label = f"No drums in {names([f'bar {x + 1}' for x, _ in spans], 3)}"
    else:
        chans = {tops[0]} if tops else {min(here)}
        spans = [(x, min(x + 8, b)) for x in range(a + 8, b, 16)]
        label = f"Rest {h.parts[next(iter(chans))].name} every second 8 bars"
    yield Step("same-long", "arrange", 66, 0.25, f"Nothing changes from bar {a + 1} to bar {b}",
               f"That's {b - a} bars of the same {len(here)} parts. A single bar without one of them makes people listen again.",
               label, _all([take_out(chans, x, y) for x, y in spans]), show=_at(h, a, b), about=str(a))  # fmt: skip


@check
def _starts_at_once(h: Song) -> Iterator[Step]:
    n = h.end - h.first
    if not _whole(h) or n < 24 or (h.of("audio", "voice") and not h.tunes()):
        return
    top, begin = h.peak(), h.plays(h.first, 2)
    drums, bass = begin & h.chans("drums"), begin & h.chans("bass")
    beat = {p.ch for p in h.of("drums") if p.kind in ("kick", "snare", "clap")} & begin
    if top < 4 or len(begin) < 0.85 * top or not (beat and bass) or _moves(h, h.first, h.first + 4):
        return
    size = 8 if h.genre in CLUB and n >= 56 else 4
    rest = begin - drums - bass
    out = drums | bass if rest else begin - drums
    left = names(h.parts[c].name for c in begin - out)
    yield Step("no-intro", "arrange", 58, 0.12, f"All {len(begin)} parts play from the first bar",
               "A song that begins with less has somewhere to go" + (", and a DJ can mix it in." if h.genre in CLUB else "."),
               f"Begin with {left}", take_out(out, h.first, h.first + size), show=_at(h, h.first, h.first + size))  # fmt: skip


def _moves(h: Song, a: float, b: float) -> bool:
    """Is a knob turned by itself in these bars?"""
    for x in h.song.automation:
        if x.mute or x.lane in h.off or len(x.points) < 2:
            continue
        there = [p for p in x.points if a - 0.1 <= x.start + p[0] / 4 <= b + 0.1]
        if len({round(p[1], 2) for p in there}) > 1:
            return True
    return False


@check
def _stops_dead(h: Song) -> Iterator[Step]:
    n = h.end - h.first
    if not _whole(h) or n < 24:
        return
    top, last = h.peak(), h.plays(h.end - 2, 2)
    drums, bass = last & h.chans("drums"), last & h.chans("bass")
    if (
        top < 4
        or len(last) < 0.8 * top
        or not (drums and last - drums)
        or _moves(h, h.end - 4, h.end)
    ):
        return
    rest = last - drums - bass
    if len(rest) < 1:
        rest = drums
    left = names(h.parts[c].name for c in rest)
    yield Step("no-ending", "arrange", 57, 0.12, f"{len(last)} of the {top} parts play right up to the end, bar {h.end}, then it stops",
               "A few bars where things leave tell people it's over" + (", and give a DJ time to mix out." if h.genre in CLUB else "."),
               f"End with {left}", take_out(last - rest, h.end - 4, h.end), show=_at(h, h.end - 4, h.end))  # fmt: skip


@check
def _no_rest(h: Song) -> Iterator[Step]:
    """The beat never stops and the others never leave it alone either: no breakdown."""
    n = h.end - h.first
    if not _whole(h) or n < 40:
        return
    top = h.peak()
    kit = h.chans("drums")
    hits = {p.ch for p in h.of("drums") if p.kind in ("kick", "snare", "clap")} or kit
    if not kit or top < 4 or not h.chans("chords", "melody"):
        return
    runs, a = list[tuple[int, int]](), None
    for b in range(h.first, h.end + 1):
        full = b < h.end and bool(h.grid[b] & hits) and len(h.music(b)) > 0.6 * top
        if full and a is None:
            a = b
        elif not full and a is not None:
            if b - a >= 2:
                runs.append((a, b))
            a = None
    # one bar without drums is a break in the beat, but not a rest
    whole: list[tuple[int, int]] = []
    for r in runs:
        if whole and r[0] - whole[-1][1] < 2:
            whole[-1] = (whole[-1][0], r[1])
        else:
            whole.append(r)
    a, b = max(whole, key=lambda r: r[1] - r[0], default=(0, 0))
    if b - a < 40:
        return
    size = 8 if h.genre in CLUB and b - a >= 56 else 4
    at = a + round((b - a) * 0.6 / 8) * 8
    here = h.plays(at, size)
    out = here & (kit | h.chans("bass"))
    if not here - out:
        return
    word = "breakdown" if h.genre in CLUB else "break"
    yield Step("no-break", "arrange", 62, 0.2, f"The beat runs from bar {a + 1} to bar {b} without a rest",
               "What comes back after a quiet moment hits twice as hard.", f"Make a {word} at {bars(at, at + size)}",
               take_out(out, at, at + size), show=_at(h, at, at + size))  # fmt: skip


@check
def _verse_is_chorus(h: Song) -> Iterator[Step]:
    if not h.song.sections or not _whole(h):
        return
    have = h.sections()
    big = [s for s in have if re.search(rf"\b(?:{BIG})\b", s.name.lower())]
    small = [s for s in have if re.search(r"\bverse\b", s.name.lower())]
    for v in small:
        mine = h.plays(v.start, v.bars)
        for c in big:
            if h.plays(c.start, c.bars) != mine or len(mine) < 4:
                continue
            what = [frozenset[tuple[int, int]]().union(*(h.same[b] for b in range(int(s.start), min(h.length, int(s.start) + 4)))) for s in (v, c)]  # fmt: skip
            tune = [p for p in (*h.of("melody"), *h.of("chords")) if p.ch in mine]
            if what[0] != what[1] or not tune:
                continue
            yield Step("verse-chorus", "arrange", 60, 0.12, f"{v.name} and {c.name} are the same {len(mine)} parts, playing the same",
                       f"The {c.name.lower()} feels bigger when the {v.name.lower()} holds something back.",
                       f"No {tune[0].name} in the {v.name.lower()}", take_out({tune[0].ch}, v.start, v.start + v.bars),
                       show=_at(h, v.start, v.start + v.bars), about=str(int(v.start)))  # fmt: skip
            return


@check
def _no_warning(h: Song) -> Iterator[Step]:
    """The big moments come out of nowhere: no fill, no build, no gap, nothing that rises."""
    if not _whole(h) or h.genre in LOOSE or not h.of("drums") or h.end - h.first < 24:
        return
    kit, jumps, bare = h.chans("drums"), 0, list[int]()
    for s in h.sections()[1:]:
        at = int(s.start)
        if s.start % 1 or at - h.first < 4 or at >= h.end:
            continue
        before, after = h.plays(at - 4, 4), h.plays(at, 4)
        if len(after - before) < 2:
            continue
        jumps += 1
        told = (
            h.grid[at - 1] & h.fx or h.grid[at] & h.fx or _moves(h, at - 2, at)
            or (h.same[at - 1] != h.same[at - 3] and h.same[at - 1] != h.same[max(0, at - 5)])
        )  # fmt: skip
        if not told and h.grid[at - 1] & kit and h.grid[at - 1] - kit:
            bare.append(at)
    if not bare or len(bare) * 2 < jumps:
        return
    spots = bare[:4]
    yield Step("no-warning", "arrange", 52, 0.1, f"{'The change' if len(bare) == 1 else f'{len(bare)} changes'} at {names([f'bar {x + 1}' for x in bare], 4)} come{'s'[: len(bare) == 1]} without warning",
               "One bar without drums right before makes the next part land.",
               f"No drums in {names([f'bar {x}' for x in spots], 4)}", _all([take_out(kit, x - 1, x) for x in bare]),
               show=_at(h, bare[0] - 1, bare[0] + 1))  # fmt: skip


@check
def _length(h: Song) -> Iterator[Step]:
    if not h.sounding or _loops(h) or len(h.parts) < 3 or h.of("audio", "voice"):
        return
    n, short = h.end, _shortest(h) if h.genre else 0
    low = max(MIN_SECONDS, short * 0.7 * 240 / h.tempo if short else 45)
    if h.seconds < low:
        times = max(2, math.ceil(low / h.seconds))
        why = "Streaming services count a play after 30 seconds." if h.seconds < MIN_SECONDS else "There's room for another verse, or the best part once more."  # fmt: skip
        what = f"{n} bars, {clock(h.seconds)}"
        yield Step("short", "arrange", 64, 0.35 if h.seconds < low * 0.6 else 0.2,
                   f"{what}. The shortest {h.style} song here has {short} bars" if short else f"{what} long so far",
                   why, "Play it round twice" if times == 2 else f"Play it round {times} times",
                   _plan({"act": "length", "by": times}), show={"view": "arrange"})  # fmt: skip
    most = LONGEST.get(h.genre, 13)
    if h.seconds > most * 60:
        yield Step("long", "arrange", 24, 0.05, f"{clock(h.seconds)} long, {n} bars",
                   f"{h.style or 'A song'} rarely runs past {most} minutes. Is there a part you'd skip yourself?",
                   show={"view": "arrange"}, soft=True)  # fmt: skip


@check
def _silence(h: Song) -> Iterator[Step]:
    """Nothing for two bars and more: before the song, in it, or an empty tail after it."""
    if not h.sounding:
        return
    empty, at = list[tuple[int, int]](), 0
    for b in (*h.sounding, h.end):
        if b - at >= 2:
            empty.append((at, b))
        at = b + 1
    if empty:
        a, b = max(empty, key=lambda x: x[1] - x[0])
        n = sum(y - x for x, y in empty)
        whole = all(any(c.start < y and c.start + c.bars > x for c in [*h.song.clips, *h.song.outside]) for x, y in empty)  # fmt: skip
        yield Step("silence", "arrange", 68, 0.15, f"The first {b} bars are silent" if a == 0 else f"{bars(a, b).capitalize()} are silent",
                   "Everyone thinks a song is over after a few seconds of nothing.",
                   "" if whole else f"Close up {n} bars" if len(empty) > 1 else "Close the gap",
                   None if whole else _plan({"act": "gaps"}), show={"view": "playlist", "bar": a, "bars": b - a}, about=str(a))  # fmt: skip
    if h.length - h.end >= 2:

        def cut(d: Desk) -> None:
            s = d.project
            s.clips = [c for c in s.clips if c.start < h.end]
            s.automation = [x for x in s.automation if x.start < h.end]
            for x in [*s.clips, *s.automation]:
                x.bars = min(x.bars, h.end - x.start)
            s.sections = [x for x in s.sections if x.start < h.end]

        yield Step("tail", "arrange", 35, 0.05, f"The last sound is in bar {h.end}, but the song runs to bar {h.length}",
                   f"The file would end with {clock((h.length - h.end) * 240 / h.tempo)} of nothing.", f"End it at bar {h.end}", cut,
                   show={"view": "playlist", "bar": h.end, "bars": h.length - h.end})  # fmt: skip


@check
def _no_moves(h: Song) -> Iterator[Step]:
    """No knob ever turns: a filter that opens into the first big moment."""
    if (
        not _whole(h)
        or h.genre not in CLUB | {"synthwave", "trap", "phonk"}
        or h.end - h.first < 32
    ):
        return
    if any(len(a.points) > 1 and not a.mute for a in h.song.automation) or not h.song.rack:
        return
    top, soft = h.peak(), [p for p in (*h.of("chords"), *h.of("melody"))]
    for b in range(h.first + 4, h.end - 8):
        if len(h.music(b)) >= 0.75 * top and h.chans("drums") & h.grid[b]:
            break
    else:
        return
    a = max(h.first, b - 8 if b - 8 >= h.first else b - 4)
    who = [p for p in soft if len([x for x in range(a, b) if x in p.bars]) * 2 > b - a]
    if not who:
        return
    p = who[0]

    def run(d: Desk) -> None:
        song = d.project
        strip = dress.strip_of(song, p.ch)
        ins, name = song.rack[p.ch].insert or 0, f"{p.name} filter"
        slot = next((k for k, fx in strip.effects.items() if fx and fx.on and fx.name.startswith("Pulp")
                     and Path(fx.preset).stem.lower() == "pulp"), None)  # fmt: skip
        if slot is None:
            slot = next((str(i) for i in range(10) if strip.effects.get(str(i)) is None), None)
            if slot is None:
                raise ValueError(f"{p.name}'s mixer track is full")
            fx = dress.effect("Pulp: Pulp", 1.0, {"drive": 0.0, "bias": 0.5, "mix": 1.0})
            if fx is None:
                raise ValueError("FruityLang's plugins are missing")
            strip.effects[slot], strip.fresh = fx, True
        song.lanes.append(model.Lane(name="Automation"))
        song.automation.append(model.Automation(
            id=edits.new_id("a"), name=arrange.free(name, {x.name for x in song.all_automation()}),
            target=model.Target(on="effect", index=ins, slot=int(slot), param=arrange.FILTERS["Pulp"]),
            points=[(0, 0.5, 0), ((b - a) * 4 - 0.02, 0.95, 0.3), ((b - a) * 4, 1, 0)],
            lane=len(song.lanes) - 1, start=a, bars=b - a,
        ))  # fmt: skip

    yield Step("no-moves", "arrange", 36, 0.08, f"No knob moves in all {h.end} bars",
               f"In {h.style} a filter that opens slowly is what pulls people into the big part.",
               f"Open {p.name} up to bar {b + 1}", run if suite.plugins() else None,
               show=_at(h, a, b, {p.ch}))  # fmt: skip


@check
def _twice(h: Song) -> Iterator[Step]:
    """The very same clip on top of itself."""
    seen, extra = dict[Any, model.Clip](), list[tuple[model.Clip, model.Clip]]()
    for c in h.clips:
        k = (c.pattern, round(c.start, 3), round(c.bars, 3), round(c.offset, 3))
        if k in seen:
            extra.append((seen[k], c))
        else:
            seen[k] = c
    if extra:
        a, b = extra[0]
        where = (
            f"on tracks {a.lane + 1} and {b.lane + 1}" if a.lane != b.lane else "in the same spot"
        )
        more = f", and {len(extra) - 1} more like it" if len(extra) > 1 else ""
        yield Step("twice", "arrange", 55, 0.08, f"{h.pats[a.pattern].name} plays twice at once at bar {int(a.start) + 1}, {where}{more}",
                   "Two copies on top of each other are only louder, and they can cancel each other out.",
                   "Keep one", _drop_clips({c.id for _, c in extra}), show={"view": "playlist", "bar": int(a.start), "bars": max(1, math.ceil(a.bars)), "clips": [a.id, b.id]},
                   about=a.id)  # fmt: skip


@check
def _off_grid(h: Song) -> Iterator[Step]:
    """Clips a hair off the beat: too little to be meant, enough to be heard."""
    off = [c for c in h.clips if c.pattern not in h.audio
           and 0.002 < abs(c.start * 4 - round(c.start * 4)) / 4 < 0.03]  # fmt: skip
    if off:
        c = off[0]

        def run(d: Desk) -> None:
            ids = {x.id for x in off}
            for x in d.project.clips:
                if x.id in ids:
                    x.start = round(x.start * 4) / 4

        much = abs(c.start * 4 - round(c.start * 4)) / 4 * 240000 / h.tempo
        yield Step("off-beat", "arrange", 54, 0.05, f"{h.pats[c.pattern].name} starts {much:.0f} ms off the beat at bar {round(c.start) + 1}" + (f", and {len(off) - 1} more" if len(off) > 1 else ""),
                   "That close, it sounds like a mistake and not like a feel.", "Onto the beat", run,
                   show={"view": "playlist", "bar": max(0, int(c.start)), "bars": 1, "clips": [x.id for x in off]}, about=c.id)  # fmt: skip


@check
def _leftovers(h: Song) -> Iterator[Step]:
    """Clips that make no sound: muted, or with nothing in them. And patterns lying about."""
    song = h.song
    if not h.sounding or not song.rack:
        return
    quiet = [c for c in song.clips if c.mute and h.has.get(c.pattern)]
    if quiet and _whole(h):
        n = len(quiet)
        yield Step("muted", "arrange", 14, 0.03, f"{n} muted clip{'s'[: n != 1]}, the first at bar {int(min(c.start for c in quiet)) + 1}",
                   "They won't be in the finished song. Bring them back or let them go.", "Take them off" if n > 1 else "Take it off",
                   _drop_clips({c.id for c in quiet}), show={"view": "playlist", "clips": [c.id for c in quiet], "bar": int(min(c.start for c in quiet)), "bars": 1}, soft=True)  # fmt: skip
    if not any(x.solo for x in song.lanes):
        lanes = [i for i, x in enumerate(song.lanes) if x.mute and any(c.lane == i and h.has.get(c.pattern) for c in song.clips)]  # fmt: skip
        gone = [i for i in sorted(h.dead) if not song.rack[i].held and any(i in h.has[c.pattern] for c in song.clips if c.pattern in h.has)]  # fmt: skip
        if any(r.solo for r in song.rack) or any(s.solo for s in song.mixer.values()):
            gone = []
        who = [song.lanes[i].name for i in lanes] + [song.rack[i].name for i in gone]
        if who and _whole(h):
            yield Step("muted-track", "arrange", 15, 0.03, f"{names(who)} {'is' if len(who) == 1 else 'are'} on the playlist but can't be heard",
                       "Muted or turned all the way down. Check that it's meant that way before you export.",
                       show={"view": "playlist", "lanes": lanes} if lanes else {"view": "mixer", "insert": song.rack[gone[0]].insert or 0, "ch": gone[0]}, soft=True)  # fmt: skip
    empty = [c for c in song.clips if c.pattern in h.pats and not h.has.get(c.pattern)]
    if empty and not song.base:
        n = len(empty)
        yield Step("empty-clips", "arrange", 13, 0.02, f"{n} clip{'s'[: n != 1]} with no notes in {'them' if n > 1 else 'it'}",
                   "They only take up room.", "Clear them away" if n > 1 else "Clear it away", _drop_clips({c.id for c in empty}),
                   show={"view": "playlist", "clips": [c.id for c in empty], "bar": int(empty[0].start), "bars": 1}, soft=True)  # fmt: skip
    used = {c.pattern for a in song.every() for c in a.clips} | {j.pattern for j in song.jam}
    used |= {p.hum["twin"] for p in song.patterns if p.hum.get("twin")}
    loose = [p for p in song.patterns if p.id not in used and mainlist.heard_in(p) and not p.made
             and not p.genre and not p.id.startswith(arrange.MADE)]  # fmt: skip
    if loose and _whole(h):
        yield Step("unused", "arrange", 12, 0.02, f"{names(p.name for p in loose)} {'has' if len(loose) == 1 else 'have'} notes but {'is' if len(loose) == 1 else 'are'} nowhere in the song",
                   "An idea you forgot, or one you dropped? It could be your second verse.",
                   show={"view": "playlist", "pattern": loose[0].id}, soft=True)  # fmt: skip


# ── mixing ────────────────────────────────────────────────────────────────


def _mixable(h: Song) -> bool:
    return bool(h.song.rack) and bool(suite.plugins())


def _untouched(h: Song) -> bool:
    """No level was ever set and no effect ever added."""
    song, parts = h.song, [p for p in h.parts.values() if p.ch < OUTSIDE]
    strips = [song.mixer[k] for k in {str(song.rack[p.ch].insert or 0) for p in parts} | {"0"} if k in song.mixer]  # fmt: skip
    return all(
        song.rack[p.ch].volume is None or abs((song.rack[p.ch].volume or 0) - 0.78) < 0.006
        for p in parts
    ) and all(
        (s.volume is None or abs(s.volume - 0.8) < 0.006) and not any(s.effects.values())
        for s in strips
    )


@check
def _never_mixed(h: Song) -> Iterator[Step]:
    real = [p for p in h.parts.values() if p.ch < OUTSIDE]
    if not h.song.rack or len(real) < 3 or not _untouched(h):
        return
    notes = [p for p in real if p.group not in ("audio", "voice")]
    able = _mixable(h) and bool(notes)
    yield Step("no-mix", "mix", 46, 1, f"All {len(real)} levels are where they started, and there are no effects",
               "Every sound gets its own level, an EQ and a place. It takes a few seconds, and Undo takes it back." if able
               else "Bring the loudest one down first, then set the others around the kick.",
               "Finish the mix" if able else "", how="mix" if able else "", show={"view": "mix"})  # fmt: skip


@check
def _one_track(h: Song) -> Iterator[Step]:
    """Different kinds of parts on one mixer track, so none can be mixed by itself."""
    if not h.song.rack:
        return
    on: dict[int, list[Part]] = {}
    for p in h.parts.values():
        if p.ch < OUTSIDE:
            on.setdefault(h.song.rack[p.ch].insert or 0, []).append(p)
    for ins, some in on.items():
        if len(some) < 3 or len({p.group for p in some}) < 2:
            continue
        chans = [p.ch for p in some]

        def run(d: Desk, ins: int = ins, chans: list[int] = chans) -> None:
            song = d.project
            taken = {r.insert for r in song.rack if r.insert} | {int(k) for k in song.mixer}
            keep = ins and chans[0]
            for ch in chans:
                if ins and ch == keep:
                    continue
                free = next((i for i in range(1, 127) if i not in taken), 0)
                if not free:
                    raise ValueError("There are no free mixer tracks left")
                taken.add(free)
                r = song.rack[ch]
                # what was on the shared track stays on each of them: it sounds as it did
                old = song.mixer.get(str(ins)) if ins else None
                new = old.model_copy(deep=True) if old else model.Strip()
                new.name, new.color, new.fresh = r.name[:24], r.color, True
                song.mixer[str(free)], r.insert, r.fresh = new, free, True

        where = "go straight to the master" if not ins else f"share mixer track {ins}"
        yield Step("one-track", "mix", 48, 0.3, f"{names(p.name for p in some)} {where}",
                   "You can't turn, clean or place one of them without the others.", "Give each its own", run,
                   show={"view": "mixer", "insert": ins}, about=str(ins))  # fmt: skip
        return


def _voices(h: Song, pat: model.Pattern) -> list[knowledge.Voice]:
    """The parts the way those tips read them."""
    out: list[knowledge.Voice] = []
    called = {"hat": "hats", "openhat": "open", "tom": "tom", "cymbal": "ride"}
    for ch in sorted(pat.channels()):
        p = h.parts[ch]
        if p.group in ("voice", "fx", "audio"):
            continue
        strip = h.song.mixer.get(str(h.song.rack[ch].insert or -1))
        on = [f"{fx.name} {Path(fx.preset).stem}" for fx in strip.effects.values() if fx and fx.on] if strip else []  # fmt: skip
        out.append(knowledge.Voice(
            ch, called.get(p.kind, p.kind), p.name, making.notes_of(pat, ch), p.group == "drums", _side(h, ch),
            dress.on(h.song, ch) if p.group == "bass" else [],
            any(knowledge._SPACE.search(n) for n in on), any(knowledge._DUCKS.search(n) for n in on),  # pyright: ignore[reportPrivateUsage]
        ))  # fmt: skip
    return out


@check
def _heard_mix(h: Song) -> Iterator[Step]:
    """Create's own tips (knowledge.py), on the fullest eight bars of the song."""
    song = h.song
    if not song.rack or len(h.parts) < 2:
        return
    pat = h.together()
    vs = _voices(h, pat)
    rank = {"kick-bass": (45, 0.15), "low-chords": (44, 0.12), "bass-hall": (43, 0.12), "hats-loud": (42.5, 0.1),
            "masks": (38, 0.08), "dry-lead": (34, 0.05), "all-centre": (32, 0.08)}  # fmt: skip
    for name, (weight, cost) in rank.items():
        if name == "dry-lead" and h.genre in ("techno", "phonk", "boombap", "drill"):
            continue
        # only tunes hide each other: what lies under them is there to be covered
        some = [v for v in vs if h.parts[v.ch].group == "melody"] if name == "masks" else vs
        for t in knowledge.FIND[name](some, song, pat.steps()):
            ch, do, value = int(t.fix["channels"][0]), str(t.fix["do"]), float(t.fix.get("value", 1))  # fmt: skip
            p = h.parts[ch]
            if name == "low-chords" and p.group == "bass":
                continue
            if not _means(h, name, t.saw):
                continue
            fix = _notes(ch, lambda n: min(127, n + 12)) if do == "octave" else _turned(ch, do, value) if do in ("pan", "level") else _effect(ch, str(t.fix["what"]), value)  # fmt: skip
            if do == "fx" and not suite.plugins():
                fix = None
            yield Step(name, "mix", weight, cost, t.saw, t.why, t.label, fix, about=p.name, soft=weight < 35,
                       show={"view": "roll", "ch": ch, **_pattern(h, p)} if do == "octave" else _strip(h, ch))  # fmt: skip
            break


def _side(h: Song, ch: int) -> float:
    ins = h.song.rack[ch]
    strip = h.song.mixer.get(str(ins.insert or -1))
    return (ins.pan or 0) + ((strip.pan or 0) if strip else 0)


def _means(h: Song, name: str, saw: str) -> bool:
    """Is it a fault here, or how that is done? Many styles leave the kick and the bass on top of
    each other, and a pad under the chords is there to thicken them."""
    if name == "kick-bass":
        return not h.genre or genres.MIXED[h.genre][3] > 0
    if name == "masks":
        both = [p for p in h.tunes() if p.name in saw and p.group == "melody"]
        faders = [h.song.rack[p.ch].volume or 0.78 for p in both]
        sides = [_side(h, p.ch) for p in both]
        return len(both) == 2 and abs(faders[0] - faders[1]) <= 0.25 and abs(sides[0] - sides[1]) < 0.12  # fmt: skip
    if name == "hats-loud" and (much := re.search(r"about (\d+) dB", saw)):
        return int(much[1]) >= 11  # one hit says less than a whole part: only when it is plain
    return True


def _turned(ch: int, do: str, value: float) -> Fix:
    def run(d: Desk) -> None:
        ins = d.project.rack[ch]
        if do == "pan":
            ins.pan = value
        else:
            ins.volume = round(value / 100, 3)
        ins.fresh = True

    return run


@check
def _wide_lows(h: Song) -> Iterator[Step]:
    for p in [*h.of("bass"), *(q for q in h.of("drums") if q.kind == "kick")]:
        ins = h.song.rack[p.ch]
        strip = h.song.mixer.get(str(ins.insert or -1))
        pan = _side(h, p.ch)
        wide = [k for k, fx in strip.effects.items() if fx and fx.on and fx.mix >= 0.5
                and re.search(r"(?i)chorus|dimension|wide", f"{fx.name} {Path(fx.preset).stem}")] if strip else []  # fmt: skip
        if abs(pan) > 0.12:

            def centre(d: Desk, ch: int = p.ch) -> None:
                r = d.project.rack[ch]
                r.pan, r.fresh = 0.0, True
                s = d.project.mixer.get(str(r.insert or -1))
                if s and s.pan:
                    s.pan, s.fresh = 0.0, True

            yield Step("low-side", "mix", 43.5, 0.1, f"{p.name} sits {abs(pan) * 100:.0f}% to the {'left' if pan < 0 else 'right'}",
                       "Low notes belong in the middle: both speakers push them, and in a club they stay whole.",
                       "To the middle", centre, show=_strip(h, p.ch), about=p.name)  # fmt: skip
            return
        if wide and p.group == "bass":

            def off(d: Desk, ch: int = p.ch, slots: tuple[str, ...] = tuple(wide)) -> None:
                s = d.project.mixer[str(d.project.rack[ch].insert)]
                for k in slots:
                    if fx := s.effects.get(k):
                        fx.mix, fx.fresh = 0.2, True

            fx = strip.effects[wide[0]] if strip else None
            yield Step("low-wide", "mix", 41, 0.08, f"{p.name} is spread wide: {Path(fx.preset).stem if fx else ''} at {(fx.mix if fx else 0) * 100:.0f}%",
                       "Wide lows get weak on a phone or in a club, where left and right become one.",
                       "Most of it off", off, show=_strip(h, p.ch), about=p.name)  # fmt: skip
            return


@check
def _bare_voice(h: Song) -> Iterator[Step]:
    for p in h.of("voice"):
        if p.ch >= OUTSIDE:
            continue
        ins = h.song.rack[p.ch]
        strip = h.song.mixer.get(str(ins.insert)) if ins.insert else None
        if strip and any(strip.effects.values()):
            continue

        def run(d: Desk, ch: int = p.ch) -> None:
            dress.vocal(d.project, ch, h.genre or "house")

        yield Step("bare-voice", "mix", 47, 0.2, f"{p.name} is as it was recorded: nothing on its mixer track",
                   "A cut in the lows, a steady level and a little space make it sit in the song.", "Dress it",
                   run if suite.plugins() else None, show=_strip(h, p.ch), about=p.name)  # fmt: skip
        return


# ── mastering and what comes out ──────────────────────────────────────────


@check
def _no_lid(h: Song) -> Iterator[Step]:
    if not _mixable(h) or not _whole(h) or _untouched(h):
        return
    have = mixing._have(h.song, 0)  # pyright: ignore[reportPrivateUsage]
    if any(n.startswith((*mixing.LIDS, "Grip")) for n in have.values()):
        return
    last = genres.MIXED[h.genre][4] if h.genre else "Finished"

    def run(d: Desk) -> None:
        put = mixing._onto(0, have, [f"Cold Press: {last}"])  # pyright: ignore[reportPrivateUsage]
        if not put:
            raise ValueError("The master's ten slots are full")
        d.project = edits.apply(d.project, put)

    yield Step("no-limiter", "master", 28, 0.5, "Nothing on the master holds the loudest moments",
               "Drums and bass on the same beat add up. A limiter keeps them from cracking and lifts the rest.",
               "Add a limiter", run, show={"view": "mixer", "insert": 0})  # fmt: skip


@check
def _master_up(h: Song) -> Iterator[Step]:
    s = h.song.mixer.get("0")
    if s is None or s.volume is None or s.volume <= 0.83:
        return

    def run(d: Desk) -> None:
        d.project.mixer["0"].volume = 0.8

    yield Step("master-up", "master", 39, 0.3, f"The master fader is at {s.volume * 100:.0f}%, above its zero mark at 80%",
               "It lifts everything after the limiter, so the peaks crack. Turn the parts up instead.",
               "Back to zero", run, show={"view": "mixer", "insert": 0})  # fmt: skip


# ── the file: what was measured, saved and exported ───────────────────────


def _card() -> Path:
    return fruity_home() / "next.json"


def _read() -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        got = json.loads(_card().read_text(encoding="utf-8"))
        if isinstance(got, dict):
            return cast("dict[str, Any]", got)
    return {}


def _write(card: dict[str, Any]) -> None:
    for k in ("files", "loud"):  # the last few songs are enough
        some = cast("dict[str, Any]", card.get(k) or {})
        card[k] = dict(list(some.items())[-40:])
    with contextlib.suppress(OSError):
        tmp = _card().with_suffix(".tmp")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(card), encoding="utf-8")
        tmp.replace(_card())


def _exported(name: str) -> float:
    """When this song was last made into a file, or 0."""
    from fruitylang.studio.export import _literal  # pyright: ignore[reportPrivateUsage]
    from fruitylang.studio.files import safe_name

    folder, stem, last = fruity_home() / "Exports", safe_name(name), 0.0
    if folder.is_dir():
        for f in folder.glob(f"{_literal(stem)}*"):
            rest = f.stem[len(stem) :] if f.is_file() else f.name[len(stem) :]
            if re.fullmatch(r"( \d+)?", rest):
                with contextlib.suppress(OSError):
                    last = max(last, f.stat().st_mtime)
    return last


def _file(studio: Studio, h: Song, mark: str, steps: list[Step]) -> list[Step]:
    """Loudness as it was measured, saving and exporting."""
    out, card, name = list[Step](), _read(), h.song.name
    files, loud = dict(card.get("files") or {}), dict(card.get("loud") or {})
    at, known = _exported(name), cast("dict[str, Any]", files.get(name) or {})
    met = dict(getattr(studio.exporter, "met", None) or {})
    if at and at > float(known.get("at") or 0) + 0.001:
        # a file appeared since: it is the song as it is now, unless that was changed after it
        with contextlib.suppress(OSError):
            still = at >= studio.path.stat().st_mtime - 0.5
            known = {"at": at, "mark": mark, **met} if still else {"at": at, "mark": ""}
            files[name] = known
            _write({**card, "files": files, "loud": loud})
    fresh = bool(at) and known.get("mark") == mark
    was = (
        "Changed since you last exported it"
        if known.get("mark")
        else "The last file may not be the song as it is now"
    )
    level = cast(
        "dict[str, float] | None", loud.get(mark) or (known if fresh and "loud" in known else None)
    )
    done = _whole(h) or (bool(h.of("audio", "voice")) and h.seconds > MIN_SECONDS)
    if level and done:
        if level["peak"] > CLIPS:
            out.append(Step("clipping", "master", 41, 0.6, f"It peaks at {level['peak']:+.1f} dB, above the top",
                            "Whatever goes over 0 is cut off, and you hear it crack. The export can hold it at -1 dB.",
                            "Export it held down", how="export", with_={"loud": "stream"}, show={"view": "mixer", "insert": 0}))  # fmt: skip
        elif level["loud"] < QUIET:
            out.append(Step("too-quiet", "master", 27, 0.4, f"It came out at {level['loud']:.0f} LUFS",
                            "Streaming services play songs at about -14. Yours would sound small next to them.",
                            "Export it for streaming", how="export", with_={"loud": "stream"}, show={"view": "export"}))  # fmt: skip
    elif done and not level and not any(s.stage == "mix" and s.cost >= 1 for s in steps):
        out.append(Step("measure", "master", 9, 0.4, "How loud it is hasn't been measured since the last change",
                        "Good to know before it goes out: too quiet sounds small, too loud cracks.", "Measure it", how="measure",
                        show={"view": "export"}, soft=True))  # fmt: skip
    if songs.music(h.song) and len(h.parts) >= 2:
        state = studio.songbox.state()
        if not state["path"]:
            out.append(Step("save", "export", 30 if h.end >= 16 else 11, 0.4, f"{h.end} bars, {len(h.parts)} parts, and it isn't saved as a song yet",
                            "Then it has a name and a file, and a new song can't take its place.", "Save it", how="save",
                            show={"view": "song"}, soft=h.end < 16))  # fmt: skip
        elif state["changed"]:
            out.append(Step("save-again", "export", 10, 0.2, f"Changed since you saved {Path(state['path']).stem}",
                            "The file still has the old version.", "Save it", how="save", show={"view": "song"}, soft=True))  # fmt: skip
        if name.strip().lower() in ("", "untitled", "new song") and done:
            out.append(Step("name", "export", 8, 0.1, "It has no name yet", "The file is called what the song is called.",
                            show={"view": "song"}, soft=True))  # fmt: skip
    if done and not fresh:
        open_ = [s for s in steps if not s.soft]
        out.append(Step("export", "export", 20, 0.5, was if at else "It has never been exported",
                        "Listen to the file in the car, on a phone and next day. You'll hear what's left to do." if open_
                        else "Everything I can check is in place. Make the file and hear it somewhere else.",
                        "Export it", how="export", show={"view": "export"}, soft=bool(open_)))  # fmt: skip
    elif not done:
        out.append(Step("not-yet", "export", -1, 1, "", ""))
    return out


# ── all of it ─────────────────────────────────────────────────────────────


def read(song: model.Project) -> tuple[Song, list[Step]]:
    """The song, and what the checks find in it, best first."""
    h = Song(song)
    found: list[Step] = []
    for f in CHECKS:
        try:
            found += list(f(h))
        except Exception:  # one check that stumbles must not take the others with it
            log.exception("next: %s", getattr(f, "__name__", "?"))
    return h, _settle(h, found)


def _settle(h: Song, found: list[Step]) -> list[Step]:
    """What follows from what: while something bigger is open, the small things wait."""
    ids = {s.id for s in found}
    out: list[Step] = []
    for s in found:
        if (
            "no-mix" in ids
            and s.stage == "mix"
            and s.id not in ("no-mix", "one-track", "low-chords", "low-side")
        ):
            continue  # mixing it sees to those
        if ids & {"one-loop", "short"} and s.id in ("no-limiter", "no-moves"):
            continue
        if "same-long" in ids and s.id in ("no-break", "no-warning"):
            continue
        if s.how == "" and s.label and s.fix is None:
            s = replace(s, label="")
        out.append(s)
    return sorted(out, key=lambda s: -s.weight)


def far(h: Song, steps: list[Step]) -> dict[str, float]:
    """How far each stage is, 0 to 1."""
    out = {k: round(max(0.0, 1 - sum(s.cost for s in steps if s.stage == k)), 2) for k in STAGES}
    if not h.sounding:
        return {**dict.fromkeys(STAGES, 0.0), "idea": out["idea"]}
    few = min(1.0, len([p for p in h.parts.values() if p.group != "fx"]) / 3)
    if not h.of("audio", "voice"):
        out["build"] = round(min(out["build"], few), 2)
    if len(h.parts) < 2 and not h.of("audio", "voice"):
        out["arrange"] = out["mix"] = 0.0
    if not _whole(h) and not (h.of("audio", "voice") and h.seconds > MIN_SECONDS):
        out["arrange"] = min(out["arrange"], 0.3)
        out["master"] = 0.0
    return out


def look(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{}: {"song", "rev", "far": 0 to 1, "stages": {stage: 0 to 1}, "steps": [{"id", "key", "stage",
    "saw", "why", "act": {"label", "how", ...} or null, "show", "soft"}]}, best first.
    {"fix": key}: do that step's change; {"clips", "patterns"} say what it touched.
    {"measure": true}: how loud the song is, worked out in the background (``job`` events)."""
    if body.get("measure"):
        return _measure(studio)
    if body.get("fix"):
        return _do(studio, str(body["fix"]))
    with studio.lock:
        song, rev = studio.project, studio.rev  # a change puts another one in its place
    h, steps = read(song)
    steps = sorted([*steps, *_file(studio, h, songs.mark(song), steps)], key=lambda s: -s.weight)
    part = far(h, steps)
    told = [s.told() for s in steps if s.saw]
    whole = sum(SHARE[k] * v for k, v in part.items())
    return {"song": studio.song, "name": song.name, "rev": rev, "far": round(whole, 3), "stages": part,
            "style": h.style, "bars": h.end, "steps": told}  # fmt: skip


def _do(studio: Studio, key: str) -> dict[str, Any]:
    with studio.lock:
        song = studio.project
        _, steps = read(song)
        step = next((s for s in steps if s.fix and s.told()["key"] == key), None)
        if step is None or step.fix is None:
            raise ValueError("That is done already")
        d = Desk(song)
        step.fix(d)
        new = model.Project.model_validate(d.project.model_dump())
        diff = edits.diff(song, new)
        if new == song:
            raise ValueError("Nothing to change")
        studio.put(new.model_dump())
    return {"said": step.label, "changed": diff}


def _measure(studio: Studio) -> dict[str, Any]:
    """The song is played through in another process, with no file made of it."""
    files, song = studio.files, studio.project.model_copy(deep=True)
    if not song.clips and not song.outside:
        raise ValueError("The playlist is empty, so there's nothing to measure yet")
    if files.busy:
        raise ValueError("still busy with the last job")
    files.busy, mark = "Measuring", songs.mark(song)
    say = files._say  # pyright: ignore[reportPrivateUsage]

    def tell(what: str, text: str = "", **more: Any) -> None:
        say(what, text=text.replace("Exporting", "Listening"), **more)

    def run() -> None:
        try:
            out = studio.exporter
            work = fruity_home() / "cache" / "export"
            out._sound(song, [], False, work, "measure", tell, "cd", "mix")  # pyright: ignore[reportPrivateUsage]
            met = dict(out.met)
            card = _read()
            loud = dict(card.get("loud") or {})
            loud.pop(mark, None)
            loud[mark] = met
            _write({**card, "loud": loud})
            files.busy = ""
            say("done", text=f"{met['loud']:g} LUFS, peaks at {met['peak']:g} dB", files=[])
        except Exception as e:
            log.exception("measure")
            files.busy = ""
            say("error", text=str(e)[:300])

    threading.Thread(target=run, name="fruity-measure", daemon=True).start()
    return {"started": True}
