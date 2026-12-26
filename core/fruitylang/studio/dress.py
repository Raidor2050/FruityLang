# ruff: noqa: E501 -- lists of what people say
"""How a part of the Create tab is mixed, with FruityLang's own effects.

`dress`: a new part comes in finished: an EQ that keeps it out of the others' way, the bass held
steady, space around the tunes, a step back for the kick where the genre does that, and a master
that glues and lifts it all. `turn`: "more reverb", "muffle the drums", "dry", "pump the pads":
an effect by what people call it, onto a part, more of it, less of it, or gone.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from pathlib import Path

from fruitylang.studio import catalog, genres, model
from fruitylang.studio import patterns as re
from fruitylang.studio.record import free_insert

LOW = {"sub", "808", "bass", "log"}
FRONT = {"lead", "vocal", "sax", "flute", "brass", "winds"}
ECHO = {"lead", "pluck", "bell", "flute", "mallet", "vocal", "sax", "harp"}
# how much of the genre's hall each part gets (1: as much as a lead)
HALL = {"pad": 1.0, "strings": 1.0, "chords": 0.7, "stab": 0.6, "keys": 0.7, "organ": 0.6,
        "guitar": 0.6, "arp": 0.8, "bell": 1.1, "riser": 1.2, "impact": 1.3, "downer": 1.2,
        "siren": 1.0, "brass": 0.7, "winds": 0.9, "orchestra": 0.8, "braam": 0.8, "wardrums": 0.5}  # fmt: skip
_WET = {"mix": 1.0}
MOST = 10  # slots on a mixer track


def effect(name: str, mix: float = 1.0, knobs: dict[str, float] | None = None
           ) -> model.Effect | None:  # fmt: skip
    """One of FruityLang's effects, or None when its plugins aren't here."""
    try:
        preset = catalog.effect(name)
    except (ValueError, FileNotFoundError):
        return None
    return model.Effect(name=catalog.plugin_of(preset), preset=str(preset),
                        mix=max(0.0, min(1.0, mix)), knobs=dict(knobs or {}))  # fmt: skip


def strip_of(song: model.Project, ch: int) -> model.Strip:
    """The mixer track of a channel; it gets one of its own if it has none."""
    ins = song.rack[ch]
    if not ins.insert:
        ins.insert = free_insert(song, [])
        song.mixer[str(ins.insert)] = model.Strip(name=ins.name[:24], color=ins.color)
    return song.mixer.setdefault(str(ins.insert), model.Strip())


def _add(strip: model.Strip, fx: model.Effect | None) -> bool:
    slot = next((str(i) for i in range(MOST) if strip.effects.get(str(i)) is None), None)
    if fx is None or slot is None:
        return False
    strip.effects[slot] = fx
    strip.fresh = True
    return True


_NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def studio(song: model.Project, strip: model.Strip, preset: str) -> bool:
    """VoiceNox onto a take's mixer track, tuning to the song's key when it has one."""
    m = re.match(r"([A-G]#?) (major|minor)", song.key or "")
    knobs = (
        {"key": _NOTES.index(m[1]) / 11, "scale": (1 if m[2] == "major" else 2) / 6} if m else {}
    )
    return _add(strip, effect(f"VoiceNox: {preset}", 1.0, knobs))


def dress(song: model.Project, ch: int, part: str, genre: str, drum: str = "") -> None:
    """A new part's own mix. A track that already has effects is left as it is."""
    strip = strip_of(song, ch)
    if any(strip.effects.values()):
        return
    room, echo, hall, _ = genres.MIX[genre]
    bass, chords, lead, back, _ = genres.MIXED[genre]
    chain: list[tuple[str, float, dict[str, float]]] = []
    if drum:
        chain.append(("Paring: " + genres.CLEANS.get("snare" if drum in ("clap", "rim") else drum,
                                                     "Percussion, Clean"), 1.0, {}))  # fmt: skip
        if drum in ("snare", "clap", "rim", "tom"):
            chain.append(("Halo: Drum Room", max(0.06, room), {"mix": 1.0}))
        if drum in genres.HITS:
            ins = song.rack[ch]
            ins.volume = genres.fader(drum, ins.sound, ins.volume or 0.6)
    elif part in LOW:
        chain += [("Paring: " + bass, 1.0, {}),
                  (f"Grip: {'808' if bass.startswith('808') else 'Bass'}, Steady", 1.0, {})]  # fmt: skip
        if back:
            chain.append(("Breather: Classic Pump", back, {}))
    else:
        chain.append(("Paring: " + (lead if part in FRONT else chords), 1.0, {}))
        if part in ECHO:
            chain.append(("Boomerang: Dotted Eighth", echo, {"mix": 1.0}))
        chain.append(("Halo: Vocal Hall", hall * HALL.get(part, 0.8), {"mix": 1.0}))
        if back and part not in FRONT | ECHO:
            chain.append(("Breather: Classic Pump", back * 0.8, {}))
    for name, mix, knobs in chain:
        _add(strip, effect(name, mix, knobs))


