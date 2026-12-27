"""Arrangements: builds them from a song's patterns, shuffles them, and cuts them into sections.

A form is written as sections, each with the layers that play in it:

    k kick   t tops (hats, percussion)   l light beat   B full beat   f fill at the end
    u snare roll into the next section   b bass   c chords   m melody
    > the chords' filter opens   ~ it stays half closed

Every genre has forms of its own. The shuffler picks one and varies it: parts come in late or
sit out, sections grow or shrink. It works on any song: patterns are sorted by what their
channels are for, and a loop with everything in it is split up first.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from fruitylang.studio import model, scores
from fruitylang.studio.measured import MEASURED
from fruitylang.studio.roles import DRUMS, role

MADE = "x-"  # ids of patterns the arranger made from the song's own
MAX_ARRANGEMENTS = 24
LENGTHS = {"short": (16, 40), "medium": (40, 72), "long": (72, 136)}

FORMS: dict[str, dict[str, str]] = {
    "trap": {
        "Hook first": "Intro 4 c>|Hook 8 Bbcmf|Verse 8 lbc|Verse 8 Bbf|Hook 8 Bbcmf|Outro 4 bc~",
        "Cold open": "Intro 8 cm~|Verse 16 Bbcf|Hook 8 Bbcmf|Bridge 4 cu>|Hook 8 Bbcmf|Outro 4 m",
        "Two verses": "Intro 4 m|Verse 8 Bbcf|Hook 8 Bbcmf|Verse 8 lbf|Hook 8 Bbcmf|Outro 8 lc~",
        "No drums drop": "Intro 4 b|Hook 8 Bbmf|Break 4 cm~|Verse 16 Bbcf|Hook 8 Bbcmf",
    },
    "drill": {
        "Straight in": "Intro 4 cm|Verse 16 Bbcf|Hook 8 Bbcmf|Verse 8 Bbf|Hook 8 Bbcmf|Outro 4 c~",
        "Slide tease": "Intro 4 b|Hook 8 Bbcmf|Verse 16 Bbcf|Break 4 m~|Hook 8 Bbcmf|Outro 4 b",
        "Long verse": "Intro 8 c>|Verse 24 Bbcf|Hook 8 Bbcmf|Outro 8 tcm",
        "Half time": "Intro 4 m|Verse 8 lbc|Hook 8 Bbcmf|Verse 8 lb|Hook 16 Bbcmf|Outro 4 m~",
    },
    "house": {
        "Club mix": "Intro 16 kt|Groove 8 ktbf|Break 8 c>u|Drop 16 Bbcf|Break 8 cm~|"
        "Drop 16 Bbcmf|Outro 8 kt",
        "Radio edit": "Intro 4 c|Groove 8 lbcf|Build 4 cu>|Drop 8 Bbcmf|Break 4 cm|Drop 8 Bbcmf|"
        "Outro 4 kt",
        "Bass first": "Intro 8 kb|Groove 8 Bbf|Drop 8 Bbcf|Break 8 cm>u|Drop 16 Bbcmf|Outro 8 kb",
        "Piano break": "Intro 8 ktb|Drop 8 Bbcf|Break 16 c~u|Drop 16 Bbcmf|Outro 4 c",
    },
    "trance": {
        "Uplifting": "Intro 8 kt|Groove 8 ktb|Groove 8 Bbcf|Break 16 cm~|Build 8 ckmu>|"
        "Drop 16 Bbcmf|Outro 8 ktb",
        "Anthem": "Intro 4 c|Break 8 cm>|Build 4 cu>|Drop 16 Bbcmf|Break 8 c~|Build 4 cmu>|"
        "Drop 16 Bbcmf|Outro 4 c~",
        "Sunrise": "Intro 16 c>|Groove 8 ktbc|Build 8 ktbcu|Drop 16 Bbcmf|Outro 16 cm~",
        "Double drop": "Intro 8 kb|Build 4 tcu>|Drop 8 Bbcf|Break 4 m|Build 4 cmu>|Drop 16 Bbcmf|"
        "Outro 8 kt",
    },
    "techno": {
        "Layer by layer": "Intro 8 k|Groove 8 kt|Groove 8 ktb|Peak 16 Bbcf|Break 4 c~|"
        "Peak 16 Bbcmf|Strip 8 ktb|Outro 8 k",
        "Dark room": "Intro 16 kb|Groove 16 Bb|Break 8 bc~u|Peak 24 Bbcmf|Outro 8 kb",
        "Hypnosis": "Intro 8 tc~|Groove 24 Bbcf|Break 8 tm|Peak 16 Bbcmf|Outro 8 tc~",
        "Peak time": "Intro 4 kt|Peak 16 Bbcf|Break 8 cmu>|Peak 16 Bbcmf|Break 4 b|Peak 8 Bbcmf|"
        "Outro 4 k",
    },
    "dnb": {
        "Roller": "Intro 16 tc>|Build 4 tcu|Drop 16 Bbcf|Break 8 cm~|Build 4 tcmu>|Drop 16 Bbcmf|"
        "Outro 8 tc",
        "Quick drop": "Intro 4 cmu>|Drop 16 Bbcf|Break 8 tc~|Drop 16 Bbmf|Outro 4 c",
        "Liquid": "Intro 8 cm~|Groove 8 lbcm|Drop 16 Bbcmf|Break 8 cm>u|Drop 16 Bbcmf|Outro 8 cm~",
        "Switch up": "Intro 8 t|Drop 8 Bbf|Drop 8 Bbcmf|Break 8 c~u|Drop 8 Bbmf|Drop 8 Bbcmf|"
        "Outro 4 t",
    },
    "lofi": {
        "Tape loop": "Intro 4 c~|Loop 8 Bbc|Loop 8 Bbcm|Breather 4 cm|Loop 8 Bbcm|Outro 4 c~",
        "Rainy day": "Intro 8 cm~|Loop 16 lbcm|Loop 8 Bbc|Outro 8 cm~",
        "Beat tape": "Loop 8 Bbcf|Loop 8 Bbcmf|Breather 4 bm|Loop 8 Bbcmf|Outro 4 l",
        "Slow wake": "Intro 4 m|Loop 4 cm|Loop 8 lbcm|Loop 16 Bbcmf|Outro 4 c~",
    },
    "boombap": {
        "Sixteens": "Intro 4 cm|Verse 16 Bbcf|Hook 8 Bbcmf|Verse 16 Bbcf|Hook 8 Bbcmf|Outro 4 Bb",
        "Dig in": "Intro 4 B|Verse 8 Bbf|Hook 8 Bbcmf|Verse 8 Bbcf|Hook 8 Bbcmf|Outro 4 cm~",
        "Beat switch": "Intro 4 m~|Verse 16 Bbcf|Break 4 l|Hook 8 Bbcmf|Verse 8 Bbmf|Outro 8 lc",
        "Cut and scratch": "Intro 2 c|Hook 8 Bbcmf|Verse 16 Bbf|Hook 8 Bbcmf|Outro 2 c",
    },
    "futurebass": {
        "Big chorus": "Intro 4 m|Verse 8 lcm|Build 4 cmu>|Drop 8 Bbcmf|Verse 8 lbm|Build 4 cmu>|"
        "Drop 16 Bbcmf|Outro 4 c~",
        "Straight to it": "Build 4 cu>|Drop 8 Bbcmf|Break 8 cm~|Build 4 tcmu>|Drop 16 Bbcmf",
        "Soft landing": "Intro 8 cm~|Build 8 tcmu>|Drop 16 Bbcmf|Outro 8 cm~",
        "Chop drop": "Intro 4 c~|Verse 8 tbc|Build 4 tmu>|Drop 8 Bbcf|Drop 8 Bbcmf|Outro 4 m",
    },
    "synthwave": {
        "Night drive": "Intro 8 bc>|Verse 8 kbcf|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|"
        "Outro 8 bc~",
        "Title screen": "Intro 8 cm~|Chorus 8 Bbcmf|Verse 8 kbf|Bridge 8 cm>u|Chorus 16 Bbcmf",
        "Chase": "Intro 4 b|Verse 8 Bbf|Chorus 8 Bbcmf|Break 4 b|Verse 8 Bbcf|Chorus 16 Bbcmf|"
        "Outro 4 b",
        "Credits": "Intro 8 c~|Verse 16 lbcm|Chorus 16 Bbcmf|Outro 16 cm~",
    },
    "reggaeton": {
        "Perreo": "Intro 4 m|Verse 8 Bbf|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|Outro 4 tb",
        "Hook up front": "Chorus 8 cmtu>|Chorus 8 Bbcmf|Verse 16 Bbcf|Chorus 8 Bbcmf|Outro 4 c",
        "Slow wine": "Intro 8 cm~|Verse 8 lbc|Build 4 lcu>|Chorus 16 Bbcmf|Break 4 tm|"
        "Chorus 8 Bbcmf",
        "Dembow only": "Intro 4 B|Verse 8 Bbf|Chorus 8 Bbcmf|Break 4 B|Chorus 16 Bbcmf|Outro 4 B",
    },
    "afrobeats": {
        "Sunday groove": "Intro 4 tc|Verse 8 lbcf|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|"
        "Outro 8 tcm",
        "Call and answer": "Intro 4 m|Verse 4 lbc|Answer 4 Bbcmf|Verse 4 lbc|Answer 4 Bbcmf|"
        "Break 4 tm|Chorus 16 Bbcmf|Outro 4 tc",
        "Percussion jam": "Intro 8 t|Verse 8 tbc|Chorus 8 Bbcmf|Break 8 tb|Chorus 16 Bbcmf|"
        "Outro 4 t",
        "Sweet keys": "Intro 8 c~|Chorus 8 Bbcmf|Verse 16 lbcf|Chorus 8 Bbcmf|Outro 4 cm~",
    },
    "amapiano": {
        "Log drum wait": "Intro 16 tc|Groove 8 ktcf|Drop 16 Bbcf|Break 8 cm~|Drop 16 Bbcmf|"
        "Outro 8 tc",
        "Yanos party": "Intro 8 kt|Drop 8 Bbf|Drop 8 Bbcmf|Break 8 tcm>u|Drop 16 Bbcmf|Outro 8 kt",
        "Private school": "Intro 8 cm~|Groove 16 ltcm|Drop 16 Bbcmf|Outro 16 tcm~",
        "Bass in, bass out": "Intro 8 tc>|Drop 8 Bbcf|Break 4 tc|Drop 8 Bbcmf|Break 4 tm|"
        "Drop 8 Bbcmf|Outro 4 t",
    },
    "garage": {
        "White label": "Intro 8 kt|Verse 8 Bbf|Drop 16 Bbcf|Break 8 cm~u|Drop 16 Bbcmf|Outro 8 tb",
        "Vocal dub": "Intro 4 cm~|Verse 16 Bbcf|Build 4 cmu>|Drop 16 Bbcmf|Break 4 tb|Drop 8 Bbcmf|"
        "Outro 4 t",
        "Rewind": "Intro 4 cu>|Drop 8 Bbcmf|Break 4 m~|Build 4 tcmu>|Drop 16 Bbcmf|Verse 8 lbc|"
        "Drop 8 Bbcmf|Outro 4 kt",
        "Bass alone": "Intro 8 tb|Drop 16 Bbf|Break 8 c>|Drop 16 Bbcmf|Outro 8 tb",
    },
    "jersey": {
        "Kicks first": "Intro 4 k|Drop 8 Bbf|Drop 8 Bbcmf|Break 8 cm~u|Drop 16 Bbcmf|Outro 4 k",
        "Chop, then drop": "Intro 4 m~|Build 4 cmu>|Drop 8 Bbcmf|Verse 8 lbc|Build 4 tmu>|"
        "Drop 16 Bbcmf|Outro 4 m",
        "Party tool": "Intro 8 kt|Groove 8 Bbf|Drop 8 Bbcmf|Break 4 c>u|Drop 8 Bbcmf|Outro 8 kt",
        "Slow song first": "Intro 8 cm~|Verse 8 cbm>u|Drop 16 Bbcmf|Break 4 c~|Drop 8 Bbcmf|"
        "Outro 4 cm~",
    },
    "phonk": {
        "Straight to the bell": "Intro 4 m~|Drop 16 Bbmf|Break 4 cm~u|Drop 16 Bbcmf|Outro 4 m",
        "Night lap": "Intro 8 cm~|Drop 8 Bbcmf|Verse 8 lbm|Break 4 cu>|Drop 16 Bbcmf|Outro 4 c~",
        "Tape side B": "Intro 4 c|Verse 16 Bbcf|Hook 8 Bbcmf|Verse 8 Bbf|Hook 8 Bbcmf|Outro 4 lc~",
        "Two gears": "Intro 4 tm|Drop 8 Bbmf|Break 4 b|Drop 8 Bbcmf|Break 8 cm~u|Drop 16 Bbcmf",
    },
    "afrohouse": {
        "Drums at dusk": "Intro 8 t|Groove 16 Bf|Groove 8 Bbf|Break 8 cm~|Drop 16 Bbcmf|Outro 8 t",
        "Slow fire": "Intro 8 ktc~|Groove 8 ktb|Drop 16 Bbcf|Break 8 c>u|Drop 16 Bbcmf|Outro 8 kt",
        "Call the dancers": "Intro 4 tm|Groove 8 Bbf|Drop 8 Bbcmf|Break 8 tm~|Build 4 tcmu>|"
        "Drop 16 Bbcmf|Outro 8 t",
        "Long way round": "Intro 8 kt|Groove 16 ktbc~|Break 8 cm>u|Drop 24 Bbcmf|Outro 8 ktb",
    },
    "rnb": {
        "After midnight": "Intro 4 c~|Verse 8 lbc|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|"
        "Bridge 4 cm~|Outro 4 c~",
        "Slow dance": "Intro 4 cm~|Verse 16 Bbcf|Chorus 8 Bbcmf|Bridge 8 cb~|Chorus 8 Bbcmf",
        "No hurry": "Intro 8 cm~|Verse 8 Bbc|Chorus 16 Bbcmf|Outro 8 cm~",
        "Straight to the hook": "Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|Bridge 4 m~|"
        "Chorus 8 Bbcmf|Outro 4 lc~",
    },
    "disco": {
        "Twelve inch": "Intro 8 kt|Groove 8 ktb|Verse 8 Bbcf|Chorus 16 Bbcmf|Break 8 tb|"
        "Chorus 16 Bbcmf|Outro 8 kt",
        "Mirror ball": "Intro 4 cm~|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|Break 8 tbu|"
        "Chorus 16 Bbcmf|Outro 4 Bb",
        "Strings first": "Intro 8 cm>|Verse 16 Bbcf|Chorus 8 Bbcmf|Bridge 4 cb|Chorus 16 Bbcmf|"
        "Outro 4 tb",
        "Bass break": "Intro 4 kb|Verse 8 Bbcf|Chorus 8 Bbcmf|Break 8 kbu|Chorus 16 Bbcmf|Outro 8 kb",  # noqa: E501
    },
    "dubstep": {
        "Two rooms": "Intro 8 tc~|Build 8 cmu>|Drop 16 Bbmf|Break 8 cm~|Build 4 tcu>|"
        "Drop 16 Bbcmf|Outro 4 c~",
        "Deep end": "Intro 16 tc~|Drop 16 Bbf|Break 8 cm~|Drop 16 Bbcmf|Outro 8 tb",
        "Quick switch": "Intro 4 m~|Build 4 cmu>|Drop 8 Bbf|Drop 8 Bbcmf|Break 8 c~u|Drop 8 Bbmf|"
        "Drop 8 Bbcmf|Outro 4 c",
        "Sub pressure": "Intro 8 lc~|Groove 8 Bb|Drop 16 Bbcf|Break 4 m~|Build 4 tcmu>|"
        "Drop 16 Bbcmf|Outro 8 lb",
    },
    "cinematic": {
        "One long climb": "Intro 8 c~|Theme 8 cm~|Rise 8 lbcm|Rise 4 lbcmu>|Climax 16 Bbcmf|"
        "Outro 8 cm~",
        "Trailer": "Intro 4 m~|Theme 8 lbc>|Stop 4 c~u|Climax 8 Bbcmf|Stop 4 m~u|Climax 16 Bbcmf",
        "Journey": "Intro 8 c~|Theme 16 lbcm|Quiet 8 cm~|Rise 8 tbcu>|Climax 16 Bbcmf|Outro 8 c~",
        "Drums in the dark": "Intro 8 t|Theme 8 lbm|Rise 8 Bbcf|Quiet 4 c~u|Climax 16 Bbcmf|"
        "Outro 4 m~",
    },
}  # fmt: skip
ANY = {
    "Slow burn": "Intro 8 c~|Verse 8 tc>|Verse 8 ltbc|Build 4 tbcu>|Drop 16 Bbcmf|Outro 8 c~",
    "Drop first": "Drop 8 Bbcmf|Verse 8 lbc|Build 4 cmu>|Drop 16 Bbcmf|Outro 4 c~",
    "Stop and go": "Intro 4 k|Groove 8 Bbcf|Break 4 m~|Groove 8 Bbcf|Break 4 cu>|Drop 16 Bbcmf|"
    "Outro 4 k",
    "Verse and chorus": "Intro 4 c|Verse 8 lbcf|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|"
    "Bridge 4 cm~u|Chorus 8 Bbcmf|Outro 4 c",
}  # fmt: skip

# Nobody has measured these genres yet: what published guides say, as they say it
GUIDES: dict[str, dict[str, Any]] = {
    "drill": {
        "what": "a producer's template",
        "by": "BeatsToRapOn",
        "facts": ["The hook opens it, with full drums and bass", "Hooks are 8 bars, verses 16",
                  "80 bars in all", "Nobody has published measurements of drill yet"],
        "forms": {"Hooks and sixteens": "Intro 8 cm~|Hook 8 Bbcmf|Verse 16 Bbcf|Hook 8 Bbcmf|"
                  "Verse 16 Bbf|Bridge 8 cm~u|Hook 8 Bbcmf|Outro 8 lc~"},
    },
    "amapiano": {
        "what": "a producer's template",
        "by": "BeatsToRapOn and Native Instruments",
        "facts": ["The log drum waits 24 to 32 bars or more", "Something changes every 4 or 8 bars",
                  "Tracks of 6 to 8 minutes are common",
                  "Nobody has published measurements of amapiano yet"],
        "forms": {"Wait for the log drum": "Intro 16 t|Foundation 16 ktc|Development 16 ltcm|"
                  "Log drum 32 Bbcmf|Break 16 cm~|Log drum 32 Bbcmf|Outro 16 tc",
                  "Short version": "Intro 8 t|Foundation 16 ktc|Development 16 ltcm|"
                  "Log drum 16 Bbcmf|Break 8 cm~|Log drum 16 Bbcmf|Outro 8 tc"},
    },
    "afrobeats": {
        "what": "a genre guide: the order is theirs, the lengths are ours",
        "by": "Melodigging",
        "facts": ["Verses lead into a pre-chorus", "One bridge or another chorus near the end",
                  "Nobody has published measurements of afrobeats yet"],
        "forms": {"Verse to chorus": "Intro 4 tc|Verse 8 lbcf|Pre-chorus 4 lbcu|Chorus 8 Bbcmf|"
                  "Verse 8 Bbcf|Pre-chorus 4 lbcu|Chorus 8 Bbcmf|Bridge 8 tcm|Chorus 8 Bbcmf|"
                  "Outro 4 tc"},
    },
    "lofi": {
        "what": "a genre guide: the order is theirs, the lengths are ours",
        "by": "Native Instruments",
        "facts": ["One thing changes every 4 or 8 bars", "Most run 1 to 3 minutes",
                  "Often one breakdown before the loop returns",
                  "Nobody has published measurements of lo-fi yet"],
        "forms": {"One loop, one break": "Intro 4 c~|Loop 8 lbc|Loop 8 Bbcm|Loop 8 Bbcmf|"
                  "Break 4 cm~|Loop 8 Bbcmf|Outro 4 c~"},
    },
}  # fmt: skip


def known(genre: str) -> dict[str, str]:
    """How released tracks of a genre are arranged; or, unmeasured, how guides say they are."""
    if genre in GUIDES:
        return dict(GUIDES[genre]["forms"])
    return {f["name"]: f["form"] for f in measured(genre).get("forms", [])}


def measured(genre: str) -> dict[str, Any]:
    """What was measured on a genre's tracks; for a later one, on the closest that has any."""
    if genre in MEASURED:
        return MEASURED[genre]
    if genre in scores.NEAREST and genre != "cinematic":  # nothing like a film's music was
        return {**MEASURED[scores.near(genre, MEASURED)], "close": True}
    return {}


