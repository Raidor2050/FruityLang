# ruff: noqa: E501 -- sentences
"""Changing the main playlist from the Create tab, by what was said (mainsay.py has the words).

Clips are moved, copied, quantized, muted, cut and made longer; sections are put in another order;
parts are written for the main playlist alone. Create's own playlist is left as it is: a pattern
that both use is copied before its notes change. A part that shares its clips with others ("the
bass" of a loop with everything in it) gets clips of its own first, and the song sounds the same.
"""

from __future__ import annotations

import contextlib
import math
import threading
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import arrange, bounce, create, drums, jam, model, singing
from fruitylang.studio import patterns as re
from fruitylang.studio.edits import new_id
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from fruitylang.studio.service import Studio

Item = model.Clip | model.Automation | model.Outside
Plan = dict[str, Any]
EDGE = 1e-6
# what a part of the song is called here -> the names it may have on the playlist
CALLED = {"intro": r"intro|start", "verse": r"verse", "chorus": r"chorus|hook|main",
          "drop": r"drop|main", "build": r"build|rise", "breakdown": r"break",
          "bridge": r"bridge", "outro": r"outro|end"}  # fmt: skip
SOUND = ("louder", "quieter", "pan", "level", "fx", "dry", "sound")  # of the channel: both share it
NOTES = ("tune", "busier", "simpler", "octave", "swing", "human", "tight", "quick", "slow", "reverse",
         "harmony", "roll", "fill", "transpose", "short", "long", "broken", "strum", "sevenths", "lock", "thin")  # fmt: skip
LOW = ("bass", "sub", "808", "log")


class _Desk:
    """A song to work on with Create's own tools, before any of it is the Studio's."""

    def __init__(self, song: model.Project) -> None:
        self.lock, self.project = threading.RLock(), song

    def put(self, doc: dict[str, Any], **_how: Any) -> dict[str, Any]:
        self.project = model.Project.model_validate(doc)
        return {}


def _bars(n: float) -> str:
    if n < 1 and (n * 4).is_integer():
        beats = int(n * 4)
        return f"{beats} beat{'s' if beats > 1 else ''}"
    return f"{n:g} bar{'' if n == 1 else 's'}"


def _bar(at: float) -> str:
    beat = (at % 1) * 4
    return f"bar {int(at) + 1}" + (f", beat {beat + 1:g}" if beat > 0.01 else "")


def spots(song: model.Project, want: Plan) -> list[model.Section]:
    """The sections of the main playlist that are meant."""
    have = arrange.sections(song)
    said = str(want.get("called") or want["section"])
    if want["section"] in CALLED:
        got = [s for s in have if re.search(rf"\b{re.escape(said)}", s.name.lower())]
        likely = rf"\b(?:{CALLED[want['section']]})"
        got = got or [s for s in have if re.search(likely, s.name.lower())]
    else:  # a letter
        got = [s for s in have if s.name.upper().removeprefix("SECTION ") == want["section"]]
    if not got:
        names = ", ".join(dict.fromkeys(s.name for s in have))
        there = f". It has: {names}" if names else ": it's empty"
        raise ValueError(f"There's no {said} on the main playlist{there}")
    if want.get("every"):
        return got
    nth = int(want.get("nth") or 1)
    if not -len(got) <= nth - (nth > 0) < len(got):
        raise ValueError(f"The main playlist has only {len(got)} of those")
    return [got[nth - 1 if nth > 0 else nth]]


def bar_of(song: model.Project, to: Plan, size: float = 0, end: float | None = None) -> float:
    """The bar a place is at. `size`: how long the thing is that goes before something."""
    if "bar" in to:
        at = float(to["bar"])
    elif to.get("end"):
        at = float(song.length() if song.clips or song.automation else 0) if end is None else end
    else:
        s = spots(song, to)[0]
        side = to.get("side", "at")
        at = (
            s.start + s.bars if side == "after" else s.start - size if side == "before" else s.start
        )
    if not 0 <= at < model.MAX_BARS:
        raise ValueError(f"The playlist goes from bar 1 to {model.MAX_BARS}")
    return at


def make_room(song: model.Project, at: float, bars: float) -> bool:
    """So many bars free at this place, by moving what comes after it. False: they were free."""
    work = _Work(song, {}, {})
    if not any(x.start < at + bars - EDGE and x.start + x.bars > at + EDGE for x in work.items()):
        return False
    if max(x.start + x.bars for x in work.items()) + bars > model.MAX_BARS:
        raise ValueError(f"The playlist ends at bar {model.MAX_BARS}")
    marks = arrange.sections(song) if song.sections else []
    work.cut(at)
    for x in work.items():
        if x.start >= at - EDGE:
            x.start = round(x.start + bars, 6)
    song.sections = [
        s.model_copy(update={"start": s.start + bars}) if s.start >= at - EDGE else s for s in marks
    ]
    return True


