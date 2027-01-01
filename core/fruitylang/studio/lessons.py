# ruff: noqa: E501 -- what is said, and tables of notes
"""Things to hear: what Create plays as an example while it talks.

Every lesson has names it is asked for by ("minor seventh chord"), what to say, why it is so, and one
or more takes to listen to: often without, then with. Chords and scales are written as degrees, so
their notes and their names can't disagree. An effect can be heard on any of the sounds in SOURCES.
All of it is played by FruityLang's own plugins (sounding.py) and never touches the open song.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache

from fruitylang.studio import genres
from fruitylang.studio import patterns as re
from fruitylang.studio.sounding import PIECES, Fx, Note, Part, Take

PIANO, RHODES, STRINGS, BASS, SUB = (
    "Studio Grand",
    "Velvet Rhodes",
    "Dusk Strings",
    "Rolling House Bass",
    "Deep Sub",
)
KITS = {"trap": "Trap", "drill": "Drill", "house": "House", "trance": "Trance", "techno": "Techno", "dnb": "Drum and bass", "lofi": "Lo-fi",
        "boombap": "Boom bap", "futurebass": "Future bass", "synthwave": "Synthwave", "reggaeton": "Reggaeton", "afrobeats": "Afrobeats",
        "amapiano": "Amapiano", "garage": "House", "jersey": "Trap", "phonk": "Trap", "afrohouse": "Afrobeats", "rnb": "Lo-fi", "disco": "House",
        "dubstep": "Future bass", "cinematic": "Trap"}  # fmt: skip


@dataclass(frozen=True)
class Lesson:
    id: str
    kind: str
    names: tuple[str, ...]
    say: str
    takes: tuple[Take, ...]
    why: str = ""
    fact: str = ""  # knowledge.txt says what it is
    do: tuple[tuple[str, str], ...] = ()  # (button, order): the same in the open song
    key: str = ""  # what it is written in: then it can go into the loop
    use: int = -1  # which take goes there
    groove: str = ""  # or this ready beat does ("house/Four on the floor")
    together: bool = False  # how loud the takes are is the point

    @property
    def title(self) -> str:
        return self.names[0]


# ── writing notes ────────────────────────────────────────────────────────

MAJOR = (0, 2, 4, 5, 7, 9, 11)
LETTERS = "CDEFGAB"


def semitones(degree: str) -> int:
    """ "b3" -> 3, "#11" -> 18, "bb7" -> 9: semitones over the root."""
    bare = degree.lstrip("b#")
    n = int(bare) - 1
    return MAJOR[n % 7] + 12 * (n // 7) + degree.count("#") - degree[: -len(bare)].count("b")


def spelled(degree: str, root: str = "C") -> str:
    """The note of that degree as it is written: "b3" is E flat over C, and G over E."""
    n = int(degree.lstrip("b#")) - 1
    letter = LETTERS[(LETTERS.index(root[0]) + n) % 7]
    off = (genres.note_class(root) + semitones(degree) - MAJOR[LETTERS.index(letter)] + 6) % 12 - 6
    return letter + {0: "", -1: " flat", 1: " sharp", -2: " double flat", 2: " double sharp"}[off]


def _and(some: list[str]) -> str:
    return ", ".join(some[:-1]) + " and " + some[-1]


def line(notes: list[tuple[float, float, int]] | list[Note], vel: float = 0.8) -> tuple[Note, ...]:
    return tuple((n[0], n[1], n[2], n[3] if len(n) > 3 else vel) for n in notes)  # type: ignore[misc]


def run(
    keys: list[int], step: float = 0.5, at: float = 0.0, long: float = 0.95, vel: float = 0.8
) -> tuple[Note, ...]:
    return tuple((at + i * step, step * long, k, vel) for i, k in enumerate(keys))


def block(
    keys: list[int], at: float = 0.0, long: float = 1.9, vel: float = 0.72
) -> tuple[Note, ...]:
    return tuple((at + 0.012 * i, long, k, vel) for i, k in enumerate(keys))


def drums(
    rows: dict[str, str],
    bars: int = 2,
    kit: str = "house",
    swing: float = 0.0,
    gain: float = 0.0,
    late: dict[str, float] | None = None,
) -> Part:
    """A beat from rows of steps, as drums.py writes them, on a kit."""
    from fruitylang.studio.drums import hits

    notes: list[Note] = []
    for piece, row in rows.items():
        notes += [
            (at / 4 + (late or {}).get(piece, 0.0), 0.2, 60 + PIECES[piece], v / 127)
            for at, v in hits(row, bars, swing)
        ]
    return Part("House Kit", tuple(sorted(notes)), {"kit": KITS[kit]}, gain=gain)


def chords(
    names: list[str],
    sound: str = PIANO,
    beats: float = 4,
    bass: bool = True,
    gain: float = 0.0,
    low: int = 53,
) -> tuple[Part, ...]:
    """A chord a bar, moving as little as a hand would, over its roots."""
    from fruitylang.studio.writes import voiced

    prog = [genres.parse_chord(c) for c in names]
    hands = voiced(prog, low)
    notes = [n for i, h in enumerate(hands) for n in block(h, i * beats, beats * 0.95)]
    if not bass:
        return (Part(sound, tuple(notes), gain=gain),)
    roots = [
        (i * beats, beats * 0.95, 36 + (c.root % 12) - (12 if c.root % 12 > 7 else 0), 0.75)
        for i, c in enumerate(prog)
    ]
    return Part(sound, tuple(notes), gain=gain), Part(sound, tuple(roots), gain=gain - 2)


def hold(keys: list[int], beats: float, sound: str = STRINGS, gain: float = 0.0) -> Part:
    return Part(sound, tuple((0.0, beats, k, 0.7) for k in keys), gain=gain)


# ── intervals ────────────────────────────────────────────────────────────

INTERVALS: list[tuple[str, str, int, str, str]] = [
    # (degree, name, semitones, how it feels, where you know it from)
    ("b2", "minor second", 1, "It is the tightest step there is, tense and close", "Two notes of it, again and again, are the shark in Jaws"),
    ("2", "major second", 2, "It is a plain step, the one most melodies walk on", "Frère Jacques starts with it"),
    ("b3", "minor third", 3, "It is the sound that makes a chord minor, often heard as sad or soft", "Greensleeves starts with it"),
    ("3", "major third", 4, "It is the sound that makes a chord major, often heard as open and happy", "When the Saints Go Marching In starts with it"),
    ("4", "perfect fourth", 5, "It is strong and open, and it likes to move on", "Amazing Grace starts with it"),
    ("b5", "tritone", 6, "It is restless: exactly half an octave, and it wants to go somewhere", "Maria from West Side Story starts with it"),
    ("5", "perfect fifth", 7, "It is the steadiest after the octave. Power chords are made of it", "Twinkle Twinkle Little Star jumps up by one after its first two notes"),
    ("b6", "minor sixth", 8, "It is wide and a little aching", "The Entertainer leaps up by one near its start"),
    ("6", "major sixth", 9, "It is wide, warm and friendly", "My Bonnie Lies Over the Ocean starts with it"),
    ("b7", "minor seventh", 10, "It is bluesy and unfinished, like a question", "It is what turns a plain chord into a bluesy one"),
    ("7", "major seventh", 11, "Alone it is sharp, one step short of the octave. Inside a chord it turns dreamy", "The chorus of Take On Me starts with it"),
    ("8", "octave", 12, "It is the same note again, higher", "Somewhere Over the Rainbow starts with it"),
]  # fmt: skip
COUNT = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
]


def _intervals() -> list[Lesson]:
    out: list[Lesson] = []
    for degree, name, n, feels, known in INTERVALS:
        more = (
            ("augmented fourth", "diminished fifth")
            if name == "tritone"
            else (name.split()[1],)
            if "perfect" in name
            else ()
        )
        steps = f"{COUNT[n]} semitone{'s'[: n != 1]}"
        plain = () if name.endswith("seventh") else (name,)  # a chord is called that too: `_two`
        out.append(Lesson(
            f"interval-{name.replace(' ', '-')}", "interval", (*plain, f"{name} interval", *more, *(f"{m} interval" for m in more)),
            f"{feels}. From C it is {spelled(degree)}, {steps} up.",
            (Take("Up, then together", (Part(PIANO, (*run([60, 60 + n], 1), *block([60, 60 + n], 2, 2.5))),), 92),),
            why=f"{known}. An interval is only a distance: count {steps} up from any note and you have it.",
        ))  # fmt: skip
    return out


# ── chords ───────────────────────────────────────────────────────────────

CHORDS: list[tuple[str, tuple[str, ...], str, str, str]] = [
    # (id, names, degrees, how it feels, fact)
    ("major", ("major chord", "major triad"), "1 3 5", "It sounds settled and bright", ""),
    ("minor", ("minor chord", "minor triad"), "1 b3 5", "It sounds darker, many would say sad. Only one note differs from major", ""),
    ("dim", ("diminished chord", "diminished triad"), "1 b3 b5", "It is tense and wants to move on, so it works as a bridge between two other chords", "dim-aug"),
    ("aug", ("augmented chord", "augmented triad"), "1 3 #5", "It floats, as if the floor was taken away", "dim-aug"),
    ("sus2", ("suspended second chord", "sus two chord", "sus two"), "1 2 5", "It is open: neither major nor minor", "sus"),
    ("sus4", ("suspended chord", "sus chord", "suspended fourth chord", "sus four chord", "sus four"), "1 4 5", "It hangs in the air: the third is missing, so it is neither major nor minor", "sus"),
    ("power", ("power chord", "fifth chord"), "1 5 8", "It has no third, so it is neither happy nor sad, only strong. Distortion loves it", "power-chord"),
    ("major7", ("major seventh chord",), "1 3 5 7", "It is soft and dreamy, at home in lo-fi, soul and jazz", "sevenths"),
    ("minor7", ("minor seventh chord",), "1 b3 5 b7", "It is mellow and warm, the bread and butter of soul, house and lo-fi", "sevenths"),
    ("seventh", ("dominant seventh chord", "seventh chord", "dominant chord", "dominant seventh"), "1 3 5 b7", "It is bluesy, and it pulls strongly to the chord a fourth above it", "sevenths"),
    ("halfdim", ("half diminished chord", "minor seventh flat five chord", "half diminished"), "1 b3 b5 b7", "It is dark but gentle, and usually leads to a dominant chord in a minor key", ""),
    ("dim7", ("diminished seventh chord",), "1 b3 b5 bb7", "It is all minor thirds, the sound of suspense in old films", ""),
    ("minmaj7", ("minor major seventh chord", "minor major chord", "spy chord"), "1 b3 5 7", "It is minor with a sharp edge, the sound of a spy film ending", ""),
    ("major6", ("major sixth chord", "sixth chord"), "1 3 5 6", "It is sweet and a little old fashioned, like a swing band's last chord", ""),
    ("minor6", ("minor sixth chord",), "1 b3 5 6", "It is dark and elegant, common in tango and older jazz", ""),
    ("add9", ("add nine chord", "added ninth chord", "add nine"), "1 3 5 9", "It is a major chord with some air on top. Pop is full of it", "extensions"),
    ("major9", ("major ninth chord",), "1 3 5 7 9", "It is lush and wide, very much at home in R&B and deep house", "extensions"),
    ("minor9", ("minor ninth chord",), "1 b3 5 b7 9", "It is deep and smoky. Deep house and neo soul lean on it", "extensions"),
    ("ninth", ("dominant ninth chord", "ninth chord"), "1 3 5 b7 9", "It is funky. Think of a guitar going chick, chick", "extensions"),
    ("minor11", ("minor eleventh chord", "eleventh chord"), "1 b3 5 b7 9 11", "It is wide and modern, nearly two chords at once", "extensions"),
    ("thirteenth", ("thirteenth chord", "dominant thirteenth chord"), "1 3 b7 9 13", "It is rich and jazzy. The fifth is left out here, as players often do", "extensions"),
]  # fmt: skip


def _low(root: str) -> int:
    """That note, as near to the middle of the piano as it gets."""
    n = genres.note_class(root)
    return 60 + n - (12 if n > 6 else 0)


def _named(root: str) -> str:
    """As the keys of a song are written: with sharps."""
    return genres.KEYS[genres.note_class(root)]


def _chords(root: str = "C") -> list[Lesson]:
    out: list[Lesson] = []
    low = _low(root)
    for cid, names, degrees, feels, fact in CHORDS:
        ds = degrees.split()
        keys = [low + semitones(d) for d in ds]
        spread = len(ds) * 0.5
        minor = "b3" in ds
        dur = Take(
            "One by one, then together",
            (Part(PIANO, (*run(keys, 0.5), *block(keys, spread + 0.25, 3.0))),),
            96,
        )
        steps = [
            f"{'root' if d == '1' else d.replace('bb', 'double flat ').replace('b', 'flat ').replace('#', 'sharp ')}"
            for d in ds
        ]
        out.append(Lesson(
            f"chord-{cid}", "chord", names, f"{feels}. From {spelled('1', root)} it is {_and([spelled(d, root) for d in ds])}.", (dur,),
            why=f"Counted in the major scale of its root, it is {_and(steps)}. Those distances stay the same from any other note.",
            fact=fact, key=f"{_named(root)} {'minor' if minor else 'major'}", use=0,
        ))  # fmt: skip
    return out


def _two() -> list[Lesson]:
    """A minor seventh is a distance, and a chord as well: both are played."""
    out: list[Lesson] = []
    for kind, steps, top, notes in (
        ("minor", "ten", "B flat", [60, 63, 67, 70]),
        ("major", "eleven", "B", [60, 64, 67, 71]),
    ):
        out.append(Lesson(
            f"both-{kind}-seventh", "chord", (f"{kind} seventh",), f"Two things have that name. As a distance, a {kind} seventh is {steps} semitones, from C up to {top}. As a chord, it is a {kind} chord with that note on top.",
            _pair((Part(PIANO, (*run([60, notes[3]], 1), *block([60, notes[3]], 2, 2.0))),), (Part(PIANO, (*run(notes, 0.5), *block(notes, 2.25, 3.0))),), "The distance", "The chord", 96),
            "The distance alone is edgy. The notes in between soften it, and the chord sounds warm.", "sevenths", key=f"C {kind}", use=1,
        ))  # fmt: skip
    return out


# ── scales ───────────────────────────────────────────────────────────────

SCALES: list[tuple[str, tuple[str, ...], str, str, str]] = [
    ("major", ("major scale", "ionian scale", "ionian mode", "ionian"), "1 2 3 4 5 6 7", "The plain, bright one: do re mi", "scale-what"),
    ("minor", ("minor scale", "natural minor scale", "aeolian scale", "aeolian mode", "natural minor", "aeolian"), "1 2 b3 4 5 b6 b7", "The usual dark one. Most trap, drill and trance is written in it", "scale-what"),
    ("harmonic-minor", ("harmonic minor scale", "harmonic minor"), "1 2 b3 4 5 b6 7", "Minor with a raised seventh. The wide gap before it sounds dramatic, a little eastern to many ears", "harmonic-minor"),
    ("melodic-minor", ("melodic minor scale", "melodic minor", "jazz minor"), "1 2 b3 4 5 6 7", "Minor below, major above: smooth on the way up. Jazz uses it a lot", ""),
    ("dorian", ("dorian scale", "dorian mode", "dorian"), "1 2 b3 4 5 6 b7", "Minor with a brighter sixth. Cool rather than sad, loved in funk, house and jazz", "modes"),
    ("phrygian", ("phrygian scale", "phrygian mode", "phrygian"), "1 b2 b3 4 5 b6 b7", "Minor with a low second right above home. Dark and threatening, at home in drill, techno and flamenco", "modes"),
    ("lydian", ("lydian scale", "lydian mode", "lydian"), "1 2 3 #4 5 6 7", "Major with a raised fourth. It floats, which film composers love", "modes"),
    ("mixolydian", ("mixolydian scale", "mixolydian mode", "mixolydian"), "1 2 3 4 5 6 b7", "Major with a lowered seventh. Relaxed and bluesy: rock, funk and folk", "modes"),
    ("locrian", ("locrian scale", "locrian mode", "locrian"), "1 b2 b3 4 b5 b6 b7", "The unstable one: even its fifth is lowered, so home never feels like home", "modes"),
    ("major-pentatonic", ("major pentatonic scale", "major pentatonic"), "1 2 3 5 6", "Five notes of the major scale with no tense ones left, so nearly everything you play fits", "pentatonic"),
    ("minor-pentatonic", ("minor pentatonic scale", "minor pentatonic", "pentatonic scale", "pentatonic"), "1 b3 4 5 b7", "Five notes, no clashes. Half of all riffs live here, and it is the safest place to start a melody", "pentatonic"),
    ("blues", ("blues scale", "blue note scale", "blue note"), "1 b3 4 b5 5 b7", "The minor pentatonic with one extra note squeezed in, the flat five", "blue-notes"),
    ("whole-tone", ("whole tone scale", "whole tone"), "1 2 3 #4 #5 b7", "Only whole steps, so nothing pulls anywhere. The sound of a dream beginning", ""),
    ("chromatic", ("chromatic scale", "chromatic"), "1 #1 2 #2 3 4 #4 5 #5 6 #6 7", "All twelve notes. Not a mood by itself, but good for sliding into other notes", ""),
    ("phrygian-dominant", ("phrygian dominant scale", "phrygian dominant", "spanish scale"), "1 b2 3 4 5 b6 b7", "Phrygian with a major third. You will know it from flamenco and klezmer", ""),
    ("diminished", ("diminished scale", "octatonic scale", "octatonic"), "1 2 b3 4 b5 b6 6 7", "Whole step, half step, all the way up: eight notes, for suspense", ""),
]  # fmt: skip


def _scales(root: str = "C") -> list[Lesson]:
    out: list[Lesson] = []
    low = _low(root)
    for sid, names, degrees, feels, fact in SCALES:
        ds = degrees.split()
        up = [low + semitones(d) for d in ds] + [low + 12]
        step = 0.5 if len(up) < 11 else 0.375
        end = len(up) * step
        beats = end + len(up) * step * 0.0 + 2.5
        drone = [36, 48] if ("b5" in ds and "5" not in ds) or sid == "whole-tone" else [36, 43, 48]
        takes = (
            Take(
                "Up, over its home note",
                (
                    Part(PIANO, (*run(up, step), (end, 2.4, low, 0.7))),
                    hold([k + low - 60 for k in drone], beats, "Warm Analog", -5),
                ),
                104,
            ),
        )
        names_ = (
            ""
            if len(ds) > 8
            else f" From {spelled('1', root)} it goes {_and([spelled(d, root) for d in ds])}."
        )
        out.append(Lesson(
            f"scale-{sid}", "scale", names, f"{feels}.{names_}", takes,
            why=f"Against the major scale it is {_and([d.replace('b', 'flat ').replace('#', 'sharp ') for d in ds])}. What gives it its colour is where the half steps fall." if sid != "major" else "Its steps are whole, whole, half, whole, whole, whole, half. Every other scale is described by how it differs from this one.",
            fact=fact,
        ))  # fmt: skip
    return out


# ── progressions and harmony ─────────────────────────────────────────────

PROGRESSIONS: list[tuple[str, tuple[str, ...], list[str], str, str, str, str]] = [
    # (id, names, chords, key, what to say, why, fact)
    ("pop", ("pop progression", "one five six four", "four chords", "pop chords", "four chord song"), ["C", "G", "Am", "F"], "C major", "One, five, six, four: C, G, A minor, F. Countless pop songs go round on it.", "It has home, the pull of the five, the sad relative and the soft four, and its end leads straight back to its start.", "pop-chords"),
    ("sad-pop", ("six four one five", "sad pop progression", "sad progression", "emotional progression"), ["Am", "F", "C", "G"], "A minor", "The same four chords, started from the minor one: A minor, F, C, G. It feels more serious at once.", "Whatever chord comes first is heard as home, so the same loop can lean sad or happy.", "pop-chords"),
    ("fifties", ("fifties progression", "doo wop progression", "one six four five"), ["C", "Am", "F", "G"], "C major", "One, six, four, five: the doo wop changes of the fifties.", "The last chord is the five, which pulls you back round.", ""),
    ("ii-v-i", ("two five one", "ii v i", "jazz progression", "two five one progression"), ["Dm7", "G7", "Cmaj7", "Cmaj7"], "C major", "Two, five, one: the sentence jazz is written in. D minor seven, G seven, C major seven.", "Each root falls a fifth to the next, the strongest pull there is, and the inner notes move by half steps.", "ii-v-i"),
    ("andalusian", ("andalusian cadence", "andalusian progression", "spanish progression", "flamenco progression"), ["Am", "G", "F", "E"], "A minor", "Four steps down: A minor, G, F, E. Flamenco, surf rock and plenty of trap.", "The bass simply walks down, and the last chord is major where you expect minor.", "andalusian"),
    ("royal-road", ("royal road", "royal road progression", "anime progression", "anime chords"), ["Fmaj7", "G", "Em7", "Am"], "C major", "Four, five, three, six: the royal road, all over Japanese pop.", "It never lands on home, so it keeps yearning.", "royal-road"),
    ("epic", ("epic progression", "one six three seven", "minor progression", "trap progression"), ["Am", "F", "C", "G"], "A minor", "Minor one, six, three, seven: big and driving. Trance and film trailers lean on it.", "After the minor home, every chord is major, so it lifts without getting cheerful.", ""),
    ("canon", ("canon progression", "pachelbel progression", "pachelbel canon", "canon chords"), ["C", "G", "Am", "Em", "F", "C", "F", "G"], "C major", "Pachelbel's Canon, in C: eight chords that sound like a wedding.", "The bass drops a fourth and climbs a step, over and over, which feels endless.", ""),
    ("house-minor", ("house progression", "deep house progression", "deep house chords"), ["Am7", "Dm7", "Am7", "Em7"], "A minor", "Minor sevenths only: one, four, one, five. Deep house can live on this for an hour.", "All the chords share notes, so nothing jumps and the groove stays in front.", ""),
    ("lofi", ("lofi progression", "lofi chords", "neo soul progression"), ["Fmaj7", "Em7", "Dm7", "Cmaj7"], "C major", "Four, three, two, one, all as sevenths: a slow walk downstairs. Very lo-fi.", "Every note of each chord only steps down a little, so it feels like one long breath out.", ""),
    ("minor-four", ("borrowed chord", "minor four chord", "minor four", "minor four progression", "borrowed chords"), ["C", "F", "Fm", "C"], "C major", "The minor four: F turns to F minor on the way home. One note drops, and it hurts nicely.", "That F minor is borrowed from C minor. The note A falls to A flat, then to G.", "borrowed"),
    ("secondary", ("secondary dominant", "secondary dominants", "five of five"), ["C", "D7", "G7", "C"], "C major", "A secondary dominant: D seven doesn't belong to C major, but it makes the G that follows feel earned.", "For a moment G is treated as home, and D seven is the five of G.", "secondary-dominant"),
    ("neapolitan", ("neapolitan chord", "neapolitan"), ["Cm", "Db", "G7", "Cm"], "C minor", "The Neapolitan: a major chord a half step above home, before the five. Dark velvet.", "It uses the lowered second step, and both its root and the note after it lean on home from either side.", "neapolitan"),
    ("tritone-sub", ("tritone substitution", "tritone sub"), ["Dm7", "Db7", "Cmaj7", "Cmaj7"], "C major", "The tritone substitution: instead of G seven, D flat seven. The bass slides down by half steps.", "G seven and D flat seven share the same two tense notes, so either one can pull home.", "tritone-sub"),
    ("picardy", ("picardy third", "picardy"), ["Cm", "Fm", "G7", "C"], "C minor", "The Picardy third: everything is minor, and the very last chord turns major. A window opens.", "Only one note changes, the third of the last chord.", "picardy"),
    ("fifths", ("circle of fifths progression", "circle of fifths", "circle progression"), ["Am7", "Dm7", "G7", "Cmaj7", "Fmaj7", "Bm7b5", "E7", "Am7"], "A minor", "Round the circle: each root goes up a fourth, and the song seems to roll by itself.", "A root falling a fifth, which is the same as rising a fourth, is the strongest step in harmony.", "circle"),
]  # fmt: skip


def _progressions() -> list[Lesson]:
    out: list[Lesson] = []
    for pid, names, some, key, say, why, fact in PROGRESSIONS:
        beats = 2 if len(some) > 4 else 4
        sound = (
            RHODES if pid in ("ii-v-i", "house-minor", "lofi", "tritone-sub", "fifths") else PIANO
        )
        out.append(Lesson(f"prog-{pid}", "progression", names, say, (Take("All of it", chords(some, sound, beats), 112),), why, fact, key=key, use=0))  # fmt: skip
    blues = ["C7", "C7", "C7", "C7", "F7", "F7", "C7", "C7", "G7", "F7", "C7", "G7"]
    out.append(Lesson("prog-blues", "progression", ("twelve bar blues", "blues progression", "12 bar blues", "blues chords"), "The twelve bar blues: four bars of one, two of four, two of one, then five, four and home.",
                      (Take("Twelve bars, quickly", (*chords(blues, "Drawbar Growl", 4), drums({"kick": "X.......X.......", "snare": "....X.......X...", "ride": "x...x.x.x...x.x."}, 12, "boombap", gain=-1)), 208),),
                      "Three chords and a fixed length mean that players who never met can start together. All three are seventh chords, which is what makes it blue.", "blues-bars", key="C major", use=-1))  # fmt: skip
    return out


def _pair(
    a: tuple[Part, ...],
    b: tuple[Part, ...],
    first: str,
    then: str,
    tempo: float = 100,
    say: tuple[str, str] = ("", ""),
) -> tuple[Take, Take]:
    """Two takes to compare. What is said before each: the label itself when nothing better is given."""
    return Take(first, a, tempo, say[0] or f"First, {first[0].lower() + first[1:]}."), Take(then, b, tempo, say[1] or f"Now, {then[0].lower() + then[1:]}.")  # fmt: skip


def _harmony() -> list[Lesson]:
    def held(rows: list[list[int]], sound: str = PIANO, beats: float = 4) -> tuple[Part, ...]:
        return (
            Part(
                sound,
                tuple(n for i, r in enumerate(rows) for n in block(r, i * beats, beats * 0.95)),
            ),
        )

    return [
        Lesson("major-minor", "harmony", ("major minor", "happy sad chords", "major key minor key", "major sound"), "Major is often heard as bright, minor as dark. Between the two chords only the middle note moves, by one half step.",
               _pair(held([[60, 64, 67], [65, 69, 72], [60, 64, 67]], beats=2), held([[60, 63, 67], [65, 68, 72], [60, 63, 67]], beats=2), "Major", "Minor", 88),
               "The third decides. Whether minor means sad is partly something we learn: in many styles it is simply the usual sound.", "major-minor"),
        Lesson("inversions", "harmony", ("inversion", "chord inversion", "inverted chord", "inversions"), "An inversion is the same chord with another of its notes at the bottom. Here is C three times: on C, on E, then on G.",
               (Take("Three ways up", held([[60, 64, 67], [64, 67, 72], [67, 72, 76]], beats=2), 92),), "The lowest note decides how settled a chord feels. On its root it rests, on its fifth it leans.", "inversion"),
        Lesson("voice-leading", "harmony", ("voice leading", "smooth chord changes", "chord jump", "chords smooth"), "Voice leading: let every note go to the nearest one in the next chord, instead of jumping with the whole hand.",
               _pair(held([[60, 64, 67], [67, 71, 74], [69, 72, 76], [65, 69, 72]], RHODES, 2), held([[60, 64, 67], [59, 62, 67], [60, 64, 69], [60, 65, 69]], RHODES, 2), "Jumping", "Moving as little as it can", 92),
               "Notes that stay or step sound like a few singers. Notes that jump sound like a hand moving over keys.", "voice-leading"),
        Lesson("sevenths", "harmony", ("add seventh", "triad seventh", "richer chords"), "A seventh on top turns a plain chord into a richer one. Same progression, one more note each.",
               _pair(chords(["Am", "Dm", "G", "C"], RHODES, 2), chords(["Am7", "Dm7", "G7", "Cmaj7"], RHODES, 2), "Plain chords", "With sevenths", 92),
               "The extra note rubs softly against the root, which gives warmth and a little tension.", "sevenths", (("Add sevenths to the chords", "add sevenths to the chords"),), "C major", 1),
        Lesson("open-voicing", "harmony", ("open voicing", "chord spread", "spread chord", "spread voicing", "closed voicing", "wide chord"), "Spread the notes over more than an octave and the same chord gets bigger and clearer.",
               _pair(held([[57, 60, 64], [53, 57, 60]], STRINGS, 4), held([[45, 60, 64, 69], [41, 57, 60, 65]], STRINGS, 4), "Close together", "Spread out", 92), "Low notes need room: close together down there they blur, far apart they ring.", "spread"),
        Lesson("low-chords", "harmony", ("low chords", "muddy chords", "chords too low"), "Chords played low turn to mud. An octave up, the same ones are clear.",
               _pair(chords(["Am", "F"], PIANO, 4, False, low=36), chords(["Am", "F"], PIANO, 4, False, low=55), "Down low", "Up where they breathe", 96),
               "In the lows the ear can't separate notes that lie close together. Keep big gaps down there, small ones higher up.", "low-chords", (("Chords an octave up", "chords an octave up"),), "A minor", 1),
        Lesson("cadence", "harmony", ("cadence", "perfect cadence", "authentic cadence"), "A cadence is how a phrase ends, like a full stop. Five to one is the strongest.",
               (Take("Four, five, one", chords(["C", "F", "G7", "C"], PIANO, 2), 84),), "The five chord holds the note just under home, and the ear wants it to finish the climb.", "cadence", key="C major", use=0),
        Lesson("plagal", "harmony", ("plagal cadence", "amen cadence", "amen chord"), "The plagal cadence: four to one. It is the Amen at the end of a hymn, softer than five to one.",
               (Take("Four, one", chords(["C", "F", "F", "C"], "Sunday Organ", 2), 80),), "There is no leading note in the four chord, so it settles instead of pulling.", "cadence", key="C major", use=0),
        Lesson("deceptive", "harmony", ("deceptive cadence", "interrupted cadence", "surprise chord"), "The deceptive cadence: you expect home and get the six instead. The story goes on.",
               _pair(chords(["C", "F", "G7", "C"], PIANO, 2), chords(["C", "F", "G7", "Am"], PIANO, 2), "What you expect", "What you get", 88), "A minor shares two of its three notes with C, so it works as home and still surprises.", "cadence", key="C major", use=1),
        Lesson("tension", "harmony", ("tension release", "tension and release", "resolve", "resolution", "tension"), "Tension and release: a chord that hangs, then the one it was waiting for.",
               (Take("Hang, then land", chords(["Gsus4", "G7", "C", "C"], STRINGS, 2), 76),), "Music mostly works by making you expect something. The later the answer, the better it feels, up to a point.", "consonance", key="C major", use=0),
        Lesson("dissonance", "harmony", ("dissonance", "consonance", "consonance dissonance", "clashing note"), "Consonant notes blend, dissonant ones rub. Neither is wrong: the rub is what makes the rest feel good.",
               _pair(held([[60, 64, 67], [60, 67, 72]], STRINGS, 2), held([[60, 61, 67], [60, 66, 71]], STRINGS, 2), "Consonant", "Dissonant", 76), "Notes whose vibrations fit together in simple ratios share many overtones. Others beat against each other.", "consonance"),
        Lesson("modulation", "harmony", ("modulation", "key change", "change key", "truck driver"), "A key change: the same phrase, a whole step higher. The room gets brighter.",
               (Take("Up a whole step", chords(["C", "F", "G", "C", "D", "G", "A", "D"], PIANO, 2), 116),), "Nothing in the chords changed but the place. The ear remembers the old home, so the new one feels lifted.", "modulation", (("Move it up a step", "change the key up two semitones"),)),
        Lesson("pedal-point", "harmony", ("pedal point", "pedal note", "pedal", "drone bass"), "A pedal point: the bass stays on one note while the chords move over it.",
               _pair(chords(["Am", "G", "F", "G"], STRINGS, 2), (chords(["Am", "G", "F", "G"], STRINGS, 2, False)[0], Part(STRINGS, tuple((i * 2.0, 1.95, 33, 0.8) for i in range(4)), gain=-1)), "The bass follows", "The bass stays", 88),
               "The chords rub against a floor that won't move. That is tension without a single strange chord.", "pedal"),
        Lesson("arpeggio", "harmony", ("arpeggio", "arpeggios", "broken chord", "arp chord"), "An arpeggio is a chord played one note after another.",
               _pair(chords(["Am", "F"], "Crystal Pluck", 4, False, low=60), (Part("Crystal Pluck", (*run([57, 60, 64, 69, 72, 69, 64, 60], 0.5, 0), *run([53, 57, 60, 65, 69, 65, 60, 57], 0.5, 4))),), "As a chord", "As an arpeggio", 118),
               "The harmony is the same, but now it has a rhythm, so it moves without any drums.", "", (("Break up the chords", "break the chords into an arpeggio"),), "A minor", 1),
        Lesson("strum", "harmony", ("strum", "strumming", "strummed chord"), "Strummed: the notes of a chord start a few hundredths of a second apart, as on a guitar.",
               _pair((Part("Nylon Guitar", tuple(n for i in (0, 2, 4, 6) for n in line([(i, 1.9, k) for k in (45, 52, 57, 60, 64)]))),), (Part("Nylon Guitar", tuple(n for i in (0, 2, 4, 6) for n in line([(i + j * 0.055, 1.9 - j * 0.055, k) for j, k in enumerate((45, 52, 57, 60, 64))]))),), "All at once", "Strummed", 92),
               "Real hands never hit everything at the same moment. The ear knows.", "", (("Strum the chords", "strum the chords"),)),
        Lesson("chord-rhythm", "harmony", ("chord rhythm", "rhythm chords", "stab rhythm", "chord stab"), "The same chords, first held, then played as short stabs around the beat. The harmony is equal, the dance isn't.",
               _pair(chords(["Am7", "Fmaj7"], RHODES, 4, False), (Part(RHODES, tuple(n for b, c in ((0, [57, 60, 64, 67]), (4, [57, 60, 64, 65])) for at in (0, .75, 2.5, 3.5) for n in block(c, b + at, 0.3, 0.85))),), "Held", "In rhythm", 122),
               "Where a chord starts and stops is a rhythm of its own. Leave out the beat where the kick is and both get stronger.", "rhythm-chords", key="A minor", use=1),
    ]  # fmt: skip


# ── melody ───────────────────────────────────────────────────────────────


def _melody() -> list[Lesson]:
    bed = chords(["Am", "F"], RHODES, 4, gain=-6)
    tune = "Lonely Square"
    call = [(0, 0.5, 69), (0.5, 0.5, 72), (1, 1, 76), (2, 0.5, 74), (2.5, 0.5, 72)]
    answer = [(4, 0.5, 72), (4.5, 0.5, 74), (5, 1, 72), (6, 1.5, 69)]
    motif = [(0, 0.5, 69), (0.5, 0.5, 71), (1, 1, 72)]

    def on(notes: list[tuple[float, float, int]], sound: str = tune, gain: float = 0.0) -> Part:
        return Part(sound, line(notes), gain=gain)

    return [
        Lesson("call-response", "melody", ("call and response", "call response", "question answer", "question answer phrase", "question and answer melody"), "Call and response: a phrase that asks, and another that answers. Leave a gap between them.",
               (Take("A question, then an answer", (*bed, on(call), on(answer, "Glass Bells", 1)), 96),), "The first phrase ends high and open, the second comes down to the home note. Ears like a conversation.", "call-response", key="A minor", use=0),
        Lesson("motif", "melody", ("motif", "motif variation", "repeat idea", "develop melody", "sequence"), "A motif is a tiny idea. Say it, say it again a little higher, then change its end.",
               (Take("Three notes, four times", (*chords(["Am", "F"], RHODES, 4, gain=-6), on([*motif, *((a + 2, b, k + 3) for a, b, k in [(0, .5, 69), (.5, .5, 71), (1, 1, 73)]), *((a + 4, b, k) for a, b, k in motif), (6, .5, 76), (6.5, .5, 74), (7, 1, 72)])), 100),),
               "Repeating makes it known, changing keeps it alive. Three notes are enough for a whole song.", "motif", key="A minor", use=0),
        Lesson("leap-step", "melody", ("melody leap", "leap step", "stepwise melody", "melody steps", "melody jump"), "Mostly steps, one leap. The leap is what you remember, the steps make it singable.",
               _pair((*bed, on([(i * .5, .45, k) for i, k in enumerate([69, 71, 72, 74, 76, 74, 72, 71])])), (*bed, on([(0, .45, 69), (.5, .45, 71), (1, .95, 72), (2, 1.4, 79), (3.5, .45, 77), (4, .45, 76), (4.5, .45, 74), (5, .95, 72), (6, 1.8, 69)])), "Only steps", "With one leap", 100),
               "After a leap most melodies turn round and step back, as a voice would.", "write-melody"),
        Lesson("melody-space", "melody", ("space in melody", "melody space", "rests", "leave space", "too many notes"), "Leave holes. The same tune with fewer notes is easier to remember.",
               _pair((*bed, on([(i * .5, .45, k) for i, k in enumerate([69, 72, 71, 72, 74, 72, 71, 69, 72, 69, 71, 72, 74, 76, 74, 72])])), (*bed, on([(0, .45, 69), (.5, .45, 72), (1, 1.2, 74), (4, .45, 72), (4.5, .45, 71), (5, 1.4, 69)])), "Every gap filled", "With room to breathe", 100),
               "A listener sings along in the silence. A singer needs it to breathe.", "space", (("Simpler melody", "simpler melody"),)),
        Lesson("ostinato", "melody", ("ostinato", "riff repeat", "repeating figure"), "An ostinato is a short figure that never stops while the chords change under it.",
               (Take("One figure, four chords", (*chords(["Am", "F", "C", "G"], STRINGS, 4, gain=-5), Part("Crystal Pluck", tuple(n for b in range(4) for n in run([76, 72, 69, 72, 76, 72, 69, 72], .5, b * 4)))), 124),),
               "The notes stay, their meaning changes: over each chord the same figure is heard differently.", "ostinato", key="A minor", use=0),
        Lesson("counter-melody", "melody", ("counter melody", "countermelody", "counterpoint", "second melody"), "A counter melody moves when the main one rests, and goes the other way.",
               _pair((*bed, on([(0, 1.9, 76), (2, 1, 74), (3, .9, 72), (4, 1.9, 72), (6, 1.8, 69)])), (*bed, on([(0, 1.9, 76), (2, 1, 74), (3, .9, 72), (4, 1.9, 72), (6, 1.8, 69)]), on([(1, .45, 60), (1.5, .45, 62), (2, 1.9, 64), (5, .45, 65), (5.5, .45, 67), (6, 1.8, 72)], "Reed Solo", -3)), "The melody alone", "With a counter melody", 92),
               "Two lines stay apart when they differ in rhythm, direction and register.", "counterpoint", key="A minor", use=1),
        Lesson("harmony-line", "melody", ("harmony line", "harmonize melody", "harmonise melody", "melody in thirds", "thirds harmony"), "A harmony line follows the melody a third or so away.",
               _pair((*bed, on([(0, .9, 72), (1, .9, 74), (2, 1.9, 76), (4, .9, 72), (5, .9, 71), (6, 1.9, 69)])), (*bed, on([(0, .9, 72), (1, .9, 74), (2, 1.9, 76), (4, .9, 72), (5, .9, 71), (6, 1.9, 69)]), on([(0, .9, 69), (1, .9, 71), (2, 1.9, 72), (4, .9, 69), (5, .9, 67), (6, 1.9, 65)], gain=-3)), "One voice", "Two voices", 96),
               "It stays in the key, so the distance changes between three and four semitones. That is what makes it sound sung, not copied.", "", (("Harmony on the lead", "add a harmony to the lead"),), "A minor", 1),
    ]  # fmt: skip


# ── grooves ──────────────────────────────────────────────────────────────

GROOVES: dict[str, tuple[str, tuple[str, ...], str, str]] = {
    # genre: (which beat of drums.py, names, what to listen for, fact)
    "house": ("Four on the floor", ("house", "four on the floor", "deep house"), "A kick on every beat, a clap on two and four, and an open hat on every offbeat", "four-floor"),
    "techno": ("Warehouse", ("techno",), "A kick on every beat, no clap at all, hats in sixteenths and an open hat between the kicks", "tempo-techno"),
    "trance": ("Driving", ("trance",), "Four on the floor again, faster, with a bright open hat on each offbeat", "tempo-genre"),
    "trap": ("Rolling hats", ("trap",), "One snare a bar, on beat three, so it feels half as fast as it is. The hats run and roll", "hat-rolls"),
    "drill": ("Late four", ("drill", "uk drill"), "Hats in groups of three, and the snare comes late in every other bar", "tempo-drill"),
    "boombap": ("Head nod", ("boom bap", "hip hop", "old school hip hop"), "A heavy kick, a hard snare on two and four, plain eighth hats, and all of it swung", "boombap-beat"),
    "lofi": ("Dusty", ("lo fi", "chill"), "Soft and slow, the sixteenths dragged behind the beat", "tempo-lofi"),
    "dnb": ("Two step", ("drum and bass", "jungle"), "Kick, snare, then the second kick a little late, and the snare again. Fast, but the pattern is simple", "dnb-beat"),
    "dubstep": ("Half step", ("dubstep",), "One big snare on beat three and lots of empty space. The bass fills it", "tempo-dubstep"),
    "garage": ("Two step", ("uk garage", "garage", "two step"), "The kick leaves out beats, the hats skip, and everything swings", "two-step"),
    "jersey": ("Five kicks", ("jersey club", "jersey"), "Five kicks a bar: three even ones, then two quicker, bouncy ones", "jersey-history"),
    "reggaeton": ("Dembow", ("reggaeton", "dembow", "latin"), "A straight kick with the snare playing three against it: boom, chi, boom, chick", "dembow"),
    "afrobeats": ("Syncopated", ("afrobeats", "afrobeat", "afro"), "The drums talk around the beat, and percussion fills the gaps", "tempo-afro"),
    "amapiano": ("Shaker roll", ("amapiano",), "A soft steady kick, rolling shakers, and rims in odd places. The log drum bass goes on top", "log-drum"),
    "afrohouse": ("Hand drums", ("afro house",), "A house kick under hand drums and shakers", "tempo-afro"),
    "disco": ("Mirror ball", ("disco",), "Four on the floor with a hat that opens on every offbeat. House comes straight from here", "disco-history"),
    "futurebass": ("Big drop", ("future bass",), "Half time, with a big snare on three and busy hats at the end of the bar", "half-time"),
    "synthwave": ("Big snare", ("synthwave", "eighties", "rock"), "A plain rock beat with straight hats. The size of the snare does the rest", "gated"),
    "phonk": ("Drift", ("phonk",), "A stumbling kick, a hard clap, and percussion that plays the tune's rhythm", "phonk-history"),
    "rnb": ("Late night", ("r and b", "rnb", "neo soul"), "Slow, with a kick that hesitates and hats that don't quite sit straight", "njs"),
    "cinematic": ("War drums", ("cinematic", "war drums", "epic drums"), "No hats, no snare: only big low drums that answer each other", "orchestra"),
}  # fmt: skip
HATS = {
    "trap": "Trap hats run in eighths and break into quick rolls of two and three",
    "drill": "Drill hats go in threes, so they skip across the beat instead of marking it",
    "house": "House hats are about the offbeat: the open one lifts you between the kicks",
    "techno": "Techno hats run in sixteenths, every second one softer, like a machine breathing",
    "boombap": "Boom bap hats are plain eighths, loose and a bit loud, as if a drummer kept time",
    "lofi": "Lo-fi hats are soft, uneven and late",
    "garage": "Garage hats leave holes and swing hard, so they skip",
    "dnb": "Drum and bass hats keep steady eighths at a high speed and leave the drama to the snare",
    "futurebass": "Future bass hats start calm and hurry at the end of the bar",
}  # fmt: skip


def groove_part(genre: str, title: str, only: tuple[str, ...] = ()) -> Part:
    from fruitylang.studio.drums import PATTERNS, bars_of

    rows = next(r for n, r in PATTERNS[genre] if n == title)
    some = {k: v for k, v in rows.items() if not only or k in only}
    return drums(some, max(2, bars_of(rows)), genre, genres.BY_ID[genre].swing)


def _grooves() -> list[Lesson]:
    out: list[Lesson] = []
    for g, (title, names, listen, fact) in GROOVES.items():
        tempo = genres.BY_ID[g].tempo
        every = tuple(f"{n} {w}" for n in names for w in ("beat", "drums", "groove")) + tuple(
            n for n in names
        )
        out.append(Lesson(f"groove-{g}", "groove", every, f"{listen}. This is at {tempo} BPM.", (Take(title, (groove_part(g, title),), tempo),),
                          f"The tempo and where the snare falls say what a genre is before any instrument does. {genres.BY_ID[g].about}.", fact, groove=f"{g}/{title}", use=0))  # fmt: skip
        if g in HATS:
            out.append(Lesson(f"hats-{g}", "groove", tuple(f"{n} hats" for n in names), f"{HATS[g]}.", (Take(f"{names[0].capitalize()} hats", (groove_part(g, title, ("hat", "open")),), tempo),),
                              "Hats tell the body how fast it is going: more of them feels faster, even at the same tempo.", "hat-rolls" if g in ("trap", "drill") else "hats-level", use=0))  # fmt: skip
    return out


def _rhythm() -> list[Lesson]:
    base = {"kick": "X...X...X...X...", "clap": "....X.......X..."}

    def two(
        a: Part, b: Part, first: str, then: str, tempo: float = 100, say: tuple[str, str] = ("", "")
    ) -> tuple[Take, Take]:
        return _pair((a,), (b,), first, then, tempo, say)

    def beat(
        rows: dict[str, str],
        swing: float = 0,
        kit: str = "house",
        bars: int = 2,
        late: dict[str, float] | None = None,
    ) -> Part:
        return drums(rows, bars, kit, swing, late=late)

    boom = {"kick": "X......X..x.....", "snare": "....X.......X..."}
    flat, moving = "xxxxxxxxxxxxxxxx", "XoxoXoxoXoxoXoxo"
    return [
        Lesson("swing", "rhythm", ("swing", "swung", "swing drums", "straight swung", "shuffle", "swing hats"), "Swing makes every second sixteenth come late, so a stiff beat starts to walk.",
               two(beat({**boom, "hat": "xoxoxoxoxoxoxoxo"}, 0, "boombap"), beat({**boom, "hat": "xoxoxoxoxoxoxoxo"}, .33, "boombap"), "Straight", "Swung", 92),
               "Long, short, long, short: the late ones lean on the next beat, and your head follows.", "swing", (("Swing it", "add some swing"),), use=1),
        Lesson("velocity", "rhythm", ("velocity", "drum velocity", "accent", "flat velocity", "velocity hats"), "Velocity is how hard a note is played. The same hats, first all equal, then with accents.",
               two(beat({**base, "hat": flat}), beat({**base, "hat": moving}), "All equally hard", "Loud and soft", 122), "A hand can't hit sixteen times the same. When every hit is equal, the ear hears a machine.", "velocity", (("Play it by hand", "make the hats more human"),), use=1),
        Lesson("ghost", "rhythm", ("ghost note", "ghost notes", "ghost snare"), "Ghost notes are very soft hits between the real ones. You feel them more than you hear them.",
               two(beat({**boom, "hat": "x.x.x.x.x.x.x.x."}, .2, "boombap"), beat({"kick": "X......X..x.....", "snare": "....X..o.o..X..o", "hat": "x.x.x.x.x.x.x.x."}, .2, "boombap"), "Without them", "With them", 92),
               "They connect one backbeat to the next, so the groove rolls instead of stepping.", "ghost", use=1),
        Lesson("humanize", "rhythm", ("humanize", "humanise", "human drums", "laid back snare", "behind the beat", "late snare", "off grid"), "Laid back: the snare comes a few hundredths of a second late, while the kick stays on time.",
               two(beat({**boom, "hat": "x.x.x.x.x.x.x.x."}, 0, "lofi"), beat({**boom, "hat": "x.x.x.x.x.x.x.x."}, .18, "lofi", late={"snare": .055, "hat": .02}), "All on the grid", "Laid back", 84),
               "At this tempo the snare is about 40 milliseconds behind. Much more and it sounds like a mistake.", "humanize", (("Play it by hand", "make it more human"),), use=1),
        Lesson("hat-roll", "rhythm", ("hat roll", "hat rolls", "hi hat roll", "hats roll", "hats triplet"), "A hat roll squeezes extra hits into one step, often two, three or four.",
               two(beat({"kick": "X.....x...X.....", "snare": "........X.......", "hat": "x.x.x.x.x.x.x.x."}, 0, "trap"), beat({"kick": "X.....x...X.....", "snare": "........X.......", "hat": "x.x.x.r.x.x.x.tx"}, 0, "trap"), "Plain", "With rolls", 142),
               "A roll before a snare points at it, like a drum fill the size of a coin.", "hat-rolls", (("Roll the hats", "add a hat roll"),), use=1),
        Lesson("syncopation", "rhythm", ("syncopation", "syncopated", "off beat rhythm", "offbeat"), "Syncopation puts hits where you don't expect them, between the beats.",
               two(beat({"kick": "X...X...X...X...", "rim": "x...x...x...x..."}, bars=1), beat({"kick": "X...X...X...X...", "rim": "x..x..x...x.x..."}, bars=2), "On the beat", "Around the beat", 108),
               "Your body fills in the beat that is missing, and that makes you move. A middling amount works best.", "syncopation", use=1),
        Lesson("backbeat", "rhythm", ("backbeat", "back beat", "two and four", "snare on two and four"), "The backbeat: a snare on two and four. Take it away and most pop falls over.",
               two(beat({"kick": "X...X...X...X...", "hat": "x.x.x.x.x.x.x.x."}), beat({"kick": "X.......X.......", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x."}), "No backbeat", "With it", 112),
               "The strong beats are one and three. Hitting the weak ones makes the bar swing between two poles.", "backbeat", use=1),
        Lesson("half-time", "rhythm", ("half time", "halftime", "half time beat", "double time", "half time drums"), "Half time: the same tempo, but the snare comes only once a bar, on three. It feels half as fast.",
               two(beat({"kick": "X.......X.......", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x."}, 0, "dnb"), beat({"kick": "X.....x.........", "snare": "........X.......", "hat": "x.x.x.x.x.x.x.x."}, 0, "dnb"), "Full time", "Half time", 150),
               "The ear counts tempo by the snare, not by the hats.", "half-time", use=1),
        Lesson("triplet", "rhythm", ("triplet", "triplets", "eighth triplet"), "Triplets: three notes in the time of two.",
               two(Part("House Kit", tuple(sorted([*((float(b), .2, 60, .95) for b in range(4)), *((i / 2, .1, 66, .7) for i in range(8))])), {"kit": "Trap"}), Part("House Kit", tuple(sorted([*((float(b), .2, 60, .95) for b in range(4)), *((i / 3, .1, 66, .8 if i % 3 == 0 else .55) for i in range(12))])), {"kit": "Trap"}), "Two to a beat", "Three to a beat", 96),
               "Say one, two against one and a, then tri-po-let. The beat stays, its inside changes.", "triplet", use=1),
        Lesson("polyrhythm", "rhythm", ("polyrhythm", "three against two", "three over two", "cross rhythm"), "A polyrhythm is two pulses at once. Here two beats in the left hand meet three in the right.",
               (Take("Three against two", (Part("Warm Marimba", tuple((b * 2 + i, .4, 48, .85) for b in range(4) for i in range(2)), pan=-.5), Part("Warm Marimba", tuple((b * 2 + i * 2 / 3, .3, 72, .75) for b in range(4) for i in range(3)), pan=.5)), 96),),
               "They meet only on the first beat of each round. The words “nice cup of tea” have the same rhythm.", "polyrhythm"),
        Lesson("tresillo", "rhythm", ("tresillo", "three three two", "three three two rhythm", "tresillo rhythm"), "The tresillo: eight steps cut into three, three and two. It is under dembow, much of house, and half of modern pop.",
               (Take("Three, three, two", (beat({"kick": "X...X...X...X...", "rim": "X..x..x.X..x..x."}),), 100),), "Two long steps and a short one: it limps, and that makes it dance.", "clave", use=0),
        Lesson("clave", "rhythm", ("clave", "son clave", "three two clave"), "The son clave: three hits, then two. The rest of a Cuban band lines up with it.",
               (Take("Three, then two", (beat({"clave": "X..X..X...X.X...", "shaker": "xoxoxoxoxoxoxoxo"}, 0, "afrobeats"),), 96),), "The first half pulls away from the beat, the second lands on it.", "clave", use=0),
        Lesson("bossa", "rhythm", ("bossa nova", "bossa", "bossa nova beat"), "Bossa nova: a soft, steady kick, light eighths, and a rim that plays a relative of the clave.",
               (Take("Two bars, twice", (drums({"kick": "x..xx..xx..xx..x", "hat": "o.o.o.o.o.o.o.o.", "rim": "x..x..x...x..x.."}, 2, "lofi"), Part("Nylon Guitar", tuple(n for b, c in ((0, [50, 57, 60, 65]), (4, [55, 59, 62, 65])) for at in (0, .75, 1.5, 2.5, 3.25) for n in block(c, b + at, .5, .6)), gain=1)), 70),),
               "It is samba, quietly, for a small room and one guitar.", "bossa"),
        Lesson("jazz-swing", "rhythm", ("jazz drums", "jazz beat", "swing jazz", "ride cymbal pattern", "jazz ride"), "Jazz time: the ride says ding, ding-a-ding, and the hats close on two and four.",
               (Take("Ding, ding-a-ding", (Part("House Kit", tuple(sorted([*((b + at, .3, 71, v) for b in range(0, 8, 2) for at, v in ((0, .5), (1, .6), (1 + 2 / 3, .4))), *((b + 1.0, .1, 66, .7) for b in range(0, 8, 2))])), {"kit": "Boom bap"}), Part("Upright", run([45, 48, 52, 54, 55, 52, 50, 47], 1, 0, .9, .8), gain=2)), 148),),
               "The beat is on the cymbal, not on the kick, so everything else is free to talk.", "jazz-history"),
        Lesson("fill", "rhythm", ("drum fill", "fill", "fills"), "A fill is the comma at the end of a line. It says that something new is coming.",
               two(beat({"kick": "X.......X.X.....X.......X.X.....", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x."}, 0, "synthwave"), beat({"kick": "X.......X.X.....X.......X.......", "snare": "....X.......X.......X.....xxXXXX", "hat": "x.x.x.x.x.x.x.x.x.x.x.x.........", "tom": "........................x.x....."}, 0, "synthwave"), "No fill", "With a fill", 104),
               "Put one every four or eight bars. If it is every bar, it stops meaning anything.", "fill", (("Add a fill", "add a drum fill"),), use=1),
        Lesson("clap-snare", "rhythm", ("clap snare", "snare clap", "clap or snare"), "A snare has a body, a clap is only the slap. Many beats use both at once.",
               (Take("Snare", (beat({"snare": "....X.......X..."}, bars=1),), 110, "First the snare."), Take("Clap", (beat({"clap": "....X.......X..."}, bars=1),), 110, "Then the clap."), Take("Both", (beat({"snare": "....X.......X...", "clap": "....X.......X..."}, bars=1),), 110, "And both together.")),
               "The snare gives weight around 200 hertz, the clap spreads out above it.", "clap-snare"),
        Lesson("open-closed", "rhythm", ("open hat closed hat", "open hat", "closed hat"), "Closed hats tick, open ones breathe out. The open one is cut off when the next closed one comes.",
               two(beat({"hat": "x.x.x.x.x.x.x.x."}, bars=1), beat({"hat": "x...x...x...x...", "open": "..x...x...x...x."}, bars=1), "Closed", "Open on the offbeat", 122), "It is one instrument: two cymbals, and a foot that opens and closes them.", "hat-synth"),
        Lesson("less-kick", "rhythm", ("less kick", "empty kick", "kick placement", "fewer kicks"), "Take some kicks away and the ones that stay hit harder.",
               two(beat({"kick": "X.x.X.x.X.xxX.x.", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x."}, 0, "trap"), beat({"kick": "X.........X.....", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x."}, 0, "trap"), "Kicks everywhere", "Only two", 96), "Weight needs silence around it.", "less-kick", (("Simpler kick", "simpler kick"),), use=1),
    ]  # fmt: skip


# ── how sounds are made ──────────────────────────────────────────────────

BARE: dict[str, object] = {
    "a_uni": 1,
    "b_level": 0,
    "f_type": "Off",
    "e_a": 0.005,
    "e_d": 0.3,
    "e_s": 1,
    "e_r": 0.15,
    "rev": 0,
    "delay": 0,
    "glide": 0,
    "vib": 0,
    "mode": "Poly",
    "vel": 0.3,
}
LINE = (*run([57, 60, 64, 69], 0.5), (2.0, 1.8, 64, 0.8))
LOW = (
    (0.0, 0.9, 33, 0.9),
    (1.5, 0.4, 33, 0.8),
    (2.0, 0.9, 36, 0.9),
    (3.0, 0.45, 31, 0.85),
    (3.5, 0.45, 33, 0.85),
)


def _wave(notes: tuple[Note, ...] = LINE, wave: str = "Saw", **more: object) -> Part:
    return Part("Stadium Saw", notes, {**BARE, "a_wave": wave, **more})


def _synth() -> list[Lesson]:
    hum = ((0.0, 3.8, 57, 0.8),)
    pads = block([57, 60, 64], 0, 5.5)
    waves = {
        "sine": ("Sine", "A sine is the purest sound: one frequency and no overtones. Subs are made of it"),
        "triangle": ("Triangle", "A triangle is soft and hollow, like a flute or an old games console"),
        "square": ("Square", "A square is hollow and woody. It only has every second overtone, like a clarinet"),
        "saw": ("Saw", "A saw is bright and buzzy: it has every overtone. Most leads, pads and strings start here"),
    }  # fmt: skip
    out = [
        Lesson(f"wave-{k}", "sound", (f"{k} wave", k, *(("sawtooth", "sawtooth wave") if k == "saw" else (f"{k} waveform",))), f"{say}.", (Take(k.capitalize(), (_wave(LINE, w),), 100),),
               "Any steady tone is a pile of sines. Which ones, and how strong, is what you hear as its colour.", "waves") for k, (w, say) in waves.items()
    ]  # fmt: skip
    out += [
        Lesson("waveforms", "sound", ("waveform", "waveforms", "wave shapes", "basic waves"), "Four basic waves, from soft to sharp: sine, triangle, square and saw.",
               tuple(Take(k.capitalize(), (_wave(((0.0, 1.8, 57, .8),), w),), 100, f"{k.capitalize()}.") for k, (w, _) in waves.items()), "The more corners a wave has, the more overtones it brings, and the brighter it is.", "waves"),
        Lesson("detune", "sound", ("detune", "unison", "detuned", "unison detune"), "Detune plays several copies a few cents apart. They drift against each other, and it gets wide and thick.",
               _pair((_wave(pads),), (_wave(pads, a_uni=7, a_det=.35, a_wide=.9),), "One voice", "Seven, slightly out of tune", 100), "Two pitches that nearly agree beat slowly. Many of them make a shimmer.", "detune"),
        Lesson("supersaw", "sound", ("supersaw", "super saw"), "The supersaw: a stack of detuned saws. Trance and future bass are built on it.",
               _pair((_wave(pads),), (Part("Supersaw Wall", pads),), "One saw", "The whole wall", 100), "Roland's JP-8000 made it famous in 1996, with seven saws at once.", "supersaw"),
        Lesson("low-pass", "sound", ("filter", "low pass filter", "low pass", "cutoff", "filter cutoff", "filter sweep", "lowpass"), "A low-pass filter lets the lows through and takes the highs away. Turn the cutoff up and the sound opens.",
               (Take("Closed to open", (Part("Stadium Saw", block([45, 57, 60, 64], 0, 7.8), {**BARE, "a_uni": 5, "f_type": "Low 24", "f_cut": 200}, moves=(("f_cut", ((0, 160), (6, 9000), (8, 12000))),)),), 110),),
               "Brightness is overtones. A filter doesn't change the note, only how many of them get through.", "filter", (("Muffle the chords", "make the chords muffled"),)),
        Lesson("high-pass", "sound", ("high pass filter", "high pass", "low cut", "highpass"), "A high-pass filter does the opposite: the lows go, and it gets thin and far away.",
               (Take("Full to thin", (Part("Stadium Saw", block([45, 57, 60, 64], 0, 7.8), {**BARE, "a_uni": 5, "f_type": "High 24", "f_cut": 30}, moves=(("f_cut", ((0, 30), (2, 40), (7, 2500), (8, 2500))),)),), 110),),
               "Taking the lows out before a drop makes their return feel huge.", "highpass", (("Cut the lows on the chords", "cut the lows on the chords"),)),
        Lesson("resonance", "sound", ("resonance", "filter resonance", "resonant filter", "acid filter"), "Resonance boosts the edge of the filter until it whistles. Move the cutoff and you hear acid.",
               _pair((_wave(run([33, 33, 45, 33, 36, 33, 43, 45], .25, 0, .8) + run([33, 33, 45, 33, 36, 33, 43, 45], .25, 2, .8), f_type="Low 24", f_cut=500, f_env=.35, g_d=.15),), (_wave(run([33, 33, 45, 33, 36, 33, 43, 45], .25, 0, .8) + run([33, 33, 45, 33, 36, 33, 43, 45], .25, 2, .8), f_type="Low 24", f_cut=500, f_env=.35, g_d=.15, f_res=.78),), "None", "A lot of it", 126),
               "The filter feeds a little of itself back, right at the cutoff.", "resonance"),
        Lesson("attack", "sound", ("attack", "slow attack", "attack time", "attack envelope", "fast attack"), "Attack is how long a sound takes to arrive.",
               _pair((_wave(block([57, 60, 64], 0, 3.5), f_type="Low 12", f_cut=4000),), (_wave(block([57, 60, 64], 0, 3.5), f_type="Low 12", f_cut=4000, e_a=1.2),), "At once", "Slowly", 100), "We recognise instruments mostly by their first instant. Take it away and a pluck becomes a pad.", "adsr"),
        Lesson("release", "sound", ("release", "release time", "long release"), "Release is how long a sound rings after you let go.",
               _pair((_wave(run([57, 60, 64, 69], 1, 0, .3), e_r=.02),), (_wave(run([57, 60, 64, 69], 1, 0, .3), e_r=1.4),), "Short", "Long", 100), "A long release glues notes together. On a busy part it turns to soup.", "adsr"),
        Lesson("decay-sustain", "sound", ("decay", "sustain", "decay sustain", "pluck envelope"), "Decay is how fast a sound falls, sustain is where it stops falling. No sustain gives a pluck, full sustain an organ.",
               _pair((_wave(LINE, e_d=.22, e_s=0),), (_wave(LINE, e_s=1),), "No sustain", "Full sustain", 100), "It is the difference between hitting a string and leaning on a key.", "adsr"),
        Lesson("adsr", "sound", ("adsr", "envelope", "volume envelope", "amp envelope", "attack decay sustain release"), "An envelope shapes a note in time: attack, decay, sustain and release. The same saw, three ways.",
               (Take("Pluck", (_wave(LINE, e_d=.2, e_s=0),), 100, "As a pluck."), Take("Organ", (_wave(LINE),), 100, "As an organ."), Take("Pad", (_wave(block([57, 60, 64], 0, 3.5), e_a=.9, e_r=1.2, a_uni=5),), 100, "As a pad.")), "The wave says what a sound is made of. The envelope says what it does.", "adsr"),
        Lesson("filter-envelope", "sound", ("filter envelope", "filter env", "envelope filter"), "A filter envelope opens the filter at the start of each note and lets it close. That is the wow in a pluck.",
               _pair((_wave(LINE, f_type="Low 24", f_cut=500, e_d=.5, e_s=.5),), (_wave(LINE, f_type="Low 24", f_cut=500, f_env=.6, g_d=.22, e_d=.5, e_s=.5),), "Filter standing still", "Filter moving", 100), "Real strings lose their highs first. This copies that.", "filter"),
        Lesson("vibrato", "sound", ("vibrato", "pitch lfo"), "Vibrato wobbles the pitch, about five or six times a second.",
               _pair((_wave(hum, "Triangle"),), (_wave(hum, "Triangle", vib=.7, vib_rate=5.6),), "Without", "With", 90), "Singers and violinists do it to keep a long note alive. Bring it in late for the most feeling.", "lfo"),
        Lesson("tremolo", "sound", ("tremolo", "volume lfo", "tremolo vibrato"), "Tremolo moves the volume, not the pitch. An old electric piano does it.",
               _pair((Part(RHODES, block([57, 60, 64, 67], 0, 3.6)),), (Part(RHODES, block([57, 60, 64, 67], 0, 3.6), {"l_amp": .75, "l_rate": 5.5}),), "Without", "With", 90), "People mix the two words up, guitar makers included. Pitch is vibrato, volume is tremolo.", "lfo"),
        Lesson("lfo", "sound", ("lfo", "low frequency oscillator", "modulation lfo"), "An LFO is a slow wave you don't hear, only what it moves. Here it opens and closes a filter.",
               _pair((_wave(((0.0, 7.6, 33, .9),), f_type="Low 24", f_cut=500, b_level=.5, b_wave="Square"),), (_wave(((0.0, 7.6, 33, .9),), f_type="Low 24", f_cut=420, b_level=.5, b_wave="Square", l_cut=.7, l_sync="1/4", f_res=.3),), "Still", "Moving in quarter notes", 140), "Point it at pitch and it is vibrato, at volume and it is tremolo, at a filter and it wobbles.", "lfo"),
        Lesson("glide", "sound", ("glide", "portamento", "slide", "sliding note", "pitch slide"), "Glide slides from one note to the next instead of jumping.",
               _pair((_wave(line([(0, 1.05, 45), (1, 1.05, 52), (2, 1.05, 57), (3, 1.5, 48)]), mode="Legato"),), (_wave(line([(0, 1.05, 45), (1, 1.05, 52), (2, 1.05, 57), (3, 1.5, 48)]), mode="Legato", glide=.16),), "Jumping", "Sliding", 92), "The notes have to overlap a little: that is how the synth knows it should slide.", "glide"),
        Lesson("fm", "sound", ("fm", "fm synthesis", "frequency modulation", "fm sound"), "FM: one wave shakes the pitch of another so fast that you hear a new colour instead of a wobble.",
               _pair((_wave(LINE, "Sine", e_d=.8, e_s=.2),), (_wave(LINE, "Sine", b_wave="Sine", b_semi=24, fm=.6, g_d=.5, e_d=.8, e_s=.2),), "A plain sine", "The same, shaken by another", 100), "The faster wave makes new overtones on both sides of the first. Bells, glass and eighties pianos come from here.", "fm"),
        Lesson("noise", "sound", ("noise", "white noise", "noise layer"), "Noise is every frequency at once. A little of it gives breath and dirt, a lot of it is a riser.",
               _pair((_wave(pads, "Warm", f_type="Low 12", f_cut=2500),), (_wave(pads, "Warm", f_type="Low 12", f_cut=2500, noise=.3, noise_tone=.8),), "Clean", "With air", 100), "Snares, hats, wind and the letter S are mostly noise.", "noise"),
        Lesson("layering", "sound", ("layering", "layer sound", "layered sound", "layer", "layers"), "Layering: two sounds play the same notes, each doing what the other can't.",
               (Take("Piano", (Part(PIANO, block([57, 64, 69, 72], 0, 3.5)),), 90, "A piano."), Take("Strings", (Part(STRINGS, block([57, 64, 69, 72], 0, 3.5)),), 90, "Strings."), Take("Both", (Part(PIANO, block([57, 64, 69, 72], 0, 3.5)), Part(STRINGS, block([57, 64, 69, 72], 0, 3.5), gain=-3)), 90, "Together.")),
               "One brings the attack, the other the length. If both do the same job, it only gets blurry.", "layering", (("Layer the lead", "layer the lead"),)),
        Lesson("octave-layer", "sound", ("octave layer", "octave doubling", "double octave"), "Double a melody an octave up and it cuts through without a new note.",
               _pair((Part("Lonely Square", LINE),), (Part("Lonely Square", LINE), Part("Lonely Square", tuple((a, b, k + 12, v) for a, b, k, v in LINE), gain=-5)), "Alone", "With the octave", 100), "The octave shares all its overtones with the note below, so it melts in.", "doubling"),
    ]  # fmt: skip
    kinds: list[tuple[str, tuple[str, ...], str, tuple[Note, ...], str, str, str]] = [
        # (id, names, sound, notes, what to say, fact, kind of notes)
        ("sub", ("sub bass", "sub"), SUB, LOW, "A sub is nearly a pure sine down where you feel it. Small speakers won't play it at all", "low-end", "bass"),
        ("808", ("808", "808 bass"), "Long 808", ((0.0, 2.4, 33, .9), (2.5, .4, 33, .85), (3.0, 2.2, 36, .9), (6.0, 1.9, 31, .9)), "An 808 is a kick drum that kept ringing until it became a bass", "808-make", "bass"),
        ("reese", ("reese", "reese bass"), "Reese", ((0.0, 3.9, 33, .9), (4.0, 3.9, 29, .9)), "A Reese is two or three saws slightly out of tune, low down, with the top filtered off. It growls slowly", "reese", "bass"),
        ("wobble", ("wobble bass", "wobble", "dubstep bass"), "Wobble", ((0.0, 3.9, 33, .9), (4.0, 1.9, 36, .9), (6.0, 1.9, 31, .9)), "A wobble bass has its filter opened and closed in time with the song", "wobble", "bass"),
        ("acid", ("acid bass", "acid", "acid line"), "Acid Line", run([33, 33, 45, 33, 36, 48, 33, 43], .25, 0, 1.02) + run([33, 45, 33, 33, 48, 36, 43, 45], .25, 2, 1.02), "Acid is one saw through a filter that squeals, with slides between the notes", "acid", "bass"),
        ("slap", ("slap bass",), "Slap Bass", ((0.0, .3, 33, .95), (.75, .2, 45, .9), (1.5, .3, 33, .85), (2.0, .2, 45, .95), (2.75, .3, 36, .9), (3.5, .2, 43, .9)), "Slap bass: a string hit with the thumb and pulled with a finger. Funk's drummer with notes", "bassline", "bass"),
        ("upright", ("upright bass", "double bass", "walking bass"), "Upright", run([33, 36, 40, 42, 43, 40, 38, 35], 1, 0, .92), "An upright bass, walking: one note on every beat, always on its way to the next chord", "bassline", "bass"),
        ("log", ("log drum", "log bass", "amapiano bass"), "Timber: Classic Log", ((0.0, .7, 33, .9), (.75, .5, 33, .8), (1.75, .7, 40, .9), (2.5, .5, 38, .85), (3.25, .7, 33, .9)), "The log drum: half bass, half drum. It carries the tune in amapiano", "log-drum", "bass"),
        ("growl", ("growl bass", "growl", "talking bass"), "Growl", ((0.0, 1.9, 33, .9), (2.0, 1.9, 36, .9)), "A growl bass seems to say vowels: its filter moves the way a mouth does", "wobble", "bass"),
        ("offbeat-bass", ("offbeat bass", "off beat bass", "house bass"), BASS, tuple((b + .5, .4, k, .9) for b, k in enumerate([33, 33, 33, 33, 29, 29, 31, 31])), "An offbeat bass answers every kick. The two never meet, so both stay clear", "bassline", "bass"),
        ("pad", ("pad", "pad sound"), "Warm Analog", block([45, 57, 60, 64], 0, 7), "A pad is a slow, soft chord behind everything else. You miss it when it stops", "pad", "chords"),
        ("pluck", ("pluck", "pluck sound"), "Crystal Pluck", run([69, 72, 76, 72, 81, 76, 72, 69], .5), "A pluck starts bright and is gone quickly. Good for patterns that should leave room", "pluck", "lead"),
        ("stab", ("stab", "stab sound", "house stab"), "Rave Stab", tuple((a, .3, 57, .9) for a in (0, .75, 1.5, 2.5, 3.25)), "A stab is one whole chord, short and hard. Early samplers made it by playing a chord from a single key", "rhythm-chords", "chords"),
        ("lead", ("lead", "lead sound", "synth lead"), "Stadium Saw", (*run([69, 72, 76, 79, 76, 72], 0.5), (3.0, 2.5, 74, 0.85)), "A lead is the voice in front. It needs the middle of the range and few rivals", "write-melody", "lead"),
        ("arp", ("arp", "arpeggiator", "arp sound"), "Starlight Arp", block([57, 60, 64], 0, 7.5), "An arpeggiator holds your chord and plays its notes one by one, in time", "", "chords"),
        ("bell", ("bell", "bell sound", "trap bell"), "Trap Bell", (*run([81, 84, 88, 84, 76, 81], 0.5), (3.0, 2.0, 80, 0.8)), "A bell's overtones don't line up, which is why it glitters. Trap melodies love it", "bell-make", "lead"),
        ("rhodes", ("rhodes", "electric piano", "electric keys"), RHODES, block([53, 57, 60, 64], 0, 3.5) + block([52, 55, 59, 62], 4, 3.5), "An electric piano: hammers on metal tines. Soft it glows, hard it barks", "epiano", "chords"),
        ("felt", ("felt piano", "soft piano"), "Midnight Felt", run([57, 64, 69, 72, 71, 67], .5) + block([52, 64], 3, 3), "A felt piano has a strip of cloth between hammer and string. You hear the room and the fingers", "piano-history", "chords"),
        ("organ", ("organ", "hammond", "organ sound"), "Sunday Organ", block([57, 60, 64], 0, 3.8) + block([53, 57, 60], 4, 3.8), "An organ holds as long as you do. Touch doesn't matter, the drawbars do", "hammond", "chords"),
        ("brass", ("brass", "synth brass", "brass sound"), "Synth Brass", tuple(n for a, d in ((0, .4), (.75, .4), (1.5, 1.5)) for n in block([57, 60, 64, 69], a, d, .9)), "Brass opens as it gets louder: the filter follows the breath", "orchestra", "chords"),
        ("strings", ("strings", "string sound"), STRINGS, block([45, 57, 60, 64], 0, 3.9) + block([41, 57, 60, 65], 4, 3.9), "Strings are many players who never quite agree. That is where the width comes from", "orchestra", "chords"),
        ("choir", ("choir", "choir sound", "voices"), "AlleyWoop: Sunday at the Arena", block([57, 60, 64, 69], 0, 5.5), "A choir turns a chord into people. Little else sounds as large", "vocal-stack", "chords"),
        ("kalimba", ("kalimba", "thumb piano"), "Thumb Piano", run([72, 76, 79, 84, 79, 76, 74, 72], .5), "A kalimba: metal tines on a wooden box, played with the thumbs", "", "lead"),
        ("riser", ("riser", "uplifter", "noise sweep"), "Riser", ((0.0, 7.5, 57, .9),), "A riser climbs in pitch and brightness, so you wait for what it points at", "transitions", "lead"),
        ("impact", ("impact", "boom", "downlifter"), "Impact", ((0.0, 1.0, 36, .95),), "An impact marks the first beat of something new. One is plenty", "transitions", "lead"),
    ]  # fmt: skip
    for k, names, sound, notes, say, fact, _ in kinds:
        usable = k not in ("riser", "impact")
        out.append(Lesson(f"sound-{k}", "sound", names, f"{say}.", (Take(names[0].capitalize(), (Part(sound, notes),), 112 if k not in ("upright",) else 140),),
                          "" if not usable else "What makes it that sound is mostly how it starts and how its brightness moves, more than the wave itself.", fact, key="A minor" if usable else "", use=0 if usable else -1))  # fmt: skip
    return out


# ── effects, on any sound ────────────────────────────────────────────────

SOURCES: dict[str, tuple[tuple[str, ...], tuple[Part, ...], str]] = {
    # part as Create names it: (names, a phrase of its own, "the ...")
    "snare": (("snare", "snares"), (drums({"snare": "....X.......X..."}, 1),), "the snare"),
    "clap": (("clap", "claps"), (drums({"clap": "....X.......X..."}, 1),), "the clap"),
    "kick": (("kick", "kicks"), (drums({"kick": "X...X...X...X..."}, 1),), "the kick"),
    "hats": (("hats", "hat"), (drums({"hat": "XoxoXoxoXoxoXoxo"}, 1),), "the hats"),
    "drums": (("drums", "drum", "beat", "break", "kit", "percussion"), (drums({"kick": "X......X..x.....", "snare": "....X..o....X...", "hat": "x.x.x.x.x.x.x.xo"}, 2, "boombap", .15),), "the drums"),
    "bass": (("bass", "basses", "bassline"), (Part(BASS, LOW + tuple((a + 4, b, k, v) for a, b, k, v in LOW)),), "the bass"),
    "808": (("808", "808s"), (Part("Soft 808", ((0.0, 2.4, 33, .9), (3.0, .9, 36, .9), (4.0, 3.0, 31, .9))),), "the 808"),
    "keys": (("piano", "keys"), (Part(PIANO, block([57, 60, 64, 69], 0, .9) + block([53, 57, 60, 65], 2, .9) + ((4.0, .9, 72, .8),)),), "the piano"),
    "chords": (("chords", "chord", "rhodes"), (Part(RHODES, block([57, 60, 64, 67], 0, 1.4) + block([53, 57, 60, 64], 2, 1.4) + block([55, 59, 62, 65], 4, 1.8)),), "the chords"),
    "pad": (("pad", "pads"), (Part("Warm Analog", block([45, 57, 60, 64], 0, 7.5)),), "the pad"),
    "lead": (("lead", "melody", "synth"), (Part("Stadium Saw", LINE, {**BARE, "a_uni": 3}),), "the lead"),
    "guitar": (("guitar", "guitars"), (Part("Nylon Guitar", run([45, 52, 57, 60, 64, 60, 57, 52], .5) + block([45, 57, 60, 64], 4, 2)),), "the guitar"),
    "vocal": (("vocal", "vocals", "voice", "voices", "singer", "singing"), (Part("Vocal Chop", line([(0, .45, 69), (.5, .45, 72), (1, .9, 76), (2.5, .45, 74), (3, .9, 72)]), {"rev": 0}),), "the voice"),
    "strings": (("strings", "string"), (Part(STRINGS, block([57, 60, 64], 0, 3.9), {"rev": 0}),), "the strings"),
}  # fmt: skip
EFFECTS: list[tuple[str, tuple[str, ...], tuple[Fx, ...], str, str, str, str, str]] = [
    # (id, names, plugins, first on, what it does to {it}, why, fact, order with {part})
    ("reverb", ("reverb", "room", "hall"), (Fx("Halo", "Vocal Hall", {"mix": .45}),), "snare", "Reverb puts {it} in a room: the hit stays where it is, and a tail follows it", "It is thousands of tiny echoes from walls, too close together to count. More of it sounds further away.", "reverb", "add reverb to the {part}"),
    ("delay", ("delay", "echo"), (Fx("Boomerang", "Quarter Ping", {"mix": .45}),), "vocal", "Delay repeats {it}, each time softer, in time with the song", "Unlike reverb you can count the repeats, so it adds rhythm and leaves the space between them clear.", "delay", "add delay to the {part}"),
    ("dotted-delay", ("dotted delay", "dotted eighth delay", "dotted eighth"), (Fx("Boomerang", "Dotted Eighth", {"mix": .45}),), "lead", "A dotted eighth delay answers {it} between the beats, so a simple line plays with itself", "Three sixteenths later never falls on your next eighth, which keeps the echo out of the way.", "delay-time", "add delay to the {part}"),
    ("slapback", ("slapback", "slapback delay", "slap delay"), (Fx("Boomerang", "Slapback", {"mix": .4}),), "vocal", "Slapback is one quick echo right behind {it}. Rock and roll singers lived in it", "It is short enough to thicken the sound instead of repeating it.", "delay-time", "add delay to the {part}"),
    ("chorus", ("chorus effect", "chorus", "ensemble effect"), (Fx("Drift", "Wide Chorus"),), "chords", "Chorus adds copies of {it} that drift in pitch, so it gets wider and softer", "Nobody in a choir sings quite the same. This fakes the others.", "modfx", "add chorus to the {part}"),
    ("phaser", ("phaser", "phasing"), (Fx("Drift", "Slow Phase"),), "chords", "A phaser sweeps soft holes through {it}, like something turning slowly", "It mixes the sound with a shifted copy, and where the two cancel, a notch wanders.", "modfx", "add a phaser to the {part}"),
    ("tape", ("tape", "tape effect", "lo fi effect", "cassette", "wow flutter"), (Fx("Drift", "Cassette"),), "keys", "Tape makes {it} wander a little in pitch and rounds off the top", "A motor never runs quite evenly, and tape can't hold the highest highs.", "saturation", "make the {part} sound like tape"),
    ("saturation", ("saturation", "warmth", "tube warmth", "tape saturation"), (Fx("Pulp", "Tube Warmth", {"drive": .55}),), "bass", "Saturation rounds off the peaks of {it} and adds overtones: fuller and closer, hardly dirty", "New overtones make a low sound audible on small speakers too.", "saturation", "make the {part} warmer"),
    ("distortion", ("distortion", "overdrive", "fuzz", "distorted"), (Fx("Pulp", "Torn Speaker"),), "808", "Distortion pushes {it} until it breaks. It gets loud, rough and full of overtones", "The tops of the wave are cut off. Every new corner is a new overtone.", "distortion", "distort the {part}"),
    ("bitcrush", ("bit crush", "bitcrusher", "bitcrush", "crusher"), (Fx("Pulp", "Eight Bit"),), "drums", "A bit crusher makes {it} sound like an old game: fewer steps, more grit", "Fewer bits means the wave is drawn in stairs, and the stairs are what you hear.", "sample-rate", "bit crush the {part}"),
    ("compression", ("compression", "compressor", "compress"), (Fx("Grip", "Firm", {"at": -34, "ratio": 8, "attack": .0002, "release": .09, "knee": 6}),), "drums", "Compression turns the loud moments of {it} down, so the quiet ones come up. It gets thicker and steadier", "These two are equally loud on purpose. Listen to the soft hits and the tails, not to the volume.", "compression", "compress the {part}"),
    ("punch", ("compressor attack", "slow attack compressor", "drum punch", "punchy drums", "punch"), (Fx("Grip", "Punch"),), "drums", "A compressor with a slow attack lets the hit of {it} through and holds down what follows. That is punch", "The first 10 to 30 milliseconds escape, so they stand out against the rest.", "attack-release", "make the {part} punchier"),
    ("parallel", ("parallel compression", "new york compression"), (Fx("Grip", "Parallel Smash"),), "drums", "Parallel compression mixes a crushed copy under {it}: the hits stay, the body fills up", "You get the density of heavy compression without losing the attack.", "parallel", "compress the {part}"),
    ("eq-cut", ("low cut eq", "remove lows", "thin eq"), (Fx("Paring", "", {"locut": 320}),), "chords", "Cutting the lows makes {it} thinner alone, and clearer with a bass under it", "Two sounds in the same octave hide each other. Whoever needs it less should leave.", "highpass", "cut the lows on the {part}"),
    ("eq", ("eq", "equalizer", "eq boost", "presence", "brightness"), (Fx("Paring", "", {"bite": 7, "bite_f": 3500, "air": 5}),), "vocal", "An EQ turns parts of a sound up or down. Here the presence and the air of {it} go up, and it steps forward", "The ear is most sensitive between about 2 and 5 kHz, so a little there goes a long way.", "eq", "make the {part} brighter"),
    ("telephone", ("telephone", "telephone effect", "radio effect", "phone effect"), (Fx("Paring", "Telephone"),), "vocal", "The telephone trick: only the middle of {it} is left. Good for an intro, because the full sound comes back so big", "Old phone lines carried only about 300 to 3,400 Hz.", "eq", "make the {part} sound like a telephone"),
    ("muffled", ("muffled", "underwater", "next door", "through a wall"), (Fx("Paring", "", {"hicut": 1000}),), "drums", "Take the highs off and {it} moves next door", "Walls stop highs far better than lows. That is why you only hear the neighbour's bass.", "filter", "make the {part} muffled"),
    ("gate", ("trance gate", "gate effect", "gating", "chopped", "stutter gate"), (Fx("Timepeel", "Trance Gate"),), "pad", "A trance gate opens and closes {it} in sixteenths, so a held chord becomes a rhythm", "The volume does the drumming.", "gate", "chop up the {part}"),
    ("half-speed", ("half speed", "slowed", "half time effect"), (Fx("Timepeel", "Half Time"),), "drums", "Half speed: {it} drops an octave and drags its feet", "Played at half the speed, every frequency halves too.", "half-time", ""),
    ("reverse", ("reverse", "reversed", "backwards"), (Fx("Timepeel", "Reverse Bar"),), "keys", "Reversed, {it} swells up and stops where it used to begin", "A struck sound starts loud and fades. Turned round, it points at the next beat.", "transitions", "reverse the {part}"),
]  # fmt: skip
_SAID = {  # the usual questions, with an answer of their own
    ("reverb", "snare"): "Reverb puts the snare in a room. The crack stays, and a tail fills the gap to the next beat",
    ("reverb", "kick"): "Reverb blurs a kick: the lows ring on into the next one. That is why most kicks stay dry",
    ("reverb", "bass"): "Reverb on a bass mostly makes mud, as you will hear. Keep the lows dry",
    ("compression", "vocal"): "Compression evens out a voice: the whispered words come up to the loud ones",
    ("saturation", "808"): "Saturation gives an 808 overtones, so a phone can play it too",
    ("distortion", "kick"): "Distortion turns a kick into hard techno or gabber: longer, rounder, angrier",
}  # fmt: skip


def effect(fid: str, part: str) -> Lesson:
    """An effect on one of the sounds: dry, then through it."""
    one = next((e for e in EFFECTS if e[0] == fid), None)
    if one is None or part not in SOURCES:
        raise ValueError("There's no such example")
    _, names, fx, _, says, why, fact, order = one
    _, dry, it = SOURCES[part]
    if fid == "reverb" and part in ("snare", "clap", "drums"):
        fx = (Fx("Halo", "Snare Plate", {"mix": 0.45}),)
    wet = tuple(replace(p, fx=(*p.fx, *fx)) for p in dry)
    tempo = 92 if part in ("drums", "lead", "vocal", "keys") else 100
    say = _SAID.get((fid, part)) or says.format(it=it)
    label = names[0].capitalize()
    return Lesson(f"{fid}@{part}", "effect", (names[0], *names[1:]), f"{say}.", _pair(dry, wet, "Without", f"With {names[0]}", tempo, ("First without.", "Now with it.")), why, fact,
                  ((f"{label} on {it}", order.format(part=part)),) if order else ())  # fmt: skip


def _mixing() -> list[Lesson]:
    kick = drums({"kick": "X...X...X...X..."}, 2)
    pad = Part("Supersaw Wall", block([45, 57, 60, 64], 0, 7.8), {"rev": 0.1}, gain=2)
    snare = SOURCES["snare"][1]
    vox = SOURCES["vocal"][1]
    beat = groove_part("house", "Four on the floor")
    bass = Part(BASS, tuple((b + 0.5, 0.4, 33, 0.9) for b in range(8)), gain=1)
    keys = chords(["Am", "F"], RHODES, 4, False)[0]
    wide = SOURCES["chords"][1]
    return [
        Lesson("sidechain", "mixing", ("sidechain", "side chain", "sidechain compression", "ducking", "pumping", "sidechain pad", "sidechain bass"), "Sidechaining turns one sound down each time another one hits. Here the chords step back for every kick, and the room starts to breathe.",
               _pair((kick, pad), (kick, replace(pad, fx=(Fx("Breather", "Classic Pump"),))), "Without it", "With it", 124), "Two sounds can't own the same moment. Give the kick the first instant and both seem louder.", "sidechain", (("Pump the bass", "sidechain the bass to the kick"),)),
        Lesson("reverb-size", "mixing", ("reverb size", "short long reverb", "room hall", "small room big hall", "plate room hall", "reverb types"), "The size of the room. The same voice in a small room, then in a cathedral.",
               (Take("Dry", vox, 92, "Dry."), Take("Small room", tuple(replace(p, fx=(Fx("Halo", "Warm Room", {"mix": .4}),)) for p in vox), 92, "A small room."), Take("Cathedral", tuple(replace(p, fx=(Fx("Halo", "Cathedral", {"mix": .5}),)) for p in vox), 92, "A cathedral.")),
               "Short rooms make a sound real, long ones make it a memory. Fast songs want short ones.", "verb-length"),
        Lesson("predelay", "mixing", ("predelay", "pre delay", "reverb predelay"), "Pre-delay is a short gap before the reverb starts. The voice stays in front, and still has its hall.",
               _pair(tuple(replace(p, fx=(Fx("Halo", "Vocal Hall", {"mix": .5, "pre": 0}),)) for p in vox), tuple(replace(p, fx=(Fx("Halo", "Vocal Hall", {"mix": .5, "pre": .09}),)) for p in vox), "Without a gap", "With a gap", 92), "In a big hall the first reflection takes a moment to come back. The ear reads that gap as size.", "predelay"),
        Lesson("reverb-delay", "mixing", ("reverb delay", "delay reverb", "reverb vs delay", "echo reverb"), "Reverb is a room, delay is a copy. One surrounds the voice, the other answers it.",
               (Take("Reverb", tuple(replace(p, fx=(Fx("Halo", "Vocal Hall", {"mix": .45}),)) for p in vox), 92, "Reverb."), Take("Delay", tuple(replace(p, fx=(Fx("Boomerang", "Quarter Ping", {"mix": .45}),)) for p in vox), 92, "Delay.")), "Reverb fills every gap. Delay leaves them open, which often keeps a mix cleaner.", "delay"),
        Lesson("panning", "mixing", ("pan", "panning", "left right", "stereo placement"), "Panning puts sounds left and right. The kick, the bass and the voice stay in the middle, the rest makes room for them.",
               _pair((beat, bass, keys, Part("Crystal Pluck", run([69, 72, 76, 72] * 4, .5), gain=-3)), (beat, bass, replace(keys, pan=-.55), Part("Crystal Pluck", run([69, 72, 76, 72] * 4, .5), gain=-3, pan=.6)), "All in the middle", "Spread out", 124), "Two sounds in the same range hide each other less when they come from different sides. Headphones make this very clear.", "panning", (("Pan the hats", "pan the hats to the right"),)),
        Lesson("width", "mixing", ("stereo width", "width", "wide", "mono stereo", "mono", "stereo", "wide narrow"), "Mono comes from one point, stereo surrounds you.",
               _pair(tuple(replace(p, fx=(Fx("Drift", "Wide Chorus"), Fx("Juicer", "", {"juice": 0, "clip": 0, "width": 0}))) for p in wide), tuple(replace(p, fx=(Fx("Drift", "Wide Chorus"), Fx("Juicer", "", {"juice": 0, "clip": 0, "width": .85}))) for p in wide), "Mono", "Wide", 92), "Width is a difference between left and right. If everything is wide, nothing is: keep the lows in the middle.", "width", (("Wider chords", "make the chords wider"),)),
        Lesson("masking", "mixing", ("masking", "frequency masking", "sounds hide each other", "clash"), "Masking: two sounds in the same place, and one disappears. Move one of them and both are there.",
               _pair((beat, Part("Warm Analog", block([45, 48, 52], 0, 7.8), gain=3), replace(bass, gain=-3)), (beat, Part("Warm Analog", block([57, 60, 64], 0, 7.8), gain=1), replace(bass, gain=0)), "On top of each other", "Each in its own octave", 124), "The ear can't pick out a quiet sound right beside a loud one. Changing the octave costs nothing and beats any EQ.", "masking"),
        Lesson("limiter", "mixing", ("limiter", "mastering", "loud master", "master limiter", "loudness"), "A limiter holds the peaks down, so all of it can come up. This is how a master gets loud.",
               _pair((beat, bass, keys), (beat, bass, keys), "Before", "Pushed into a limiter", 124), "Peaks are short, so the ear hardly misses them. Push further and the drums go flat: loud is easy, loud and lively is the art.", "limiter", together=True),
        Lesson("gated-reverb", "mixing", ("gated reverb", "gated snare", "eighties snare", "80s snare"), "The big eighties snare: a huge reverb that is cut off before it can fade.",
               _pair(snare, tuple(replace(p, fx=(Fx("Halo", "Bright Plate", {"mix": .6, "size": .9, "pre": 0}),), shut=.75) for p in snare), "Dry", "With the room, cut off", 104), "It was found by accident around 1980, when a talkback microphone was left open on Phil Collins' drums. A gate slams the door on the tail.", "gated"),
        Lesson("buildup-mix", "mixing", ("full mix", "whole mix", "how parts work together", "mix parts"), "How a beat is stacked: drums, then the bass, then chords, then something on top. Each one takes a place nobody else has.",
               (Take("One after another", (drums({"kick": "X...X...X...X...", "clap": "....X.......X...", "open": "..x...x...x...x."}, 8), Part(BASS, tuple((b + .5, .4, 33 if b % 8 < 4 else 29, .9) for b in range(8, 32))), Part(RHODES, tuple(n for b, c in ((16, [57, 60, 64]), (20, [57, 60, 65]), (24, [57, 60, 64]), (28, [57, 60, 65])) for n in block(c, b, 3.8))), Part("Crystal Pluck", tuple(n for b in range(24, 32, 2) for n in run([76, 72, 69, 72], .5, b)))), 126),), "Low, middle, high; in front and behind; now and then. A part needs only one of those to itself.", "density", together=True),
    ]  # fmt: skip


def _arranging() -> list[Lesson]:
    four = {"kick": "X...X...X...X...", "clap": "....X.......X...", "open": "..x...x...x...x."}
    drop = (
        drums(four, 2),
        Part(BASS, tuple((b + 0.5, 0.4, 33 if b < 4 else 29, 0.9) for b in range(8))),
        Part("Supersaw Wall", block([57, 60, 64], 0, 3.8) + block([53, 57, 60], 4, 3.8), gain=-3),
    )

    def later(parts: tuple[Part, ...], beats: float) -> tuple[Part, ...]:
        return tuple(
            replace(p, notes=tuple((a + beats, b, k, v) for a, b, k, v in p.notes)) for p in parts
        )

    roll = Part(
        "House Kit",
        tuple(
            (
                i / 2 if i < 8 else 4 + (i - 8) / 4 if i < 16 else 6 + (i - 16) / 8,
                0.1,
                62,
                0.45 + 0.5 * min(1, i / 28),
            )
            for i in range(32)
        ),
        gain=-3,
    )
    riser = Part("Riser", ((0.0, 7.8, 57, 0.9),), gain=-4)
    calm = chords(["Am", "F"], "Warm Analog", 4, False)[0]
    return [
        Lesson("build-up", "arrangement", ("build up", "buildup", "build", "riser build", "how to build tension", "snare build", "drop"), "A build up: the snare gets faster, the noise climbs, the bass is gone. Then the drop gives it all back.",
               _pair((calm, *later(drop, 8)), (calm, roll, riser, *later(drop, 8)), "Straight into the drop", "With a build up", 128), "The drop itself is the same both times. What changed is how much you were waiting for it.", "build", (("Now a build up", "now a build up"),)),
        Lesson("silence-drop", "arrangement", ("silence before drop", "silence before the drop", "gap before drop", "pause before drop"), "One beat of silence before the drop. It costs nothing and it is the loudest thing in the song.",
               _pair((calm, roll, *later(drop, 8)), (replace(calm, notes=tuple((a, min(b, 7 - a), k, v) for a, b, k, v in calm.notes)), replace(roll, notes=tuple(n for n in roll.notes if n[0] < 7)), *later(drop, 8)), "Without a gap", "With one beat of nothing", 128), "Ears adjust to how loud things are. A moment of nothing resets them.", "extra-bar"),
        Lesson("breakdown", "arrangement", ("breakdown", "break down", "take drums out", "remove drums"), "A breakdown takes the drums away, so you notice them when they come back.",
               (Take("Full, bare, full", (*drop, *later((drop[2],), 8), *later(drop, 16)), 126),), "Contrast does the work. A part that never stops is soon not heard at all.", "breakdown", (("Now the breakdown", "now the breakdown"),)),
        Lesson("filter-intro", "arrangement", ("filter intro", "filtered intro", "opening filter"), "Start your loop muffled and open the filter over a few bars. One idea becomes a whole intro.",
               (Take("Closed to open", (Part("Supersaw Wall", block([57, 60, 64], 0, 3.8) + block([53, 57, 60], 4, 3.8) + block([57, 60, 64], 8, 3.8) + block([55, 59, 62], 12, 3.8), {"f_cut": 200}, moves=(("f_cut", ((0, 180), (13, 9000), (16, 14000))),)), Part("House Kit", tuple((float(b), .2, 60, .9) for b in range(8, 16)), {"kit": "House"})), 126),), "Nothing new is played, yet it keeps growing.", "intro"),
        Lesson("variation", "arrangement", ("variation", "change last bar", "loop variation", "boring loop", "loop stuck"), "Four bars, and only the last one changes. That is often enough to stop a loop from getting stale.",
               _pair((drums({**four, "hat": "xoxoxoxoxoxoxoxo"}, 4), Part(BASS, tuple((b + .5, .4, 33, .9) for b in range(16)))), (drums({"kick": "X...X...X...X..." * 3 + "X...X...X.......", "clap": "....X.......X..." * 3 + "....X.......X.xx", "open": "..x...x...x...x." * 3 + "..x...x.........", "hat": "xoxoxoxoxoxoxoxo"}, 4), Part(BASS, (*((b + .5, .4, 33, .9) for b in range(12)), (12.5, .4, 36, .9), (13.5, .4, 38, .9), (14.5, .4, 40, .9), (15.25, .3, 43, .9)))), "The same four times", "The last one is different", 126), "We count in fours without knowing it, and expect something at the end.", "loop-stuck", (("Add a fill", "add a drum fill"),)),
        Lesson("chorus-lift", "arrangement", ("chorus lift", "bigger chorus", "chorus bigger", "make chorus bigger"), "What makes a chorus lift: a higher melody, fuller chords, more on every beat. Hear the verse go into it.",
               (Take("Verse, then chorus", (*chords(["Am", "F"], RHODES, 4, gain=-2), Part("Lonely Square", line([(0, .45, 64), (.5, .45, 64), (1, .9, 67), (4, .45, 64), (4.5, .45, 62), (5, .9, 60)]), gain=-1), drums({"kick": "X.......X.......", "rim": "....x.......x..."}, 2),
                 *later((*chords(["C", "G"], "Supersaw Wall", 4, gain=-2), Part("Lonely Square", line([(0, .9, 76), (1, .9, 79), (2, 1.8, 76), (4, .9, 74), (5, .9, 79), (6, 1.8, 74)])), drums({**four, "hat": "xoxoxoxoxoxoxoxo"}, 2)), 8)), 112),), "Range, width and density all jump on the same beat. Hold at least one of them back in the verse.", "chorus", (("Now the chorus", "now the chorus"),), together=True),
    ]  # fmt: skip


# ── all of them ──────────────────────────────────────────────────────────


def _pressed(x: Lesson) -> Lesson:
    """Its last take goes through a limiter as a whole."""
    return replace(
        x,
        takes=(
            x.takes[0],
            replace(x.takes[-1], fx=(Fx("Cold Press", "", {"push": 9, "top": -1}),)),
        ),
    )


@cache
def library() -> dict[str, Lesson]:
    some = [*_intervals(), *_chords(), *_two(), *_scales(), *_progressions(), *_harmony(), *_melody(), *_grooves(), *_rhythm(), *_synth(), *_mixing(), *_arranging(), *(effect(e[0], e[3]) for e in EFFECTS)]  # fmt: skip
    return {x.id: _pressed(x) if x.id == "limiter" else x for x in some}


ROOT = re.compile(r"[A-G][b#]?")
# another one of the same: from another note, on another sound
_AGAIN = [(5, "Velvet Rhodes"), (-3, "Nylon Guitar"), (2, "Concert Harp")]
TURNS = {"interval", "chord", "scale", "progression"}


def get(key: str) -> Lesson:
    """A lesson by its id. "chord-minor~1": the same from another note; "reverb@snare": that effect
    on that sound; "groove-trap~2": another beat of that genre; "a+b": the two, to compare."""
    if "+" in key:
        return _both(*(get(k) for k in key.split("+", 1)))
    if "=" in key:  # from another note: "chord-minor7=F#"
        name, _, root = key.partition("=")
        made = (
            next((x for x in (*_chords(root), *_scales(root)) if x.id == name), None)
            if ROOT.fullmatch(root)
            else None
        )
        if made is None:
            raise ValueError("There's no such example")
        return replace(made, id=key, names=(f"{spelled('1', root)} {made.title}", *made.names))
    name, _, n = key.partition("~")
    if name.startswith("plugin:"):
        return plugin(name[7:], int(n) if n.isdigit() else 0)
    if "@" in name:
        fid, part = name.split("@", 1)
        if not any(e[0] == fid for e in EFFECTS):
            raise ValueError("There's no such example")
        return effect(fid, part)
    found = library().get(name)
    if found is None:
        raise ValueError("There's no such example")
    return again(found, int(n)) if n.isdigit() and int(n) else found


# where an effect of FruityLang's own is heard best
_SHOWN = {
    "halo": "snare",
    "boomerang": "vocal",
    "juicer": "drums",
    "pulp": "808",
    "breather": "pad",
    "drift": "chords",
    "timepeel": "drums",
    "paring": "drums",
    "grip": "drums",
    "coldpress": "drums",
    "voicenox": "vocal",
    "pitch": "vocal",
}


def plugin(pid: str, n: int = 0) -> Lesson:
    """What one of FruityLang's own plugins sounds like: its n-th sound, or something through it."""
    from fruitylang.studio import suite

    p = next((p for p in suite.plugins() if p["id"] == pid), None)
    if p is None or pid == "takeone":  # a recorder has no sound of its own
        raise ValueError("There's no such example")
    some = [s["name"] for s in p["presets"]]
    dull = ("Nothing Yet", "Flat", "Gentle Correction")  # nobody hears what those change here
    some = [s for s in some if s not in dull] or some
    step = max(1, len(some) // 5)
    preset = some[(n * step) % len(some)]
    name = f"{p['name']}: {preset}"
    key = f"plugin:{pid}~{n}" if n else f"plugin:{pid}"
    if p["kind"] == "effect":
        part = _SHOWN.get(pid, "drums")
        dry = SOURCES[part][1]
        wet = tuple(replace(x, fx=(*x.fx, Fx(p["name"], preset))) for x in dry)
        return Lesson(
            key,
            "plugin",
            (p["name"],),
            f"{p['line']}. This is its sound “{preset}”, on {SOURCES[part][2]}.",
            _pair(dry, wet, "Without", f"With {preset}", 100, ("Without it.", "With it.")),
        )
    notes = run([57, 60, 64, 69], 0.5) + block([57, 60, 64], 2, 2.5)
    low = pid in ("subbass", "slidewinder")
    part_ = Part(name, LOW if low else notes)
    if pid == "beatmaker":  # drums, on its pads from C1 on
        part_ = Part(
            name,
            tuple(
                sorted(
                    [
                        *((b * 1.0, 0.2, 36, 0.95) for b in range(4)),
                        *((b + 1.0, 0.2, 38, 0.9) for b in (0, 2)),
                        *((b / 2, 0.1, 42, 0.6) for b in range(8)),
                    ]
                )
            ),
        )
    return Lesson(
        key,
        "plugin",
        (p["name"],),
        f"{p['line']}. This is its sound “{preset}”.",
        (Take(preset, (part_,), 100),),
    )


def again(x: Lesson, n: int) -> Lesson:
    """The n-th other version of a lesson; itself when it has only one."""
    if x.kind in TURNS:
        shift, sound = _AGAIN[(n - 1) % len(_AGAIN)]
        takes = tuple(replace(t, parts=tuple(replace(p, sound=sound if p.sound in (PIANO, RHODES) else p.sound, notes=tuple((a, b, k + shift, v) for a, b, k, v in p.notes)) for p in t.parts)) for t in x.takes)  # fmt: skip
        root, scale = (x.key or "C major").split()
        key = f"{genres.KEYS[(genres.note_class(root) + shift) % 12]} {scale}" if x.key else ""
        note = genres.KEYS[shift % 12].replace("#", " sharp") if x.kind != "progression" else ""
        say = (
            f"The same thing from {note}, on another instrument."
            if note
            else "The same chords in another key, on another instrument."
        )
        return replace(x, id=f"{x.id}~{n}", say=say, takes=takes, key=key)
    if x.kind == "plugin":
        return plugin(x.id.removeprefix("plugin:").partition("~")[0], n)
    if x.kind == "effect":  # on another sound
        fid, part = x.id.split("@")
        rest = [p for p in SOURCES if p != part]
        return effect(fid, rest[(n * 5 - 1) % len(rest)])
    if x.groove:
        from fruitylang.studio.drums import PATTERNS

        genre, title = x.groove.split("/")
        rest = [t for t, rows in PATTERNS[genre] if t != title and "kick" in rows]
        other = rest[(n - 1) % len(rest)]
        return replace(x, id=f"{x.id}~{n}", say=f"Another {x.title}: this one is called {other}.", takes=(Take(other, (groove_part(genre, other),), genres.BY_ID[genre].tempo),), groove=f"{genre}/{other}")  # fmt: skip
    return x


def _first(text: str) -> str:
    return re.split(r"(?<=[.!?]) ", text)[0]


def more(key: str) -> Lesson | None:
    """Another example of the same thing; None when there is only one."""
    if "+" in key or "=" in key:
        return None
    name, _, n = key.partition("~")
    x = get(name)
    new = again(x, (int(n) if n.isdigit() else 0) + 1)
    return new if new.id != key and new is not x else None


def _both(a: Lesson, b: Lesson) -> Lesson:
    def one(x: Lesson, how: str) -> Take:
        name = (
            x.title.removesuffix(" beat")
            if x.kind == "groove" and not x.id.startswith("hats")
            else x.title
        )
        return replace(x.takes[-1], label=name.capitalize(), before=f"{how} {name}.")

    return Lesson(f"{a.id}+{b.id}", "compare", (f"{a.title} and {b.title}",), f"{_first(a.say)} {_first(b.say)}", (one(a, "First,"), one(b, "Now,")), "", "")  # fmt: skip


# ── finding one by its words ─────────────────────────────────────────────

_NUM = {"2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth", "6th": "sixth", "7th": "seventh", "9th": "ninth", "11th": "eleventh", "13th": "thirteenth",
        "8th": "eighth", "sevenths": "seventh", "maj": "major", "min": "minor", "dim": "diminished", "aug": "augmented", "sus": "suspended", "sus2": "suspended two", "sus4": "suspended four", "9": "nine",
        "jazzy": "jazz",
    "bluesy": "blues",
    "maj7": "major seventh", "min7": "minor seventh", "dom7": "dominant seventh", "dom": "dominant", "progressions": "progression", "ii": "two", "v": "five", "iv": "four", "vi": "six", "lofi": "lo fi", "hihat": "hats",
        "2": "two", "4": "four", "7": "seventh", "3": "three", "5": "five", "6": "six", "80s": "eighties", "50s": "fifties", "verb": "reverb", "sidechaining": "sidechain", "sidechained": "sidechain", "compressing": "compression"}  # fmt: skip
_SKIP = frozenset(
    ["a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "my", "your", "our", "this", "that", "these", "those", "it", "its", "is", "are", "was", "were", "be", "been", "do", "does", "did", "i", "you", "we", "me", "us", "so", "really", "very", "just", "please", "can", "could", "would", "will", "what", "whats", "which", "who", "why", "how", "when", "where", "there", "here", "have", "has", "some", "any", "sounds", "like", "example", "examples", "play", "hear", "listen", "show", "tell", "explain", "about", "demonstrate", "demo", "give", "let", "lets", "want", "wanna", "again", "now", "also", "ok", "okay", "hey", "um", "uh", "and", "versus", "vs", "between", "compare", "comparison", "difference", "differences", "or", "than", "mean", "means", "if", "put", "use", "used", "using", "get", "makes", "make", "different", "called", "thing", "kind", "sort", "song", "music", "one", "short", "quick", "little", "up", "down", "bit", "sounding"]
)  # fmt: skip
_LIGHT = {
    "chord",
    "scale",
    "beat",
    "drum",
    "groove",
    "interval",
    "sound",
    "effect",
    "note",
    "mode",
    "bass",
    "progression",
    "wave",
    "pattern",
    "rhythm",
    "melody",
}


def _stem(w: str) -> str:
    return (
        w[:-1]
        if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "ats"))
        else w
    )