@dataclass(frozen=True)
class Part:
    """One section of a form while it's being worked on."""

    name: str
    bars: int
    layers: str
    late: str = ""  # layers that only come in halfway


def forms(genre: str) -> dict[str, str]:
    return {**scores.forms(genre), **known(genre), **FORMS.get(genre, {}), **ANY}


def parse(form: str) -> list[Part]:
    out: list[Part] = []
    for text in form.split("|"):
        name, bars, layers = text.strip().rsplit(" ", 2)
        out.append(Part(name, int(bars), layers))
    return out


def phrase(bars: float) -> int:
    """The nearest length people count in: 4 bars, then eights: a DJ can't mix a 12 or a 20."""
    return 4 if bars < 6 else max(8, math.floor(bars / 8 + 0.5) * 8)


def shorter(parts: list[Part], most: int) -> list[Part]:
    """The same proportions in `most` bars or so: released club tracks run past 200."""
    if sum(p.bars for p in parts) > most:
        parts = fewer(parts, most)
    total, by = sum(p.bars for p in parts), 1.0
    out = list(parts)
    while sum(p.bars for p in out) > most and by > 0.02:
        by *= min(0.95, most / total) if by == 1.0 else 0.95
        out = [replace(p, bars=min(p.bars, _scaled(p, by, most))) for p in parts]
    return out


