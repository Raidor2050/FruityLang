# ruff: noqa: E501
"""New sounds from words: "a dark rough bass like a chainsaw" becomes a preset nobody has.

Three steps, all on this computer:
1. The words are read as traits (traits.txt: rough, dark, wide...), each with how much.
2. Each trait knows which knobs of FruityLang's synths bring it about, and what it does to a sound
   that can be measured: how bright it is, how fast it starts, how much it moves.
3. Many settings are tried. Every one is really played and measured, and the one that is most like
   the words, while still in tune, clean at the bottom and at the right level, is the sound.

What you keep, and what you turn away, moves how strongly your words are taken (habits.py).
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.studio import suite, voices

RATE = 44100
TEMPO = 120.0
LOW = {"bass", "sub", "808", "log"}
SHORT = {"pluck", "bell", "mallet", "stab", "arp", "keys", "guitar", "harp", "log"}
SOFT = {"pad", "strings", "vocal", "brass", "winds", "orchestra", "organ"}
TIME = 1.7  # seconds of trying, at most
CREW = 3

# ── what the traits do ───────────────────────────────────────────────────
#
# Knobs: "+.3" moves it, "=.3" puts it there, ">.3" at least, "<.3" at most, "~A|B" one of a list.
# Places are 0 to 1, as the knobs are kept. A knob in brackets is only turned in some of the tries.

HOW: dict[str, str] = {
    "bright": "f_cut+.22 high+.16 f_env+.05 [a_wave~Bright|Saw|Super] [polish>.35] [noise+.03]",
    "dark": "f_type~Low 24|Low 12 f_cut-.24 high-.2 [a_wave~Warm|Triangle|Soft saw] f_res-.1 rev_tone-.25 [d_tone-.2]",
    "warm": "low+.12 high-.08 f_cut-.07 [drive_type~Warm|Tube] drive+.14 [chorus+.12] [a_wave~Warm|Soft saw] life>.2",
    "cold": "low-.12 high+.12 [a_wave~Digital|Glass|Square] fm+.1 drive-.2 life<.05 [phaser+.15] rev_tone+.2",
    "smooth": "drive-.35 f_drive-.3 crush<.02 noise-.1 f_res-.25 high-.07 [a_wave~Sine|Triangle|Soft saw|Warm] strike-.2 fm-.12 growl_bite-.3 e_a>.1",
    "rough": "drive+.42 [drive_type~Hard|Fuzz|Fold|Tube] f_drive+.3 [fm+.15] [a_wave~Saw|Buzz|Growl|Super] [crush+.12] high+.04",
    "clean": "drive-.5 f_drive-.4 crush=0 dust=0 wow=0 noise=0 fm-.2 [a_uni<.25]",
    "fat": "a_uni>.5 a_det+.12 [b_wave~Saw|Super|Square] b_level>.5 [b_semi=.3333|.5] b_uni>.38 sub+.25 low+.08 glue>.35 [a_wave~Super|Saw]",
    "thin": "low-.3 locut>.45 sub=0 a_uni<.13 b_level-.5 quake=0",
    "sub": "sub+.45 sub_wave~Sine low+.16 [quake+.35] f_cut-.12 anchor>.7 [speakers>.25] [b_semi=.3333]",
    "wide": "width+.3 a_wide=1 b_wide=1 [chorus+.25] a_uni>.38 a_det+.06 [rev+.1] [l_pan+.15] anchor>.5",
    "narrow": "width-.4 a_wide<.2 b_wide<.2 chorus-.4 a_uni<.25 spread=0 rev-.15",
    "short": "e_a<.05 e_d=.34|.28|.4 e_s=0 e_r=.26|.32 g_a=0 g_d=.24|.3 g_s=0 f_env+.12 rev<.3",
    "long": "e_s>.85 e_r>.45 e_d>.6 g_s+.3",
    "slow": "e_a=.42|.5|.56 g_a=.42|.55 g_s>.5 e_s>.8 e_r>.48 strike=0 f_env+.08 [stage_how~Slow|Swell]",
    "punchy": "e_a=0 f_env+.18 g_a=0 g_d=.2|.25 strike>.35 [strike_type~Click|Thump|Pick] glue+.35 [p_amt+.06] p_time<.2 drive+.12 rev-.1",
    "wobble": "f_type~Low 24|Low 12|Band l_cut=.8|.88|.95 [l_sync~1/8|1/4|1/8 trip|1/4 trip|1/16] l_shape~Sine|Triangle|Fall f_res>.25 f_cut-.12 e_s>.9 [wob~Trips and rolls|Conversation|Half and half|Steady] [growl~Yoi|Talk]",
    "growl": "growl~Talk|Yoi|Yell|Scream|Throat|Gargle|Tear growl_bite>.55 growl_move>.6 growl_open=.35|.55|.7 drive+.2 [a_wave~Growl|Saw|Buzz] e_s>.85 [l_sync~1/8|1/4]",
    "tremble": "vib>.35 vib_rate=.55|.65 [l_amp+.25] l_rate=.76|.8",
    "drift": "wow>.45 life>.5 a_fine=.46|.54 b_fine=.44|.56 b_level>.3 [dust+.2] [l_shape~Drift] l_pitch+.04",
    "hollow": "a_wave~Hollow|Square|Reed b_level-.3 f_type~Low 12|Band|Low 24 low-.08 sub-.2 [f_res+.15]",
    "metal": "fm+.38 [a_wave~Metal|Digital|Glass] [b_wave~Metal|Glass] b_level+.2 [b_semi=.59722|.66667] high+.08 [body~Bell] [f_type~Comb|Low 12] f_cut>.7",
    "glass": "[a_wave~Glass|Sine] [b_wave~Glass|Metal] [body~Glass|Bell|Music box] [thing~Glass tine] fm+.14 high+.14 f_cut>.8 drive-.3 rev>.22 sub-.4",
    "breathy": "noise+.28 noise_tone=.6|.75 [strike_type~Breath|Chiff] strike>.25 stage_air+.35 [a_wave~Reed|Voice Oh] e_a>.12",
    "vocal": "[a_wave~Voice Ah|Voice Oh|Voice Ee] [b_wave~Voice Oh|Voice Ah] b_level>.35 [f_type~Vowel] [thing~Church choir|Choir tape] chorus+.2 vib>.12 rev>.2",
    "buzz": "a_wave~Buzz|Saw|Bright|Super f_cut+.16 high+.1 drive+.2 [f_res+.1] a_shape+.15",
    "acid": "a_wave~Saw|Square a_uni<.13 b_level<.2 f_type~Low 24 f_res>.68 f_env>.76 g_d=.26|.33 g_s<.15 f_cut=.42|.5|.56 mode~Legato glide>.24 drive+.25",
    "glide": "mode~Legato|Mono glide=.36|.42|.48",
    "drop": "p_amt=.62|.75|.85 p_time=.3|.4|.48 e_a=0",
    "space": "rev>.5 rev_size>.8 delay+.14 e_r>.42 [shimmer+.3] width+.12",
    "dry": "rev=0 delay=0 shimmer=0 chorus-.15 width-.06",
    "echo": "delay>.42 d_fb>.52 [d_time~1/8 dot|1/4|1/4 trip] rev+.08",
    "underwater": "f_type~Low 24 f_cut=.44|.52|.58 high-.3 chorus+.32 [phaser+.3] [l_cut=.6] l_rate=.35 rev>.28 rev_tone<.3",
    "crush": "crush=.35|.48|.6 [a_wave~Square|Pulse] life=0 chorus-.2 f_cut+.1",
    "evil": "[fm+.2] f_cut-.05 drive+.16 [b_semi=.58333|.51389] b_level>.3 [wow+.2] rev+.12 [growl~Throat|Gargle|Machine] low+.06",
    "happy": "f_cut+.12 high+.08 e_d<.45 [chord~Octave|Major] [a_wave~Square|Bright|Pulse] drive-.1",
    "sad": "f_cut-.1 rev+.18 e_a+.05 vib+.1 wow+.12 high-.05 e_r+.08",
    "epic": "a_uni>.6 a_det+.1 width+.2 rev>.35 rev_size>.7 b_level>.5 low+.08 glue>.4 polish>.4 [b_semi=.33333|.66667] [a_wave~Super|Saw]",
    "retro": "[a_wave~Pulse|Saw|Soft saw] chorus>.35 wow>.14 life>.35 [dust+.1] [drive_type~Tube|Warm] drive+.1 a_uni<.4",
    "futuristic": "fm+.2 [a_wave~Digital|Metal|Bright] phaser+.25 [f_type~Comb|Notch|Vowel] [l_cut=.62] l_warp+.25 delay+.12",
    "organic": "life>.5 strike>.3 [body~Marimba|Kalimba|Guitar|Harp|Pluck] body_level>.6 crush=0 fm-.1 vel>.7",
    "calm": "e_a>.24 e_r>.42 f_cut-.1 high-.06 drive-.3 f_res-.2 rev>.24 strike-.2",
    "aggressive": "drive+.34 f_cut+.1 e_a=0 strike>.25 glue+.3 a_uni>.38 f_drive+.2 [growl~Scream|Yell|Tear]",
}  # fmt: skip

# What each does to what can be measured, in how far a sound is from the others for its part.
SHOWS: dict[str, dict[str, float]] = {
    "bright": {"bright": 1.6, "air": 1.0},
    "dark": {"bright": -1.6, "air": -0.8},
    "warm": {"body": 1.1, "air": -0.5},
    "cold": {"body": -0.9, "air": 0.8},
    "smooth": {"rough": -1.0, "harsh": -1.0, "noise": -0.6},
    "rough": {"rough": 1.8, "harsh": 0.6, "crest": -0.6},
    "clean": {"rough": -1.0, "noise": -1.0},
    "fat": {"body": 0.9, "low": 0.5, "crest": -0.5, "wide": 0.4},
    "thin": {"low": -1.2, "body": -1.0},
    "sub": {"low": 1.6, "bright": -0.5},
    "wide": {"wide": 1.7},
    "narrow": {"wide": -1.4},
    "short": {"ring": -1.4, "rise": -0.6},
    "long": {"ring": 1.3, "tail": 0.5},
    "slow": {"rise": 2.0, "ring": 0.8},
    "punchy": {"punch": 1.5, "rise": -0.7},
    "wobble": {"moves": 2.0},
    "growl": {"moves": 0.8, "rough": 1.0, "harsh": 0.7},
    "tremble": {"moves": 0.7},
    "drift": {"rough": 0.2},
    "hollow": {"body": -0.4, "low": -0.4},
    "metal": {"rough": 0.6, "bright": 0.6},
    "glass": {"bright": 1.0, "air": 0.8, "low": -0.6},
    "breathy": {"noise": 1.4, "air": 0.5},
    "vocal": {},
    "buzz": {"bright": 1.0, "harsh": 0.8},
    "acid": {"harsh": 0.6, "moves": 0.3},
    "glide": {},
    "drop": {},
    "space": {"tail": 1.7, "wide": 0.6},
    "dry": {"tail": -1.2},
    "echo": {"tail": 1.2},
    "underwater": {"bright": -1.4, "air": -1.0, "tail": 0.5},
    "crush": {"rough": 1.2, "noise": 0.6},
    "evil": {"bright": -0.5, "rough": 0.7},
    "happy": {"bright": 0.7},
    "sad": {"bright": -0.6, "tail": 0.6},
    "epic": {"wide": 0.9, "tail": 0.7, "body": 0.5},
    "retro": {"body": 0.4},
    "futuristic": {"bright": 0.4, "moves": 0.4},
    "organic": {},
    "calm": {"rise": 0.8, "harsh": -0.8, "bright": -0.5},
    "aggressive": {"rough": 1.2, "harsh": 0.7, "punch": 0.5},
}

GROUPS = {  # where a trait is at home among the presets
    "growl": {"Growls"}, "wobble": {"Wobbles", "Growls"}, "glass": {"Bells", "Music boxes"},
    "metal": {"Bells", "Machines"}, "vocal": {"Choir", "Voices"}, "epic": {"Braams"}, "sub": {"Subs"},
}  # fmt: skip
CLASH = {("dark", "bright"), ("rough", "clean"), ("rough", "smooth"), ("wide", "narrow"),
         ("short", "long"), ("space", "dry"), ("fat", "thin"), ("warm", "cold")}  # fmt: skip


@cache
def _book() -> list[tuple[re.Pattern[str], str]]:
    """Every word of traits.txt, the longest first, so "hard hitting" isn't "hard"."""
    out: list[tuple[str, str]] = []
    for line in Path(__file__).with_name("traits.txt").read_text("utf-8").splitlines():
        if line and line[0] != "#":
            name, _, words = line.partition(":")
            out += [(w.strip(), name.strip()) for w in words.split(",") if w.strip()]
    out.sort(key=lambda x: -len(x[0]))
    known = {w for w, _ in out}
    pats: list[tuple[re.Pattern[str], str]] = []
    for w, name in out:
        m = re.match(r"like (?:(?:a|an|the|being|some|old) )*(.+)", w)
        if m:  # "like the wind": also "like wind and glass", "like some wind"
            pats.append((re.compile(rf"\blike (?:[a-z]+ ){{0,3}}?{re.escape(m[1])}s?\b"), name))
            if m[1] not in known:
                pats.append(
                    (
                        re.compile(
                            rf"(?<=_ and ){re.escape(m[1])}s?\b|(?<=_ and an? ){re.escape(m[1])}s?\b".replace(
                                "an? ", "a "
                            )
                        ),
                        name,
                    )
                )
        else:
            stem = rf"{re.escape(w)}(?:er|est|ish)?"
            if w[-1] in "ey" and " " not in w:  # wide, wider; crunchy, crunchier
                stem = (
                    rf"{re.escape(w)}(?:r|st)?"
                    if w[-1] == "e"
                    else rf"{re.escape(w[:-1])}(?:y|ier|iest)"
                )
            pats.append((re.compile(rf"\b{stem}\b"), name))
    return pats


