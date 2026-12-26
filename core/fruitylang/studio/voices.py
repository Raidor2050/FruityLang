# ruff: noqa: E501
"""Which sound plays a part of the Create tab, out of all of FruityLang's own instruments, and
how loud it goes.

"A bell" in a trap loop is one of Trapdoor's, "a sad guitar" is the Sad Guitar wherever it is, and
"another sound" goes through everything that can play that part. Each preset's loudness was
measured once (`tools/measure_sounds.py`), so a new part sits where that kind of part sits on a
record from its first note.
"""

from __future__ import annotations

import difflib
import json
import math
import random
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.studio import patterns as re
from fruitylang.studio import suite

# a part -> where its sounds are: (a preset group, what its name must have), the best first
WHERE: dict[str, tuple[tuple[str, str], ...]] = {
    "sub": (("Subs", ""), ("Basses", r"sub|round|redondo|sofa|soft"),
            ("Rumbles", ""), ("Rolls", "")),
    "808": (("808", ""),),
    "bass": (("Basses", ""), ("Subs", ""), ("Growls", ""), ("Rolls", ""), ("Wobbles", ""),
             ("Rumbles", "")),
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
    "strings": (("Strings", ""), ("Pads", r"string"), ("Choir", ""),
                ("Short Notes", r"string|pizz|cell|violin|bass|chase|horse"), ("Solos", r"violin|cello"),
                ("Orchestra", "string")),
    "guitar": (("Guitars", ""), ("Strings Plucked", r"guitar|strum"),
               ("Plucks", r"guitar|requinto|nylon")),
    "harp": (("Harps", ""), ("Strings Plucked", "harp"), ("Plucks", "harp"), ("Arps", "harp")),
    "vocal": (("Choir", ""), ("Leads", r"voc|vox|voz|chop|talkbox|voice|choir|diva"),
              ("Pads", "choir")),
    "brass": (("Brass and Winds", r"brass|horn|metales|trumpet|trombone|tuba"), ("Horns", ""),
              ("Short Notes", "brass"), ("Solos", r"horn|trumpet")),
    "winds": (("Solos", r"flute|piccolo|oboe|cor anglais|clarinet|bassoon"),
              ("Brass and Winds", r"woodwind|flute"), ("Short Notes", "woodwind")),
    "orchestra": (("Orchestra", ""), ("Strings", "whole"), ("Brass and Winds", r"full|low brass")),
    "braam": (("Braams", ""),),
    "wardrums": (("War Drums", ""), ("Percussion", "timpani")),
    "sax": (("Leads", "sax"), ("Brass and Winds", r"reed|sax")),
    "flute": (("Leads", r"flute|flauta|whistl"), ("Solos", r"flute|piccolo")),
    "riser": (("Effects", r"riser|sweep|climb|breath in|backwards sky"),),
    "impact": (("Effects", "impact"), ("Impacts", ""), ("Stabs", "metal")),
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
    "siren": "Siren", "winds": "Woodwind Choir", "orchestra": "Everyone at Once",
    "braam": "The City Folds", "wardrums": "War Drums",
}  # fmt: skip
GENRE_OF = {  # the instrument made for a genre
    "Trapdoor": "trap", "Slidewinder": "drill", "House Keys": "house", "Skyhook": "trance",
    "Steelworks": "techno", "Breakneck": "dnb", "Rain Check": "lofi", "Cratedigger": "boombap",
    "Kaleido": "futurebass", "Sunset Grid": "synthwave", "Calor": "reggaeton",
    "Palmwine": "afrobeats", "Timber": "amapiano", "Orchard": "cinematic", "Third Act": "cinematic",
    "Jawbreaker": "dubstep",
}  # fmt: skip
STYLES = {  # said beside a sound -> that genre's instrument
    "trap": "trap", "plugg": "trap", "drill": "drill", "house": "house", "trance": "trance",
    "techno": "techno", "jungle": "dnb", "liquid": "dnb", "lofi": "lofi", "dusty": "boombap",
    "soul": "boombap", "soulful": "boombap", "retro": "synthwave", "eighties": "synthwave",
    "synthwave": "synthwave", "latin": "reggaeton", "afro": "afrobeats", "amapiano": "amapiano",
    "future": "futurebass", "dubstep": "dubstep", "orchestral": "cinematic", "cinematic": "cinematic",
}  # fmt: skip
KINDS = {  # said beside a sound -> the group that is meant, whatever its sounds are called
    "rolling": "Rolls", "wobble": "Wobbles", "growl": "Growls", "rumble": "Rumbles",
    "short": "Short Notes", "pizzicato": "Short Notes", "staccato": "Short Notes",
    "spiccato": "Short Notes", "solo": "Solos",
}  # fmt: skip
BEST = {"growl": "Say It Again", "wobble": "Old School Wobble", "rolling": "Night Freight",
        "rumble": "Warehouse Floor"}  # fmt: skip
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
    first = {FIRST.get(part), *(BEST[h] for h in hints if h in BEST)}
    styles = {STYLES[h] for h in hints if h in STYLES}
    kinds = {KINDS[h] for h in hints if h in KINDS}
    tune = {"bass": 1, "808": 1, "sub": 1, "log": 1, "chords": 2, "lead": 3}.get(part, 0)
    own = kits.GENRES[genre][tune] if tune and genre in kits.GENRES else ""
    out: list[tuple[float, Voice]] = []
    some = choices(part)
    like = _like(some, hints)
    for v in some:
        low = v.name.lower()
        score = 2.0 * sum(1 for w in want if w in low) - v.rank * 0.5
        score += 1.6 if v.genre in styles else 0
        score += 3.0 + v.rank * 0.5 if v.group in kinds else 0
        score += 1.0 if v.genre and v.genre == genre else 0
        score += 1.0 if v.name == own and v.genre == genre else 0
        score += 0.4 if v.name in first else 0
        score += 1.5 if v.name in first and v.group in kinds else 0
        score += like.get(v.full, 0.0)
        out.append((score, v))
    return out


