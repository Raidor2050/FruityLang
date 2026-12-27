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

from fruitylang.studio import assets, catalog, kits, scores, suite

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
    "garage": (0.14, 0.26, 0.28, {"kick": 0.8, "bass": 0.64, "hat": 0.42}),
    "jersey": (0.08, 0.2, 0.26, {"kick": 0.88, "bass": 0.62, "lead": 0.5}),
    "phonk": (0.1, 0.14, 0.26, {"kick": 0.8, "bass": 0.7, "lead": 0.54}),
    "afrohouse": (0.16, 0.34, 0.42, {"kick": 0.8, "perc": 0.54, "chords": 0.54}),
    "rnb": (0.18, 0.2, 0.38, {"kick": 0.74, "snare": 0.68, "hat": 0.36, "bass": 0.64}),
    "disco": (0.12, 0.14, 0.22, {"kick": 0.82, "bass": 0.66, "open": 0.46}),
    "dubstep": (0.22, 0.34, 0.4, {"snare": 0.82, "bass": 0.7, "hat": 0.38}),
    "cinematic": (0.36, 0.2, 0.55, {"kick": 0.78, "hat": 0.32, "chords": 0.64}),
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
    Genre(
        "garage", "UK garage", "Skipping two-step drums, organ stabs and a warm bass", 132, "minor",
        [[0, 3, 5, 4], [0, 5, 3, 6], [3, 4, 0, 0]],
        {"kick": "909 Kick", "snare": "909 Clap", "hat": "909 CH 1", "open": "909 OH",
         "perc": "909 Rim"},
        {"kick": "X.........X.....X......x..X.....", "snare": "....X.......X...",
         "hat": "..x..xx...x..xxo", "open": "..x.......x.....", "perc": ".......o..o....o.......o.o....o."},  # noqa: E501
        {"hat": "..x..xx...x..xxo", "snare": "....X.......X..."},
        "tresillo", "Fruity DX10: Chunky Bass", "stab", "FL Keys: Dance Piano",
        "Sytrus: Plastic", 0.45, seventh=True, swing=0.26,
    ),
    Genre(
        "jersey", "Jersey club", "Five quick kicks, chopped voices and a bass that follows them", 160,  # noqa: E501
        "minor", [[5, 6, 0, 0], [0, 5, 6, 4]],
        {"kick": "909 Kick", "snare": "909 Clap", "hat": "909 CH 2", "open": "909 OH",
         "perc": "808 Cowbell"},
        {"kick": "X...X...X..X..X.X...X...X..X.xX.", "snare": "....x.......x...",
         "hat": "..x...x...x...x.", "open": "..............x.", "perc": "...o..o....o...."},
        {"kick": "X.......X.......", "hat": "..x...x...x...x."},
        "tresillo", "Fruity DX10: FM Sub", "offbeat", "Sytrus: Fat saw", "Sytrus: Glass", 0.55,
    ),
    Genre(
        "phonk", "Phonk", "Cowbell tunes over an 808 that is far too loud", 152, "phrygian",
        [[0, 0, 5, 4], [0, 1, 0, 6], [0, 5, 0, 1]],
        {"kick": "808 Kick", "snare": "DNC Clap 1", "hat": "808 CH", "open": "808 OH",
         "perc": "808 Cowbell"},
        {"kick": "X..X..X.....X...X..X..X...X.X...", "snare": "....X.......X...",
         "hat": "x.x.x.x.x.x.xxxx", "open": "..............x.", "perc": "x..x..x...x...x."},
        {"hat": "x.x.x.x.x.x.x.x.", "perc": "x..x..x...x...x."},
        "808", "Fruity DX10: FM Sub", "held", "Sytrus: Dark heaven", "Sytrus: Dream bell", 0.55,
        chord_fx=["Fruity Filter: Retro sound", "reverb"],
    ),
    Genre(
        "afrohouse", "Afro house", "Hand drums, deep chords and a long, patient groove", 121, "dorian",  # noqa: E501
        [[0, 0, 3, 3], [0, 6, 3, 0], [0, 4, 0, 3]],
        {"kick": "Minimal Kick 10", "snare": "909 Rim", "hat": "Industrial Shaker",
         "open": "909 OH", "perc": "808 Conga"},
        {"kick": "X...X...X...X...", "snare": "......x...x.....", "hat": "xoxoxxoxxoxoxxox",
         "open": "..x...x...x...x.", "perc": "x..xo.x..xo.x.o.x..xo.xx.xo.xxo."},
        {"hat": "xoxoxxoxxoxoxxox", "perc": "x..xo.x..xo.x.o."},
        "tresillo", "Fruity DX10: E.Bass", "stab", "Sytrus: Rhodes", "Sytrus: Mallet", 0.35,
        seventh=True, swing=0.08, chord_fx=["Fruity Delay 3: Ping pong", "reverb"],
    ),
    Genre(
        "rnb", "R&B", "Slow, close and late: rich chords and a deep, round bass", 72, "major",
        [[3, 2, 1, 4], [1, 4, 0, 5], [3, 4, 2, 5]],
        {"kick": "808 Kick", "snare": "Linn Snare", "hat": "Linn CH", "open": "Linn OH",
         "perc": "Linn Tamb"},
        {"kick": "X......x..X.....X..x...x..X.....", "snare": "....X.......X...",
         "hat": "x.xxx.x.x.xxx.xo", "open": "......................x.........",
         "perc": "...o......o....o"},
        {"hat": "x.x.x.x.x.x.x.xo", "snare": "....X.......X..."},
        "walk", "Fruity DX10: E.Bass", "held", "FL Keys: ePiano", "Sytrus: Smooth", 0.4,
        seventh=True, swing=0.18, chord_fx=["chorus", "reverb"],
    ),
    Genre(
        "disco", "Disco", "Octave bass, bright strings and a hat that lifts every beat", 117, "minor",  # noqa: E501
        [[0, 3, 6, 2], [5, 6, 0, 0], [0, 5, 3, 4]],
        {"kick": "707 Kick", "snare": "Linn Snare", "hat": "Linn CH", "open": "707 OH",
         "perc": "Linn Conga"},
        {"kick": "X...X...X...X...", "snare": "....X.......X...", "hat": "xoxxxoxxxoxxxoxx",
         "open": "..X...X...X...X.", "perc": "..o..oo...o.oo.."},
        {"kick": "X...X...X...X...", "hat": "xoxxxoxxxoxxxoxx"},
        "octaves", "Fruity DX10: Chunky Bass", "stab", "Sytrus: Rhodes", "Sytrus: Classic", 0.5,
        seventh=True,
    ),
    Genre(
        "dubstep", "Dubstep", "Half time, a wide snare on three and a bass that talks", 140, "phrygian",  # noqa: E501
        [[0, 0, 1, 0], [0, 5, 0, 1]],
        {"kick": "Grv Kick 12", "snare": "Ambass Snare", "hat": "909 CH 2", "open": "909 OH",
         "perc": "909 Rim"},
        {"kick": "X.........x.....X.....x.........", "snare": "........X.......",
         "hat": "..x..x..x..x..xx", "open": "......................x.........",
         "perc": "...o.......o..o...o........o...."},
        {"hat": "..x...x...x...x.", "snare": "........X......."},
        "reese", "Sytrus: Detuned saw", "held", "Sytrus: Atmosphere", "Sytrus: Dark heaven", 0.35,
        chord_fx=["Fruity Delay 3: Ping pong", "reverb"],
    ),
    Genre(
        "cinematic", "Cinematic", "Low drums, slow strings and a theme that keeps growing", 88, "minor",  # noqa: E501
        [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 4]],
        {"kick": "Alma Kick", "snare": "909 Tom", "hat": "Industrial Shaker", "open": "909 Ride",
         "perc": "707 Tom"},
        {"kick": "X.....x.X.......X.....x.X...x...", "snare": "............X...............X.x.",
         "hat": "x.oox.oox.oox.oo", "open": "X...............................",
         "perc": "..xo..x...xo..xx..xo..x...xoxxxx"},
        {"hat": "x.oox.oox.oox.oo", "perc": "......x.......x."},
        "reese", "Sytrus: Sub bass", "held", "Sytrus: Atmosphere", "Sytrus: Grand piano", 0.3,
        chord_fx=["reverb"],
    ),
]  # fmt: skip
BY_ID = {g.id: g for g in GENRES}
# a tempo by itself only ever suggests one of the first thirteen: the others are asked for by name
BY_TEMPO = {i: g for i, g in BY_ID.items() if i not in scores.NEAREST}


