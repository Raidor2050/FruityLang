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
import re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import model, spoken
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
    drum: str = ""  # the drum it is (drums.py's names), or "" for a tune that's hummed
    groups: tuple[str, ...] = ()  # The LangLibrary's preset groups to pick from, best first
    default: str = ""  # the preset when nothing said fits better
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
    "perc": Part("Percussion", ("percussion", "perc", "percs"), drum="perc", color="#ff7ad9"),
    "shaker": Part("Shaker", ("shaker", "shakers"), drum="shaker", color="#ff7ad9"),
    "rim": Part("Rim", ("rim", "rimshot", "rims"), drum="rim", color="#8cb8ff"),
    "ride": Part("Ride", ("ride", "cymbal"), drum="ride", color="#a6f04f"),
    "tom": Part("Toms", ("tom", "toms"), drum="tom", color="#a98bff"),
    "conga": Part("Conga", ("conga", "congas", "bongo", "bongos"), drum="conga", color="#ffb35c"),
    "sub": Part("Sub bass", ("sub", "subs", "sub bass"), groups=("Subs",), default="Deep Sub",
                fallback="Sytrus: Sub bass", middle=36, color="#a98bff"),
    "808": Part("808", ("808", "808s", "eight oh eight"), groups=("808",), default="Long 808",
                fallback="Fruity DX10: FM Sub", middle=36, color="#ff6370"),
    "bass": Part("Bass", ("bass", "bassline", "bass line", "basses"), groups=("Basses", "Subs"),
                 default="Hollow Bass", fallback="Sytrus: Sub bass", middle=43, color="#4fd8ff"),
    "lead": Part("Lead", ("lead", "leads", "melody", "hook", "topline", "synth", "synths"),
                 groups=("Leads", "Plucks"), default="Stadium Saw", fallback="Sytrus: Fat saw",
                 middle=69, color="#ff8a3d"),
    "pad": Part("Pad", ("pad", "pads", "atmosphere", "ambience"), groups=("Pads",),
                default="Warm Analog", fallback="Sytrus: Dark heaven", middle=60,
                color="#4ff0b8"),
    "chords": Part("Chords", ("chords", "chord", "progression"), groups=("Keys", "Pads"),
                   default="Neo Soul Keys", fallback="FL Keys", middle=60, color="#ffd84d"),
    "pluck": Part("Pluck", ("pluck", "plucks", "arp", "arpeggio"), groups=("Plucks",),
                  default="Crystal Pluck", fallback="Sytrus: Mallet", middle=67,
                  color="#ffd9a0"),
    "keys": Part("Keys", ("keys", "piano", "rhodes", "organ", "keyboard"),
                 groups=("Pianos", "Keys"), default="Studio Grand", fallback="FL Keys",
                 middle=62, color="#fbf5ea"),
    "bell": Part("Bells", ("bell", "bells", "chime", "chimes"), groups=("Bells", "Mallets"),
                 default="Glass Bells", fallback="Sytrus: Dream bell", middle=74,
                 color="#8cb8ff"),
    "strings": Part("Strings", ("strings", "string", "violin", "violins", "cello"),
                    groups=("Pads",), default="Dusk Strings", fallback="Sytrus: Dark heaven",
                    middle=62, color="#ff7ad9"),
    "guitar": Part("Guitar", ("guitar", "guitars"), groups=("Strings Plucked",),
                   default="Nylon Guitar", fallback="Sytrus: Acoustic nylon", middle=60,
                   color="#ffb35c"),
    "vocal": Part("Vocal", ("vocal", "vocals", "voice", "choir", "vox"), groups=("Leads", "Pads"),
                  default="Vocal Chop", fallback="Sytrus: Glass", middle=67, color="#ffd9a0"),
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
}  # fmt: skip
GENERIC = {"synth", "synths"}  # a part only when nothing else is named: "a synth pad" is a pad
# a hint that is also a part's name says which preset, not which part, after another part
SOUND_WORDS = {"rhodes", "organ", "piano", "choir", "whistle", "flute", "kalimba", "marimba",
               "harp", "upright", "slap"}  # fmt: skip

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
    """`do`: add, again, remove, louder, quieter, tempo, faster, slower, undo, done, play, stop,
    clear, help, or none; busier, simpler, sound, octave (`value` up or down); section (a new one,
    `part` its kind), goto (`part`, or `value` its number), playall, send. `part`: a key of PARTS,
    or "drums"."""

    do: str
    part: str = ""
    hints: tuple[str, ...] = ()
    value: float = 0.0
    text: str = ""
    lead_in: bool = False  # "...that goes": the hum follows straight on
    parts: tuple[str, ...] = field(default=())
    groove: str = ""  # a beat by name: "house/Four on the floor"

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"do": self.do, "text": self.text}
        if self.part:
            out["part"] = self.part
            out["parts"] = list(self.parts or (self.part,))
            p = PARTS.get(self.part)
            out["label"] = "Drums" if self.part == "drums" else p.label if p else self.part
            out["hum"] = (self.do in ("add", "again") and self.part != "drums" and p is not None
                          and not p.drum)  # fmt: skip
        if self.hints:
            out["hints"] = list(self.hints)
        if self.value:
            out["value"] = self.value
        if self.lead_in:
            out["lead_in"] = True
        if self.groove:
            out["groove"], out["label"] = self.groove, self.groove.split("/")[1]
        return out


