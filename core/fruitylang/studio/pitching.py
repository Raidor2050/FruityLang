# ruff: noqa: E501 -- lists of what people say
"""Your own voice, by what you say about it: "tune my voice", "make me sound like a robot", "sing it
an octave down", "let me hear myself on track 3".

`order` reads plain text (`create._plain`) and says what is wanted of the Pitch effect, or of the
microphone, as fields of a `create.Command`, or None. `change` does it: Pitch goes in front of what
is on a recording's mixer track, in the song's key, or is turned when it is there already. What a
written vocal part was asked with the same words ("the vocals an octave down") still is: that order
travels along as `instead`, for a song nobody has sung in yet."""

from __future__ import annotations

import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import dress, genres, keys, model, racks, record, singing, suite
from fruitylang.studio import patterns as re

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

Wish = dict[str, Any]
NAME = "Pitch"

# ── what Pitch can be asked for ──────────────────────────────────────────


@dataclass(frozen=True)
class Ask:
    """`preset` goes on when Pitch isn't there yet, `turn` when it is, or when the preset isn't.
    `always`: turned either way. Values as the knobs show them: semitones, names of a list."""

    said: str
    preset: str = ""
    turn: dict[str, float | str] = field(default_factory=dict[str, "float | str"])
    always: dict[str, float | str] = field(default_factory=dict[str, "float | str"])


ASKS: dict[str, Ask] = {
    "tune": Ask("sung on {notes}", "Gentle Correction", {"tune": 0.8, "speed": 0.45}),
    "gentle": Ask("gently nudged to {notes}", "Gentle Correction", {"tune": 0.6, "speed": 0.3, "human": 0.4}),
    "hard": Ask("snapped to {notes}", "Hard Snap", {"tune": 1, "speed": 1, "human": 0}),
    "pop": Ask("held on {notes}, as on a pop record", "Pop Vocal", {"tune": 0.9, "speed": 0.65}),
    "tight": Ask("held tightly on {notes}", "Tight Lead", {"tune": 1, "speed": 0.75}),
    "rap": Ask("half spoken, half sung on {notes}", "Rap Melody", {"tune": 1, "speed": 0.85}),
    "deep": Ask("deeper", "Deep Voice", {"formant": -4}),
    "high": Ask("higher", "High Voice", {"formant": 4}),
    "robot": Ask("a robot", "Robot Choirboy", {"robot": "The key"}),
    "alien": Ask("not from here", "Alien Radio", {"robot": "The key", "formant": 5, "grit": 0.35}),
    "whisper": Ask("whispered", "Whisper Shadow", {"whisper": 1}, {"whisper": 1}),
    "shadow": Ask("with a whisper behind it", "Whisper Shadow", {"whisper": 0.5}),
    "below": Ask("with an octave underneath", "Octave Below", {"harm": "Octave down"}),
    "thirds": Ask("with a third above it", "Thirds Above", {"harm": "Third up"}),
    "choir": Ask("a choir of you", "Choir Stack", {"harm": "Third up", "harm2": "Fifth up", "twin": 0.6}),
    "double": Ask("doubled", "", {"twin": 0.6}),
    "tape": Ask("ready for a tape stop", "Tape Stop Ready"),
    "octaver": Ask("with an octave underneath", "Guitar Octaver", {"harm": "Octave down", "source": "Instrument"}),
    "two": Ask("two semitones lower", "Whole Mix Down Two", {"shift": -2, "source": "Anything"}),
    "pitch": Ask("with Pitch on it", "Gentle Correction"),
}  # fmt: skip
TUNES = ("tune", "gentle", "hard", "pop", "tight", "rap")
NAMED = {a.preset.lower(): k for k, a in ASKS.items() if a.preset and k not in ("pitch", "gentle", "whisper")}  # fmt: skip
NAMED["gentle correction"] = "gentle"
_ODD = (
    "robot",
    "alien",
    "shadow",
    "tape",
    "octaver",
    "two",
    "gentle",
)  # nobody calls anything else so
HARMONIES = {
    "third": ("Third up", "Third down"), "fourth": ("Fourth up", "Fourth down"), "fifth": ("Fifth up", "Fifth down"),
    "sixth": ("Sixth up", "Sixth up"), "octave": ("Octave up", "Octave down"),
}  # fmt: skip

# ── how it is said ───────────────────────────────────────────────────────