@cache
def tokens(text: str) -> frozenset[str]:
    from fruitylang.studio import create

    out: list[str] = []
    for w in create.words(re.sub(r"(?i)\br ?(?:&|and|n) ?b\b", "rnb", text)):
        for v in _NUM.get(w, w).split():
            if v not in _SKIP:
                out.append(_stem(v))
    return frozenset(out)


def _weigh(ws: frozenset[str]) -> float:
    return sum(0.35 if w in _LIGHT else 1.0 for w in ws)


@cache
def _names() -> tuple[tuple[str, frozenset[str]], ...]:
    return tuple((x.id, tokens(n)) for x in library().values() for n in x.names if tokens(n))


SURE = 0.6

_ROMAN = {
    "i": "one",
    "ii": "two",
    "iii": "three",
    "iv": "four",
    "v": "five",
    "vi": "six",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
}


def _numerals(text: str) -> tuple[str, ...]:
    """ "a 1 5 6 4 progression", "I V vi IV": the order of the chords is what matters."""
    ws = [_ROMAN.get(w, w) for w in re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()]
    ws = [w for w in ws if w not in ("a", "the", "progression", "chord", "chords")]
    return tuple(ws) if len(ws) >= 3 and set(ws) <= set(_ROMAN.values()) else ()


@cache
def _in_order() -> dict[tuple[str, ...], str]:
    return {_numerals(n): x.id for x in library().values() for n in x.names if _numerals(n)}


