# ruff: noqa: E501 -- long conditions
"""What plays when on the main playlist, for the hints about what to do next (nextstep.py).

Bar by bar: which channels sound, and whether it is the same as in another bar. Only what can be
heard counts: muted clips, tracks, channels and mixer tracks are left out, and so are empty clips.
"""

from __future__ import annotations

import functools
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from fruitylang.studio import arrange, bounce, create, genres, knowledge, making, model, singing
from fruitylang.studio import patterns as re
from fruitylang.studio.roles import DRUMS, role

EDGE = 1e-6
Note = tuple[float, float, int, int]  # start, length (16ths), note, velocity
OUTSIDE = 10_000  # a recording that lies on the playlist itself has a number from here on
EFFECTS = re.compile(
    r"\b(riser?s?|risers|sweep|uplifter|impact|crash|down ?lifter|downer|noise|fx|swell|hit|siren)\b"
)


@dataclass
class Part:
    """One channel that is heard on the playlist."""

    ch: int
    name: str
    kind: str  # as Create calls it: kick, bass, chords, lead
    group: str  # drums, bass, chords, melody, voice, audio, fx
    notes: list[Note] = field(default_factory=list[Note])  # of each of its patterns, once
    bars: set[int] = field(default_factory=set[int])


def off_rack(song: model.Project) -> set[int]:
    """The channels that make no sound: muted, on a mixer track that is, or turned all the way
    down."""
    quiet = {k: bool(song.silent(k)) for k in {str(r.insert or 0) for r in song.rack}}
    return {
        i for i, r in enumerate(song.rack)
        if r.mute or r.volume == 0 or quiet[str(r.insert or 0)]
        or (r.insert and (s := song.mixer.get(str(r.insert))) and s.volume == 0)
    }  # fmt: skip


@functools.lru_cache(2048)
def _said(name: str) -> str | None:
    return create.part_said(" ".join(create.words(name)))[0]


