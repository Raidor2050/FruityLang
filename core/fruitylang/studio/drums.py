"""Ready drum patterns: pick one and every drum gets its own new track on the playlist.

The rows are 16 or 32 steps, a shorter one repeats: ``x`` a hit, ``X`` an accent, ``o`` a soft one,
``r`` two quick hits in one step and ``t`` three (hat rolls). All written for FruityLang.
"""

from __future__ import annotations

import re
import time
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.studio import genres, kits, model, scores
from fruitylang.studio.edits import new_id
from fruitylang.studio.record import free_insert
from fruitylang.studio.roles import role

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

Hits = list[tuple[float, int]]  # (step, velocity)

VEL = {"o": 62, "x": 98, "X": 118}
ROLLS = {"r": (92, 74), "t": (94, 70, 82)}  # how loud each of the quick hits is
PIECE = 8  # bars per clip, so a part of a long run is easy to take out
MAX_LANES = 500  # FL's playlist has this many tracks

# drums beyond a genre's own five: name, FL's sample, colour, level, pan, folder when it's missing
MORE: dict[str, tuple[str, str, str, float, float, str]] = {
    "clap": ("Clap", "909 Clap", "#4ff0b8", 0.62, 0.0, "Percussion"),
    "ride": ("Ride", "909 Ride", "#a6f04f", 0.36, 0.16, "Cymbals"),
    "tom": ("Tom", "909 Tom", "#a98bff", 0.6, -0.1, "Toms"),
    "shaker": ("Shaker", "Industrial Shaker", "#ff7ad9", 0.4, 0.22, "Percussion"),
    "rim": ("Rim", "909 Rim", "#8cb8ff", 0.5, -0.2, "Snares"),
    "conga": ("Conga", "808 Conga", "#ffb35c", 0.5, 0.2, "Percussion"),
    "clave": ("Clave", "Grv Clav 01", "#8cb8ff", 0.44, -0.24, "Percussion"),
}
ORDER = ["kick", "snare", "clap", "rim", "hat", "open", "ride", "shaker", "perc", "conga", "clave",
         "tom"]  # fmt: skip
# what a drum is called, by the sample a genre uses for it
CALLED = [("Clave", r"\bclav"), ("Snare", r"snare"), ("Clap", r"clap"), ("Rim", r"\brim"),
          ("Shaker", r"shaker"),
          ("Ride", r"\bride"), ("Cowbell", r"cowbell"), ("Tambourine", r"\btamb"),
          ("Conga", r"conga"), ("Tom", r"\btom")]  # fmt: skip
LABEL = {"kick": "Kick", "snare": "Snare", "hat": "Hats", "open": "Open hat",
         "perc": "Percussion"}  # fmt: skip
# which of a song's own drums can play a part, the best first
OWN = {
    "kick": ("kick",), "snare": ("snare", "clap"), "clap": ("clap", "snare"),
    "rim": ("perc", "snare"), "hat": ("hat",), "open": ("openhat", "cymbal"),
    "ride": ("cymbal", "openhat"), "shaker": ("perc", "hat"), "perc": ("perc",),
    "conga": ("tom", "perc"), "clave": ("perc",), "tom": ("tom",),
}  # fmt: skip

FOUR = "X...X...X...X..."
BACK = "....X.......X..."  # the backbeat: 2 and 4
HALF = "........X......."  # half time: 3
OFF = "..x...x...x...x."
EIGHTHS = "x.x.x.x.x.x.x.x."

