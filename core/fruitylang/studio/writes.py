"""Tunes that Create writes by itself: "give me a bassline", "sad chords", "chords A minor, F, C, G",
"a flute melody", "make me a whole trap beat".

Everything follows what the loop already has: its key, and the chords its parts spell. A melody is
a short idea that is said, answered, said again and ended: that is what makes one stay in the ear.
Nothing is copied from anywhere, and the same seed writes the same tune.
"""  # noqa: E501

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

from fruitylang.studio import genres, model
from fruitylang.studio import patterns as re
from fruitylang.studio.genres import Chord

Note = tuple[float, float, int, int]  # (start, length) in 16ths, note, velocity

LOW = {"sub", "808", "bass", "log"}
HELD = {"pad", "strings", "vocal", "orchestra"}
CHORDAL = {"pad", "strings", "chords", "keys", "organ", "stab", "guitar", "brass", "orchestra"}
SHOTS = {"riser", "impact", "downer", "siren", "braam"}  # one sound for the whole loop

# ── chords ───────────────────────────────────────────────────────────────

# a mood -> (major or minor, the degrees, sevenths?)
MOODS: dict[str, tuple[str, list[list[int]], bool]] = {
    "sad": ("minor", [[0, 5, 2, 6], [0, 3, 5, 4], [5, 6, 0, 0]], False),
    "emotional": ("minor", [[5, 2, 6, 0], [5, 6, 0, 2]], False),
    "happy": ("major", [[0, 4, 5, 3], [0, 3, 4, 3]], False),
    "uplifting": ("major", [[5, 3, 0, 4], [3, 4, 5, 0]], False),
    "pop": ("major", [[0, 4, 5, 3], [5, 3, 0, 4]], False),
    "dark": ("minor", [[0, 0, 5, 4], [0, 5, 0, 6], [0, 1, 0, 6]], False),
    "tense": ("phrygian", [[0, 1, 0, 1], [0, 1, 6, 0]], False),
    "dreamy": ("major", [[3, 0, 3, 4], [0, 2, 3, 3]], True),
    "epic": ("minor", [[5, 6, 0, 0], [0, 5, 2, 6]], False),
    "jazz": ("major", [[1, 4, 0, 5], [1, 4, 0, 0]], True),
    "soul": ("minor", [[3, 6, 2, 5], [0, 3, 0, 4]], True),
    "gospel": ("major", [[0, 3, 1, 4], [3, 4, 2, 5]], True),
    "romantic": ("major", [[3, 4, 2, 5], [0, 5, 1, 4]], True),
    "fifties": ("major", [[0, 5, 3, 4]], False),
    "spanish": ("minor", [[0, 6, 5, 4]], False),
    "chill": ("dorian", [[0, 3, 4, 2], [0, 3, 0, 3]], True),
    "blues": ("major", [[0, 3, 0, 4]], True),
}
CALLED = {  # said -> a mood
    "sad": "sad", "melancholy": "sad", "melancholic": "sad", "lonely": "sad", "crying": "sad",
    "emotional": "emotional", "heartbreak": "emotional", "happy": "happy", "joyful": "happy",
    "cheerful": "happy", "fun": "happy", "uplifting": "uplifting", "hopeful": "uplifting",
    "inspiring": "uplifting", "pop": "pop", "catchy": "pop", "dark": "dark", "evil": "tense",
    "scary": "tense", "creepy": "tense", "horror": "tense", "tense": "tense",
    "dreamy": "dreamy", "floating": "dreamy", "epic": "epic", "cinematic": "epic",
    "heroic": "epic", "jazz": "jazz", "jazzy": "jazz", "two five one": "jazz", "soul": "soul",
    "soulful": "soul", "neo soul": "soul", "r and b": "soul", "rnb": "soul", "gospel": "gospel",
    "church": "gospel", "romantic": "romantic", "love": "romantic", "royal road": "romantic",
    "fifties": "fifties", "doo wop": "fifties", "spanish": "spanish", "flamenco": "spanish",
    "chill": "chill", "smooth": "chill", "relaxed": "chill", "blues": "blues", "bluesy": "blues",
}  # fmt: skip
FAMOUS = {"one five six four": [0, 4, 5, 3], "six four one five": [5, 3, 0, 4],
          "one six four five": [0, 5, 3, 4], "one four five": [0, 3, 4, 4],
          "one four": [0, 3, 0, 3]}  # fmt: skip