def vocal(song: model.Project, ch: int, genre: str) -> None:
    """A recorded voice: cleaned, held steady and bright, with the song's own space round it."""
    strip = strip_of(song, ch)
    _, echo, hall, _ = genres.MIX[genre]
    for name, mix, knobs in (
        ("Paring: Vocal, Clear", 1.0, {}), ("Grip: Vocal, Up Front", 1.0, {}),
        ("Boomerang: Vocal Throw", echo * 0.6, _WET), ("Halo: Vocal Hall", hall * 0.6, _WET),
    ):  # fmt: skip
        _add(strip, effect(name, mix, knobs))


def finish(song: model.Project, genre: str) -> None:
    """The master of a song that has nothing but what Create made: glued, then lifted to where
    records of the genre are. A master with anything on it stays as it is."""
    if song.clips or any(song.mixer.get("0", model.Strip()).effects.values()):
        return
    strip = song.mixer.setdefault("0", model.Strip())
    _add(strip, effect("Grip: Bus Glue"))
    push = round(genres.PUSH[genre] / 18, 3)
    _add(strip, effect("Cold Press: " + genres.MIXED[genre][4], 1.0, {"push": push}))


# ── effects by what they are called ──────────────────────────────────────


@dataclass(frozen=True)
class Fx:
    label: str
    words: str  # a pattern: how it's asked for
    preset: str  # what goes on
    amount: float  # the mix it starts at
    knobs: dict[str, float] = field(default_factory=dict[str, float])
    kinds: tuple[tuple[str, str], ...] = ()  # said beside it -> another preset
    tunes: bool = False  # asked for without a part: the tunes, not the drums