class _Work:
    def __init__(self, song: model.Project, plan: Plan, body: dict[str, Any]) -> None:
        self.song = song
        self.plan: Plan = plan
        self.body = body
        self.more = ""  # a small line under what is said
        self.touched: list[str] = []
        self.still = False  # nothing had to change
        w: Plan = plan.get("window") or {}
        if w.get("now"):  # "for four bars": from where the song is
            at = body.get("at")
            if at is None and plan.get("act") != "add":
                raise ValueError(
                    f"From where? Say \u201cfrom bar 9 for {_bars(w['for'])}\u201d, or say it while the song plays"
                )
            a = float(max(0, math.floor(float(at or 0) + EDGE)))
            self.plan = plan = {**plan, "window": {"from": a, "to": a + float(w["for"])}}

    # ── which clips ───────────────────────────────────────────────────────

    def items(self) -> list[Item]:
        s = self.song
        return [*s.clips, *s.automation, *(o for o in s.outside if o.sound)]

    def window(self) -> tuple[float, float] | None:
        w, end = self.plan.get("window"), float(self.song.length())
        if not w:
            return None
        if "section" in w:
            s = spots(self.song, w)[0]
            return s.start, s.start + float(w.get("for") or s.bars)
        if "first" in w:
            return 0.0, float(w["first"])
        if "last" in w:
            return max(0.0, end - w["last"]), end
        a, b = float(w.get("from", 0)), float(w.get("to", end))
        if b <= a:
            raise ValueError(f"The main playlist ends at bar {int(end)}")
        return a, b

    def windows(self) -> list[tuple[float, float]]:
        w = self.plan.get("window")
        if w and w.get("every"):
            return [(s.start, s.start + float(w.get("for") or s.bars)) for s in spots(self.song, w)]
        one = self.window()
        return [one] if one else []

    def choose(self, cut: bool = True) -> list[Item]:
        """The clips that are meant, cut at the edges of the stretch that is named."""
        if not self.items():
            raise ValueError("The main playlist is empty. Send a loop there first")
        plan, spans = self.plan, self.windows()
        where: Plan = plan.get("window") or {}
        touch = bool(where.get("touch"))
        if cut and not touch:
            for a, b in spans:
                self.cut(a)
                self.cut(b)
        pool = [
            x for x in self.items()
            if not spans or any(
                (x.start < b - EDGE and x.start + x.bars > a + EDGE) if touch or not cut
                else a - EDGE <= x.start < b - EDGE for a, b in spans)
        ]  # fmt: skip
        if touch:  # "from bar 5 to bar 9": what begins there, or else what plays there
            pool = [x for x in pool if any(a - EDGE <= x.start < b for a, b in spans)] or pool
        if plan.get("tracks"):
            pool = [x for x in pool if x.lane in plan["tracks"]]
        if plan.get("but"):
            pool = self.all_but(pool)
        elif plan.get("parts"):
            pool = self.of_parts(pool)
        elif plan.get("this"):
            ids = {
                str(i)
                for i in cast("list[Any]", self.body.get("selected") or self.body.get("last") or [])
            }
            pool = [x for x in pool if _id(x) in ids]
            if not pool:
                raise ValueError("Click a clip on the playlist first, or say which part")
        elif plan.get("name"):
            pool = self.called(pool, str(plan["name"]))
        if not pool:
            raise ValueError(f"{self.label()}: nothing there on the main playlist")
        return pool

    def called(self, pool: list[Item], name: str) -> list[Item]:
        """By a track's or a pattern's own name."""
        words = name.split()

        def fits(other: str) -> bool:
            low = re.sub(r"[^a-z0-9]+", " ", other.lower())
            return all(re.search(rf"\b{re.escape(w)}", low) for w in words)

        lanes = {i for i, x in enumerate(self.song.lanes) if fits(x.name)}
        got = [x for x in pool if x.lane in lanes]
        for x in pool:
            pat = self.song.pattern(x.pattern) if isinstance(x, model.Clip) else None
            title = pat.name if pat else getattr(x, "name", "")
            if x not in got and title and fits(title):
                got.append(x)
        if not got:
            raise ValueError(f"Nothing on the main playlist is called \u201c{name}\u201d")
        return got

    def channels(self, pat: model.Pattern, parts: list[str], loose: bool = False) -> set[int]:
        return channels_of(self.song, pat, parts, loose)

    def of_parts(self, pool: list[Item]) -> list[Item]:
        parts = [str(p) for p in self.plan["parts"]]
        for loose in (False, True):
            got: list[Item] = []
            split: dict[tuple[str, int], tuple[str, str]] = {}
            for x in pool:
                name = self.song.lanes[x.lane].name.lower() if x.lane < len(self.song.lanes) else ""
                pat = self.song.pattern(x.pattern) if isinstance(x, model.Clip) else None
                mine = self.channels(pat, parts, loose) if pat else set[int]()
                if pat and mine and mine != heard_in(pat):
                    got.append(self.apart(cast("model.Clip", x), pat, mine, split))
                elif mine or any(_is(name, p) if p != "drums" else "drum" in name for p in parts):
                    got.append(x)
            if got:
                return got
        raise ValueError(f"{self.label()}: not on the main playlist")

    def all_but(self, pool: list[Item]) -> list[Item]:
        """Everything else: a part that is to stay gets clips of its own where it shares them."""
        but: Plan = self.plan["but"]
        parts = [str(k) for k in cast("list[Any]", but.get("parts") or [])]
        tracks = {int(k) for k in cast("list[Any]", but.get("tracks") or [])}
        pats = {p.id: p for p in self.song.patterns}

        def theirs(x: Item, loose: bool) -> set[int]:
            pat = pats.get(x.pattern) if isinstance(x, model.Clip) else None
            return self.channels(pat, parts, loose) if pat and parts else set()

        def named(x: Item) -> bool:
            name = self.song.lanes[x.lane].name.lower() if x.lane < len(self.song.lanes) else ""
            return any(_is(name, p) if p != "drums" else "drum" in name for p in parts)

        every = self.items()
        loose = not any(theirs(x, False) or named(x) for x in every)
        if parts and loose and not any(theirs(x, True) for x in every):
            raise ValueError(f"{called(parts)}: not on the main playlist")
        got: list[Item] = []
        split: dict[tuple[str, int], tuple[str, str]] = {}
        for x in pool:
            if x.lane in tracks or isinstance(x, model.Automation):
                continue
            mine = theirs(x, loose)
            pat = pats.get(x.pattern) if isinstance(x, model.Clip) else None
            if pat and mine and mine != heard_in(pat):
                self.apart(cast("model.Clip", x), pat, mine, split, called(parts))
                got.append(x)  # what is left in it
            elif not mine and not named(x):
                got.append(x)
        if not got:
            raise ValueError("There's nothing else there on the main playlist")
        return got

    def apart(self, clip: model.Clip, pat: model.Pattern, mine: set[int],
              done: dict[tuple[str, int], tuple[str, str]], label: str = "") -> model.Clip:  # fmt: skip
        """These channels of a clip as a clip of their own, on another track."""
        key = (pat.id, clip.lane)
        if key not in done:
            two = [jam.only_of(pat, mine), jam.only_of(pat, pat.channels() - mine)]
            for one, name in zip(
                two, (f"{pat.name} · {label or self.label()}", pat.name), strict=True
            ):
                assert one is not None
                one.id, one.name, one.color = new_id("p"), jam.free_name(self.song, name), pat.color
                self.song.patterns.append(one)
            done[key] = (cast("model.Pattern", two[0]).id, cast("model.Pattern", two[1]).id)
        lane = self.free_lane(label or self.label(), clip.start, clip.start + clip.bars)
        quiet = self.song.lanes[clip.lane].mute and not self.song.lanes[lane].mute
        new = clip.model_copy(
            update={
                "id": new_id("c"),
                "pattern": done[key][0],
                "lane": lane,
                "mute": clip.mute or quiet,
            }
        )
        clip.pattern = done[key][1]
        self.song.clips.append(new)
        return new

    def free_lane(self, name: str, a: float, b: float) -> int:
        lane = jam.lane_for(self.song, name, a, b, drums.first_free(self.song))
        if lane >= drums.MAX_LANES:
            raise ValueError("there are no free tracks left on the playlist")
        self.lanes_to(lane)
        if re.fullmatch(r"Track( \d+)?", self.song.lanes[lane].name.strip()):
            self.song.lanes[lane].name = name[:40]
        return lane

    def lanes_to(self, lane: int) -> None:
        while len(self.song.lanes) <= lane:
            self.song.lanes.append(model.Lane(name=f"Track {len(self.song.lanes) + 1}"))

    def cut(self, at: float, only: set[str] | None = None) -> int:
        """Every clip that plays across this bar, in two. How many."""
        size, n = {p.id: p.bars for p in self.song.patterns}, 0
        for c in list(self.song.clips):
            if (only is None or c.id in only) and c.start + EDGE < at < c.start + c.bars - EDGE:
                rest = c.model_copy(update={
                    "id": new_id("c"), "start": at, "bars": round(c.start + c.bars - at, 6),
                    "offset": round((c.offset + at - c.start) % size.get(c.pattern, 1), 6),
                })  # fmt: skip
                self.song.clips.append(rest)
                c.bars = round(at - c.start, 6)
                n += 1
        return n

    def drop(self, gone: list[Item]) -> None:
        ids = {id(x) for x in gone}
        s = self.song
        s.clips = [x for x in s.clips if id(x) not in ids]
        s.automation = [x for x in s.automation if id(x) not in ids]
        s.outside = [x for x in s.outside if id(x) not in ids]

    def label(self) -> str:
        """What it is about, as it is told."""
        p = self.plan
        if p.get("but"):
            but = [called(p["but"]["parts"]).lower()] if p["but"].get("parts") else []
            but += [f"track {i + 1}" for i in cast("list[int]", p["but"].get("tracks") or [])]
            return f"Everything but {'the ' if p['but'].get('parts') else ''}{' and '.join(but)}"
        if p.get("parts"):
            return called(p["parts"])
        if p.get("tracks"):
            nums = [str(i + 1) for i in p["tracks"]]
            return f"Track{'s' if len(nums) > 1 else ''} {' and '.join(nums)}"
        if p.get("name"):
            return str(p["name"]).capitalize()
        w: Plan = p.get("window") or {}
        if "section" in w:
            return f"The {w['called']}"
        if "from" in w and "to" in w:
            a, b = int(w["from"]) + 1, int(w["to"])
            return f"Bar {a}" if a == b else f"Bars {a} to {b}"
        return "That clip" if p.get("this") else "Everything"

    def inside(self) -> str:
        """Where, when it isn't what the label says already."""
        w: Plan = self.plan.get("window") or {}
        if not w or self.label().startswith(("The ", "Bar")):
            return ""
        if "section" in w:
            return f" in {'every' if w.get('every') else 'the'} {w['called']}"
        if "from" in w:
            if w.get("to") == w["from"] + 1:
                return f" in bar {int(w['from']) + 1}"
            return f" from bar {int(w['from']) + 1}" + (f" to {int(w['to'])}" if "to" in w else "")
        if 1 in (w.get("first"), w.get("last")):
            return f" in the {'first' if 'first' in w else 'last'} bar"
        return (
            f" in the {'first' if 'first' in w else 'last'} {w.get('first') or w.get('last')} bars"
        )

    # ── what is done ──────────────────────────────────────────────────────

    def settle(self, some: list[Item]) -> None:
        """Moved onto clips of others: onto a free track instead."""
        mine = {id(x) for x in some}
        others = [x for x in self.items() if id(x) not in mine]
        for lane in sorted({x.lane for x in some}):
            here = [x for x in some if x.lane == lane]
            hit = any(
                o.lane == lane and o.start < x.start + x.bars - EDGE and o.start + o.bars > x.start + EDGE
                for o in others for x in here
            )  # fmt: skip
            if hit:
                a, b = min(x.start for x in here), max(x.start + x.bars for x in here)
                named = lane < len(self.song.lanes) and not {"track", "tracks_by"} & set(self.plan)
                name = self.song.lanes[lane].name if named else self.label()
                # their own place is free once they are gone from it
                to = self.free_lane(name, a, b)
                for x in here:
                    self.onto(x, to)
                self.more = f"On track {to + 1}: track {lane + 1} plays something else there"

    def onto(self, x: Item, lane: int) -> None:
        """To another track, as quiet as it was."""
        was = x.lane < len(self.song.lanes) and self.song.lanes[x.lane].mute
        self.lanes_to(lane)
        if was and not self.song.lanes[lane].mute:
            x.mute = True
        x.lane = lane

    def shift(self, some: list[Item], by: float) -> float:
        by = max(by, -min(x.start for x in some))
        if max(x.start + x.bars for x in some) + by > model.MAX_BARS:
            raise ValueError(f"The playlist ends at bar {model.MAX_BARS}")
        for x in some:
            x.start = round(x.start + by, 6)
        return by

    def order(self, names: list[model.Section]) -> None:
        arrange.restack(self.song, [(s.name, s.start, s.bars) for s in names])

    def move(self) -> str:
        p, song = self.plan, self.song
        if not {"to", "by", "track", "tracks_by"} & set(p):
            raise ValueError(
                "Say where: \u201cto bar 9\u201d, \u201c4 bars later\u201d, \u201cto track 3\u201d"
            )
        if p.get("whole") and ("to" in p or "by" in p):
            return self.move_section()
        some = self.choose()
        whole, told = len(some) == len(self.items()), ""
        if "track" in p or "tracks_by" in p:
            top = min(x.lane for x in some)
            by = int(p["track"]) - top if "track" in p else int(p["tracks_by"])
            by = max(by, -top)
            if not by:
                raise ValueError(f"{self.label()}: on track {top + 1} already")
            if max(x.lane for x in some) + by >= drums.MAX_LANES:
                raise ValueError("There are no tracks that far down")
            rows = {x.lane for x in some}
            mine = {id(x) for x in some}
            lone = len(rows) == 1 and not any(
                x.lane == top and id(x) not in mine for x in self.items()
            )
            if lone:  # a whole track: it changes places with what is there
                busy = any(x.lane == top + by for x in self.items())
                self.lanes_to(max(top, top + by))
                for x in self.items():
                    x.lane = {top: top + by, top + by: top}.get(x.lane, x.lane)
                one = self.song.lanes
                one[top], one[top + by] = one[top + by], one[top]
                if busy:
                    self.more = f"{one[top].name} is on track {top + 1} now"
                elif re.fullmatch(r"Track \d+", one[top].name):
                    one[top].name = f"Track {top + 1}"
            else:
                for x in some:
                    self.onto(x, x.lane + by)
            told = f"track {top + by + 1}"
        if "by" in p:
            by = self.shift(some, float(p["by"]))
            if not by:
                raise ValueError("It starts at bar 1 already")
            told = f"{_bars(abs(by))} {'later' if by > 0 else 'earlier'}"
            if whole:
                self.marks(by)
        elif "to" in p:
            a, b = min(x.start for x in some), max(x.start + x.bars for x in some)
            mine = {id(x) for x in some}
            rest = [x.start + x.bars for x in self.items() if id(x) not in mine]
            at = bar_of(song, p["to"], b - a, math.ceil(max(rest, default=0)))
            if not {"track", "tracks_by"} & set(p) and abs(at - a) < EDGE:
                self.still = True
                return f"{self.label()}{self.inside()}: at {_bar(at)} already"
            self.shift(some, at - a)
            if whole:
                self.marks(at - a)
            told = _bar(at)
        self.settle(some)
        self.see(some)
        if "to" not in p and "by" not in p:
            told = f"track {min(x.lane for x in some) + 1}"
        return f"{self.label()}{self.inside()}: {told}"

    def marks(self, by: float) -> None:
        for s in self.song.sections:
            s.start = max(0.0, round(s.start + by, 6))

    def move_section(self) -> str:
        """A section goes somewhere: the others close up behind it and make room."""
        p, song = self.plan, self.song
        have = arrange.sections(song)
        this = next(s for s in have if s.start == spots(song, p["window"])[0].start)
        rest = [s for s in have if s is not this]
        to: Plan = p.get("to") or {}
        i = have.index(this)
        if "by" in p:
            far = this.start + float(p["by"])
            at = sum(
                1 for s in rest if s.start + s.bars / 2 <= far + (this.bars if p["by"] > 0 else 0)
            )
            at = min(at, i - 1) if p["by"] < 0 else max(at, i + 1)
        elif to.get("end"):
            at = len(rest)
        elif "bar" in to:
            at = sum(1 for s in rest if s.start + s.bars / 2 <= to["bar"])
        else:
            other = spots(song, to)[0]
            if other.start == this.start:
                raise ValueError("That's the same section")
            at = next(k for k, s in enumerate(rest) if s.start == other.start)
            at += to.get("side") == "after"
        at = max(0, min(len(rest), at))
        if at == i:
            raise ValueError(f"The {p['window']['called']} is there already")
        rest.insert(at, this)
        self.order(rest)
        new = song.sections[at]
        self.see([c for c in song.clips if new.start - EDGE <= c.start < new.start + new.bars])
        return f"{this.name}: now from {_bar(new.start)}"

    def swap(self) -> str:
        have = arrange.sections(self.song)
        if len(self.plan["sections"]) != 2:
            raise ValueError("Say which two: “swap the verse and the drop”")
        a, b = (spots(self.song, s)[0].start for s in self.plan["sections"])
        i, k = (next(n for n, s in enumerate(have) if s.start == x) for x in (a, b))
        if i == k:
            raise ValueError("That's the same section twice")
        have[i], have[k] = have[k], have[i]
        self.order(have)
        self.see(self.items())
        return f"{have[i].name} and {have[k].name}: swapped"

    def copy(self) -> str:
        some = self.choose()
        a, b = min(x.start for x in some), max(x.start + x.bars for x in some)
        at = bar_of(self.song, self.plan["to"], b - a)
        gone = self.under(at, at + b - a) if at >= b - EDGE or at + b - a <= a + EDGE else 0
        new = self.again(some, at - a)
        self.settle(new)
        self.see(new)
        if gone and not self.more:
            self.more = "It takes the place of what was there"
        return f"{self.label()}{self.inside()}: copied to {_bar(at)}"

    def under(self, a: float, b: float) -> int:
        """What the same part plays where a copy of it goes: it makes room."""
        w: Plan = self.plan.get("window") or {}
        parts = self.plan.get("parts")
        if not parts and not (w and not {"tracks", "name", "this", "but"} & set(self.plan)):
            return 0
        held, self.plan = (
            self.plan,
            {"window": {"from": a, "to": b}, **({"parts": parts} if parts else {})},
        )
        try:
            old = [x for x in self.choose() if not isinstance(x, model.Outside)]
        except ValueError:  # nothing there
            old = []
        self.plan = held
        self.drop(cast("list[Item]", old))
        return len(old)

    def again(self, some: list[Item], by: float) -> list[Item]:
        out: list[Item] = []
        for x in some:
            if isinstance(x, model.Outside):  # a recording that is FL's: it has one place
                continue
            start = round(x.start + by, 6)
            if start < 0 or start + x.bars > model.MAX_BARS:
                raise ValueError(f"The playlist ends at bar {model.MAX_BARS}")
            if isinstance(x, model.Clip):
                new: Item = x.model_copy(update={"id": new_id("c"), "start": start})
                self.song.clips.append(new)
            else:
                taken = {a.name for a in self.song.all_automation()}
                new = x.model_copy(deep=True, update={
                    "id": new_id("a"), "start": start, "name": arrange.free(x.name, taken)})  # fmt: skip
                self.song.automation.append(new)
            out.append(new)
        return out

    def repeat(self) -> str:
        times = int(self.plan.get("times") or 2)
        said = "twice" if times == 2 else f"{times} times"
        if self.plan.get("whole"):
            have = arrange.sections(self.song)
            this = spots(self.song, self.plan["window"])[0]
            i = next(k for k, s in enumerate(have) if s.start == this.start)
            have[i + 1 : i + 1] = [have[i]] * (times - 1)
            self.order(have)
            end = this.start + this.bars * times
            self.see([c for c in self.song.clips if this.start - EDGE <= c.start < end])
            return f"{this.name}: {said}"
        some = self.choose()
        a, b = min(x.start for x in some), max(x.start + x.bars for x in some)
        size, new = float(max(1, math.ceil(b - a - EDGE))), list[Item]()
        for n in range(1, times):
            new += self.again(some, n * size)
        self.settle(new)
        self.see([*some, *new])
        return f"{self.label()}{self.inside()}: {said}, to bar {math.ceil(a + size * times)}"

    def quantize(self) -> str:
        some = self.choose(cut=False)
        g = float(self.plan.get("grid") or 0) or max(0.25, float(self.body.get("grid") or 1))
        moved = list[Item]()
        for x in some:
            start = round(math.floor(x.start / g + 0.5) * g, 6)
            end = round(math.floor((x.start + x.bars) / g + 0.5) * g, 6)
            size = end - start if end > start else min(x.bars, g)
            if abs(start - x.start) < EDGE and abs(size - x.bars) < EDGE:
                continue
            if isinstance(x, model.Automation):
                x.points = [(p[0] * size / x.bars, p[1], p[2]) for p in x.points]
            x.start, x.bars = start, round(size, 6)
            moved.append(x)
        if len(some) == len(self.items()):
            for s in self.song.sections:
                s.start = round(math.floor(s.start / g + 0.5) * g, 6)
        on = "whole bars" if g == 1 else f"every {_bars(g)}" if g != 0.25 else "the beats"
        if not moved:
            self.still = True
            return f"{self.label()}: on {on} already"
        self.see(moved)
        n = len(moved)
        return f"{self.label()}: {n} clip{'' if n == 1 else 's'} onto {on}"

    def gaps(self) -> str:
        """The silent stretches go, and what comes after moves up."""
        if self.plan.get("parts") or self.plan.get("tracks"):
            some, n = self.choose(), 0
            for lane in {x.lane for x in some}:
                row = sorted((x for x in some if x.lane == lane), key=lambda x: x.start)
                at = row[0].start
                for x in row:
                    if x.start > at + EDGE:
                        x.start, n = round(at, 6), n + 1
                    at = max(at, x.start + x.bars)
            if not n:
                raise ValueError(f"{self.label()}: no gaps")
            self.see(some)
            return f"{self.label()}: closed up"
        clips = sorted((c for c in self.items() if not isinstance(c, model.Automation)),
                       key=lambda c: c.start)  # fmt: skip
        if not clips:
            raise ValueError("The main playlist is empty")
        have, at, gone = arrange.sections(self.song), 0.0, list[tuple[float, float]]()
        for c in clips:
            if c.start > at + EDGE:
                gone.append((at, c.start))
            at = max(at, c.start + c.bars)
        if not gone:
            raise ValueError("There are no gaps on the main playlist")
        keep: list[model.Section] = []
        for s in have:
            a, end = s.start, s.start + s.bars
            for x, y in gone:
                if y <= a or x >= end:
                    continue
                if x > a:
                    keep.append(model.Section(name=s.name, start=a, bars=x - a))
                a = max(a, y)
            if a < end - EDGE:
                keep.append(model.Section(name=s.name, start=a, bars=end - a))
        named = bool(self.song.sections)
        self.order(keep)
        out: list[model.Section] = []
        for s in self.song.sections:  # a section that had a gap in it is one again
            if (
                out
                and out[-1].name == s.name
                and abs(out[-1].start + out[-1].bars - s.start) < EDGE
            ):
                out[-1].bars += s.bars
            else:
                out.append(s)
        self.song.sections = out if named else []
        self.see(self.items())
        n = sum(b - a for a, b in gone)
        return f"Closed up: {_bars(n)} of silence gone"

    def split(self) -> str:
        some = self.choose()
        at = bar_of(self.song, self.plan["to"])
        n = self.cut(at, {c.id for c in some if isinstance(c, model.Clip)})
        if not n:
            raise ValueError(f"No clip of that plays across {_bar(at)}")
        self.see([c for c in self.song.clips if abs(c.start - at) < EDGE])
        return f"{self.label()}: cut at {_bar(at)}"

    def remove(self) -> str:
        if self.plan.get("all"):
            if not self.items():
                raise ValueError("The main playlist is empty already")
            self.drop(self.items())
            self.song.sections = []
            self.more = "What you have in Create stays"
            return "Empty now"
        if self.plan.get("whole"):
            have = arrange.sections(self.song)
            gone = {s.start for s in spots(self.song, self.plan["window"])}
            keep = [s for s in have if s.start not in gone]
            names = [s.name for s in have if s.start in gone]
            if not keep:
                raise ValueError("It's the only section. Say \u201cclear the main playlist\u201d")
            self.order(keep)
            return f"{names[0]}: gone, the rest moved up"
        some = self.choose()
        self.drop(some)
        return f"{self.label()}{self.inside()}: gone"

    def quiet(self, on: bool) -> str:
        """Muted, or back: whole tracks where nothing else is on them, or else the clips."""
        some = self.choose()
        mine = {id(x) for x in some}
        for lane in sorted({x.lane for x in some}):
            here = [x for x in self.items() if x.lane == lane]
            own = all(id(x) in mine for x in here) and not self.plan.get("window")
            if lane < len(self.song.lanes) and (own or not on):
                self.song.lanes[lane].mute = on
                if not on:
                    self.song.lanes[lane].solo = False
            if not (own and on):
                for x in here:
                    if id(x) in mine:
                        x.mute = on
        if not on and len(some) == len(self.items()):
            for one in self.song.lanes:
                one.mute = one.solo = False
        self.see(some)
        return f"{self.label()}{self.inside()}: {'muted' if on else 'back'}"

    def solo(self) -> str:
        some = self.choose()
        mine = {id(x) for x in some}
        spans = self.windows()
        if spans:  # only there: the others are quiet for so long
            others = [x for x in self.items() if id(x) not in mine and not isinstance(x, model.Automation)
                      and any(a - EDGE <= x.start < b - EDGE for a, b in spans)]  # fmt: skip
            for x in others:
                x.mute = True
        else:
            for lane in sorted({x.lane for x in some}):
                here = [x for x in some if x.lane == lane]
                if any(x.lane == lane and id(x) not in mine for x in self.items()):
                    to = self.free_lane(self.label(), min(x.start for x in here),
                                        max(x.start + x.bars for x in here))  # fmt: skip
                    for x in here:
                        x.lane = to
            for i, one in enumerate(self.song.lanes):
                one.solo = i in {x.lane for x in some}
        self.see(some)
        return f"Only {self.label().lower()}{self.inside()}"

    def length(self) -> str:
        p, song = self.plan, self.song
        picked = {"parts", "tracks", "this", "name", "window"} & set(p)
        if not picked and "until" not in p:
            return self.whole_length()
        some = [x for x in self.choose() if not isinstance(x, model.Outside)]
        a, b = min(x.start for x in some), max(x.start + x.bars for x in some)
        if "until" in p:
            end = float(song.length()) if p["until"] < 0 else float(p["until"])
        else:
            end = a + self.sized(b - a)
        if end <= a:
            raise ValueError("That's before it begins")
        for lane in sorted({x.lane for x in some}):
            row = sorted((x for x in some if x.lane == lane), key=lambda x: x.start)
            self.drop([x for x in row if x.start >= end - EDGE])
            row = [x for x in row if x.start < end - EDGE]
            if not row:
                continue
            for x in row:
                x.bars = min(x.bars, round(end - x.start, 6))
            last = max(row, key=lambda x: x.start + x.bars)
            if last.start + last.bars < end - EDGE and last.start + last.bars >= b - EDGE - 1:
                after = [x.start for x in self.items() if x.lane == lane and x is not last
                         and x.start >= last.start + last.bars - EDGE]  # fmt: skip
                last.bars = round(min([end, *after]) - last.start, 6)
        self.see([x for x in some if x.start < end])
        if "until" not in p:
            return f"{self.label()}{self.inside()}: {_bars(end - a)} long"
        return f"{self.label()}{self.inside()}: up to {_bar(end)}"

    def sized(self, now: float) -> float:
        p = self.plan
        want = (
            float(p["bars"])
            if "bars" in p
            else now + p["longer"]
            if "longer" in p
            else now * p["by"]
        )
        return float(max(0.25, want))

    def whole_length(self) -> str:
        """The song itself, longer (it goes round) or cut off."""
        if not self.items():
            raise ValueError("The main playlist is empty")
        now, have = float(self.song.length()), arrange.sections(self.song)
        want = min(float(model.MAX_BARS), float(math.ceil(self.sized(now))))
        if want == now:
            raise ValueError(f"It's {_bars(now)} long already")
        plan, at = list[tuple[str, float, float]](), 0.0
        while at < want - EDGE:
            for s in have:
                size = min(s.bars, want - at)
                if size > EDGE:
                    plan.append((s.name, s.start, size))
                    at += size
        arrange.restack(self.song, plan)
        self.see(self.items())
        return f"The whole song: {_bars(want)} long"

    def loop(self) -> str:
        if self.plan.get("off"):
            self.song.span, self.song.loop = None, False
            return "No loop"
        got = self.window()
        assert got is not None
        a, b = math.floor(got[0]), math.ceil(got[1])
        self.song.loop, self.song.span = True, (a, b - a)
        return f"Looping bars {a + 1} to {b}"

    # ── sounds and notes ──────────────────────────────────────────────────

    def own(self, some: list[model.Clip]) -> list[model.Pattern]:
        """The clips' patterns, for them alone: Create and other clips keep the one they had."""
        song, mine, out = self.song, {id(c) for c in some}, list[model.Pattern]()
        used = {j.pattern for j in song.jam} | {c.pattern for c in song.clips if id(c) not in mine}
        used |= {c.pattern for a in song.arrangements for c in a.clips}
        for pid in dict.fromkeys(c.pattern for c in some):
            pat = song.pattern(pid)
            if pat is None:
                continue
            if pid in used:
                pat = pat.model_copy(
                    deep=True, update={"id": new_id("p"), "name": jam.free_name(song, pat.name)}
                )
                song.patterns.append(pat)
                for c in some:
                    if c.pattern == pid:
                        c.pattern = pat.id
            out.append(pat)
        return out

    def change(self) -> str:
        """What Create does to a part of its loop, to the same part here."""
        how, song, p = str(self.plan["how"]), self.song, self.plan
        parts = [str(k) for k in cast("list[Any]", p.get("parts") or [])]
        kept: Plan = p.get("but") or {}
        spare = [str(k) for k in cast("list[Any]", kept.get("parts") or [])]
        whole = {k: v for k, v in p.items() if k not in ("parts", "but")}
        self.plan = whole  # the clips stay as they are: only channels are looked for in them
        there = bool(p.get("window")) and how in ("louder", "quieter")  # by its notes, only there
        shared = how in SOUND and not there
        clips = [x for x in self.choose(cut=not shared) if isinstance(x, model.Clip)]
        self.plan = p

        if kept.get("tracks"):
            clips = [x for x in clips if x.lane not in kept["tracks"]]

        def those(pat: model.Pattern, loose: bool) -> set[int]:
            if spare:
                return pat.channels() - self.channels(pat, spare, loose)
            return self.channels(pat, parts, loose) if parts else pat.channels()

        pats = {c.pattern: q for c in clips if (q := song.pattern(c.pattern)) is not None}
        loose = not any(those(q, False) for q in pats.values())
        clips = [c for c in clips if c.pattern in pats and those(pats[c.pattern], loose)]
        if not clips:
            raise ValueError(f"{self.label()}: not on the main playlist")
        ask = {k: p[k] for k in ("value", "what", "sound", "hints") if p.get(k)}
        if shared:
            tmp = model.Pattern(id=new_id("p"), name="x", bars=1)
            for q in pats.values():
                tmp.bars = max(tmp.bars, q.bars)
            for q in pats.values():
                for ch in those(q, loose) - tmp.channels():
                    jam.copy_part(q, tmp, ch)
            work = [tmp]
            song.patterns.append(tmp)
            self.more = "All through the song, and in Create: it's the same sound"
        else:
            tmp, work = None, self.own(clips)
        desk, did, why = _Desk(song), 0, ""
        for q in work:
            chans = sorted(those(q, loose))
            if there:
                for ch in chans:
                    did += _harder(q, ch, 1.3 if how == "louder" else 0.7)
                why = f"It's as {'loud' if how == 'louder' else 'quiet'} as it goes there"
                continue
            kinds = {str(c): _kind(song, q, c) for c in chans}
            if how == "lock":  # the kick may be on another track
                where = next((c.start - c.offset for c in clips if c.pattern == q.id), 0.0)
                under = _heard(song, max(0.0, where), q.bars, _kicks)
                rows = under.roll.values() if under else ()
                ask["kicks"] = sorted({n[0] for row in rows for n in row if n[0] < q.steps()})
            try:
                create.change(
                    cast("Studio", desk),
                    {"pattern": q.id, "do": how, "channels": chans, "kinds": kinds, **ask},
                )
                did += 1
            except ValueError as e:
                why = str(e)
        self.song = desk.project
        if tmp is not None:
            self.song.patterns = [q for q in self.song.patterns if q.id != tmp.id]
        if not did:
            raise ValueError(why or "Nothing to change")
        ids = {c.id for c in clips}
        self.see([c for c in self.song.clips if c.id in ids])
        where = "" if shared else self.inside()
        return f"{self.label()}{where}: {_told(how, float(p.get('value') or 0), str(p.get('what') or ''))}"

    def add(self) -> str:
        """A new part for the main playlist alone, made to fit what plays there."""
        song = self.song
        long = float(song.length()) if self.items() else 8.0
        w: Plan = self.plan.get("window") or {}
        if w.get("side"):  # "after the drop": from there on
            a = bar_of(song, {**w, "side": "at" if w["side"] == "before" else w["side"]})
            b = max(long, a + 4)
        elif w.get("end"):
            a, b = long, long + 8
        elif "from" in w and "to" not in w:
            a, b = float(w["from"]), max(long, float(w["from"]) + 4)
        else:
            a, b = self.window() or (0.0, long)
        b = min(b, float(model.MAX_BARS))
        made, desk = list[tuple[model.Pattern, str]](), _Desk(song)
        studio, kept = cast("Studio", desk), [j.model_copy() for j in song.jam]
        drum = [k for k in self.plan["parts"] if k == "drums" or create.PARTS[k].drum]
        if drum:
            kinds = [x for k in drum for x in (create.KIT if k == "drums" else (k,))]
            out = create.add_drums(
                studio,
                {
                    "parts": list(dict.fromkeys(kinds)),
                    "groove": self.plan.get("groove"),
                    "hits": self.plan.get("hits"),
                },
            )
            pat = desk.project.pattern(out["pattern"])
            assert pat is not None
            made.append((pat, "Drums" if len(out["added"]) > 1 else str(out["added"][0]["name"])))
        for part in [k for k in self.plan["parts"] if k not in drum]:
            made.append(self.written(desk, studio, part, a, min(b, a + create.MOST_BARS)))
        self.song = song = desk.project
        song.jam = kept
        new: list[Item] = []
        for pat, name in made:
            pat.name = jam.free_name(song, name)
            clip = model.Clip(id=new_id("c"), pattern=pat.id, start=a, bars=b - a,
                              lane=self.free_lane(name, a, b))  # fmt: skip
            song.clips.append(clip)
            new.append(clip)
        self.see(new)
        names = [n for _, n in made]
        self.more = "Only on the main playlist. Create stays as it is"
        return f"{' and '.join(names)}: added, bars {math.floor(a) + 1} to {math.ceil(b)}"

    def written(
        self, desk: _Desk, studio: Studio, part: str, a: float, b: float
    ) -> tuple[model.Pattern, str]:
        from fruitylang.studio import making, writes

        under = _heard(desk.project, a, max(1, int(b - a)))
        said = str(self.plan.get("said") or "")
        ask: dict[str, Any] = {
            "part": part,
            "hints": self.plan.get("hints") or [],
            "sound": self.plan.get("sound") or "",
        }
        if under is not None:  # it fits the chords that play there; they stay
            desk.project.patterns.append(under)
            ask["pattern"] = under.id
            said = "" if writes.mood_of(said) or writes.named_chords(said) else said
        out = making.write(studio, {**ask, "said": said})
        song = desk.project
        whole, ch = song.pattern(out["pattern"]), int(out["channel"])
        assert whole is not None
        pat = jam.only_of(whole, {ch})
        if pat is None:
            raise ValueError("Nothing came of that. Try again")
        pat.id, pat.color = new_id("p"), song.rack[ch].color or "#ff8a3d"
        song.patterns = [q for q in song.patterns if q.id != whole.id] + [pat]
        return pat, song.rack[ch].name

    def see(self, some: list[Item]) -> None:
        self.touched = [i for x in some if (i := _id(x))]


