# ruff: noqa: E501 -- lists of what people say
"""What is said on the Create tab about the main playlist, as opposed to Create's own.

Create has a playlist of its own: the sections you build while you talk (jam.py). The main playlist
is the song on the Playlist screen. Only words that name it ("on the main playlist, move the drums
to bar 9") reach it; everything else stays with the loop and its sections. A sentence that has named
it goes on being about it until the loop or the Create playlist is named.

`plan` turns such words into what to do there, for mainlist.py. The same words always do the same.
"""

from __future__ import annotations

from typing import Any

from fruitylang.studio import patterns as re
from fruitylang.studio import spoken

Plan = dict[str, Any]

MAIN = r"main (?:playlist|play list|arrangement|timeline|song)s?"
MENTION = rf"\b(?:(on|in|to|onto|into|from|at|of|for|over|across|inside|with) )?(?:(?:the|my|our|your) )?{MAIN}\b"
_OWN = (
    r"\b(?:(?:on|in|to|from|of|at) )?(?:(?:the|my|this) )?create(?: tab)?s? (?:playlist|arrangement|sections?)\b|"
    r"\b(?:in|on) (?:the )?create(?: tab)?\b(?! an?\b)|\b(?:in|on|from) (?:the|this|my) loop\b|\bto the loop\b"
)
# words that ask for something: a clause without one goes with the clause before it
DOES = re.compile(
    r"\b(add|make|give|put|create|throw|remove|delete|drop|kill|lose|mute|unmute|solo|turn|louder|quieter|softer|"
    r"busier|simpler|darker|brighter|play|stop|pause|send|undo|redo|tempo|faster|slower|octave|clear|empty|wipe|pan|"
    r"mix|save|swing|reverse|distort|muffle|change|write|chop|transpose|humanize|move|shift|slide|nudge|push|pull|drag|"
    r"place|bring|reposition|delay|copy|duplicate|repeat|clone|loop|extend|stretch|lengthen|shorten|trim|cut|split|"
    r"swap|switch|quanti[sz]e|snap|align|tidy|tighten|close|fill|show|open|go|take|get|start|stick|erase|double|halve)\b"
)

# what Create does to a part that can be done to the same part there (mainlist.SOUND and NOTES)
CHANGES = ("tune", "louder", "quieter", "pan", "level", "fx", "dry", "sound", "busier", "simpler", "octave", "swing",
           "human", "tight", "quick", "slow", "reverse", "harmony", "roll", "fill", "transpose",
           "short", "long", "broken", "strum", "sevenths", "lock", "thin")  # fmt: skip

_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19}  # fmt: skip
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
         "ninety": 90}  # fmt: skip
_1 = "|".join(sorted(_ONES, key=len, reverse=True))
_10 = "|".join(_TENS)
_WORDS = rf"(?:(?:{_10})(?: (?:{_1}))?|(?:{_1}))"
NUM = rf"(?:\d{{1,3}}|(?:a|one|two|three|four|five) hundred(?: (?:and )?{_WORDS})?|{_WORDS})"
NTH = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "last": -1,
    "final": -1,
    "opening": 1,
}
# sections have a letter until they are named
_SECS = {**spoken.SECTIONS, "hook": "chorus", "build": "build", "break": "breakdown",
         **{f"section {x}": x.upper() for x in "abcdefgh"}}  # fmt: skip
_SEC = "|".join(sorted(_SECS, key=len, reverse=True))
SEC = (rf"(?:({'|'.join(NTH)}) )?({_SEC})(?:s\b)?(?: (?!(?:{NUM}) (?:bars?|beats?|times|tracks?)\b)(\d|one|two|three|four)\b)?"
       r"(?: (?:section|part)s?\b)?")  # fmt: skip
_A_SEC = rf"\b(?:the|my|that|this|{'|'.join(NTH)}) (?:{_SEC}|start|beginning|end)s?\b"  # "the drop": not a verb there
_UNIT = r"(bars?|beats?|half bars?)"
_LATER = r"later|forwards?|ahead|to the right|right|on|further"
_SOONER = r"earlier|sooner|backwards?|back|to the left|left|before"


def number(s: str) -> int:
    """ "9", "nine", "twenty five", "a hundred and four"."""
    if s.isdigit():
        return int(s)
    n = 0
    for w in s.split():
        n = (n or 1) * 100 if w == "hundred" else n + _ONES.get(w, _TENS.get(w, 0))
    return n