FX: dict[str, Fx] = {
    "reverb": Fx("Reverb", r"reverbs?|verb|roomy|spacious|spacey|washed out|ambient|wetter",
                 "Halo: Vocal Hall", 0.35, _WET,
                 ((r"cathedral|church|huge|massive|giant", "Halo: Cathedral"),
                  (r"shimmer(ing|y)?|angelic|heavenly", "Halo: Shimmer"), (r"plate", "Halo: Bright Plate"),
                  (r"dark", "Halo: Dark Hall"), (r"small|short|room", "Halo: Warm Room"),
                  (r"frozen|endless|infinite", "Halo: Frozen"))),
    "delay": Fx("Delay", r"delays?|echo(es|ey)?|ping pong|slap ?back", "Boomerang: Dotted Eighth",
                0.3, _WET,
                ((r"slap ?back", "Boomerang: Slapback"), (r"ping pong", "Boomerang: Quarter Ping"),
                 (r"tape", "Boomerang: Tape Echo"), (r"dub", "Boomerang: Dub Siren"),
                 (r"wide", "Boomerang: Wide Eighths"), (r"reverse|backwards?", "Boomerang: Reverse Half"),
                 (r"endless|long", "Boomerang: Endless"))),
    "distortion": Fx("Distortion", r"distort(ed|ion)?|overdrive|overdriven|saturat(e|ed|ion)|fuzz(y)?|gritty|grit|"
                     r"dirtier|crunch(y|ier)?|clip(ped|ping)?|heavier", "Pulp: Clipped", 0.55, {},
                     ((r"saturat(e|ed|ion)", "Pulp: Tube Warmth"), (r"fuzz(y)?", "Pulp: Fuzz Box"),
                      (r"phonk", "Pulp: Phonk"), (r"torn|broken", "Pulp: Torn Speaker"))),
    "crush": Fx("Bit crush", r"bit ?crush(ed|er)?|crush(ed)?|8 bit|eight bit|retro game|pixel(ated)?|chiptune",
                "Pulp: Eight Bit", 0.6),
    "phone": Fx("Phone", r"(tele)?phone|radio|megaphone|walkie talkie|tinny", "Pulp: Phone Call", 1.0),
    "chorus": Fx("Chorus", r"chorus effect|chorused|wider|widen|stereo|detuned?|wide", "Drift: Wide Chorus", 0.6),
    "phaser": Fx("Phaser", r"phaser|phased|phasing", "Drift: Slow Phase", 0.7),
    "flanger": Fx("Flanger", r"flanger|flanged|jet", "Drift: Jet", 0.6),
    "tape": Fx("Tape", r"tape|cassette|wobbl(e|y|ier)|warbl(e|y)|nostalgic|lo ?fi effect",
               "Drift: Cassette", 0.8, {}, ((r"wobbl(e|y|ier)|warbl(e|y)", "Drift: Tape Wobble"),)),
    "vinyl": Fx("Vinyl", r"vinyl|crackle|record player", "Drift: Vinyl", 0.8),
    "pump": Fx("Sidechain", r"side ?chain(ed|ing)?|pump(ing|s|y)?|duck(ing|ed)?|breathe|breathing",
               "Breather: Classic Pump", 0.75, {},
               ((r"hard|heavy", "Breather: Hard Duck"), (r"gentle|soft|subtle", "Breather: Gentle Breath"),
                (r"slow", "Breather: Bar Swell"), (r"triplets?", "Breather: Triplets"))),
    "gate": Fx("Gate", r"gated?|chop(ped|py)?( up)?|trance gate|choppy", "Timepeel: Trance Gate", 1.0, {},
               ((r"eighths?", "Timepeel: Eighth Chop"),), tunes=True),
    "stutter": Fx("Stutter", r"stutter(s|ed|ing)?|glitch(y|ed|es)?|repeat effect", "Timepeel: Last Beat Stutter",
                  1.0, {}, ((r"machine gun|hard|crazy", "Timepeel: Machine Gun"),)),
    "punch": Fx("Compression", r"compress(ed|ion|or)?|punch(y|ier)?|knock(s|ing)?|smack|fatter|thicker sound|glue(d)?",
                "Grip: Punch", 0.8, {}, ((r"smash|parallel", "Grip: Parallel Smash"),)),
}  # fmt: skip

# what an EQ or a filter does: knobs of "Paring: Flat" (0.5 is flat), for one step more
TONES: dict[str, tuple[str, str, dict[str, float]]] = {
    "filter": ("Filter", r"muffl(e|ed)|underwater|low ?pass(ed)?|filter(ed)?|next door|distant|far away",
               {"hicut": -0.42}),
    "thin": ("Low cut", r"high ?pass(ed)?|cut the (lows?|bass|low end)|thin(ner)?|less (low end|lows|mud|muddy)|"
             r"muddy|boomy", {"locut": 0.38}),
    "bright": ("Brighter", r"brighter|brighten|more (treble|highs?|air|presence|sparkle)|crisper|sharper|airy|clearer",
               {"air": 0.14, "bite": 0.07}),
    "dark": ("Darker", r"darker|darken|less (treble|highs?|air)|duller|mellower|smoother",
             {"air": -0.18, "bite": -0.1}),
    "warm": ("Warmer", r"warmer|warm (it|that) up|rounder", {"body": 0.12, "air": -0.07}),
    "low": ("More low end", r"more (low end|lows|bottom|weight)|bassier|boomier|heavier low end",
            {"low": 0.16}),
    "soft": ("Less harsh", r"less harsh|harsh|piercing|shrill", {"bite": -0.16, "air": -0.05}),
}  # fmt: skip


def asked(t: str) -> tuple[str, str]:
    """The effect plain text asks for: (its key, the preset said beside it or ""), or two ""."""
    for key, (_, words, _) in TONES.items():
        if re.search(rf"\b(?:{words})\b", t):
            return key, ""
    at: list[tuple[int, str]] = []
    for key, fx in FX.items():
        m = re.search(rf"\b(?:{fx.words})\b", t)
        if m:
            at.append((-len(m.group()), key))
    if not at:
        return "", ""
    key = min(at)[1]
    return key, next((p for w, p in FX[key].kinds if re.search(rf"\b(?:{w})\b", t)), "")