def _id(x: Item) -> str:
    return "" if isinstance(x, model.Outside) else x.id


def _is(name: str, part: str) -> bool:
    """Is a channel or track of this name that part?"""
    if part == "drums":
        return "drum" in name
    p = create.PARTS[part]
    return any(re.search(rf"\b{re.escape(w.lower())}", name) for w in (*p.words, p.label))


def heard_in(pat: model.Pattern) -> set[int]:
    """The channels that play something in it: an empty row is nobody's part."""
    return {c for c in pat.channels() if any(pat.rows.get(str(c), [])) or pat.roll.get(str(c))}


def channels_of(
    song: model.Project, pat: model.Pattern, parts: list[str], loose: bool = False
) -> set[int]:
    """The pattern's channels that are these parts."""
    kit, out = create.drum_channels(song, pat), set[int]()
    for ch in heard_in(pat):
        name = song.rack[ch].name.lower() if ch < len(song.rack) else ""
        for part in parts:
            if part == "drums":
                ok = ch in kit
            elif create.PARTS[part].drum:
                ok = ch in kit and _is(name, part)
            elif part == "vocal":
                ok = singing.is_voice(song, ch) or _is(name, part)
            elif loose and part == "lead":  # a melody by any other name
                other = ("bass", "sub", "808", "log", "chords", "pad")
                ok = ch not in kit and not any(_is(name, k) for k in other)
            else:
                low = LOW if part == "bass" else (part,)
                ok = ch not in kit and any(_is(name, k) for k in low)
            if ok:
                out.add(ch)
    return out


