"""Turns the song that's there into a genre, by adding to it.

It listens first: the key, the chord of every bar, the tempo and which parts there are. Then it
adds what the genre has and the song doesn't: drums, bass, chords, a lead, in the song's own key
and following its own chords, each on a new track. Nothing is deleted or written over. The one
thing that goes quiet is what another genre brought and nobody changed since: its drums and bass
are muted, and the new genre's play in the same places.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import analysis, catalog, drums, fresh, genres, model, scores
from fruitylang.studio.arrange import channel_kind, digest
from fruitylang.studio.edits import apply, new_id, row_cells
from fruitylang.studio.record import free_insert, is_take
from fruitylang.studio.roles import role

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

LOOPS = (1, 2, 4, 8, 16)
LEAST = 4  # bars: what's added is never shorter
TONAL = {"bass": "Bass", "chords": "Chords", "lead": "Lead"}
TIED = ("beat", "light", "fill", "bass", "chords", "lead")  # what `genres.compose` calls them
Span = tuple[float, float]


def tag(genre: str, p: model.Pattern) -> str:
    """Whose pattern this is, and what it held then: worked on since, it's the user's own."""
    return f"{genre}:{digest(p)}"


def mark(song: model.Project) -> None:
    """Remember what a genre brought."""
    for p in song.patterns:
        p.genre = tag(song.genre, p)


def brought(song: model.Project, p: model.Pattern) -> str:
    """The genre that brought this pattern, "" for the user's own work."""
    genre, _, held = p.genre.partition(":")
    if genre:
        return genre if held == digest(p) else ""
    g = genres.BY_ID.get(song.genre)
    if g is None:
        return ""
    if p.made and p.made == digest(p):  # the arranger's: whose is it made from?
        base = next((x for x in song.patterns if x is not p and p.id.endswith(f"-{x.id}")), None)
        return brought(song, base) if base else ""
    # songs from before 0.10.0 carry no mark: the genre's own beat is known by its steps
    if p.id in ("beat", "light") and not p.roll:
        rows = {tuple(bool(v) for v in row_cells(r, p.steps()))
                for r in (g.beat if p.id == "beat" else g.light).values()}  # fmt: skip
        mine = [tuple(bool(v) for v in (row + [0] * p.steps())[: p.steps()])
                for row in p.rows.values()]  # fmt: skip
        return song.genre if mine and all(r in rows for r in mine) else ""
    if p.id == "bass" and len(p.roll) == 1:
        want = genres.play_bass(g, [genres.Chord(48, (0, 4, 7))] * p.bars)
        got = next(iter(p.roll.values()))
        same = [n[0] for n in want] == [n[0] for n in got]
        return song.genre if same else ""
    return ""


# ── listening ──────────────────────────────────────────────────────────────


@dataclass
class Heard:
    start: int = 0
    bars: int = LEAST
    root: int = 0
    scale: str = "minor"
    sure: bool = False  # the key is the song's, not a guess
    prog: list[genres.Chord] = field(default_factory=list[genres.Chord])  # one a bar
    chords: list[str] = field(default_factory=list[str])
    loop: int = LEAST
    roles: set[str] = field(default_factory=set[str])  # the user's own: drum roles, bass, chords…
    sung: bool = False  # recordings, which can't change their tempo
    old: list[model.Clip] = field(default_factory=list[model.Clip])  # another genre's drums, bass


def _notes(song: model.Project, clip: model.Clip, kinds: dict[str, str]) -> list[list[float]]:
    """The clip's pitched notes as [step in the song, length, note, how much it says]."""
    p = song.pattern(clip.pattern)
    if p is None:
        return []
    size = p.steps()
    out: list[list[float]] = []
    lo, hi = clip.offset * 16, (clip.offset + clip.bars) * 16
    some = [(k, n) for k, ns in p.roll.items() for n in ns]
    for k, row in p.rows.items():
        pitch = p.notes.get(k, [])
        some += [
            (k, (i, 1.0, n, row[i])) for i, n in enumerate(pitch) if n and row[i : i + 1] > [0]
        ]
    for k, (at, length, note, vel) in some:
        if kinds.get(k) == "drums":
            continue
        weight = (2.0 if kinds.get(k) == "bass" else 1.0) * vel / 127
        turn = 0
        while at + turn < hi:
            if at + turn >= lo:
                out.append([clip.start * 16 + at + turn - lo, length, note, weight])
            turn += size
    return out


