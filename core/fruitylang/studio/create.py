"""Create: one pattern that loops while you say what to add, and hum what it plays.

"Let's make a sub bass that goes..." and a hum, "add hats", "louder", "remove the bass", "done".
What is said, by voice (see ears.py) or typed, becomes a command here, with no guessing machine:
a small fixed vocabulary. A drum comes in at once with the genre's own beat; a tune is hummed over
the loop and folded into it (the loop grows to fit a longer one). "Done" puts the pattern on the
playlist, on a track of its own.
"""

from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import dress, mainsay, model, phrasing, spoken, wishes
from fruitylang.studio import patterns as re
from fruitylang.studio.edits import new_id
from fruitylang.studio.record import free_insert

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

MOST_BARS = 8  # a hummed line grows the loop up to this many bars


# ── what can be asked for ────────────────────────────────────────────────


@dataclass(frozen=True)
class Part:
    label: str
    words: tuple[str, ...]  # what it's called, after `_plain` (one or two words)
    drum: str = ""  # the drum it is (drums.py's names), or "" for a tune
    fallback: str = ""  # FL's own sound when FruityLang's plugins aren't there
    middle: int = 60  # where a hummed tune is put: about where the sound sounds best
    color: str = "#ff8a3d"


PARTS: dict[str, Part] = {
    "kick": Part("Kick", ("kick", "kicks", "bass drum", "kick drum"), drum="kick",
                 color="#ff6370"),
    "snare": Part("Snare", ("snare", "snares", "snare drum"), drum="snare", color="#ffd84d"),
    "clap": Part("Clap", ("clap", "claps"), drum="clap", color="#4ff0b8"),
    "hats": Part("Hats", ("hats", "hat", "hihat", "hihats"), drum="hat", color="#a6f04f"),
    "open": Part("Open hat", ("open hat", "open hats", "openhat"), drum="open", color="#8cb8ff"),
    "perc": Part("Percussion", ("percussion", "perc", "percs", "cowbell", "tambourine", "conga",
                                "congas", "bongo", "bongos", "woodblock"), drum="perc",
                 color="#ff7ad9"),
    "shaker": Part("Shaker", ("shaker", "shakers"), drum="shaker", color="#ff7ad9"),
    "rim": Part("Rim", ("rim", "rimshot", "rims"), drum="rim", color="#8cb8ff"),
    "ride": Part("Ride", ("ride", "cymbal"), drum="ride", color="#a6f04f"),
    "tom": Part("Toms", ("tom", "toms"), drum="tom", color="#a98bff"),
    "conga": Part("Conga", ("conga", "congas", "bongo", "bongos"), drum="conga", color="#ffb35c"),
    "sub": Part("Sub bass", ("sub", "subs", "sub bass"), fallback="Sytrus: Sub bass", middle=36,
                color="#a98bff"),
    "808": Part("808", ("808", "808s", "eight oh eight"), fallback="Fruity DX10: FM Sub",
                middle=36, color="#ff6370"),
    "bass": Part("Bass", ("bass", "bassline", "bass line", "basses", "reese", "wobble"),
                 fallback="Sytrus: Sub bass", middle=43, color="#4fd8ff"),
    "log": Part("Log bass", ("log drum", "log drums", "log bass", "logs"),
                fallback="Sytrus: Sub bass", middle=40, color="#ffb35c"),
    "lead": Part("Lead", ("lead", "leads", "melody", "melodies", "hook", "topline", "synth",
                          "synths", "riff", "solo", "theremin"),
                 fallback="Sytrus: Fat saw", middle=69, color="#ff8a3d"),
    "pad": Part("Pad", ("pad", "pads", "atmosphere", "ambience", "texture", "drone"),
                fallback="Sytrus: Dark heaven", middle=60, color="#4ff0b8"),
    "chords": Part("Chords", ("chords", "chord", "progression", "changes", "harmony"),
                   fallback="FL Keys", middle=60, color="#ffd84d"),
    "stab": Part("Stabs", ("stab", "stabs"), fallback="FL Keys", middle=60, color="#ffd84d"),
    "pluck": Part("Pluck", ("pluck", "plucks"), fallback="Sytrus: Mallet", middle=69,
                  color="#ffd9a0"),
    "arp": Part("Arp", ("arp", "arps", "arpeggio", "arpeggios", "arpeggiator"),
                fallback="Sytrus: Mallet", middle=69, color="#8cb8ff"),
    "keys": Part("Keys", ("keys", "piano", "rhodes", "keyboard", "electric piano", "wurli"),
                 fallback="FL Keys", middle=64, color="#fbf5ea"),
    "organ": Part("Organ", ("organ", "organs"), fallback="FL Keys", middle=62, color="#ffb35c"),
    "bell": Part("Bells", ("bell", "bells", "chime", "chimes", "music box"),
                 fallback="Sytrus: Dream bell", middle=76, color="#8cb8ff"),
    "mallet": Part("Mallet", ("marimba", "kalimba", "thumb piano", "vibraphone", "vibes",
                              "xylophone", "mallet", "mallets", "balafon", "steel drum",
                              "steel drums"),
                   fallback="Sytrus: Mallet", middle=72, color="#ffd9a0"),
    "strings": Part("Strings", ("strings", "string", "violin", "violins", "cello", "cellos", "viola",  # noqa: E501
                                "violas", "double bass", "string section"),
                    fallback="Sytrus: Dark heaven", middle=64, color="#ff7ad9"),
    "guitar": Part("Guitar", ("guitar", "guitars"), fallback="Sytrus: Acoustic nylon", middle=60,
                   color="#ffb35c"),
    "harp": Part("Harp", ("harp", "harps", "kora"), fallback="Sytrus: Mallet", middle=69,
                 color="#fbf5ea"),
    "vocal": Part("Vocal", ("vocal", "vocals", "voice", "voices", "choir", "vox", "talkbox"),
                  fallback="Sytrus: Glass", middle=67, color="#ffd9a0"),
    "brass": Part("Brass", ("brass", "horn", "horns", "trumpet", "trumpets", "trombone",
                            "trombones", "tuba", "french horn", "french horns"),
                  fallback="Sytrus: Fat saw", middle=60, color="#ffd84d"),
    "winds": Part("Woodwinds", ("woodwind", "woodwinds", "oboe", "clarinet", "bassoon", "piccolo",
                                "cor anglais"), fallback="Sytrus: Glass", middle=69, color="#a6f04f"),  # noqa: E501
    "orchestra": Part("Orchestra", ("orchestra", "whole orchestra", "full orchestra"),
                      fallback="Sytrus: Dark heaven", middle=60, color="#ffb85c"),
    "braam": Part("Braam", ("braam", "braams", "bram", "brams", "trailer horn", "trailer horns"),
                  middle=36, color="#ff8a2b"),
    "wardrums": Part("War drums", ("war drums", "war drum", "taiko", "taikos", "taiko drums", "timpani",  # noqa: E501
                                   "kettle drums", "kettledrums"), middle=36, color="#ff6370"),
    "sax": Part("Sax", ("sax", "saxophone"), fallback="Sytrus: Fat saw", middle=65,
                color="#ffb35c"),
    "flute": Part("Flute", ("flute", "flutes", "whistle", "whistling"), fallback="Sytrus: Glass",
                  middle=74, color="#a6f04f"),
    "riser": Part("Riser", ("riser", "risers", "sweep", "uplifter", "noise sweep"), middle=60,
                  color="#8cb8ff"),
    "impact": Part("Impact", ("impact", "impacts", "crash", "big hit"), middle=60,
                   color="#ff6370"),
    "downer": Part("Downlifter", ("downlifter", "down lifter", "downsweep"), middle=60,
                   color="#a98bff"),
    "siren": Part("Siren", ("siren", "sirens", "air horn", "alarm"), middle=60, color="#ff6370"),
}  # fmt: skip
KIT = ("kick", "snare", "hats")  # "drums" or "a beat": these three at once
DRUM_WORDS = ("drums", "drum", "beat", "groove", "drum beat", "drum loop")