def called(parts: list[str]) -> str:
    """Parts by their names, as a sentence has them: "Bass and lead"."""
    names = ["Drums" if k == "drums" else create.PARTS[k].label for k in parts]
    return " and ".join([names[0], *(n.lower() for n in names[1:])])


def _kind(song: model.Project, pat: model.Pattern, ch: int) -> str:
    name = song.rack[ch].name if ch < len(song.rack) else ""
    if ch in create.drum_channels(song, pat):
        was = role(name)
        return create.drum_kind({"openhat": "open", "cymbal": "ride"}.get(was, was))
    return next((k for k, p in create.PARTS.items() if not p.drum and _is(name.lower(), k)), "lead")


def _harder(pat: model.Pattern, ch: int, by: float) -> bool:
    """A part's notes hit harder or softer. False: they can't."""
    key, was = str(ch), pat.model_copy(deep=True)

    def to(vel: float) -> int:
        return round(max(12, min(127, vel * by))) if vel else 0

    if key in pat.rows:
        pat.rows[key] = [to(v) for v in pat.rows[key]]
    if key in pat.roll:
        pat.roll[key] = [(a, b, n, to(v)) for a, b, n, v in pat.roll[key]]
    return pat != was


def _kicks(song: model.Project, pat: model.Pattern) -> list[int]:
    return sorted(channels_of(song, pat, ["kick"]))


