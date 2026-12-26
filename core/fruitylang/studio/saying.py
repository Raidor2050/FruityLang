# ruff: noqa: E501 -- lists of what is said how
"""Written words into words a Windows voice says right: "F#m7 at 140 BPM, -14 LUFS" becomes
"F sharp minor seven at 140 beats per minute, minus 14 loudness units"."""

from __future__ import annotations

from fruitylang.studio import patterns as re

_NOTE = r"([A-G])(#|♯|b|♭)?"
_KIND = r"(maj13|maj11|maj9|maj7|maj|min11|min9|min7|min|mMaj7|m7b5|m13|m11|m9|m7|m6|m|dim7|dim|aug|sus2|sus4|7sus4|add9|13|11|9|7|6)"
_CHORD = re.compile(rf"(?<![\w#]){_NOTE}{_KIND}(?:/{_NOTE})?(?![\w#])")
_SHARP = re.compile(r"(?<![\w])([A-G])(#|♯|b|♭)(?![\w#])")
_KINDS = {
    "maj13": "major thirteen", "maj11": "major eleven", "maj9": "major nine", "maj7": "major seven", "maj": "major", "min11": "minor eleven",
    "min9": "minor nine", "min7": "minor seven", "min": "minor", "mMaj7": "minor major seven", "m7b5": "minor seven flat five", "m13": "minor thirteen",
    "m11": "minor eleven", "m9": "minor nine", "m7": "minor seven", "m6": "minor six", "m": "minor", "dim7": "diminished seven", "dim": "diminished",
    "aug": "augmented", "sus2": "suss two", "sus4": "suss four", "7sus4": "seven suss four", "add9": "add nine", "13": "thirteen", "11": "eleven",
    "9": "nine", "7": "seven", "6": "six",
}  # fmt: skip
_SIGN = {"#": " sharp", "♯": " sharp", "b": " flat", "♭": " flat", None: "", "": ""}
_ROMAN = {
    "I": "one",
    "II": "two",
    "III": "three",
    "IV": "four",
    "V": "five",
    "VI": "six",
    "VII": "seven",
}
_ROMANS = re.compile(
    r"\b((?:VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i))((?: (?:VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i))+)\b"
)
_UNITS = [
    (r"\bkHz\b", "kilohertz"), (r"\bHz\b", "hertz"), (r"\bdBTP\b|\bdB TP\b", "decibels true peak"), (r"\bdB\b", "decibels"), (r"\bLUFS\b", "loudness units"),
    (r"\bms\b", "milliseconds"), (r"\bBPM\b", "beats per minute"), (r"\bkbps\b", "kilobits per second"),
]  # fmt: skip
_WORDS = [
    (r"\b1/2\b", "half"), (r"\b1/4\b", "quarter"), (r"\b1/8\b", "eighth"), (r"\b1/16\b", "sixteenth"), (r"\b1/32\b", "thirty-second"),
    (r"\b(\d+)/(4|8|16)\b", r"\1 \2"), (r"\b808s\b", "eight-oh-eights"), (r"\b808\b", "eight-oh-eight"), (r"\b909\b", "nine-oh-nine"), (r"\b303\b", "three-oh-three"),
    (r"\b707\b", "seven-oh-seven"), (r"\b606\b", "six-oh-six"), (r"\bR&B\b", "R and B"), (r"\b(?:D&B|DnB)\b", "drum and bass"), (r"(?i)\blo-?fi\b", "low fye"), (r"(?i)\bhi-?fi\b", "high fye"),
    (r"(?i)\bhi-hats?\b", "hi hats"), (r"\bEQs?\b", "E Q"), (r"\bLFOs?\b", "L F O"), (r"\bFM\b", "F M"), (r"\bADSR\b", "A D S R"), (r"\bDJs?\b", "D J"), (r"\bMIDI\b", "middy"), (r"\bVST3?s?\b", "V S T"),
    (r"\bWAV\b", "wave"), (r"\bFLAC\b", "flack"), (r"\bOGG\b", "ogg"), (r"\bMP3\b", "M P 3"), (r"\bFL Studio\b", "F L Studio"), (r"\bDAWs?\b", "daw"), (r"\bSSL\b", "S S L"), (r"\bTR-?eight-oh-eight\b", "T R eight-oh-eight"),
    (r"\bDX7\b", "D X seven"), (r"\bMPC\b", "M P C"), (r"\bCtrl\b", "Control"), (r"\bUK\b", "U K"),
    # words that are written the same and said another way: the low one, the one in front, the live one
    (r"\bbasses\b", "bases"), (r"\bbass(lines?)?\b", r"base\1"), (r"\bBasses\b", "Bases"), (r"\bBass(lines?)?\b", r"Base\1"), (r"\bleads?\b(?= (?:sound|line|synth|melody|vocal|part|in|is|has|was|plays)|[.,:;!?]|$)", "leed"),
    (r"(?<=\bthe )lead\b|(?<=\ba )lead\b|(?<=\bnew )lead\b", "leed"), (r"\bLead\b(?=[:,. ])", "Leed"),
    (r"\breese\b", "reece"), (r"\bReese\b", "Reece"), (r"\barps?\b", "arp"), (r"\bdubstep\b", "dub step"), (r"\bappoggiatura\b", "appodge atoora"),
    (r"\bVoiceNox\b", "Voice Nox"), (r"\bCutieRuti\b", "Cutie Ruti"), (r"\bAlleyWoop\b", "Alley Woop"), (r"\bStationWagon\b", "Station Wagon"), (r"\bFruityLang\b", "Fruity Lang"), (r"\b([Bb])raam(s?)\b", r"\1rahm\2"), (r"\bspiccato\b", "spick ah toe"), (r"\bpizzicato\b", "pitsi cah toe"), (r"\btimpani\b", "timpany"),
    (r"\bLangLibrary\b", "Lang Library"),
]  # fmt: skip
_RULES = [(re.compile(a), b) for a, b in (*_UNITS, *_WORDS)]


