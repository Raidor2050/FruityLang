"""The songs a genre starts with: written ones, two for each genre (scores.txt), played by
FruityLang's own plugins.

A score has its own chords as a player would voice them, a bassline, a hook with a second one that
answers it, an arpeggio, a second voice, drums and a layout. `genres.compose` puts one into any
key and tempo and mixes it.
"""

from __future__ import annotations

import re
from collections.abc import Container
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

Note = tuple[float, float, int, int]  # step, length, pitch, how hard
# genres that came later -> the one a table without them falls back on
NEAREST = {"garage": "house", "jersey": "house", "phonk": "trap", "afrohouse": "house",
           "rnb": "trap", "disco": "house", "dubstep": "dnb", "cinematic": "synthwave"}  # fmt: skip
LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
LOUD = {"!": 108, "": 94, ",": 76}
TUNES = ("bass", "chords", "pad", "lead", "arp", "counter")
DRUMS = ("kick", "snare", "hat", "open", "perc")
HAS_FX = (*DRUMS, *TUNES, "impact", "crash", "riser", "master")  # what an "fx" line can name


@dataclass
class Score:
    genre: str
    name: str
    about: str
    tempo: int
    key: str
    swing: float
    form: str = ""
    beat: dict[str, str] = field(default_factory=dict[str, str])
    light: dict[str, str] = field(default_factory=dict[str, str])
    sounds: dict[str, str] = field(default_factory=dict[str, str])
    notes: dict[str, list[Note]] = field(default_factory=dict[str, list[Note]])
    bars: dict[str, int] = field(default_factory=dict[str, int])
    mix: dict[str, float] = field(default_factory=dict[str, float])
    kit: str = ""  # its own drums, "Plugin: Preset": the genre's when it names none
    pieces: dict[str, str] = field(default_factory=dict[str, str])  # part -> another of its pieces
    fx: list[tuple[str, str, float]] = field(default_factory=list[tuple[str, str, float]])
    voiced: list[tuple[int, int, list[int]]] = field(
        default_factory=list[tuple[int, int, list[int]]]
    )  # the chords by themselves, the rhythm they are played in, and the arpeggio's order
    comp: str = ""
    order: str = ""
    like: str = ""  # a new one (`fresh`): the song whose groove it has

    @property
    def length(self) -> int:
        return sum(int(x.split()[1]) for x in self.form.split("|"))

    @property
    def root(self) -> int:
        return pitch(self.key.split()[0] + "4") % 12

    @property
    def key_name(self) -> str:
        """The key as the rest of FruityLang writes it: with sharps."""
        names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        return f"{names[self.root]} {self.key.split()[1]}"

    @property
    def minor(self) -> bool:
        return self.key.endswith("minor")


def pitch(name: str) -> int:
    """'Eb4' -> 63; C4 is the middle one."""
    m = re.fullmatch(r"([A-G])(##|#|bb|b|)(-?\d)", name)
    if not m:
        raise ValueError(f"'{name}' isn't a note")
    return 12 * (int(m[3]) + 1) + LETTERS[m[1]] + m[2].count("#") - m[2].count("b")


def tune(text: str) -> list[Note]:
    """'C5/3! r/1 Eb5/4~ ...' with a bar line after every 16 steps."""
    out: list[Note] = []
    for bar, some in enumerate(text.split("|")):
        at = 0.0
        for word in some.split():
            m = re.fullmatch(r"(r|[A-G][#b]*\d)/(\d+)([!,]?)(~?)([!,]?)", word)
            if not m:
                raise ValueError(f"'{word}' isn't a note")
            long = int(m[2])
            if m[1] != "r":  # a slur reaches into the next note, others leave a little air
                ring = long + 0.4 if m[4] else long - min(0.3, long * 0.12)
                out.append((bar * 16 + at, ring, pitch(m[1]), LOUD[m[3] or m[5]]))
            at += long
        if at != 16:
            raise ValueError(f"bar {bar + 1} has {at:g} steps, not 16: {some.strip()}")
    return out


def voicings(text: str) -> list[tuple[int, int, list[int]]]:
    """'A3 C4 E4 | F3 A3 ; G3 B3' -> (from step, to step, notes)."""
    out: list[tuple[int, int, list[int]]] = []
    for bar, some in enumerate(text.split("|")):
        halves = some.split(";")
        long = 16 // len(halves)
        for i, one in enumerate(halves):
            at = bar * 16 + i * long
            out.append((at, at + long, sorted(pitch(n) for n in one.split())))
    return out


