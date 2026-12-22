"""Genre templates: a whole starting song (sounds, beats, chords, bass, mix, arrangement).

Everything is original: rhythms are written here, harmony and melodies are generated from a
scale and a seed, so the same genre gives a new song each time. Sounds are the ones FL Studio
installs, found by name on the user's PC; nothing of FL's is copied into FruityLang.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, cast

import numpy as np

from fruitylang.studio import assets, catalog, kits, suite

SCALES = {
    "minor": [0, 2, 3, 5, 7, 8, 10], "major": [0, 2, 4, 5, 7, 9, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
}  # fmt: skip
KEYS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
COLOR = {
    "kick": "#ff8a3d", "snare": "#4fd8ff", "hat": "#ffd84d", "open": "#e8f04f", "perc": "#ff6370",
    "bass": "#a6f04f", "chords": "#a98bff", "lead": "#ff7ad9", "pad": "#4ff0b8",
}  # fmt: skip

# what each drum falls back to when a pack isn't installed: (sample names, folder)
DRUMS = {
    "kick": ("Kicks", "808 Kick"), "snare": ("Snares", "909 Snare"), "hat": ("Hats", "808 CH"),
    "open": ("Hats", "808 OH"), "perc": ("Percussion", "Industrial Shaker"),
}  # fmt: skip


@dataclass(frozen=True)
class Genre:
    id: str
    name: str
    about: str
    tempo: int
    scale: str
    progression: list[list[int]]  # scale degrees, one per bar; one list is picked
    kit: dict[str, str]  # part -> FL sample name
    beat: dict[str, str]  # part -> 16 or 32 steps
    light: dict[str, str]  # the thinner beat for verses and breaks
    bass: str  # how the bass plays (see _bass)
    bass_sound: str
    chords: str  # how the chords play (see _chords)
    chord_sound: str
    lead_sound: str
    lead: float = 0.45  # how busy the melody is
    seventh: bool = False
    swing: float = 0.0  # delay of off 16ths, in 16ths
    chord_fx: list[str] = field(default_factory=lambda: ["reverb"])
    key_range: tuple[int, int] = (0, 11)


# How each genre is usually balanced: room on the snare, echo and hall on the lead, and the
# channels that sit louder or softer than the rest. A starting point, not a finished mix.
MIX: dict[str, tuple[float, float, float, dict[str, float]]] = {
    "trap": (0.08, 0.22, 0.32, {"bass": 0.68, "hat": 0.42, "lead": 0.42}),
    "drill": (0.08, 0.2, 0.3, {"bass": 0.68, "hat": 0.42, "chords": 0.56}),
    "house": (0.12, 0.22, 0.3, {"kick": 0.86, "perc": 0.38}),
    "trance": (0.2, 0.38, 0.48, {"kick": 0.84, "lead": 0.52}),
    "techno": (0.06, 0.36, 0.3, {"kick": 0.88, "snare": 0.58, "chords": 0.52, "lead": 0.38}),
    "dnb": (0.12, 0.25, 0.36, {"snare": 0.8, "bass": 0.64, "hat": 0.4}),
    "lofi": (0.22, 0.16, 0.4, {"kick": 0.7, "snare": 0.6, "hat": 0.34, "open": 0.3}),
    "boombap": (0.1, 0.14, 0.24, {"kick": 0.86, "snare": 0.8, "lead": 0.4}),
    "futurebass": (0.2, 0.28, 0.44, {"chords": 0.7, "bass": 0.56, "snare": 0.76}),
    "synthwave": (0.34, 0.3, 0.46, {"snare": 0.78, "chords": 0.58}),
    "reggaeton": (0.1, 0.24, 0.3, {"kick": 0.86, "bass": 0.64, "hat": 0.4}),
    "afrobeats": (0.12, 0.22, 0.32, {"kick": 0.76, "perc": 0.52, "hat": 0.4}),
    "amapiano": (0.14, 0.24, 0.36, {"kick": 0.7, "bass": 0.7, "perc": 0.5}),
}

LEVELS = {"kick": 0.82, "snare": 0.72, "hat": 0.46, "open": 0.42, "perc": 0.44,
          "bass": 0.6, "chords": 0.62, "lead": 0.46}  # fmt: skip
PANS = {"hat": 0.12, "open": -0.14, "perc": -0.28}

GENRES = [
    Genre(
        "trap", "Trap", "Rolling hats, a long 808 and a dark bell", 142, "minor",
        [[0, 5, 3, 4], [0, 0, 5, 6], [0, 3, 0, 4]],
        {"kick": "Basic 808 Kick", "snare": "DNC Clap 1", "hat": "808 CH", "open": "808 OH",
         "perc": "808 Cowbell"},
        {"kick": "X.....x...X.....X..x......X.....", "snare": "........X.......",
         "hat": "x.x.x.x.x.xxx.x.x.x.xxxxx.x.x.x.", "open": "..............x.................",
         "perc": "...........o...................o"},
        {"hat": "x...x...x...x...", "snare": "........X......."},
        "808", "Fruity DX10: FM Sub", "held", "Sytrus: Dark heaven", "Sytrus: Dream bell", 0.4,
        chord_fx=["reverb", "filter"],
    ),
    Genre(
        "drill", "Drill", "Sliding bass, skipping hats, late snares", 142, "phrygian",
        [[0, 1, 0, 6], [0, 5, 1, 0]],
        {"kick": "808 Kick", "snare": "Linn Snare", "hat": "909 CH 1", "open": "909 OH",
         "perc": "909 Rim"},
        {"kick": "X.....X.........X...X.....x.....", "snare": "........X.............X.........",
         "hat": "x..x..x.x..x..x.x..x..x.x.xxx.x.", "open": "..............................x.",
         "perc": "......o.............o..........."},
        {"hat": "x..x..x.x..x..x.", "snare": "........X......."},
        "slide", "Fruity DX10: Bass Pluck", "stab", "Sytrus: Pizzicato", "Sytrus: Grand piano",
        0.5,
    ),
    Genre(
        "house", "House", "Four on the floor with piano stabs", 124, "minor",
        [[0, 5, 2, 6], [0, 3, 5, 4], [5, 6, 0, 0]],
        {"kick": "909 Kick", "snare": "909 Clap", "hat": "909 CH 1", "open": "909 OH",
         "perc": "Industrial Shaker"},
        {"kick": "X...X...X...X...", "snare": "....X.......X...", "hat": "x.o.x.o.x.o.x.oo",
         "open": "..x...x...x...x.", "perc": "o.xoo.xoo.xoo.xo"},
        {"kick": "X...X...X...X...", "hat": "..x...x...x...x."},
        "offbeat", "Fruity DX10: Chunky Bass", "houseStab", "FL Keys: Dance Piano",
        "Sytrus: Classic", 0.35, seventh=True,
    ),
    Genre(
        "trance", "Trance", "Rolling sub bass, gated supersaws and a soaring lead", 138, "minor",
        [[0, 5, 2, 6], [5, 6, 0, 0], [0, 3, 5, 6]],
        {"kick": "909 Kick", "snare": "909 Clap", "hat": "909 CH 1", "open": "909 OH",
         "perc": "909 Ride"},
        {"kick": "X...X...X...X...", "snare": "....X.......X...", "hat": "x.oxx.oxx.oxx.ox",
         "open": "..X...X...X...X.", "perc": "x...x...x...x..."},
        {"kick": "X...X...X...X...", "hat": "..x...x...x...x."},
        "rolling", "Sytrus: Sub bass", "gate", "Sytrus: Fat saw", "Sytrus: Detuned", 0.6,
        chord_fx=["Fruity Delay 3: Ping pong", "reverb"],
    ),
    Genre(
        "techno", "Techno", "Hypnotic, dry and driving", 134, "phrygian",
        [[0, 0, 0, 1], [0, 0, 0, 0]],
        {"kick": "909 Kick", "snare": "909 Clap", "hat": "909 CH 2", "open": "909 OH",
         "perc": "909 Rim"},
        {"kick": "X...X...X...X...", "snare": "............o...", "hat": "xoxoxoxoxoxoxoxo",
         "open": "..x...x...x...x.", "perc": "...x..x....x..x."},
        {"kick": "X...X...X...X...", "perc": "...x..x....x..x."},
        "rolling", "Sytrus: Sub bass", "offbeat", "Sytrus: Dark", "Sytrus: Mallet", 0.3,
        chord_fx=["Fruity Delay 3: Ping pong", "reverb"],
    ),
    Genre(
        "dnb", "Drum and bass", "Fast breakbeat over a growling reese", 174, "minor",
        [[0, 5, 3, 6], [0, 0, 5, 4]],
        {"kick": "Alma Kick", "snare": "Ambass Snare", "hat": "707 CH", "open": "909 Ride",
         "perc": "Linn Tamb"},
        {"kick": "X.........X.....X.........X..x..", "snare": "....X.......X.......X..o....X...",
         "hat": "x.x.x.x.x.x.x.x.", "open": "x...............", "perc": "..o...o...o...o."},
        {"hat": "x.x.x.x.x.x.x.x.", "perc": "..o...o...o...o."},
        "reese", "Sytrus: Detuned saw", "held", "Sytrus: Atmosphere", "Sytrus: FM rhodes", 0.35,
        seventh=True,
    ),
    Genre(
        "lofi", "Lo-fi", "Dusty drums and lazy seventh chords", 82, "dorian",
        [[0, 3, 4, 2], [1, 4, 0, 5], [5, 1, 4, 0]],
        {"kick": "Linn Kick", "snare": "Linn Rim", "hat": "Linn CH", "open": "Linn OH",
         "perc": "RD Tamb 3"},
        {"kick": "X......x..X.....", "snare": "....X.......X...", "hat": "x.o.x.o.x.o.x.oo",
         "open": "..............o.", "perc": "...o.......o...."},
        {"snare": "....X.......X...", "hat": "x.o.x.o.x.o.x.o."},
        "walk", "Fruity DX10: E.Bass", "held", "FL Keys: ePiano", "Sytrus: Music box", 0.4,
        seventh=True, swing=0.28, chord_fx=["Fruity Filter: Retro sound", "reverb"],
    ),
    Genre(
        "boombap", "Boom bap", "Swung, hard and head-nodding", 90, "minor",
        [[0, 5, 3, 4], [0, 3, 0, 6]],
        {"kick": "Yam Kick", "snare": "Chromo Snare", "hat": "Pap CH", "open": "Linn OH",
         "perc": "RD Tamb 3"},
        {"kick": "X......X..x.....X..x..X.........", "snare": "....X.......X..o",
         "hat": "x.x.x.x.x.x.x.xo", "open": "..............................x.",
         "perc": "....o.......o..."},
        {"hat": "x.x.x.x.x.x.x.x.", "snare": "....X.......X..."},
        "walk", "Fruity DX10: E.Bass", "stab", "Sytrus: Rhodes", "Sytrus: Smooth", 0.4,
        seventh=True, swing=0.24,
    ),
    Genre(
        "futurebass", "Future bass", "Pumping supersaw chords and a bright lead", 150, "major",
        [[3, 4, 2, 5], [5, 3, 0, 4]],
        {"kick": "Grv Kick 12", "snare": "Grv Snareclap 09", "hat": "Grv CH 08",
         "open": "Grv OH 02", "perc": "DNC Clap 2"},
        {"kick": "X.....x...x.....X.....x...x...x.", "snare": "........X.......",
         "hat": "x.x.x.x.x.x.xxxx", "open": "....x.......x...", "perc": ".......o........"},
        {"hat": "x.x.x.x.x.x.x.x.", "snare": "........X......."},
        "808", "Sytrus: Sub bass", "pump", "Sytrus: Fat saw", "Sytrus: Glass", 0.55,
        seventh=True,
    ),
    Genre(
        "synthwave", "Synthwave", "Gated drums, arpeggios and neon pads", 104, "minor",
        [[0, 5, 2, 6], [0, 6, 5, 6]],
        {"kick": "707 Kick", "snare": "707 Snare", "hat": "707 CH", "open": "707 OH",
         "perc": "707 Tom"},
        {"kick": "X...X...X...X...", "snare": "....X.......X...", "hat": "x.x.x.x.x.x.x.x.",
         "open": "..............x.", "perc": "............................x.xx"},
        {"kick": "X.......X.......", "hat": "x.x.x.x.x.x.x.x."},
        "octaves", "Fruity DX10: Chunky Bass", "held", "Sytrus: Vangelis", "Sytrus: Classic", 0.5,
        chord_fx=["chorus", "reverb"],
    ),
    Genre(
        "reggaeton", "Reggaeton", "Dembow drums with a plucked hook", 94, "minor",
        [[0, 5, 2, 6], [5, 6, 0, 0]],
        {"kick": "909 Kick", "snare": "909 Snare", "hat": "808 CH", "open": "808 OH",
         "perc": "Grv Clav 01"},
        {"kick": "X...X...X...X...", "snare": "...X..X....X..X.", "hat": "x.x.x.x.x.x.x.x.",
         "open": "..............o.", "perc": "o..o..o.o..o..o."},
        {"snare": "...X..X....X..X.", "perc": "o..o..o.o..o..o."},
        "tresillo", "Fruity DX10: FM Sub", "offbeat", "Sytrus: Acoustic nylon",
        "Sytrus: Plastic", 0.5,
    ),
    Genre(
        "afrobeats", "Afrobeats", "Syncopated percussion and warm keys", 106, "major",
        [[0, 3, 5, 4], [5, 3, 0, 4]],
        {"kick": "Minimal Kick 10", "snare": "808 Clav", "hat": "Industrial Shaker",
         "open": "808 OH", "perc": "808 Conga"},
        {"kick": "X..x..X...X.....", "snare": "...X..X.....X...", "hat": "x.ox.xo.x.ox.xo.",
         "open": "..............o.", "perc": "..o..o.x..o..o.x"},
        {"hat": "x.ox.xo.x.ox.xo.", "snare": "...X..X.....X..."},
        "tresillo", "Fruity DX10: E.Bass", "stab", "FL Keys: ePiano", "Sytrus: Mallet", 0.5,
        seventh=True,
    ),
    Genre(
        "amapiano", "Amapiano", "Log drum, shakers and jazzy chords", 112, "minor",
        [[0, 3, 4, 2], [5, 3, 0, 4]],
        {"kick": "Minimal Kick 02", "snare": "909 Rim", "hat": "Industrial Shaker",
         "open": "909 OH", "perc": "Linn Conga"},
        {"kick": "X...X...X...X...", "snare": "......x...x...x.", "hat": "xoxxxoxxxoxxxoxx",
         "open": "......o.......o.", "perc": "..o....o..o....x"},
        {"hat": "xoxxxoxxxoxxxoxx", "perc": "..o....o..o....x"},
        "log", "Fruity DX10: Clunk Bass", "stab", "Sytrus: Rhodes", "Sytrus: Steel", 0.35,
        seventh=True,
    ),
]  # fmt: skip
BY_ID = {g.id: g for g in GENRES}


def listing() -> list[dict[str, Any]]:
    return [
        {"id": g.id, "name": g.name, "about": g.about, "tempo": g.tempo, "scale": g.scale}
        for g in GENRES
    ]


# ── sounds ─────────────────────────────────────────────────────────────────


def samples() -> dict[str, Path]:
    """FL's drum samples by name, or none when FL isn't on this PC."""
    fl = assets.fl_install_dir()
    if fl is None:
        return {}
    packs = fl / "Data" / "Patches" / "Packs"
    out: dict[str, Path] = {}
    for root in (packs / "Drums", packs / "Legacy" / "Drums"):
        for p in sorted(root.rglob("*.wav")):
            out.setdefault(p.stem.lower(), p)
    return out


def drum(part: str, genre: str, samples: dict[str, Path]) -> Path:
    if not samples:
        return kits.piece(genre, part)
    name = BY_ID[genre].kit[part]
    folder, spare = DRUMS[part]
    for want in (name.lower(), spare.lower()):
        if want in samples:
            return samples[want]
    hit = next((p for p in samples.values() if p.parent.name == folder), None)
    if hit is None:
        return kits.piece(genre, part)
    return hit


def tune(genre: str, part: str) -> str:
    """What plays a genre's bass, chords or lead: FruityLang's own plugin for that genre. FL's own
    synths only play in FL, so they are for songs that FL follows live."""
    g = BY_ID[genre]
    if ours():
        return kits.tune(genre, part)
    return {"bass": g.bass_sound, "chords": g.chord_sound, "lead": g.lead_sound}[part]


def ours() -> bool:
    """Whether songs are made of FruityLang's own plugins: always, unless FL follows live."""
    from fruitylang.setup import locate

    return bool(suite.plugins()) and (locate.load_config().get("fl") != "live" or not has_fl())


