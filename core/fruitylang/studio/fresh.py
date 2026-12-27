"""A new song for a genre each time one is asked for, made of what was written by hand.

The groove (drums, bass line, layout, mix) comes from one of FruityLang's own songs (scores.txt),
the harmony, the tune, the chords' rhythm and the arpeggio each from others of that genre or a
close one, put into one key and led through the new chords: strong notes land in the chord, the
rest in the scale. The sounds come from shelves.txt, picked by hand for every genre and part, each
with the fader it was measured to need. So there is always something new, and nothing is random
notes on random sounds.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import cache
from pathlib import Path

from fruitylang.studio import scores
from fruitylang.studio.scores import Note, Score

Chord = tuple[int, int, list[int], int]  # from, to (in 16ths), its notes, its root's pitch class

KIN = {  # whose chords and tunes also suit a genre
    "trap": ("drill", "phonk"), "drill": ("trap",), "phonk": ("trap", "drill"),
    "house": ("garage", "disco"), "garage": ("house", "rnb"), "disco": ("house", "garage"),
    "techno": ("trance",), "trance": ("techno", "synthwave"), "synthwave": ("trance", "disco"),
    "dnb": ("trance", "garage"), "dubstep": ("trap", "dnb"), "lofi": ("rnb", "boombap"),
    "boombap": ("lofi", "rnb"), "rnb": ("lofi", "garage"), "reggaeton": ("afrobeats", "jersey"),
    "afrobeats": ("amapiano", "reggaeton"), "amapiano": ("afrobeats", "afrohouse"),
    "afrohouse": ("amapiano", "house"), "jersey": ("rnb", "futurebass"),
    "futurebass": ("jersey", "trance"), "cinematic": ("trance", "synthwave"),
}  # fmt: skip
FIRST = {
    "": ("Velvet", "Paper", "Midnight", "Second", "Silver", "Hollow", "Electric", "Quiet", "Glass",
         "Golden", "Half", "Slow", "Lucky", "Borrowed", "Northern", "Loose", "Empty", "Distant"),
    "dark": ("Cold", "Black", "Broken", "Iron", "Hollow", "Pale", "Buried", "Crooked", "Frozen",
             "Faded", "Numb", "Restless", "Blind", "Bitter", "Smoked", "Wired"),
    "warm": ("Amber", "Sunday", "Honey", "Barefoot", "Golden", "Coastal", "Salted", "Mango",
             "Lazy", "Open", "Painted", "Sweet", "Dusty", "Evening", "Copper", "Linen"),
    "big": ("Endless", "Rising", "Burning", "Neon", "Solar", "Infinite", "Shining", "Falling",
            "Weightless", "Bright", "Ultra", "Crystal", "Magnetic", "Orbital", "Living", "Wild"),
}  # fmt: skip
SECOND = {
    "": ("Letters", "Signals", "Rooms", "Hours", "Corners", "Mirrors", "Exit", "Habits", "Weather",
         "Company", "Numbers", "Windows", "Reasons", "Stations", "Streetlight", "Postcards"),
    "dark": ("Lobby", "Stairwell", "Estate", "Smoke", "Teeth", "Tunnel", "Elevator", "Concrete",
             "Shadows", "Wire", "Static", "Curfew", "Fever", "Ashes", "Basement", "Sirens"),
    "warm": ("Porch", "Harbour", "Terrace", "Rooftops", "Market", "Tide", "Courtyard", "Balcony",
             "Garden", "Postcard", "Kitchen", "Afternoon", "Laundry", "Veranda", "Shoreline"),
    "big": ("Horizon", "Skyline", "Gravity", "Daylight", "Voltage", "Altitude", "Satellites",
            "Oceans", "Engines", "Lights", "Avenue", "Motion", "Aurora", "Summit", "Echoes"),
}  # fmt: skip
MOOD = {
    "trap": "dark", "drill": "dark", "phonk": "dark", "techno": "dark", "dubstep": "dark",
    "lofi": "warm", "reggaeton": "warm", "afrobeats": "warm", "amapiano": "warm",
    "afrohouse": "warm", "trance": "big", "synthwave": "big", "futurebass": "big",
    "cinematic": "big", "dnb": "big",
}  # fmt: skip


@cache
def shelves() -> dict[str, dict[str, dict[str, float]]]:
    """Genre -> part -> the sounds picked for it, with the decibels each needs on its fader."""
    out: dict[str, dict[str, dict[str, float]]] = {}
    here: dict[str, dict[str, float]] = {}
    text = Path(__file__).with_name("shelves.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("= "):
            here = out.setdefault(line[2:].strip(), {})
        elif line and not line.startswith("#"):
            part, _, rest = line.partition(" ")
            some = (x.rpartition("=") for x in rest.split("; "))
            here[part] = {name: float(db) for name, _, db in some}
    return out


def title(genre: str, rnd: random.Random) -> str:
    mood = MOOD.get(genre, "")
    return f"{rnd.choice(FIRST[mood])} {rnd.choice(SECOND[mood])}"


def _shift(s: Score, root: int, minor: bool) -> int:
    """From a song's own key to this one, by the shorter way."""
    return scores.moved(s, "", root, minor)