# how a chord is said, after its letter -> how it is written
SAID = {
    "": "", "major": "", "minor": "m", "seven": "7", "seventh": "7", "major seven": "maj7",
    "major seventh": "maj7", "minor seven": "m7", "minor seventh": "m7", "nine": "9",
    "ninth": "9", "major nine": "maj9", "minor nine": "m9", "minor ninth": "m9", "six": "6",
    "minor six": "m6", "diminished": "dim", "diminished seven": "dim7", "augmented": "aug",
    "suspended": "sus4", "sus four": "sus4", "sus two": "sus2", "add nine": "add9",
    "seven sus four": "7sus4", "half diminished": "m7b5", "power": "5",
}  # fmt: skip
_QUALITY_WORDS = {w for k in SAID for w in k.split()}
_SAY = {v: k for k, v in reversed(SAID.items())}
_ONE = (r"[A-G](?:#|b)?(?:maj7|maj9|min7|m7b5|maj|min|m7|m9|m6|m|7sus4|7|6|9|add9|sus2|sus4|"
        r"dim7|dim|aug|5)?(?:/[A-G][#b]?)?")  # fmt: skip
_RUN = re.compile(rf"(?<![A-Za-z#]){_ONE}(?:[\s,|>\-]+(?:and |then )?{_ONE})+(?![A-Za-z#])")


_SMALL = r"[a-g][#b]?(?:maj7|min7|m7|maj|min|m|7|dim|sus2|sus4)?"


def spell_out(raw: str) -> str:
    """Typed chords and keys as they'd be said: "Am F#m7" -> "a minor f sharp minor seven"."""
    raw = raw.replace("\u266f", "#").replace("\u266d", "b")

    def say(m: re.Match[str]) -> str:
        out: list[str] = []
        for one in re.findall(_ONE, m[0]):
            root = re.match(r"[A-G][#b]?", one)
            kind = one[len(root[0]) :].split("/")[0] if root else ""
            kind = {"maj": "", "min": "m", "min7": "m7"}.get(kind, kind)
            out.append(f"{one[0]}{' sharp' if one[1:2] == '#' else ''}"
                       f"{' flat' if one[1:2] == 'b' else ''} {_SAY.get(kind, '')}")  # fmt: skip
        return " " + " ".join(out) + " "

    # typed small: "chords am f c g"
    raw = re.sub(rf"(?i)(\bchords?\b:? )((?:{_SMALL}(?: |$)){{2,}})",
                 lambda m: m[1] + re.sub(r"\b[a-g]", lambda r: r[0].upper(), m[2]), raw)  # fmt: skip  # noqa: E501
    raw = _RUN.sub(say, raw)
    raw = re.sub(r"(?<![A-Za-z])([A-Ga-g])#", r"\1 sharp ", raw)
    raw = re.sub(r"(?<![A-Za-z])([A-G])b(?=[ m]|$)", r"\1 flat ", raw)
    return re.sub(r"(?<![A-Za-z])([A-G](?: sharp| flat)?) ?(?:m|min)(?![A-Za-z])", r"\1 minor", raw)


def said_chords(words: list[str]) -> tuple[list[str], int]:
    """The chords words begin with, and how many words they take."""
    out: list[str] = []
    i = 0
    while i < len(words):
        if out and words[i] in ("then", "and", "to", "chord"):
            i += 1
            continue
        if not re.fullmatch(r"[a-g]", words[i]):
            break
        root, i = words[i].upper(), i + 1
        if i < len(words) and words[i] in ("sharp", "flat"):
            root, i = root + ("#" if words[i] == "sharp" else "b"), i + 1
        n = next(
            (k for k in (3, 2, 1) if " ".join(words[i : i + k]) in SAID and len(words) >= i + k), 0
        )
        out.append(root + (SAID[" ".join(words[i : i + n])] if n else ""))
        i += n
    return out, i