_LEAD = re.compile(
    r"^(?:(?:ok|okay|alright|please|can you|could you|can we|and|then|also|just|hey|so|um|uh|now|maybe|lets|let us|"
    r"i want to|i wanna|i want you to|i want|i need|we should|id like to|id like|try to|try and) )+"
)
_TAIL = re.compile(
    r"(?: (?:please|now|for me|here|on the (?:main )?(?:playlist|song|loop)|in the (?:song|loop|mix)|if you can|thanks))+$"
)
_MUCH = r"(?:(?:a (?:tiny |little )?(?:bit|little|lot|touch|tad)|much|way|lots|even|slightly|some|more|really|very|kind of|so|too|just|less) )*"
_NOUN = r"(?:voices?|vocals?|vox|singing|rapping|rap|recordings?|takes?)"
_MINE = rf"(?:(?:all (?:of )?)?(?:my|our) (?:own |lead |main |recorded |sung )?{_NOUN})"
_THE = rf"(?:(?:all )?(?:the |this |that |these |those )?(?:lead |main |recorded |sung )?{_NOUN})"
_V = rf"(?:{_MINE}|{_THE})"
_ME = rf"(?:me|{_MINE}|{_THE})"
_MAKE = r"(?:make|turn|get|change|transform|have|give)"
_SOUND = (
    r"(?:(?:sound|sing|into|to|be|come out|feel) )*(?:like |as )?(?:(?:a|an|the|im a|im an|im) )?"
)
# other makers' words for it are understood, and never said
_TUNER = r"(?:auto ?tun(?:e|ed|er|ing)|pitch correct(?:ion|ed|or|ing)?|vocal tuning|hard ?tun(?:e|ed|ing)|melodyned?)"
_CODER = r"(?:vocoders?|vocoded|vocode)"
# talk about it, and not an order
_TALK = r"how|what|whats|who|why|when|which|where|is|are|does|do i|should|history|invented?|first|famous|vs|versus|or|than|difference|hate|dont|isnt|not|never|without|talk ?box|like (?:the|in)"
_UP = r"(?:up|higher|above|over|raised)"
_DOWN = r"(?:down|lower|below|under|underneath|beneath|deeper)"
_STEPS = r"(?:half steps?|semi ?tones?|whole steps?|whole tones?|tones?)"
_KINDS = [  # make me sound like ...
    (r"robot(?:ic|s)?|android|cyborg|machine|computer", "robot"), (r"alien|martian|from (?:outer )?space", "alien"),
    (r"whisper(?:ed|ing|y|s)?", "whisper"), (r"(?:whole |full |gospel )?choir|group of (?:singers|people)|crowd", "choir"),
    (r"(?:giant|monster|demon|ogre|man|old man|big man|villain|deep voiced man)", "deep"),
    (r"(?:chipmunk|girl|woman|lady|child|kid|little girl|little kid|baby|mouse|elf)", "high"),
]  # fmt: skip

_deep = threading.local()


@contextmanager
def aside() -> Generator[None]:
    """What the words would mean without any of this."""
    was, _deep.on = getattr(_deep, "on", False), True
    try:
        yield
    finally:
        _deep.on = was


def _has(t: str, pattern: str) -> bool:
    return re.search(rf"\b(?:{pattern})\b", t) is not None


def _all(t: str, *ways: str) -> bool:
    return any(re.fullmatch(w, t) for w in ways)


def _amount(t: str) -> float:
    return 2.0 if _has(t, r"a lot|much|way|lots|really|very") else 0.5 if _has(
        t, r"a (?:tiny |little )?(?:bit|touch|tad)|a little|slightly") else 1.0  # fmt: skip


def order(t: str) -> Wish | None:
    """What these words want done to your recorded voice, or to hearing yourself."""
    if getattr(_deep, "on", False) or not t:
        return None
    s = _TAIL.sub("", _LEAD.sub("", t))
    mic = hears(s)
    if mic is not None:
        return mic
    plan = _pitch(s)
    if plan is None:
        return None
    part = str(plan.pop("part", "vocal"))
    if part != "vocal" and plan.get("ask") in TUNES:  # a written tune is put in key note by note
        return {"do": "tune", "part": part}
    if _has(s, r"all (?:of )?(?:my|our|the)"):
        plan["all"] = True
    return {"do": "pitch", "part": part, "plan": plan}


def _pitch(s: str) -> Wish | None:
    if re.match(r"(?:record|sing|rap|hum|play) (?!it\b|an?\b|th)", s) or s.startswith("let me "):
        return None  # the take comes first
    return _named(s) or _off(s) or _tuned(s) or _moved(s) or _sung_with(s) or _like(s)


def _named(s: str) -> Wish | None:
    """A preset of Pitch by its name, and Pitch itself."""
    m = re.fullmatch(
        rf"(?:(?:use|try|put|load|add|give me|set|pick|choose) )?(?:the )?(pitch )?({'|'.join(map(re.escape, _names()))})"
        rf"(?: (preset|effect))?(?: (?:on|onto|to|for|over) (.+))?",
        s,
    )
    if m:
        on, ask = _on(m[4] or ""), NAMED.get(m[2], "")
        # "octave below" and "rap melody" are everyday words too: those need "my voice", or "Pitch"
        mine = bool(m[4] and re.fullmatch(_V, m[4]))
        if on is not None and (m[1] or m[3] or mine or ask in _ODD):
            return {"ask": ask or "pitch", **({"named": True} if ask else {"preset": m[2]}), **on}
    m = re.fullmatch(
        r"(?:use|try|put|load|add|insert|open) (?:the |a |some )?pitch(?: (?:plugin|effect|corrector))?(?: (?:on|onto|to|for|over) (.+))?",
        s,
    )
    if m and (m[1] or _has(s, "plugin|effect|corrector")):
        on = _on(m[1] or "")
        return None if on is None else {"ask": "pitch", **on}
    return None


def _names() -> list[str]:
    """Every preset Pitch has in this copy, and those Create knows by heart. Longest first."""
    p = suite.by_name(NAME)
    some = {" ".join(re.findall(r"[a-z0-9]+", str(x["name"]).lower())) for x in p["presets"]} if p else set[str]()  # fmt: skip
    return sorted(some | set(NAMED), key=len, reverse=True)


def _on(where: str) -> Wish | None:
    """What it goes on: your voice when nobody says, a part, a track, or the master."""
    from fruitylang.studio import create

    if not where or where in ("it", "this", "that", "me") or re.fullmatch(_V, where):
        return {}
    if re.fullmatch(r"(?:the )?(?:master|whole mix|whole song|everything|mix)", where):
        return {"track": 0}
    n = track_in(f"on {where}")
    if n is not None:
        return {"track": n}
    part = create.part_said(where)[0]
    return {"part": part} if part and part != "drums" and not create.PARTS[part].drum else None