def listing() -> list[dict[str, Any]]:
    return [
        {
            "id": g.id,
            "name": g.name,
            "about": g.about,
            "tempo": g.tempo,
            "scale": g.scale,
            "songs": [
                {
                    "name": s.name,
                    "about": s.about,
                    "tempo": s.tempo,
                    "key": s.key_name,
                    "bars": s.length,
                }
                for s in scores.of(g.id)
            ],
        }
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


@cache
def unstacked(sound: str) -> dict[str, dict[str, float]]:
    """A sound that plays a whole chord on every key, told to play the keys it is given: what is
    written here has its chords in it already, and a chord on each note of a chord is mud."""
    plugin, _, name = sound.partition(": ")
    for p in suite.plugins():
        if p["name"] == plugin and any(
            s["name"] == name and s["v"].get("chord") for s in p["presets"]
        ):
            return {"knobs": {"chord": 0.0}}
    return {}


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
    "garage": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.3, "Club"),
    "jersey": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.45, "Loud"),
    "phonk": ("808, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Very Loud"),
    "afrohouse": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.45, "Club"),
    "rnb": ("Bass, Clear", "Chords, Warm", "Lead, In Front", 0.0, "Warm and Soft"),
    "disco": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.25, "Finished"),
    "dubstep": ("Bass, Clear", "Chords, Behind", "Lead, In Front", 0.0, "Heavy Low End"),
    "cinematic": ("Bass, Clear", "Chords, Warm", "Lead, In Front", 0.0, "Open"),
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
    # not measured yet: where `sits` puts the sounds of kits.GENRES
    "garage": (0.78, 0.72, 0.9),
    "jersey": (0.78, 0.74, 0.9),
    "phonk": (0.68, 0.85, 0.88),
    "afrohouse": (0.7, 0.85, 0.9),
    "rnb": (0.7, 0.86, 0.88),
    "disco": (0.8, 0.72, 0.92),
    "dubstep": (0.7, 0.8, 0.88),
    "cinematic": (0.72, 0.85, 0.9),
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
        "afrobeats": 6.0, "amapiano": 8.0, "garage": 8.0, "jersey": 8.0, "phonk": 7.5,
        "afrohouse": 8.0, "rnb": 5.5, "disco": 7.5, "dubstep": 7.0, "cinematic": 5.0,
}  # fmt: skip