_MUCH = [
    (r"(?:super|very|really|extremely|insanely|crazy|so|ultra|mega|incredibly|totally|as .{1,12} as possible)", 1.45),
    (r"(?:a bit|a little|slightly|kind of|kinda|a touch|a tad|somewhat|mildly|subtly|not too)", 0.55),
    (r"(?:not|less|without|no|never|isnt|not so|dont make it)", -0.8),
]  # fmt: skip


def traits(text: str) -> dict[str, float]:
    """What the words say about a sound: {"rough": 1.45, "dark": 1}. The first said counts most."""
    t = " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("'", "")).split())
    out: dict[str, float] = {}
    for find, name in _book():
        m = find.search(t)
        while m:
            before, much = t[: m.start()].rstrip(), 1.0
            for how, n in _MUCH:
                if re.search(rf"\b{how}$", before):
                    much = n
            if re.search(r"\bmore$", before):
                much *= 1.15
            if name not in out or abs(much) > abs(out[name]):
                out[name] = much
            t = f"{t[: m.start()]}{'_' * (m.end() - m.start())}{t[m.end() :]}"
            m = find.search(t)
    for a, b in CLASH:  # "bright but dark at the bottom": both, neither fully
        if out.get(a, 0) > 0 and out.get(b, 0) > 0:
            out[a] *= 0.6
            out[b] *= 0.6
    return out