def _off(s: str) -> Wish | None:
    gone = r"(?:remove|take (?:off|away|out)|take|turn off|switch off|kill|lose|get rid of|drop|delete|stop|no|no more|without|disable)"
    for what, knob in (
        (rf"{_TUNER}|{_CODER}|pitch(?: (?:plugin|effect))?|tuning|pitch effects?", ""), (r"harmony|harmonies|choir", "harm"),
        (r"robot(?: voice| effect)?", "robot"), (r"whisper(?:ing)?", "whisper"), (r"double|doubling", "twin"),
    ):  # fmt: skip
        if _all(s, rf"{gone} (?:the |my |any |all the |all )?(?:{what})(?: (?:off|away|out))?(?: (?:from|on|off|of|for|in|out of) (?:{_V}|it|me))?",
                rf"turn (?:the |my )?(?:{what}) off(?: (?:on|for) {_V})?"):  # fmt: skip
            # "no harmony" and "remove the harmony" may well be about the chords
            if knob and not re.search(rf"{_V}$|\b(?:robot|whisper)", s):
                return None
            return {"ask": "off", **({"knob": knob} if knob else {})}
    if _all(s, rf"(?:give me |i want |bring )?(?:back )?my (?:normal|own|real|natural) {_NOUN}(?: back)?|back to my (?:normal|own|real|natural) {_NOUN}|"
               rf"make {_ME} (?:sound )?(?:normal|like (?:myself|me))(?: again)?"):  # fmt: skip
        return {"ask": "off"}
    return None


def _tuned(s: str) -> Wish | None:
    from fruitylang.studio import create

    flat = rf"{_MUCH}(?:out of (?:tune|key)|off (?:key|pitch|tune)|not (?:in|on) (?:tune|key|pitch)|pitchy|flat|sharp)"
    talk = _has(s, _TALK)
    if _all(
        s,
        rf"(?:i )?(?:dont|do not) (?:want |use |like )?(?:the |any |this |that )?{_TUNER}(?: (?:on )?{_V})?",
    ):
        return {"ask": "off"}
    if _all(s, rf"(?:{_V}|it|i)(?: is| are|s)?(?: sounds?)? (?:way |far |a bit )?too {_TUNER}"):
        return {"ask": "less"}
    if _has(s, _CODER) and not talk:
        return {"ask": "robot"}
    if _has(s, _TUNER) and not talk:
        part = create.part_said(re.sub(rf"\b{_TUNER}\b", " ", s))[0]
        if part == "drums" or (part in create.PARTS and create.PARTS[part].drum):
            return None
        on = {"part": part} if part and part != "vocal" else {}
        n = track_in(s)
        if n is not None:
            on = {"track": n}
        if _has(s, r"less|too much|not so much|softer|weaker|reduce|lower|turn down"):
            return {"ask": "less", **on}
        if _has(s, r"more(?! natural)|stronger|increase|turn up"):
            return {"ask": "more", **on}
        return {"ask": _strength(s) or "tune", **on}
    if _all(s, rf"(?:correct|tune|fix) {_V} (?:a (?:bit|little|lot) )?(more|harder|stronger|less|softer)|(more|less) (?:tuning|correction)(?: on {_V})?"):  # fmt: skip
        return {"ask": "less" if _has(s, "less|softer") else "more"}
    if _all(s, rf"make {_ME} {_MUCH}(?:sound )?{_MUCH}(?:tuned|corrected)"):
        return {"ask": "less" if _has(s, "less") else "more" if _has(s, "more") else "tune"}
    if _all(s, rf"(?:make {_V} (?:sound )?less (?:robotic|processed|artificial)|{_V}(?: is| are|s)?(?: sounds?)? {_MUCH}(?:robotic|artificial|processed))"):  # fmt: skip
        return {"ask": "less"}
    how = r"(?:(?:gently|naturally|softly|lightly|a bit|a little|hard|harder|tightly|properly|perfectly|fully) ?)*"
    if _all(
        s,
        rf"(?:re ?)?(?:tune|correct|fix) {how}?{_V}(?: (?:to|with|into) (?:the |my )?(?:key|song|scale|notes?|music|chords|loop|beat))?(?: {how})?",
        rf"(?:correct|fix|clean up|sort out) (?:the |my |any |all the )?(?:wrong |bad |off |sour )?(?:pitch|pitching|intonation|tuning|notes)(?: {how})?(?: (?:of|in|on|for) {_V})(?: {how})?",
        rf"(?:correct|fix) my (?:pitch|pitching|intonation|tuning|wrong notes|sour notes|bad notes)(?: {how})?",
        rf"(?:{_MINE}|i|i am|im|i was|i sing|i sang|i sound|{_THE})(?: is| are|s| was| were| sounds?| sang| am)?(?: singing)? {flat}",
        rf"(?:put|get|bring|make|pull|force|keep|snap|lock|hold) {_ME} (?:be |sing )?(?:back )?(?:in|into|in to|to|on|onto)(?: the)?(?: right)? (?:tune|key|scale|notes?|pitch)",
        r"(?:hard |heavily )?tuned (?:voice|vocals?)(?: (?:effect|sound))?",
        r"(?:the )?hard(?: |$)tune(?: effect| sound| it)?",
        rf"(?:snap|lock) {_V}(?: hard)?",
    ):
        return {"ask": _strength(s) or ("hard" if _has(s, "snap|lock|force") else "tune")}
    return None


