"""Templates: a song set up to be worked on, for the Temps tab.

temps.txt says what each one is for, its sections, its tracks and the first steps. `build` turns
one into a project: every instrument on its own channel, pattern and mixer track with a finished
chain of effects, every microphone track with a chain of its own that takes land in by themselves,
and the sections marked on the playlist. The sounds come from the genre's shelf (`fresh`), so the
same template sounds different every time, and `full` puts new music in it instead of leaving the
patterns empty. A song can be kept as a template too: `keep`.
"""

from __future__ import annotations

import json
import math
import random
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import catalog, dress, fresh, genres, model, scores
from fruitylang.studio.edits import COLORS, new_id, row_cells

KINDS = {
    "song": "Songs", "recording": "Recording", "session": "Sessions", "idea": "Ideas",
    "cover": "Covers", "finish": "Finishing",
}  # fmt: skip
TUNES = ("bass", "chords", "lead", "pad", "arp", "counter")
FX = tuple[str, float]
_PLACE: dict[str, float] = {"left": -0.7, "right": 0.7, "halfleft": -0.35, "halfright": 0.35}

# What comes from a microphone or a file: how loud (dB), where it sits, and its effects
_VOICE = (("Halo: Vocal Hall", 0.14), ("Boomerang: Vocal Throw", 0.07))
_BACK = (("Paring: Vocal, Behind", 1.0), ("Grip: Vocal, Gentle", 1.0), ("Halo: Vocal Hall", 0.28))
_GUITAR = (("Take One: Guitar In", 1.0), ("Paring: Chords, Warm", 1.0), ("Halo: Warm Room", 0.12))
CHAINS: dict[str, tuple[float, float, tuple[FX, ...]]] = {
    "beat": (-3, 0, (("Paring: Make Room", 1.0),)),
    "voice pop": (0, 0, (("VoiceNox: Studio Pop", 1.0), *_VOICE)),
    "voice rap": (0, 0, (("VoiceNox: Rap Upfront", 1.0), ("Boomerang: Slapback", 0.06))),
    "voice ballad": (0, 0, (("VoiceNox: Warm Ballad", 1.0), ("Halo: Vocal Hall", 0.2))),
    "voice rock": (0, 0, (("VoiceNox: Rock Grit", 1.0), ("Boomerang: Slapback", 0.08))),
    "voice tuned": (0, 0, (("VoiceNox: Melodic Trap", 1.0), *_VOICE)),
    "voice clean": (0, 0, (("Paring: Vocal, Clear", 1.0), ("Grip: Vocal, Up Front", 1.0), *_VOICE)),
    "double": (-8, 0, (("VoiceNox: Airy Double", 1.0), ("Paring: Vocal, Behind", 1.0))),
    "adlib": (-7, 0.3, (("VoiceNox: Ad-lib Cloud", 1.0), ("Boomerang: Wide Eighths", 0.18))),
    "harmony high": (-9, -0.45, _BACK),
    "harmony low": (-9, 0.45, _BACK),
    "choir": (-8, 0, (("Paring: Vocal, Behind", 1.0), ("Grip: Vocal, Gentle", 1.0),
                      ("Halo: Cathedral", 0.3))),
    "whisper": (-10, 0, (("VoiceNox: Whisper", 1.0), ("Halo: Bright Plate", 0.25))),
    "scratch": (-4, 0, (("VoiceNox: Clean Start", 1.0),)),
    "talk": (0, 0, (("VoiceNox: Podcast", 1.0),)),
    "guitar": (-5, 0, _GUITAR),
    "acoustic": (-2, 0, (("Take One: Clean", 1.0), ("Halo: Warm Room", 0.16))),
    "percussion": (-7, 0.15, (("Take One: Hand Drums Up Close", 1.0), ("Halo: Drum Room", 0.12))),
    "roommic": (-12, 0, (("Grip: Room Mic, Exploding", 1.0),)),
    "mic kick": (-4, 0, (("Paring: Kick, Tight", 1.0), ("Grip: Punch", 1.0))),
    "mic snare": (-5, 0, (("Paring: Snare, Crisp", 1.0), ("Grip: Punch", 1.0),
                          ("Halo: Drum Room", 0.12))),
    "mic hat": (-12, 0.25, (("Paring: Hats, Clean", 1.0),)),
    "mic toms": (-7, 0, (("Paring: Toms, Round", 1.0), ("Halo: Drum Room", 0.14))),
    "mic over": (-9, 0, (("Paring: Percussion, Clean", 1.0), ("Grip: Drum Bus", 1.0))),
    "mic bass": (-4, 0, (("Take One: Raw Bass", 1.0), ("Paring: Bass, Clear", 1.0),
                         ("Grip: Bass, Steady", 1.0))),
    "mic keys": (-7, 0, (("Paring: Chords, Warm", 1.0), ("Grip: Keys, Smooth", 1.0),
                         ("Halo: Warm Room", 0.12))),
    "stem drums": (-3, 0, (("Grip: Drum Bus", 1.0),)),
    "stem bass": (-4, 0, (("Paring: Bass, Clear", 1.0), ("Grip: Bass, Steady", 1.0))),
    "stem music": (-5, 0, (("Paring: Chords, Behind", 1.0),)),
    "bed": (-14, 0, (("Paring: Make Room", 1.0),)),
    "sfx": (-8, 0, (("Halo: Warm Room", 0.1),)),
    "reference": (-6, 0, ()),
    "master": (0, 0, (("Paring: Flat", 1.0), ("Grip: Bus Glue", 1.0))),
}  # fmt: skip