def has_fl() -> bool:
    """FL's own effects are known here. FruityLang does the same as those by itself."""
    return any(i.plugin == "Fruity Filter" for i in catalog.items())


# the same with FruityLang's own effects, where FL never was
INSTEAD: dict[str, dict[str, Any]] = {
    "Fruity Filter": {"effect": "Pulp", "knobs": {"drive": 0.0, "bias": 0.5, "mix": 1.0}},
    "Fruity Filter: Retro sound": {"effect": "Pulp", "knobs": {"drive": 0.0, "hicut": 0.62}},
    "filter": {"effect": "Pulp", "knobs": {"drive": 0.0, "hicut": 0.75}},
    "Fruity Reeverb 2: Drum Room": {"effect": "Halo: Drum Room", "knobs": {"mix": 1.0}},
    "reverb": {"effect": "Halo: Vocal Hall", "knobs": {"mix": 1.0}},
    "Fruity Delay 3: Ping pong": {"effect": "Boomerang: Quarter Ping", "knobs": {"mix": 1.0}},
    "chorus": {"effect": "Drift: Wide Chorus"},
    "Fruity Soft Clipper": {"effect": "Juicer: Glue"},
    "limiter": {"effect": "Juicer: Sweet Master"},
}


def effects(edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """These edits with effects this PC has."""
    if has_fl() and not ours():
        return edits
    return [{**e, **INSTEAD.get(e["effect"], {})} if e.get("do") == "effect" else e for e in edits]


# How each genre is mixed with our own: what cleans the bass, chords and lead, how far they step
# back for a kick on every beat (0: they don't), and how the song is finished.
MIXED: dict[str, tuple[str, str, str, float, str]] = {
    "trap": ("808, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Loud"),
    "drill": ("808, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Loud"),
    "house": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.55, "Club"),
    "trance": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.7, "Club"),
    "techno": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.6, "Club"),
    "dnb": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Club"),
    "lofi": ("Bass, Clear", "Chords, Warm", "Chords, Warm", 0.0, "Warm and Soft"),
    "boombap": ("Bass, Clear", "Chords, Warm", "Lead, In Front", 0.0, "Finished"),
    "futurebass": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Loud"),
    "synthwave": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.4, "Finished"),
    "reggaeton": ("808, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Loud"),
    "afrobeats": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Finished"),
    "amapiano": ("808, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Finished"),
}
CLEANS = {"kick": "Kick, Tight", "snare": "Snare, Crisp", "hat": "Hats, Clean",
          "open": "Hats, Clean", "perc": "Percussion, Clean"}  # fmt: skip