def named(t: str) -> bool:
    return re.search(MENTION, t) is not None


def loops(t: str) -> bool:
    """The loop, or Create's own playlist, is named."""
    return re.search(_OWN, t) is not None


def without(t: str) -> str:
    """The words without the name of either playlist."""
    return " ".join(re.sub(_OWN, " ", re.sub(MENTION, " ", t)).split())


def places(t: str) -> bool:
    """Words that only make sense on the main playlist, though it isn't named: bars and tracks."""
    return bool(
        re.search(r"\b(move|shift|slide|nudge|reposition|place|drag)\b", t)
        and re.search(rf"\b(?:bar|track) (?:{NUM})\b|\b(?:{NUM}|a) (?:bars?|beats?)\b", t)
    )


def groups(t: str, begun: bool = False) -> list[tuple[int, int, bool]]:
    """The sentence's requests as `spoken.clauses` cuts them (first word, end), and which are about
    the main playlist. Of those, a clause that asks for nothing itself is part of the one before:
    "swap the verse and the drop", "mute the drums and the bass"."""
    words = t.split()
    cut = spoken.clauses(t)
    said = [" ".join(words[a:b]) for a, b in cut]
    only = [bare(s) for s in said]
    on, main = begun, list[bool]()
    for s in said:
        on = True if named(s) else False if loops(s) else on
        main.append(on)
    for i, s in enumerate(said):  # named at the end: "mute the drums and the bass on the main..."
        j = i
        # "mute the drums and move the lead to bar 5 on the main playlist": all of it is there
        everywhere = re.search(rf"\b(?:on|in|inside|across) (?:the |my |our )?{MAIN}$", s)
        while (
            named(s)
            and j > 0
            and (only[j] or everywhere)
            and not main[j - 1]
            and not loops(said[j - 1])
        ):
            j -= 1
            main[j] = True
    out: list[tuple[int, int, bool]] = []
    for i, (a, b) in enumerate(cut):
        if main[i] and out and out[-1][2] and (only[i] or not without(said[i - 1])):
            out[-1] = (out[-1][0], b, True)
        elif only[i] and out and re.search(r"\b(swap|switch|trade)\b", said[i - 1]):
            out[-1] = (out[-1][0], b, False)  # "swap the verse and the drop", of Create's
        else:
            out.append((a, b, main[i]))
    return out


def bare(t: str) -> bool:
    """Only names of things, nothing that is asked."""
    return not DOES.search(re.sub(_A_SEC, " ", without(t)))


# ── where, when and which ────────────────────────────────────────────────


class _Say:
    """The words that are left, as what they mean is taken out of them."""

    def __init__(self, s: str) -> None:
        self.s = s

    def take(self, pattern: str) -> re.Match[str] | None:
        m = re.search(pattern, self.s)
        if m is not None:
            self.s = " ".join((self.s[: m.start()] + " | " + self.s[m.end() :]).split())
        return m

    def has(self, pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", self.s) is not None


def _sec(m: re.Match[str], first: int, every: bool = False) -> Plan:
    nth, kind, no = m[first], _SECS[m[first + 1]], m[first + 2]
    out: Plan = {"section": kind, "called": m[first + 1]}
    if len(kind) == 1:
        out["called"] = f"section {kind}"
    if nth or no:
        out["nth"] = NTH[nth] if nth else number(no)
    if every:
        out["every"] = True
    return out


def _amount(n: str, unit: str) -> float:
    many = 0.5 if n in ("half a", "half") else 1 if n in ("a", "another") else number(n)
    return (
        many / 4
        if unit.startswith("beat")
        else many / 2
        if unit.startswith("half")
        else float(many)
    )


_BARS_SAID = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
}
_ALL_BUT = re.compile(
    r"\b(?:everything|everybody|everyone|all(?: of (?:it|them))?|the (?:rest|others)|the whole (?:song|thing))(?: else)?\b"
    r"(.*?) (?:but(?: not)?|except(?: for)?|apart from|besides|other than|and not) (.+)$"
)