_SYMBOL = re.compile(
    r"\b([a-g])(?: ?(sharp|flat|#|b))?(?: ?(m(?!a)|min|maj|dim|aug|sus|add)?(7|9|6|11|2|4)?)(?= |$)"
)
_LONG = {
    "m": "minor",
    "min": "minor",
    "maj": "major",
    "dim": "diminished",
    "aug": "augmented",
    "sus": "suspended",
    "add": "add",
}


def _rooted(text: str) -> tuple[str, str]:
    """A note that is named ("f# minor seventh chord", "Bbmaj7") and the rest of the words: ("F#",
    "minor seventh chord"). ("", the words) when there is none: "a minor chord" isn't in A."""
    t = " ".join(text.lower().replace("♯", "#").replace("♭", "b").split())
    for m in _SYMBOL.finditer(t):
        letter, sign, kind, n = m.groups()
        if (
            letter + (kind or "") == "fm"
            and not n
            and not re.match(r" ?(?:chord|scale|key)", t[m.end() :])
        ):
            continue  # the way of making sounds
        rest = (t[: m.start()] + " " + t[m.end() :]).strip()
        short = " ".join(
            x
            for x in (
                _LONG.get(kind or "", ""),
                {"7": "seventh", "9": "ninth", "6": "sixth", "11": "eleventh"}.get(
                    n or "", n or ""
                ),
            )
            if x
        )
        if not (sign or short) and (
            letter == "a"
            or not re.match(
                r" ?(major|minor|dorian|phrygian|lydian|mixolydian|locrian|harmonic|melodic|diminished|augmented|dominant|suspended|sus|power|blues|pentatonic|half)",
                t[m.end() :],
            )
        ):
            continue
        root = letter.upper() + {"sharp": "#", "#": "#", "flat": "b", "b": "b"}.get(sign or "", "")
        if short:
            return root, f"{'major ' if short == 'sixth' else ''}{short} chord"
        left = tokens(rest) - {"chord"}
        return root, f"{rest} major chord" if not left else f"{rest} chord" if left <= {
            "major",
            "minor",
        } else rest
    return "", text