def _heard(song: model.Project, a: float, bars: int,
           which: Callable[[model.Project, model.Pattern], Iterable[int]] | None = None) -> model.Pattern | None:  # fmt: skip
    """The tunes that play on the main playlist in these bars, as one loop."""
    from fruitylang.studio import making

    out = model.Pattern(id=new_id("p"), name="x", bars=max(1, min(create.MOST_BARS, bars)))
    end, off = a + out.bars, model.silent_lanes(song.lanes)
    for c in song.clips:
        pat = song.pattern(c.pattern)
        if pat is None or c.mute or c.lane in off or c.start >= end or c.start + c.bars <= a:
            continue
        if which is None and bounce.is_audio(song, pat):
            continue  # it plays a recording, not the note it is started with
        for ch in (which or making.tunes_in)(song, pat):
            row = out.roll.setdefault(str(ch), [])
            for n, size, note, vel in making.notes_of(pat, ch):
                at = c.start - c.offset + n / 16  # each time round, inside the clip and the stretch
                while at < min(end, c.start + c.bars) - EDGE:
                    if at >= max(a, c.start) - EDGE:
                        row.append((round((at - a) * 16, 3), size, note, vel))
                    at += pat.bars
    out.roll = {k: sorted(v) for k, v in out.roll.items() if v}
    if not out.roll and which is None:  # only recordings: the chords that are heard in them
        from fruitylang.studio import reading

        on = next((i for i, r in enumerate(song.rack) if role(r.name) not in DRUMS
                   and not singing.is_voice(song, i)), None)  # fmt: skip
        heard = reading.under(song, a, out.bars) if on is not None else []
        if heard:
            out.roll[str(on)] = heard
    return out if out.roll else None