def _in_bars(s: str) -> str:
    """ "The first bar" is bar 1, "copy it to the second" goes to bar 2."""
    nth = "|".join(_BARS_SAID)
    s = re.sub(rf"\b(?:the )?(?:very )?({nth}) bar\b", lambda m: f"bar {_BARS_SAID[m[1]]}", s)
    s = re.sub(r"\b(?:the )?(?:very )?last bar\b", "the last 1 bars", s)
    s = re.sub(
        rf"(\bbar .*\b(?:to|into|onto|over)) the ({nth})(?: one)?$",
        lambda m: f"{m[1]} bar {_BARS_SAID[m[2]]}",
        s,
    )
    return re.sub(
        rf"^((?:copy|duplicate|clone|repeat|paste) bar {NUM} (?:to|into|onto|over)) ({NUM})$",
        r"\1 bar \2",
        s,
    )


def spared(s: str) -> tuple[Plan, str]:
    """ "Mute everything but the bass": what is left alone, and the words without it."""
    from fruitylang.studio import phrasing

    m = _ALL_BUT.search(s)
    if not m:
        return {}, s
    one = rf"(?:(?:the|my|our|and|or|plus|for) )*(?:{phrasing.names()}|tracks? {NUM})(?: (?:track|clips?))?"
    kept = re.match(rf"{one}(?: {one})*(?= |$)", m[2])
    if not kept:
        return {}, s
    which = {k: v for k, v in _which(_Say(kept[0])).items() if k in ("parts", "tracks")}
    if not which:
        return {}, s
    return which, " ".join(f"{s[: m.start()]}everything{m[1]} {m[2][kept.end() :]}".split())


def _shift(w: _Say) -> float | None:
    many = rf"(half a|half|a|another|{NUM})(?: more)? {_UNIT}"
    m = w.take(rf"\b(?:by )?{many} ({_LATER}|{_SOONER})\b")
    if m:
        return _amount(m[1], m[2]) * (-1 if re.fullmatch(_SOONER, m[3]) else 1)
    m = w.take(rf"\b({_LATER}|{_SOONER})(?: by)? {many}")
    if m:
        return _amount(m[2], m[3]) * (-1 if re.fullmatch(_SOONER, m[1]) else 1)
    if w.has(r"delay|nudge|shift|push|slide|move"):
        m = w.take(rf"\bby {many}")
        if m:
            return _amount(m[1], m[2])
    return None


def _to(w: _Say) -> Plan | None:
    """A place: a bar, the start, the end, or beside or at a section."""
    m = w.take(rf"\b(?:right |just |straight )?(before|after|following) (?:the |my |every )?{SEC}")
    if m:
        return {"side": "before" if m[1] == "before" else "after", **_sec(m, 2)}
    m = w.take(rf"\b(?:right |just )?(after|before) bar ({NUM})\b")
    if m:
        return {"bar": number(m[2]) - (0 if m[1] == "after" else 1)}
    m = w.take(
        rf"\b(?:to|at|on|onto|into|from|for)? ?(?:the )?(?:very )?(start|beginning|front|top|end|back)(?: of (?:the |my )?{SEC})\b"
    )
    if m:
        return {"side": "after" if m[1] in ("end", "back") else "at", **_sec(m, 2)}
    m = w.take(
        r"\b(?:to|at|on|from|for|into) (?:the )?(?:very |back )?(start|beginning|front|top|end|back)(?: of (?:it|the song|it all))?\b"
    )
    if m:
        return {"end": True} if m[1] in ("end", "back") else {"bar": 0}
    m = w.take(rf"\b(?:to|at|on|onto|from|in) (?:the )?bar (?:number )?({NUM})\b")
    if m:
        return {"bar": number(m[1]) - 1}
    m = w.take(rf"\b(?:to|into|onto|at|under|over|on|in) (?:the |my ){SEC}")
    return {"side": "at", **_sec(m, 1)} if m else None


def _window(w: _Say, lasts: bool = False) -> Plan | None:
    """A stretch of the song: bars, or sections. `lasts`: it can also be said how long it is, "for
    four bars", from there on or from where the song is now."""
    m = (
        w.take(rf"\b(?:just |only )?for (?:the next |another |about )?({NUM}|a) (bars?|beats?)\b")
        if lasts
        else None
    )
    out = _stretch(w)
    if m is None:
        return out
    size = _amount(m[1], m[2])
    if out is None:
        return {"now": True, "for": size}
    if "from" in out:
        return {**out, "to": out["from"] + size}
    return {**out, "for": size} if "section" in out else out