@dataclass
class Track:
    letter: str
    name: str
    what: str  # "drums", one of TUNES, or what CHAINS calls it
    place: str = ""  # left, right...
    sound: str = ""  # "": from the genre's shelf

    @property
    def plays(self) -> bool:
        return self.what == "drums" or self.what in TUNES


@dataclass
class Temp:
    id: str
    kind: str
    name: str
    about: str
    genre: str = "house"
    tempo: float = 0
    key: str = ""
    form: list[tuple[str, int, str]] = field(default_factory=list[tuple[str, int, str]])
    tracks: list[Track] = field(default_factory=list[Track])
    steps: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])

    @property
    def bars(self) -> int:
        return sum(n for _, n, _ in self.form)


def read(text: str) -> list[Temp]:
    out: list[Temp] = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        head, _, rest = line.partition(" ")
        part = [x.strip() for x in rest.split("|")]
        if head == "=":
            tid, kind, name, about = part
            if kind not in KINDS:
                raise ValueError(f"templates, line {n}: no kind '{kind}'")
            out.append(Temp(tid, kind, name, about))
            continue
        t = out[-1]
        if head == "song":
            genre, tempo, key = [*rest.split(" ", 2), "", ""][:3]
            t.genre, t.tempo, t.key = genre, float(tempo or 0), key
        elif head == "form":
            for piece in rest.split(","):
                m = re.fullmatch(r"\s*(.+?) (\d+)(?: ([A-Za-z]+))?\s*", piece)
                if not m:
                    raise ValueError(f"templates, line {n}: '{piece}'")
                t.form.append((m[1], int(m[2]), m[3] or ""))
        elif head == ">":
            t.steps.append((part[0], part[1]))
        else:
            what, sound = part[1], part[2] if len(part) > 2 else ""
            place = what.rpartition(" ")[2] if what not in CHAINS else ""
            if place:
                what = what.removesuffix(place).strip() if place in _PLACE else what
            track = Track(head, part[0], what, place if place in _PLACE else "", sound)
            if not track.plays and track.what not in CHAINS:
                raise ValueError(f"templates, line {n}: no '{what}'")
            t.tracks.append(track)
    return out


@cache
def every() -> list[Temp]:
    return read(Path(__file__).with_name("temps.txt").read_text(encoding="utf-8"))


def _playing(t: Temp, track: Track) -> Iterator[tuple[int, int, bool]]:
    """Where a track plays: from bar, how many, and whether its second pattern does."""
    at = 0
    for _, bars, who in t.form:
        if track.letter in who or track.letter.lower() in who:
            yield at, bars, track.letter not in who
        at += bars


def _tint(t: Temp, i: int) -> str:
    return genres.COLOR.get(t.tracks[i].what, "") or COLORS[i % len(COLORS)]