def _plain(text: str) -> str:
    """Lower case, words only, and the usual ways of writing these things made one."""
    t = " " + text.lower().replace("\u2019", "'") + " "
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


def _find_part(t: str) -> tuple[str, int]:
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
            if m.end() > at and not re.search(r"\bbass drum\b", t):
                best, at = "drums", m.end()
    return best, at


def _word_of(kind: str, t: str, end: int) -> str:
    if kind not in PARTS:
        return ""
    return max((w for w in PARTS[kind].words if t[:end].endswith(w)), key=len, default="")


def _hints(t: str, part: str) -> tuple[str, ...]:
    found: list[str] = []
    for word in HINTS:
        if re.search(rf"\b{word}\b", t) and word not in found:
            found.append(word)
    if part == "keys":
        found += [w for w in ("rhodes", "organ", "piano") if re.search(rf"\b{w}\b", t)]
    return tuple(dict.fromkeys(found))


def parse(text: str) -> Command:
    """What was said, as one command. Deterministic: the same words always do the same."""
    raw = text.strip()
    t = _plain(raw)
    words = t.split()
    if not words:
        return Command("none", text=raw)

    def has(pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", t) is not None

    part, _ = _find_part(t)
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
    if has(r"remove|delete|drop|kill|lose|get rid of|no more|take out|without|mute"):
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
    beat = spoken.groove(t, part in ("drums", "kick") or has(r"rhythm|pattern"))
    if beat is not None and (part in ("", "drums") or beat[1] == "Four on the floor"):
        tune = part and part != "drums" and not PARTS[part].drum
        if not tune:
            return Command("add", part="drums", parts=KIT, groove="/".join(beat), text=raw)
    if has(r"again|redo|one more time|try that again|another take"):
        return Command("again", part=part, text=raw)
    adding = has(r"add|make|give me|lets|now|i want|i need|bring in|put in|create|throw in")
    weak = not (part and adding)  # "more hats" is louder hats, "add more hats" adds them
    if has(r"louder|turn (it |the \w+ )?up|boost|too quiet") or (weak and has(r"more|pump|up")):
        return Command("louder", part=part, text=raw)
    if has(r"quieter|softer|turn (it |the \w+ )?down|too loud") or (weak and has(r"lower|less")):
        return Command("quieter", part=part, text=raw)
    if weak and has(r"stop|pause|hold on|wait|quiet"):
        return Command("stop", text=raw)
    if part:
        lead_in = bool(re.search(r"\b(goes|go|like|like this|sounds like|this)$", t))
        if part == "drums":
            return Command("add", part="drums", parts=KIT, hints=_hints(t, part), text=raw)
        return Command("add", part=part, hints=_hints(t, part), text=raw, lead_in=lead_in)
    if has(r"play|go|resume|start|lets hear( it)?"):
        return Command("play", text=raw)
    return Command("none", text=raw)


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
    r"faster|slower|octave|start|clear|done|hum)\b"
)


def parse_all(text: str, before: str = "") -> list[tuple[Command, int]]:
    """Everything a sentence asks for, in order, each with how many of its words (as `words` cuts
    them) it reaches to. "Remove the hats and the clap" removes both: a request without a verb of
    its own does what the one before it did (`before`: what was done before this text)."""
    t = _plain(text)
    ws = t.split()
    out: list[tuple[Command, int]] = []
    begin = 0
    for a, b in spoken.clauses(t):
        said = " ".join(ws[begin:b]) if begin < a else " ".join(ws[a:b])
        cmd = parse(" ".join(ws[a:b]))
        bare = not VERBS.search(" ".join(ws[a:b]))
        on = before in ("remove", "louder", "quieter", "busier", "simpler") and bool(cmd.part)
        if bare and on and cmd.do in ("add", "none"):
            cmd = replace(cmd, do=before, lead_in=False, groove="")
        chat = bare and b - a > 8  # a part's name in small talk
        if cmd.do == "none" or chat:
            continue  # words in between: they stay with what comes next
        begin = b
        out.append((replace(cmd, text=said), b))
        before = cmd.do
    # drums said one by one come in together, as one request
    return _together(out)