def _stretch(w: _Say) -> Plan | None:
    m = w.take(
        rf"\b(?:(?:in|on|at|from|between|for|over) )?bars? ({NUM}) (?:to|through|thru|until|till|and|up to) (?:bar )?({NUM})\b"
    )
    if m:
        a, b = number(m[1]), number(m[2])
        return {"from": min(a, b) - 1, "to": max(a, b)}
    m = w.take(rf"\bfrom bar ({NUM})(?: on(?:wards?)?| forwards?)?\b|\b(?:after) bar ({NUM})\b")
    if m:
        return {"from": number(m[1]) - 1 if m[1] else number(m[2])}
    m = w.take(rf"\b(?:until|till|before|up to) bar ({NUM})\b")
    if m:
        return {"from": 0, "to": max(1, number(m[1]) - 1)}
    m = w.take(rf"\b(?:in |on |at |for |during |of )?bar ({NUM})\b")
    if m:
        return {"from": number(m[1]) - 1, "to": number(m[1])}
    m = w.take(rf"\b(?:in |on |for |during |from |of )?the (first|last) ({NUM}) bars\b")
    if m:
        return {m[1]: number(m[2])}
    m = w.take(
        rf"\b(?:in|during|for|through|throughout|on|at|from|over|within|of|inside|under) (the |my |every |all the |all |each |both )?{SEC}"
    )
    if m:
        return _sec(m, 2, (m[1] or "").strip() in ("every", "all the", "all", "each", "both"))
    return None


def _which(w: _Say) -> Plan:
    """Whose clips: parts, tracks, or the ones picked."""
    from fruitylang.studio import create

    out: Plan = {}
    m = w.take(
        rf"\btracks? ({NUM})((?:(?: \| | and | to | )(?:track )?{NUM})*)(?! (?:bars?|beats?|times))\b"
    )
    if m:
        more = [number(x) for x in re.findall(NUM, m[2])]
        ends = " to " in m[2] and len(more) == 1
        out["tracks"] = (
            list(range(number(m[1]) - 1, more[0]))
            if ends
            else [n - 1 for n in (number(m[1]), *more)]
        )
    words = [
        (x, k)
        for k, p in create.PARTS.items()
        for x in p.words
        if x not in ("solo", "changes", "voice")
    ]
    words += [(x, "drums") for x in create.DRUM_WORDS] + [("voice", "vocal"), ("singing", "vocal")]
    found: list[tuple[int, str]] = []
    for x, kind in sorted(words, key=lambda p: -len(p[0])):
        at = re.search(rf"\b{re.escape(x)}\b", w.s)
        while at is not None:
            found.append((at.start(), kind))
            w.s = w.s[: at.start()] + "|" * (at.end() - at.start()) + w.s[at.end() :]
            at = re.search(rf"\b{re.escape(x)}\b", w.s)
    if found:
        out["parts"] = list(dict.fromkeys(k for _, k in sorted(found)))
    if w.take(
        r"\b(?:this|that|these|those|the (?:selected|picked|highlighted|same|last)) (?:clips?|ones?|blocks?|things?)\b"
    ) or (not out and w.take(r"\b(?:it|that|them|this|these|those)\b")):
        out["this"] = True
    return out


_FILLER = set(
    [
        "the",
        "my",
        "our",
        "a",
        "an",
        "all",
        "of",
        "it",
        "everything",
        "every",
        "whole",
        "thing",
        "things",
        "song",
        "clip",
        "clips",
        "please",
        "now",
        "to",
        "on",
        "in",
        "at",
        "by",
        "and",
        "also",
        "just",
        "bit",
        "little",
        "ones",
        "up",
        "down",
        "out",
        "off",
        "back",
        "over",
        "again",
        "time",
        "times",
        "be",
        "is",
        "so",
        "with",
        "for",
        "from",
        "them",
        "they",
        "track",
        "tracks",
        "section",
        "sections",
        "part",
        "parts",
        "bars",
        "bar",
        "beat",
        "beats",
        "can",
        "you",
        "could",
        "want",
        "i",
        "we",
        "us",
        "me",
        "make",
        "made",
        "let",
        "lets",
        "should",
        "would",
        "like",
        "have",
        "get",
        "got",
        "ok",
        "okay",
        "hey",
        "then",
        "there",
        "here",
        "that",
        "this",
        "which",
        "will",
        "new",
        "more",
        "some",
        "every",
        "other",
        "right",
        "left",
        "playlist",
        "play",
        "long",
        "length",
        "grid",
        "order",
        "after",
        "before",
        "until",
        "till",
        "end",
        "start",
        "as",
        "put",
        "sound",
        "sounds",
        "bring",
        "go",
        "going",
        "one",
    ]
)