def mixed(
    genre: str, ch: dict[str, str], used: dict[int, int], more: float = 0.0
) -> list[dict[str, Any]]:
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
            "knobs": {"push": round(max(0.0, min(1.0, (PUSH[genre] + more) / 18)), 3)},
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


# ── what a written song has besides ────────────────────────────────────────

# channel -> (its part, what `voices` calls it, colour, pan)
MORE: dict[str, tuple[str, str, str, float]] = {
    "Pad": ("pad", "pad", COLOR["pad"], 0.0),
    "Arp": ("arp", "arp", "#5fd0ff", 0.2),
    "Counter melody": ("counter", "strings", "#ffb36b", -0.18),
    "Riser": ("riser", "riser", "#ff6370", 0.0),
    "Impact": ("impact", "impact", "#ff8f8f", 0.0),
    "Crash": ("crash", "", "#e8f04f", 0.0),
}
CALM = ("lofi", "boombap", "rnb")  # no risers or impacts: a drum fill says enough
MORE_OF = {name: part for name, (part, *_) in MORE.items()}
# how the last beats before a new section go: the end of a two-bar beat
ENDS: dict[str, dict[str, str]] = {
    "": {"kick": "........", "snare": "x.x.xxXX"},
    "trap": {"kick": "X.......", "snare": "X..xX.XX", "hat": "xxx....."},
    "drill": {"kick": "X..X....", "snare": "..X..XXX", "hat": "x..x...."},
    "house": {"kick": "X...X...", "snare": "X..x.xXX", "open": "..X....."},
    "techno": {"kick": "X.......", "perc": "x.xxXxXX", "hat": "xxxx...."},
    "dnb": {"kick": "X..X....", "snare": "..X.X.XX"},
    "lofi": {"kick": "X.......", "snare": "X..o..xo", "hat": "x.o....."},
    "boombap": {"kick": "X.X.....", "snare": "X..xo.Xx", "hat": "x.x....."},
    "synthwave": {"kick": "X...X...", "snare": "X.x.xxXX", "perc": "..x.x.XX"},
    "reggaeton": {"kick": "X.......", "snare": "...X.XXX", "perc": "o.xx.x.x"},
    "afrobeats": {"kick": "X..x....", "snare": "...X..XX", "perc": "xoxxX.Xx"},
    "amapiano": {"kick": "X.......", "snare": "x..x.x..", "perc": "xoxxXoXX"},
    "garage": {"kick": "X......X", "snare": "..x.X.xX", "open": "..x....."},
    "jersey": {"kick": "X..X..X.", "snare": "x.xxxXXX", "open": "........"},
    "phonk": {"kick": "X..X....", "snare": "X.xxX.XX", "perc": "xxx.xxxx"},
    "afrohouse": {"kick": "X...X...", "snare": "......x.", "perc": "xoXxoXxX"},
    "rnb": {"kick": "X.......", "snare": "X..o.oxX", "hat": "x.x....."},
    "disco": {"kick": "X...X...", "snare": "X.xxxxXX", "perc": "o.xxo.xx"},
    "dubstep": {"kick": "X.......", "snare": "X..x..XX", "hat": "xx......"},
    "cinematic": {"kick": "X...X.XX", "snare": "....X.XX", "perc": "xoxxxxXX"},
}