# how far up our own bass, chords and lead go, measured so that each sits where it does on a record
UP: dict[str, tuple[float, float, float]] = {
    "trap": (0.7, 0.92, 0.86),
    "drill": (0.65, 0.77, 0.97),
    "house": (0.84, 0.72, 0.97),
    "trance": (0.83, 0.77, 1),
    "techno": (0.65, 0.66, 0.85),
    "dnb": (0.71, 0.75, 0.92),
    "lofi": (0.65, 0.88, 0.88),
    "boombap": (0.75, 0.82, 0.86),
    "futurebass": (0.55, 0.7, 0.9),
    "synthwave": (0.75, 0.82, 0.93),
    "reggaeton": (0.65, 0.72, 0.94),
    "afrobeats": (0.66, 0.87, 0.91),
    "amapiano": (0.67, 0.9, 0.99),
}
# how loud one hit of each drum should be, in LUFS over 400 ms. Kits differ by 20 dB
HITS = {"kick": -18.0, "snare": -19.0, "hat": -33.0, "open": -29.0, "perc": -31.0}


@cache
def shot(path: str) -> float | None:
    """How loud one hit of a sample is, or None if it can't be read."""
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    try:
        x, rate = cast(Any, soundfile).read(path, dtype="float32", always_2d=True, frames=1 << 17)
    except (OSError, RuntimeError):
        return None
    n = int(rate * 0.4) + 10
    x = np.concatenate([x, np.zeros((n, x.shape[1]), np.float32)])[:n]
    loud = suite.measure(x[:, 0], x[:, -1], rate)[0]
    return loud if loud > -60 else None