def step(part: str, now: str, back: bool = False, any_one: bool = False) -> str:
    """The sound before or after this one, among all that can play the part; or any of them."""
    names = [v.full for v in choices(part)]
    if not names:
        return ""
    if any_one:
        return random.choice([n for n in names if n != named(now)] or names)
    at = names.index(named(now)) if named(now) in names else 0
    return names[(at + (-1 if back else 1)) % len(names)]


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
    "Glides": "808", "Growls": "bass", "Impacts": "riser",
    "Arps": "arp", "Brass and Winds": "brass", "Horns": "brass", "Effects": "riser",
    "Rolls": "bass", "Rumbles": "sub", "Wobbles": "bass", "Braams": "braam", "Short Notes": "strings",
    "Solos": "winds", "Orchestra": "orchestra", "War Drums": "wardrums", "Percussion": "wardrums",
    "Pulses": "arp", "Ambience": "pad",
}  # fmt: skip


_IN_NAME = {"harp": "harp", "flute": "flute", "sax": "sax", "impact": "impact", "violin": "strings",
            "cello": "strings", "horn": "brass", "trumpet": "brass", "brass": "brass",
            "woodwind": "winds", "celesta": "bell", "glockenspiel": "bell", "tubular": "bell",
            "xylophone": "mallet"}  # fmt: skip


def _part_of(said: str, group: str) -> str:
    if group == "Braams":
        return "braam"  # "Foghorn Over Midtown" is no horn
    return next((k for w, k in _IN_NAME.items() if w in said), PART_OF[group])


@cache
def _called() -> list[tuple[str, str, str]]:
    """Names of two words or more, the longest first: (as it is said, the sound, its part)."""
    out: list[tuple[str, str, str]] = []
    for (_, name), (full, group) in _every().items():
        said = " ".join(re.sub(r"[^a-z0-9 ]+", " ", name.replace("'", "")).split())
        if group in PART_OF and " " in said:
            out.append((said, full, _part_of(said, group)))
    return sorted(out, key=lambda x: (-len(x[0]), not x[1].startswith("The LangLibrary")))


def is_name(t: str) -> bool:
    """These words are a sound's name and nothing else."""
    return any(said == t for said, _, _ in _called())


def by_name(t: str) -> tuple[str, str]:
    """The sound whose whole name is said ("a frozen lake"): (sound, part), or two ""."""
    return next(((full, part) for said, full, part in _called()
                 if re.search(rf"\b{re.escape(said)}\b", t)), ("", ""))  # fmt: skip


# ── how it sounds ────────────────────────────────────────────────────────

# what a word means in what tools/hear_sounds.py measured: bright (octaves), rise (seconds to full),
# ring (what is left after a bar), wide
MEANS = {
    "bright": {"bright": 1}, "dark": {"bright": -1}, "warm": {"bright": -0.7}, "deep": {"bright": -1},
    "soft": {"bright": -0.6, "rise": 0.6}, "gentle": {"bright": -0.6, "rise": 0.5},
    "mellow": {"bright": -0.8}, "sharp": {"bright": 1, "rise": -0.5}, "glassy": {"bright": 0.7},
    "airy": {"bright": 0.6, "wide": 0.5}, "plucky": {"ring": -1, "rise": -0.4},
    "short": {"ring": -1}, "tight": {"ring": -0.8, "wide": -0.3}, "punchy": {"rise": -0.8},
    "long": {"ring": 1}, "swelling": {"rise": 1}, "floating": {"rise": 0.7, "ring": 0.6},
    "dreamy": {"ring": 0.6, "wide": 0.6}, "wide": {"wide": 1}, "big": {"wide": 0.8},
    "huge": {"wide": 0.8, "ring": 0.4}, "epic": {"wide": 0.7}, "thick": {"wide": 0.6},
    "fat": {"wide": 0.6, "bright": -0.3}, "narrow": {"wide": -1}, "mono": {"wide": -1},
    "clean": {"bright": -0.2, "wide": -0.3}, "shiny": {"bright": 0.9},
}  # fmt: skip
LOOSE = {
    "detuned",
    "broken",
    "lofi",
    "tape",
    "haunted",
    "horror",
    "scary",
    "vintage",
}  # meant to be off