def listing() -> dict[str, Any]:
    """What the Temps tab shows, with where every track plays, to draw it."""
    return {
        "kinds": [{"id": k, "name": v} for k, v in KINDS.items()],
        "temps": [
            {
                "id": t.id, "kind": t.kind, "name": t.name, "about": t.about, "bars": t.bars,
                "genre": t.genre if any(x.plays for x in t.tracks) else "",
                "tempo": t.tempo, "key": t.key,
                "form": [[name, bars] for name, bars, _ in t.form],
                "tracks": [
                    {"name": x.name, "mic": not x.plays, "color": _tint(t, i),
                     "at": [[a, n] for a, n, _ in _playing(t, x)]}
                    for i, x in enumerate(t.tracks)
                ],
                "steps": [s for s, _ in t.steps],
            }
            for t in every()
        ],
        "mine": mine(),
    }  # fmt: skip


# ── building one ─────────────────────────────────────────────────────────


def _fader(db: float) -> float:
    """A mixer fader for so many decibels (0.8 is no change)."""
    return round(min(1.0, math.log1p(10 ** (db / 20) * math.expm1(2.4)) / 3), 3)


def _late(notes: list[tuple[float, float, int, int]], swing: float, by: int, low: int = 0
          ) -> list[tuple[float, float, int, int]]:  # fmt: skip
    return [(a + (swing if a % 2 == 1 else 0), long, max(0, n + by), max(1, min(127, v)))
            for a, long, n, v in notes if n + by >= low]  # fmt: skip