PATTERNS: dict[str, list[tuple[str, dict[str, str]]]] = {
    "trap": [
        ("Rolling hats", {
            "kick": "X.....x...X.....X..x......X.....", "snare": HALF,
            "hat": "x.x.x.r.x.x.r.x.x.x.x.x.xrx.x.tx", "open": "..............x................."}),
        ("Straight bounce", {
            "kick": "X..x..x...X..x..", "snare": HALF, "hat": "x.x.x.x.x.x.x.xr",
            "open": "......o.........", "perc": "...........o...o"}),
        ("Triplet flow", {
            "kick": "X......x..X.....", "snare": HALF, "hat": "x..x..x.x..x..t.",
            "perc": "....o......o...."}),
        ("Stutter kick", {
            "kick": "X.xX......X.x...X.xX....x.X.....", "snare": HALF,
            "rim": "......o.......o.", "hat": "x.x.r.x.x.x.x.t."}),
        ("Wide open", {
            "kick": "X.........X.....X.....x.........", "snare": HALF,
            "hat": "x...x...x...x.r.", "open": "..x............."}),
        ("Hats and snare", {
            "snare": "........X.............o.X......o", "hat": "x.x.x.x.x.r.x.x.",
            "perc": "..o...o.....o..."}),
    ],
    "drill": [
        ("Sliding snare", {
            "kick": "X.....X.........X...X.....x.....", "snare": "........X.............X.........",
            "hat": "x..x..x.x..x..x.x..x..x.x.r.x.x.", "open": "..............................x.",
            "perc": "......o.............o..........."}),
        ("Late four", {
            "kick": "X..x......X.....X.....x...X.....", "snare": "........X...................X...",
            "hat": "x..x..x.x..x..x.", "perc": "....o.........o."}),
        ("Skipping hats", {
            "kick": "X.....x...x.....", "snare": HALF, "hat": "x..x..r.x..x..xr",
            "perc": "...o......o....."}),
        ("Rim talk", {
            "kick": "X.....X.....x...", "snare": HALF, "rim": "..x..o..x..o..x.",
            "hat": "x..x..x.x..x..x."}),
        ("Stripped", {
            "kick": "X.........X.....X...x...........", "snare": "........X...................X...",
            "hat": "x.....x.x.....x."}),
        ("Hats and snare", {
            "snare": "........X.............X.........", "hat": "x..x..x.x..x..t.",
            "rim": "......o......o.."}),
    ],
    "house": [
        ("Four on the floor", {
            "kick": FOUR, "snare": BACK, "hat": "x.o.x.o.x.o.x.oo", "open": OFF}),
        ("Shaker groove", {
            "kick": FOUR, "snare": BACK, "open": OFF, "shaker": "o.xoo.xoo.xoo.xo"}),
        ("Deep and loose", {
            "kick": "X...X...X...X..o", "snare": "....x.......x...", "rim": "...o..o...x...o.",
            "hat": "..x...x...x...xo"}),
        ("Two step", {
            "kick": "X.........X.....X......x..X.....", "snare": BACK,
            "hat": "x.xo.xx.x.xo.xxo", "rim": ".......o..o....."}),
        ("Ride lift", {
            "kick": FOUR, "snare": BACK, "ride": EIGHTHS, "open": OFF}),
        ("Tops only", {
            "hat": "xoxoxoxoxoxoxoxo", "open": OFF, "conga": "...x..x....x..x."}),
    ],
    "trance": [
        ("Driving", {
            "kick": FOUR, "snare": BACK, "hat": "x.oxx.oxx.oxx.ox", "open": "..X...X...X...X."}),
        ("Off the beat", {"kick": FOUR, "open": "..X...X...X...X.", "snare": BACK}),
        ("Ride it out", {"kick": FOUR, "snare": BACK, "ride": "x.xxx.xxx.xxx.xx", "open": OFF}),
        ("Sixteenths", {
            "kick": FOUR, "hat": "XoxoXoxoXoxoXoxo", "clap": BACK,
            "tom": "..............x................."}),
        ("Build up", {
            "kick": "X...X...X...X...X...X...........", "snare": "x...x...x...x...x.x.x.x.xxxxrrrr",
            "hat": OFF}),
        ("Breakdown tops", {
            "hat": OFF, "ride": "x.......x.......", "shaker": "o.o.o.o.o.o.o.oo"}),
    ],
    "techno": [
        ("Warehouse", {
            "kick": FOUR, "hat": "xoxoxoxoxoxoxoxo", "open": OFF, "perc": "...x..x....x..x."}),
        ("Rolling toms", {
            "kick": FOUR, "tom": "..x..x.o..x..x.o", "open": OFF, "snare": "............o..."}),
        ("Hypnotic", {
            "kick": FOUR, "perc": "x..x..x..x..x..x..x..x..x..x..x.", "hat": OFF}),
        ("Clap on two", {
            "kick": FOUR, "clap": BACK, "hat": "x.x.x.x.x.x.x.xo", "ride": OFF}),
        ("Broken", {
            "kick": "X..X..X...X..X..", "snare": BACK, "hat": "x.xxx.xxx.xxx.xx",
            "open": "......x........."}),
        ("No kick", {"hat": "xoxoxoxoxoxoxoxo", "ride": OFF, "perc": "...x..x....x..x."}),
    ],
    "dnb": [
        ("Two step", {
            "kick": "X.........X.....", "snare": BACK, "hat": "x.x.x.x.x.x.x.x.",
            "open": "x..............."}),
        ("Rolling", {
            "kick": "X.....x...X.....X..x......X.....", "snare": "....X..o....X..o....X..o.o..X...",
            "hat": "x.xxx.x.x.xxx.x."}),
        ("Half time", {
            "kick": "X.....x.........X..x............", "snare": HALF, "hat": "x.x.x.x.x.x.x.xx",
            "perc": "..o...o...o...o."}),
        ("Stepper", {
            "kick": FOUR, "snare": BACK, "hat": "..x...x...x...xx", "perc": "...x..x....x..x."}),
        ("Shuffled", {
            "kick": "X..x......x.....X.........x..x..", "snare": "....X....o..X.......X..o.o..X..o",
            "hat": EIGHTHS, "shaker": "o.oxo.oxo.oxo.ox"}),
        ("Tops only", {
            "hat": "x.xxx.xxx.xxx.xx", "open": "x...............", "perc": "..o...o...o...o."}),
    ],
    "lofi": [
        ("Dusty", {
            "kick": "X......x..X.....", "snare": BACK, "hat": "x.o.x.o.x.o.x.oo",
            "open": "..............o."}),
        ("Lazy kick", {
            "kick": "X.....x..x......", "snare": BACK, "hat": "x.x.x.x.x.x.x.x.",
            "perc": "...o.......o...."}),
        ("Half asleep", {
            "kick": "X.........x.....", "snare": "....x.......x...", "hat": "x...x...x...x..."}),
        ("Soft brushes", {
            "kick": "x.......x.......", "snare": "....x..o....x.oo", "hat": "xoxoxoxoxoxoxoxo"}),
        ("Shaker walk", {
            "kick": "X......xx.......", "snare": BACK, "shaker": "o.xoo.xoo.xoo.xo"}),
        ("Just tops", {
            "hat": "x.o.x.o.x.o.x.oo", "perc": "....o.......o..o", "open": "......o........."}),
    ],
    "boombap": [
        ("Head nod", {
            "kick": "X......X..x.....X..x..X.........", "snare": "....X.......X..o",
            "hat": "x.x.x.x.x.x.x.xo", "open": "..............................x."}),
        ("Double kick", {
            "kick": "X.x.......x.....X.x....x..x.....", "snare": BACK, "hat": EIGHTHS}),
        ("Straight up", {
            "kick": "X.......X.x.....", "snare": BACK, "hat": EIGHTHS,
            "perc": "....o.......o..."}),
        ("Ghost snare", {
            "kick": "X.....x...x.....", "snare": "....X..o.o..X..o", "hat": "x.xox.x.x.xox.x."}),
        ("Loose hat", {
            "kick": "X......x..x.....X.....x.x.......", "snare": BACK, "hat": "x.x.x...x.x.x.x.",
            "open": "......x........."}),
        ("No kick", {
            "snare": "....X.......X..o", "hat": EIGHTHS, "perc": "....o.......o..."}),
    ],
    "futurebass": [
        ("Big drop", {
            "kick": "X.....x...x.....X.....x...x...x.", "snare": HALF, "hat": "x.x.x.x.x.x.xxxx",
            "open": "....x.......x...", "perc": ".......o........"}),
        ("Half time", {
            "kick": "X.....x.........X.....x...x.....", "snare": HALF, "clap": "........x.......",
            "hat": "x.x.x.x.x.x.x.r."}),
        ("Hat rolls", {
            "kick": "X..x......x.....", "snare": HALF, "hat": "x.x.r.x.x.r.x.t."}),
        ("Skippy", {
            "kick": "X.....X...x..x..", "snare": HALF, "hat": "x..xx..xx..xx.xx",
            "shaker": "..x...x...x...x."}),
        ("Snare build", {
            "snare": "x...x...x...x...x.x.x.x.xxxxrrrr", "hat": "x.x.x.x.x.x.x.x.",
            "kick": "X...X...X...X..................."}),
        ("Light tops", {"clap": HALF, "hat": EIGHTHS, "rim": "...o......o....."}),
    ],
    "synthwave": [
        ("Night drive", {
            "kick": FOUR, "snare": BACK, "hat": EIGHTHS, "open": "..............x."}),
        ("Big snare", {"kick": "X.......X.X.....", "snare": BACK, "hat": "x.x.x.x.x.x.x.x."}),
        ("Tom fill", {
            "kick": FOUR, "snare": BACK, "hat": "x.x.x.x.x.x.x.x.x.x.x.x.........",
            "tom": "........................x.xxx.xx"}),
        ("Sixteenth hats", {
            "kick": "X.....X.X.......", "snare": BACK, "hat": "XoxoXoxoXoxoXoxo",
            "clap": "............x..."}),
        ("Half time", {
            "kick": "X.........X.....", "snare": HALF, "hat": "x...x...x...x...",
            "tom": "..............x."}),
        ("Kick and hats", {"kick": FOUR, "hat": OFF}),
    ],
    "reggaeton": [
        ("Dembow", {
            "kick": FOUR, "snare": "...X..X....X..X.", "hat": EIGHTHS, "open": "..............o."}),
        ("Dembow and clave", {
            "kick": FOUR, "snare": "...X..X....X..X.", "clave": "o..o..o.o..o..o."}),
        ("Light dembow", {
            "kick": "X.......X.......", "rim": "...x..x....x..x.", "hat": "..o...o...o...o."}),
        ("Club", {
            "kick": FOUR, "snare": "...X..X....X..X.", "clap": "............x...",
            "hat": "xoxoxoxoxoxoxoxo", "open": OFF}),
        ("Tom answer", {
            "kick": FOUR, "snare": "...X..X....X..X....X..X.........",
            "tom": "...........................x.xx.", "hat": EIGHTHS}),
        ("No kick", {
            "snare": "...X..X....X..X.", "shaker": "o.xoo.xoo.xoo.xo"}),
    ],
    "afrobeats": [
        ("Syncopated", {
            "kick": "X..x..X...X.....", "snare": "...X..X.....X...", "hat": "x.ox.xo.x.ox.xo.",
            "perc": "..o..o.x..o..o.x"}),
        ("Three two clave", {
            "kick": "X.....x.X.....x.", "clave": "x..x..x...x.x...", "shaker": "x.oxx.oxx.oxx.ox"}),
        ("Slow groove", {
            "kick": "X.....x...x.....", "rim": "...x..x.....x...", "shaker": "xoxoxoxoxoxoxoxo",
            "conga": ".......x......xx"}),
        ("Party", {
            "kick": FOUR, "snare": "...X..X....X..X.", "hat": "..x...x...x...x.",
            "conga": "..o..o.x..o..o.x", "open": "..............o."}),
        ("Rolling conga", {
            "kick": "X..x....X..x....", "clap": "....x.......x...", "conga": "o.xoo.xxo.xoo.xx"}),
        ("Tops only", {
            "hat": "x.ox.xo.x.ox.xo.", "rim": "...x..x.....x...", "conga": "..o..o.x..o..o.x"}),
    ],
    "amapiano": [
        ("Log groove", {
            "kick": FOUR, "snare": "......x...x...x.", "hat": "xoxxxoxxxoxxxoxx",
            "perc": "..o....o..o....x"}),
        ("Shaker roll", {
            "kick": "X...X...X...X...", "shaker": "xoxoxxxoxoxoxxxx", "rim": "...x......x..x.."}),
        ("Laid back", {
            "kick": "X.......X.......", "snare": "......x.......x.", "hat": "x.xox.xox.xox.xo"}),
        ("Tom talk", {
            "kick": FOUR, "tom": "...x..x...x..x.....x..x...x.xx..", "shaker": "xoxxxoxxxoxxxoxx"}),
        ("Clap back", {
            "kick": FOUR, "clap": BACK, "hat": "xoxxxoxxxoxxxoxx", "open": "......o.......o."}),
        ("No kick", {
            "hat": "xoxxxoxxxoxxxoxx", "perc": "..o....o..o....x", "rim": "......x...x...x."}),
    ],
    "garage": [
        ("Two step", {
            "kick": "X.........X.....X......x..X.....", "clap": BACK, "hat": "..x..xx...x..xxo",
            "rim": ".......o.......o"}),
        ("Shuffled four", {
            "kick": FOUR, "clap": BACK, "hat": "xoxxxoxxxoxoxoxx", "open": OFF}),
        ("Skippy rims", {
            "kick": "X......X..X.....", "snare": BACK, "rim": "...o..o..o.o..oo",
            "hat": "x.x..xx.x.x..xx."}),
        ("Broken kick", {
            "kick": "X..x......X...x.X......X..x.....", "clap": BACK, "shaker": "x.oxx.oxx.oxx.ox",
            "open": "......x........."}),
        ("Tops only", {"hat": "..x..xx...x..xxo", "rim": "...o..o..o....o.", "clap": BACK}),
    ],
    "jersey": [
        ("Five kicks", {
            "kick": "X...X...X..X..X.", "clap": BACK, "hat": OFF}),
        ("Bounce", {
            "kick": "X...X...X..X..X.X...X.X.X..X..X.", "snare": "...x..x....x..x.",
            "hat": "x.x.x.x.x.x.x.x."}),
        ("Triplet kick", {
            "kick": "X...X...X.xX..XxX...X...X..X.xX.", "clap": "....x.......x..x",
            "shaker": "xoxoxoxoxoxoxoxo"}),
        ("Half the kicks", {
            "kick": "X..........X..X.", "clap": BACK, "hat": "..x...x...x..xx.", "perc": "...o..o....o...."}),  # noqa: E501
        ("Empty corner", {
            "kick": "X...X...X..X..X.", "perc": "..x.x...x.x.x...", "clap": "........X......."}),
    ],
    "phonk": [
        ("Drift", {
            "kick": "X..X..X.....X...", "clap": BACK, "hat": EIGHTHS, "perc": "x..x..x...x...x."}),
        ("Four and bells", {
            "kick": FOUR, "clap": BACK, "perc": "x.xx.xx.x.xx.x.x", "hat": OFF}),
        ("Slow tape", {
            "kick": "X......x..X.....", "snare": HALF, "hat": "x.x.x.r.x.x.x.t.",
            "perc": "......x.......x."}),
        ("Two bar bell", {
            "kick": "X..X......X.....X..X..X...X.....", "snare": BACK,
            "perc": "x..x..x.x..x..x.x..x..x.xx.xx.x.", "hat": "x.x.x.x.x.x.xxxx"}),
        ("Bells alone", {"perc": "x..x..x...x.x...", "hat": "..x...x...x...xr"}),
    ],
    "afrohouse": [
        ("Hand drums", {
            "kick": FOUR, "conga": "x..xo.x..xo.x.o.", "shaker": "xoxoxxoxxoxoxxox", "open": OFF}),
        ("Late clap", {
            "kick": FOUR, "clap": "............x..o", "rim": "...x..x...x..x..", "hat": "xxoxxxoxxxoxxxox"}),  # noqa: E501
        ("Tom circle", {
            "kick": FOUR, "tom": "..x..x....x..xx...x..x..x.x..x.x", "shaker": "x.oxx.oxx.oxx.ox"}),
        ("Six over four", {
            "kick": FOUR, "conga": "x..x..x..x..x..x..x..x..x..x..x.", "hat": "..x...x...x...xo"}),
        ("No kick", {
            "conga": "x.xo.xx.o.x.xoxo", "rim": "......x...x.....", "shaker": "xoxoxxoxxoxoxxox"}),
    ],
    "rnb": [
        ("Late night", {
            "kick": "X......x..X.....X..x...x..X.....", "snare": BACK, "hat": "x.xxx.x.x.xxx.xo"}),
        ("Snap and sub", {
            "kick": "X.....x..x......", "clap": BACK, "hat": "x.o.x.o.x.r.x.oo", "rim": "......o........o"}),  # noqa: E501
        ("Slow thirds", {
            "kick": "X.........x.x...", "snare": "....X.......X..o", "hat": "x..x..x.x..x..x."}),
        ("Swingbeat", {
            "kick": "X..x...x..X..x..", "snare": "....X..o.o..X...", "hat": "xoxxxoxoxoxxxoxo",
            "open": "......x........."}),
        ("Half time", {
            "kick": "X.....x...x....x", "clap": HALF, "hat": "x.x.x.x.x.x.x.t."}),
    ],
    "disco": [
        ("Mirror ball", {
            "kick": FOUR, "snare": BACK, "hat": "xoxxxoxxxoxxxoxx", "open": OFF}),
        ("Conga break", {
            "kick": FOUR, "conga": "x.xo.xx.x.xo.xxx", "open": OFF, "shaker": "xoxoxoxoxoxoxoxo"}),
        ("Tight and dry", {
            "kick": "X...X...X...X.x.", "clap": BACK, "hat": "xxoxxxoxxxoxxxox"}),
        ("Tom run", {
            "kick": FOUR, "snare": BACK, "open": OFF, "tom": "........................xxx.xxxx"}),
        ("Cowbell", {
            "kick": FOUR, "snare": BACK, "perc": "x.x.xx.xx.x.xx.x", "hat": EIGHTHS}),
    ],
    "dubstep": [
        ("Half step", {
            "kick": "X.........x.....", "snare": HALF, "hat": "..x..x..x..x..xx"}),
        ("Empty room", {
            "kick": "X...............X.....x.........", "snare": HALF, "rim": "...o.......o..o."}),
        ("Triplet hats", {
            "kick": "X..x............X.........x.....", "snare": HALF, "hat": "x..x..x..x..x.t."}),
        ("Heavy feet", {
            "kick": "X..X......X.....X.....X..X......", "snare": HALF, "clap": HALF,
            "hat": "x.x.x.x...x.x.x.", "open": "......x........."}),
        ("Before the drop", {
            "snare": "X.......X.......X...X...X.X.xxxx", "kick": "X.......X.......X...X...........",
            "hat": EIGHTHS}),
    ],
    "cinematic": [
        ("War drums", {
            "kick": "X.....x.X.......X.....x.X...x...", "tom": "..xo..x...xo..xx..xo..x...xoxxxx"}),
        ("Heartbeat", {"kick": "X..x............X..x............", "ride": "o.......o.......o.......o...o..."}),  # noqa: E501
        ("March", {
            "kick": "X.......X.......", "snare": "X..xX.xxX..xX.xxX..xX.xxX.xxXxxx",
            "ride": "X..............................."}),
        ("Ticking clock", {
            "rim": "x...o...x...o...", "hat": "x.o.x.o.x.o.x.o.", "kick": "X..............................."}),  # noqa: E501
        ("Toms rising", {
            "tom": "o...o...o.o.o.o.x.x.x.x.xxxxXXXX", "kick": "X...............X.......X...X..."}),
    ],
}  # fmt: skip


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower())