@cache
def heard() -> dict[str, dict[str, float]]:
    here = Path(__file__).with_name("heard.json")
    return json.loads(here.read_text(encoding="utf-8")) if here.is_file() else {}


def off(full: str) -> float:
    """How many cents a sound is off its note, when that can be told."""
    h = heard().get(full) or {}
    return h.get("off", 0.0) if h.get("sure", 0) >= 0.6 else 0.0


def _like(some: list[Voice], hints: list[str]) -> dict[str, float]:
    """How much each sound is like the words, against the others for the part; and the ones that
    are off the key come later, unless that is what was asked for."""
    told = heard()
    known = {v.full: told[v.full] for v in some if v.full in told}
    out = {
        k: (0.0 if LOOSE & set(hints) else -min(1.0, max(0.0, abs(off(k)) - 4) / 12)) for k in known
    }
    for word in hints:
        for what, way in MEANS.get(word, {}).items():
            values = [h[what] for h in known.values()]
            middle = sum(values) / len(values) if values else 0.0
            spread = (sum((x - middle) ** 2 for x in values) / max(1, len(values))) ** 0.5
            for k, h in known.items():
                far = (h[what] - middle) / spread if spread > 1e-6 else 0.0
                out[k] += 0.8 * way * max(-1.5, min(1.5, far))
    return out


# ── by name, as people say it ────────────────────────────────────────────

_SMALL = ("the", "a", "an", "it", "to", "sound", "sounds", "called")
SAID_AS = {"langlibrary": "The LangLibrary", "lang library": "The LangLibrary",
           "language library": "The LangLibrary", "the library": "The LangLibrary",
           "trap door": "Trapdoor", "slide winder": "Slidewinder", "sky hook": "Skyhook",
           "steel works": "Steelworks", "break neck": "Breakneck", "raincheck": "Rain Check",
           "crate digger": "Cratedigger", "palm wine": "Palmwine", "colour": "Calor",
           "kaleidoscope": "Kaleido"}  # fmt: skip
_ASKS = (r"(?:use|try|load|pick|choose|select|switch to|change to|change it to|make it|play (?:it|(?:the |my )?[a-z0-9 ]+?) (?:on|with)|"
         r"(?:change|switch|set|swap|turn) (?:the |my )?[a-z0-9 ]+? (?:to|into|for)|play (?:it )?on|"
         r"go with|give me|put on|swap (?:it )?(?:to|for)|add|bring in|i want|i need|set it to|put|get)")  # fmt: skip


@cache
def _plugins() -> dict[str, str]:
    return SAID_AS | {p["name"].lower(): p["name"] for p in _instruments()}


def plugin_in(t: str) -> str:
    """The instrument that is named ("something from trapdoor")."""
    return next((full for said, full in sorted(_plugins().items(), key=lambda x: -len(x[0]))
                 if re.search(rf"\b{re.escape(said)}\b", t)), "")  # fmt: skip


@cache
def _spoken_names() -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for (_, name), (full, group) in _every().items():
        if group in PART_OF:
            said = " ".join(re.sub(r"[^a-z0-9 ]+", " ", name.replace("'", "")).split())
            out.setdefault(said, []).append((full, _part_of(said, group)))
            bare = " ".join(w for w in said.split() if w not in _SMALL)  # find() leaves these out
            if bare and bare != said:
                out.setdefault(bare, []).append((full, _part_of(said, group)))
    return out