def _scaled(p: Part, by: float, most: int) -> int:
    return max(phrase(p.bars * by), _least(p, most))


def _least(p: Part, most: int) -> int:
    """How short a section can get: a drop has to land."""
    return min(p.bars, 16 if "B" in p.layers and most >= 64 else 4)


def fewer(parts: list[Part], most: int) -> list[Part]:
    """Said once instead of three times: a short version drops repeats before it cuts phrases."""
    out = list(parts)
    while len(out) > max(3, most // 8) or sum(_least(p, most) for p in out) > most * 0.75:
        names = [p.name for p in out]
        pairs = [tuple(names[i : i + 2]) for i in range(len(names) - 1)]
        again = [i for i, x in enumerate(pairs) if i and x in pairs[:i]]
        twice = [i for i, x in enumerate(names) if i and x in names[:i]]
        if again:
            del out[again[-1] : again[-1] + 2]
        elif twice:
            del out[twice[-1]]
        else:
            break
    return out


def vary(parts: list[Part], rnd: random.Random, length: str | None) -> list[Part]:
    """The same idea, another way: what comes in late, what sits out, how long it all is."""
    out = list(parts)
    for i, p in enumerate(out):
        if p.bars >= 8 and rnd.random() < 0.4:
            late = [x for x in "mcbt" if x in p.layers]
            if len(set(p.layers) & set("kltBbcm")) >= 3 and late:
                out[i] = p = replace(p, late=rnd.choice(late))
        rests = [x for x in "cb" if x in p.layers]
        if i and "m" not in p.layers and "B" in p.layers and rests and rnd.random() < 0.2:
            out[i] = p = replace(p, layers=p.layers.replace(rnd.choice(rests), ""), late="")
        before_big = i + 1 < len(out) and "B" in out[i + 1].layers and "B" not in p.layers
        if before_big and "u" not in p.layers and p.bars >= 4 and rnd.random() < 0.35:
            out[i] = replace(p, layers=p.layers + "u")
    if length is None:
        return out  # as long as the form is written
    low, high = LENGTHS[length]
    if sum(p.bars for p in out) > 1.5 * high:
        out = shorter(out, high)
    for _ in range(24):
        total = sum(p.bars for p in out)
        if total > high:
            big = max(p.bars for p in out)
            if big <= 4:
                break
            i = rnd.choice([i for i, p in enumerate(out) if p.bars == big])
            out[i] = replace(out[i], bars=phrase(big / 2) if phrase(big / 2) < big else 4)
        elif total < low:
            full = [i for i, p in enumerate(out) if "B" in p.layers and p.bars <= 16]
            i = rnd.choice(full or list(range(len(out))))
            if out[i].bars >= 16 and i > 0 and total + out[i - 1].bars + out[i].bars <= high:
                out[i + 1 : i + 1] = [out[i - 1], out[i]]  # once more, with its lead-in
            elif total + out[i].bars <= high:
                out[i] = replace(out[i], bars=out[i].bars * 2)
            else:
                small = min(range(len(out)), key=lambda i: out[i].bars)
                out[small] = replace(out[small], bars=out[small].bars * 2)
        else:
            break
    return out


# ── sorting a song's patterns ──────────────────────────────────────────────


def digest(p: model.Pattern) -> str:
    doc = [p.bars, p.rows, p.notes, p.roll]
    return hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:12]