def bars_of(rows: dict[str, str]) -> int:
    return max(len(r) for r in rows.values()) // model.STEPS_PER_BAR


def hits(row: str, bars: int, swing: float = 0.0) -> Hits:
    """When a row's drum is hit, over all the pattern's bars. Swing delays the off 16ths."""
    out: Hits = []
    for i in range(bars * model.STEPS_PER_BAR):
        c = row[i % len(row)]
        at = i + (swing if i % 2 else 0.0)
        room = 1 - (swing if i % 2 else 0.0)
        if c in ROLLS:
            n = len(ROLLS[c])
            out += [(round(at + room * k / n, 3), v) for k, v in enumerate(ROLLS[c])]
        elif c in VEL:
            out.append((at, VEL[c]))
    return out


def fill(pat: model.Pattern, key: str, when: Hits) -> None:
    """Hits into a pattern: as steps for the channel rack, or as notes when they fall between."""
    if all(float(at).is_integer() for at, _ in when):
        row = [0] * pat.steps()
        for at, vel in when:
            row[int(at)] = vel
        pat.rows[key] = row
        return
    ends = [at for at, _ in when[1:]] + [float(pat.steps())]
    pat.roll[key] = [
        (at, round(max(0.05, min(1.0, end - at)), 3), model.ROOT, vel)
        for (at, vel), end in zip(when, ends, strict=True)
    ]