def find(t: str) -> tuple[str, str, str] | None:
    """The preset someone asks for by its name: (sound, its part, the words about what should play
    it). "Use crooked keys for the bass", "try the reese preset", "load haunted bell from trapdoor":
    a word heard a little wrong is forgiven when it is plain that a preset is meant."""
    plugin = plugin_in(t)
    said = next(
        (
            k
            for k in sorted(_plugins(), key=len, reverse=True)
            if re.search(rf"\b{re.escape(k)}\b", t)
        ),
        "",
    )
    if plugin == "Sub Bass" and not re.search(
        r"\b(?:from|in|of|preset|plugin|instrument|patch|use|try|load|open|pick|choose|select)\b", t
    ):
        plugin = said = ""  # "add a rolling sub bass": any sub bass, not the plugin called that
    m = re.match(rf"(?:the )?(?:{_ASKS})(?: me)?(?: the| a| an| some)? (.+)$", t)
    called = re.search(r"\b(?:preset|sound|patch)\b", t) is not None
    body = m[1] if m else t if called or plugin else ""
    if not body or not (
        called
        or plugin
        or re.match(r"(use|try|load|pick|choose|select|switch|change|play|go with|swap)\b", t)
    ):
        return None
    where = ""
    from fruitylang.studio import create

    cut = re.search(r" (?:for|on|as|to play|instead of) (?:the |my )?([a-z0-9 ]+)$", body)
    if cut and not _spoken_names().get(body):
        body, where = body[: cut.start()], cut[1]
    lead = re.search(
        r"\b(?:for|on|change|switch|set|make|play) (?:the |my )?([a-z0-9 ]+?) (?:to|on|with|use|try)\b",
        t,
    )
    if not where and lead and lead[1] not in ("it", "this", "that"):
        where = lead[1]
        body = re.sub(rf"^(?:the |my )?{re.escape(lead[1])} (?:to|on|with) ", "", body)
    if said:
        body = re.sub(rf"\b(?:(?:from|in|of|on) )?(?:the )?{re.escape(said)}(?:s)?\b", " ", body)
    body = re.sub(r"\b(?:the|a|an|preset|sounds?|patch|called|named|please|it|to)\b", " ", body)
    body = " ".join(body.split())
    names = _spoken_names()
    if plugin:
        names = {
            k: some
            for k, v in names.items()
            if (some := [x for x in v if x[0].startswith(plugin + ":")])
        }
    if not body:
        # "use night freight": the plugin, and the sound in it with that name
        first = names.get(said) or next(iter(names.values()), None) if plugin else None
        return (*first[0], where) if first else None
    hit = names.get(body)
    if hit is None and (called or plugin or " " in body):
        near = difflib.get_close_matches(
            body, list(names), n=1, cutoff=0.82 if called or plugin else 0.88
        )
        hit = names[near[0]] if near else None
    part = create.part_said(body)[0] if plugin and hit is None else ""
    if part and part != "drums":  # "a dark bass from trapdoor", "a kaleido pluck"
        hints = [h for h in create.HINTS if re.search(rf"\b{h}\b", body)]
        kin = (
            (part, "bass", "808", "sub", "log")
            if part in ("bass", "808", "sub", "log")
            else (part,)
        )
        fit = [f for k in kin for f in fitting(k, hints, create.HINTS, "") if f[1].plugin == plugin]
        hit = [(max(fit, key=lambda f: f[0])[1].full, part)] if fit else None
    if hit is None and plugin:  # half of its name
        inside = [k for k in names if any(w in k.split() for w in body.split())]
        hit = names[inside[0]] if inside else None
    asked = where and re.match(r"(use|try|load|pick|choose|select)\b", t)
    if not (called or plugin or asked or " " in body) and create.part_said(body)[0]:
        return None  # "play the melody on a flute": any flute
    if hit is None or (not called and not plugin and " " not in body and not where):
        return None
    return (*hit[0], where)


def browse(part: str, hints: list[str], words: dict[str, tuple[str, ...]], genre: str = "",
           plugin: str = "", n: int = 24) -> list[str]:  # fmt: skip
    """Sounds to choose from, the best first: for a part, of an instrument, or a few of each kind."""
    if part:
        fit = [f for f in fitting(part, hints, words, genre) if not plugin or f[1].plugin == plugin]
        return [v.full for _, v in sorted(fit, key=lambda f: -f[0])][:n]
    some = [(full, group) for full, group in _every().values() if group in PART_OF
            and (not plugin or full.startswith(plugin + ":"))]  # fmt: skip
    if plugin:
        return [full for full, _ in some][:n]
    seen: dict[str, str] = {}
    for full, group in some:
        seen.setdefault(group, full)
    return list(seen.values())[:n]


# ── how loud ─────────────────────────────────────────────────────────────

# LUFS each part has while it plays, before the master lifts it all
SITS = {
    "sub": -21.0, "808": -20.0, "bass": -20.5, "log": -20.5, "lead": -22.0, "pad": -27.0,
    "chords": -23.5, "stab": -23.5, "pluck": -24.0, "arp": -27.0, "keys": -23.5, "organ": -25.0,
    "bell": -25.5, "mallet": -24.0, "strings": -26.0, "guitar": -24.0, "harp": -26.0,
    "vocal": -25.0, "brass": -23.5, "sax": -23.0, "flute": -24.0, "riser": -25.0,
    "impact": -20.0, "downer": -25.0, "siren": -26.0, "winds": -24.5, "orchestra": -23.5,
    "braam": -19.5, "wardrums": -21.0,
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