def _strength(s: str) -> str:
    return next(
        (k for words, k in (
            (r"gentl[ey]|subtl[ey]|light(?:ly)?|natural(?:ly)?|soft(?:ly)?|a (?:little|bit|touch)|slight(?:ly)?|transparent|barely|invisible|smooth(?:ly)?", "gentle"),
            (r"hard(?:er|est)?|heavy|heavily|extreme|full|fully|max(?:imum)?|robotic|crazy|strong|snap|obvious|trap", "hard"),
            (r"tight(?:ly)?|perfect(?:ly)?", "tight"), (r"rap|melodic rap", "rap"), (r"pop", "pop"),
        ) if _has(re.sub(r"\bhard(?= ?tun)", "hard ", s), words)),
        "",
    )  # fmt: skip


def _moved(s: str) -> Wish | None:
    """An octave, so many semitones, or only "higher" and "deeper"."""
    go = r"(?:make|pitch|shift|move|put|bring|take|drop|raise|lower|transpose|tune|sing|turn|have|push)"
    down = _has(s, _DOWN + "|drop") and not _has(s, _UP)
    way = rf"(?:{_UP}|{_DOWN})"
    # a second voice, and not the first one somewhere else
    if _all(s, rf"(?:add|put|give me|layer|double) (?:an |another |a voice an |a )?octave (?:voice )?{way}(?: (?:to|on|of|under|for))?(?: {_V})?",
            rf"double {_V} (?:an |one )?octave {way}|double {_V} (?:at )?(?:an|the) (?:lower|higher) octave|add a (?:lower|higher) octave(?: (?:to|under|over|on) {_V})"):  # fmt: skip
        return {"ask": "below"} if down else {"ask": "set", "knobs": {"harm": "Octave up"}}
    if _all(s, rf"(?:{go} )?{_V} (?:{way} )?(?:by )?(?:an|one|a whole|a|two)? ?octaves?(?: {way})?", rf"(?:sing|rap) it (?:an|one|a whole|two) octaves? {way}",
            rf"{go} (?:an |one )?octaves? {way} (?:on|for) {_V}|(?:an |one )octave {way} (?:on|for) {_V}"):  # fmt: skip
        if not _has(s, f"{_UP}|{_DOWN}|drop|raise"):
            return None
        return {"ask": "shift", "by": (-12 if down else 12) * (2 if _has(s, "two") else 1)}
    m = re.fullmatch(
        rf"(?:{go} )?{_V} (?:{way} )?(?:by )?(\d+|[a-z]+) ({_STEPS})(?: {way})?|(?:sing|rap) it (\d+|[a-z]+) ({_STEPS}) {way}", s
    )  # fmt: skip
    if m:
        from fruitylang.studio import create

        word, step = m[1] or m[3], m[2] or m[4]
        n = int(word) if word.isdigit() else {"a": 1}.get(word, create.NUMBERS.get(word, 0))
        n *= 1 if re.match(r"half|semi", step) else 2
        known = _has(s, f"{_UP}|{_DOWN}|drop|raise")
        return {"ask": "shift", "by": -n if down else n} if known and 0 < n <= 24 else None
    low, high = r"(?:deep(?:er)?|low(?:er)?)", r"high(?:er)?"
    for words, ask in ((low, "deep"), (high, "high")):
        if _all(s, rf"(?:sing|rap) it {_MUCH}{words}", rf"(?:{_MAKE}|have) {_ME} (?:sound |sing )?{_MUCH}(?:with )?(?:a )?{words}(?: voice| sounding| in pitch)?",
                rf"(?:give me |add |i want )?(?:a )?{_MUCH}{words}(?: pitched)? voice|(?:{_V}|i)(?: should|s)?(?: be| sound| sounds)? {_MUCH}{words}"):  # fmt: skip
            # "the higher voice" and "a low take" name one: only what is to become so counts
            return {"ask": ask, "much": _amount(s)}
    m = re.fullmatch(rf"(?:pitch|shift|tune|bend) {_V} {_MUCH}(up|down)(?: (?:a (?:bit|little|lot|touch|tad)|slightly|more))?|(?:pitch|shift) (up|down) {_V}|(raise|lower|deepen) (?:the )?(?:pitch (?:of|on) )?{_V}", s)  # fmt: skip
    if m and not _all(s, rf"(?:raise|lower) {_V}"):  # that is how loud
        return {"ask": "deep" if {"down", "lower", "deepen"} & set(m.groups()) else "high", "much": _amount(s)}  # fmt: skip
    m = re.fullmatch(rf"(?:shift |move |turn )?(?:the )?formants?(?: shift)?(?: (?:of|on) {_V})? {_MUCH}(up|down|higher|lower)(?: (?:a (?:bit|little|lot|touch|tad)|slightly|more))?|formant shift {_V}(?: (up|down))?", s)  # fmt: skip
    if m:
        return {"ask": "throat", "by": (-3 if "down" in m.groups() or "lower" in m.groups() else 3) * _amount(s)}  # fmt: skip
    return None