def _parts(rows: dict[str, str]) -> list[str]:
    return sorted(rows, key=ORDER.index)


@lru_cache(maxsize=1)
def _samples() -> dict[str, Path]:
    return genres.samples()


def sound(part: str, genre: str) -> Path:
    """The sample for this drum of a genre."""
    if part in MORE:
        name, folder = MORE[part][1], MORE[part][5]
        found = _samples().get(name.lower())
        found = found or next((p for p in _samples().values() if p.parent.name == folder), None)
        return found or kits.piece(genre, part)
    return genres.drum(part, genre, _samples())


def label(part: str, genre: str) -> str:
    if part in MORE:
        return MORE[part][0]
    name = genres.BY_ID[genre].kit[part].lower()
    return next((n for n, how in CALLED if re.search(how, name)), LABEL[part])


def _kit(genre: str) -> str:
    """Short, and without "bass" in it: a channel's name says what it is for."""
    return {"dnb": "DnB", "futurebass": "Future"}.get(genre, genres.BY_ID[genre].name)


def _look(part: str, genre: str) -> tuple[str, float, float]:
    """Colour, level and pan."""
    if part in MORE:
        return MORE[part][2:5]
    level = {**genres.LEVELS, **genres.MIX[genre][3]}[part]
    return genres.COLOR[part], level, genres.PANS.get(part, 0.0)