def _left(w: _Say) -> str:
    """A name that isn't one of ours: maybe a track's or a pattern's."""
    text = re.sub(DOES.pattern, " ", w.s.replace("|", " "))
    return " ".join(x for x in text.split() if x not in _FILLER and not re.fullmatch(NUM, x))


# ── the plan ─────────────────────────────────────────────────────────────

_CARRY = r"\b(send|put|copy|move|add|throw|drop|place|stick|get|bring|push|paste|lay|export|use)\b"
_LOOP = r"(?:(?:the|this|my|that|just|only|whole|entire|current) )+(?:loop|pattern|beat|groove)\b"
_ALL = r"(?:it|this|that|these|everything|all(?: of (?:it|this|them))?|(?:the |my )?(?:whole thing|lot|sections))\b"


def _send(s: str, prep: str, w: _Say) -> Plan | None:
    """Something of Create's goes over: all of it, this loop, one section, or a part."""
    from fruitylang.studio import create

    onto = prep in ("to", "onto", "into")
    verb = re.search(_CARRY, s)
    if verb is None or not (
        onto
        or (
            prep in ("on", "in", "at")
            and verb[1] in ("put", "add", "throw", "drop", "place", "stick", "lay", "paste")
        )
    ):
        return None
    if verb[1] == "drop" and re.search(
        rf"\bfor (?:the next |another )?(?:{NUM}|a) (?:bars?|beats?)\b", s
    ):
        return None  # "drop the drums for four bars": out, not over
    after = s[verb.end() :].strip()
    if re.match(_LOOP, after):
        out: Plan = {"act": "send", "only": True}
    elif re.match(_ALL, after):
        out = {"act": "send"}
    elif not onto and verb[1] in ("put", "place", "stick") and (_to(_Say(s)) or "track" in s):
        return None  # "put the drums at bar 9 on the main playlist": the ones that are there
    elif re.match(rf"(?:the|my|this|that) {SEC}", after):
        m = re.match(rf"(?:the|my|this|that) {SEC}", after)
        assert m is not None
        out = {"act": "send", "only": True, "which": _sec(m, 1)}
        w.take(rf"\b(?:the|my|this|that) {SEC}")
    elif re.match(r"(?:the|my|these|this|that|those) ", after):
        got = _which(_Say(re.sub(r"\b(?:to|at|before|after|in) .*", "", after)))
        if not got.get("parts"):
            return None
        out = {"act": "send", "only": True, "parts": got["parts"]}
    else:
        return None
    if set(out.get("parts") or []) - set(create.PARTS) - {"drums"}:
        return None
    to = _to(w) or _window(w)
    if to:
        out["to"] = {"bar": to["from"]} if "from" in to else to
    return out


def _grid(w: _Say) -> float:
    for pattern, size in (
        (rf"\b(?:every )?({NUM}) bars?\b", 0.0),
        (r"\b(?:quarter|beats?|quarters|1 4|quarter notes?)\b", 0.25),
        (r"\b(?:half|half bars?|half notes?|halves)\b", 0.5),
        (r"\b(?:sixteenths?|eighths?|1 16|1 8|thirty seconds?|notes?|hits|timing)\b", 0.0625),
        (r"\b(?:bars?|whole bars?)\b", 1.0),
    ):
        m = w.take(pattern)
        if m:
            return size or float(max(1, number(m[1])))
    return 0.0


def plan(t: str) -> Plan | None:
    """What to do to the main playlist; None: nothing of its own, ask the Create commands."""
    m = re.search(MENTION, t)
    prep = (m[1] or "") if m else ""
    s = re.sub(
        r"^(?:(?:ok|okay|now|please|can you|could you|and|then|also|just|hey|so) )+", "", without(t)
    )
    s = re.sub(r"(?: please| now| thanks)+$", "", s)
    if not s or re.fullmatch(
        r"(?:no|i mean|i meant|not (?:here|this one)|sorry|actually|instead|no i mean)(?: (?:no|not|there|here|in|on|the|other|one|this|that|instead|i mean|i meant|sorry|please))*",
        s,
    ):
        return {"act": "instead"}
    kept, s = spared(_in_bars(s))
    out = _plan(s, prep)
    if not kept or out is None:
        return out
    if out["act"] in ("solo", "play"):  # "solo everything but the drums": those are quiet
        return {"act": "mute", **kept, **({"window": out["window"]} if out.get("window") else {})}
    return {**{k: v for k, v in out.items() if k != "all"}, "but": kept}