# ── listening ────────────────────────────────────────────────────────────

FEATURES = ("bright", "air", "low", "body", "harsh", "rough", "noise", "rise", "ring", "tail",
            "punch", "moves", "wide", "crest")  # fmt: skip


def note_of(part: str) -> int:
    return 33 if part == "sub" else 40 if part in LOW else 64


def play(
    plugin: int,
    preset: int,
    knobs: dict[str, float],
    note: int,
    long: float = 1.0,
    over: float = 0.6,
) -> Any:
    """One note on a sound, let go after `long` seconds: (2, n) floats. Nothing is heard."""
    import ctypes

    import numpy as np

    d, f = suite.dll(), ctypes.POINTER(ctypes.c_float)
    n, on = int((long + over) * RATE), int(long * RATE)
    x = np.zeros((2, n), np.float32)
    ids = _ids(plugin)
    unit = d.lang_new(plugin, float(RATE))
    try:
        d.lang_preset(unit, preset)
        for k, v in knobs.items():
            if k in ids:
                d.lang_turn(unit, ids[k], max(0.0, min(1.0, float(v))))
        for a, b, key, vel in ((0, on, note, 0.78), (on, n, note, 0.0)):
            d.lang_note(unit, key, vel)
            d.lang_run(unit, x[0, a:].ctypes.data_as(f), x[1, a:].ctypes.data_as(f), b - a, TEMPO,
                       a / RATE * TEMPO / 60, 1)  # fmt: skip
    finally:
        d.lang_free(unit)
    return x