def _made(song: model.Project, new: model.Pattern) -> model.Pattern:
    """Add a pattern the arranger made, or bring an untouched earlier one up to date."""
    old = song.pattern(new.id)
    new.made = digest(new)
    if old is None:
        song.patterns.append(new)
        return new
    if old.made == digest(old):  # nobody edited it by hand
        for k in ("bars", "rows", "notes", "roll", "made"):
            setattr(old, k, getattr(new, k))
    return old


def _only(p: model.Pattern, keys: set[str], pid: str, name: str, color: str) -> model.Pattern:
    def pick(part: dict[str, Any]) -> dict[str, Any]:
        return {k: list(v) for k, v in part.items() if k in keys}

    return model.Pattern(
        id=f"{MADE}{pid}-{p.id}", name=name, color=color, bars=p.bars,
        rows=pick(p.rows), notes=pick(p.notes), roll=pick(p.roll),
    )  # fmt: skip


@dataclass
class Kit:
    """The song's patterns by what they do. Values are takes of the same layer."""

    layers: dict[str, list[model.Pattern]] = field(default_factory=dict[str, list[model.Pattern]])
    voices: list[model.Clip] = field(default_factory=list[model.Clip])  # recordings stay put


TINT = {"drums": "#ff8a3d", "bass": "#a6f04f", "chords": "#a98bff", "lead": "#ff7ad9"}
LETTER = {"bass": "b", "chords": "c", "lead": "m"}