_PLAYED = (
    r"play\b.* (?:as|like|on (?:a|an|the)|with (?:a|an|the)|in half|in double|softer|harder|louder|quieter|faster|slower|"
    r"higher|lower|backwards|reversed|staccato|legato|shorter|longer|by hand)\b"
)


def _plan(s: str, prep: str) -> Plan | None:
    w = _Say(s)
    sent = _send(s, prep, w)
    if sent:
        return sent
    if re.search(r"\b(?:semi ?tones?|octaves?|half steps?|whole steps?)\b", s) or re.search(
        r"\bevery (?:other|second|third|fourth|eighth|2nd|3rd|4th) (?!bars?\b)", s
    ):
        return None  # its notes, not its clips: Create knows how
    if re.match(r"(?:stop|pause)(?! loop)\b", s):
        return {"act": "stop"}
    m = re.match(
        r"(?:play|start playing|hear|listen to|(?:let me|lets) (?:hear|listen to))\b(?! .*\btimes\b| .*\btwice\b)",
        s,
    )
    if (m or s == "start") and not re.search(rf"\b(?:let me|i want to) play\b|\b{_PLAYED}", s):
        return {"act": "play", "to": _to(w) or _window(w) or _named_sec(w)}
    if re.match(
        r"(?:show|open(?! hats?\b| hi\b)|whats|what is|go(?: to| back)?|take me|see|look at|switch|view|jump to|back)\b(?! .*\boff\b)",
        s,
    ):
        return {"act": "show", "to": _to(w) or _window(w) or _named_sec(w)}
    if w.has(r"gaps?|silences?|empty (?:space|bars|parts)") and w.has(
        r"close|remove|delete|no|fill|take out|lose|cut"
    ):
        w.take(r"\b(?:gaps?|silences?|empty (?:space|bars|parts))\b")
        return _with(w, {"act": "gaps"})
    if w.has(
        r"quanti[sz]ed?|snap|align|line (?:it |them |everything |the \w+ )?up|(?:on|onto|to) the grid|straighten|tidy|tighten|clean up"
    ):
        w.take(
            r"\b(?:quanti[sz]ed?|snap|align|line|(?:on|onto|to) the grid|straighten|tidy|tighten|clean)\b"
        )
        window = _window(w) if re.search(r"\b(?:in|during|from|between) ", w.s) else None
        size = _grid(w)
        if size and size < 0.25:
            return _with(w, {"act": "change", "how": "tight"}, window)
        return _with(w, {"act": "quantize", "grid": size}, window)
    if w.has(r"swap|trade|switch"):
        two = re.sub(r"\bthe (start|beginning)\b", "the intro", s)
        some = [_sec(x, 1) for x in re.finditer(rf"\b{SEC}", two)]
        if some:
            return {"act": "swap", "sections": some[:2]}
    if w.has(r"stop looping|no loop|loop off|dont loop|turn off the loop|unloop"):
        return {"act": "loop", "off": True}
    if re.match(r"loop\b", s) and not w.has(r"until|till|times|to the end"):
        window = _window(w) or _named_sec(w)
        if window and not _which(w).get("parts"):
            return {"act": "loop", "window": window}
        w = _Say(s)
    if re.fullmatch(r"(?:clear|empty|wipe|erase|reset)(?: out)?(?: (?:it|everything|all|all of it|the whole thing))?(?: out| off| clean)?|"
                    r"(?:delete|remove|get rid of) (?:everything|all of it|it all|the whole thing|all the clips|all clips)", s):  # fmt: skip
        return {"act": "remove", "all": True}
    return _edit(w)


def _named_sec(w: _Say) -> Plan | None:
    m = w.take(
        rf"\b(?:the |my |that |this ){SEC}|\b{SEC}(?<=section)|\b(?:{'|'.join(NTH)}) (?:{_SEC})\b"
    )
    if m is None:
        return None
    m = re.search(SEC, m[0])
    return _sec(m, 1) if m else None


def section_in(t: str) -> Plan:
    """The section that is named, as a window; empty: none."""
    sec = _named_sec(_Say(t))
    return {"window": sec} if sec else {}