def named_chords(plain: str) -> list[str]:
    """Chords called by name, two or more: "chords a minor f major c and g"."""
    words = plain.split()
    best: list[str] = []
    for i, w in enumerate(words):
        if w in ("chords", "chord", "progression", "play", "like", "changes") or i == 0:
            for at in (i, i + 1, i + 2):
                got, _ = said_chords(words[at:])
                best = got if len(got) > len(best) else best
    return best[:16] if len(best) >= 2 else []


def named_key(t: str) -> str:
    """The key that is said: "in f sharp minor" -> "F# minor". "" when none is."""
    m = re.search(r"\b(?:in|to|key of|key|the key|key is) (?:the key of |key of )?([a-g])( sharp| flat)?"  # noqa: E501
                  r"(?: (minor|major|dorian|phrygian))?\b", t)  # fmt: skip
    if not m or not (m[3] or "key" in t):
        return ""
    if m[1] == "a" and not (m[2] or m[3]):
        return "A minor" if re.search(r"key of a$|key a$", t) else ""
    name = m[1].upper() + {" sharp": "#", " flat": "b", None: ""}[m[2]]
    return f"{name} {m[3] or 'minor'}"


def mood_of(t: str) -> str:
    """The mood or famous progression that is named: "sad", "one five six four"."""
    for name in sorted([*FAMOUS, *CALLED], key=len, reverse=True):
        if re.search(rf"\b{name}\b", t):
            return name if name in FAMOUS else CALLED[name]
    return ""


def key_of_chords(prog: list[Chord]) -> tuple[int, str]:
    """The key some chords are in: the one that has most of their notes, home where they start."""
    notes = [(c.root + t) % 12 for c in prog for t in c.tones]

    def fits(root: int, scale: str) -> float:
        inside = sum((n - root) % 12 in genres.SCALES[scale] for n in notes) / len(notes)
        first, last = prog[0], prog[-1]
        home = 0.12 * (first.root % 12 == root) + 0.05 * (last.root % 12 == root)
        third = 3 if scale == "minor" else 4
        is_it = first.root % 12 == root and third in first.tones
        return inside + home + 0.05 * is_it

    return max(((r, s) for r in range(12) for s in ("minor", "major")), key=lambda k: fits(*k))


def progression(what: str, root: int, scale: str, sure: bool, g: genres.Genre, rnd: random.Random
                ) -> tuple[list[Chord], int, str]:  # fmt: skip
    """Four chords for a mood, by degrees, or the genre's own. In a loop that has a key already
    (`sure`) a mood of the other mode is played in the key that shares its notes."""
    if what in FAMOUS:
        lists, seventh, mode = [FAMOUS[what]], g.seventh, "major" if not sure else scale
    elif what in MOODS:
        mode, lists, seventh = MOODS[what]
        seventh = seventh or g.seventh
    else:
        mode, lists, seventh = scale, g.progression, g.seventh
    if not sure:
        scale = mode
    major, now = mode == "major", scale == "major"
    shift = 0
    if major != now:  # A minor's relative major starts on its third degree, and back
        shift = 2 if major else 5
    steps = genres.SCALES[scale]
    degrees = rnd.choice(lists)
    prog = [genres.diatonic(steps, 48 + root, (d + shift) % 7, seventh) for d in degrees]
    if what == "spanish":  # its last chord is major whatever the key says
        prog[-1] = Chord(prog[-1].root, (0, 4, 7))
    return prog, root, scale


