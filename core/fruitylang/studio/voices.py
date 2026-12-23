"""Which sound plays a part of the Create tab, out of all of FruityLang's own instruments, and
how loud it goes.

"A bell" in a trap loop is one of Trapdoor's, "a sad guitar" is the Sad Guitar wherever it is, and
"another sound" goes through everything that can play that part. Each preset's loudness was
measured once (`tools/measure_sounds.py`), so a new part sits where that kind of part sits on a
record from its first note.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.studio import patterns as re
from fruitylang.studio import suite

# a part -> where its sounds are: (a preset group, what its name must have), the best first
WHERE: dict[str, tuple[tuple[str, str], ...]] = {
    "sub": (("Subs", ""), ("Basses", r"sub|round|redondo|sofa|soft")),
    "808": (("808", ""),),
    "bass": (("Basses", ""), ("Subs", "")),
    "log": (("Log Drums", ""), ("Basses", r"log|donk")),
    "lead": (("Leads", ""), ("Plucks", "")),
    "pad": (("Pads", ""), ("Choir", ""), ("Strings", "")),
    "chords": (("Keys", ""), ("Chords", ""), ("Pads", ""), ("Organs", ""),
               ("Pianos", "")),
    "stab": (("Stabs", ""), ("Chords", ""), ("Horns", "stab")),
    "pluck": (("Plucks", ""),),
    "arp": (("Arps", ""), ("Plucks", "")),
    "keys": (("Pianos", ""), ("Keys", ""), ("Organs", "")),
    "organ": (("Organs", ""), ("Keys", r"organ|drawbar"), ("Chords", "organ")),
    "bell": (("Bells", ""),),
    "mallet": (("Mallets", ""), ("Plucks", r"marimba|kalimba|mallet"), ("Bells", "vib")),
    "strings": (("Strings", ""), ("Pads", r"string"), ("Choir", "")),
    "guitar": (("Guitars", ""), ("Strings Plucked", r"guitar|strum"),
               ("Plucks", r"guitar|requinto|nylon")),
    "harp": (("Harps", ""), ("Strings Plucked", "harp"), ("Plucks", "harp"), ("Arps", "harp")),
    "vocal": (("Choir", ""), ("Leads", r"voc|vox|voz|chop|talkbox|voice|choir|diva"),
              ("Pads", "choir")),
    "brass": (("Brass and Winds", r"brass|horn|metales"), ("Horns", "")),
    "sax": (("Leads", "sax"), ("Brass and Winds", r"reed|sax")),
    "flute": (("Leads", r"flute|flauta|whistl"),),
    "riser": (("Effects", r"riser|sweep"),),
    "impact": (("Effects", "impact"), ("Stabs", "metal")),
    "downer": (("Effects", r"down|steam"),),
    "siren": (("Effects", "siren"), ("Leads", r"siren|alarm")),
}  # fmt: skip
# the sound a part starts with when neither words nor the genre say more
FIRST = {
    "sub": "Deep Sub", "808": "Long 808", "bass": "Reese", "log": "Classic Log",
    "lead": "Stadium Saw", "pad": "Warm Analog", "chords": "Velvet Rhodes",
    "stab": "Deep House Stab", "pluck": "Crystal Pluck", "arp": "Starlight Arp",
    "keys": "Studio Grand", "organ": "Sunday Organ", "bell": "Glass Bells",
    "mallet": "Warm Marimba", "strings": "Dusk Strings", "guitar": "Nylon Guitar",
    "harp": "Concert Harp", "vocal": "Silk Choir", "brass": "Big Horns", "sax": "Afro Sax",
    "flute": "Flute Dreams", "riser": "Riser", "impact": "Impact", "downer": "Downlifter",
    "siren": "Siren",
}  # fmt: skip
GENRE_OF = {  # the instrument made for a genre
    "Trapdoor": "trap", "Slidewinder": "drill", "House Keys": "house", "Skyhook": "trance",
    "Steelworks": "techno", "Breakneck": "dnb", "Rain Check": "lofi", "Cratedigger": "boombap",
    "Kaleido": "futurebass", "Sunset Grid": "synthwave", "Calor": "reggaeton",
    "Palmwine": "afrobeats", "Timber": "amapiano",
}  # fmt: skip
STYLES = {  # said beside a sound -> that genre's instrument
    "trap": "trap", "plugg": "trap", "drill": "drill", "house": "house", "trance": "trance",
    "techno": "techno", "jungle": "dnb", "liquid": "dnb", "lofi": "lofi", "dusty": "boombap",
    "soul": "boombap", "soulful": "boombap", "retro": "synthwave", "eighties": "synthwave",
    "synthwave": "synthwave", "latin": "reggaeton", "afro": "afrobeats", "amapiano": "amapiano",
    "future": "futurebass",
}  # fmt: skip
NOT_A_TUNE = {"Drums", "Kits"}


@dataclass(frozen=True)
class Voice:
    plugin: str
    name: str
    group: str
    rank: int  # which of WHERE's places it is in
    genre: str = ""

    @property
    def full(self) -> str:
        return f"{self.plugin}: {self.name}"


def _instruments() -> list[dict[str, Any]]:
    return [p for p in suite.plugins() if p.get("kind") == "instrument"]


def _presets(plugin: dict[str, Any]) -> list[dict[str, Any]]:
    return plugin.get("presets") or []


def choices(part: str) -> list[Voice]:
    """Every sound that can play a part, the best places first."""
    out: list[Voice] = []
    for rank, (group, named) in enumerate(WHERE.get(part, WHERE["lead"])):
        for p in _instruments():
            for s in _presets(p):
                name = str(s.get("name", ""))
                if s.get("group") != group or (named and not re.search(named, name.lower())):
                    continue
                if all(v.name != name or v.plugin != p["name"] for v in out):
                    out.append(Voice(p["name"], name, group, rank, GENRE_OF.get(p["name"], "")))
    return out


def fitting(part: str, hints: list[str], words: dict[str, tuple[str, ...]], genre: str
            ) -> list[tuple[float, Voice]]:  # fmt: skip
    """The sounds for a part with how well each fits: what was said counts most, then the song's
    genre, then the part's usual sound."""
    from fruitylang.studio import kits

    want = [f for h in hints for f in words.get(h, (h,))]
    styles = {STYLES[h] for h in hints if h in STYLES}
    tune = {"bass": 1, "808": 1, "sub": 1, "log": 1, "chords": 2, "lead": 3}.get(part, 0)
    own = kits.GENRES[genre][tune] if tune and genre in kits.GENRES else ""
    out: list[tuple[float, Voice]] = []
    for v in choices(part):
        low = v.name.lower()
        score = 2.0 * sum(1 for w in want if w in low) - v.rank * 0.5
        score += 1.6 if v.genre in styles else 0
        score += 1.0 if v.genre and v.genre == genre else 0
        score += 1.0 if v.name == own and v.genre == genre else 0
        score += 0.4 if v.name == FIRST.get(part) else 0
        out.append((score, v))
    return out