def _together(cmds: list[tuple[Command, int]]) -> list[tuple[Command, int]]:
    out: list[tuple[Command, int]] = []
    for cmd, end in cmds:
        was = out[-1][0] if out else None
        drum = cmd.part in PARTS and bool(PARTS[cmd.part].drum)
        if (was and drum and cmd.do == was.do == "add" and not was.groove and was.part in PARTS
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


def _genre(song: model.Project) -> str:
    from fruitylang.studio import genres

    if song.genre in genres.BY_ID:
        return song.genre
    tempo = song.tempo or 124
    return min(genres.BY_ID, key=lambda g: (abs(genres.BY_ID[g].tempo - tempo), g != "house"))


def pick_sound(kind: str, hints: list[str] | tuple[str, ...], instead: str = "") -> str:
    """The sound for a part: one of The LangLibrary's presets, the one whose name fits what was
    said best; FL's own when FruityLang's plugins aren't there; "" when neither is. `instead`:
    the sound it has: the next one that fits, so asking again and again goes through them all."""
    from fruitylang.studio import catalog, suite

    p = PARTS[kind]
    lib = suite.by_name("The LangLibrary")
    if lib is not None:
        presets: list[dict[str, Any]] = list(lib.get("presets") or [])
        want = [f for h in hints for f in HINTS.get(h, (h,))]
        best: tuple[float, str] | None = None
        fit: list[tuple[float, str]] = []
        for rank, group in enumerate(p.groups):
            for s in presets:
                if s.get("group") != group:
                    continue
                name = str(s.get("name", ""))
                score = sum(2 for w in want if w in name.lower()) - rank * 0.5
                score += 0.4 if name == p.default else 0
                fit.append((score, name))
                if best is None or score > best[0]:
                    best = (score, name)
        if instead and fit:
            now = re.split(r"[\\/]", instead)[-1].rsplit(".", 1)[0].lower()
            some = [f for f in fit if f[0] >= 1] if want else []
            names = [n for _, n in some] or [n for _, n in fit]
            at = next((i for i, n in enumerate(names) if n.lower() in now), -1)
            best = (0.0, names[(at + 1) % len(names)])
        if best is not None:
            try:
                return str(catalog.sound(f"The LangLibrary: {best[1]}"))
            except (ValueError, FileNotFoundError):
                pass
    for name in (p.fallback, "FL Keys"):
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


def _free_channel_name(song: model.Project, base: str) -> str:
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


def _pattern(song: model.Project, pid: str | None, bars: int = 2) -> model.Pattern:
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


def _drum_kind(drum: str) -> str:
    """The part a drum of drums.py is: "hat" -> "hats"."""
    return next((k for k, p in PARTS.items() if p.drum == drum), "perc")


def add_groove(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "groove": "house/Four on the floor"}: a beat by its name, instead of the
    loop's drums. A song with nothing else in it takes the beat's tempo too."""
    from fruitylang.studio import drums, genres

    genre, _, title = str(body.get("groove", "")).partition("/")
    beat = next((rows for name, rows in drums.PATTERNS.get(genre, []) if name == title), None)
    if beat is None:
        raise ValueError("There's no beat with that name")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        pat = _pattern(song, body.get("pattern"), 2)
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
            added.append({"part": _drum_kind(drum), "channel": ch, "name": song.rack[ch].name,
                          "color": song.rack[ch].color})  # fmt: skip
        out: dict[str, Any] = {"pattern": pat.id, "name": pat.name, "bars": pat.bars,
                               "added": added, "groove": title}  # fmt: skip
        if alone:
            song.genre = genre
            out["tempo"] = genres.BY_ID[genre].tempo
        studio.put(song.model_dump())
    return out


def drum_channels(song: model.Project, pat: model.Pattern) -> set[int]:
    """The pattern's channels that are drums: samples from a drum kit, by their sound or name."""
    from fruitylang.studio import drums

    out: set[int] = set()
    for ch in pat.channels():
        if ch >= len(song.rack):
            continue
        name = song.rack[ch].name.lower()
        known = drums.role(name) not in ("", "other") and not re.search(r"bass|808|sub|lead", name)
        hit = str(ch) in pat.rows and not any(pat.notes.get(str(ch), []))
        if hit or known:
            out.add(ch)
    return out


def add_drums(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "parts": ["kick", ...], "groove"?}: drums into the Create pattern, at once."""
    from fruitylang.studio import drums

    if body.get("groove"):
        return add_groove(studio, body)
    kinds = [str(k) for k in body.get("parts") or [body.get("part", "")]]
    if not kinds or any(k not in PARTS or not PARTS[k].drum for k in kinds):
        raise ValueError("Say which drum: kick, snare, clap, hats, open hat, percussion")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        genre = _genre(song)
        pat = _pattern(song, body.get("pattern"), int(body.get("bars") or 2))
        added: list[dict[str, Any]] = []
        for kind in kinds:
            drum = PARTS[kind].drum
            try:
                ch = drums.channel_for(song, drum, genre)
            except FileNotFoundError as e:
                raise ValueError(str(e)) from None
            pat.rows[str(ch)] = _row(drum, genre, pat.steps())
            added.append({"part": kind, "channel": ch, "name": song.rack[ch].name,
                          "color": song.rack[ch].color or PARTS[kind].color})  # fmt: skip
        studio.put(song.model_dump())
    return {"pattern": pat.id, "name": pat.name, "bars": pat.bars, "added": added}


def _key(text: str) -> tuple[int, str] | None:
    """A key's name ("A minor", "Am") as (root, scale), or None."""
    from fruitylang.studio import analysis
    from fruitylang.studio.reference import key_name

    root, _, scale = key_name(text).partition(" ")
    if root in analysis.PITCHES and scale in analysis.SCALES:
        return analysis.PITCHES.index(root), scale
    return None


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
    from fruitylang.studio import analysis

    scale = sorted(analysis.SCALES[key[1]]) if key else [0, 2, 4, 5, 7, 9, 11]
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
    from fruitylang.studio.reference import key_name

    if part not in PARTS or PARTS[part].drum:
        raise ValueError("Only a tune can be hummed: a bass, a lead, a pad, chords")
    if not (10 <= tempo <= 999 and math.isfinite(zero)):
        raise ValueError("That tempo or start time can't be right")
    p = PARTS[part]
    key = _key(studio.project.key)
    tune = tunes.transcribe(tunes.load(data), tempo, zero, free=False, key=key, middle=p.middle)
    sound = pick_sound(part, hints) if channel is None else ""
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        ours(song)
        pat = _pattern(song, pattern)
        notes, bars = fold(tune.notes, tune.first, pat.bars)
        if part == "chords":
            notes = chords(notes, key or _key(tune.key))
        tile(pat, bars)
        if channel is None or not 0 <= channel < len(song.rack):
            channel, insert = len(song.rack), free_insert(song, [])
            name = _free_channel_name(song, p.label)
            song.rack.append(model.Instrument(name=name, sound=sound, color=p.color, insert=insert))
            strip = song.mixer.setdefault(str(insert), model.Strip())
            strip.name, strip.color = strip.name or name, strip.color or p.color
        key_s = str(channel)
        pat.rows.pop(key_s, None)
        pat.notes.pop(key_s, None)
        pat.roll[key_s] = [(a, b, int(n), int(v)) for a, b, n, v in notes]
        ins = song.rack[channel]
        studio.put(song.model_dump())
    return {
        "pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": channel,
        "label": ins.name, "color": ins.color or p.color, "sound": ins.sound, "part": part,
        "notes": notes, "key": key_name(tune.key),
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
    if drum or ch >= len(song.rack):
        return False
    ins = song.rack[ch]
    hints = [str(h) for h in cast("list[Any]", body.get("hints") or [])]
    fresh = pick_sound(kind if kind in PARTS and not PARTS[kind].drum else "lead", hints, ins.sound)
    if not fresh or fresh == ins.sound:
        return False
    ins.sound, ins.fresh = fresh, True
    return True


def change(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "do": one of HOW, "channels"?: [..], "kinds"?: {channel: part}, "hints"?,
    "value"?}: no channels = all of the pattern's. "sound" and "octave" are for tunes."""
    how = str(body.get("do", ""))
    if how not in HOW:
        raise ValueError(f"do is one of {', '.join(HOW)}")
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
        for ch in chosen:
            key = str(ch)
            if how in ("busier", "simpler", "sound", "octave"):
                did += _nudged(song, pat, ch, how, body, ch in kit)
            elif how == "remove":
                for grid in (pat.rows, pat.notes, pat.roll):
                    grid.pop(key, None)
            elif ch < len(song.rack):
                ins = song.rack[ch]
                by = 1.26 if how == "louder" else 0.79
                ins.volume = round(max(0.05, min(1.0, (ins.volume or 0.78) * by)), 3)
                ins.fresh = True
        if how in ("busier", "simpler", "sound", "octave") and not did:
            no = {"sound": "There's no other sound for that",
                  "octave": "That can't move by an octave"}  # fmt: skip
            raise ValueError(no.get(how, "Nothing to change"))
        studio.put(song.model_dump())
    levels = {str(c): song.rack[c].volume for c in chosen if c < len(song.rack)}
    names = {str(c): _sound_name(song.rack[c].sound) for c in chosen if c < len(song.rack)}
    return {"pattern": pat.id, "channels": chosen, "levels": levels, "sounds": names}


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