def kind_of(song: model.Project, ch: int, notes: list[Note]) -> str:
    """What a tune is for: by its name, or by how it plays."""
    if ch < len(song.rack):
        known = _said(song.rack[ch].name)
        if known and known != "drums" and not create.PARTS[known].drum:
            return known
    pitches = sorted(n[2] for n in notes)
    if pitches[len(pitches) // 2] < 46:
        return "bass"
    return "chords" if len(notes) >= 2 * len({n[0] for n in notes}) else "lead"


class Song:
    """The main playlist, read once."""

    def __init__(self, song: model.Project) -> None:
        self.song, self.genre = song, song.genre if song.genre in genres.BY_ID else ""
        self.style = genres.BY_ID[self.genre].name if self.genre else ""
        self.off, self.dead = model.silent_lanes(song.lanes), off_rack(song)
        self.pats = {p.id: p for p in song.patterns}
        self.length = song.length()
        self.tempo = float(song.tempo or 130)
        self.used = {c.pattern for c in song.clips}
        self.has = {p.id: self._notes(p) for p in song.patterns if p.id in self.used}
        self.audio = {i for i in self.used if i in self.pats and self._recording(self.pats[i])}
        self.clips = [
            c for c in song.clips
            if not c.mute and c.lane not in self.off and self.has.get(c.pattern, {}).keys() - self.dead
        ]  # fmt: skip
        self.parts = self._parts()
        self.grid: list[set[int]] = [set() for _ in range(self.length)]
        self.same: list[frozenset[tuple[int, int]]] = []  # equal: the same thing plays
        self._bars()
        for i, o in enumerate(song.outside):
            if not o.sound or o.mute or o.lane in self.off:
                continue
            ch, rows = (
                OUTSIDE + i,
                range(int(o.start), min(self.length, math.ceil(o.start + o.bars - EDGE))),
            )
            self.parts[ch] = Part(ch, o.name, "audio", "audio", [], set(rows))
            for b in rows:
                self.grid[b].add(ch)
                self.same[b] |= {(-1 - i, b)}
        self.sounding = [b for b, x in enumerate(self.grid) if x]
        self.first = self.sounding[0] if self.sounding else 0
        self.end = self.sounding[-1] + 1 if self.sounding else 0
        self.seconds = self.end * 240 / self.tempo

    # ── reading ───────────────────────────────────────────────────────────

    def _notes(self, pat: model.Pattern) -> dict[int, list[Note]]:
        rack = len(self.song.rack)
        out = {
            ch: some
            for ch in pat.channels()
            if ch < max(rack, 1) and (some := making.notes_of(pat, ch))
        }
        return {ch: n for ch, n in out.items() if any(x[3] > 0 for x in n)}

    def _recording(self, pat: model.Pattern) -> bool:
        return bounce.is_audio(self.song, pat) and all(
            role(self.song.rack[c].name) not in DRUMS or singing.is_voice(self.song, c)
            for c in self.has[pat.id]
        )

    def _parts(self) -> dict[int, Part]:
        out: dict[int, Part] = {}
        for pid in dict.fromkeys(c.pattern for c in self.clips):
            fresh = pid in self.audio or bool(self.has[pid].keys() - out.keys() - self.dead)
            kit = create.drum_channels(self.song, self.pats[pid]) if fresh else set[int]()
            for ch, notes in self.has[pid].items():
                if ch in self.dead:
                    continue
                if ch in out:
                    out[ch].notes += notes
                    if pid not in self.audio or out[ch].group != "melody":
                        continue
                name = self.song.rack[ch].name if ch < len(self.song.rack) else f"Channel {ch + 1}"
                if singing.is_voice(self.song, ch):
                    kind = group = "voice"
                elif pid in self.audio:
                    kind = group = "audio"
                elif EFFECTS.search(name.lower()) and role(name) in {"cymbal", "other", "melody"}:
                    kind = group = "fx"
                elif ch in kit:
                    kind, group = role(name), "drums"
                else:
                    kind = group = ""
                if ch in out:
                    out[ch].kind, out[ch].group = kind or out[ch].kind, group or out[ch].group
                else:
                    out[ch] = Part(ch, name, kind, group, list(notes))
        for p in out.values():
            if not p.group:
                p.kind = kind_of(self.song, p.ch, p.notes)
                stacked = len(p.notes) >= 2 * len({n[0] for n in p.notes})
                low = p.kind in knowledge.LOW
                p.group = "bass" if low else "chords" if p.kind in knowledge.BEDS or stacked else "melody"  # fmt: skip
        return out

    def _bars(self) -> None:
        """Which channels sound in each bar, and a fingerprint of what they play in it."""
        seen: dict[tuple[str, int], dict[int, int]] = {}  # (pattern, its bar) -> {channel: what}

        def inside(pid: str, bar: int) -> dict[int, int]:
            if (pid, bar) not in seen:
                lo, out = bar * 16, dict[int, int]()
                for ch, notes in self.has[pid].items():
                    if ch in self.dead:
                        continue
                    some = [
                        (n[0] - lo, n[1], n[2], n[3])
                        for n in notes
                        if n[0] < lo + 16 and (n[0] >= lo or n[0] + n[1] > lo + 1)
                    ]
                    if some:
                        out[ch] = hash(tuple(some))
                seen[pid, bar] = out
            return seen[pid, bar]

        play: list[set[tuple[int, int]]] = [set() for _ in range(self.length)]
        for c in self.clips:
            n, long = self.pats[c.pattern].bars, c.pattern in self.audio
            if not long and c.start % 1 == c.bars % 1 == c.offset % 1 == 0:  # whole bars: most are
                for b in range(int(c.start), min(self.length, int(c.start + c.bars))):
                    got = inside(c.pattern, int(b - c.start + c.offset) % n)
                    self.grid[b] |= got.keys()
                    play[b] |= got.items()
                continue
            for b in range(int(c.start), min(self.length, math.ceil(c.start + c.bars - EDGE))):
                if long:  # a recording goes on for as long as its pattern is
                    for ch in self.has[c.pattern]:
                        if ch not in self.dead:
                            self.grid[b].add(ch)
                            play[b].add((ch, hash((c.pattern, (b - c.start + c.offset) % n))))
                    continue
                at = max(0.0, b - c.start) + c.offset
                for piece in {int(at + EDGE) % n, int(at + 1 - EDGE) % n} if at % 1 > EDGE else {int(at + EDGE) % n}:  # fmt: skip
                    for ch, what in inside(c.pattern, piece).items():
                        self.grid[b].add(ch)
                        part_of = (round(max(c.start, b) - b, 3), round(min(c.start + c.bars, b + 1) - b, 3))  # fmt: skip
                        whole = part_of == (0, 1) and at % 1 <= EDGE
                        play[b].add((ch, what if whole else hash((what, part_of, at % 1))))
        self.same = [frozenset(x) for x in play]
        for b, chans in enumerate(self.grid):
            for ch in chans:
                self.parts[ch].bars.add(b)

    # ── asking ────────────────────────────────────────────────────────────

    def of(self, *groups: str) -> list[Part]:
        return [p for p in self.parts.values() if p.group in groups]

    def chans(self, *groups: str) -> set[int]:
        return {p.ch for p in self.of(*groups)}

    def tunes(self) -> list[Part]:
        return self.of("bass", "chords", "melody")

    def music(self, bar: int) -> set[int]:
        """What plays in this bar, without risers and hits."""
        return self.grid[bar] - self.fx if 0 <= bar < self.length else set[int]()

    @property
    def fx(self) -> set[int]:
        return self.chans("fx")

    def peak(self) -> int:
        """How many parts play at once where the most do, for two bars at least."""
        many = Counter(len(self.music(b)) for b in range(self.length))
        top = sorted(many.elements(), reverse=True)
        return top[min(1, len(top) - 1)] if top else 0

    def sections(self) -> list[model.Section]:
        """The song's own, or where parts come in and leave."""
        if self.song.sections:
            return arrange.sections(self.song)
        cuts = [0, *(b for b in range(4, self.end, 4) if self.music(b) != self.music(b - 4))]
        return [
            model.Section(name="Part", start=a, bars=z - a)
            for a, z in zip(cuts, [*cuts[1:], max(self.end, cuts[-1] + 1)], strict=True)
        ]

    def plays(self, a: float, bars: float) -> set[int]:
        """The channels that sound in more than a third of these bars."""
        some = Counter(ch for b in range(int(a), min(self.length, math.ceil(a + bars))) for ch in self.music(b))  # fmt: skip
        return {ch for ch, n in some.items() if n * 3 > bars}

    def fullest(self, bars: int = 8) -> int:
        """Where the most goes on, for so many bars."""
        size = [len(x) for x in self.grid]
        starts = range(0, max(1, self.length - bars + 1), 4)
        return max(starts, key=lambda b: sum(size[b : b + bars]), default=0)

    def together(self, bars: int = 8) -> model.Pattern:
        """Everything that plays in the fullest bars, as one pattern to look at."""
        a = self.fullest(bars)
        out = model.Pattern(id="next-look", name="x", bars=bars)
        for c in self.clips:
            if c.pattern in self.audio or c.start >= a + bars or c.start + c.bars <= a:
                continue
            n = self.pats[c.pattern].bars
            for ch, notes in self.has[c.pattern].items():
                if ch in self.dead:
                    continue
                row = out.roll.setdefault(str(ch), [])
                for start, size, note, vel in notes:
                    at = c.start - c.offset + start / 16
                    if at < c.start - EDGE:
                        at += math.ceil((c.start - EDGE - at) / n) * n
                    while at < min(a + bars, c.start + c.bars) - EDGE:
                        if at >= a - EDGE:
                            row.append((round((at - a) * 16, 3), size, note, vel))
                        at += n
        out.roll = {k: sorted(set(v)) for k, v in out.roll.items() if v}
        # a drum is one by its steps: on the page as well as here
        for k in list(out.roll):
            p = self.parts.get(int(k))
            if p and p.group == "drums" and all(n[2] == model.ROOT for n in out.roll[k]):
                steps = [0] * out.steps()
                for start, _size, _note, vel in out.roll.pop(k):
                    if (i := round(start)) < len(steps):
                        steps[i] = max(steps[i], vel)
                out.rows[k] = steps
        return out


def names(some: Iterable[str], most: int = 3) -> str:
    """ "Bass, Lead and 2 more"."""
    n = list(dict.fromkeys(some))
    if len(n) > most:
        n = [*n[: most - 1], f"{len(n) - most + 1} more"]
    return n[0] if len(n) == 1 else f"{', '.join(n[:-1])} and {n[-1]}" if n else ""


def bars(a: float, b: float) -> str:
    """Bars from `a` up to `b` (without), as people count them."""
    first, last = int(a) + 1, math.ceil(b)
    return f"bar {first}" if last <= first else f"bars {first} to {last}"


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"