# words for picking among presets: said -> found in the preset's name
HINTS: dict[str, tuple[str, ...]] = {
    "deep": ("deep", "dark"), "clean": ("clean",), "warm": ("warm",), "dirty": ("dirt", "distort",
    "fuzz", "rattle", "growl"), "distorted": ("distort", "rage"), "punchy": ("punch", "hard"),
    "hard": ("hard", "punch"), "soft": ("soft", "felt", "velvet"), "long": ("long",),
    "short": ("tight", "muted"), "tight": ("tight",), "sliding": ("slid", "glid"),
    "gliding": ("glid", "slid"), "big": ("festival", "stadium", "earthquake"),
    "huge": ("earthquake", "festival", "stadium"), "dark": ("dark", "deep", "midnight"),
    "bright": ("bright", "glass", "crystal"), "acid": ("acid",), "laser": ("laser",),
    "glassy": ("glass",), "crystal": ("crystal",), "dreamy": ("dream", "cloud", "heaven"),
    "analog": ("analog",), "tape": ("tape",), "lofi": ("tape", "broken", "dust"),
    "vintage": ("tape", "upright"), "wide": ("stadium", "super", "wide"), "funky": ("slap",),
    "rhodes": ("rhodes",), "organ": ("organ",), "piano": ("grand", "piano"),
    "electric": ("electric", "rhodes"), "whistle": ("whistle",), "flute": ("flute",),
    "choir": ("choir",), "garage": ("garage",), "tube": ("tube",), "festival": ("festival",),
    "rage": ("rage",), "trap": ("trap",), "house": ("house",), "kalimba": ("kalimba",),
    "marimba": ("marimba",), "harp": ("harp",), "music box": ("music box",),
    "upright": ("upright",), "slap": ("slap",), "trance": ("trance",), "future": ("future",),
    "sad": ("sad", "lonely"), "lonely": ("lonely",), "angel": ("angel", "heaven"),
    "heavenly": ("heaven",), "square": ("square",), "talkbox": ("talkbox",),
    "theremin": ("theremin",), "hyper": ("hyper",), "pressure": ("pressure",),
    "reese": ("reese",), "wobble": ("wobble",), "growl": ("growl",), "neuro": ("neuro",),
    "rumble": ("rumble", "earthquake"), "supersaw": ("supersaw", "saw"), "saw": ("saw",),
    "phonk": ("distort", "rage"), "plugg": ("plugg",), "eighties": ("neon", "chrome", "retro"),
    "retro": ("retro", "neon"), "cold": ("cold", "icy", "winter"), "icy": ("icy", "frozen"),
    "frozen": ("frozen",), "haunted": ("haunted", "ghost"), "ghostly": ("ghost", "phantom"),
    "scary": ("horror", "haunted"), "horror": ("horror", "haunted"), "evil": ("horror", "dark"),
    "epic": ("anthem", "hero", "big"), "happy": ("sunny", "candy", "bright"),
    "sunny": ("sunny", "sunrise"), "underwater": ("ocean", "deep"), "ocean": ("ocean",),
    "space": ("orion", "strato", "northern"), "trumpet": ("trumpet",), "nylon": ("nylon",),
    "muted": ("mute", "muted"), "jazzy": ("jazz", "smoky", "walk"), "jazz": ("jazz", "smoky"),
    "gospel": ("gospel", "church"), "church": ("church", "gospel"), "drill": ("drill",),
    "techno": ("warehouse", "industrial"), "industrial": ("industrial", "metal"),
    "liquid": ("liquid",), "psy": ("psy",), "synthwave": ("neon", "outrun"),
    "kora": ("kora",), "vibes": ("vib",), "vibraphone": ("vib",), "retro game": ("pixel",),
    "strummed": ("strum",), "steel": ("steel",), "highlife": ("highlife",), "monk": ("monk",),
    "soul": ("soul",), "soulful": ("soul",), "latin": ("caliente", "guitarra"),
    "amapiano": ("log",), "afro": ("afro",), "jungle": ("jungle",), "dusty": ("dust",),
    "smooth": ("smooth", "suave", "velvet"), "wet": ("deep",), "airy": ("breath", "silk"),
    "plucky": ("pluck",), "narrow": ("mono",), "mellow": ("velvet", "soft"), "gentle": ("soft", "felt"),  # noqa: E501
    "sharp": ("sharp", "bright"), "thick": ("thick", "fat", "super"), "fat": ("fat", "thick"),
    "detuned": ("detuned", "crooked"), "broken": ("broken", "crooked"), "swelling": ("swell",),
    "rolling": ("rolling",), "pizzicato": ("pizz",), "staccato": ("short",), "spiccato": ("short",),
    "solo": ("solo",), "timpani": ("timpani",), "taiko": ("taiko",), "oboe": ("oboe",),
    "clarinet": ("clarinet",), "bassoon": ("bassoon",), "piccolo": ("piccolo",),
    "violin": ("violin",), "violins": ("violins",), "cello": ("cello",), "cellos": ("cello",),
    "trombone": ("trombone",), "trombones": ("trombone",), "tuba": ("tuba",), "horns": ("horns",),
    "trumpets": ("trumpets",), "orchestral": ("orchestra",), "cinematic": ("cinematic",),
    "dubstep": ("dubstep",),
    "mono": ("mono",), "floating": ("cloud", "float"), "shiny": ("chrome", "glass"),
}  # fmt: skip
GENERAL = {"lead", "pad", "keys", "bass", "pluck", "bell"}  # a sound by its whole name knows better
GENERIC = {"synth", "synths"}  # a part only when nothing else is named: "a synth pad" is a pad
# a hint that is also a part's name says which preset, not which part, after another part
SOUND_WORDS = {"rhodes", "piano", "keys"}

ROLE_WORDS = r"melody|melodies|riff|solo|hook|topline|chords|chord|progression|stabs?|line"
INSTRUMENTS = ("mallet", "flute", "sax", "harp", "guitar", "strings", "brass", "winds", "organ", "keys", "bell",  # noqa: E501
               "vocal", "arp", "pluck", "pad", "siren")  # fmt: skip

NUMBERS = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}  # fmt: skip
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
        "eighty": 80, "ninety": 90}  # fmt: skip


@dataclass(frozen=True)
class Command:
    """`do`: add, again, remove, louder, quieter, tempo, faster, slower, undo, redo, done, play,
    stop, clear, save, help, or none; busier, simpler, sound, octave (`value` up or down); section
    (a new one, `part` its kind), goto (`part`, or `value` its number), playall, send (`hints`
    "only": this loop); and what wishes.py knows: whole (`what` a genre), vary, voice (`value`
    bars, `hints` "silent"), key (`what`), fx (`what`, `value` how much, -9 gone), dry, mute, unmute,  # noqa: E501
    solo, pan, level, swing, human, tight, quick, slow, reverse, harmony, layer, roll, fill,
    transpose, bars, mix; phrasing.py's: short, long, broken, strum, sevenths, lock (to the kick), become  # noqa: E501
    (`what` a part), next (what is missing), facts, export, nice, ask (`what` to ask back). A drum's
    `what`: the 16ths of a bar it hits on; orders.py's: screen (`what` main or loop), look (the
    picture behind, a `plan`), view, app (`what` know: a question, tip: what to tune, tips: on or off;  # noqa: E501
    knowledge.py), teach, sounds (which there are), tune (into the key); pitching.py's: pitch (a
    recorded voice, a `plan`), hear (yourself: `value` 1 on, -1 off, a `plan` with the track); main (the main playlist) and sections (Create's own), with a `plan`. `part`: a key  # noqa: E501
    of PARTS, or "drums"."""  # noqa: E501

    do: str
    part: str = ""
    hints: tuple[str, ...] = ()
    value: float = 0.0
    text: str = ""
    lead_in: bool = False  # "...that goes": the hum follows straight on
    parts: tuple[str, ...] = field(default=())
    groove: str = ""  # a beat by name: "house/Four on the floor"
    what: str = ""  # an effect, a key, a genre: which, as `do` says
    sound: str = ""  # a sound by its own name ("Trapdoor: Haunted Bell"), or an effect's preset
    hums: bool = False  # "let me hum it": the tune comes from the microphone
    all: bool = False  # on everything
    # about the main playlist (do "main", or "send" with a place), or Create's sections (do
    # "sections"): what mainsay.py made of the words
    plan: dict[str, Any] = field(default_factory=dict[str, Any])
    but: tuple[str, ...] = ()  # "everything except the drums"
    # {"wait": bars until it is done, "lasts": bars until it is taken back}
    when: dict[str, Any] = field(default_factory=dict[str, Any])
    took: str = ""  # said in other words: the order they were taken as (meaning.py)
    said: str = ""

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"do": self.do, "text": self.text}
        if self.do == "become":
            out["to"] = PARTS[self.what].label if self.what in PARTS else "Drums"
        if self.part:
            out["part"] = self.part
            out["parts"] = list(self.parts or (self.part,))
            p = PARTS.get(self.part)
            out["label"] = "Drums" if self.part == "drums" else p.label if p else self.part
            tune = self.part != "drums" and p is not None and not p.drum
            # a tune is written at once; one that is led into ("a bass that goes") is hummed
            out["hum"] = tune and self.do in ("add", "again") and (self.lead_in or self.hums)
        if self.hints:
            out["hints"] = list(self.hints)
        if self.value:
            out["value"] = self.value
        if self.lead_in:
            out["lead_in"] = True
        if self.groove:
            out["groove"], out["label"] = self.groove, self.groove.split("/")[1]
        if self.but:
            out["but"] = list(self.but)
        for k in ("what", "sound", "all", "plan", "when", "took", "said"):
            if getattr(self, k):
                out[k] = getattr(self, k)
        return out