def _on(ws: frozenset[str], whole: float) -> tuple[Lesson | None, float]:
    """An effect and the sound it is on: "distortion on an 808"."""
    top, best = None, 0.0
    for fid, names, *_ in EFFECTS:
        for name in (tokens(n) for n in names):
            if not name <= ws:
                continue
            for p, (sounds, _, _) in SOURCES.items():
                for n in sounds:
                    if tokens(n) and tokens(n) <= ws - name:
                        fit = 1 - _weigh(ws - name - tokens(n)) / whole
                        if fit > best:
                            top, best = (fid, p), fit
    return (effect(*top), best) if top else (None, 0.0)


def find(text: str) -> tuple[Lesson | None, float]:
    """The lesson those words name, and how much of them it covers: 0 to 1."""
    steps = _numerals(text)
    if steps:
        key = _in_order().get(steps, "")
        return (library()[key], 1.0) if key else (None, 0.0)
    root, rest = _rooted(text)
    if root:
        x, fit = find(rest)
        if x and x.kind in ("chord", "scale"):
            key = x.id.replace("both-", "chord-").replace("-seventh", "7")
            return get(f"{key}={root}"), fit
    ws = tokens(text)
    if not ws:
        return None, 0.0
    whole, top, best, size = _weigh(ws), "", 0.0, 0
    for key, name in _names():
        if name <= ws:
            fit = _weigh(name) / whole
            if (fit, len(name)) > (best, size):
                top, best, size = key, fit, len(name)
    on, fit = _on(ws, whole)
    if on and fit > best:
        return on, fit
    return (library()[top], best) if top else (None, 0.0)