class _Build:
    def __init__(self, t: Temp, genre: str, full: bool, rnd: random.Random, again: bool) -> None:
        self.t, self.genre, self.full, self.rnd = t, genre, full, rnd
        self.score = fresh.song(genre, rnd, again=again)
        self.song = model.Project(loop=True, name=t.name)
        own = genre == t.genre
        self.song.tempo = float((t.tempo if own else 0) or self.score.tempo)
        self.song.key = (t.key if own else "") or self.score.key_name
        tone, mode = genres.parse_key(self.song.key)
        self.by = scores.moved(self.score, "", tone, mode != "major")
        if any(x.plays for x in t.tracks):
            self.song.genre = genre
        elif not t.key:  # only takes and files: their key isn't known yet
            self.song.key = ""
        self.insert = 0

    def strip(self, name: str, color: str) -> tuple[int, model.Strip]:
        self.insert += 1
        s = model.Strip(name=name[:24], color=color)
        self.song.mixer[str(self.insert)] = s
        return self.insert, s

    def pattern(self, name: str, color: str, bars: int, **what: Any) -> str:
        pid = new_id("p")
        self.song.patterns.append(
            model.Pattern(id=pid, name=name[:40], color=color, bars=bars, **what)
        )
        return pid

    def drums(self, track: Track, color: str) -> tuple[list[str], int]:
        """Five channels, each on its own mixer track, and two patterns: the beat, a light one."""
        s, first = self.score, len(self.song.rack)
        names = {"kick": "Kick", "snare": "Snare", "hat": "Hat", "open": "Open hat", "perc": "Perc"}
        for part, name in names.items():
            path = str(genres._drum(s, self.genre, part))  # pyright: ignore[reportPrivateUsage]
            tint = genres.COLOR.get(part, color)
            insert, _ = self.strip(name, tint)
            self.song.rack.append(
                model.Instrument(name=name, sound=path, color=tint, insert=insert, volume=0.6,
                                 pan=genres.PANS.get(part, 0.0), cut=part == "open")
            )  # fmt: skip
            dress.dress(self.song, len(self.song.rack) - 1, part, self.genre, part)
        out: list[str] = []
        for name, beat in ((track.name, s.beat), (f"{track.name}, light", s.light)):
            rows = {str(first + i): row_cells(beat.get(p, "") if self.full else "", 32)
                    for i, p in enumerate(names)}  # fmt: skip
            if self.full and s.swing:
                roll = {k: [tuple(n) for n in genres.swung(v, s.swing)] for k, v in rows.items()}
                out.append(self.pattern(name, color, 2, roll=roll))
            else:
                out.append(self.pattern(name, color, 2, rows=rows))
        return out, first

    def tune(self, track: Track, color: str) -> tuple[list[str], int]:
        """One channel with a sound that suits, on a mixer track of its own."""
        s, part, ch = self.score, track.what, len(self.song.rack)
        shelf = fresh.shelves()[self.genre][part]
        sound = track.sound or s.sounds.get(part) or next(iter(shelf))
        taken = {(r.name, r.sound) for r in self.song.rack}
        preset = str(catalog.sound(sound))
        if not track.sound and any(preset == x for _, x in taken):
            preset = str(catalog.sound(sound := self.rnd.choice(list(shelf))))
        insert, strip = self.strip(track.name, color)
        level = genres.sits(part, sound)
        gain = math.expm1(2.4 * level) * 10 ** (shelf.get(sound, 0.0) / 20)
        volume = max(0.1, min(1.0, math.log1p(gain) / 2.4))
        self.song.rack.append(
            model.Instrument(
                name=track.name, sound=preset, color=color, insert=insert, volume=round(volume, 3),
                cut=part == "bass",
                **(genres.unstacked(sound) if part == "chords" else {}),  # pyright: ignore
            )
        )  # fmt: skip
        dress.dress(self.song, ch, part, self.genre)
        if (rest := gain / math.expm1(2.4 * volume)) > 1.02:
            strip.volume = _fader(20 * math.log10(rest))
        out: list[str] = []
        for what in (part, "lead2" if part == "lead" else ""):
            if not what:
                continue
            notes = _late(s.notes.get(what, []), s.swing, self.by) if self.full else []
            bars = s.bars.get(what, 4) if notes else 4
            out.append(self.pattern(track.name + (", answer" if what == "lead2" else ""), color,
                                    bars, roll={str(ch): notes}))  # fmt: skip
            if not notes:
                break
        return out, ch

    def mic(self, track: Track, color: str) -> int:
        """A track for a microphone or a file: its chain waits on a mixer track of its own."""
        db, pan, chain = CHAINS[track.what]
        insert, strip = self.strip(track.name, color)
        strip.volume, strip.pan = _fader(db), _PLACE.get(track.place, pan)
        for slot, (name, mix) in enumerate(chain):
            if name.startswith("VoiceNox: "):
                dress.studio(self.song, strip, name.partition(": ")[2])
            else:
                knobs = {"mix": 1.0} if name.startswith(("Halo", "Boomerang")) else None
                strip.effects[str(slot)] = dress.effect(name, mix, knobs)
        return insert

    def run(self) -> model.Project:
        t, song = self.t, self.song
        song.lanes = []
        clips: list[model.Clip] = []
        for i, track in enumerate(t.tracks):
            color, lane = _tint(t, i), len(song.lanes)
            row = model.Lane(name=track.name, color=color)
            song.lanes.append(row)
            if not track.plays:
                row.insert = self.mic(track, color)
                row.mute = track.what == "reference"
                continue
            make = self.drums if track.what == "drums" else self.tune
            pids, row.plays = make(track, color)
            turn = 0
            for at, bars, light in _playing(t, track):
                pid = pids[0]
                if track.what == "drums" and light:
                    pid = pids[1]
                elif track.what == "lead" and len(pids) > 1:
                    pid, turn = pids[turn % 2], turn + 1
                clips.append(
                    model.Clip(id=new_id("c"), pattern=pid, lane=lane, start=at, bars=bars)
                )
        if any(x.plays for x in t.tracks):
            dress.finish(song, self.genre)
        else:  # takes and files bring their own loudness: only the peaks are held
            song.mixer["0"] = model.Strip(
                effects={"0": dress.effect("Cold Press: Only the Ceiling")}
            )
        song.clips = clips
        at = 0
        for name, bars, _ in t.form:
            song.sections.append(model.Section(name=name, start=at, bars=bars))
            at += bars
        while len(song.lanes) < 8:
            song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
        song.temp = model.Temp(
            id=t.id, name=t.name, steps=[model.Step(text=text, does=does) for text, does in t.steps]
        )
        for r in song.rack:
            r.fresh = False
        return model.Project.model_validate(song.model_dump())