def _plain(text: str) -> str:
    """Lower case, words only, and the usual ways of writing these things made one."""
    from fruitylang.studio import writes

    t = " " + writes.spell_out(text).lower().replace("\u2019", "'").replace("%", " percent") + " "
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    swaps = [
        (r"\bhi ?-?hats?\b|\bhigh ?hats?\b|\bhigh hat\b", "hats"),
        (r"\b(eight|8) ?(oh|o|zero|0) ?(eight|8)s?\b", "808"),
        (r"\bsub ?-?bass(es)?\b|\bsubbass\b|\bsub base\b", "sub bass"),
        (r"\bbase ?line\b", "bassline"),
        (r"\bbase\b", "bass"),  # what dictation often hears
        (r"\bkeyboards?\b", "keys"),
        (r"\bopen hi\b", "open"),
        (r"\blet'?s\b", "lets"),
        (r"\bthat'?s\b", "thats"),
        (r"\bi'?m\b", "im"),
        (r"\bwe'?re\b", "were"),
        (r"\bbeats per minute\b|\bb p m\b", "bpm"),
    ]
    for find, put in swaps:
        t = re.sub(find, put, t)
    return " ".join(spoken.mend(" ".join(t.replace("'", "").split())).split())


def number(words: list[str]) -> float:
    """140, "one forty", "a hundred and forty", "one hundred twenty five", "ninety": 0 if none."""
    digits = [w for w in words if re.fullmatch(r"\d{2,3}", w)]
    if digits:
        return float(digits[0])
    ws = [w for w in words if w in NUMBERS or w in TENS or w == "hundred"]
    if not ws:
        return 0.0
    total, i = 0, 0
    if "hundred" in ws:
        at = ws.index("hundred")
        total = 100 * (NUMBERS.get(ws[at - 1], 1) if at else 1)
        ws, i = ws[at + 1 :], 0
    elif ws[0] in ("one", "two") and len(ws) > 1 and (ws[1] in TENS or ws[1] in NUMBERS):
        total, i = 100 * NUMBERS[ws[0]], 1  # "one forty", "one oh five"
    rest = ws[i:]
    if rest and rest[0] in TENS:
        total += TENS[rest[0]] + (NUMBERS[rest[1]] if len(rest) > 1 and rest[1] in NUMBERS else 0)
    elif rest and rest[0] in NUMBERS:
        total += NUMBERS[rest[0]] if not (rest[0] == "oh" and len(rest) > 1) else NUMBERS[rest[1]]
    return float(total)


_NTH_BEAT = re.compile(r"\bon (?:the )?(?:very )?(?:first|second|third|fourth|last|every|each) $")


def part_said(t: str) -> tuple[str, int]:
    """The part named in plain text, and where (the last one named wins: "make the lead a pad")."""
    best, at = "", -1
    for kind, p in PARTS.items():
        for w in p.words:
            if w in GENERIC:
                continue
            for m in re.finditer(rf"\b{re.escape(w)}\b", t):
                # "open hat" beats "hat", "sub bass" beats "bass": the longer one at the same end
                end = m.end()
                better = end > at or (end == at and len(w) > len(_word_of(best, t, at)))
                if better and not (kind == "keys" and w in SOUND_WORDS and best):
                    best, at = kind, end
    if not best and re.search(r"\bsynths?\b", t):
        best, at = "lead", len(t)
    for w in DRUM_WORDS:
        for m in re.finditer(rf"\b{w}\b", t):
            if w == "beat" and _NTH_BEAT.search(t[: m.start()]):
                continue  # "a crash on the first beat": a time, not the drums
            if m.end() > at and not re.search(r"\bbass drum\b", t):
                best, at = "drums", m.end()
    if best in ("lead", "chords", "stab") and re.search(rf"\b(?:{ROLE_WORDS})\b", t):
        # "a flute melody", "piano chords": the instrument is the part, the rest is how it plays
        for kind in INSTRUMENTS:
            if best == "chords" and kind == "keys":
                continue  # "rhodes chords" are chords, on a rhodes
            if any(re.search(rf"\b{re.escape(w)}\b", t) for w in PARTS[kind].words):
                return kind, at
    return best, at


def find_part(t: str) -> str:
    return part_said(t)[0]


def _word_of(kind: str, t: str, end: int) -> str:
    if kind not in PARTS:
        return ""
    return max((w for w in PARTS[kind].words if t[:end].endswith(w)), key=len, default="")


def hints_in(t: str, part: str) -> tuple[str, ...]:
    found: list[str] = []
    for word in HINTS:
        if re.search(rf"\b{word}\b", t) and word not in found:
            found.append(word)
    if part == "keys":
        found += [w for w in ("rhodes", "organ", "piano") if re.search(rf"\b{w}\b", t)]
    return tuple(dict.fromkeys(found))