def channel_kind(song: model.Project, key: str, names: dict[str, str]) -> str:
    """'drums', 'bass', 'chords' or 'lead'."""
    name = names.get(key, "").lower()
    r = role(name)
    if r in DRUMS:
        return "drums"
    if r == "bass":
        return "bass"
    if "lead" in name or "melod" in name:
        return "lead"
    if "chord" in name or "pad" in name:
        return "chords"
    starts = [round(n[0], 1) + 1e4 * i for i, p in enumerate(song.patterns)
              for n in p.roll.get(key, [])]  # fmt: skip
    if r == "other" and not starts and not any(any(p.notes.get(key, [])) for p in song.patterns):
        return "drums"  # only ever its own sound, on steps
    return "chords" if starts and len(starts) / len(set(starts)) > 1.4 else "lead"


def sort_out(song: model.Project, names: dict[str, str]) -> Kit:
    out = Kit()
    recorded = {
        str(i) for i, r in enumerate(song.rack)
        if r.name.startswith("Recording") and r.sound.lower().endswith(".wav")
    }  # fmt: skip
    used = {c.pattern for a in song.every() for c in a.clips}
    own = [p for p in song.patterns if not p.id.startswith(MADE) and (p.rows or p.roll)]
    own = [p for p in own if p.id in used] or own
    kinds = {k: channel_kind(song, k, names) for p in own for k in (*p.rows, *p.roll)}
    drums: list[model.Pattern] = []
    for p in own:
        keys = {*p.rows, *p.roll}
        if keys <= recorded:
            out.voices += [c.model_copy() for c in song.clips if c.pattern == p.id]
            continue
        if song.genre and p.id in EXTRA:
            out.layers.setdefault(EXTRA[p.id], []).append(p)
            continue
        groups: dict[str, set[str]] = {}
        for k in sorted(keys):
            groups.setdefault(kinds[k], set()).add(k)
        for kind, some in groups.items():
            part = p
            if len(groups) > 1:  # a loop with everything in it
                part = _made(song, _only(p, some, kind, f"{p.name} {kind}", TINT[kind]))
            if kind == "drums":
                drums.append(part)
            else:
                out.layers.setdefault(LETTER[kind], []).append(part)
    if "c" not in out.layers and len(out.layers.get("m", [])) > 1:
        out.layers["c"] = [out.layers["m"].pop(0)]
    if drums:
        _drums(song, drums, names, out)
    return out


def _hits(p: model.Pattern) -> float:
    notes = sum(sum(1 for v in row if v) for row in p.rows.values())
    return (notes + sum(len(r) for r in p.roll.values())) / p.bars


def _drums(
    song: model.Project, drums: list[model.Pattern], names: dict[str, str], out: Kit
) -> None:
    plain = [p for p in drums if "fill" not in p.name.lower()] or drums
    full = max(plain, key=_hits)
    strong = [p for p in plain if _hits(p) >= 0.75 * _hits(full)]
    out.layers["B"] = [full, *(p for p in strong if p is not full)]
    keys = {*full.rows, *full.roll}
    by = {k: role(names.get(k, "")) for k in keys}
    kick = {k for k in keys if by[k] == "kick"}
    hard = {k for k in keys if by[k] in ("snare", "clap")}

    def part(some: set[str], pid: str, name: str) -> list[model.Pattern]:
        if some == keys:
            return [full]
        return [_made(song, _only(full, some, pid, name, full.color))]

    out.layers["k"] = part(kick or hard or keys, "kick", "Kick only")
    out.layers["t"] = part(keys - kick - hard or hard or keys, "tops", "Tops")
    thin = [p for p in plain if not any(p is s for s in strong)]
    out.layers["l"] = (
        [min(thin, key=_hits)] if thin else part(keys - kick or keys, "light", "Light")
    )
    fills = [p for p in drums if "fill" in p.name.lower() and p is not full]
    snare = min(hard or kick or keys, key=int)
    out.layers["f"] = fills or [_made(song, _fill(full, kick | hard, snare))]
    steps = [0] * 64
    for at in (*range(0, 32, 4), *range(32, 48, 2), *range(48, 64)):
        steps[at] = round(48 + 68 * at / 63)
    pitch = next((n for n in full.notes.get(snare, []) if n), 0)
    roll = model.Pattern(
        id=f"{MADE}roll-{full.id}", name="Build-up", color="#ff6370", bars=4, rows={snare: steps},
        notes={snare: [pitch if v else 0 for v in steps]} if pitch else {},
    )  # fmt: skip
    out.layers["u"] = [_made(song, roll)]


def _fill(full: model.Pattern, stops: set[str], on: str) -> model.Pattern:
    """The end of the beat, with a snare run instead of the kick."""
    p = _only(full, {*full.rows, *full.roll}, "fill", "Fill", "#ff6370")
    end = p.steps()
    for k in stops:
        if k in p.rows:
            p.rows[k] = [v if i < end - 8 else 0 for i, v in enumerate(p.rows[k])]
        if k in p.roll:
            p.roll[k] = [n for n in p.roll[k] if n[0] < end - 8]
    run = [70, 0, 80, 0, 90, 96, 104, 116]
    if on in p.roll:
        note = full.roll[on][0][2] if full.roll[on] else model.ROOT
        p.roll[on] += [(end - 8 + i, 1.0, note, v) for i, v in enumerate(run) if v]
    else:
        p.rows[on] = (p.rows.get(on, []) + [0] * end)[: end - 8] + run
        pitch = next((n for n in p.notes.get(on, []) if n), 0)
        if pitch:
            p.notes[on] = (p.notes[on] + [0] * end)[: end - 8] + [pitch if v else 0 for v in run]
    return p


# ── from a form to clips ───────────────────────────────────────────────────

TRACKS = {"k": 0, "l": 0, "B": 0, "f": 0, "t": 1, "u": 1, "b": 2, "c": 3, "m": 4}
TRACK_NAMES = ["Drums", "Tops and builds", "Bass", "Chords", "Lead"]
# what a written genre song has besides (see scores.py), by the ids of its patterns. No form names
# these: they come in where they always do, so the second drop is bigger than the first.
EXTRA = {"pad": "p", "arp": "a", "counter": "n", "crash": "x", "riser": "r"}
TRACKS.update({"p": 5, "a": 6, "n": 7, "x": 8, "r": 8})
EXTRA_NAMES = ["Pad", "Arp", "Second voice", "Rises and hits"]