def harmony(s: Score, by: int) -> list[Chord]:
    """A song's chords, `by` semitones on, with the root its bass gives each of them."""
    long = s.bars["bass"] * 16
    out: list[Chord] = []
    scale = {(s.root + x) % 12 for x in ((0, 2, 3, 5, 7, 8, 10) if s.minor else
                                         (0, 2, 4, 5, 7, 9, 11))}  # fmt: skip
    for a, b, notes in s.voiced:
        under = [n for n in s.notes["bass"] if a % long <= n[0] < a % long + (b - a)]
        tones = {n % 12 for n in notes}
        under = [n for n in under if n[2] % 12 in tones | scale]
        root = min(under, key=lambda n: (n[0] > a % long + 2, n[2]))[2] if under else notes[0]
        out.append((a, b, [n + by for n in notes], (root + by) % 12))
    return out


def _at(chords: list[Chord], t: float) -> Chord:
    t %= chords[-1][1]
    return next(c for c in chords if c[0] <= t + 0.2 < c[1] or c is chords[-1])


def _left(chords: list[Chord], t: float) -> float:
    """How long the chord at `t` goes on until one with another root."""
    end = chords[-1][1]
    now, at = _at(chords, t), t
    for _ in chords:
        c = _at(chords, at)
        if c[3] != now[3]:
            break
        at += c[1] - at % end if at % end < c[1] else 0.25
    return max(0.25, at - t)


def _near(n: int, some: set[int]) -> int:
    return min((n + d for d in range(-6, 7) if (n + d) % 12 in some), key=lambda x: abs(x - n))


def _loop(notes: list[Note], bars: int, to: int) -> list[Note]:
    return [(at + i * 16, long, n, v) for i in range(0, to, bars) for at, long, n, v in notes
            if at + i * 16 < to * 16]  # fmt: skip