def _sung_with(s: str) -> Wish | None:
    """Harmonies, a double, a whisper behind."""
    kind = next((k for k in HARMONIES if _has(s, rf"{k}s?")), "")
    down = _has(s, rf"{_DOWN}|low")
    harm = r"(?:(?:a|an|some|another|the|my|two|more|few|vocal|low|lower|high|higher|third|fourth|fifth|sixth|octave|thirds|fifths|up|down|above|below|backing) )*harmon(?:y|ies)(?: (?:voices?|vocals?|parts?|singers?))?"
    if _all(s, rf"harmoni[sz]e (?:with )?{_ME}(?: (?:in|with|at) .+)?|(?:{_V}|sing(?: it)?|me) (?:with|in) (?:{harm}|thirds|fifths|sixths|fourths|octaves)|"
               rf"(?:add|put|give|sing|make|layer|want|build|stack|have) (?:me )?{harm}(?: .{{0,20}})? (?:to|on|under|over|behind|for|with|of|around|above|below|onto|from) {_ME}|"
               rf"(?:add|put|sing) (?:a |an )?(?:third|fourth|fifth|sixth|octave)s? (?:{_UP}|{_DOWN}|to|on|up on|down on|above|below)(?: (?:to|on))? {_ME}|"
               rf"give {_V} (?:{harm})"):  # fmt: skip
        if re.match(r"(?:add|put|make|give|layer) (?:me )?(?:an? |some )?(?:octave)", s) and kind == "octave":  # fmt: skip
            return {"ask": "below"} if down else {"ask": "set", "knobs": {"harm": "Octave up"}}
        if not kind and not down:
            return {"ask": "thirds"}
        up, low = HARMONIES[kind or "third"]
        if (kind or "third") == "third" and not down:
            return {"ask": "thirds"}
        return {"ask": "below"} if kind == "octave" and down else {"ask": "set", "knobs": {"harm": low if down else up}}  # fmt: skip
    if _all(s, rf"double ?track(?:ed|ing)? {_V}|(?:make|have) {_MINE} (?:sound )?(?:double ?tracked|doubled|like two of me|thicker|fuller|fatter|bigger)|{_MINE} (?:double ?tracked|doubled|thicker)"):  # fmt: skip
        return {"ask": "double"}
    if _all(s, rf"(?:add|put|layer) (?:a |some )?whisper(?:s|ing|ed voice)? (?:to|on|under|behind|over|underneath|beneath|with) {_ME}"):  # fmt: skip
        return {"ask": "shadow"}
    if _all(s, rf"(?:(?:add|put|do|make|give me) )?(?:a )?tape stop (?:effect )?(?:to|on|onto|for|at the end of) {_V}|slow {_V} (?:down )?to a stop"):  # fmt: skip
        return {"ask": "tape"}
    return None


def _like(s: str) -> Wish | None:
    """ "Make me sound like a robot", "turn my voice into a choir", "whisper voice"."""
    for words, ask in _KINDS:
        if _all(
            s, rf"(?:{_MAKE}) (?:me|{_MINE}) {_MUCH}{_SOUND}{_MUCH}(?:{words})(?: voice| sound)?"
        ):
            return {"ask": ask, "much": _amount(s)}
        if ask == "choir":
            continue  # "a vocal choir" and "the vocals like a choir" ask for a part
        if _all(
            s, rf"(?:{_MAKE}) {_THE} (?:sound )?{_MUCH}(?:{_SOUND})(?:{words})(?: voice| sound)?"
        ):
            return {"ask": ask, "much": _amount(s)}
        one = words if ask in ("robot", "whisper", "alien") else r"chipmunk|monster|demon|giant"
        if ask in ("robot", "whisper", "alien", "deep", "high") and _all(
            s,
            rf"(?:(?:give me|i want|add|put|use) (?:an? |the |some )?)?(?:{one}) (?:voice|vocals?)(?: effect)?(?: (?:on|to|for) {_V})?",
        ):
            return {"ask": "high" if "chipmunk" in s else ask}
    if _all(s, rf"whisper {_MINE}"):
        return {"ask": "whisper"}
    return None


# ── hearing yourself ─────────────────────────────────────────────────────

_MIC = r"(?:(?:my|the|this) )?(?:mic|mike|microphone)"
_SELF = rf"(?:myself|me|{_MIC}|my (?:own )?(?:voice|vocals?|singing))"
_THROUGH = r"(?:pass ?(?:through|thru)|passthrough|passthru|monitoring|monitor|direct monitoring|through the mixer)"
_LIVE = r"(?:(?: live| while i .+| as i .+| when i .+| with (?:the |my |its )?effects?(?: on)?| in (?:my |the )?(?:headphones?|speakers|ears?)| through (?:the |my )?(?:mixer|effects?|speakers|headphones?))+)"


def track_in(t: str) -> int | None:
    """ "On track 3", "through insert five", "on the master": the mixer track, if one is said."""
    from fruitylang.studio import create

    m = re.search(
        r"\b(?:on|in|to|into|onto|through|via) (?:the )?(?:mixer )?(?:track|insert|mixer|mixer channel)(?: number)? (\d{1,3}|[a-z]+(?: [a-z]+)?)\b",
        t,
    )
    if m:
        ws = m[1].split()
        first = create.NUMBERS.get(ws[0], 0) + create.TENS.get(ws[0], 0)
        if first >= 20 and len(ws) > 1:
            first += create.NUMBERS.get(ws[1], 0)
        n = int(m[1]) if m[1].isdigit() else first
        return n or None
    return 0 if re.search(r"\b(?:on|through|to|into) (?:the )?master(?: track)?\b", t) else None