def compared(a: str, b: str) -> Lesson | None:
    """Two things next to each other: "trap" and "boom bap hats" are both about the hats."""
    whole, fit = find(f"{a} {b}")
    if whole is not None and len(whole.takes) > 1 and fit >= 0.8:
        return whole
    ways = [(a, b)]
    for x, y in ((a, b), (b, a)):  # the word they share is only said once
        last = y.split()[-1:] or [""]
        if last[0] not in x.split():
            longer = f"{x} {last[0]}"
            ways.insert(0, (longer, y) if (x, y) == (a, b) else (y, longer))
    best: tuple[float, Lesson, Lesson] | None = None
    for left, right in ways:
        (p, fp), (q, fq) = find(left), find(right)
        if p and q and p.id != q.id and min(fp, fq) >= SURE:
            score = (
                min(fp, fq)
                + (0.2 if p.kind == q.kind else 0)
                + (0.1 if p.id.split("-")[0] == q.id.split("-")[0] else 0)
            )
            if best is None or score > best[0]:
                best = (score, p, q)
    if best is None:
        return None
    _, p, q = best
    if p.kind == q.kind == "effect":  # both on the same sound
        q = effect(q.id.split("@")[0], p.id.split("@")[1])
    return _both(p, q)


@cache
def by_fact() -> dict[str, str]:
    """A fact of knowledge.txt -> the lesson that lets you hear it."""
    out: dict[str, str] = {}
    for x in library().values():
        if x.fact:
            out.setdefault(x.fact, x.id)
    return out | {"major-minor": "major-minor", "scale-what": "scale-major", "sevenths": "sevenths", "cadence": "cadence", "modes": "scale-dorian", "adsr": "adsr", "waves": "waveforms", "verse-what": "chorus-lift", "chord-what": "chord-major", "transient": "punch@drums", "legato": "glide",
                  "lfo": "lfo", "swing": "swing", "transitions": "build-up", "filter": "low-pass", "pentatonic": "scale-minor-pentatonic", "bassline": "sound-offbeat-bass", "highpass": "high-pass"}  # fmt: skip