def build(tid: str, genre: str = "", full: bool = False, seed: int | None = None) -> model.Project:
    """A template as a song. `genre`: whose sounds it gets, instead of its own. `full`: with music
    in it."""
    t = next((x for x in every() if x.id == tid), None)
    if t is None:
        raise ValueError(f"no template '{tid}'. There's {', '.join(x.id for x in every())}")
    if genre and genre not in genres.BY_ID:
        raise ValueError(f"no genre '{genre}'. There's {', '.join(genres.BY_ID)}")
    return _Build(t, genre or t.genre, full, random.Random(seed), seed is not None).run()


# ── your own ─────────────────────────────────────────────────────────────


def folder() -> Path:
    return fruity_home() / "Templates"


def _file(tid: str) -> Path:
    if not re.fullmatch(r"my-[0-9a-z]{4,20}", tid):
        raise ValueError(f"no template '{tid}'")
    f = folder() / f"{tid}.json"
    if not f.is_file():
        raise ValueError("That template is gone")
    return f


def mine() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for f in list(folder().glob("my-*.json")) if folder().is_dir() else list[Path]():
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            p = model.Project.model_validate(d["song"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        tint = {c.lane: q.color for c in reversed(p.clips) if (q := p.pattern(c.pattern))}
        out.append({
            "id": f.stem, "name": p.name, "made": float(d.get("made") or 0), "tempo": p.tempo,
            "key": p.key, "bars": p.length(), "notes": bool(d.get("notes")),
            "form": [[s.name, s.bars] for s in p.sections],
            "tracks": [{"name": x.name, "mic": bool(x.insert), "color": x.color or tint.get(i, ""),
                        "at": [[c.start, c.bars] for c in p.clips if c.lane == i][:40]}
                       for i, x in enumerate(p.lanes) if x.insert or i in tint][:16],
        })  # fmt: skip
    return sorted(out, key=lambda x: -x["made"])


def keep(song: model.Project, name: str, notes: bool = False) -> dict[str, Any]:
    """The open song as a template: its tracks, sounds, mixer, sections and tempo. `notes`: with
    what is written in it. Recordings stay out of it, their tracks and mixer tracks don't."""
    from fruitylang.studio import racks
    from fruitylang.studio.record import is_take

    name = " ".join(name.split())[:60]
    if not name:
        raise ValueError("Give the template a name")
    p = song.model_copy(deep=True)
    if not p.rack and not p.mixer:
        raise ValueError("There's nothing in this song to make a template of yet")
    for i in reversed(range(len(p.rack))):
        if not is_take(p.rack[i].sound):
            continue
        its = {x.id for x in p.patterns if x.channels() == {i}}
        for lane in {c.lane for c in p.clips if c.pattern in its}:
            p.lanes[lane].insert = p.lanes[lane].insert or p.rack[i].insert or 0
        p.clips = [c for c in p.clips if c.pattern not in its]
        p.patterns = [x for x in p.patterns if x.id not in its]
        racks.remove(p, i)
    if not notes:
        for x in p.patterns:
            x.rows = {k: [0] * len(v) for k, v in x.rows.items()}
            x.notes, x.roll = {}, {k: [] for k in x.roll}
            x.source, x.hum, x.made, x.genre = {}, {}, "", ""
        p.jam = []
    keep_one = next(a for a in p.arrangements if a.id == p.arrangement)
    p.arrangements, p.name, p.base, p.linked, p.built = [keep_one], name, "", "", ""
    p.temp, p.take = None, ""
    folder().mkdir(parents=True, exist_ok=True)
    f = folder() / f"{new_id('my-')}.json"
    f.write_text(json.dumps({"made": time.time(), "notes": notes, "song": p.model_dump()}),
                 encoding="utf-8")  # fmt: skip
    return {"id": f.stem, "name": name}


def own(tid: str) -> model.Project:
    d = json.loads(_file(tid).read_text(encoding="utf-8"))
    p = model.Project.model_validate(d["song"])
    p.temp = model.Temp(id=tid, name=p.name)
    return p


def drop(tid: str) -> dict[str, Any]:
    """One of your own templates, thrown away."""
    _file(tid).unlink()
    return {"gone": tid}