def listing(genre: str = "", studio: Studio | None = None, sounds: str = "kit") -> dict[str, Any]:
    """Every pattern of a genre, ready to draw and to hear."""
    genre = genre or (studio.project.genre if studio else "")
    genre = scores.near(genre, PATTERNS)
    rack = studio.rack() if studio and sounds == "song" else []
    own = {i: r.sound for i, r in enumerate(studio.project.rack)} if studio else {}
    swing = genres.BY_ID[genre].swing
    out: list[dict[str, Any]] = []
    for name, rows in PATTERNS[genre]:
        n = bars_of(rows)
        parts: list[dict[str, Any]] = []
        mine = _own(_parts(rows), rack)
        for part in _parts(rows):
            color, level, pan = _look(part, genre)
            try:
                path = str(sound(part, genre))
            except FileNotFoundError:
                path = ""  # it can still be drawn, and played by the song's own drums
            sample = own.get(mine.get(part, -1), "")
            path = sample if sample.lower().endswith((".wav", ".ogg", ".mp3", ".flac")) else path
            parts.append({"part": part, "name": label(part, genre), "color": color, "sound": path,
                          "volume": level, "pan": pan,
                          "hits": hits(rows[part], n, swing)})  # fmt: skip
        out.append({"id": f"{genre}-{_slug(name)}", "name": name, "bars": n, "parts": parts})
    return {
        "genre": genre,
        "genres": [{"id": g, "name": genres.BY_ID[g].name} for g in PATTERNS],
        "tempo": genres.BY_ID[genre].tempo,
        "patterns": out,
    }