def hears(s: str) -> Wish | None:
    """ "Let me hear myself on track 3", "mic pass through off". do "hear": `value` 1 on, -1 off."""
    n = track_in(s)
    bare = re.sub(
        r" (?:on|in|to|into|onto|through|via) (?:the )?(?:mixer )?(?:(?:track|insert|mixer|mixer channel)(?: number)? (?:\d{1,3}|[a-z]+(?: (?:one|two|three|four|five|six|seven|eight|nine))?)|master(?: track)?)\b",
        "",
        s,
    )
    stop = r"(?:stop|quit|end|dont|i dont want to|no longer|no more|no)"
    if _all(
        bare,
        rf"{stop} (?:let me |letting me )?(?:hear(?:ing)?|monitor(?:ing)?|listen(?:ing)? to|play(?:ing)?(?: back)?) {_SELF}(?:{_LIVE})?",
        rf"(?:stop|end|no|no more|turn off|switch off|disable|kill) (?:the )?(?:{_MIC} )?{_THROUGH}",
        rf"(?:turn off|switch off|mute|close|shut off|kill) {_MIC}|(?:turn|switch) {_MIC} off|{_MIC} off",
        rf"(?:the )?(?:{_MIC} )?{_THROUGH} off|(?:turn|switch) (?:the )?(?:{_MIC} )?{_THROUGH} off",
    ):
        return {"do": "hear", "value": -1.0}
    on = {"do": "hear", "value": 1.0, **({} if n is None else {"plan": {"track": n}})}
    ask = r"(?:(?:let me|lemme|can i|could i|i want to|i wanna|id like to|i need to|i should|want to) )?"
    if _all(
        bare,
        rf"{ask}(?:hear|monitor|listen to) (?:myself|{_MIC})(?:{_LIVE})?",
        rf"{ask}monitor (?:me|my (?:own )?(?:voice|vocals?|singing))(?:{_LIVE})?",
        rf"{ask}hear (?:me|my (?:own )?(?:voice|vocals?|singing)){_LIVE}",
        rf"i (?:cant|cannot|dont) hear myself(?:{_LIVE})?",
        rf"(?:turn on |switch on |start |enable |use |give me )?(?:the )?{_MIC} {_THROUGH}(?: on)?|(?:turn|switch) (?:the )?{_MIC} {_THROUGH} on",
        rf"(?:turn on|switch on|start|enable) (?:the )?{_THROUGH}|direct monitoring|(?:mic )?pass ?through",
        rf"(?:put|send|route|run|play|pass) {_MIC}(?: live)? (?:through|into|to|over) (?:the |my )?(?:mixer|speakers|effects?|headphones?)",
    ):  # fmt: skip
        return on
    if n is not None and _all(bare, rf"{ask}(?:put|send|route|run|play|pass|hear|monitor) {_SELF}(?: live)?"):  # fmt: skip
        return on
    return None


# ── doing it ─────────────────────────────────────────────────────────────

NOTES = (
    "octave",
    "transpose",
    "tune",
    "harmony",
)  # what a sung part can be asked like a written one
NOBODY = "There's no recording of a voice yet. Record one, then say it again"
_VOCAL = r"(?i)\b(?:vocals?|voices?|vox|sing(?:ing|er)?|rap|acapella)\b"


def takes(song: model.Project) -> list[int]:
    """The channels that are recordings: of the Record and Create tabs, or else files named so."""
    own = [
        c
        for c, r in enumerate(song.rack)
        if singing.is_voice(song, c) or record.is_take(r.source or r.sound)
    ]
    return own or [
        c
        for c, r in enumerate(song.rack)
        if re.search(_VOCAL, r.name) and (r.source or r.sound).lower().endswith(keys.AUDIO)
    ]


def _which(song: model.Project, body: dict[str, Any], plan: dict[str, Any]) -> list[int]:
    """Whose voice: the loop's, or the newest take on the playlist."""
    mine = takes(song)
    pat = song.pattern(str(body.get("pattern") or ""))
    here = [c for c in mine if pat is not None and c in pat.channels()]
    placed = {c for x in song.clips if (p := song.pattern(x.pattern)) for c in p.channels()}
    there = [c for c in mine if c in placed]
    if plan.get("all"):
        return here or there or mine
    return here or there[-1:] or mine[-1:]


def _home(song: model.Project) -> tuple[int, str] | None:
    if not song.key:
        return None
    try:
        root, scale = genres.parse_key(song.key)
    except ValueError:
        return None
    return root % 12, scale or "major"


def _spec() -> dict[str, dict[str, Any]]:
    p = suite.by_name(NAME)
    return {k["id"]: k for k in p["params"]} if p else {}


def _turned(knob: dict[str, Any], v: float | str) -> float:
    """A value as the knob shows it, as where the knob stands: 0 to 1."""
    if knob["kind"] == "list":
        some = str(knob["list"]).split(",")
        at = some.index(v) if isinstance(v, str) and v in some else 0
        return round(at / max(1, len(some) - 1), 6)
    lo, hi = float(knob["lo"]), float(knob["hi"])
    return round(max(0.0, min(1.0, (float(v) - lo) / (hi - lo))), 6)


def _shown(fx: model.Effect, k: str) -> float:
    """Where a linear knob of Pitch is now, as it shows it."""
    knob, at = _spec()[k], suite.what(fx.preset)
    p = suite.plugins()[at[0]] if at else None
    had = p["presets"][at[1]]["v"].get(k, knob["def"]) if p and at else knob["def"]
    now = fx.knobs.get(k)
    return float(knob["lo"]) + float(had if now is None else now) * (knob["hi"] - knob["lo"])


def _put(fx: model.Effect, some: dict[str, float | str]) -> None:
    spec = _spec()
    for k, v in some.items():
        if k in spec:
            fx.knobs[k] = _turned(spec[k], v)
    fx.fresh = True