def fader(part: str, sound: str, else_: float) -> float:
    """Where a drum's volume goes for its hits to be as loud as they should."""
    loud = shot(sound) if ours() else None
    if loud is None:
        return else_
    gain = 10 ** ((HITS[part] - loud) / 20) / 0.776
    return round(max(0.12, min(1.0, math.log1p(5.501 * gain) / 2.4)), 3)  # FL's curve, backwards


# dB into the master's limiter: measured, so that each comes out between -10 and -14 LUFS
PUSH = {"trap": 8.0, "drill": 6.0, "house": 9.5, "trance": 9.0, "techno": 8.5, "dnb": 7.0,
        "lofi": 5.5, "boombap": 8.0, "futurebass": 6.5, "synthwave": 7.5, "reggaeton": 8.5,
        "afrobeats": 6.0, "amapiano": 8.0}  # fmt: skip


def mixed(genre: str, ch: dict[str, str], used: dict[int, int]) -> list[dict[str, Any]]:
    """The mix of a song made of our own plugins: an EQ on every track, the bass held steady,
    room for the kick, and a master that finishes it. `used`: the first free slot of an insert."""
    bass, chords, lead, back, last = MIXED[genre]
    chain = {p: [("Paring: " + x, 1.0)] for p, x in CLEANS.items()}
    chain["bass"] = [
        ("Paring: " + bass, 1.0),
        ("Grip: " + ("808" if bass.startswith("808") else "Bass") + ", Steady", 1.0),
    ]
    chain |= {"chords": [("Paring: " + chords, 1.0)], "lead": [("Paring: " + lead, 1.0)]}
    if back:
        chain["bass"].append(("Breather: Classic Pump", back))
        chain["chords"].append(("Breather: Classic Pump", back * 0.8))
    out: list[dict[str, Any]] = []
    for part, some in chain.items():
        insert = int(ch[part]) + 1
        for slot, (fx, mix) in enumerate(some, used.get(insert, 0)):
            out.append({"do": "effect", "insert": insert, "slot": slot, "effect": fx, "mix": mix})
    return [
        *out,
        {"do": "effect", "insert": 0, "slot": 0, "effect": "Grip: Bus Glue"},
        {
            "do": "effect",
            "insert": 0,
            "slot": 1,
            "effect": "Cold Press: " + last,
            "knobs": {"push": round(PUSH[genre] / 18, 3)},
        },
    ]