def parse(text: str) -> Command:
    """What was said, as one command. Deterministic: the same words always do the same."""
    from fruitylang.studio import knowledge

    raw = text.strip()
    t = _plain(raw)
    words = t.split()
    if not words:
        return Command("none", text=raw)
    asked = knowledge.heard(t)
    if asked:
        return replace(Command(**asked), text=raw)
    sung = _sung(t)
    if sung is not None:
        return replace(sung, text=raw)
    if mainsay.named(t) and not mainsay.loops(t):
        return on_main(t, raw)

    def has(pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", t) is not None

    if re.search(r"\bplaylist\b", t) and not mainsay.loops(t):  # which one? It wasn't said
        one = on_main(re.sub(r"\bplaylist\b", "main playlist", t), raw)
        if one.do == "main" and one.plan["act"] not in ("?", "instead"):
            return replace(one, plan={**one.plan, "ask": True})
    if mainsay.places(t):  # bars and tracks are the main playlist's, but it wasn't named
        return Command("main", text=raw, plan={**(mainsay.plan(t) or {"act": "?"}), "ask": True})
    order = mainsay.sections(t)
    if order is not None:
        return Command("sections", text=raw, plan=order)
    if mainsay.loops(t):
        t = mainsay.without(t) or t
    t = phrasing.plain(t)
    part, _ = part_said(t)
    meant = phrasing.order(t, part)
    if meant is not None:
        said = meant.pop("said", "")
        if meant["do"] == "become":
            beat = parse(said)
            if beat.groove:  # "replace the drums with a trap beat"
                return replace(beat, text=raw)
            meant |= {"hints": beat.hints, "sound": beat.sound}
        return Command(text=raw, **meant)
    tune = part in PARTS and not PARTS[part].drum
    asked = wishes.wish(t, part, tune)
    if asked is not None:
        return Command(text=raw, **asked)
    song = _song_words(t, part, raw)
    if song is not None:
        return song
    if has(r"done|thats it|thats all|finish(ed)?|send it|to the playlist|wrap it up|ship it"):
        return Command("done", text=raw)
    if has(r"undo|scratch that|take that back|never ?mind|go back"):
        return Command("undo", text=raw)
    if has(r"start over|clear (it|everything|all)|from scratch|wipe it"):
        return Command("clear", text=raw)
    if has(r"help|what can i say"):
        return Command("help", text=raw)
    if has(r"remove|delete|kill|lose|get rid of|no more|take out|without") or re.match(
        r"(now |then |just |and )*drop\b", t
    ):
        return Command("remove", part=part, text=raw, parts=KIT if part == "drums" else ())
    if has(r"tempo|bpm|speed") or (has(r"set") and number(words)):
        n = number(words)
        if n:
            return Command("tempo", value=max(40.0, min(300.0, n)), text=raw)
    if has(r"faster|speed (it )?up|quicker"):
        return Command("faster", text=raw)
    if has(r"slower|slow (it )?down"):
        return Command("slower", text=raw)
    nudge = _nudge(t, part, raw)
    if nudge is not None:
        return nudge
    from fruitylang.studio import voices, writes

    chord = writes.named_chords(t)
    if chord and part in ("", "chords", "keys", "pad", "guitar", "strings", "organ", "stab"):
        return Command(
            "add", part=part or "chords", hints=hints_in(t, part), what=" ".join(chord), text=raw
        )
    beat = spoken.groove(t, part in ("drums", "kick") or has(r"rhythm|pattern"))
    if beat is not None and (part in ("", "drums") or beat[1] == "Four on the floor"):
        tune = part and part != "drums" and not PARTS[part].drum
        if not tune:
            return Command("add", part="drums", parts=KIT, groove="/".join(beat), text=raw)
    if has(r"again|redo|one more time|try that again|another take"):
        return Command("again", part=part, text=raw)
    adding = has(r"add|make|give me|lets|now|i want|i need|bring in|put in|create|throw in")
    weak = not (part and adding)  # "more hats" is louder hats, "add more hats" adds them
    lots = (
        2.0
        if has(r"a lot|much|way|lots")
        else 0.5
        if has(r"a (tiny |little )?(bit|little|touch|notch|hair)|slightly")
        else 0.0
    )
    if has(r"louder|turn (it |the \w+ )?up|boost|too quiet") or (
        weak and has(r"more|up") and not has(r"up and down|going up")
    ):  # fmt: skip
        return Command("louder", part=part, value=lots, text=raw)
    if has(r"quieter|softer|turn (it |the \w+ )?down|too loud") or (weak and has(r"lower|less")):
        return Command("quieter", part=part, value=lots, text=raw)
    if weak and has(r"stop|pause|hold on|wait|quiet"):
        return Command("stop", text=raw)
    bare = " ".join(words[1:] if words[0] in ("a", "an", "the", "some") else words)
    named, its = voices.by_name(t) if part or adding or voices.is_name(bare) else ("", "")
    if named and (not part or its == part or part in GENERAL):
        part = its
    if part:
        lead_in = bool(re.search(r"\b(goes|go|like|like this|sounds like|this)$", t))
        hums = has(r"hum|sing|whistle it|let me (do|try)|ill (do|play|hum)")
        if part == "drums":
            return Command("add", part="drums", parts=KIT, hints=hints_in(t, part), text=raw)
        said = writes.mood_of(t) if not PARTS[part].drum else ""
        return Command("add", part=part, hints=hints_in(t, part), text=raw, lead_in=lead_in,
                       hums=hums and not PARTS[part].drum, sound=named, what=said)  # fmt: skip
    mood = writes.mood_of(t)
    if mood and re.search(r"\b(make|turn) (it|this|that)\b", t):
        return Command("add", part="chords", what=mood, text=raw)
    if mood in writes.FAMOUS:
        return Command("add", part="chords", what=mood, text=raw)
    if mood and (adding or len(words) <= 4) and has(r"chords?|progression|vibe|mood|feeling|something|"  # noqa: E501
                                                    r"one|two|five"):  # fmt: skip
        return Command("add", part="chords", what=mood, text=raw)
    if has(r"play|go|resume|start|lets hear( it)?"):
        return Command("play", text=raw)
    return Command("none", text=raw)


def _sung(t: str) -> Command | None:
    """About your own recorded voice, or hearing yourself (pitching.py)."""
    from fruitylang.studio import orders

    return orders.sung(t)


# the same for the whole song, wherever it is said
_SHARED = (
    "pitch",
    "hear",
    "key",
    "tempo",
    "faster",
    "slower",
    "mix",
    "save",
    "undo",
    "redo",
    "help",
    "whole",
)


# "mute the drums and the bass": what goes on for a clause that only names a part
PASSED_ON = ("remove", "louder", "quieter", "busier", "simpler", "mute", "unmute", "solo")


def on_main(t: str, raw: str) -> Command:
    """What is said about the main playlist (mainsay.py), as one command."""
    gone = re.match(r"no (?:more )?(?:the )?(\w+(?: \w+)?)", t)
    if gone and part_said(gone[1])[0]:  # "no bass", not "no, on the main playlist"
        t = re.sub(r"^no (more )?", "remove ", t)
    said = mainsay.without(t)
    if phrasing.undoes(said) and not said.startswith("no"):
        return Command("undo", text=raw)
    plan = mainsay.plan(t)
    if plan is not None and plan["act"] == "send":
        only = plan.get("only") or plan.get("which") or plan.get("parts")
        return Command("send", hints=("only",) if only else (), text=raw, plan=plan)
    if plan is not None:
        return Command("main", text=raw, plan=plan)
    where, rest = mainsay.added(t)
    kept, rest = mainsay.spared(rest)
    c = parse(rest)
    if c.do == "key" and not where:  # "transpose the drop"
        where = mainsay.section_in(rest)
    if c.do == "key" and (where or kept) and c.value:  # not the whole song's
        c = replace(c, do="transpose", what="")
    if c.do in _SHARED:
        return replace(c, text=raw)
    if (
        c.do == "become"
        and c.part in PARTS
        and c.what in PARTS
        and PARTS[c.part].drum
        and PARTS[c.what].drum
    ):
        c = replace(c, do="sound", sound="")  # "what" is the drum it is now
    if c.do == "become" and c.part and c.what in PARTS:  # there, the part keeps its notes and name
        from fruitylang.studio import voices

        named = c.sound or voices.pick(c.what, list(c.hints), HINTS)
        c = replace(c, do="sound", what="", sound=named)
    kinds = c.parts or ((c.part,) if c.part else ())
    which = {"parts": list(kinds)} if kinds else {}
    if c.part == "drums":
        which = {"parts": ["drums"]}
    if kept:
        which = {"but": kept}
    if c.do == "add" and c.part:
        new = {"act": "add", **which, **where, "said": rest, "groove": c.groove,
               "hints": list(c.hints), "sound": c.sound, "hits": c.what if PARTS.get(c.part, PARTS["lead"]).drum else ""}  # fmt: skip  # noqa: E501
        return Command("main", text=raw, plan={k: v for k, v in new.items() if v})
    if c.do in ("mute", "unmute", "solo", "remove"):
        return Command("main", text=raw, plan={"act": c.do, **which, **where})
    if c.do in mainsay.CHANGES:
        how = {"act": "change", "how": c.do, **which, **where, "value": c.value, "what": c.what,
               "sound": c.sound, "hints": list(c.hints)}  # fmt: skip
        return Command("main", text=raw, plan={k: v for k, v in how.items() if v})
    return Command("main", text=raw, plan={"act": "?"})


def _song_words(t: str, part: str, raw: str) -> Command | None:
    """What is said about the song as a whole: its parts, all of it, and sending it on."""

    def has(pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", t) is not None

    where = r"(the |my )?(playlist|song|arrangement|timeline)"
    if has(r"(send|put|move|copy|drop|throw) (it|this|that|everything|all of it|the whole thing)"
           r"( \w+)? (to|on|onto|in|into) " + where + "|send it"):  # fmt: skip
        return Command("send", text=raw)
    if has(r"play (it all|all of it|everything|the whole thing|the whole song|the song|from the "
           r"top|from the start|the lot)"):  # fmt: skip
        return Command("playall", text=raw)
    kind = spoken.section(t)
    if has(r"go to|go back to|back to|jump to|switch to|take me to"):
        n = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}
        at = next((v for k, v in n.items() if has(k)), 0) or int(number(t.split()))
        if kind or at:
            return Command("goto", part=kind, value=float(at), text=raw)
    fresh = has(r"(new|next|another|second|third|different|blank|empty|copy the|copy this) "
                r"(section|part|idea|scene|one|bit)")  # fmt: skip
    if fresh and not part:
        clean = has(r"idea|scene|different|blank|empty")
        return Command("section", part=kind, hints=("empty",) if clean else (), text=raw)
    if kind and not part and not has(r"remove|delete|get rid of|lose|drop the"):
        return Command("section", part=kind, text=raw)
    return None


def _nudge(t: str, part: str, raw: str) -> Command | None:
    """A little more of this, a little less of that: for what is there already."""

    def has(pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", t) is not None

    kit = KIT if part == "drums" else ()
    if has(
        r"busier|more notes|more hits|fill it (up|in)|more complex|more movement|double (it|time)"
    ):
        return Command("busier", part=part, parts=kit, text=raw)
    if has(r"simpler|less busy|fewer (notes|hits)|strip it (back|down)|more space|calmer|sparser"):
        return Command("simpler", part=part, parts=kit, text=raw)
    if has(r"octave|higher|lower|deeper") and (has(r"octave") or part or has(r"make (it|that)")):
        down = has(r"down|lower|deeper")
        return Command("octave", part=part, value=-1.0 if down else 1.0, text=raw)
    changing = has(r"darker|brighter|warmer|softer sound|harder|dirtier|cleaner|wider|dreamier")
    other = has(r"(another|different|new|other|next|change the|switch the) (\w+ )?sound|"
                r"sounds? different|swap the sound")  # fmt: skip
    if changing or other:
        said = {"darker": "dark", "brighter": "bright", "warmer": "warm", "harder": "hard",
                "dirtier": "dirty", "cleaner": "clean", "wider": "wide",
                "dreamier": "dreamy"}  # fmt: skip
        hints = tuple(v for k, v in said.items() if has(k))
        return Command("sound", part=part, hints=hints, text=raw)
    return None


VERBS = re.compile(
    r"\b(add|make|give|lets|bring|put|create|throw|remove|delete|drop|kill|lose|take|mute|get|turn|"
    r"louder|quieter|softer|busier|simpler|darker|brighter|play|stop|send|go|set|undo|tempo|"
    r"faster|slower|octave|start|clear|done|hum|record|sing|mute|solo|pan|mix|save|swing|reverse|"
    r"layer|sidechain|distort|muffle|redo|change|write|chop|unmute|surprise|transpose|humanize|"
    r"move|shift|slide|nudge|swap|repeat|quanti[sz]e|show|open|copy|replace|switch|turn|cut|ditch|scrap|"
    r"arpeggiate|strum|hold|export|render|isolate|try|use|want|need|like|hate|cant|dont|no|without)\b"
)


def groove_in(t: str) -> bool:
    """A beat is named in these words."""
    return spoken.groove(t, False) is not None


def parse_all(
    text: str, before: str = "", main: bool = False, about: str = ""
) -> list[tuple[Command, int]]:
    """Everything a sentence asks for, in order: see orders.parse_all."""
    from fruitylang.studio import orders

    return orders.parse_all(text, before, main, about)


def requests(text: str, before: str = "", main: bool = False) -> list[tuple[Command, int]]:
    """Everything a sentence asks for, in order, each with how many of its words (as `words` cuts
    them) it reaches to. "Remove the hats and the clap" removes both: a request without a verb of
    its own does what the one before it did (`before`: what was done before this text)."""
    t = _plain(text)
    ws = t.split()
    out: list[tuple[Command, int]] = []
    begin = 0
    for a, b, song in mainsay.groups(t, main or before == "main"):
        if song:
            words_ = " ".join(ws[a:b])
            if mainsay.named(words_) and not mainsay.without(words_) and b < len(ws):
                continue  # "main playlist: ...", and what to do there follows
            cmd = on_main(words_, words_)
            if cmd.plan.get("act") == "?" and not mainsay.named(words_):
                continue
            begin, before = b, "main"
            out.append((cmd, b))
            continue
        said = " ".join(ws[begin:b]) if begin < a else " ".join(ws[a:b])
        if before == "voice" and out and wishes.quiet_first(" ".join(ws[a:b])):
            was = out[-1][0]  # "let me record and go silent": one request
            bars = wishes.count_bars(said) or was.value
            out[-1] = (
                replace(was, hints=("silent",), value=bars, text=f"{was.text} and {said}"),
                b,
            )
            begin = b
            continue
        cmd = parse(" ".join(ws[a:b]))
        bare = not VERBS.search(" ".join(ws[a:b]))
        on = bool(cmd.part) and before in PASSED_ON
        if bare and on and cmd.do in ("add", "none"):
            # "solo the kick and the bass": the second is heard as well
            how = "unmute" if before == "solo" else before
            cmd = replace(cmd, do=how, lead_in=False, groove="")
        chat = bare and b - a > 8  # a part's name in small talk
        if cmd.do == "none" or chat:
            continue  # words in between: they stay with what comes next
        begin = b
        out.append((replace(cmd, text=said), b))
        before = cmd.do
    if len(out) > 1 and out[0][0].do == "play":  # "start with a trap beat": it plays anyway
        out = out[1:]
    # drums said one by one come in together, as one request
    return _together(out)


def _together(cmds: list[tuple[Command, int]]) -> list[tuple[Command, int]]:
    out: list[tuple[Command, int]] = []
    for cmd, end in cmds:
        was = out[-1][0] if out else None
        drum = cmd.part in PARTS and bool(PARTS[cmd.part].drum)
        if (was and drum and cmd.do == was.do == "add" and not was.groove
                and not cmd.groove and not cmd.what and not was.what and was.part in PARTS
                and PARTS[was.part].drum):  # fmt: skip
            both = tuple(dict.fromkeys((*(was.parts or (was.part,)), cmd.part)))
            out[-1] = (replace(was, parts=both, text=f"{was.text} and {cmd.text}"), end)
        else:
            out.append((cmd, end))
    return out


def words(text: str) -> list[str]:
    return _plain(text).split()


# ── the vocabulary, for a speech grammar ─────────────────────────────────

SPOKEN = {"808": "eight oh eight", "808s": "eight oh eights"}


def spoken_parts() -> list[str]:
    """Every name of every part, as it is said."""
    out = [SPOKEN.get(w, w) for p in PARTS.values() for w in p.words]
    out += ["hi hats", "high hats", "sub bass", *DRUM_WORDS, "beat"]
    return sorted(set(out))


def tempo_words() -> list[str]:
    """60 to 200 as said: "ninety", "one twenty eight"."""
    units = {v: k for k, v in NUMBERS.items() if 0 < v < 10}
    teens = {v: k for k, v in NUMBERS.items() if v >= 10}
    tens = {v: k for k, v in TENS.items()}

    def two(n: int) -> str:
        if n < 10:
            return "oh " + units[n] if n else ""
        if n < 20:
            return teens[n]
        return (tens[n - n % 10] + (" " + units[n % 10] if n % 10 else "")).strip()

    big = {100: "one hundred", 200: "two hundred"}
    return [two(n) if n < 100 else big[n] if n in big else f"one {two(n - 100)}"
            for n in range(60, 201)]  # fmt: skip


# ── doing it ─────────────────────────────────────────────────────────────


def genre_of(song: model.Project) -> str:
    from fruitylang.studio import genres

    if song.genre in genres.BY_ID:
        return song.genre
    tempo = song.tempo or 124
    return min(genres.BY_TEMPO, key=lambda g: (abs(genres.BY_TEMPO[g].tempo - tempo), g != "house"))


def pick_sound(kind: str, hints: list[str] | tuple[str, ...], instead: str = "", genre: str = "",
               named: str = "") -> str:  # fmt: skip
    """The sound for a part: the one of FruityLang's own that fits best what was said and the
    genre, or the one `named`; FL's when FruityLang's plugins aren't there; "" when neither is.
    `instead`: the sound it has: the next that fits, so asking again and again goes through all."""
    from fruitylang.studio import catalog, voices

    best = named or voices.pick(kind, list(hints), HINTS, genre, instead)
    for name in (best, PARTS[kind].fallback, "FL Keys"):
        if name:
            try:
                return str(catalog.sound(name))
            except (ValueError, FileNotFoundError):
                continue
    return ""


def free_pattern_name(song: model.Project, base: str = "Create") -> str:
    used = {p.name for p in song.patterns}
    n = 1
    while f"{base} {n}" in used:
        n += 1
    return f"{base} {n}"


def free_channel_name(song: model.Project, base: str) -> str:
    used = {r.name for r in song.rack}
    if base not in used:
        return base
    n = 2
    while f"{base} {n}" in used:
        n += 1
    return f"{base} {n}"


NEW_SONG = "This song plays FL's own channels. Start a new song to create here"


def ours(song: model.Project) -> None:
    """Create adds its own instruments: not to a song whose patterns play FL's channels."""
    if not song.rack and song.channels():
        raise ValueError(NEW_SONG)


def pattern_of(song: model.Project, pid: str | None, bars: int = 2) -> model.Pattern:
    """The Create pattern: the one asked for, or a new one."""
    from fruitylang.studio import jam

    found = song.pattern(pid or "")
    if found is not None:
        jam.join(song, found)
        return found
    pat = model.Pattern(
        id=new_id("p"), name=free_pattern_name(song), color="#ff8a3d",
        bars=max(1, min(MOST_BARS, bars)),
    )  # fmt: skip
    song.patterns.append(pat)
    jam.join(song, pat)
    return pat


def tile(pat: model.Pattern, bars: int) -> None:
    """Make a pattern longer by repeating what it has (as the page's own resize does)."""
    old, new = pat.steps(), bars * model.STEPS_PER_BAR
    if bars <= pat.bars:
        return
    pat.bars = bars
    for key, notes in pat.roll.items():
        pat.roll[key] = [
            (float(n[0]) + t, float(n[1]), int(n[2]), int(n[3]))
            for t in range(0, new, old) for n in notes if n[0] < old
        ]  # fmt: skip
    for grid in (pat.rows, pat.notes):
        for key, row in grid.items():
            full = (list(row) + [0] * old)[:old]
            grid[key] = [full[i % old] for i in range(new)]


def _row(kind: str, genre: str, steps: int) -> list[int]:
    """A drum's hits over the pattern: the genre's own beat, or a plain one."""
    from fruitylang.studio import drums, genres

    plain = {
        "kick": drums.FOUR, "snare": drums.BACK, "clap": drums.BACK, "hat": drums.EIGHTHS,
        "open": drums.OFF, "perc": "...x......x..x..", "shaker": "x.xxx.xxx.xxx.xx",
        "rim": "...x.....x....x.", "ride": "x.x.x.x.x.x.x.x.", "tom": ".............xxx",
        "conga": "..x..x....x..x.x",
    }  # fmt: skip
    beat = genres.BY_ID[genre].beat
    pattern = beat.get(kind) or (beat.get("snare") if kind == "clap" else None) or plain[kind]
    cells = [drums.VEL.get(c, 92 if c in drums.ROLLS else 0) for c in pattern]
    return [cells[i % len(cells)] for i in range(steps)]


def drum_kind(drum: str) -> str:
    """The part a drum of drums.py is: "hat" -> "hats"."""
    return next((k for k, p in PARTS.items() if p.drum == drum), "perc")


def add_groove(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "groove": "house/Four on the floor"}: a beat by its name, instead of the
    loop's drums. A song with nothing else in it takes the beat's tempo too."""
    from fruitylang.studio import drums, genres

    genre, _, title = str(body.get("groove", "")).partition("/")
    if title == "*":  # another beat of the song's genre
        genre = genre or genre_of(studio.project)
        others = [name for name, _ in drums.PATTERNS[genre] if name != body.get("not")]
        title = random.choice(others)
    beat = next((rows for name, rows in drums.PATTERNS.get(genre, []) if name == title), None)
    if beat is None:
        raise ValueError("There's no beat with that name")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        pat = pattern_of(song, body.get("pattern"), 2)
        alone = not song.clips and not any(
            p.channels() - (drum_channels(song, p) if p is pat else set()) for p in song.patterns
        )
        for ch in drum_channels(song, pat):
            for grid in (pat.rows, pat.notes, pat.roll):
                grid.pop(str(ch), None)
        tile(pat, drums.bars_of(beat))
        added: list[dict[str, Any]] = []
        for drum in sorted(beat, key=drums.ORDER.index):
            try:
                ch = drums.channel_for(song, drum, genre)
            except FileNotFoundError as e:
                raise ValueError(str(e)) from None
            when = drums.hits(beat[drum], pat.bars, genres.BY_ID[genre].swing)
            drums.fill(pat, str(ch), when)
            dress.dress(song, ch, "", genre, drum)
            added.append({"part": drum_kind(drum), "channel": ch, "name": song.rack[ch].name,
                          "color": song.rack[ch].color})  # fmt: skip
        out: dict[str, Any] = {"pattern": pat.id, "name": pat.name, "bars": pat.bars,
                               "added": added, "groove": title, "genre": genre}  # fmt: skip
        if alone:
            song.genre = genre
            out["tempo"] = genres.BY_ID[genre].tempo
        dress.finish(song, genre)
        studio.put(song.model_dump())
    return out


def drum_channels(song: model.Project, pat: model.Pattern) -> set[int]:
    """The pattern's channels that are drums: samples from a drum kit, by their sound or name,
    and never a voice that was sung in."""
    from fruitylang.studio import singing
    from fruitylang.studio.roles import DRUMS, role

    out: set[int] = set()
    for ch in pat.channels():
        if ch >= len(song.rack):
            continue
        name = song.rack[ch].name.lower()
        known = role(name) in DRUMS and not re.search(r"bass|808|sub|lead", name)
        hit = str(ch) in pat.rows and not any(pat.notes.get(str(ch), []))
        if (hit or known) and not singing.is_voice(song, ch):
            out.add(ch)
    return out


def _hits(where: str, steps: int) -> list[tuple[float, int]]:
    """ "4,12" (16ths of a bar) or "triplets": when a drum hits, and how hard."""
    if where == "triplets":
        each = [(i * 4 / 3, 100 if i % 3 == 0 else 76) for i in range(12)]
    else:
        at = sorted({int(s) for s in where.split(",") if s.strip().isdigit() and int(s) < 16})
        if not at:
            raise ValueError("Say when it should hit: on two and four, on every beat")
        many = len(at) > 4
        each = [(float(s), 100 if s % 4 == 0 or not many else 84 if s % 2 == 0 else 66) for s in at]
    return [(round(bar + s, 3), v) for bar in range(0, steps, 16) for s, v in each]


def add_drums(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "parts": ["kick", ...], "groove"?, "hits"?: when ("4,12", "triplets")}: drums
    into the Create pattern, at once."""
    from fruitylang.studio import drums

    if body.get("groove"):
        return add_groove(studio, body)
    kinds = [str(k) for k in body.get("parts") or [body.get("part", "")]]
    if not kinds or any(k not in PARTS or not PARTS[k].drum for k in kinds):
        raise ValueError("Say which drum: kick, snare, clap, hats, open hat, percussion")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        genre = genre_of(song)
        pat = pattern_of(song, body.get("pattern"), int(body.get("bars") or 2))
        added: list[dict[str, Any]] = []
        for kind in kinds:
            drum = PARTS[kind].drum
            try:
                ch = drums.channel_for(song, drum, genre)
            except FileNotFoundError as e:
                raise ValueError(str(e)) from None
            if body.get("hits"):
                for grid in (pat.rows, pat.notes, pat.roll):
                    grid.pop(str(ch), None)
                drums.fill(pat, str(ch), _hits(str(body["hits"]), pat.steps()))
            else:
                pat.rows[str(ch)] = _row(drum, genre, pat.steps())
            dress.dress(song, ch, "", genre, drum)
            added.append({"part": kind, "channel": ch, "name": song.rack[ch].name,
                          "color": song.rack[ch].color or PARTS[kind].color})  # fmt: skip
        dress.finish(song, genre)
        studio.put(song.model_dump())
    return {"pattern": pat.id, "name": pat.name, "bars": pat.bars, "added": added}


def key_here(song: model.Project, pat: model.Pattern | None) -> tuple[int, str] | None:
    """The song's key, or while it has none the one the loop's tunes are in, as (root, scale)."""
    from fruitylang.studio import genres, hum, making

    if song.key or pat is None:
        return hum.key_of(song.key)
    root, scale, _, tunes = making.harmony(song, pat, genres.BY_ID[genre_of(song)])
    return (root % 12, scale) if tunes and root >= 0 else None


def fold(
    notes: list[list[float]], first: int, bars: int, *, most: int = MOST_BARS
) -> tuple[list[list[float]], int]:
    """A hummed tune into a loop of `bars`: notes at steps from bar `first` of the take's own
    clock, which runs with the loop. A tune longer than the loop makes it longer (to 1, 2, 4, 8
    bars); it then starts where the loop started before it. Returns the notes and the bars."""
    if not notes:
        return [], bars
    at = [n[0] + first * model.STEPS_PER_BAR for n in notes]
    lo = min(at)
    hi = max(a + n[1] for a, n in zip(at, notes, strict=True))
    span = max(1, math.ceil((hi - lo) / model.STEPS_PER_BAR - 0.13))
    grown = bars
    while grown < min(span, most):
        grown *= 2
    grown = min(grown, max(bars, most))
    shift = 0.0
    if grown > bars:  # the take's first bar, as a whole number of the old loops
        shift = math.floor(lo / model.STEPS_PER_BAR / bars) * bars * model.STEPS_PER_BAR
    steps = grown * model.STEPS_PER_BAR
    out: dict[float, list[float]] = {}
    for a, n in zip(at, notes, strict=True):
        pos = round((a - shift) % steps, 3)
        size = max(0.5, min(float(n[1]), steps - pos))
        was = out.get(pos)
        if was is None or n[3] > was[3]:
            out[pos] = [pos, size, float(n[2]), float(n[3])]
    folded = sorted(out.values())
    for a, b in itertools.pairwise(folded):
        a[1] = max(0.5, min(a[1], b[0] - a[0]))
    return folded, grown


def chords(notes: list[list[float]], key: tuple[int, str] | None) -> list[list[float]]:
    """Each hummed note as the root of a chord in the key: the third and fifth above it."""
    from fruitylang.studio import genres

    scale = genres.SCALES[key[1]] if key else [0, 2, 4, 5, 7, 9, 11]
    root = key[0] if key else 0
    out: list[list[float]] = []
    for at, size, note, vel in notes:
        n = int(note)
        degree = min(range(7), key=lambda d: abs((n - root - scale[d]) % 12))
        base = n - ((n - root - scale[degree]) % 12)
        out.append([at, size, float(base), vel])
        for up in (2, 4):
            d = degree + up
            out.append([at, size, float(base + scale[d % 7] - scale[degree] + 12 * (d // 7)),
                        max(40.0, vel - 14)])  # fmt: skip
    return out


def new_part(song: model.Project, part: str, hints: list[str], named: str = "") -> int:
    """A channel for a tune: a fitting sound, as loud as that part should be, on a mixer track of
    its own with the genre's mix."""
    from fruitylang.studio import voices

    p, genre = PARTS[part], genre_of(song)
    sound = pick_sound(part, hints, genre=genre, named=named)
    ch, insert, name = len(song.rack), free_insert(song, []), free_channel_name(song, p.label)
    song.rack.append(model.Instrument(name=name, sound=sound, color=p.color, insert=insert,
                                      volume=voices.level(part, sound), cut=part in dress.LOW))  # fmt: skip  # noqa: E501
    song.mixer[str(insert)] = model.Strip(name=name, color=p.color)
    dress.dress(song, ch, part, genre)
    dress.finish(song, genre)
    return ch


def hum(
    studio: Studio,
    data: bytes,
    *,
    pattern: str | None,
    part: str,
    hints: list[str],
    channel: int | None,
    tempo: float,
    zero: float,
) -> dict[str, Any]:
    """A tune hummed over the loop: on the part's channel (a new one with a fitting sound, or
    the one given, whose notes it replaces), folded into the loop."""
    from fruitylang.studio import hum as tunes

    if part not in PARTS or PARTS[part].drum:
        raise ValueError("Only a tune can be hummed: a bass, a lead, a pad, chords")
    if not (10 <= tempo <= 999 and math.isfinite(zero)):
        raise ValueError("That tempo or start time can't be right")
    p = PARTS[part]
    key = key_here(studio.project, studio.project.pattern(pattern or ""))
    tune = tunes.transcribe(tunes.load(data), tempo, zero, free=False, key=key, middle=p.middle)
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        pat = pattern_of(song, pattern)
        notes, bars = fold(tune.notes, tune.first, pat.bars)
        if part == "chords":
            notes = chords(notes, key or tunes.key_of(tune.key))
        tile(pat, bars)
        if channel is None or not 0 <= channel < len(song.rack):
            channel = new_part(song, part, hints)
        key_s = str(channel)
        pat.rows.pop(key_s, None)
        pat.notes.pop(key_s, None)
        pat.roll[key_s] = [(a, b, int(n), int(v)) for a, b, n, v in notes]
        ins = song.rack[channel]
        if not song.key and tune.key:  # what comes next is in the same key
            song.key = tune.key
        studio.put(song.model_dump())

    def redo(ear: list[Any]) -> tuple[tunes.Tune, list[Any]]:
        t = tunes.transcribe(
            tunes.load(data), tempo, zero, free=False, key=key, middle=p.middle, ear=ear
        )
        again, _ = fold(t.notes, t.first, pat.bars)
        t.zero = tune.zero  # folded into the loop: where it starts is settled
        return t, chords(again, key or tunes.key_of(t.key)) if part == "chords" else again

    tunes.again(studio, data, tune, pat.id, channel, redo, 15 / tempo)
    return {
        "pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": channel,
        "label": ins.name, "color": ins.color or p.color, "sound": ins.sound, "part": part,
        "notes": notes, "key": tune.key,
    }  # fmt: skip


# where a busier drum gets its next hits, in 16ths of a bar, the first that is free first
FILLS = {
    "kick": (10, 7, 14, 3, 6, 11), "snare": (15, 7, 9, 2, 10, 5), "clap": (15, 11, 7),
    "hats": (2, 6, 10, 14, 3, 7, 11, 15, 1, 5, 9, 13), "": (3, 11, 6, 14, 7, 15, 2, 10),
}  # fmt: skip
WEIGHT = (0, 14, 7, 11, 3, 13, 6, 10, 1, 15, 8, 12, 4, 9, 5, 2)  # of a 16th: 0 is strongest


def busier_row(row: list[int], kind: str) -> list[int]:
    """A quarter more hits, softer, where that drum likes them."""
    out = list(row)
    on = [v for v in row if v]
    soft = max(30, round(sum(on) / len(on) * 0.62)) if on else 80
    places = FILLS.get(kind, FILLS[""])
    bars = max(1, len(row) // model.STEPS_PER_BAR)
    left = max(bars, math.ceil(len(on) / 4))
    for step in places:
        for bar in range(bars):
            at = bar * model.STEPS_PER_BAR + step
            if left and at < len(out) and not out[at]:
                out[at] = soft
                left -= 1
    return out


def simpler_row(row: list[int]) -> list[int]:
    """A quarter fewer hits: the softest in the weakest places go first. One always stays."""
    out = list(row)
    on = [i for i, v in enumerate(row) if v]
    gone = sorted(on, key=lambda i: (-(WEIGHT[i % 16] - row[i] / 16), -i))
    for i in gone[: max(1, len(on) // 4) if len(on) > 1 else 0]:
        out[i] = 0
    return out


def busier_tune(notes: list[model.RollNote]) -> list[model.RollNote]:
    """The longest notes are played twice as fast."""
    long = sorted((n for n in notes if n[1] >= 2), key=lambda n: (-n[1], n[0]))
    cut = set(long[: max(1, math.ceil(len(notes) / 3))])
    out: list[model.RollNote] = []
    for n in notes:
        if n in cut:
            half = n[1] / 2
            out += [(n[0], half, n[2], n[3]), (n[0] + half, half, n[2], max(30, n[3] - 16))]
        else:
            out.append(n)
    return out


def simpler_tune(notes: list[model.RollNote]) -> list[model.RollNote]:
    """The shortest, weakest notes go, and the ones before them are held in their place."""
    starts = sorted({n[0] for n in notes})
    if len(starts) < 2:
        return notes
    size = {s: max(n[1] for n in notes if n[0] == s) for s in starts}
    weak = sorted(starts[1:], key=lambda s: (size[s], -WEIGHT[int(s) % 16]))
    gone = set(weak[: max(1, len(starts) // 4)])
    kept = [n for n in notes if n[0] not in gone]
    out: list[model.RollNote] = []
    stays = sorted({n[0] for n in kept})
    for n in kept:
        after = [g for g in gone if g >= n[0] and not any(n[0] < k <= g for k in stays)]
        end = max([n[0] + n[1], *(g + size[g] for g in after)])
        out.append((n[0], end - n[0], n[2], n[3]))
    return out


HOW = ("remove", "louder", "quieter", "busier", "simpler", "sound", "octave")
NO = {
    "sound": "There's no other sound for that", "octave": "That can't move by an octave",
    "swing": "There's nothing between the beats to swing", "tight": "It's on the grid already",
    "unmute": "Everything plays already", "dry": "There are no effects on it",
    "bars": "The loop is that long already", "harmony": "Only a tune can be harmonised",
    "tune": "It's all in tune already",
    "layer": "Only a tune can be layered", "fx": "That's as far as it goes",
    "short": "Only a tune's notes can be shorter", "long": "They're held as long as they can be",
    "broken": "Only chords can be broken up", "strum": "Only a tune can be strummed",
    "sevenths": "The chords have their sevenths already", "lock": "It follows the kick already",
    "thin": "There are too few to leave some out",
}  # fmt: skip


def _nudged(song: model.Project, pat: model.Pattern, ch: int, how: str, body: dict[str, Any],
            drum: bool) -> bool:  # fmt: skip
    """One part of the loop, changed as asked. False: it couldn't be."""
    key = str(ch)
    kinds = cast("dict[str, Any]", body.get("kinds") or {})
    kind = str(kinds.get(key, ""))
    if how in ("busier", "simpler"):
        more = how == "busier"
        if key in pat.rows:
            row = pat.rows[key]
            pat.rows[key] = busier_row(row, kind) if more else simpler_row(row)
            if key in pat.notes:  # new hits play the note before them
                last = 0
                for i, n in enumerate(pat.notes[key]):
                    last = n or last
                    if i < len(pat.rows[key]) and pat.rows[key][i]:
                        pat.notes[key][i] = last
        if key in pat.roll:
            tune = pat.roll[key]
            pat.roll[key] = busier_tune(tune) if more else simpler_tune(tune)
        return True
    if how == "octave":
        by = 12 if float(body.get("value") or 1) > 0 else -12
        if drum or key not in pat.roll or not all(12 <= n[2] + by <= 108 for n in pat.roll[key]):
            return False
        pat.roll[key] = [(a, b, n + by, v) for a, b, n, v in pat.roll[key]]
        return True
    if ch >= len(song.rack):
        return False
    ins = song.rack[ch]
    hints = [str(h) for h in cast("list[Any]", body.get("hints") or [])]
    if drum:
        new = str(body.get("what") or "")
        return (
            _drum_as(song, ch, new)
            if new in PARTS and new != kind
            else _other_drum(song, ch, kind, hints)
        )
    from fruitylang.studio import voices

    part = kind if kind in PARTS and not PARTS[kind].drum else "lead"
    named = str(body.get("sound") or "")
    back, dice = float(body.get("value") or 0) < 0, body.get("what") == "random"
    if not named and (back or dice):
        named = voices.step(part, ins.sound, back, dice)
    fresh = pick_sound(part, hints, ins.sound, genre_of(song), named)
    tone = next((h for h in hints if h in ("dark", "bright", "warm", "soft")), "")
    if tone and (not fresh or fresh == ins.sound):  # nothing darker to be had: this one, darker
        return dress.turn(song, ch, tone, 1.0)
    if not fresh or fresh == ins.sound:
        return False
    was, now = voices.level(part, ins.sound), voices.level(part, fresh)
    ins.volume = round(max(0.1, min(1.0, (ins.volume or voices.USUAL) * now / was)), 3)
    ins.sound, ins.knobs, ins.state, ins.fresh = fresh, {}, "", True
    return True


def _drum_as(song: model.Project, ch: int, new: str) -> bool:
    """This drum's hits on another one: a rimshot where the snare was."""
    from fruitylang.studio import drums, genres

    part, ins, genre = PARTS[new].drum, song.rack[ch], genre_of(song)
    if not part:
        raise ValueError("A drum can take a drum's place, and an instrument an instrument's")
    ins.name = free_channel_name(song, PARTS[new].label)
    ins.sound, ins.fresh = str(drums.sound(part, genre)), True
    if part in genres.HITS:
        ins.volume = genres.fader(part, ins.sound, ins.volume or 0.6)
    return True


def _other_drum(song: model.Project, ch: int, kind: str, hints: list[str]) -> bool:
    """The same drum from another genre's kit: the one that is named, or the next."""
    from fruitylang.studio import drums, genres, voices

    ins, part = song.rack[ch], PARTS[kind].drum if kind in PARTS and PARTS[kind].drum else "kick"
    said = [voices.STYLES[h] for h in hints if h in voices.STYLES]
    paths = list(dict.fromkeys(str(drums.sound(part, g)) for g in (said or genres.BY_ID)))
    now = [p.lower() for p in paths]
    at = now.index(ins.sound.lower()) if ins.sound.lower() in now else -1
    fresh = paths[(at + 1) % len(paths)]
    if fresh.lower() == ins.sound.lower():
        return False
    ins.sound, ins.fresh = fresh, True
    if part in genres.HITS:
        ins.volume = genres.fader(part, fresh, ins.volume or 0.6)
    return True


def change(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "do": one of HOW, "channels"?: [..], "kinds"?: {channel: part}, "hints"?,
    "value"?, "what"?, "sound"?}: no channels = all of the pattern's; or one of `making.ACTS`."""
    from fruitylang.studio import making, pitching, singing

    how = str(body.get("do", ""))
    if how == "pitch":  # a recording's effect: it needs no loop
        return pitching.change(studio, body)
    if how not in (*HOW, *making.ACTS, "become"):
        raise ValueError(f"do is one of {', '.join((*HOW, *making.ACTS, 'become'))}")
    if not isinstance(body.get("kinds") or {}, dict):
        raise ValueError("kinds is {channel: part}")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        pat = song.pattern(str(body.get("pattern", "")))
        if pat is None:
            raise ValueError("There's nothing in the loop yet")
        mine = sorted(pat.channels())
        chosen = [int(c) for c in body.get("channels") or mine]
        if not set(chosen) <= set(mine):
            raise ValueError("That part isn't in the loop")
        kit, did = drum_channels(song, pat), 0
        if how == "become":  # "what": the part that takes over
            hints = [str(h) for h in cast("list[Any]", body.get("hints") or [])]
            chosen = [making.become(song, pat, chosen[0], str(body.get("what") or ""), hints,
                                    str(body.get("sound") or ""))]  # fmt: skip
            did = 1
        sung = how in pitching.NOTES and chosen and all(singing.is_voice(song, c) for c in chosen)
        if sung:
            did = pitching.on_takes(song, pat, chosen, how, float(body.get("value") or 0))
        elif how in making.ACTS:
            did = making.act(studio, song, pat, chosen, how, body)
        for ch in chosen if how in HOW and not sung else []:
            key = str(ch)
            if how in ("busier", "simpler", "sound", "octave"):
                did += _nudged(song, pat, ch, how, body, ch in kit)
            elif how == "remove":
                for grid in (pat.rows, pat.notes, pat.roll):
                    grid.pop(key, None)
            elif ch < len(song.rack):
                ins = song.rack[ch]
                far = max(0.2, min(9.0, float(body.get("value") or 1)))
                by = (1.26 if how == "louder" else 0.79) ** far
                ins.volume = round(max(0.05, min(1.0, (ins.volume or 0.78) * by)), 3)
                ins.fresh = True
        if how == "swing" and not did and not body.get("value"):
            raise ValueError("There's no swing in it")
        if how not in ("remove", "louder", "quieter") and not did:
            raise ValueError(NO.get(how, "Nothing to change"))
        studio.put(song.model_dump())
    levels = {str(c): song.rack[c].volume for c in chosen if c < len(song.rack)}
    names = {str(c): _sound_name(song.rack[c].sound) for c in chosen if c < len(song.rack)}
    return {"pattern": pat.id, "channels": chosen, "levels": levels, "sounds": names,
            "bars": pat.bars}  # fmt: skip


def _sound_name(path: str) -> str:
    return re.split(r"[\\/]", path)[-1].rsplit(".", 1)[0]


def done(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "start"?: bar, "bars"?}: the loop as a clip on a new track of the playlist."""
    from fruitylang.studio import drums

    with studio.lock:
        song = studio.project.model_copy(deep=True)
        pat = song.pattern(str(body.get("pattern", "")))
        if pat is None or not pat.channels():
            raise ValueError("Add something to the loop first")
        start = max(0.0, min(float(body.get("start") or 0), model.MAX_BARS - 1))
        bars = float(body.get("bars") or pat.bars * math.ceil(8 / pat.bars))
        bars = max(1.0, min(bars, model.MAX_BARS - start))
        lane = drums.first_free(song)
        if lane >= drums.MAX_LANES:
            raise ValueError("there are no free tracks left on the playlist")
        while len(song.lanes) <= lane:
            song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
        song.lanes[lane] = model.Lane(name=pat.name[:40])
        clip = model.Clip(id=new_id("c"), pattern=pat.id, lane=lane, start=start, bars=bars)
        song.clips.append(clip)
        song.jam = [j for j in song.jam if j.pattern != pat.id]
        studio.put(song.model_dump())
    return {"clip": clip.id, "pattern": pat.id, "lane": lane, "start": start, "bars": bars}