def _with(w: _Say, out: Plan, window: Plan | None = None) -> Plan:
    """The act, and what it is done to."""
    window = window or _window(w, out["act"] in ("mute", "unmute", "solo", "remove"))
    if window:
        out["window"] = window
    which = _which(w)
    if "window" not in out:
        sec = _named_sec(w)
        if sec:
            out["window"], out["whole"] = sec, not which
            which.pop("this", None)
    out.update(which)
    name = _left(w)
    if name and not which.get("parts") and not which.get("tracks"):
        out["name"] = name
    return out


def _edit(w: _Say) -> Plan | None:
    times = _times(w)
    if w.has(r"split|chop|slice|cut") and not w.has(r"cut (?:out|the end)|out"):
        to = _to(w)
        if to:
            return _with(w, {"act": "split", "to": to})
    reach = w.take(rf"\b(?:until|till|up to|to) (?:the (?:very )?end|bar ({NUM}))\b") if w.has(
        r"extend|stretch|lengthen|shorten|trim|loop|repeat|keep|longer|shorter") else None  # fmt: skip
    if reach:
        return _with(w, {"act": "length", "until": number(reach[1]) - 1 if reach[1] else -1})
    if times or w.has(r"repeat|duplicate|copy|clone|double (?!time)|again"):
        out: Plan = {"act": "repeat", "times": times or 2}
        window = None
        if w.has(r"copy|duplicate|clone|repeat"):
            m = w.take(
                rf"\b(?:from )?bars? ({NUM}) (?:to|through|thru) (?:bar )?({NUM})(?= (?:to|onto|into|over to|at)\b)"
            )
            if m:  # "copy the drums from bar 1 to 4 to bar 17"
                window = {"from": number(m[1]) - 1, "to": number(m[2])}
            to = _to(w)
            if to:
                out = {"act": "copy", "to": to}
        w.take(r"\b(?:repeat|duplicate|copy|clone|double|again|play)\b")
        return _with(w, out, window)
    long = _length(w)
    if long:
        return _with(w, {"act": "length", **long})
    if w.has(
        r"unmute|un mute|unsolo|un solo|bring (?:\w+ ){1,3}back|(?:turn|put) (?:\w+ ){1,3}back on"
    ):
        w.take(r"\b(?:unmute|un mute|unsolo|un solo)\b")
        return _with(w, {"act": "unmute"})
    moving = w.has(
        r"move|shift|slide|nudge|push|pull|drag|put|place|bring|reposition|delay|start|begin|bump|take|set"
    )
    if moving:
        moved = _move(w)
        if moved:
            return moved
    a_solo = re.search(r"\b(?:a|an|another|some|new) (?:\w+ ){0,3}solo\b", w.s)  # to be written
    if not a_solo and w.has(r"solo|only|on (?:its|their) own|by (?:itself|themselves)"):
        w.take(r"\b(?:solo|only|on (?:its|their) own|by (?:itself|themselves))\b")
        return _with(w, {"act": "solo"})
    if w.has(r"mute|silence|shut up"):
        w.take(r"\b(?:mute|silence|shut up)\b")
        return _with(w, {"act": "mute"})
    if w.has(r"remove|delete|drop (?:the|all|that|this|it|every)|kill|lose|get rid of|take (?:\w+ ){0,3}(?:out|off|away)|erase|cut|no more") and not w.has(
            r"reverb|echo|delay|distortion|effects?|chorus|filter"):  # fmt: skip
        w.take(r"\b(?:remove|delete|drop(?= )|kill|lose|get rid of|erase|cut|no more)\b")
        return _with(w, {"act": "remove"})
    if w.has(r"move|shift|reposition|nudge|slide"):
        return _with(w, {"act": "move"})
    return None


def _move(w: _Say) -> Plan | None:
    out: Plan = {"act": "move"}
    m = w.take(rf"\bfrom bar ({NUM})(?= (?:to|onto|over to|back to))")
    if m:
        out["window"] = {"from": number(m[1]) - 1, "to": number(m[1]), "touch": True}
    m = w.take(rf"\b(?:to|on|onto|in|into) (?:the )?track ({NUM})\b")
    if m:
        out["track"] = number(m[1]) - 1
    m = (
        None
        if m
        else w.take(
            rf"\b(up|down)(?: (?:by )?(a|{NUM}))? tracks?\b|\b(a|{NUM}) tracks? (up|down|lower|higher)\b"
        )
    )
    if m:
        far = m[2] or m[3] or "one"
        out["tracks_by"] = (1 if far == "a" else number(far)) * (
            1 if (m[1] or m[4]) in ("down", "lower") else -1
        )
    by = _shift(w)
    if by:
        out["by"] = by
    else:
        to = _to(w)
        if to:
            out["to"] = to
    if not set(out) & {"track", "tracks_by", "by", "to"}:
        return None
    w.take(
        r"\b(?:move|shift|slide|nudge|push|pull|drag|put|place|bring|reposition|delay|start|begin|bump|take|set)\b"
    )
    return _with(w, out)