def voiced(prog: list[Chord], low: int = 53, rich: bool = False) -> list[list[int]]:
    """Each chord where a hand would play it next: as little movement as possible."""
    out: list[list[int]] = []
    for c in prog:
        classes = sorted({(c.root + t) % 12 for t in c.tones})
        if rich and len(classes) == 4 and c.root % 12 in classes:
            classes.remove(c.root % 12)  # the bass plays it; what is left sounds open
        ways: list[list[int]] = []
        for i in range(len(classes)):
            first = low + (classes[i] - low) % 12
            notes = [first]
            for k in range(1, len(classes)):
                n = classes[(i + k) % len(classes)]
                notes.append(notes[-1] + ((n - notes[-1]) % 12 or 12))
            ways += [notes, [n - 12 for n in notes]] if first > low + 7 else [notes]
        ways = [w for w in ways if low - 5 <= w[0] and w[-1] <= low + 22] or ways
        if out:
            was = out[-1]
            best = min(ways, key=lambda w: sum(min(abs(n - m) for m in was) for n in w))
        else:
            best = min(ways, key=lambda w: abs(sum(w) / len(w) - (low + 9)))
        out.append(best)
    return out


# ── parts ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Plan:
    """What a tune is written for."""

    genre: genres.Genre
    root: int  # 0 is C
    scale: str
    prog: list[Chord]  # one a bar
    style: str = ""  # what was said about how it plays
    built_in: bool = False  # the sound is an arpeggiator: it plays by itself from held chords
    alone: bool = False  # no bass in the loop: chords bring their own low note


BASS_WAYS = {  # said -> how `genres.play_bass` calls it
    "offbeat": "offbeat", "off beat": "offbeat", "rolling": "rolling", "octaves": "octaves",
    "octave": "octaves", "walking": "walk", "walk": "walk", "sliding": "slide", "slides": "slide",
    "long": "reese", "sustained": "reese", "held": "reese", "bouncy": "tresillo",
    "groovy": "tresillo", "driving": "rolling", "simple": "reese", "syncopated": "log",
}  # fmt: skip
CHORD_WAYS = {
    "stabs": "houseStab", "stab": "houseStab", "stabby": "houseStab", "offbeat": "offbeat",
    "off beat": "offbeat", "skank": "offbeat", "held": "held", "long": "held",
    "sustained": "held", "pumping": "pump", "bouncy": "pump", "gated": "gate", "choppy": "gate",
    "rhythmic": "stab",
}  # fmt: skip
ARP_WAYS = ("up", "down", "up and down", "random")


def _way(ways: dict[str, str], style: str, usual: str) -> str:
    return next((v for k, v in sorted(ways.items(), key=lambda x: -len(x[0]))
                 if re.search(rf"\b{k}\b", style)), usual)  # fmt: skip


def bass(p: Plan, part: str, rnd: random.Random) -> list[Note]:
    usual = "log" if part == "log" else "reese" if part == "sub" else p.genre.bass
    g = replace(p.genre, bass=_way(BASS_WAYS, p.style, usual))
    out = [(float(a), float(b), int(n), int(v)) for a, b, n, v in genres.play_bass(g, p.prog)]
    if rnd.random() < 0.6 and len(p.prog) >= 4 and g.bass not in ("rolling", "offbeat"):
        # the last bar walks into the first
        end, first = len(p.prog) * 16, p.prog[0].root % 12
        near = min((n for n in range(30, 46) if n % 12 == first),
                   key=lambda n: abs(n - out[-1][2]))  # fmt: skip
        out = [(a, min(b, end - 2 - a), n, v) for a, b, n, v in out if a < end - 2]
        steps = genres.SCALES[p.scale]
        up = next((near - k for k in (1, 2, 3) if (near - k - p.root) % 12 in steps), near - 2)
        out.append((end - 2.0, 1.8, up, 92))
    return out


def held(p: Plan, low: int) -> list[Note]:
    out: list[Note] = []
    for bar, notes in enumerate(voiced(p.prog, low, p.genre.seventh)):
        for i, n in enumerate(notes):
            late = 0.0 if p.built_in else i * 0.1
            out.append((bar * 16 + late, 15.8 - late, n, 84 - i * 3))
    return out