def _chord(m: re.Match[str]) -> str:
    low = f" over {m[4]}{_SIGN[m[5]]}" if m[4] else ""
    return f"{m[1]}{_SIGN[m[2]]} {_KINDS[m[3]]}{low}"


def _numerals(m: re.Match[str]) -> str:
    return ", ".join(_ROMAN[x.upper()] for x in m[0].split())


def aloud(text: str) -> str:
    """The text as it should be said."""
    t = text.replace("\u2019", "'").replace("“", "").replace("”", "").replace('"', "")
    t = re.sub(r"(?<=[A-Za-z]): ", ", ", t)  # "Bass: Reese" is a pause
    t = re.sub(r" ?[·→] ?", ", ", t)
    t = re.sub(r"(?<![RD])&|&(?!B)", " and ", t)
    t = _CHORD.sub(_chord, t)
    t = _SHARP.sub(lambda m: m[1] + _SIGN[m[2]], t)
    t = _ROMANS.sub(_numerals, t)
    t = re.sub(r"(?<![\w.])[-\u2212](\d)", r"minus \1", t)
    t = re.sub(r"(\d+) to 1\b|(\d+):1\b", lambda m: f"{m[1] or m[2]} to one", t)
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t).replace("%", " percent")
    for rule, to in _RULES:
        t = rule.sub(to, t)
    return re.sub(r"\s+", " ", t).strip()


def sentences(text: str, most: int = 170) -> list[str]:
    """In pieces a voice can say in one breath: some voices stop halfway through a long one."""
    out: list[str] = []
    for s in re.split(r"(?<=[.!?]) +(?=[A-Z0-9“\"])", text.strip()):
        while len(s) > most:
            cut = max(s.rfind(x, 40, most) for x in (", ", ": ", "; "))
            cut = cut + 1 if cut > 0 else (s.rfind(" ", 0, most) if " " in s[:most] else most)
            out.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            out.append(s)
    return out