def _section(
    have: Kit, p: Part, start: float, take: int, after: Part | None = None, on: bool = False
) -> list[model.Clip]:
    """The clips of one section. `take`: how many like it came before; `after`: the next one;
    `on`: the one before was as full as this."""
    from fruitylang.studio.edits import new_id

    out: list[model.Clip] = []
    layers = {x for x in p.layers if have.layers.get(x)}
    if "B" in layers:
        layers -= {"k", "l", "t"}
    elif "l" in layers:
        layers -= {"k", "t"}
    if not layers & set("kltBbcm"):  # nothing it asks for is in this song
        melodic = {x for x in "cmb" if have.layers.get(x)}
        layers |= melodic or {"l"}

    def put(x: str, at: float, to: float, more: int = 0) -> None:
        takes = have.layers[x]
        if to - at > 0.01:
            pat = takes[(take + more) % len(takes)].id
            at += start
            out.append(
                model.Clip(
                    id=new_id("c"), pattern=pat, lane=TRACKS[x], start=at, bars=to + start - at
                )
            )

    roll = min(4, p.bars) if "u" in layers else 0
    fill = 0.0
    if "f" in layers and layers & {"B", "l", "k"} and p.bars >= 4:
        fill = min(have.layers["f"][take % len(have.layers["f"])].bars, p.bars / 2)
    for x in "kltBbcm":
        if x in layers:
            end = p.bars - (fill if x in "klB" else roll if x == "t" else 0)
            if x in "bm" and "p" in have.layers and p.bars >= 16 and len(have.layers[x]) > 1:
                mid = p.bars // 2  # a written song: the hook, then its answer
                put(x, mid / 2 if x in p.late else 0, mid)
                put(x, mid, end, 1)
                continue
            put(x, p.bars / 2 if x in p.late else 0, end)
    if fill:
        put("f", p.bars - fill, p.bars)
    if roll:
        put("u", p.bars - roll, p.bars)
        out[-1].offset = 4 - roll  # a short one is only its busy end
    full, half = "B" in layers, p.bars / 2 if p.bars >= 8 else 0
    calm = not layers & set("kltB")
    if "p" in have.layers and "c" in layers and (calm or "m" in layers or roll):
        put("p", 0, p.bars)
    if "a" in have.layers and (("m" in layers and full) or roll or p.name == "Outro"):
        put("a", half if full and not take else 0, p.bars)
    if "n" in have.layers and "m" in layers and full and (take or p.bars >= 16):
        put("n", 0 if take else half, p.bars)
    if "x" in have.layers and full and not on:
        for at in range(0, p.bars, 16):
            put("x", at, at + min(2, p.bars))
    if "r" in have.layers and after and "B" in after.layers and not full and p.bars >= 4:
        long = min(have.layers["r"][0].bars, p.bars)
        put("r", p.bars - long, p.bars)
    return out


def _sweep(parts: list[Part]) -> list[tuple[float, float, float]]:
    """The chords' filter over the whole arrangement: [beat, value, tension]."""
    pts: list[tuple[float, float, float]] = []
    at = 0.0
    for p in parts:
        end = at + p.bars * 4
        lo, hi = (0.5, 0.95) if ">" in p.layers else (0.58, 0.62) if "~" in p.layers else (1, 1)
        pts.append((at + 0.02 if pts else 0.0, lo, 0.0))
        pts.append((end - 0.02, hi, 0.3 if hi > lo else 0.0))
        at = end
    return pts


FILTERS = {"Fruity Filter": 0, "Pulp": 7}  # and which of its knobs is the cut-off


def _filter(song: model.Project) -> model.Target | None:
    """A Fruity Filter that already moves in this song, or a genre's own."""

    def is_filter(strip: model.Strip | None, slot: str) -> bool:
        fx = strip.effects.get(slot) if strip else None
        return fx is not None and fx.name.startswith(tuple(FILTERS))

    for a in song.all_automation():
        t = a.target
        if (
            t.on == "effect"
            and t.param in FILTERS.values()
            and is_filter(song.mixer.get(str(t.index)), str(t.slot))
        ):
            return t
    if song.genre:
        for key, strip in song.mixer.items():
            if strip.name == "Chords" and is_filter(strip, "0"):
                fx = strip.effects["0"]
                param = next(v for k, v in FILTERS.items() if fx and fx.name.startswith(k))
                return model.Target(on="effect", index=int(key), slot=0, param=param)
    return None


def signature(song: model.Project) -> str:
    """What the open arrangement holds, to tell whether someone worked on it."""
    rows = sorted(
        [c.pattern, c.lane, float(c.start), float(c.bars), float(c.offset), c.mute]
        for c in song.clips
    )
    autos = [
        [[[float(v) for v in p] for p in a.points], float(a.start), float(a.bars), a.mute]
        for a in song.automation
    ]
    marks = [[s.name, float(s.start), float(s.bars)] for s in song.sections]
    doc = json.dumps([rows, autos, marks])
    return hashlib.sha1(doc.encode()).hexdigest()[:12]


def free(name: str, taken: set[str]) -> str:
    return next(n for n in (name, *(f"{name} {i}" for i in range(2, 9999))) if n not in taken)


def base_name(name: str) -> str:
    head, _, tail = name.rpartition(" ")
    return head if tail.isdigit() and head else name


def add(song: model.Project, name: str, *, copy: bool) -> None:
    """A new arrangement, empty or a copy of the open one, opened."""
    from fruitylang.studio.edits import new_id

    if len(song.arrangements) >= MAX_ARRANGEMENTS:
        raise ValueError(f"a song can have {MAX_ARRANGEMENTS} arrangements: delete one first")
    here = next(a for a in song.every() if a.id == song.arrangement)
    new = model.Arrangement(id=new_id("arr"), name=free(name, {a.name for a in song.arrangements}))
    if copy:
        new.lanes = [x.model_copy() for x in here.lanes]
        new.clips = [c.model_copy(update={"id": new_id("c")}) for c in here.clips]
        new.sections = [s.model_copy() for s in here.sections]
        taken = {a.name for a in song.all_automation()}
        for a in here.automation:  # FL knows automation by its name
            twin = a.model_copy(deep=True, update={"id": new_id("a"), "name": free(a.name, taken)})
            taken.add(twin.name)
            new.automation.append(twin)
    at = next(i for i, a in enumerate(song.arrangements) if a.id == song.arrangement)
    song.arrangements.insert(at + 1, new)
    song.show(new.id)