def _times(w: _Say) -> int:
    m = w.take(rf"\b({NUM}) times\b|\b(twice)\b")
    return 0 if m is None else 2 if m[2] else max(1, min(32, number(m[1])))


def _length(w: _Say) -> Plan | None:
    if not w.has(r"make|extend|stretch|lengthen|shorten|trim|long|longer|shorter|set|halve|half"):
        return None
    m = w.take(rf"\bby ({NUM}|a) bars?\b|\b({NUM}|a) bars? (?:longer|shorter)\b")
    if m:
        n = m[1] or m[2]
        n = 1 if n == "a" else number(n)
        return {"longer": -n if w.has(r"shorten|trim") or "shorter" in m[0] else n}
    m = w.take(rf"\b(?:to )?({NUM}) bars?(?: long)?\b(?! (?:{_LATER}|{_SOONER}))")
    if m:
        return {"bars": number(m[1])}
    if w.take(r"\b(?:twice as long|double the length|longer)\b"):
        return {"by": 2.0}
    if w.take(r"\b(?:half as long|half the length|halve|shorter|shorten)\b"):
        return {"by": 0.5}
    return None


def added(t: str) -> tuple[Plan, str]:
    """For something new on the main playlist ("hats in the drop"): where, and the words without it."""
    from fruitylang.studio import create

    w = _Say(_in_bars(without(t)))
    if create.find_part(w.s) in ("impact", "downer", "braam") and w.take(
        r"\b(?:on|at) (?:the )?(?:very )?(?:first beat|one)(?: of (?:the song|it))?$"
    ):
        return {"window": {"from": 0, "to": 4}}, " ".join(w.s.replace("|", " ").split())
    there = re.search(r"\b(?:at|on) bar", w.s)  # from there on, not that bar alone
    window = _window(w, True)
    if (
        window
        and there
        and not re.search(r"\bfor (?:the next |another )?\w+ (?:bars?|beats?)\b", t)
    ):
        window.pop("to", None)
    if window is None:
        to = _to(w)
        window = None if to is None else {"from": to["bar"]} if "bar" in to else to
    return ({"window": window} if window else {}), " ".join(w.s.replace("|", " ").split())


# ── the Create playlist by voice: its sections, in what order and how often ──


def sections(t: str) -> Plan | None:
    """ "Move the drop before the verse", "play the drop four times", "swap the intro and the verse",
    "remove the intro section": Create's own playlist, when a section is named."""
    s = without(t)
    w = _Say(s)
    if w.has(r"swap|switch|trade"):
        some = [_sec(x, 1) for x in re.finditer(rf"\b{SEC}", s)]
        return {"do": "swap", "sections": some[:2]} if some else None
    if re.match(r"(?:play|repeat|make|loop|do)\b", s):
        n = _times(w)
        sec = _named_sec(w) if n else None
        return {"do": "times", "times": n, "section": sec} if sec else None
    if re.match(r"(?:remove|delete|get rid of|lose|take out|cut)\b", s):
        m = re.search(rf"\b(?:the |my |that |this ){SEC}$", s)
        return {"do": "remove", "section": _sec(m, 1)} if m else None
    if not re.match(r"(?:move|put|place|shift|slide|drag|bring|reposition)\b", s):
        return None
    way = w.take(
        r"\b(earlier|later|to the left|to the right|left|right|forwards?|back|up|down)(?: (?:one|a) (?:place|spot|step|section))?$"
    )
    to = None if way else _to(w)
    sec = _named_sec(w)
    if sec is None or not (way or (to and "bar" not in to) or (to and to["bar"] == 0)):
        return None
    if way:
        return {
            "do": "move",
            "section": sec,
            "by": -1 if way[1] in ("earlier", "to the left", "left", "back", "up") else 1,
        }
    return {"do": "move", "section": sec, "to": to}