def label(key: str) -> str:
    return TONES[key][0] if key in TONES else FX[key].label if key in FX else key


def _stem(fx: model.Effect) -> str:
    return re.split(r"[\\/]", fx.preset)[-1].rsplit(".", 1)[0].split(" · ")[0].lower()


def _slot(strip: model.Strip, key: str) -> str | None:
    """Where that effect already is on a mixer track."""
    if key in TONES:
        names = {"Paring: Flat"}
    else:
        names = {FX[key].preset, *(p for _, p in FX[key].kinds)}
        if key == "reverb":
            names.add("Halo: Drum Room")
    want = {tuple(n.lower().split(": ")) for n in names}
    return next((s for s, fx in strip.effects.items()
                 if fx and (fx.name.lower(), _stem(fx)) in want), None)  # fmt: skip


def turn(song: model.Project, ch: int, key: str, amount: float, preset: str = "") -> bool:
    """An effect on one part. `amount`: 1 on, or more of it; 2 a lot; -1 less; -9 gone. False when
    there's nothing to do."""
    if key not in FX and key not in TONES:
        raise ValueError(f"effects are {', '.join([*FX, *TONES])}")
    strip = strip_of(song, ch)
    at = _slot(strip, key)
    have = strip.effects.get(at) if at is not None else None
    if amount <= -9:
        if at is None:
            return False
        strip.effects[at] = None
        strip.fresh = True
        return True
    if key in TONES:
        return _tone(strip, have, TONES[key][2], amount)
    fx = FX[key]
    if have is None:
        if amount < 0:
            return False
        return _add(strip, effect(preset or fx.preset, fx.amount * (1.6 if amount > 1 else 1),
                                  fx.knobs))  # fmt: skip
    if preset and Path(preset.split(": ")[1].lower()).name != _stem(have):
        other = effect(preset, have.mix, fx.knobs)
        if other is not None and at is not None:
            strip.effects[at] = other
            strip.fresh = True
            return True
    was = have.mix
    have.mix = round(max(0.03, min(1.0, was * (0.6 if amount < 0 else 1.35 if amount <= 1 else 2)
                                   + (0.0 if amount < 0 else 0.04))), 3)  # fmt: skip
    have.on = have.fresh = True
    return have.mix != was


def _tone(strip: model.Strip, have: model.Effect | None, knobs: dict[str, float], by: float
          ) -> bool:  # fmt: skip
    at = {"locut": 0.0, "hicut": 1.0}
    lim = {"locut": (0.0, 0.7), "hicut": (0.3, 1.0)}
    if have is None:
        have = effect("Paring: Flat")
        if have is None or not _add(strip, have):
            return False
    moved = False
    for k, step in knobs.items():
        was = have.knobs.get(k, at.get(k, 0.5))
        lo, hi = lim.get(k, (0.08, 0.92))
        now = round(max(lo, min(hi, was + step * (0.5 if by > 1 else 1) * by)), 3)
        moved = moved or now != was
        have.knobs[k] = now
    have.on = have.fresh = True
    return moved


def dry(song: model.Project, ch: int) -> bool:
    """No echo, no space, nothing on top: what cleans and holds a part stays."""
    strip, did = strip_of(song, ch), False
    for slot, fx in list(strip.effects.items()):
        keeps = fx is None or (fx.name == "Paring" and _stem(fx) != "flat")
        if keeps or (fx is not None and fx.name in ("Grip", "Breather") and "steady" in _stem(fx)):
            continue
        strip.effects[slot] = None
        did = strip.fresh = True
    return did


def on(song: model.Project, ch: int) -> list[str]:
    """The names of the effects on a part that were asked for, for the page to show."""
    ins = song.rack[ch]
    strip = song.mixer.get(str(ins.insert or -1))
    if strip is None:
        return []
    with contextlib.suppress(KeyError):
        return [FX[k].label for k in FX if _slot(strip, k) is not None]
    return []