def over(
    s: scores.Score, part: str, prog: list[Chord], scale: list[int], root: int
) -> list[list[Any]]:
    """A part of a written song, over other chords."""
    pcs = {(root + x) % 12 for x in scale}
    late = s.swing
    turn = [(c.root, c.tones) for c in prog]
    return [
        [at + (late if at % 2 == 1 else 0), long, note, hard]
        for at, long, note, hard in scores.fitted(s, part, turn, pcs)
    ]


def _balance(
    edits: list[dict[str, Any]], s: scores.Score, ch: dict[str, str]
) -> list[dict[str, Any]]:
    """Every part as loud as it was measured to need: on its channel, and what doesn't fit there on
    its mixer fader (0.8 is no change, all the way up is 5.6 dB)."""
    out: list[dict[str, Any]] = []
    parts = {i: p for p, i in ch.items()}
    for e in edits:
        part = parts.get(str(e.get("index")), "") if e["do"] == "instrument" else ""
        if part not in s.mix:
            continue
        now = math.expm1(2.4 * e["volume"]) * 10 ** (s.mix[part] / 20)
        e["volume"] = round(max(0.1, min(1.0, math.log1p(now) / 2.4)), 3)
        rest = now / math.expm1(2.4 * e["volume"])
        if rest > 1.02:
            fader = min(1.0, math.log1p(rest * math.expm1(2.4)) / 3)
            out.append({"do": "strip", "insert": int(ch[part]) + 1, "volume": round(fader, 3)})
    return out