def _middle(notes: list[Note]) -> int:
    return sorted(n[2] for n in notes)[len(notes) // 2]


def bass(notes: list[Note], own: list[Chord], new: list[Chord], scale: set[int]) -> list[Note]:
    """A bass line over other chords: each note as far above the root as it was. One that would
    ring on into the next chord is struck again there."""
    whole: list[Note] = []
    for at, long, note, hard in notes:
        while (cut := _left(new, at)) < long - 0.3:
            whole.append((at, cut, note, hard))
            at, long = at + cut, long - cut
        if long >= 0.5:
            whole.append((at, long, note, hard))
    out: list[Note] = []
    for at, long, note, hard in whole:
        was, now = _at(own, at), _at(new, at)
        n = note + (now[3] - was[3] + 6) % 12 - 6
        tones = {now[3]} | {x % 12 for x in now[2]}
        if (note - was[3]) % 12 and n % 12 not in scale | tones:
            n = _near(n, scale | tones)
        out.append((at, long, n, hard))
    if out:  # in the octave it was written in
        up = 12 * round((_middle(notes) - _middle(out)) / 12)
        while min(x[2] for x in out) + up < 26:
            up += 12
        out = [(a, b, n + up - (12 if n + up > 58 else 0), v) for a, b, n, v in out]
    return out


def tune(notes: list[Note], new: list[Chord], scale: set[int]) -> list[Note]:
    """A tune over other chords: its shape stays, what carries weight lands in the chord."""
    out: list[Note] = []
    for at, long, note, hard in notes:
        tones = {x % 12 for x in _at(new, at)[2]} | {_at(new, at)[3]}
        weight = at % 4 < 0.5 or long >= 3
        n, cut = _near(note, tones if weight else scale), _left(new, at)
        if cut < long and n % 12 not in {x % 12 for x in _at(new, at + cut)[2]}:
            long = cut  # it would rub against the next chord
        out.append((at, long, n, hard))
    return out


def _mirror(notes: list[Note]) -> list[Note]:
    """Up where it went down, around the middle of the tune."""
    if not notes:
        return notes
    mid = sorted(n[2] for n in notes)[len(notes) // 2]
    return [(a, b, 2 * mid - n, v) for a, b, n, v in notes]


def _turned(notes: list[Note], bars: int) -> list[Note]:
    """The second half first."""
    half = bars * 8
    return sorted(((a + half) % (bars * 16), b, n, v) for a, b, n, v in notes)


def _called(notes: list[Note], bars: int) -> list[Note]:
    """The first bar said again in the third, so that there is something to remember."""
    if bars < 4:
        return notes
    first = [(a + 32, b, n, v) for a, b, n, v in notes if a < 16]
    return sorted([n for n in notes if not 32 <= n[0] < 48] + first)


def _thin(notes: list[Note], rnd: random.Random) -> list[Note]:
    """Some of the short soft notes left out, and the ones before them held."""
    out: list[Note] = []
    for n in notes:
        if out and n[0] % 4 >= 1 and n[1] < 2.5 and rnd.random() < 0.35:
            a, _, note, hard = out[-1]
            if 0 < n[0] + n[1] - a <= 6:
                out[-1] = (a, n[0] + n[1] - a, note, hard)
            continue
        out.append(n)
    return out


def _varied(notes: list[Note], bars: int, rnd: random.Random) -> list[Note]:
    ways: list[Callable[[], list[Note]]] = [
        lambda: _mirror(notes), lambda: _turned(notes, bars), lambda: _called(notes, bars),
        lambda: _thin(notes, rnd), lambda: _called(_mirror(notes), bars),
        lambda: _thin(_turned(notes, bars), rnd),
    ]  # fmt: skip
    return rnd.choice(ways)()


def _centred(notes: list[Note], low: int, high: int) -> list[Note]:
    """In the octave where most of it lies between the two."""
    if not notes:
        return notes
    mid = sorted(n[2] for n in notes)[len(notes) // 2]
    by = 0
    while mid + by > high:
        by -= 12
    while mid + by < low:
        by += 12
    return [(a, b, n + by, v) for a, b, n, v in notes]


LAST: dict[str, tuple[str, set[str]]] = {}  # the last one of a genre: its groove and its sounds


def song(genre: str, rnd: random.Random, again: bool = False) -> Score:
    """A song that wasn't there before. `again`: the same for the same `rnd`, whatever was before;
    without it, the groove and the sounds are others than last time."""
    from fruitylang.studio.genres import SCALES

    own = scores.of(genre)
    kin = [s for k in KIN.get(genre, ()) for s in scores.of(k)]
    before, heard = ("", set[str]()) if again else LAST.get(genre, ("", set[str]()))
    groove = rnd.choice([s for s in own if s.name != before] or own)
    root, minor = groove.root, groove.minor

    def pick(want: Callable[[Score], bool], but: Score | None = None) -> Score:
        some = [s for s in own * 3 + kin if want(s) and s is not but]
        return rnd.choice(some or own)

    chords_of = pick(lambda s: s.minor == minor, groove if rnd.random() < 0.8 else None)
    lead_of = pick(lambda s: bool(s.notes.get("lead")), chords_of)
    comp_of = rnd.choice(own)
    arp_of = pick(lambda s: bool(s.order))
    drums_of = rnd.choice([s for s in own if s.swing == groove.swing])

    was = harmony(groove, 0)
    now = harmony(chords_of, _shift(chords_of, root, minor))
    scale = {(root + x) % 12 for x in SCALES["minor" if minor else "major"]}
    plain = [(a, b, notes) for a, b, notes, _ in now]
    turn = now[-1][1] // 16

    notes: dict[str, list[Note]] = {}
    bars: dict[str, int] = {}
    for part in ("bass", "bass2"):
        if groove.notes.get(part):
            n = max(turn, groove.bars[part])
            notes[part] = bass(_loop(groove.notes[part], groove.bars[part], n), was, now, scale)
            bars[part] = n
    comp = comp_of.comp if rnd.random() < 0.7 else chords_of.comp
    notes["chords"], bars["chords"] = scores.comped(comp, plain), turn
    notes["pad"], bars["pad"] = scores.held(plain), turn
    notes["arp"], bars["arp"] = scores.arpeggio(arp_of.order or groove.order, plain), turn
    by = _shift(lead_of, root, minor)
    long = max(turn, lead_of.bars["lead"])
    hook = [(a, b, n + by, v) for a, b, n, v in lead_of.notes["lead"]]
    hook = _loop(_varied(hook, lead_of.bars["lead"], rnd), lead_of.bars["lead"], long)
    middle = _middle(groove.notes["lead"])
    hook = tune(_centred(hook, middle - 6, middle + 6), now, scale)
    notes["lead"], bars["lead"] = hook, long
    end = long * 16 - 16 * max(1, long // 4)  # the answer: the same, with another ending
    tail = tune([n for n in _centred(_mirror(hook), middle - 6, middle + 6) if n[0] >= end],
                now, scale)  # fmt: skip
    notes["lead2"], bars["lead2"] = [n for n in hook if n[0] < end] + tail, long
    voice = pick(lambda s: bool(s.notes.get("counter")), lead_of)
    if voice.notes.get("counter"):
        n = max(turn, voice.bars["counter"])
        by = _shift(voice, root, minor)
        line = [(a, b, x + by, v) for a, b, x, v in voice.notes["counter"]]
        notes["counter"] = tune(_loop(line, voice.bars["counter"], n), now, scale)
        bars["counter"] = n

    beat = dict(groove.beat)
    for part in ("hat", "open", "perc"):  # the kick stays with its bass
        if part in drums_of.beat and rnd.random() < 0.6:
            beat[part] = drums_of.beat[part]
    sounds, mix = dict(groove.sounds), dict(groove.mix)
    taken: set[str] = set()
    for part, some in shelves()[genre].items():
        free = [x for x in some if x not in taken | heard] or list(some)
        sounds[part] = rnd.choice(free)
        mix[part] = some[sounds[part]]
        taken.add(sounds[part])
    colours = ("chords", "lead", "pad", "arp", "counter")
    fx = [x for x in groove.fx if x[0] not in colours]
    for part in colours:
        fx += [x for x in rnd.choice(own).fx if x[0] == part]
    fx.sort(key=lambda x: x[0] == "master")
    kit = rnd.choice(own) if rnd.random() < 0.5 else groove
    for part in ("kick", "snare", "hat", "open", "perc", "crash"):  # measured with that kit
        if part in kit.mix:
            mix[part] = kit.mix[part]
    if not again:
        LAST[genre] = groove.name, taken
    return Score(
        genre, title(genre, rnd), f"The groove of {groove.name}, everything else new",
        round(groove.tempo * rnd.uniform(0.98, 1.02)), groove.key, groove.swing,
        rnd.choice(own).form, beat, dict(groove.light), sounds, notes, bars, mix,
        kit.kit, dict(kit.pieces), fx, plain, comp, arp_of.order,
        groove.name,
    )  # fmt: skip