def chords(p: Plan, part: str, rnd: random.Random) -> list[Note]:
    usual = "held" if part in HELD else "houseStab" if part in ("stab", "brass") else p.genre.chords
    how = _way(CHORD_WAYS, p.style, usual)
    low = {"strings": 57, "vocal": 57, "brass": 55, "guitar": 50}.get(part, 53)
    shapes = voiced(p.prog, low, p.genre.seventh)
    if part == "guitar" and how == "held":
        how = "strum"
    out: list[Note] = []
    for bar, notes in enumerate(shapes):
        at = bar * 16
        root = p.prog[bar].root
        if how == "strum":  # down on the beat, a lighter one up
            for start, size, up, vel in ((0, 5.6, False, 94), (6, 1.8, True, 72), (8, 3.6, False, 86),  # noqa: E501
                                         (12, 1.8, True, 70), (14, 1.9, True, 76)):  # fmt: skip
                row = notes[::-1] if up else notes
                out += [(at + start + i * 0.14, size - i * 0.14, n, vel - i * 2)
                        for i, n in enumerate(row)]  # fmt: skip
        elif how == "held":
            out += [(at + i * 0.12, 15.6 - i * 0.12, n, 84 - i * 3) for i, n in enumerate(notes)]
            if part in ("keys", "chords") and bar % 2 and rnd.random() < 0.7:
                out.append((at + 14.0, 1.8, notes[-1] + 12, 62))  # a touch at the top
        else:
            for start, size in genres.STABS[how]:
                vel = 98 if start in (0, 2) else 82
                out += [(at + start, size, n, vel - i * 2) for i, n in enumerate(notes)]
        if p.alone and part in ("keys", "chords", "organ", "guitar") and root - 12 >= 28:
            out.append((float(at), 15.4 if how == "held" else 5.6, root - 12, 80))
    return out