@cache
def _ids(plugin: int) -> dict[str, int]:
    return {k["id"]: n for n, k in enumerate(suite.plugins()[plugin]["params"])}


def hear(x: Any, note: int, long: float = 1.0) -> dict[str, float]:
    """A sound in numbers: the FEATURES, and what tells whether it is a good one."""
    import numpy as np

    mono = x.mean(axis=0)
    on = int(long * RATE)
    top = float(np.abs(x).max())
    if not np.isfinite(top) or top < 1e-4:
        return {"silent": 1.0}
    size = 441
    env = np.sqrt((mono[: len(mono) // size * size].reshape(-1, size) ** 2).mean(axis=1) + 1e-12)
    held, best = env[: on // size], float(env.max())
    rise = int(np.argmax(held > held.max() * 0.7)) * 0.01
    # the held sound, from after its start
    seg = mono[int(0.03 * RATE) : on]
    mag = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 1 << 16)) ** 2
    hz = RATE / (1 << 16)
    f = np.arange(len(mag)) * hz
    mag[f < 22] = 0
    total = float(mag.sum()) + 1e-12

    def share(a: float, b: float) -> float:
        return float(mag[int(a / hz) : int(b / hz)].sum()) / total

    def db(v: float, least: float = -60.0) -> float:
        return max(least, 10 * math.log10(v + 1e-9))

    f0 = 440 * 2 ** ((note - 69) / 12)
    # on the note's own overtones, or beside them
    k = np.arange(1, 40)
    k = k[k * f0 < 12000]
    wide = np.maximum(3, (k * f0 * 0.012 / hz).astype(int))
    at = (k * f0 / hz).astype(int)
    lines = sum(float(mag[max(0, a - w) : a + w + 1].sum()) for a, w in zip(at, wide, strict=True))
    lines += sum(share(f0 * s * 0.985, f0 * s * 1.015) * total for s in (0.25, 0.5))
    cents = weight = 0.0
    for m in (0.5, 1, 2, 4):
        a, b = int(f0 * m * 0.966 / hz), int(f0 * m * 1.035 / hz) + 1
        p = float(mag[a:b].sum())
        if p > total * 0.01 and f0 * m * 0.035 > 2:
            c = float((mag[a:b] * np.arange(a, b)).sum() / p) * hz
            cents, weight = cents + p * 1200 * math.log2(c / (f0 * m)), weight + p
    loud = mag / total + 1e-12
    band = loud[int(150 / hz) : int(9000 / hz)]
    # loudness of the overtones against each other: many equal ones are rough
    peaks = np.sort(np.array([float(mag[max(0, a - w) : a + w + 1].sum()) for a, w in zip(at, wide, strict=True)]))[::-1] / total  # fmt: skip
    many = float(np.exp(-(peaks * np.log(peaks + 1e-9)).sum())) if len(peaks) else 1.0
    still = held[6:]
    line = np.convolve(np.pad(still, 20, mode="edge"), np.ones(41) / 41, "valid") if len(still) > 45 else still  # fmt: skip
    moves = float(np.std(still / (line[: len(still)] + 1e-6))) if len(still) > 45 else 0.0
    side = (x[0] - x[1]) / 2
    low = _lows(side), _lows(mono)
    rms = float(np.sqrt((seg**2).mean())) + 1e-9
    return {
        "silent": 0.0,
        "bright": float((np.log2(np.maximum(f, 20) / 20) * mag).sum() / total),
        "air": db(share(6000, 20000)),
        "low": db(share(20, 150)),
        "body": db(share(150, 700)),
        "harsh": db(share(2000, 5500)),
        "rough": math.log(many + 1) + 0.8 * (1 - min(1.0, lines / total)),
        "noise": 10 * float(np.log10(band + 1e-9).mean()),
        "rise": min(1.0, rise) ** 0.5,
        "ring": float(held[-12:].mean()) / best,
        "tail": db(float(env[on // size + 22 :].mean() / best) ** 2, -50.0),
        "punch": float(held[:7].max() / (held[len(held) // 3 :].mean() + best * 0.05)),
        "moves": min(1.0, moves),
        "wide": min(1.5, float(np.sqrt((side**2).mean())) / rms),
        "crest": 20 * math.log10(float(np.abs(mono).max()) / rms),
        "off": cents / weight if weight else 0.0,
        "sure": min(1.0, lines / total),
        "peak": top,
        "low side": float(np.sqrt((low[0] ** 2).mean()) / (np.sqrt((low[1] ** 2).mean()) + 1e-6)),
        "dc": abs(float(mono.mean())) / top,
        "loud": suite.measure(x[0], x[1], RATE)[0],
    }


def _lows(x: Any) -> Any:
    """What is below some 130 Hz, roughly: averaged and thinned out."""
    n = len(x) // 128 * 128
    return x[:n].reshape(-1, 128).mean(axis=1)


@cache
def known() -> dict[str, list[float]]:
    """Every preset's FEATURES, measured once (tools/craft_sounds.py)."""
    at = Path(__file__).with_name("crafted.json")
    return json.loads(at.read_text(encoding="utf-8")) if at.is_file() else {}


@cache
def usual(part: str) -> dict[str, tuple[float, float]]:
    """The middle and the spread of each feature among the sounds a part is played with."""
    rows = [known()[v.full] for v in voices.choices(part) if v.full in known()]
    out: dict[str, tuple[float, float]] = {}
    for n, name in enumerate(FEATURES):
        vals = sorted(r[n] for r in rows)
        if len(vals) < 4:
            out[name] = (0.0, 1.0)
            continue
        mid = vals[len(vals) // 2]
        some = vals[len(vals) // 20 : -len(vals) // 20 or None]
        mean = sum(some) / len(some)
        out[name] = (mid, max(1e-3, (sum((v - mean) ** 2 for v in some) / len(some)) ** 0.5))
    return out


def goals(want: dict[str, float]) -> dict[str, float]:
    """Where the measured sound should be, in spreads away from the usual one."""
    out: dict[str, float] = {}
    for t, much in want.items():
        for f, way in SHOWS.get(t, {}).items():
            out[f] = out.get(f, 0.0) + way * much
    return {f: max(-2.4, min(2.4, v)) for f, v in out.items() if abs(v) > 0.15}


def score(h: dict[str, float], part: str, want: dict[str, float], goal: dict[str, float]) -> float:
    """How well a sound that was heard fits the words, and whether it can be used at all."""
    if h.get("silent"):
        return -99.0
    mid = usual(part)
    z = {f: max(-4.0, min(4.0, (h[f] - mid[f][0]) / mid[f][1])) for f in FEATURES}
    out = 0.0
    for f, g in goal.items():
        near = z[f] / g if abs(g) > 0.2 else 0.0  # 1: there; more than there counts little
        out += abs(g) * (min(near, 1.0) if near < 1 else 1.0 - 0.18 * (near - 1))
    for f in FEATURES:  # what nobody asked for should stay as it usually is
        if f not in goal:
            out -= 0.22 * max(0.0, abs(z[f]) - 1.3)
    loose = max(want.get("drift", 0), want.get("metal", 0), want.get("drop", 0), 0)
    if h["sure"] > 0.5:
        out -= max(0.0, abs(h["off"]) - 5 - 14 * loose) * 0.12
    if not loose and want.get("breathy", 0) <= 0 and h["sure"] < 0.45:
        out -= (0.45 - h["sure"]) * 5
    if part in LOW:  # the bottom in the middle, and there
        out -= max(0.0, h["low side"] - 0.12) * 3
        out -= max(0.0, -1.2 - z["low"]) * (0.0 if want.get("thin", 0) > 0 else 1.0)
    if want.get("rough", 0) <= 0 and want.get("buzz", 0) <= 0 and want.get("aggressive", 0) <= 0:
        out -= max(0.0, z["harsh"] - 1.8) * 0.5
    out -= max(0.0, h["dc"] - 0.02) * 20
    out -= max(0.0, h["crest"] - 24) * 0.1
    return out


# ── turning the knobs ────────────────────────────────────────────────────

Turn = tuple[str, str, tuple[str, ...], bool]  # knob, how, values, only now and then


@cache
def recipe(trait: str) -> tuple[Turn, ...]:
    out: list[Turn] = []
    for m in re.finditer(r"(\[?)([a-z]\w*)([-+=<>~])((?:[^\[\]\s]| (?![a-z]\w*[-+=<>~]|\[))+)\]?", HOW[trait]):  # fmt: skip
        out.append((m[2], m[3], tuple(m[4].strip().split("|")), bool(m[1])))
    return tuple(out)


def slides(name: str) -> bool:
    """A knob that goes from less to more, not a list of kinds."""
    return _knob(name)["kind"] not in ("list", "int")


@cache
def _knob(name: str) -> dict[str, Any]:
    return next(k for k in suite.plugins()[1]["params"] if k["id"] == name)


def _place(name: str, value: str) -> float:
    """A list knob's place for one of its words."""
    names = [x.strip() for x in str(_knob(name)["list"]).split(",")]
    return names.index(value) / max(1, len(names) - 1)


def base_of(plugin: int, preset: int) -> dict[str, float]:
    p = suite.plugins()[plugin]
    return {**{k["id"]: float(k["def"]) for k in p["params"][1:]}, **p["presets"][preset]["v"]}


def turn(
    v: dict[str, float],
    want: dict[str, float],
    rng: random.Random,
    lean: dict[str, dict[str, float]],
) -> dict[str, float]:
    """The traits' knobs, turned from where they are. Every try a little differently."""
    now = dict(v)
    for t, much in sorted(want.items(), key=lambda x: abs(x[1])):  # the strongest has the last word
        if t not in HOW:
            continue
        if much < 0:  # "not bright": as the opposite, or the other way
            other = next((a if b == t else b for a, b in CLASH if t in (a, b)), "")
            if other:
                t, much = other, -much * 0.7
        s = much * rng.uniform(0.55, 1.35)
        for knob, how, values, maybe in recipe(t):
            if knob not in now or (maybe and rng.random() > (0.5 if much > 0 else 0.0)):
                continue
            pick = rng.choice(values)
            if how == "~":
                if much > 0:
                    now[knob] = _place(knob, pick)
                continue
            x = float(pick)
            if how in "+-":
                now[knob] += (x if how == "+" else -x) * s
            elif much <= 0:
                continue
            elif how == "=":
                now[knob] = x
            elif how == ">":
                now[knob] = max(now[knob], x * min(1.25, 0.5 + 0.5 * s))
            else:
                now[knob] = min(now[knob], x)
        for knob, by in lean.get(t, {}).items():  # how you liked it before
            if knob in now:
                now[knob] += by * s
    return {k: max(0.0, min(1.0, x)) for k, x in now.items()}


def drawn(part: str, want: dict[str, float], rng: random.Random) -> dict[str, float]:
    """A sound from nothing: oscillators, a filter and envelopes, as the part needs them."""
    v = {k["id"]: float(k["def"]) for k in suite.plugins()[0]["params"][1:]}
    low, short, soft = part in LOW, part in SHORT, part in SOFT
    waves = [
        "Saw",
        "Square",
        "Triangle",
        "Warm",
        "Soft saw",
        "Super",
        "Hollow",
        "Digital",
        "Reed",
        "Glass",
    ]
    v |= {
        "a_wave": _place("a_wave", rng.choice(waves)), "a_level": 0.8,
        "b_wave": _place("b_wave", rng.choice(waves)), "b_level": rng.choice([0, 0.35, 0.6]),
        "b_semi": rng.choice([0.5, 0.33333, 0.66667, 0.59722]) if not low else rng.choice([0.5, 0.66667]),
        "b_fine": rng.uniform(0.47, 0.53), "a_uni": rng.choice([0, 0.25, 0.5]) if not low else rng.choice([0, 0.25]),
        "a_det": rng.uniform(0.1, 0.3), "sub": 0.6 if low else 0.0, "sub_wave": 0.0,
        "f_type": _place("f_type", rng.choice(["Low 24", "Low 12"])),
        "f_cut": rng.uniform(0.45, 0.65) if low else rng.uniform(0.6, 0.85), "f_res": rng.uniform(0, 0.3),
        "f_key": 0.4, "f_env": rng.uniform(0.5, 0.72),
        "e_a": rng.uniform(0.35, 0.45) if soft else 0.04, "e_d": rng.uniform(0.28, 0.42) if short else 0.5,
        "e_s": 0.0 if short else rng.uniform(0.75, 1), "e_r": 0.5 if soft else 0.28, "g_d": rng.uniform(0.2, 0.4),
        "vel": 0.4, "drive": rng.choice([0, 0.15, 0.3]), "anchor": 0.8, "polish": 0.35, "glue": 0.3,
        "life": rng.uniform(0.05, 0.3), "strike": 0.2 if short or low else 0.0,
        "chorus": 0.0 if low else rng.choice([0, 0.2]), "rev": 0.0 if low else rng.uniform(0.08, 0.3),
        "delay": 0.0 if low or soft else rng.choice([0, 0.15]), "width": 0.35 if low else 0.6,
        "sub_clean": 0.7 if low else 0.0, "volume": 0.66,
    }  # fmt: skip
    if low:
        v["mode"] = _place("mode", rng.choice(["Mono", "Legato"]))
    return v


@dataclass
class Made:
    plugin: int
    preset: int
    knobs: dict[str, float]  # only what differs from the preset
    score: float
    heard: dict[str, float] = field(default_factory=dict[str, float])
    name: str = ""
    tried: int = 0  # how many were played to find it

    @property
    def base(self) -> str:
        p = suite.plugins()[self.plugin]
        return f"{p['name']}: {p['presets'][self.preset]['name']}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "base": self.base,
            "knobs": self.knobs,
            "name": self.name,
            "score": round(self.score, 2),
        }


def _synths() -> set[int]:
    need = {"growl", "a_wave", "rev", "f_cut", "polish"}
    return {i for i, p in enumerate(suite.plugins()) if p["kind"] == "instrument" and need <= {k["id"] for k in p["params"]}}  # fmt: skip


@cache
def _where() -> dict[str, tuple[int, int, str]]:
    ok = _synths()
    return {f"{p['name']}: {s['name']}": (i, n, str(s.get("group", "")))
            for i, p in enumerate(suite.plugins()) if i in ok for n, s in enumerate(p["presets"])}  # fmt: skip


def starts(part: str, want: dict[str, float], goal: dict[str, float], many: int, rng: random.Random
           ) -> list[tuple[int, int]]:  # fmt: skip
    """The presets that are nearest to the words already: from there it isn't far."""
    mid = usual(part)
    some: list[tuple[float, tuple[int, int]]] = []
    for v in voices.choices(part):
        if v.full not in _where() or v.full not in known():
            continue
        i, n, group = _where()[v.full]
        z = {f: (x - mid[f][0]) / mid[f][1] for f, x in zip(FEATURES, known()[v.full], strict=True)}
        near = sum(abs(g) * max(-1.0, min(1.0, z[f] / g)) for f, g in goal.items()) - v.rank * 0.35
        near += sum(1.6 for t, m in want.items() if m > 0 and group in GROUPS.get(t, ()))
        some.append((near + rng.uniform(0, 0.9), (i, n)))
    some.sort(reverse=True)
    return [at for _, at in some[:many]]


def craft(
    words: dict[str, float], part: str, seed: int = 0, start: tuple[str, dict[str, float]] | None = None,
    lean: dict[str, dict[str, float]] | None = None, avoid: tuple[str, ...] = (), seconds: float = TIME,
) -> Made:  # fmt: skip
    """The sound for some traits. `start`: from this one, (its name, its knobs), instead of any;
    `avoid`: the names of the presets that were just used, so another one is another one."""
    if suite.dll() is None:
        raise ValueError("The sound engine isn't here, so there's nothing to make sounds with")
    rng, lean = random.Random(seed), lean or {}
    want = {t: m for t, m in words.items() if t in HOW and m}
    goal, note = goals(want), note_of(part)
    slow = want.get("slow", 0) > 0 or part in SOFT or want.get("wobble", 0) > 0
    long, over = (1.3, 0.5) if slow else (0.8, 0.5)
    t0, count = time.monotonic(), 0
    tried: list[Made] = []
    if start:
        if start[0] not in _where():
            raise ValueError("That plugin has knobs of its own. Pick another sound for it first")
        at = _where()[start[0]][:2]
        seeds = [(at, {**base_of(*at), **start[1]})]
    else:
        seeds = [(at, base_of(*at)) for at in starts(part, want, goal, 9, rng)
                 if _name(at) not in avoid][:7]  # fmt: skip
        blank = _where()["The LangLibrary: " + suite.plugins()[0]["presets"][0]["name"]][:2]
        seeds += [(blank, drawn(part, want, rng)) for _ in range(5)]

    def one(this: tuple[tuple[int, int], dict[str, float]]) -> Made:
        at, v = this
        base = base_of(*at)
        knobs = {k: round(x, 4) for k, x in v.items() if abs(x - base.get(k, 0.5)) > 1e-4}
        h = hear(play(*at, knobs, note, long, over), note, long)
        return Made(*at, knobs, score(h, part, want, goal), h)

    tries = [(at, turn(v, want, rng, lean)) for at, v in seeds for _ in range(8 if start else 1)]
    with ThreadPoolExecutor(CREW) as crew:
        tried = list(crew.map(one, tries))
        count = len(tried)
        # the best few, varied: each round nearer to what was found, as long as there is time
        round_ = 0
        while time.monotonic() - t0 < seconds and round_ < 12:
            tried.sort(key=lambda m: -m.score)
            tried = tried[:6]
            more: list[tuple[tuple[int, int], dict[str, float]]] = []
            for m in tried[:3] * 3:
                v = {**base_of(m.plugin, m.preset), **m.knobs}
                if rng.random() < 0.35:
                    v = turn(v, {t: s * 0.35 for t, s in want.items()}, rng, {})
                else:
                    for k in rng.sample(_FREE, 5):
                        v[k] = max(0.0, min(1.0, v[k] + rng.gauss(0, 0.09)))
                    if want.get("dry", 0) > 0:
                        v["rev"] = v["delay"] = 0.0
                more.append(((m.plugin, m.preset), v))
            tried += list(crew.map(one, more))
            count += len(more)
            round_ += 1
    best = max(tried, key=lambda m: m.score)
    if best.heard.get("silent"):
        raise ValueError("No sound came of that. Say it in other words")
    level_it(best, part, note, long, over)
    best.name, best.tried = named(want, part, rng), count
    return best


# knobs that can move freely without making another kind of sound of it
_FREE = ["f_cut", "f_res", "f_env", "drive", "low", "high", "a_shape", "b_level", "a_det", "sub",
         "fm", "glue", "polish", "width", "g_d", "noise", "chorus", "rev", "rev_tone", "f_drive"]  # fmt: skip


def _name(at: tuple[int, int]) -> str:
    p = suite.plugins()[at[0]]
    return f"{p['name']}: {p['presets'][at[1]]['name']}"


def level_it(m: Made, part: str, note: int, long: float, over: float) -> None:
    """As loud as the preset it began as, which the mix knows how to place, and never too hot."""
    base = base_of(m.plugin, m.preset)
    was = hear(play(m.plugin, m.preset, {}, note, long, over), note, long)
    aim = was["loud"] if not was.get("silent") and was["loud"] > -50 else -16.0
    now = m.heard
    for _ in range(2):  # twice: some of what comes after the volume isn't a straight line
        by = max(-24.0, min(18.0, aim - now["loud"]))
        room = -1.0 - 20 * math.log10(max(1e-6, now["peak"]))  # to a peak of -1 dB
        v = m.knobs.get("volume", base["volume"]) + min(by, room) / 48  # the knob is 48 dB long
        m.knobs["volume"] = round(max(0.0, min(1.0, v)), 4)
        now = hear(play(m.plugin, m.preset, m.knobs, note, long, over), note, long)
        if now.get("silent"):
            break
        m.heard = now


# ── a name for it ────────────────────────────────────────────────────────

FIRST_WORD = {
    "bright": "Gleaming Daylight Prism Sunlit", "dark": "Midnight Shadow Obsidian Blackout", "warm": "Ember Honey Amber Hearth",
    "cold": "Frozen Polar Winter Icebound", "smooth": "Velvet Silk Satin Mellow", "rough": "Rusted Gravel Torn Ragged",
    "clean": "Pure Plain Crystal Bare", "fat": "Heavy Thick Giant Stacked", "thin": "Paper Feather Needle Slim",
    "sub": "Deep Bedrock Seismic Trench", "wide": "Horizon Wideopen Prairie Panorama", "narrow": "Laser Pinpoint Straight Centre",
    "short": "Quick Clipped Pebble Popcorn", "long": "Endless Lasting Neverend Lingering", "slow": "Rising Tidal Unfolding Dawn",
    "punchy": "Knuckle Hammer Slam Impact", "wobble": "Wobbling Swaying Rolling Dizzy", "growl": "Snarling Feral Beast Savage",
    "tremble": "Shivering Fluttering Trembling Quiver", "drift": "Faded Warped Drifting Crooked", "hollow": "Hollow Bamboo Tunnel Reed",
    "metal": "Iron Chrome Steel Alloy", "glass": "Glass Icicle Crystal Chandelier", "breathy": "Misty Whisper Vapour Breeze",
    "vocal": "Singing Choral Voiced Hymn", "buzz": "Electric Hornet Live-Wire Razor", "acid": "Acid Elastic Toxic Slime",
    "glide": "Sliding Slippery Gliding Swooping", "drop": "Falling Plunging Diving Tumbling", "space": "Cosmic Cathedral Orbit Distant",
    "dry": "Close Desert Bare Dusty", "echo": "Canyon Echoing Ricochet Repeating", "underwater": "Sunken Submarine Abyssal Drowned",
    "crush": "Pixel Broken-Bit Arcade Glitched", "evil": "Cursed Sinister Haunted Wicked", "happy": "Candy Sunny Bouncing Giddy",
    "sad": "Lonely Weeping Bluehour Goodbye", "epic": "Titan Colossal Triumph Mighty", "retro": "Vintage Neon Analog Cassette",
    "futuristic": "Alien Chrome Android Quantum", "organic": "Wooden Earthen Woven Forest", "calm": "Quiet Stillwater Lullaby Resting",
    "aggressive": "Raging Riot Furious Reckless",
}  # fmt: skip
SECOND_WORD = {
    "bass": "Engine Undertow Foundation Freight Motor Current", "sub": "Fault Undertow Cellar Floor Pressure Core",
    "808": "Boulder Drop Tremor Concrete Boom Weight", "log": "Log Trunk Timber Stump Canoe Oak",
    "lead": "Beacon Arrow Signal Comet Flare Whistle", "pad": "Sky Blanket Cloud Haze Ocean Veil",
    "chords": "Steps Pillars Stairs Harbour Bridge Layers", "stab": "Flash Spark Jab Strike Snap Bolt",
    "pluck": "Drop Seed Bead Skip Raindrop Stone", "arp": "Ladder Spiral Orbit Clockwork Chain Ripple",
    "keys": "Parlour Keys Room Hammers Ivory Study", "organ": "Chapel Pipes Balcony Aisle Bellows Tower",
    "bell": "Bell Chime Tower Ornament Lantern Star", "mallet": "Mallet Steps Tines Stones Bars Taps",
    "strings": "Strings Bow Quartet Ribbon Threads Curtain", "guitar": "Strings Fret Porch Wire Pick Dust",
    "harp": "Harp Fountain Thread Garden Wings Cascade", "vocal": "Choir Breath Chant Voices Ghost Hymn",
    "brass": "Fanfare Horn Parade Gate Banner Hall", "sax": "Alley Lounge Smoke Reed Corner Rooftop",
    "flute": "Wind Reed Meadow Bird Valley Breath",
}  # fmt: skip


def named(want: dict[str, float], part: str, rng: random.Random) -> str:
    """ "Rusted Undertow": what it is most, and what it is played as."""
    most = [t for t, m in sorted(want.items(), key=lambda x: -x[1]) if m > 0 and t in FIRST_WORD]
    a = rng.choice((FIRST_WORD[most[0]] if most else "New Fresh Curious Unnamed").split())
    b = rng.choice(SECOND_WORD.get(part, "Signal Shape Figure Colour Form Thing").split())
    return f"{a.replace('-', ' ')} {b}"


def key_of(base: str, knobs: dict[str, float]) -> str:
    said = json.dumps([base, sorted((k, round(v, 3)) for k, v in knobs.items())])
    return hashlib.sha1(said.encode()).hexdigest()[:12]