def shuffle(
    song: model.Project,
    names: dict[str, str],
    rnd: random.Random,
    *,
    form: str | None = None,
    length: str | None = None,
    avoid: str = "",
    genre: str = "",
    most: int = 0,
    exact: bool = False,
) -> None:
    """Arrange the song's patterns anew. An arrangement somebody made is never written over: the
    result goes into a new one, and later shuffles replace that one until it's worked on or kept."""
    from fruitylang.studio.edits import new_id

    genre = genre or song.genre
    choices = forms(genre)
    if form is not None and form not in choices:
        raise ValueError(f"forms are {', '.join(choices)}")
    if length is not None and length not in LENGTHS:
        raise ValueError(f"lengths are {', '.join(LENGTHS)}")
    have = sort_out(song, names)
    if not have.layers:
        raise ValueError("there's nothing to arrange yet: make a beat or pick a genre first")
    here = next(a for a in song.arrangements if a.id == song.arrangement)
    last = {base_name(here.name), base_name(avoid)}
    own = {**known(genre), **FORMS.get(genre, {})}
    pool = list(own if own and rnd.random() < 0.85 else choices)  # mostly the genre's own
    name = form or rnd.choice([n for n in pool if n not in last] or pool)
    parts = parse(choices[name])
    if form is None or most:  # one asked for by name comes at its real length
        parts = shorter(parts, most or 104)
    if not exact:
        parts = vary(parts, rnd, length)
    target = _filter(song)
    if song.clips and not (song.take and song.take == signature(song)):
        add(song, name, copy=False)
    else:
        here.name = free(name, {a.name for a in song.arrangements if a is not here})
    old = song.automation[0] if song.automation else None
    song.clips, song.automation, song.sections = [], [], []
    at = 0
    seen: dict[str, int] = {}
    for i, p in enumerate(parts):
        kind = "Bm" if {"B", "m"} <= set(p.layers) else "B" if "B" in p.layers else p.name
        seen[kind] = seen.get(kind, -1) + 1
        after = parts[i + 1] if i + 1 < len(parts) else None
        on = i > 0 and "B" in parts[i - 1].layers and seen[kind] > 0
        song.clips += _section(have, p, at, seen[kind], after, on)
        song.sections.append(model.Section(name=p.name, start=at, bars=p.bars))
        at += p.bars
    more = EXTRA_NAMES if "x" in have.layers else EXTRA_NAMES[:3] if "p" in have.layers else []
    song.lanes = [model.Lane(name=n) for n in (*TRACK_NAMES, *more, "Automation")]
    moves = len(song.lanes) - 1
    if have.voices:  # what was recorded stays where it was sung
        rows = sorted({c.lane for c in have.voices})
        song.lanes += [model.Lane(name=f"Recording {i + 1}") for i in range(len(rows))]
        for c in have.voices:
            lane = moves + 1 + rows.index(c.lane)
            song.clips.append(c.model_copy(update={"id": new_id("c"), "lane": lane}))
    while len(song.lanes) < 8:
        song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
    if target is not None and any(x in p.layers for p in parts for x in ">~"):
        taken = {a.name for a in song.all_automation()}
        song.automation.append(
            model.Automation(
                id=old.id if old else new_id("a"),
                name=old.name if old else free("Chords filter", taken),
                target=target, points=_sweep(parts), lane=moves, start=0, bars=at,
            )
        )  # fmt: skip
    song.take = signature(song)


# ── sections: cutting and moving any arrangement, hand-made ones too ───────


def sections(song: model.Project) -> list[model.Section]:
    """The open arrangement as back-to-back sections: its own, or found by what plays when."""
    total = song.length() if song.clips or song.automation else 0
    if not total:
        return []
    marks = sorted({s.start: s.name for s in song.sections if s.start < total}.items())
    if not marks:
        return _found(song, total)
    if marks[0][0] > 0:
        marks.insert(0, (0.0, "Start"))
    ends = [m[0] for m in marks[1:]] + [float(total)]
    return [
        model.Section(name=n, start=a, bars=b - a)
        for (a, n), b in zip(marks, ends, strict=True)
    ]  # fmt: skip


def _found(song: model.Project, total: int) -> list[model.Section]:
    def sounding(bar: int) -> frozenset[str]:
        return frozenset(
            c.pattern for c in song.clips
            if not c.mute and c.start < bar + 1 and c.start + c.bars > bar
        )  # fmt: skip

    playing = [sounding(b) for b in range(total)]
    cuts = [0] + [b for b in range(4, total, 4) if playing[b] != playing[b - 4] and total - b >= 2]
    spans = list(zip(cuts, [*cuts[1:], total], strict=True))
    weight = [max(len(playing[b]) for b in range(a, z)) for a, z in spans]
    top, end = max(weight), len(spans) - 1
    out: list[model.Section] = []
    for i, ((a, z), w) in enumerate(zip(spans, weight, strict=True)):
        name = "Main" if w == top else "Break" if i and w < weight[i - 1] else "Verse"
        if w < top and i in (0, end):
            name = "Intro" if i == 0 else "Outro"
        out.append(model.Section(name=name, start=a, bars=z - a))
    return out


def _value(points: list[tuple[float, float, float]], beat: float) -> float:
    last = points[0]
    for p in points:
        if p[0] >= beat:
            span = p[0] - last[0]
            return p[1] if span <= 0 else last[1] + (p[1] - last[1]) * (beat - last[0]) / span
        last = p
    return last[1]


def _cut(song: model.Project, at: float) -> None:
    """Split every clip that plays across this bar."""
    from fruitylang.studio.edits import new_id

    size = {p.id: p.bars for p in song.patterns}
    for c in list(song.clips):
        if c.start + 1e-6 < at < c.start + c.bars - 1e-6:
            rest = {
                "id": new_id("c"), "start": at, "bars": round(c.start + c.bars - at, 6),
                "offset": round((c.offset + at - c.start) % size.get(c.pattern, 1), 6),
            }  # fmt: skip
            song.clips.append(c.model_copy(update=rest))
            c.bars = round(at - c.start, 6)


def restack(song: model.Project, plan: list[tuple[str, float, float]]) -> None:
    """Lay stretches of the open arrangement (name, start, bars) one after another."""
    from fruitylang.studio.edits import new_id

    total = song.length()
    if sum(bars for _n, _s, bars in plan) > model.MAX_BARS:
        raise ValueError(f"that would be longer than {model.MAX_BARS} bars")
    for _name, start, bars in plan:
        _cut(song, start)
        _cut(song, start + bars)
    clips: list[model.Clip] = []
    marks: list[model.Section] = []
    used: set[str] = set()
    at = 0.0
    for name, start, bars in plan:
        for c in song.clips:
            if start - 1e-6 <= c.start < start + bars - 1e-6:
                cid = new_id("c") if c.id in used else c.id
                used.add(cid)
                put = round(at + c.start - start, 6)
                clips.append(c.model_copy(update={"id": cid, "start": put}))
        marks.append(model.Section(name=name, start=at, bars=bars))
        at += bars
    for auto in song.automation:
        new, pts = 0.0, list[tuple[float, float, float]]()
        whole = auto.start == 0 and auto.bars >= total - 1 and len(auto.points) > 1
        for _name, start, bars in plan:
            if not whole:  # a short one goes where its start goes
                if start <= auto.start < start + bars:
                    auto.start = round(new + auto.start - start, 6)
                    break
                new += bars
                continue
            a, z = start * 4, (start + bars) * 4
            inside = [p for p in auto.points if a + 0.03 < p[0] < z - 0.03]
            pts.append((new + 0.02 if pts else 0.0, _value(auto.points, a + 0.021), 0.0))
            pts += [(new + p[0] - a, p[1], p[2]) for p in inside]
            new += bars * 4
            pts.append((new - 0.02, _value(auto.points, z - 0.021), 0.0))
        if whole:
            auto.points, auto.bars = pts, at
    song.clips, song.sections = clips, marks