def _told(how: str, value: float, what: str) -> str:
    if how == "sound" and what in create.PARTS:
        return f"{create.PARTS[what].label.lower()} now"
    return {
        "tune": "in key", "louder": "louder", "quieter": "quieter", "tight": "notes on the grid", "busier": "busier",
        "simpler": "simpler", "octave": f"an octave {'down' if value < 0 else 'up'}", "sound": "another sound",
        "swing": "swinging" if value > 0 else "straight", "human": "played by hand", "quick": "double time",
        "slow": "half time", "reverse": "backwards", "harmony": "in harmony", "roll": "a roll at the end",
        "fill": "a fill at the end", "lock": "with the kick", "short": "shorter notes", "long": "longer notes",
        "broken": "one note at a time", "strum": "strummed", "sevenths": "with sevenths",
        "thin": f"every {({2: 'second', 3: 'third'}).get(int(value), f'{value:g}th')} one gone", "dry": "no effects", "level": f"{value:g}%",
        "transpose": f"{'down' if value < 0 else 'up'} {abs(value):g}",
        "pan": "to the left" if value < 0 else "to the right" if value > 0 else "in the middle",
        "fx": f"{what} off" if value <= -9 else f"less {what}" if value < 0 else f"more {what}",
    }.get(how, how)  # fmt: skip