def _key(
    song: model.Project, weights: list[float], lows: list[int | None]
) -> tuple[int, str] | None:
    """The key the notes are in: the song's own when they fit it, else what they sound like."""
    total = sum(weights)
    try:
        root, scale = genres.parse_key(song.key) if song.key else (0, None)
    except ValueError:
        scale, root = None, 0
    if song.key and scale is None:
        scale = "major"
    if scale and (not total or sum(
        w for i, w in enumerate(weights) if (i - root) % 12 in genres.SCALES[scale]
    ) >= 0.88 * total):  # fmt: skip
        return root, scale
    found = analysis.find_key(weights)
    if found is None:
        return None
    # major and its relative minor share their notes: the one the bars start on is home
    at, scale = found
    twin = ((at - 3) % 12, "minor") if scale == "major" else ((at + 3) % 12, "major")
    first = next((i for i, n in enumerate(lows) if n is not None), 0)

    def home(root: int) -> int:
        return sum(3 if i == first else 1 for i, n in enumerate(lows) if n and n % 12 == root)

    return twin if home(twin[0]) > home(at) else found


def _progression(
    bars: list[list[float]], lows: list[int | None], root: int, scale: str, seventh: bool
) -> list[genres.Chord | None]:
    """The chord of the key that each bar's notes spell. None where nothing plays."""
    steps = genres.SCALES[scale]
    triads = [genres.diatonic(steps, 48 + root, d, False) for d in range(7)]
    full = [genres.diatonic(steps, 48 + root, d, seventh) for d in range(7)]
    out: list[genres.Chord | None] = []
    last = -1
    for w, low in zip(bars, lows, strict=True):
        if not sum(w):
            out.append(None)
            continue

        def fits(d: int, w: list[float] = w, low: int | None = low, last: int = last) -> float:
            c = triads[d]
            tones = [(c.root + t) % 12 for t in c.tones]
            says = [1.15, 1.0, 0.9]
            good = sum(w[t] * s for t, s in zip(tones, says, strict=True)) / sum(w)
            dim = 0.25 if c.tones[2] != 7 else 0.0  # nobody hears a diminished chord first
            return good + (0.3 if low is not None and low % 12 == tones[0] else 0) \
                + (0.06 if d == last else 0) + (0.04 if d == 0 else 0) - dim  # fmt: skip

        last = max(range(7), key=fits)
        out.append(full[last])
    return out


def _loop(prog: list[Any]) -> int:
    """After how many bars the chords come round again."""
    for n in LOOPS:
        if n < len(prog) and all(c == prog[i % n] for i, c in enumerate(prog)):
            return n
    return len(prog)