def change_section(
    song: model.Project, names: dict[str, str], rnd: random.Random, how: str, at: int,
    to: int | None = None, name: str | None = None,
) -> None:  # fmt: skip
    """move, double, halve, repeat, remove, rename or shuffle one section."""
    now = sections(song)
    if not 0 <= at < len(now):
        raise ValueError("there's no such section")
    plan = [(s.name, s.start, s.bars) for s in now]
    this = plan[at]
    match how:
        case "move":
            plan.pop(at)
            plan.insert(max(0, min(len(plan), int(to or 0))), this)
        case "repeat" | "double":
            plan.insert(at + 1, this)
        case "halve":
            if this[2] < 2:
                raise ValueError("it's only one bar long")
            half = (this[2] + 1) // 2
            if half > 4:  # 20 bars become 8, not 10: whole phrases
                half = max(4, half // 4 * 4)
            plan[at] = (this[0], this[1] + this[2] - half, half)  # its end leads into the next
        case "remove":
            if len(plan) < 2:
                raise ValueError("it's the only section")
            plan.pop(at)
        case "rename":
            now[at].name = (name or "").strip()[:40] or this[0]
            song.sections = now
            return
        case "shuffle":
            _reroll(song, names, rnd, now, at)
            return
        case _:
            raise ValueError("a section can move, repeat, double, halve, remove, rename, shuffle")
    restack(song, plan)
    if how == "double":
        song.sections[at].bars += song.sections.pop(at + 1).bars


def _reroll(
    song: model.Project, names: dict[str, str], rnd: random.Random, now: list[model.Section],
    at: int,
) -> None:  # fmt: skip
    """Other layers for one section, the rest untouched."""
    s = now[at]
    if s.start != int(s.start) or s.bars != int(s.bars):
        raise ValueError("this section doesn't start and end on a bar")
    have = sort_out(song, names)
    if not have.layers:
        raise ValueError("there's nothing to arrange yet")
    _cut(song, s.start)
    _cut(song, s.start + s.bars)
    recorded = {c.pattern for c in have.voices}
    inside = [
        c for c in song.clips
        if s.start <= c.start < s.start + s.bars and c.pattern not in recorded
    ]  # fmt: skip

    def looks(clips: list[model.Clip]) -> set[tuple[str, float, float]]:
        return {(c.pattern, round(c.start, 2), round(c.bars, 2)) for c in clips}

    pool = [p for f in forms(song.genre).values() for p in parse(f)]
    same = [p for p in pool if p.name == s.name] or pool
    made = inside
    for tries in range(40):
        p = replace(rnd.choice(same if tries < 12 else pool), bars=int(s.bars))
        made = _section(have, vary([p], rnd, None)[0], s.start, rnd.randrange(4))
        if looks(made) != looks(inside):
            break
    gone = {c.id for c in inside}
    song.clips = [c for c in song.clips if c.id not in gone] + made
    while len(song.lanes) <= max(c.lane for c in made):
        song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
    song.sections = now


# ── one door for the Studio, Claude and the API ────────────────────────────


def act(song: model.Project, e: dict[str, Any], names: Callable[[], dict[str, str]]) -> None:
    """Do one thing to the song's arrangements."""
    how = str(e.get("how") or "shuffle")
    rnd = random.Random(e.get("seed"))
    if e.get("section") is not None:
        to, name = e.get("to"), e.get("name")
        change_section(song, names(), rnd, how, int(e["section"]), to, name)
        return
    here = next(a for a in song.arrangements if a.id == song.arrangement)
    wanted = str(e.get("id") or song.arrangement)
    one = next((a for a in song.arrangements if wanted in (a.id, a.name)), None)
    if one is None:
        raise ValueError(f"there's no arrangement '{wanted}'")
    match how:
        case "shuffle":
            shuffle(
                song, names(), rnd, form=e.get("form") or None, length=e.get("length") or None,
                avoid=str(e.get("avoid") or ""), genre=str(e.get("genre") or ""),
                exact=bool(e.get("exact")),
            )  # fmt: skip
        case "new" | "copy":
            base = base_name(here.name) if how == "copy" else "Arrangement"
            add(song, str(e.get("name") or base), copy=how == "copy")
        case "keep":
            song.take = ""
        case "open":
            song.show(one.id)
        case "rename":
            one.name = str(e.get("name") or "").strip()[:60] or one.name
        case "delete":
            if len(song.arrangements) < 2:
                raise ValueError("a song needs at least one arrangement")
            i = [a.id for a in song.arrangements].index(one.id)
            if one.id == song.arrangement:
                song.show(song.arrangements[i - 1 if i else 1].id)
            song.arrangements.pop(i)
        case _:
            raise ValueError(
                "arrange can shuffle, new, copy, keep, open, rename or delete; with `section`, "
                "move, repeat, double, halve, remove, rename or shuffle"
            )


def listing(genre: str) -> dict[str, Any]:
    """The forms that suit a genre, for the Studio to draw: each with [name, bars, weight]s."""

    def weight(p: Part) -> int:
        return len(set(p.layers) & set("kltbcm")) + 3 * ("B" in p.layers)

    def card(name: str, form: str, **more: Any) -> dict[str, Any]:
        parts = parse(form)
        total = sum(p.bars for p in parts)
        return {"name": name, "bars": total, "parts": [[p.name, p.bars, weight(p)] for p in parts],
                **more}  # fmt: skip

    if genre in GUIDES:
        g = GUIDES[genre]
        real = {**g, "guide": True, "forms": [card(n, f) for n, f in g["forms"].items()]}
    elif m := measured(genre):
        real = {**m, "forms": [
            card(f["name"], f["form"], share=f["share"], like=f["like"]) for f in m["forms"]
        ]}  # fmt: skip
    else:
        real = None
    own = {**scores.forms(genre), **FORMS.get(genre, {}), **ANY}
    return {"genre": genre, "real": real, "forms": [card(n, f) for n, f in own.items()]}