def sits(part: str, sound: str) -> float:
    """The volume that puts a sound where its part belongs."""
    from fruitylang.studio import voices

    group = {"808": "808", "Log Drums": "log"}.get(voices.group_of(sound), "bass")
    return voices.level({"bass": group, "counter": "strings"}.get(part, part), sound)


def _drum(s: scores.Score, genre: str, part: str) -> str:
    """The sample of a written song's drum: of its own kit, or of the genre's."""
    return str(kits.piece(genre, "ride" if part == "crash" else part, s.kit,
                          s.pieces.get(part, "")))  # fmt: skip


def own_effects(
    s: scores.Score, ch: dict[str, str], edits: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The effects a written song has besides its genre's: after those on a part, and before the
    limiter on the master, which moves on to make room."""
    used: dict[int, int] = {}
    for e in edits:
        if e["do"] == "effect":
            used[e["insert"]] = max(used.get(e["insert"], 0), e["slot"] + 1)
    out: list[dict[str, Any]] = []
    lid = next(e for e in reversed(edits) if e["do"] == "effect" and e["insert"] == 0)
    for part, name, mix in s.fx:
        if part != "master" and part not in ch:
            continue
        insert = 0 if part == "master" else int(ch[part]) + 1
        slot = used.get(insert, 0)
        used[insert] = slot + 1
        e: dict[str, Any] = {"do": "effect", "insert": insert, "slot": slot, "effect": name,
                             "mix": mix}  # fmt: skip
        if name.startswith(("Halo", "Boomerang")):
            e["knobs"] = {"mix": 1.0}
        if part == "master":
            e["slot"], lid["slot"] = lid["slot"], slot
        out.append(e)
    edits.remove(lid)  # said last as well, so that whoever reads the master finds it at the end
    return [*out, lid]


def _more(s: scores.Score, genre: str, first: int) -> list[dict[str, Any]]:
    """The channels a written song has besides the eight every genre has."""
    out: list[dict[str, Any]] = []
    some = list(MORE.items())[: 3 if genre in CALM else None]
    for i, (name, (part, _, color, pan)) in enumerate(some, first):
        if part == "crash":
            sound, volume = _drum(s, genre, "crash"), 0.42
        else:
            full = s.sounds.get(part) or f"The LangLibrary: {name}"
            sound, volume = str(catalog.sound(full)), sits(part, full)
        out += [
            {"do": "instrument", "index": i, "name": name, "sound": sound, "color": color,
             "insert": i + 1, "volume": volume, "pan": pan},
            {"do": "strip", "insert": i + 1, "color": color, "name": name},
        ]  # fmt: skip
    return out


def _around(ch: dict[str, str], genre: str) -> list[dict[str, Any]]:
    """Their mix: out of the way of the hook, in the same room, and back for the kick."""
    _, echo, hall, _ = MIX[genre]
    behind, back = "Paring: " + MIXED[genre][1], MIXED[genre][3]
    pump = [("Breather: Classic Pump", back)] if back else []
    chain: dict[str, list[tuple[str, float]]] = {
        "pad": [(behind, 1.0), ("reverb", hall), *pump],
        "arp": [(behind, 1.0), ("Boomerang: Dotted Eighth", echo), ("reverb", hall * 0.8), *pump],
        "counter": [(behind, 1.0), ("reverb", hall)],
        "riser": [(behind, 1.0), ("reverb", hall)],
        "impact": [("reverb", hall * 0.7)],
        "crash": [("Paring: Hats, Clean", 1.0), ("reverb", hall * 0.6)],
    }
    return [
        {"do": "effect", "insert": int(ch[part]) + 1, "slot": slot, "effect": fx, "mix": mix,
         **({"knobs": {"mix": 1.0}} if fx.startswith("Boomerang") else {})}
        for part, some in chain.items() if part in ch
        for slot, (fx, mix) in enumerate(some)
    ]  # fmt: skip


def _written(s: scores.Score, ch: dict[str, str], by: int, rnd: random.Random
             ) -> list[dict[str, Any]]:  # fmt: skip
    """The tunes of a score as patterns, `by` semitones from where it was written."""
    names = {"bass": "Bass", "bass2": "Bass 2", "chords": "Chords", "pad": "Pad", "lead": "Hook",
             "lead2": "Hook, answer", "arp": "Arp", "counter": "Second voice"}  # fmt: skip
    colors = {part: color for part, _, color, _ in MORE.values()} | COLOR
    out: list[dict[str, Any]] = []
    for what, name in names.items():
        if not s.notes.get(what):
            continue
        part, late = what.rstrip("2"), s.swing
        roll = [
            [at + (late if at % 2 == 1 else 0), long - (late if at % 2 == 1 and long < 1.5 else 0),
             note + by, max(1, min(127, hard + rnd.randint(-4, 4)))]
            for at, long, note, hard in s.notes[what]
        ]  # fmt: skip
        out.append({"do": "pattern", "id": what, "name": name, "color": colors[part],
                    "bars": s.bars[what], "roll": {ch[part]: roll}})  # fmt: skip
    if "crash" not in ch:
        return out
    return [
        *out,
        {"do": "pattern", "id": "crash", "name": "Impact", "color": colors["crash"], "bars": 2,
         "rows": {ch["crash"]: "X" + "." * 31}, "roll": {ch["impact"]: [[0, 8, 60, 100]]}},
        {"do": "pattern", "id": "riser", "name": "Riser", "color": colors["riser"], "bars": 4,
         "roll": {ch["riser"]: [[0, 63.5, 60, 100]]}},
    ]  # fmt: skip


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
    score: str = "",
    plain: bool = False,
) -> list[dict[str, Any]]:
    """A whole song as edits for a blank project, a new one each time (`fresh`), or one of the
    genre's written ones (scores.py), `score` by its name. With `chords`, or `plain`, or for FL's
    own synths, it's made up here.

    `key` ("A minor"), `tempo` and `chords` (names, one per bar, up to 16) carry another song's
    harmony into this genre; without them they're chosen here. `avoid` names the arrangement
    that came out last time.
    """
    from fruitylang.studio import fresh
    from fruitylang.studio.edits import row_cells

    if genre not in BY_ID:
        raise ValueError(f"no genre '{genre}'. There's {', '.join(BY_ID)}")
    g = BY_ID[genre]
    rnd = random.Random(seed)
    tone, mode = (rnd.randint(*g.key_range), None) if key is None else parse_key(key)
    written = None
    if ours() and not chords and not plain:
        written = next((s for s in scores.of(genre) if s.name == score), None)
        written = written or fresh.song(genre, rnd, again=seed is not None)
        if key is None:  # around where it was written, so its sounds stay in their best range
            tone = (written.root + rnd.choice((-2, -1, 0, 0, 0, 1, 2))) % 12
            mode = written.key.split()[1]
    mode = mode or g.scale
    scale, root = SCALES[mode], 48 + tone
    if chords:
        prog = [parse_chord(c) for c in chords[:16]]
    else:
        prog = [diatonic(scale, root, d, g.seventh) for d in rnd.choice(g.progression)]
    if len(prog) < 4:
        prog = (prog * 4)[:4]
    bpm = tempo or (written.tempo if written else g.tempo)
    found = samples()
    made = written.name if written and written.like else ""
    name = name or made or f"{g.name} {KEYS[tone]} {mode}"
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
        hit = _drum(written, genre, part) if written else str(drum(part, genre, found))
        edits.append(
            {"do": "instrument", "index": i, "name": part.title() if part != "open" else "Open hat",
             "sound": hit, "color": COLOR[part],
             "insert": i + 1, "volume": fader(part, hit, levels[part]), "pan": PANS.get(part, 0.0),
             "cut": part in ("open",)}
        )  # fmt: skip
    tonal = [(x, x.title(), tune(genre, x)) for x in ("bass", "chords", "lead")]
    if written:
        tonal = [(x, x.title(), written.sounds[x]) for x, _, _ in tonal]
        levels |= {x: sits(x, sound) for x, _, sound in tonal}
    for part, label, sound in tonal:
        i = len(parts)
        parts.append(part)
        edits.append(
            {"do": "instrument", "index": i, "name": label, "sound": str(catalog.sound(sound)),
             "color": COLOR[part], "insert": i + 1, "volume": levels[part], "cut": part == "bass",
             **(unstacked(sound) if part == "chords" else {})}
        )  # fmt: skip
    if written:
        extra = _more(written, genre, len(parts))
        edits += extra
        parts += [str(MORE_OF[e["name"]]) for e in extra if e["do"] == "instrument"]
    ch = {p: str(i) for i, p in enumerate(parts)}

    # mix
    for part in parts[:8]:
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
        push = written.mix.get("master", 0.0) if written else 0.0
        edits += mixed(genre, ch, free, push)
    else:
        edits += [
            {"do": "effect", "insert": 0, "slot": 0, "effect": "Fruity Soft Clipper"},
            {"do": "effect", "insert": 0, "slot": 1, "effect": "limiter"},
        ]

    if written:
        edits += _around(ch, genre) + _balance(edits, written, ch)
        edits += own_effects(written, ch, edits)

    # patterns
    beat, light = (written.beat, written.light) if written else (g.beat, g.light)
    swing = written.swing if written else g.swing

    def drums(pid: str, label: str, beat: dict[str, str], color: str, bars: int = 2) -> None:
        e: dict[str, Any] = {"do": "pattern", "id": pid, "name": label, "color": color,
                             "bars": bars}  # fmt: skip
        cells = {ch[p]: row_cells(row, bars * 16) for p, row in beat.items()}
        for c in cells.values():  # a little human
            c[:] = [max(1, min(127, v + rnd.randint(-7, 7))) if v else 0 for v in c]
        if swing:
            e["roll"] = {k: swung(v, swing) for k, v in cells.items()}
        else:
            e["rows"] = cells
        edits.append(e)

    drums("beat", "Beat", beat, COLOR["kick"])
    drums("light", "Light beat", light, COLOR["hat"])
    fill = {p: row_cells(r, 32) for p, r in beat.items()}
    ends = ENDS.get(genre, ENDS[""]) if written else ENDS[""]
    for p, end in ends.items():
        fill[p] = fill[p][: 32 - len(end)] + row_cells(end, len(end))
    e: dict[str, Any] = {"do": "pattern", "id": "fill", "name": "Fill", "color": COLOR["perc"],
                         "bars": 2}  # fmt: skip
    if swing:
        e["roll"] = {ch[p]: swung(r, swing) for p, r in fill.items()}
    else:
        e["rows"] = {ch[p]: r for p, r in fill.items()}
    edits.append(e)
    if written:
        by = scores.moved(written, key, tone, mode != "major")
        edits += _written(written, ch, by, rnd)
    else:
        like = None if plain or not ours() else rnd.choice(scores.of(genre))
        for part, notes in (
            (x, over(like, x, prog, scale, root)) for x in ("bass", "chords", "lead")
        ) if like else (
            ("bass", play_bass(g, prog)),
            ("chords", play_chords(g, prog)),
            ("lead", play_lead(g, scale, root, prog, rnd)),
        ):  # fmt: skip
            edits.append({"do": "pattern", "id": part, "name": part.title(), "color": COLOR[part],
                          "bars": len(prog), "roll": {ch[part]: notes}})  # fmt: skip

    e = {"do": "arrange", "seed": rnd.randrange(1 << 30), "avoid": avoid}
    if written and not written.like:
        e |= {"form": written.name, "exact": True}
    edits += [e, {"do": "arrange", "how": "keep"}]
    return effects(edits)