def listen(song: model.Project, names: dict[str, str], g: genres.Genre) -> Heard:
    out = Heard()
    keys = {k for p in song.patterns for k in (*p.rows, *p.roll)}
    kinds = {k: channel_kind(song, k, names) for k in keys}
    takes = {str(i) for i, r in enumerate(song.rack) if is_take(r.sound)}
    solo = any(x.solo for x in song.lanes)
    playing: list[tuple[model.Clip, model.Pattern]] = []
    for c in song.clips:
        lane = song.lanes[c.lane] if c.lane < len(song.lanes) else model.Lane()
        p = song.pattern(c.pattern)
        if p is not None and not c.mute and not lane.mute and (lane.solo or not solo):
            playing.append((c, p))
    if playing:
        out.start = int(min(c.start for c, _ in playing))
        end = max(c.start + c.bars for c, _ in playing)
        out.bars = max(LEAST, int(-(-(end - 1e-6) // 1)) - out.start)
    out.bars = min(out.bars, model.MAX_BARS - out.start)

    weights = [0.0] * 12
    bars = [[0.0] * 12 for _ in range(out.bars)]
    lows: list[int | None] = [None] * out.bars
    for c, p in playing:
        whose = brought(song, p)
        own = {k for k in (*p.rows, *p.roll) if any(p.rows.get(k, [])) or p.roll.get(k)}
        out.sung = out.sung or bool(own & takes)
        for k in own:
            kind = "sung" if k in takes else kinds[k]
            if kind == "drums":
                kind = role(names.get(k, ""))
            # what another genre brought gives way in the drums and the bass
            if whose and whose != g.id and (kinds[k] in ("drums", "bass")):
                if c not in out.old:
                    out.old.append(c)
                continue
            out.roles.add(kind)
        pitched = kinds if not own & takes else dict.fromkeys(own, "drums")
        for at, length, note, weight in _notes(song, c, pitched):
            pc = int(note) % 12
            weights[pc] += min(length, 16) * weight
            while length > 0:  # a long note counts in every bar it sounds in
                b = int(at // 16) - out.start
                here = min(length, 16 - at % 16)
                if 0 <= b < out.bars:
                    bars[b][pc] += here * weight * (1.2 if at % 16 < 0.5 else 1)
                    low = lows[b]
                    if at % 16 < 2 and (low is None or note < low):
                        lows[b] = int(note)
                at, length = at + here, length - here

    found = _key(song, weights, lows)
    out.sure = found is not None
    out.root, out.scale = found or (genres.KEYS.index("A"), g.scale)
    spelled = _progression(bars, lows, out.root, out.scale, g.seventh)
    if not any(spelled):  # only drums, or nothing: the genre's own chords
        steps = genres.SCALES[out.scale]
        turn = [genres.diatonic(steps, 48 + out.root, d, g.seventh) for d in g.progression[0]]
        out.prog = [turn[i % len(turn)] for i in range(out.bars)]
    else:
        n = _loop(spelled)
        first = next(c for c in spelled if c is not None)
        last = first
        for i in range(out.bars):
            last = spelled[i] or spelled[i % n] or last
            out.prog.append(last)
    out.loop = _loop(out.prog)
    out.chords = [genres.triad_name(c, out.root, out.scale) for c in out.prog[: out.loop]]
    return out


# ── adding ─────────────────────────────────────────────────────────────────


@dataclass
class _Work:
    """The changed copy, and what was done to it."""

    song: model.Project
    g: genres.Genre
    heard: Heard
    channel: dict[str, int]
    lane: int
    score: scores.Score | None = None  # the written song its parts come from
    clips: list[str] = field(default_factory=list[str])
    lanes: list[int] = field(default_factory=list[int])
    patterns: list[str] = field(default_factory=list[str])

    def pattern(self, name: str, color: str, bars: int, **what: Any) -> model.Pattern:
        p = model.Pattern(id=new_id("p"), name=name, color=color, bars=bars, **what)
        p.genre = tag(self.g.id, p)
        self.song.patterns.append(p)
        self.patterns.append(p.id)
        return p

    def track(self, name: str) -> int:
        while len(self.song.lanes) <= self.lane:
            self.song.lanes.append(model.Lane(name=f"Track {len(self.song.lanes) + 1}"))
        self.song.lanes[self.lane] = model.Lane(name=name[:40])
        self.lanes.append(self.lane)
        self.lane += 1
        return self.lane - 1

    def put(self, p: model.Pattern, lane: int, spans: list[Span], zero: float = 0.0) -> None:
        """Clips that play the pattern there. It counts from bar `zero`, so it stays in time."""
        for a, b in spans:
            if b - a < 0.05:
                continue
            c = model.Clip(id=new_id("c"), pattern=p.id, lane=lane, start=a, bars=b - a,
                           offset=(a - zero) % p.bars)  # fmt: skip
            self.song.clips.append(c)
            self.clips.append(c.id)

    def row(self, part: str, cells: list[int], rnd: random.Random) -> dict[str, Any]:
        """A drum's steps, a little human, and late where the genre swings."""
        key = str(self.channel[part])
        cells = [max(1, min(127, v + rnd.randint(-7, 7))) if v else 0 for v in cells]
        if self.g.swing:
            return {"roll": {key: genres.swung(cells, self.g.swing)}}
        return {"rows": {key: cells}}


def _beat(w: _Work, name: str, rows: dict[str, list[int]], rnd: random.Random) -> model.Pattern:
    what: dict[str, dict[str, Any]] = {}
    for part, cells in rows.items():
        for k, v in w.row(part, cells, rnd).items():
            what.setdefault(k, {}).update(v)
    return w.pattern(name, genres.COLOR["kick"], 2, **what)


def _merge(spans: list[Span]) -> list[Span]:
    out: list[Span] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _drums(w: _Work, parts: list[str], whole: bool, rnd: random.Random) -> None:
    """The genre's beat. `whole`: it carries the song, so it comes in, turns and fills."""
    g, h, title = w.g, w.heard, w.g.name
    full = {p: row_cells(g.beat[p], 32) for p in parts}
    lane = w.track(f"{title} drums")
    beat = _beat(w, f"{title} beat", full, rnd)
    start, end = float(h.start), float(h.start + h.bars)

    old = [(c, w.song.pattern(c.pattern)) for c in h.old]
    was = [(c, p) for c, p in old if p is not None and "bass" not in _parts_of(w, p)]
    if was:  # another genre's beat was there: this one plays where that did
        kinds: dict[tuple[str, ...], list[Span]] = {}
        fills: list[Span] = []
        for c, p in was:
            if "fill" in p.name.lower():
                fills.append((c.start, c.start + c.bars))
                continue
            has = _parts_of(w, p)
            some = tuple(x for x in parts if set(drums.OWN[x]) & has)
            kinds.setdefault(some or tuple(parts[-1:]), []).append((c.start, c.start + c.bars))
        for some, spans in kinds.items():
            p = beat if len(some) >= min(4, len(parts)) else _beat(
                w, f"{title} {'kick' if some == ('kick',) else 'light'}",
                {x: full[x] for x in some}, rnd)  # fmt: skip
            w.put(p, lane, _merge(spans), start)
        if fills:
            w.put(_fill(w, full, rnd), lane, fills, fills[0][0])
        return
    if not whole or h.bars < 8:
        w.put(beat, lane, [(start, end)], start)
        return
    into = start
    light = {p: row_cells(r, 32) for p, r in g.light.items() if p in parts}
    if h.bars >= 16 and light:
        into = start + 4
        w.put(_beat(w, f"{title} light beat", light, rnd), lane, [(start, into)], start)
    fill = _fill(w, full, rnd)
    while into < end:
        stop = min(end, start + 8 * ((into - start) // 8 + 1))
        turn = stop - 2 if stop - into >= 4 else stop
        w.put(beat, lane, [(into, turn)], start)
        w.put(fill, lane, [(turn, stop)], turn)
        into = stop


def _parts_of(w: _Work, p: model.Pattern) -> set[str]:
    """What an old pattern plays, by the names of its channels."""
    return {role(w.song.rack[int(k)].name) for k in (*p.rows, *p.roll) if int(k) < len(w.song.rack)}


def _fill(w: _Work, full: dict[str, list[int]], rnd: random.Random) -> model.Pattern:
    rows = {p: list(r) for p, r in full.items()}
    for p in ("kick", "snare"):
        if p in rows:
            rows[p][24:] = [0] * 8
    on = "snare" if "snare" in rows else next(iter(rows))
    rows[on][24:] = [70, 0, 80, 0, 90, 96, 104, 116]
    return _beat(w, f"{w.g.name} fill", rows, rnd)


def _tune(w: _Work, part: str, spans: list[Span], rnd: random.Random) -> None:
    """Bass, chords or a lead over the song's own chords."""
    g, h = w.g, w.heard
    n = h.loop
    while n < 4 and n * 2 <= h.bars:  # a melody over one bar would only repeat itself
        n *= 2
    n = min(n, model.MAX_PATTERN)
    prog = h.prog[:n]
    scale, root = genres.SCALES[h.scale], 48 + h.root
    notes = (
        genres.over(w.score, part, prog, scale, root) if w.score
        else genres.play_bass(g, prog) if part == "bass"
        else genres.play_chords(g, prog) if part == "chords"
        else genres.play_lead(g, scale, root, prog, rnd)
    )  # fmt: skip
    each = [  # a chord is one hit with several notes
        [at, length, one, vel]
        for at, length, note, vel in notes
        for one in (cast("list[int]", note) if isinstance(note, list) else [note])
    ]
    p = w.pattern(f"{g.name} {part}", genres.COLOR[part], n, roll={str(w.channel[part]): each})
    w.put(p, w.track(f"{g.name} {part}"), _merge(spans), h.start)


def _instrument(
    song: model.Project, g: genres.Genre, part: str, like: scores.Score | None
) -> tuple[model.Project, int]:
    """The genre's own sound for a part, on a new channel, mixed as the genre does."""
    sound = like.sounds[part] if like else genres.tune(g.id, part)
    path, name = str(catalog.sound(sound)), f"{g.name} {part}"
    i, insert = len(song.rack), free_insert(song, [])
    _room, echo, hall, loud = genres.MIX[g.id]
    level = genres.sits(part, sound) if like else {**genres.LEVELS, **loud}[part]
    changes: list[dict[str, Any]] = [
        {"do": "instrument", "index": i, "name": name, "sound": path, "color": genres.COLOR[part],
         "insert": insert, "volume": level, "cut": part == "bass",
         **(genres.unstacked(sound) if part == "chords" else {})},
        {"do": "strip", "insert": insert, "name": name, "color": genres.COLOR[part]},
    ]  # fmt: skip
    if part == "chords":
        for slot, fx in enumerate(g.chord_fx):
            changes.append({"do": "effect", "insert": insert, "slot": slot, "effect": fx,
                            "mix": 0.35 if fx == "reverb" else 0.5})  # fmt: skip
    if part == "lead":
        changes += [
            {"do": "effect", "insert": insert, "slot": 0, "effect": "Fruity Delay 3: Ping pong",
             "mix": echo},
            {"do": "effect", "insert": insert, "slot": 1, "effect": "reverb", "mix": hall},
        ]  # fmt: skip
    return apply(song, genres.effects(changes)), i


def blend(studio: Studio, genre: str, seed: int | None = None) -> dict[str, Any]:
    """Add a genre to the open song. Undoing it is one step."""
    if genre not in genres.BY_ID:
        raise ValueError(f"no genre '{genre}'. There's {', '.join(genres.BY_ID)}")
    g, rnd = genres.BY_ID[genre], random.Random(seed)
    in_fl = not studio.project.rack and bool(studio.channels())
    like = fresh.song(genre, rnd, again=seed is not None) if genres.ours() and not in_fl else None
    if like:
        g = replace(g, beat=like.beat, light=like.light, swing=like.swing)
    names = studio.names()
    song = studio.project.model_copy(deep=True)
    if not song.clips:
        raise ValueError("There's nothing on the playlist to work with yet")
    h = listen(song, names, g)

    has = {brought(song, p) for p in song.patterns if any(
        c.pattern == p.id and not c.mute for c in song.clips)}  # fmt: skip
    own = h.roles & analysis.DRUMS
    parts = [p for p in genres.DRUMS if p in g.beat and not own & set(drums.OWN[p])]
    whole = not own & {"kick", "snare", "clap"}
    if genre in has and own:  # its beat is in already
        parts = []
    if genre not in has and not parts:  # a full kit already: only what sits on top of one
        parts = [p for p in ("perc", "open") if p in g.beat]
    tonal = [p for p in TONAL if p not in h.roles]
    if h.sung:  # a voice is the lead
        tonal = [p for p in tonal if p != "lead"]
    if not parts and not tonal:
        return {"added": [], "genre": g.name, "found": _found(song, h), "clips": []}

    channel: dict[str, int] = {}
    if in_fl:  # a project that's only in FL: its channels are FL's
        for part in parts:
            channel[part] = drums.into_fl(studio, drums.sound(part, genre))
        for part in tonal:
            sound = {"bass": g.bass_sound, "chords": g.chord_sound, "lead": g.lead_sound}[part]
            channel[part] = drums.into_fl(studio, catalog.sound(sound))
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        gone = {c.id for c in h.old}
        for c in song.clips:
            c.mute = c.mute or c.id in gone
        if not in_fl:
            for part in parts:
                channel[part] = drums.channel_for(song, part, genre)
            for part in tonal:
                song, channel[part] = _instrument(song, g, part, like)
        lane = drums.first_free(song)
        if lane + len(tonal) + 1 > drums.MAX_LANES:
            raise ValueError("there are no free tracks left on the playlist")
        w = _Work(song, g, h, channel, lane, like)
        start, end = float(h.start), float(h.start + h.bars)
        if parts:
            _drums(w, parts, whole, rnd)
        for part in tonal:
            was = [(c.start, c.start + c.bars) for c in h.old if part == "bass"
                   and (p := song.pattern(c.pattern)) and "bass" in _parts_of(w, p)]  # fmt: skip
            late = {"bass": 4, "chords": 0, "lead": 8}[part] if h.bars >= 16 else 0
            _tune(w, part, was or [(start + late, end)], rnd)
        before = song.tempo or 0
        if not h.sung:
            song.tempo = float(g.tempo)
        song.genre = genre
        if h.sure or not song.key:
            song.key = f"{genres.KEYS[h.root]} {h.scale}"
        out = studio.put(song.model_dump())
    said = ([f"{'drums' if whole else ' and '.join(drums.label(p, genre).lower() for p in parts)}"]
            if parts else []) + tonal  # fmt: skip
    return {
        **out, "genre": g.name, "added": said, "found": _found(song, h), "clips": w.clips,
        "lanes": w.lanes, "patterns": w.patterns, "start": h.start, "bars": h.bars,
        "muted": len(h.old), "tempo": [before, song.tempo], "kept_tempo": h.sung,
    }  # fmt: skip


def _found(song: model.Project, h: Heard) -> dict[str, Any]:
    return {"key": f"{genres.KEYS[h.root]} {h.scale}", "sure": h.sure, "chords": h.chords[:8],
            "bars": h.bars, "loop": h.loop}  # fmt: skip