def _keyed(fx: model.Effect, home: tuple[int, str] | None) -> None:
    """Into the song's key. Notes somebody picked by hand stay."""
    if home is None or _turned(_spec()["scale"], "My notes") == fx.knobs.get("scale"):
        return
    root, scale = home
    name = scale.capitalize()
    some: dict[str, float | str] = {"key": genres.KEYS[root]}
    if name in str(_spec()["scale"]["list"]).split(","):
        some["scale"] = name
    else:  # a scale Pitch has no name for, note by note
        some["scale"] = "My notes"
        inside = {(root + n) % 12 for n in genres.SCALES[scale]}
        some |= {f"n{n}": "On" if n in inside else "Off" for n in range(12)}
    _put(fx, some)


def _add(song: model.Project, n: int, fx: model.Effect) -> None:
    """In front of everything else on the track: what follows hears the corrected voice."""
    strip = song.mixer.setdefault(str(n), model.Strip())
    free = next((i for i in range(dress.MOST) if strip.effects.get(str(i)) is None), None)
    if free is None:
        raise ValueError("All ten slots of that mixer track are full. Take one out first")
    strip.effects[str(free)] = fx
    if any(strip.effects.get(str(i)) for i in range(free)):
        racks.effect(song, (n, free), (n, 0), copy=False)
    strip.fresh = True


def _find(strip: model.Strip | None, name: str) -> tuple[str, model.Effect] | None:
    some = strip.effects.items() if strip else ()
    return next(((s, fx) for s, fx in some if fx and fx.name == name), None)


def turn(song: model.Project, n: int, plan: dict[str, Any], home: tuple[int, str] | None,
         source: str = "") -> str:  # fmt: skip
    """Pitch on mixer track `n` as the plan asks. What was done in words, or "" for nothing."""
    ask, much = str(plan.get("ask") or "tune"), float(plan.get("much") or 1)
    there = _find(song.mixer.get(str(n)), NAME)
    if ask == "off":
        if there is None:
            return ""
        slot, fx = there
        if plan.get("knob"):
            off: dict[str, dict[str, float | str]] = {"harm": {"harm": "Off", "harm2": "Off"}, "robot": {"robot": "Off"}}  # fmt: skip
            _put(fx, off.get(str(plan["knob"]), {str(plan["knob"]): 0}))
            return "without it again"
        strip = song.mixer[str(n)]
        strip.effects[slot], strip.fresh = None, True
        return "as it was sung"
    if ask in ("more", "less"):
        if there is None:
            if ask == "less":
                return ""
            ask = "hard"
        else:
            fx, by = there[1], 1 if ask == "more" else -1
            was = dict(fx.knobs)
            _put(fx, {"tune": max(0.2, min(1.0, _shown(fx, "tune") + 0.2 * by)),
                      "speed": max(0.1, min(1.0, _shown(fx, "speed") + 0.25 * by))})  # fmt: skip
            return "" if was == fx.knobs else f"{'held harder' if by > 0 else 'freer'} on {_notes(home)}"  # fmt: skip
    a = ASKS.get(ask)
    named = str(plan.get("preset") or (a.preset if a else ""))
    fresh = there is None
    found = suite.by_name(NAME)
    if found is None:
        raise ValueError("Pitch isn't in this copy of the sound engine")
    have = {str(x["name"]).lower(): str(x["name"]) for x in found["presets"]}
    full = {" ".join(re.findall(r"[a-z0-9]+", k)): v for k, v in have.items()}.get(named.lower(), "")  # fmt: skip
    if there is None or plan.get("preset") or plan.get("named"):
        kept = {k: v for k, v in there[1].knobs.items() if k in _SINGERS} if there else {}
        fx = dress.effect(f"{NAME}: {full}" if full else NAME, 1.0, kept)
        if fx is None:
            raise ValueError("Pitch isn't in this copy of the sound engine")
        if there is None:
            _add(song, n, fx)
        else:
            song.mixer[str(n)].effects[there[0]] = fx
        if not full and ask not in TUNES and ask != "pitch":
            _put(fx, {"tune": 0})  # only what was asked for
        if not full and a:
            _put(fx, a.turn)
        fresh = True
    else:
        fx = there[1]
        if a and ask not in ("deep", "high"):
            _put(fx, a.turn)
    if a:
        _put(fx, a.always)
    before = dict(fx.knobs)
    if ask in ("deep", "high") and not fresh:
        now, by = _shown(fx, "formant"), -3 if ask == "deep" else 3
        _put(fx, {"formant": max(-12.0, min(12.0, now + by * much))})
        if fx.knobs == before:
            return ""
    elif ask in ("shift", "throat"):
        knob, most = ("shift", 24.0) if ask == "shift" else ("formant", 12.0)
        _put(fx, {knob: max(-most, min(most, _shown(fx, knob) + float(plan.get("by") or 0)))})
        if fx.knobs == before:
            return ""
    elif ask == "set":
        _put(fx, cast("dict[str, float | str]", plan.get("knobs") or {}))
    if source:
        _put(fx, {"source": source})
    fx.on = True
    _keyed(fx, home)
    if ask in TUNES:  # one corrector at a time: VoiceNox keeps the rest of what it does
        nox = _find(song.mixer.get(str(n)), "VoiceNox")
        if nox:
            nox[1].knobs["tune"], nox[1].fresh = 0.0, True
    return _said(ask, a, plan, home)


_SINGERS = (
    "key",
    "scale",
    "ref",
    "live",
    *(f"n{i}" for i in range(12)),
)  # they stay with any preset


def _notes(home: tuple[int, str] | None) -> str:
    return f"the notes of {genres.KEYS[home[0]]} {home[1]}" if home else "the nearest notes"