# ── harmony ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Chord:
    root: int  # MIDI note, an octave or so under middle C
    tones: tuple[int, ...]  # semitones above it


QUALITY = {
    "": (0, 4, 7), "maj": (0, 4, 7), "m": (0, 3, 7), "min": (0, 3, 7), "5": (0, 7, 12),
    "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10), "min7": (0, 3, 7, 10),
    "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "9": (0, 4, 10, 14), "maj9": (0, 4, 11, 14),
    "m9": (0, 3, 10, 14), "add9": (0, 4, 7, 14), "sus2": (0, 2, 7), "sus4": (0, 5, 7),
    "7sus4": (0, 5, 7, 10), "dim": (0, 3, 6), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10),
    "aug": (0, 4, 8), "+": (0, 4, 8),
}  # fmt: skip


def note_class(name: str) -> int:
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)", name.strip())
    if not m:
        raise ValueError(f"'{name}' isn't a note name")
    at = KEYS.index(m[1].upper())
    return (at + {"#": 1, "♯": 1, "b": -1, "♭": -1}.get(m[2], 0)) % 12


def parse_key(text: str) -> tuple[int, str | None]:
    """'F# minor' -> (6, 'minor'); 'Bbm' -> (10, 'minor'); 'C' -> (0, None)."""
    m = re.fullmatch(r"([A-Ga-g][#b♯♭]?)\s*(\w*)", text.strip())
    if not m:
        raise ValueError(f"'{text}' isn't a key: try 'A minor'")
    word = m[2].lower()
    scale = {"m": "minor", "min": "minor", "maj": "major"}.get(word, word) or None
    if scale is not None and scale not in SCALES:
        raise ValueError(f"scales are {', '.join(SCALES)}")
    return note_class(m[1]), scale