def pick(part: str, hints: list[str], words: dict[str, tuple[str, ...]], genre: str = "",
         instead: str = "") -> str:  # fmt: skip
    """The name of the sound that fits best ("Trapdoor: Haunted Bell"), "" when there's none.
    `instead`: the sound it has: the next that fits, so asking again and again goes through all."""
    fit = fitting(part, hints, words, genre)
    if not fit:
        return ""
    if not instead:
        return max(fit, key=lambda f: f[0])[1].full
    want = bool(hints)
    some = [f for f in fit if f[0] >= 1.5] if want else []
    names = [v.full for _, v in sorted(some or fit, key=lambda f: -f[0])]
    now = named(instead)
    at = names.index(now) if now in names else -1
    return names[(at + 1) % len(names)]


@cache
def _every() -> dict[tuple[str, str], tuple[str, str]]:
    return {(p["name"].lower(), str(s["name"]).lower()): (f"{p['name']}: {s['name']}",
                                                         str(s.get("group", "")))
            for p in _instruments() for s in _presets(p)}  # fmt: skip


def named(path: str) -> str:
    """The sound a preset's file is: ".../Trapdoor/Bells/Haunted Bell.fst"."""
    bits = [b.lower() for b in re.split(r"[\\/]", path) if b]
    if not bits:
        return ""
    stem = re.sub(r"\.(fst|vstpreset)$", "", bits[-1]).split(" · ")[0]
    for (plugin, name), (full, _) in _every().items():
        if name == stem and plugin in bits:
            return full
    return ""