def find(pid: str) -> tuple[str, str, dict[str, str]]:
    for genre, some in PATTERNS.items():
        for name, rows in some:
            if f"{genre}-{_slug(name)}" == pid:
                return genre, name, rows
    raise ValueError(f"there's no drum pattern '{pid[:60]}'")


def first_free(song: model.Project) -> int:
    """The first track from which nothing is used: no clips, and still called "Track 7"."""
    busy = [c.lane for c in (*song.clips, *song.automation, *song.outside)]
    named = [
        i for i, x in enumerate(song.lanes) if not re.fullmatch(r"Track( \d+)?", x.name.strip())
    ]
    return max((*busy, *named), default=-1) + 1


def _own(parts: list[str], rack: list[dict[str, Any]]) -> dict[str, int]:
    """The song's own drums that can play these parts, each one once."""
    kinds: dict[str, list[int]] = {}
    for c in rack:
        kinds.setdefault(role(str(c["name"])), []).append(int(c["index"]))
    out: dict[str, int] = {}
    for part in parts:
        free = [i for k in OWN[part] for i in kinds.get(k, []) if i not in out.values()]
        if free:
            out[part] = free[0]
    return out


def into_fl(studio: Studio, path: Path) -> int:
    """Add a sample to a project that's only in FL, and wait until its channel is there."""
    before = len(studio.channels())
    studio.load(str(path))
    for _ in range(50):
        if len(studio.channels()) > before:
            return before
        time.sleep(0.2)
    raise ValueError("FL didn't add the sound. Is a dialog open in FL?")