def _said(ask: str, a: Ask | None, plan: dict[str, Any], home: tuple[int, str] | None) -> str:
    if plan.get("preset") or plan.get("named"):
        name = str(plan.get("preset") or (a.preset if a else "")).title()
        return f"through Pitch, {name}"
    if ask in ("shift", "throat"):
        by = float(plan.get("by") or 0)
        if ask == "throat":
            return f"a {'bigger' if by < 0 else 'smaller'} throat, on the same notes"
        n = abs(int(by))
        far = {12: "an octave", 24: "two octaves", 1: "a semitone"}.get(n, f"{n} semitones")
        return f"{far} {'down' if by < 0 else 'up'}"
    if ask == "set":
        harm = str(cast("dict[str, Any]", plan.get("knobs") or {}).get("harm", "")).lower()
        kind, _, way = harm.partition(" ")
        return f"with {'an' if kind == 'octave' else 'a'} {kind} {'below' if way == 'down' else 'above'} it"  # fmt: skip
    return a.said.format(notes=_notes(home)) if a else "changed"


def change(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"do": "pitch", "plan": what `order` made of the words, "pattern"?: Create's loop,
    "channels"?: a part instead of the voice, "written"?: this loop has a vocal part of notes}: {"said", "small", "tracks", "do": [{"label",
    "say"}]}, or {"none": true, "said", "instead": is there a written vocal part} without a take."""
    plan = cast("dict[str, Any]", body.get("plan") or {})
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        pat = song.pattern(str(body.get("pattern") or ""))
        chans = [int(c) for c in cast("list[Any]", body.get("channels") or [])]
        chans = [c for c in chans if 0 <= c < len(song.rack)]
        written, track = bool(chans), plan.get("track")
        source = ""
        if track is not None:
            tracks = {
                int(track): "The whole mix" if not int(track) else f"Mixer track {int(track)}"
            }
            if not 0 <= int(track) <= 125:
                raise ValueError(f"There's no mixer track {track}")
            on = [c for c, r in enumerate(song.rack) if r.insert == int(track)]
            source = "Anything" if not int(track) else "" if set(on) & set(takes(song)) else "Instrument" if on else ""  # fmt: skip
        else:
            # a written vocal part in this very loop goes before a take somewhere on the playlist
            part = bool(plan.get("instead") and body.get("written"))
            if part and not (pat and set(takes(song)) & pat.channels()):
                return {"none": True, "said": NOBODY, "instead": True}
            chans = chans or _which(song, body, plan)
            if not chans:
                some = any(re.search(_VOCAL + r"|(?i:\bchoir\b)", r.name) for r in song.rack)
                return {"none": True, "said": NOBODY, "instead": bool(plan.get("instead")) and some}
            tracks: dict[int, str] = {}
            for c in chans:
                dress.strip_of(song, c)
                tracks.setdefault(song.rack[c].insert or 0, song.rack[c].name)
            if written and not set(chans) & set(takes(song)):
                source = "Instrument"
        home = _home(song) or (_heard(song, pat) if pat else None)
        said = {n: turn(song, n, plan, home, source) for n in tracks}
        done = [n for n, s in said.items() if s]
        if not done:
            raise ValueError(_nothing(str(plan.get("ask")), tracks))
        studio.put(song.model_dump())
    ask = str(plan.get("ask"))
    where = ", ".join("the master" if not n else f"mixer track {n}" for n in done)
    small = f"Pitch is off {where}" if ask == "off" and not plan.get("knob") else f"Pitch on {where}"  # fmt: skip
    if ask in TUNES and home is None:
        small += ". Say “the key is A minor”, or whichever it is, and it only uses those notes"
    if not source and len({song.rack[c].insert for c in takes(song)} - set(tracks)):
        small += ". Your other recordings are as they were"
    return {"said": f"{', '.join(tracks[n] for n in done)}: {said[done[0]]}", "small": small,
            "tracks": done, "do": _more(ask, bool(source))}  # fmt: skip


def _heard(song: model.Project, pat: model.Pattern) -> tuple[int, str] | None:
    from fruitylang.studio import create

    return create.key_here(song, pat)


def _nothing(ask: str, tracks: dict[int, str]) -> str:
    if ask in ("off", "less"):
        return f"{next(iter(tracks.values()), 'That track')} has no Pitch on it"
    return "That's as far as it goes"


def _more(ask: str, other: bool) -> list[dict[str, str]]:
    """What is likely said next, as buttons."""
    if other or ask == "off":
        return []
    some = {
        "deep": ("Deeper", "make my voice deeper"), "high": ("Higher", "make my voice higher"),
        "hard": ("Gentler", "correct my voice less"), "more": ("More", "correct my voice more"), "less": ("Less", "correct my voice less"),
    }.get(ask, ("Harder", "snap my voice to the notes") if ask in TUNES else ("On the notes", "tune my voice"))  # fmt: skip
    return [{"label": a, "say": b} for a, b in (some, ("Take it off", "take pitch off my voice"))]


def on_takes(song: model.Project, pat: model.Pattern, chans: list[int], how: str, value: float) -> int:  # fmt: skip
    """What a written part does with its notes, a sung one does with Pitch: NOTES. How many."""
    plan: dict[str, Any] = {"ask": "tune"}
    if how in ("octave", "transpose"):
        plan = {"ask": "shift", "by": (12 if value >= 0 else -12) if how == "octave" else value}
    elif how == "harmony":
        plan = {"ask": "thirds"}
    home = _home(song) or _heard(song, pat)
    did = 0
    for c in chans:
        dress.strip_of(song, c)
        did += bool(turn(song, song.rack[c].insert or 0, plan, home))
    return did