def arp(p: Plan, rnd: random.Random, low: int = 60) -> list[Note]:
    """The chord, one note after another."""
    if p.built_in:
        return held(p, low - 7)
    slow = re.search(r"\b(slow|eighths?|simple)\b", p.style)
    way = "up and down" if "up and down" in p.style else next(
        (w for w in ("down", "random", "up") if re.search(rf"\b{w}\b", p.style)),
        rnd.choice(["up", "up and down"]))  # fmt: skip
    every = 2 if slow or p.genre.tempo > 150 else 1
    out: list[Note] = []
    for bar, notes in enumerate(voiced(p.prog, low)):
        ladder = [*notes, *(n + 12 for n in notes)]
        run = ladder[::-1] if way == "down" else [*ladder, *ladder[-2:0:-1]] \
            if way == "up and down" else ladder  # fmt: skip
        for i in range(0, 16, every):
            n = rnd.choice(ladder) if way == "random" else run[(i // every) % len(run)]
            out.append((bar * 16 + i, every * 0.85, n, 96 if i % 4 == 0 else 74 if i % 2 else 84))
    return out


# when the notes of an idea begin, in 16ths of two bars: long and short, with room to breathe
IDEAS: dict[str, tuple[tuple[float, ...], ...]] = {
    "bouncy": ((0, 3, 6, 10, 12, 16, 19, 22), (0, 3, 6, 8, 14, 16, 22), (2, 4, 7, 10, 16, 19, 22, 26)),  # noqa: E501
    "straight": ((0, 4, 6, 8, 12, 16, 20, 22), (0, 2, 4, 8, 14, 16, 18, 24), (0, 6, 8, 12, 14, 16, 24)),  # noqa: E501
    "slow": ((0, 8, 12, 16, 24), (0, 6, 12, 16), (4, 8, 16, 20, 24)),
    "busy": ((0, 2, 3, 6, 8, 10, 11, 14, 16, 18, 19, 22, 24, 26), (0, 1, 2, 4, 6, 8, 11, 14, 16, 17, 18,  # noqa: E501
             20, 22, 26)),
}  # fmt: skip
FEEL = {"trap": "bouncy", "drill": "bouncy", "reggaeton": "bouncy", "afrobeats": "bouncy",
        "amapiano": "bouncy", "lofi": "slow", "boombap": "slow", "trance": "busy"}  # fmt: skip


def melody(p: Plan, part: str, rnd: random.Random, middle: int = 72) -> list[Note]:
    """An idea of two bars; its answer; the idea again; and an end that comes home. Strong beats
    have notes of the chord, the ones between them walk along the key."""
    scale = genres.SCALES[p.scale]
    feel = FEEL.get(p.genre.id, "straight")
    if re.search(r"\b(slow|simple|long|spacious|calm|sparse)\b", p.style) or part in (
        "vocal",
        "strings",
    ):
        feel = "slow"
    elif re.search(r"\b(fast|busy|crazy|virtuos\w*|shredding|quick)\b", p.style):
        feel = "busy"
    elif re.search(r"\b(bouncy|groovy|playful|catchy)\b", p.style):
        feel = "bouncy"
    starts = rnd.choice(IDEAS[feel])
    ladder = [n for n in range(middle - 14, middle + 16) if (n - p.root) % 12 in scale]
    home = min(range(len(ladder)), key=lambda i: abs(ladder[i] - middle))
    # the shape: where each note wants to be, up to a peak past the middle and down again
    peak = rnd.uniform(0.35, 0.75)
    height = rnd.choice([3, 4, 5])
    idea: list[tuple[float, int]] = []
    at = 0
    for s in starts:
        x = s / 32
        wish = height * (x / peak if x < peak else (1 - x) / (1 - peak))
        step = rnd.choice([-1, 1, 1, 2] if wish > at else [-2, -1, -1, 1])
        at = max(-3, min(6, at + step))
        idea.append((s, at))
    out: list[Note] = []
    halves = max(1, (len(p.prog) + 1) // 2)
    for half in range(halves):
        line = list(idea)
        if half % 2:  # the answer: the same start, another end
            turn = len(line) // 2
            line = [(s, d if i < turn else -d if rnd.random() < 0.5 else d - 2)
                    for i, (s, d) in enumerate(line)]  # fmt: skip
        for i, (s, d) in enumerate(line):
            bar = half * 2 + int(s // 16)
            if bar >= len(p.prog):
                continue
            k = max(0, min(len(ladder) - 1, home + d))
            note = ladder[k]
            if s % 8 == 0 or i == 0:
                tones = {(p.prog[bar].root + t) % 12 for t in p.prog[bar].tones[:3]}
                note = min((n for n in ladder if n % 12 in tones), key=lambda n: abs(n - note))
            last = half == halves - 1 and i == len(line) - 1
            if last:  # home, or the note above the root that leads back round
                tones = {(p.prog[bar].root + t) % 12 for t in p.prog[bar].tones[:3]}
                note = min((n for n in ladder if n % 12 in tones), key=lambda n: abs(n - middle))
            start = half * 32 + s
            follows = line[i + 1][0] if i + 1 < len(line) else 32
            size = min(follows - s, 6 if feel == "slow" else 3.6) * (0.96 if part in
                       ("flute", "sax", "vocal", "lead", "strings") else 0.8)  # fmt: skip
            size = min(size, len(p.prog) * 16 - start)
            vel = 100 if s % 8 == 0 else 88 if s % 4 == 0 else 78
            out.append((float(start), round(max(0.5, size), 2), note, vel))
    return out


def shot(p: Plan, part: str, bars: int) -> list[Note]:
    steps = bars * 16
    if part == "riser":  # it ends where the loop begins again
        size = min(steps, 64)
        return [(float(steps - size), float(size), 60, 100)]
    # a braam is a note as well: the song's own
    key = 60 if part != "braam" else p.root + (36 if p.root < 5 else 24)
    return [(0.0, float(min(steps, 32)), key, 100)]


MARCHES = (  # the steps of two bars and how hard: big ones first, small ones running to the next
    ((0, 1.0), (6, 0.7), (8, 0.95), (14, 0.6), (15, 0.7), (16, 1.0), (20, 0.6), (22, 0.7), (24, 0.95), (28, 0.7), (29, 0.6), (30, 0.75), (31, 0.85)),  # noqa: E501
    ((0, 1.0), (3, 0.7), (6, 0.8), (8, 0.95), (11, 0.7), (14, 0.8), (16, 1.0), (19, 0.7), (22, 0.8), (24, 0.9), (26, 0.8), (28, 0.9), (30, 1.0)),  # noqa: E501
    ((0, 1.0), (4, 0.6), (6, 0.6), (8, 0.9), (12, 0.6), (16, 1.0), (24, 0.9), (27, 0.7), (30, 0.8)),
)  # fmt: skip


def march(p: Plan, rnd: random.Random) -> list[Note]:
    """Big drums on the song's own note: two bars, over and over."""
    way = rnd.choice(MARCHES)
    key = p.root + (36 if p.root < 5 else 24)
    size = len(p.prog) * 16
    return [(float(b + at), 1.8, key, round(118 * hard)) for b in range(0, size, 32)
            for at, hard in way if b + at < size]  # fmt: skip


def tune(part: str, p: Plan, rnd: random.Random, middle: int = 60) -> list[Note]:
    """A part of the Create tab, written. Played by a person: no two hits quite the same."""
    if part in SHOTS:
        return shot(p, part, len(p.prog))
    if part == "wardrums":
        notes = march(p, rnd)
    elif part in LOW:
        notes = [(b * 16.0, 15.8, c.root % 12 + 36 if c.root % 12 < 5 else c.root % 12 + 24, 100)
                 for b, c in enumerate(p.prog)] if p.built_in else bass(p, part, rnd)  # fmt: skip
    elif part == "arp" or part == "harp" or re.search(r"\b(arp|arpeggio)\b", p.style):
        notes = arp(p, rnd, max(55, middle - 7))
    elif part in CHORDAL and not re.search(r"\b(melody|line|riff|solo|hook)\b", p.style):
        notes = chords(p, part, rnd)
    else:
        notes = melody(p, part, rnd, middle)
    return [(a, b, n, max(30, min(127, v + rnd.randint(-5, 5)))) for a, b, n, v in notes]


# ── what is changed about a tune, or a beat ──────────────────────────────


def turned(notes: Sequence[Note], steps: int) -> list[Note]:
    """Backwards."""
    return sorted((round(max(0.0, steps - a - b), 3), b, n, v) for a, b, n, v in notes)


def harmony(notes: Sequence[Note], root: int, scale: str, up: int = 2) -> list[Note]:
    """The same line a third above, in the key."""
    steps = genres.SCALES[scale]
    out: list[Note] = []
    for a, b, n, v in notes:
        degree = min(range(7), key=lambda d: abs((n - root - steps[d]) % 12))
        d = degree + up
        out.append((a, b, n + steps[d % 7] - steps[degree] + 12 * (d // 7), max(30, v - 14)))
    return out


def quicker(notes: Sequence[Note], steps: int) -> list[Note]:
    """Twice as fast, played twice."""
    half = [(a / 2, max(0.25, b / 2), n, v) for a, b, n, v in notes]
    return sorted([*half, *((a + steps / 2, b, n, v) for a, b, n, v in half)])


def slower(notes: Sequence[Note], steps: int) -> list[Note]:
    """Half as fast: its first half, stretched over the loop."""
    return [(a * 2, min(b * 2, steps - a * 2), n, v) for a, b, n, v in notes if a * 2 < steps]


def swung(notes: Sequence[Note], swing: float) -> list[Note]:
    """The off 16ths late by that much (0: back on the grid)."""
    out: list[Note] = []
    for a, b, n, v in notes:
        base = round(a)
        near = abs(a - base) < 0.45
        odd = near and base % 2 == 1
        at = base + swing if odd else float(base) if (near and abs(a - base) < 0.02) or odd else a
        out.append((round(at, 3), round(max(0.1, b - (at - a if at > a else 0)), 3), n, v))
    return sorted(out)


def human(notes: Sequence[Note], rnd: random.Random, steps: int, by: float = 0.09) -> list[Note]:
    """As a person plays: a hair early or late, harder and softer. The first beat holds."""
    return sorted(
        (round(a if a % 16 == 0 else max(0.0, min(steps - 0.1, a + rnd.uniform(-by, by))), 3), b, n,
         max(24, min(127, v + rnd.randint(-13, 9))))
        for a, b, n, v in notes
    )  # fmt: skip


def shorter(notes: Sequence[Note]) -> list[Note]:
    """Staccato: each note about half as long."""
    return [(a, round(max(0.25, b * 0.45), 3), n, v) for a, b, n, v in notes]


def longer(notes: Sequence[Note], steps: int) -> list[Note]:
    """Legato: each note held until the next begins."""
    starts = sorted({a for a, *_ in notes})
    after = dict(zip(starts, [*starts[1:], float(steps)], strict=True))
    return [(a, round(max(b, after[a] - a), 3), n, v) for a, b, n, v in notes]


def _together(notes: Sequence[Note]) -> list[list[Note]]:
    """Notes that begin at once, or as good as (a chord that is strummed), lowest first."""
    out: list[list[Note]] = []
    for n in sorted(notes):
        if out and n[0] - out[-1][0][0] < 0.6:
            out[-1].append(n)
        else:
            out.append([n])
    return [sorted(chord, key=lambda n: n[2]) for chord in out]


def broken(notes: Sequence[Note]) -> list[Note]:
    """Chords as arpeggios: their notes one after another, up and down, as long as the chord."""
    out: list[Note] = []
    for chord in _together(notes):
        if len(chord) < 2:
            out += chord
            continue
        run = [*chord, *chord[-2:0:-1]]
        at = min(n[0] for n in chord)
        end = max(n[0] + n[1] for n in chord)
        for i in range(max(1, round(end - at))):
            _, _, n, v = run[i % len(run)]
            out.append((at + i, 0.9, n, v if i % 4 == 0 else max(30, v - 14)))
    return out


def strummed(notes: Sequence[Note]) -> list[Note]:
    """Chords as a hand strums them: from the lowest note up, a hair apart."""
    out: list[Note] = []
    for chord in _together(notes):
        at = min(n[0] for n in chord)
        out += [(round(at + i * 0.16, 3), round(max(0.25, b - i * 0.16), 3), n, max(30, v - i * 3))
                for i, (_, b, n, v) in enumerate(chord)]  # fmt: skip
    return out


def sevenths(notes: Sequence[Note], prog: Sequence[Chord], root: int, scale: str) -> list[Note]:
    """Every chord with the seventh of the key on top of its own notes."""
    steps, out = genres.SCALES[scale], list(notes)
    for chord in _together(notes):
        if len(chord) < 3 or not prog:
            continue
        home = prog[int(chord[0][0] // 16) % len(prog)].root
        degree = min(range(7), key=lambda d: abs((home - root - steps[d] + 6) % 12 - 6))
        seventh = (root + steps[(degree + 6) % 7]) % 12
        if any(n[2] % 12 == seventh for n in chord):
            continue
        a, b, high, v = chord[-1]
        out.append((a, b, high + ((seventh - high) % 12 or 12), max(30, v - 12)))
    return sorted(out)


def locked(notes: Sequence[Note], kicks: Sequence[float], steps: int) -> list[Note]:
    """A bass that plays when the kick does, on the notes it had there."""
    tune, starts = sorted(notes), sorted(set(kicks))
    out: list[Note] = []
    for at, end in zip(starts, [*starts[1:], float(steps)], strict=True):
        _, _, n, v = next((x for x in reversed(tune) if x[0] <= at + 0.01), tune[0])
        out.append((at, round(max(0.5, min(4.0, end - at) * 0.94), 3), n, v))
    return out


def on_grid(notes: Sequence[Note], steps: int) -> list[Note]:
    return sorted((float(min(steps - 1, round(a))), b, n, v) for a, b, n, v in notes)


def roll_in(row: Sequence[Note], steps: int, note: int = model.ROOT) -> list[Note]:
    """A drum with a roll into the loop's end: quicker and louder."""
    begin = steps - 4
    out = [x for x in row if x[0] < begin]
    at, size, vel = float(begin), 0.5, 66
    while at < steps - 0.01:
        out.append((round(at, 3), size * 0.9, note, min(122, vel)))
        size = 0.5 if at < steps - 2 else 1 / 3 if at < steps - 1 else 0.25
        at, vel = at + size, vel + 5
    return out