def _reach(song: model.Project, start: int, bars: int) -> int:
    """How many bars the drums play: as asked, or to the end of the loop or the song."""
    if bars > 0:
        return min(bars, model.MAX_BARS - start)
    first, end = song.looped()
    if song.loop and song.span and first <= start < end:
        return end - start
    empty = not (song.clips or song.automation)
    return max(1, song.length() - start) if not empty and song.length() > start else PIECE


def _cuts(song: model.Project, start: int, bars: int) -> list[int]:
    """Where a new clip begins: every 8 bars, and with every section of the song."""
    out = [start]
    names = sorted({int(s.start) for s in song.sections})
    while out[-1] < start + bars:
        nxt = out[-1] + PIECE
        out.append(min([nxt, start + bars, *(n for n in names if n > out[-1])]))
    return out


def add(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"id", "start"?: bar, "bars"?: how many, 0 or nothing = to the end of the loop or song,
    "sounds"?: "kit" | "song"}: the pattern on new tracks, one for each drum."""
    genre, title, rows = find(str(body.get("id") or ""))
    try:
        start, bars = int(body.get("start") or 0), int(body.get("bars") or 0)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("start and bars are whole numbers of bars") from None
    if not 0 <= start < model.MAX_BARS or not 0 <= bars <= model.MAX_BARS:
        raise ValueError(f"start and bars go up to {model.MAX_BARS}")
    how = body.get("sounds") or "kit"
    if how not in ("kit", "song"):
        raise ValueError('sounds is "kit" or "song"')
    parts, size = _parts(rows), bars_of(rows)
    # A project that's only in FL has no rack here: its channels play what they can
    in_fl = not studio.project.rack and bool(studio.channels())
    channel = _own(parts, studio.rack()) if in_fl or how == "song" else {}
    if in_fl:
        for part in parts:
            if part not in channel:
                channel[part] = into_fl(studio, sound(part, genre))
    swing, kit = genres.BY_ID[genre].swing, _kit(genre)
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        lane = first_free(song)
        if lane + len(parts) > MAX_LANES:
            raise ValueError("there are no free tracks left on the playlist")
        channel = {p: i for p, i in channel.items() if in_fl or i < len(song.rack)}
        for part in parts:
            if part not in channel:
                channel[part] = channel_for(song, part, genre)
        n = _reach(song, start, bars)
        cuts = _cuts(song, start, n)
        clips: list[str] = []
        made: list[str] = []
        for i, part in enumerate(parts):
            name = label(part, genre)
            pat = model.Pattern(
                id=new_id("p"), name=f"{name}: {title}", color=_look(part, genre)[0],
                bars=size,
            )  # fmt: skip
            fill(pat, str(channel[part]), hits(rows[part], size, swing))
            song.patterns.append(pat)
            made.append(pat.id)
            while len(song.lanes) <= lane + i:
                song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
            song.lanes[lane + i] = model.Lane(name=f"{kit} {name.lower()}"[:40])
            for a, b in pairwise(cuts):
                c = model.Clip(id=new_id("c"), pattern=pat.id, lane=lane + i, start=a,
                               bars=b - a, offset=(a - start) % size)  # fmt: skip
                song.clips.append(c)
                clips.append(c.id)
        out = studio.put(song.model_dump())
    return {
        **out, "name": title, "lanes": list(range(lane, lane + len(parts))), "clips": clips,
        "patterns": made, "start": start, "bars": n,
    }  # fmt: skip


def channel_for(song: model.Project, part: str, genre: str) -> int:
    """The song's channel with this drum's sample: the one it has, or a new one."""
    path = str(sound(part, genre))
    same = {path.lower(), str(kits.piece(genre, part)).lower()}  # FL's, or FruityLang's own kit
    same |= {str(kits.place(genre, part, s.kit, s.pieces.get(part, ""))).lower()
             for s in scores.of(genre)}  # or the kit one of the genre's songs has  # fmt: skip
    have = next((i for i, r in enumerate(song.rack) if r.sound.lower() in same), None)
    if have is not None:
        return have
    color, level, pan = _look(part, genre)
    name, insert = f"{_kit(genre)} {label(part, genre).lower()}", free_insert(song, [])
    song.rack.append(
        model.Instrument(
            name=name, sound=path, color=color, insert=insert, volume=level, pan=pan,
            cut=part == "open",
        )
    )  # fmt: skip
    strip = song.mixer.setdefault(str(insert), model.Strip())
    strip.name, strip.color = strip.name or name, strip.color or color
    return len(song.rack) - 1