def group_of(full: str) -> str:
    """The group a sound is in: "Trapdoor: Haunted Bell" -> "Bells"."""
    plugin, _, name = full.partition(": ")
    return _every().get((plugin.lower(), name.lower()), ("", ""))[1]


PART_OF = {  # what a sound asked for by its own name is played as
    "Pianos": "keys", "Keys": "keys", "Organs": "organ", "Bells": "bell", "Mallets": "mallet",
    "Strings Plucked": "guitar", "Guitars": "guitar", "Harps": "harp", "Pads": "pad",
    "Strings": "strings", "Choir": "vocal", "Plucks": "pluck", "Leads": "lead", "Subs": "sub",
    "808": "808", "Basses": "bass", "Log Drums": "log", "Chords": "chords", "Stabs": "stab",
    "Arps": "arp", "Brass and Winds": "brass", "Horns": "brass", "Effects": "riser",
}  # fmt: skip


@cache
def _called() -> list[tuple[str, str, str]]:
    """Names of two words or more, the longest first: (as it is said, the sound, its part)."""
    out: list[tuple[str, str, str]] = []
    for (_, name), (full, group) in _every().items():
        said = " ".join(re.sub(r"[^a-z0-9 ]+", " ", name.replace("'", "")).split())
        if group in PART_OF and " " in said:
            part = {"harp": "harp", "flute": "flute", "sax": "sax", "impact": "impact"}
            kind = next((k for w, k in part.items() if w in said), PART_OF[group])
            out.append((said, full, kind))
    return sorted(out, key=lambda x: (-len(x[0]), not x[1].startswith("The LangLibrary")))


def is_name(t: str) -> bool:
    """These words are a sound's name and nothing else."""
    return any(said == t for said, _, _ in _called())


def by_name(t: str) -> tuple[str, str]:
    """The sound whose whole name is said ("a frozen lake"): (sound, part), or two ""."""
    return next(((full, part) for said, full, part in _called()
                 if re.search(rf"\b{re.escape(said)}\b", t)), ("", ""))  # fmt: skip


# ── how loud ─────────────────────────────────────────────────────────────

# LUFS each part has while it plays, before the master lifts it all
SITS = {
    "sub": -21.0, "808": -20.0, "bass": -20.5, "log": -20.5, "lead": -22.0, "pad": -27.0,
    "chords": -23.5, "stab": -23.5, "pluck": -24.0, "arp": -27.0, "keys": -23.5, "organ": -25.0,
    "bell": -25.5, "mallet": -24.0, "strings": -26.0, "guitar": -24.0, "harp": -26.0,
    "vocal": -25.0, "brass": -23.5, "sax": -23.0, "flute": -24.0, "riser": -25.0,
    "impact": -20.0, "downer": -25.0, "siren": -26.0,
}  # fmt: skip
USUAL = 0.78125  # the rack's own volume, and what the sounds were measured at


@cache
def _loud() -> dict[str, float]:
    here = Path(__file__).with_name("loud.json")
    return json.loads(here.read_text(encoding="utf-8")) if here.is_file() else {}


def level(part: str, sound: str) -> float:
    """The volume that puts a sound where its part belongs. FL's curve: see genres.fader."""
    loud = _loud().get(named(sound) or sound)
    if loud is None:
        return USUAL
    gain = math.expm1(2.4 * USUAL) * 10 ** ((SITS.get(part, -24.0) - loud) / 20)
    return round(max(0.1, min(1.0, math.log1p(gain) / 2.4)), 3)