def parse_chord(text: str) -> Chord:
    """'F#m7', 'Bbmaj7', 'C/E' (the bass note after the slash is left to the bassline)."""
    m = re.fullmatch(r"([A-G][#b♯♭]?)([^/]*)(/.*)?", text.strip())
    if not m or m[2] not in QUALITY:
        raise ValueError(f"'{text}' isn't a chord I know: try C, Am7, F#m, Gsus4")
    return Chord(48 + note_class(m[1]), QUALITY[m[2]])


def _pitch(scale: list[int], root: int, degree: int) -> int:
    return root + scale[degree % 7] + 12 * (degree // 7)


def diatonic(scale: list[int], root: int, degree: int, seventh: bool) -> Chord:
    low = _pitch(scale, root, degree)
    steps = (0, 2, 4, 6) if seventh else (0, 2, 4)
    return Chord(low, tuple(_pitch(scale, root, degree + i) - low for i in steps))


FLATS = {"C#": "Db", "D#": "Eb", "F#": "Gb", "G#": "Ab", "A#": "Bb"}


def triad_name(c: Chord, root: int, scale: str) -> str:
    """'Eb' for a chord in G minor, as a musician of that key would write it."""
    kind = next((q for q, t in QUALITY.items() if t == c.tones[:3]), "")
    name = KEYS[c.root % 12]
    # the major key with the same notes says whether it's written with flats
    major = (root - {"minor": 9, "dorian": 2, "phrygian": 4}.get(scale, 0)) % 12
    return f"{FLATS.get(name, name) if major in (5, 10, 3, 8, 1) else name}{kind}"


STABS = {
    "stab": [(0, 1.5), (3, 1.5), (10, 2)],
    "houseStab": [(0, 1.5), (3, 1.5), (6, 2), (10, 1.5), (14, 1.5)],
    "offbeat": [(2, 1), (6, 1), (10, 1), (14, 1)],
    "pump": [(2, 1.8), (4, 1.8), (6, 1.8), (10, 1.8), (12, 1.8), (14, 1.8)],
    "gate": [(i, 0.8) for i in range(16) if i % 4],
}


def play_chords(g: Genre, prog: list[Chord]) -> list[list[Any]]:
    out: list[list[Any]] = []
    for bar, c in enumerate(prog):
        # folded into one octave near middle C, so changes move by small steps
        chord = sorted({(c.root + t - 55) % 12 + 55 for t in c.tones})
        if g.chords == "held":
            for i, n in enumerate(chord):  # a slight roll, like a hand
                out.append([bar * 16 + i * 0.12, 15.6 - i * 0.12, n, 82 - i * 3])
        else:
            for at, length in STABS[g.chords]:
                vel = 96 if at in (0, 2) else 80
                out.append([bar * 16 + at, length, chord, vel])
    return out


def play_bass(g: Genre, prog: list[Chord]) -> list[list[Any]]:
    out: list[list[Any]] = []
    for bar, c in enumerate(prog):
        low = c.root
        while low > 43:
            low -= 12
        fifth, third = low + (7 if 7 in c.tones else 12), low + c.tones[1]
        hits: Sequence[tuple[float, float, int, int]]
        match g.bass:
            case "808":
                hits = [(0, 6, low, 112), (6, 3.5, low, 96), (10, 5.5, low, 104)]
                if bar % 2:
                    hits = [(0, 10, low, 112), (10, 3, low + 12, 92), (13, 3, fifth, 98)]
            case "slide":
                hits = [(0, 5.5, low, 112), (6, 4, low, 100), (10, 2.5, low + 12, 96),
                        (12.5, 3.5, third if bar % 2 else fifth, 104)]  # fmt: skip
            case "offbeat":
                hits = [(i, 1.6, low, 104) for i in (2, 6, 10)] + [(14, 1.6, low + 12, 96)]
            case "rolling":
                hits = [(i, 0.9, low, 104 if i % 4 == 2 else 84) for i in range(16) if i % 4]
            case "reese":
                hits = [(0, 9.5, low, 104), (10, 5.5, low if bar % 2 else fifth, 98)]
            case "walk":
                hits = [
                    (0, 3.5, low, 106),
                    (6, 1.6, low, 84),
                    (8, 3, fifth, 96),
                    (12, 3, third, 90),
                ]
            case "octaves":
                hits = [(i, 1.6, low + (12 if i % 4 == 2 else 0), 104 - (i % 4) * 6)
                        for i in range(0, 16, 2)]  # fmt: skip
            case "tresillo":
                hits = [(0, 2.8, low, 110), (3, 2.8, low, 96), (6, 3.6, fifth, 100),
                        (11, 2, low, 92), (14, 2, low, 98)]  # fmt: skip
            case _:  # log drum
                hits = [(0, 2, low, 110), (3, 1.5, low + 12, 92), (6, 2, low, 104),
                        (9, 1, fifth, 88), (10, 2, low, 108), (13, 1.5, low + 12, 94)]  # fmt: skip
        out += [[bar * 16 + s, ln, n, v] for s, ln, n, v in hits]
    return out


def play_lead(
    g: Genre, scale: list[int], root: int, prog: list[Chord], rnd: random.Random
) -> list[list[Any]]:
    """A two-bar motif that follows the chords, its ending changed the second time round."""
    grid = [0, 3, 6, 8, 11, 14] if g.bass in ("tresillo", "log", "808") else [0, 2, 4, 6, 8, 10, 12]
    motif: list[tuple[int, bool, int, float]] = []
    for bar in range(2):
        for at in grid:
            strong = at % 8 == 0
            if strong or rnd.random() < g.lead:
                move = rnd.randrange(4) if strong else rnd.choice([-2, -1, -1, 1, 1, 2])
                motif.append((bar * 16 + at, strong, move, rnd.choice([1.5, 2, 3])))
    ladder = [root + 12 * o + s for o in range(-1, 4) for s in scale]
    out: list[list[Any]] = []
    at_note = 72
    for half in range((len(prog) + 1) // 2):
        for at, strong, move, length in motif:
            bar = half * 2 + at // 16
            if bar >= len(prog):
                continue
            c = prog[bar]
            if strong:
                tones = [c.root + 12 * o + t for o in (1, 2, 3) for t in c.tones]
                near = sorted(tones, key=lambda n: abs(n - (72 + root % 12 // 2)))
                at_note = near[move % min(4, len(near))]
            else:
                if half % 2 and at >= 24:
                    move = -move
                k = min(range(len(ladder)), key=lambda k: abs(ladder[k] - at_note))
                at_note = ladder[max(0, min(len(ladder) - 1, k + move))]
            start = half * 32 + at  # the last one doesn't ring over into the next round
            ring = min(length, len(prog) * 16 - start)
            out.append([start, ring, at_note, 96 if strong else 84])
    return out


def swung(row: list[int], swing: float) -> list[list[Any]]:
    """Steps as notes with the off 16ths late, or None when the part is straight."""
    late = [swing if i % 2 else 0 for i in range(len(row))]  # they end where the next step begins
    return [[i + late[i], 1 - late[i], 60, v] for i, v in enumerate(row) if v]


# ── the song ───────────────────────────────────────────────────────────────


def compose(
    genre: str,
    *,
    seed: int | None = None,
    key: str | None = None,
    tempo: float | None = None,
    chords: list[str] | None = None,
    name: str | None = None,
    avoid: str = "",
) -> list[dict[str, Any]]:
    """A whole song as edits for a blank project.

    `key` ("A minor"), `tempo` and `chords` (names, one per bar, up to 16) carry another song's
    harmony into this genre; without them they're chosen here. `avoid` names the arrangement
    that came out last time.
    """
    from fruitylang.studio.edits import row_cells

    if genre not in BY_ID:
        raise ValueError(f"no genre '{genre}'. There's {', '.join(BY_ID)}")
    g = BY_ID[genre]
    rnd = random.Random(seed)
    tone, mode = (rnd.randint(*g.key_range), None) if key is None else parse_key(key)
    mode = mode or g.scale
    scale, root = SCALES[mode], 48 + tone
    if chords:
        prog = [parse_chord(c) for c in chords[:16]]
    else:
        prog = [diatonic(scale, root, d, g.seventh) for d in rnd.choice(g.progression)]
    if len(prog) < 4:
        prog = (prog * 4)[:4]
    bpm = tempo or g.tempo
    found = samples()
    name = name or f"{g.name} {KEYS[tone]} {mode}"
    edits: list[dict[str, Any]] = [
        {"do": "song", "name": name, "tempo": bpm, "key": f"{KEYS[tone]} {mode}", "genre": genre}
    ]

    # rack: five drums, then bass, chords, lead. Each gets its own insert.
    room, echo, hall, loud = MIX[genre]
    levels = {**LEVELS, **loud}
    if tune(genre, "lead") != g.lead_sound:  # our plugins' leads are softer than FL's
        levels["lead"] = min(1.0, levels["lead"] * 1.4)
    if ours():
        levels |= dict(zip(("bass", "chords", "lead"), UP[genre], strict=True))
    parts = list(DRUMS)
    for i, part in enumerate(parts):
        hit = str(drum(part, genre, found))
        edits.append(
            {"do": "instrument", "index": i, "name": part.title() if part != "open" else "Open hat",
             "sound": hit, "color": COLOR[part],
             "insert": i + 1, "volume": fader(part, hit, levels[part]), "pan": PANS.get(part, 0.0),
             "cut": part in ("open",)}
        )  # fmt: skip
    tonal = [(x, x.title(), tune(genre, x)) for x in ("bass", "chords", "lead")]
    for part, label, sound in tonal:
        i = len(parts)
        parts.append(part)
        edits.append(
            {"do": "instrument", "index": i, "name": label, "sound": str(catalog.sound(sound)),
             "color": COLOR[part], "insert": i + 1, "volume": levels[part], "cut": part == "bass"}
        )  # fmt: skip
    ch = {p: str(i) for i, p in enumerate(parts)}

    # mix
    for part in parts:
        edits.append({"do": "strip", "insert": int(ch[part]) + 1, "color": COLOR[part],
                      "name": "Open hat" if part == "open" else part.title()})  # fmt: skip
    chords_insert = int(ch["chords"]) + 1
    edits.append({"do": "strip", "insert": chords_insert, "pan": 0.0, "volume": 0.8})
    edits.append({"do": "effect", "insert": chords_insert, "slot": 0, "effect": "Fruity Filter"})
    for i, fx in enumerate(g.chord_fx, 1):
        mix = {"reverb": 0.35}.get(fx, 0.5)
        edits.append({"do": "effect", "insert": chords_insert, "slot": i, "effect": fx, "mix": mix})
    lead = int(ch["lead"]) + 1
    edits += [
        {"do": "effect", "insert": lead, "slot": 0, "effect": "Fruity Delay 3: Ping pong",
         "mix": echo},
        {"do": "effect", "insert": lead, "slot": 1, "effect": "reverb", "mix": hall},
        {"do": "effect", "insert": int(ch["snare"]) + 1, "slot": 0,
         "effect": "Fruity Reeverb 2: Drum Room", "mix": room},
    ]  # fmt: skip
    if ours():
        free = {chords_insert: 1 + len(g.chord_fx), lead: 2, int(ch["snare"]) + 1: 1}
        edits += mixed(genre, ch, free)
    else:
        edits += [
            {"do": "effect", "insert": 0, "slot": 0, "effect": "Fruity Soft Clipper"},
            {"do": "effect", "insert": 0, "slot": 1, "effect": "limiter"},
        ]

    # patterns
    def drums(pid: str, label: str, beat: dict[str, str], color: str, bars: int = 2) -> None:
        e: dict[str, Any] = {"do": "pattern", "id": pid, "name": label, "color": color,
                             "bars": bars}  # fmt: skip
        cells = {ch[p]: row_cells(row, bars * 16) for p, row in beat.items()}
        for c in cells.values():  # a little human
            c[:] = [max(1, min(127, v + rnd.randint(-7, 7))) if v else 0 for v in c]
        if g.swing:
            e["roll"] = {k: swung(v, g.swing) for k, v in cells.items()}
        else:
            e["rows"] = cells
        edits.append(e)

    drums("beat", "Beat", g.beat, COLOR["kick"])
    drums("light", "Light beat", g.light, COLOR["hat"])
    fill = {p: row_cells(r, 32) for p, r in g.beat.items()}
    fill["kick"] = [v if i < 24 else 0 for i, v in enumerate(fill["kick"])]
    fill["snare"] = [v if i < 24 else 0 for i, v in enumerate(fill["snare"])]
    for i, v in zip(range(24, 32), (70, 0, 80, 0, 90, 96, 104, 116), strict=True):
        fill["snare"][i] = v
    edits.append({"do": "pattern", "id": "fill", "name": "Fill", "color": COLOR["perc"], "bars": 2,
                  "rows": {ch[p]: r for p, r in fill.items()}})  # fmt: skip
    for part, notes in (
        ("bass", play_bass(g, prog)),
        ("chords", play_chords(g, prog)),
        ("lead", play_lead(g, scale, root, prog, rnd)),
    ):
        edits.append({"do": "pattern", "id": part, "name": part.title(), "color": COLOR[part],
                      "bars": len(prog), "roll": {ch[part]: notes}})  # fmt: skip

    e: dict[str, Any] = {"do": "arrange", "seed": rnd.randrange(1 << 30), "avoid": avoid}
    edits += [e, {"do": "arrange", "how": "keep"}]
    return effects(edits)