def comped(rhythm: str, chords: list[tuple[int, int, list[int]]]) -> list[Note]:
    """Chords in a rhythm: X hard, x softer, '-' goes on, '.' nothing."""
    rows, out = rhythm.split(), list[Note]()
    if any(len(r) != 16 for r in rows):
        raise ValueError(f"'{rhythm}' isn't 16 steps a bar")
    for a, b, notes in chords:
        for at in range(a, b):
            row = rows[at // 16 % len(rows)]
            hit = row[at % 16]
            if hit not in "Xx" and not (at == a and hit == "-"):
                continue
            to = at + 1
            while to < b and rows[to // 16 % len(rows)][to % 16] == "-":
                to += 1
            hard = 100 if hit == "X" else 82
            long = to - at if to - at > 1 else 1.4
            for i, n in enumerate(notes):  # a slight roll, like a hand; the top note sings
                late = i * (0.05 if long > 2 else 0.02)
                top = 6 if i == len(notes) - 1 else -3 * (i > 0)
                out.append((at + late, max(0.3, long - 0.2 - late), n, hard + top))
    return out


def held(chords: list[tuple[int, int, list[int]]]) -> list[Note]:
    """The same harmony lying still, its low note left to the bass."""
    out: list[Note] = []
    for a, b, notes in chords:
        for n in notes[-4:]:
            some = [i for i, x in enumerate(out) if x[2] == n and abs(x[0] + x[1] - a) < 0.3]
            if some:  # a note both chords have stays down
                x = out[some[0]]
                out[some[0]] = (x[0], b - x[0] - 0.1, n, x[3])
            else:
                out.append((a, b - a - 0.1, n, 78))
    return out


def arpeggio(order: str, chords: list[tuple[int, int, list[int]]]) -> list[Note]:
    steps, out = order.split(), list[Note]()
    if len(steps) != 16:
        raise ValueError(f"'{order}' isn't 16 steps")
    for a, b, notes in chords:
        for at in range(a, b):
            step = steps[at % 16]
            if step == ".":
                continue
            i = int(step.rstrip("^"))
            up = 12 * step.count("^") + 12 * (i // len(notes))
            hard = 92 if at % 4 == 0 else 78 if at % 2 == 0 else 70
            out.append((at, 0.9, notes[i % len(notes)] + up, hard))
    return out


def drums_of(text: str) -> tuple[str, dict[str, str]]:
    """'[Sunset Grid: Gated Kit] snare=Clap' -> the kit, and the pieces it plays elsewhere."""
    from fruitylang.studio import kits

    m = re.fullmatch(r"\[(.+?: .+?)\]((?:\s+\w+=\w+)*)", text)
    if not m:
        raise ValueError(f"'{text}' isn't [Plugin: Preset] part=Piece")
    out: dict[str, str] = {}
    for word in m[2].split():
        part, _, piece = word.partition("=")
        if part not in (*DRUMS, "crash") or piece.lower() not in kits.CALLED:
            raise ValueError(f"'{word}' isn't a drum and a piece of a kit")
        out[part] = kits.CALLED[piece.lower()]
    return m[1], out


def effects_of(text: str) -> list[tuple[str, str, float]]:
    """'snare=Halo: Snare Plate@0.2 lead=...' -> (part, effect, how much), in order."""
    out: list[tuple[str, str, float]] = []
    for word in re.split(r"\s+(?=\w+=)", text.strip()):
        m = re.fullmatch(r"(\w+)=(.+?: .+)@(\d*\.?\d+)", word)
        if not m or m[1] not in HAS_FX or not 0 < float(m[3]) <= 1:
            raise ValueError(f"'{word}' isn't part=Plugin: Preset@mix")
        out.append((m[1], m[2], float(m[3])))
        if sum(x[0] == m[1] for x in out) > 3:
            raise ValueError(f"{m[1]} has more than three effects")
    return out


def read(text: str) -> list[Score]:
    out: list[Score] = []
    chords: list[tuple[int, int, list[int]]] = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        what, _, rest = line.partition(" ")
        rest = rest.strip()
        if what == "=":
            genre, name, about, tempo, key, swing = (x.strip() for x in rest.split("|"))
            out.append(Score(genre, name, about, int(tempo), key, float(swing)))
            continue
        s = out[-1]
        try:
            if what == "form":
                s.form = rest
                continue
            if what == "mix":  # decibels on a part's fader, measured by tools/hear_scores.py
                s.mix = {k: float(v) for k, v in (x.split("=") for x in rest.split())}
                continue
            if what == "kit":
                s.kit, s.pieces = drums_of(rest)
                continue
            if what == "fx":
                s.fx = effects_of(rest)
                continue
            if what in DRUMS:
                s.beat[what] = rest
                continue
            if what.startswith("light."):
                s.light[what[6:]] = rest
                continue
            if m := re.match(r"\[(.+?)\]\s*", rest):
                s.sounds[what] = m[1]
                rest = rest[m.end() :]
            if what == "chords":
                rhythm, _, voiced = rest.removeprefix("{").partition("}")
                chords = voicings(voiced)
                s.voiced, s.comp = chords, rhythm
                s.notes[what] = comped(rhythm, chords)
            elif what == "pad":
                s.notes[what] = held(chords)
            elif what == "arp":
                s.order = rest.strip("()")
                s.notes[what] = arpeggio(s.order, chords)
            else:
                s.notes[what] = tune(rest)
            tuned = what not in ("chords", "pad", "arp")
            s.bars[what] = rest.count("|") + 1 if tuned else chords[-1][1] // 16
        except (ValueError, IndexError) as e:
            raise ValueError(f"{s.name}, {what}: {e}") from None
    return out


@cache
def every() -> tuple[Score, ...]:
    return tuple(read(Path(__file__).with_name("scores.txt").read_text(encoding="utf-8")))


def near(genre: str, table: Container[str]) -> str:
    """The genre, or the nearest one a table has: `WHOLE[scores.near(genre, WHOLE)]`."""
    return genre if genre in table else NEAREST.get(genre, "house")


def of(genre: str) -> list[Score]:
    return [s for s in every() if s.genre == genre]


def heard(s: Score) -> Path:
    """Its best bars as a recording (tools/hear_scores.py makes them)."""
    name = re.sub(r"[^a-z0-9]+", "-", f"{s.genre} {s.name}".lower())
    return Path(__file__).parent / "hear" / f"{name}.ogg"


def forms(genre: str) -> dict[str, str]:
    """The layouts of a genre's scores, by the scores' names."""
    return {s.name: s.form for s in of(genre)}


def moved(s: Score, key: str | None, root: int, minor: bool) -> int:
    """How many semitones up or down puts this score into a key. A major key has the notes of the
    minor one below it, so a minor score fits both."""
    if key is not None and minor != s.minor:
        root = root + (3 if minor else 9)
    return (root - s.root + 6) % 12 - 6


# ── a score's parts over somebody else's chords ────────────────────────────


def _near(n: int, some: set[int]) -> int:
    """The closest note whose pitch class is one of these."""
    return min((n + d for d in range(-6, 7) if (n + d) % 12 in some), key=lambda x: abs(x - n))


def fitted(
    s: Score, part: str, prog: list[tuple[int, tuple[int, ...]]], scale: set[int]
) -> list[Note]:
    """The bass, chords or hook of a score with the harmony changed to `prog`, a chord a bar
    (its root and the semitones above it): the rhythm and the shape stay, the notes that carry
    weight land in the chord and the rest in the scale."""
    long, out = s.bars[part], list[Note]()
    under = {b: min(n for n in s.notes["bass"] if n[0] // 16 == b) for b in range(s.bars["bass"])}
    for bar, (root, tones) in enumerate(prog):
        tonal = {(root + t) % 12 for t in tones}
        was = [n for n in s.notes[part] if n[0] // 16 == bar % long]
        if part == "chords":  # the same hits, voiced close to the middle so changes stay small
            voiced = sorted({(root + t - 55) % 12 + 55 for t in tones})
            hits = {round(at): (at, length, hard) for at, length, _, hard in reversed(was)}
            for step in sorted(hits):
                at, length, hard = hits[step]
                out += [(bar * 16 + at % 16 + i * 0.02, length - i * 0.02, n, hard - 3 * (i > 0))
                        for i, n in enumerate(voiced)]  # fmt: skip
            continue
        by = (root - under[bar % s.bars["bass"]][2] + 6) % 12 - 6
        for i, (at, length, note, hard) in enumerate(was):
            weight = at % 4 < 0.5 or length >= 3
            pcs = {root % 12} if part == "bass" and not i else tonal if weight else scale | tonal
            out.append((bar * 16 + at % 16, length, _near(note + by, pcs), hard))
    return out