ACTS = ("move", "swap", "copy", "repeat", "quantize", "gaps", "split", "remove", "mute", "unmute",
        "solo", "length", "loop", "change", "add")  # fmt: skip


def act(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"plan": what `mainsay.plan` made of the words, "selected"?: [clip], "last"?: [clips], "grid"?:
    bars}: do it to the main playlist. {"said", "small", "clips": what it touched, "changed"}."""
    plan: Plan = dict(body.get("plan") or {})
    how = str(plan.get("act", ""))
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        if how in ("play", "show"):
            to = plan.get("to")
            work = _Work(song, {"window": to}, body)
            at = 0.0
            if to:
                span = None if to.get("side") or "bar" in to or to.get("end") else work.window()
                at = span[0] if span else bar_of(song, to)
            if how == "play" and not work.items():
                raise ValueError("The main playlist is empty. Send a loop there first")
            return {"said": "The main playlist" + (f" from {_bar(at)}" if at else ""), "small": "",
                    "bar": at, "clips": [], "changed": False}  # fmt: skip
        if how not in ACTS:
            raise ValueError(f"act is one of {', '.join((*ACTS, 'play', 'show'))}")
        work = _Work(song, plan, body)
        said = work.quiet(how == "mute") if how in ("mute", "unmute") else getattr(work, how)()
        if work.still:
            return {"said": said, "small": "", "clips": [], "bar": 0.0, "changed": False}
        song = work.song
        _tidy(song, studio.project)
        studio.put(song.model_dump())
    at = min(
        (x.start for x in [*song.clips, *song.automation] if x.id in work.touched), default=0.0
    )
    return {"said": said, "small": work.more, "clips": work.touched, "bar": at, "changed": True}


def _tidy(song: model.Project, was: model.Project) -> None:
    """Patterns this left without a clip go; ones that had none before stay."""
    had = {c.pattern for c in was.clips}
    used = {c.pattern for a in song.every() for c in a.clips} | {j.pattern for j in song.jam}
    old = {p.id for p in was.patterns}
    if any(p.id not in old for p in song.patterns):  # something was taken apart or copied
        song.patterns = [
            p for p in song.patterns if p.id in used or (p.id in old and p.id not in had)
        ]
    with contextlib.suppress(ValueError):
        song.sections = [s for s in song.sections if s.start < song.length()]
