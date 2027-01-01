# ruff: noqa: E501, SIM905 -- lists of what people ask
"""What Create knows about music: answers to questions, and things worth tuning in the open song.

knowledge.txt holds the facts, in our own words. `heard` says whether words are a question ("how do
I make my kick punchier") or an order ("make the kick punchier"): never the one for the other.
`answer` finds the fact that fits best, or says that there is none. `tip` looks at what is really in
the loop or on the main playlist and names one thing to tune, with the change that does it. A tip is
tried out on a copy of the song first, so its button always does something, and only there.

All of it is on this computer: nothing is asked of anyone else."""

from __future__ import annotations

import itertools
import math
import statistics
import threading
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import model
from fruitylang.studio import patterns as re

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

FILE = Path(__file__).with_name("knowledge.txt")
TOPICS = ("mixing", "mastering", "sound", "drums", "harmony", "melody", "arrangement",
          "classical", "history", "industry", "craft", "app")  # fmt: skip


# ── the facts ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Fact:
    name: str
    topic: str
    genres: tuple[str, ...]
    parts: tuple[str, ...]
    asks: tuple[str, ...]
    text: str
    does: tuple[tuple[str, str], ...] = ()  # (what the button says, the order)
    see: tuple[str, ...] = ()  # tips that show it in the open song


def read(text: str) -> list[Fact]:
    """The facts in a file like knowledge.txt."""
    out: list[Fact] = []
    for block in re.split(r"\n(?=\[)", "\n" + text)[1:]:
        lines = [x.strip() for x in block.splitlines() if x.strip() and not x.startswith("#")]
        head, rest = lines[0], lines[1:]
        name, about = head[1:].split("]", 1)
        topic, some, parts = (x.strip() for x in about.split("|"))
        split = [tuple(w.strip() for w in s.split(",") if w.strip() not in ("", "-")) for s in (some, parts)]  # fmt: skip
        asks = tuple(a.strip() for x in rest if x[0] == "?" for a in x[1:].split(";") if a.strip())
        does = [x[1:].split("=", 1) for x in rest if x[0] == ">"]
        out.append(Fact(
            name=name, topic=topic, genres=split[0], parts=split[1], asks=asks,
            text=" ".join(x for x in rest if x[0] not in "?>@"),
            does=tuple((a.strip(), b.strip()) for a, b in does),
            see=tuple(w.strip() for x in rest if x[0] == "@" for w in x[1:].split(",")),
        ))  # fmt: skip
    return out


@cache
def facts() -> tuple[Fact, ...]:
    """All of them, read once. None when the file isn't there: then nothing is known."""
    try:
        return tuple(read(FILE.read_text(encoding="utf-8")))
    except OSError:
        return ()


# ── words ────────────────────────────────────────────────────────────────

_STOP = frozenset(
    "a an the of to in on at for with and or my your our this that these those it its is are was were be been do does "
    "did i you we me us they them so really very just please can could should would will shall may might must what whats "
    "which who whos whom why how when where there here have has had get got getting some any much many lot lots more "
    "sort kind thing things stuff mean means meant say like about into from by as if then than too also now actually "
    "tell explain teach show know wonder want need understand dont not no one ones use used using work works good "
    "exactly basically between really ever im ive ok hey um uh say said thats theres word words way ways "
    "people everyone called going less little again always".split()
)
_SAME = {
    "invented": "invent", "inventor": "invent", "created": "invent", "creator": "invent", "built": "invent",
    "founded": "invent", "origin": "history", "origins": "history", "started": "history", "began": "history",
    "come": "history", "comes": "history", "came": "history", "earliest": "first", "original": "first",
    "muddy": "mud", "murky": "mud", "muddiness": "mud", "boomy": "mud", "punchier": "punch", "punchy": "punch",
    "knock": "punch", "slap": "punch", "wider": "wide", "width": "wide", "bpm": "tempo", "fast": "tempo",
    "speed": "tempo", "tempos": "tempo", "louder": "loud", "loudness": "loud", "mastering": "master",
    "mastered": "master", "masters": "master", "mixing": "mix", "mixed": "mix", "mixdown": "mix",
    "sidechaining": "sidechain", "sidechained": "sidechain", "compressor": "compress", "compression": "compress",
    "compressing": "compress", "equaliser": "eq", "equalizer": "eq", "vocals": "vocal", "voices": "voice",
    "basses": "bass", "bassline": "bassline", "melodies": "melody", "harmonies": "harmony", "catchier": "catchy",
    "beats": "beat", "loops": "loop", "sadder": "sad", "happier": "happy", "jazzier": "jazzy", "deeper": "deep",
    "writing": "write", "wrote": "write", "making": "make", "makes": "make", "improve": "better",
    "best": "better", "cleaner": "clean", "clearer": "clean", "track": "song", "tune": "tune", "tracks": "song",
    "headphones": "headphone", "clashing": "clash", "clashes": "clash", "fighting": "clash", "fight": "clash",
    "differ": "difference", "differences": "difference", "versus": "vs", "echoes": "echo", "delays": "delay",
    "reverbs": "reverb", "royalties": "royalty", "frequencies": "frequency", "synthesiser": "synthesizer",
    "synths": "synth", "quieter": "quiet", "robotic": "robot", "stiff": "robot", "longer": "long",
}  # fmt: skip
# words that are in the facts, but say nothing about music by themselves
_COMMON = frozenset(
    "time make better first last long short big small weak old new year back up down out off side front close start end begin "
    "part word number name day look see hear ear eye hand home place money work pay paid book price car door life idea "
    "help detail surprise save bar room house drop hit hook break bridge three two four five six seven eight 1 2 3 4 5 6 7 8 9 10 "
    "stop open code sell send story deaf boring flat full deep fast tempo tip difference vs problem type limits".split()
)


def _stem(w: str) -> str:
    w = _SAME.get(w, w)
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    return _SAME.get(w, w)


def _keep(ws: Iterable[str]) -> frozenset[str]:
    return frozenset(_stem(w) for w in ws if w not in _STOP)


@cache
def _index() -> tuple[list[tuple[Fact, frozenset[str]]], dict[str, float]]:
    """Every way to ask, as the words that matter, and how much each word says."""
    from fruitylang.studio import create

    asks = [(f, _keep(create.words(a))) for f in facts() for a in f.asks]
    seen: dict[str, set[str]] = {}
    for f, ws in asks:
        for w in ws:
            seen.setdefault(w, set()).add(f.name)
    n = max(2, len(facts()))
    return asks, {w: math.log(1 + n / len(s)) for w, s in seen.items()}


SURE = 0.6  # a fact fits when it scores at least this


def best(question: str) -> tuple[Fact | None, float]:
    """The fact that fits a question best, and how well: 0 to 1."""
    from fruitylang.studio import create

    asks, weight = _index()
    ws = _keep(create.words(question))
    strange = math.log(1 + max(2, len(facts())))  # a word no fact has says the most
    whole = sum(weight.get(w, strange) for w in ws)
    foreign = 0.8 ** sum(w not in weight for w in ws)  # "why is the sky blue" isn't about the blues
    top: Fact | None = None
    score = near = 0.0
    for fact, ask in asks:
        both = sum(weight[w] for w in ask & ws)
        if not both or not whole:
            continue
        fit = both / sum(weight[w] for w in ask) * (0.3 + 0.7 * both / whole) * foreign
        close = fit + 0.01 * both
        if close > near:
            top, score, near = fact, fit, close
    return top, score


# ── is it a question? ────────────────────────────────────────────────────

_FILL = r"(?:(?:hey|ok|okay|so|um|uh|er|hmm|well|and|but|then|also|now|please|yo|flang|fruitylang|quick question|i wonder|i was wondering) )*"
_LEAD = re.compile(
    rf"^{_FILL}(?:(?:can|could|would|will) you (?:please )?(?=(?:tell|explain|teach|show me how|show me why|help me understand)\b))?"
    r"(?:(?:do you know|tell me|teach me|show me|explain(?: to me)?|i (?:want|need|would like|d like) to know|id like to know|help me understand) "
    r"(?=(?:what|how|why|who|when|where|which|if|whether)\b))?"
)
# "what about a bass", "why don't you add a clap", "how about darker drums": orders in a question's coat
_COAT = re.compile(
    r"(?:what if|what about|how about|how bout|why not|why dont (?:you|we)|what a|what the|whats up|how nice|how cool|how do you (?:like|feel)|"
    r"what do you (?:think|say)|which one of)\b"
)
_ASKS = re.compile(
    r"(?:how (?:do|does|did|can|could|should|would|to|come|is|are|was|much|many|loud|long|short|high|low|fast|slow|big|wide|often|far|hard|old|deep)|"
    r"what (?:is|are|was|were|does|do|did|makes|made|makes|causes|should|can|could|would|kind|type|sort|key|keys|tempo|bpm|chords?|notes?|scale|scales|"
    r"frequency|frequencies|level|genre|plugins?|effects?|instruments?|happens|goes)|whats|whys|whos|"
    r"why|who|whom|whose|when (?:was|were|did|do|does|should|is)|where (?:is|are|do|does|did|should|can|was|were)|"
    r"which (?:\w+ )?(?:is|are|\w+)|(?:the )?difference between|"
    r"can i (?:use|release|sell|sample|master)|(?:should|do|did|am|must) i|should (?:the|my|we|there)|(?:is|are|was|were) (?:the|my|it|there|this|that|these|those|a|an|all|\d+|\w+ing)|"
    r"(?:does|did) (?:the|my|a|an|it|this|every|music)|do (?:the|my|all|most) (?:\w+ )+?(?:sound|clash|need|work|fit|match|sit|have|go|use)|"
    r"explain|define|tell me (?:more )?(?:about|something about)|teach me|talk about|describe|(?:i )?dont (?:understand|get) (?!it\b|that\b|the (?:loop|beat)\b)|"
    r"what)\b"
)
_ITS = re.compile(
    r"\b(?:it|this|that|the loop|the song|the beat|my song|my loop|my beat|here|the track)\b"
)
_HOW_TO = re.compile(
    r"(?:how (?:do|can|could|should|would) (?:i|we|you)|how to|whats the (?:best )?way to|what is the (?:best )?way to|is there a way to) (.+)"
)
# what the app itself answers: which key it is in, what is missing, which sounds there are
_APP = ("facts", "next", "help", "sounds", "teach")
_STRONG = "add|make|give|remove|mute|unmute|solo|turn|play|pan|undo|change|put|bring|send|create|set|delete|open|stop|drop"
_BREAK = re.compile(rf"\b(?:and )?then (?=(?:{_STRONG})\b)")
_ALSO = re.compile(rf"\band (?=(?:{_STRONG})\b)")
_NOW_IN = re.compile(
    r"(?:(?:whats|what is|tell me|which|what)(?: is| are)? (?:the |our |my |this |current )*(?:song |loop |beat )?(?:key|tempo|bpm)"
    r"(?: (?:are|is|am) (?:we|it|this|i|the (?:song|loop|beat))| it is| this is| we are| of (?:the|this|my) (?:song|loop|beat)|)(?: in| at| here| now)*)"
)
_LATE = re.compile(
    r"\b(?:and|then|also|but|so) (?=(?:what|whats|why|how|who|when|where|which|explain|should i|is the|are the)\b)"
)

_TIPS = r"(?:tips?|hints?|advice|suggestions?|jokes?|clever (?:replies|remarks|answers)|remarks|one liners|witty replies)"
_SWITCH = re.compile(
    rf"(?:(?:turn|switch) (?:the |your |all )?{_TIPS}(?: and {_TIPS})? (on|off)|(?:turn|switch) (on|off) (?:the |your |all )?{_TIPS}(?: and {_TIPS})?|"
    rf"(?:the )?{_TIPS} (on|off)|(no|stop|enough|without|hide) (?:more |with )?(?:the |your |giving me |showing me |showing |telling |of the )?{_TIPS}(?: please)?|"
    rf"(start|show me|bring back) (?:giving me |the |your |showing )?{_TIPS} again)"
)
_SONG = r"(?:mix|loop|beat|song|track|sound|mixdown|playlist)"
_TIP = re.compile(
    rf"(?:give me |got |have you got |do you have |any |another |one more |i want |i need |can i have |can i get |show me )*(?:a |an |any |some |another )?"
    rf"(?:mixing |mix |quick )?(?:tips?|advice|suggestions?)(?: please)?(?: (?:for|on) (?:me|this|my|the|it)(?: {_SONG})?)?|"
    rf"(?:check|review|critique|judge|analy[sz]e|rate) (?:my|the|this) {_SONG}(?: for me)?|"
    rf"what (?:should|can|could|would) (?:i|you|we) (?:tune|improve|fix|tweak)(?: (?:here|next|in it|in (?:this|my|the) {_SONG}|about (?:it|this)))?|"
    rf"(?:whats|what is) wrong(?: (?:with|in|here)(?: (?:my|the|this|it)(?: {_SONG})?)?)?|what could (?:be|sound) better|"
    rf"(?:is|does) (?:my|the|this) {_SONG} (?:sound )?(?:any good|good|ok|okay|fine|right|alright|balanced|done|finished|ready)|"
    rf"(?:how (?:is|does)|hows) (?:my|the|this) {_SONG}(?: (?:sound|sounding|doing|so far))*"
)


class _Here(threading.local):
    deep = False  # asking what else the words could mean: not as a question again


_NOW = _Here()


def _orders(t: str, main: bool = False) -> list[Any]:
    """What the words ask for when they aren't taken for a question."""
    from fruitylang.studio import orders

    was, _NOW.deep = _NOW.deep, True
    try:
        return [c for c, _ in orders.parse_all(t, "", main) if c.do != "none"]
    finally:
        _NOW.deep = was


def bare(t: str) -> str:
    """A question without what comes before it: "so can you tell me how to..." -> "how to..."."""
    return _LEAD.sub("", t, count=1)


def shaped(t: str) -> bool:
    """Do these words (as `create.words` cuts them) have the shape of a question?"""
    s = bare(t)
    return bool(not _COAT.match(s) and len(s.split()) > 1 and _ASKS.match(s))


def asked(t: str) -> bool:
    """A question about music, not small talk, and not one the app answers itself ("what key is it
    in"), nor an order said as one ("how about a bass")."""
    if not shaped(t):
        return False
    s = bare(t)
    fits = best(s)[1] >= SURE
    old = _orders(t)
    if old and old[0].do in _APP:
        return fits and _ITS.search(s) is None and old[0].do == "facts"
    if fits or old:
        return not s.startswith("can i ") or (fits and not old)  # "can i use a bass" asks for one
    from fruitylang.studio import create

    _, weight = _index()
    return any(w in weight and w not in _COMMON for w in _keep(create.words(s)))


def heard(t: str) -> dict[str, Any] | None:
    """Words that are a question, ask for a tip, or switch the tips: fields of a `create.Command`
    (do "app", or "facts" for the key and the tempo it is in now). None: something else."""
    if _NOW.deep or not t:
        return None
    s = re.sub(rf"^{_FILL}", "", t)
    m = _SWITCH.fullmatch(s)
    if m:
        on = "on" in m.groups() or bool(m[5])
        return {"do": "app", "what": "tips", "value": 1.0 if on else -1.0, "text": t}
    if _TIP.fullmatch(bare(s)):
        return {"do": "app", "what": "tip", "text": t}
    if _NOW_IN.fullmatch(bare(s)):
        return {"do": "facts", "text": t}
    return {"do": "app", "what": "know", "text": t} if asked(t) else None


def pieces(t: str) -> tuple[str, dict[str, Any], str] | None:
    """Orders before a question, the question, and orders after it: "add a bass and what is
    sidechain". None when nothing is asked."""
    if _NOW.deep:
        return None
    for at in (0, *(m.end() for m in _LATE.finditer(t))):
        s = t[at:]
        if at and not shaped(s):
            continue
        cut = _BREAK.search(s) or (None if _HOW_TO.match(bare(s)) else _ALSO.search(s))
        # "why do the bass and kick clash" has no order in it; "what is sidechain and add a bass" has
        for end in (cut.start() if cut and _orders(s[cut.end() :]) else 0, len(s)):
            got = heard(s[:end].strip()) if end else None
            if got:
                before = re.sub(r" (?:and|then|also|but|so)$", "", t[:at].strip())
                return before, got, s[end:].strip()
    return None


# ── the answer ───────────────────────────────────────────────────────────

DUNNO = "I don't know that one"
ASK_ME = ("Why does my mix sound muddy?", "What is a Neapolitan chord?", "How do I make my kick punchier?")  # fmt: skip
# in the list of what can be said
GUIDE_NAME = "Ask about music"
GUIDE = ["How do I make my kick punchier?", "What is sidechain?", "Why does my mix sound muddy?", "Who used the 808 first?",
         "What is a Neapolitan chord?", "What should I tune?", "Tips off"]  # fmt: skip
_QUIET = ("ask", "help", "nice", "facts", "teach", "app", "look", "view", "screen", "next")
# orders for something that has to be there already
_THERE = ("fx", "dry", "louder", "quieter", "pan", "level", "mute", "solo", "octave", "short", "long", "broken", "strum",
          "sevenths", "harmony", "layer", "reverse", "transpose", "quick", "slow", "human", "swing", "tight", "remove",
          "simpler", "roll", "lock", "tune", "thin", "fill", "send", "mix", "key", "export")  # fmt: skip


def _alike(loop: list[Any], main: list[Any]) -> bool:
    """Do the words mean the same on the main playlist as in the loop? "Cut the lows on the chords"
    is an EQ here and takes the clips away there: that is no button to offer."""
    if len(loop) != len(main):
        return False
    for a, b in zip(loop, main, strict=True):
        act = b.plan.get("act") if b.do == "main" else ""
        same = b.do == a.do or act == a.do or (act, a.do) == ("quantize", "tight")
        if not same and not (act == "change" and b.plan.get("how") == a.do):
            return False
    return True


def _works(studio: Studio, say: str, body: dict[str, Any]) -> bool:
    """Is there anything in the open song for that order to do, on the screen it is given on?"""
    from fruitylang.studio import pitching

    main = body.get("screen") == "main"
    some = _orders(say, main)
    if not some:
        return False
    song = studio.project
    parts = {k for _, k in _loop(song, body)}
    drums = any(_is_drum(k) for k in parts)
    if main and not _alike(_orders(say), some):
        return False
    for c in some:
        if c.do == "main":
            if c.plan.get("ask"):  # it asks first whether that is what was meant
                continue
            if c.plan.get("act") in ("?", "instead") or not _tried_on_main(song, c.plan):
                return False
            continue
        if c.do == "pitch" and not pitching.takes(song):
            return False
        if main or c.do not in _THERE:
            continue
        want = set(c.parts or ((c.part,) if c.part else ()))
        have = (
            parts | ({"drums"} if drums else set[str]()) | ({"bass"} if parts & LOW else set[str]())
        )
        if not parts or not want <= have or (c.do == "lock" and "kick" not in parts):
            return False
    return True


def answer(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"text", "screen"?, "pattern"?, "kinds"?: {channel: part}}: the answer to a question, as
    {"sure", "text", "topic", "id", "do": [{"label", "say"}], "here"?: a tip about this very song}."""
    from fruitylang.studio import create

    question = bare(" ".join(create.words(str(body.get("text", ""))[:400])))
    fact, fit = best(question)
    known = fact if fit >= SURE else None
    do = [
        {"label": a, "say": b} for a, b in (known.does if known else ()) if _works(studio, b, body)
    ]
    m = _HOW_TO.match(question)
    out: dict[str, Any] = {"sure": known is not None, "do": do}
    rest = m[1] if m else ""
    can = (
        bool(rest) and all(c.do not in _QUIET for c in _orders(rest)) and _works(studio, rest, body)
    )
    if can and not do:  # "how do I mute the hats"
        do.append({"label": "Do it", "say": rest})
    if known:
        out |= {"id": known.name, "topic": known.topic, "text": known.text}
        here = tip(studio, {**body, "only": known.see, "skip": []}) if known.see else None
        if here:
            out["here"] = here
    elif can:
        out |= {
            "sure": True,
            "topic": "craft",
            "text": f"Say it just like that: “{rest}”. Or press the button.",
        }
    else:
        out |= {"text": DUNNO, "ask": list(ASK_ME)}
    return out


def fact_for(studio: Studio, body: dict[str, Any]) -> dict[str, Any] | None:
    """Something to know that fits the open song, by its genre and its parts, not told before."""
    from fruitylang.studio import create

    song, told = studio.project, set(cast("list[str]", body.get("skip") or []))
    genre, parts = create.genre_of(song), {k for _, k in _loop(song, body)}
    some = [f for f in facts() if f.name not in told and f.topic in ("mixing", "drums", "harmony", "melody", "arrangement", "sound")]  # fmt: skip
    if not some:
        return None
    f = max(
        some, key=lambda f: (2 * (genre in f.genres) + len(parts & set(f.parts)), -len(f.parts))
    )
    do = [{"label": a, "say": b} for a, b in f.does if _works(studio, b, body)]
    return {"id": f.name, "topic": f.topic, "text": f.text, "do": do}


# ── tips: what is really in the song ─────────────────────────────────────

LOW = {"sub", "808", "bass", "log"}
SINGS = {
    "lead",
    "flute",
    "sax",
    "bell",
    "vocal",
    "guitar",
    "brass",
    "mallet",
    "pluck",
    "winds",
}  # out in front
BEDS = {"chords", "pad", "keys", "strings", "organ", "stab", "orchestra"}
_DUCKS = re.compile(r"(?i)breather|pump|duck|side ?chain")
_SPACE = re.compile(r"(?i)verb|delay|echo|halo|boomerang|hall|room|plate|convolver")
Note = tuple[float, float, int, int]


@dataclass
class Voice:
    """One part of the loop, as it plays."""

    ch: int
    kind: str
    name: str
    notes: list[Note]
    drum: bool
    pan: float
    fx: list[str] = field(default_factory=list[str])  # what it is called on the page
    rooms: bool = False  # any reverb or echo at all
    ducks: bool = False  # it steps back for the kick already


@dataclass
class Tip:
    id: str
    weight: float
    saw: str
    why: str
    label: str
    fix: dict[str, Any]  # {"do", "channels", "what"?, "value"?}, or {"plan"} for the main playlist


def _is_drum(kind: str) -> bool:
    from fruitylang.studio import create

    return kind in create.PARTS and bool(create.PARTS[kind].drum)


def _kind(song: model.Project, ch: int, notes: list[Note], said: dict[str, Any]) -> str:
    """What a channel is for: as the page says, by its name, or by how it plays."""
    from fruitylang.studio import create

    known = str(said.get(str(ch)) or "")
    known = (
        known
        if known in create.PARTS
        else create.part_said(" ".join(create.words(song.rack[ch].name)))[0]
    )
    if known and known != "drums":
        return known
    pitches = sorted(n[2] for n in notes)
    if pitches and pitches[len(pitches) // 2] < 46:
        return "bass"
    return "chords" if len(notes) >= 2 * len({n[0] for n in notes}) else "lead"


def _loop(
    song: model.Project, body: dict[str, Any], pat: model.Pattern | None = None
) -> list[tuple[int, str]]:
    """The parts of the loop that can be heard: (channel, what it is for)."""
    from fruitylang.studio import making

    pat = pat or song.pattern(str(body.get("pattern") or ""))
    kinds = body.get("kinds")
    said = cast("dict[str, Any]", kinds) if isinstance(kinds, dict) else {}
    if pat is None:
        return []
    out: list[tuple[int, str]] = []
    for ch in sorted(pat.channels()):
        notes = making.notes_of(pat, ch)
        if notes and ch < len(song.rack) and not song.rack[ch].mute:
            out.append((ch, _kind(song, ch, notes, said)))
    return out


def _voices(song: model.Project, pat: model.Pattern, body: dict[str, Any]) -> list[Voice]:
    from fruitylang.studio import create, dress, making, singing

    kit = create.drum_channels(song, pat)
    out: list[Voice] = []
    for ch, kind in _loop(song, body, pat):
        if singing.is_voice(song, ch):
            continue
        ins = song.rack[ch]
        strip = song.mixer.get(str(ins.insert or -1))
        on = [fx for fx in strip.effects.values() if fx and fx.on] if strip else []
        names = [f"{fx.name} {Path(fx.preset).stem}" for fx in on]
        out.append(Voice(ch, kind, ins.name, making.notes_of(pat, ch), ch in kit or _is_drum(kind),
                         (ins.pan or 0) + ((strip.pan or 0) if strip else 0), dress.on(song, ch),
                         any(_SPACE.search(n) for n in names), any(_DUCKS.search(n) for n in names)))  # fmt: skip
    return out


def _sounds_at(v: Voice, at: float) -> bool:
    return any(n[0] <= at + 0.3 and n[0] + n[1] > at + 0.4 for n in v.notes)


def _names(some: list[Voice]) -> str:
    n = [v.name for v in some]
    return n[0] if len(n) == 1 else f"{', '.join(n[:-1])} and {n[-1]}"


def _kick_bass(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    hits = sorted({n[0] for v in vs if v.kind == "kick" for n in v.notes})
    for v in vs:
        if v.kind not in LOW or v.ducks or not hits:
            continue
        both = sum(_sounds_at(v, k) for k in hits)
        if both >= 3 and both >= len(hits) * 0.5:
            yield Tip("kick-bass", 5 + both / len(hits), f"{v.name} plays through {both} of the {len(hits)} kicks",
                      "They share the same low notes, so each makes the other smaller. Let the bass step back for a moment on every kick.",
                      "Duck it under the kick", {"do": "fx", "channels": [v.ch], "what": "pump", "value": 1})  # fmt: skip


def _low_chords(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    for v in vs:
        if v.drum or v.kind in LOW:
            continue
        at: dict[float, list[int]] = {}
        for n in v.notes:
            at.setdefault(round(n[0], 1), []).append(n[2])
        chords = [sorted(set(c)) for c in at.values() if len(set(c)) >= 3]
        close = [c for c in chords if any(b - a < 7 and b < 52 for a, b in itertools.pairwise(c))]
        if len(close) * 2 < max(2, len(chords)):
            continue
        up = max(n[2] for n in v.notes) + 12 <= 84
        yield Tip("low-chords", 5, f"{v.name}: {len(close)} of {len(chords)} chords have close notes down in the bass range",
                  "Notes that near each other turn to mud that low, and they sit on top of the bass.",
                  "Up an octave" if up else "Cut its lows",
                  {"do": "octave", "channels": [v.ch], "value": 1} if up else {"do": "fx", "channels": [v.ch], "what": "thin", "value": 1})  # fmt: skip


def _flat(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    same = [v for v in vs if v.kind not in {"kick", "snare", "clap", *LOW} and len(v.notes) >= 8
            and len({n[3] for n in v.notes}) == 1]  # fmt: skip
    if same:
        yield Tip("flat", 3 + min(1.5, len(same) / 2), f"{_names(same)}: every note is equally loud",
                  "Nobody plays like that, and the ear stops listening. Small differences bring it to life.",
                  "Play it like a person", {"do": "human", "channels": [v.ch for v in same]})  # fmt: skip


def _hats_loud(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    from fruitylang.studio import genres

    def fader(v: Voice) -> float:
        vol = song.rack[v.ch].volume
        return 0.78 if vol is None else vol

    def over(v: Voice, part: str) -> float | None:
        """dB above where that drum usually sits, or None when its sound can't be measured."""
        loud = (
            genres.shot(song.rack[v.ch].sound)
            if song.rack[v.ch].sound.lower().endswith(".wav")
            else None
        )
        if loud is None:
            return None
        gain = math.expm1(2.4 * max(0.01, fader(v))) / 5.501 * 0.776
        hard = max(n[3] for n in v.notes) / 110
        return loud + 20 * math.log10(max(1e-4, gain * hard)) - genres.HITS[part]

    kick = next((v for v in vs if v.kind == "kick"), None)
    for v in vs:
        part = {"hats": "hat", "open": "open", "shaker": "perc"}.get(v.kind)
        if not part or not kick:
            continue
        a, b = over(v, part), over(kick, "kick")
        if a is not None and b is not None:
            much, saw = (
                a - b >= 7,
                f"{v.name}: about {a - b:.0f} dB louder than usual, next to the kick",
            )
            to = genres.fader(part, song.rack[v.ch].sound, fader(v) * 0.6)
            to = min(to, fader(v) * 0.75)
        else:
            much, saw = fader(v) > fader(kick) + 0.05, f"{v.name}: turned up higher than the kick"
            to = fader(v) * 0.6
        if much:
            yield Tip("hats-loud", 4.5, saw, "The ear is keenest right where hats live, so a little too much soon hurts.",
                      "Turn them down", {"do": "level", "channels": [v.ch], "value": round(max(8, to * 100))})  # fmt: skip


def _dry_lead(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    for v in vs:
        if v.kind in SINGS and not v.drum and not v.rooms and len(v.notes) >= 4:
            yield Tip("dry-lead", 3.5, f"{v.name} has no reverb or echo on its track",
                      "With no space around it, it sits on top of the music instead of in it. A quiet echo keeps it clear.",
                      "Give it an echo", {"do": "fx", "channels": [v.ch], "what": "delay", "value": 1})  # fmt: skip


def _masks(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    tunes = [v for v in vs if not v.drum and v.kind not in LOW and len(v.notes) >= 4]
    cells = {
        v.ch: {s for n in v.notes for s in range(int(n[0]), min(steps, math.ceil(n[0] + n[1])))}
        for v in tunes
    }
    mid = {v.ch: statistics.median(n[2] for n in v.notes) for v in tunes}
    for i, a in enumerate(tunes):
        for b in tunes[i + 1 :]:
            few = min(len(cells[a.ch]), len(cells[b.ch]))
            both = len(cells[a.ch] & cells[b.ch])
            if (
                not few
                or both < few * 0.7
                or both < steps * 0.4
                or abs(mid[a.ch] - mid[b.ch]) > 3
                or abs(a.pan - b.pan) > 0.2
            ):
                continue
            # the tune moves, not the chords under it
            up, other = (
                (a, b) if (a.kind in BEDS, -mid[a.ch]) < (b.kind in BEDS, -mid[b.ch]) else (b, a)
            )
            fits = max(n[2] for n in up.notes) + 12 <= 96
            yield Tip("masks", 4, f"{up.name} and {other.name} play at the same time in the same range",
                      "The louder one hides the other. Give each a place of its own.",
                      f"{up.name} up an octave" if fits else f"{up.name} to the side",
                      {"do": "octave", "channels": [up.ch], "value": 1} if fits else {"do": "pan", "channels": [up.ch], "value": 0.4})  # fmt: skip


def _bass_hall(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    for v in vs:
        if v.kind in LOW and "Reverb" in v.fx:
            yield Tip("bass-hall", 4.5, f"{v.name} has a reverb on it",
                      "Low notes in a reverb run together and blur the kick. A dry bass sounds bigger.",
                      "Take it off", {"do": "fx", "channels": [v.ch], "what": "reverb", "value": -9})  # fmt: skip


def _busy_lead(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    for v in vs:
        if v.kind not in {"lead", "flute", "sax", "vocal"} or v.drum:
            continue
        on = sorted({n[0] for n in v.notes})
        gap = max([b - a for a, b in itertools.pairwise(on)], default=steps)
        bars = max(1, steps / model.STEPS_PER_BAR)
        if len(on) / bars >= 9 and gap < 2:
            yield Tip("busy-lead", 3, f"{v.name}: about {len(on) / bars:.0f} notes a bar, and never a rest",
                      "A tune needs to breathe. The gap is where the listener sings it back.",
                      "Leave some out", {"do": "simpler", "channels": [v.ch]})  # fmt: skip


def _straight(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    from fruitylang.studio import create, genres

    if song.genre not in genres.BY_ID or genres.BY_ID[song.genre].swing < 0.1:
        return
    g = genres.BY_ID[create.genre_of(song)]
    off = [n[0] for v in vs for n in v.notes if math.floor(n[0] + 0.02) % 2 == 1]
    if len(off) >= 6 and all(abs(a - round(a)) < 0.01 for a in off):
        yield Tip("straight", 3.5, f"This is {g.name}, and every sixteenth is dead straight",
                  "That style leans on late sixteenths. A little swing makes heads nod.",
                  "Add some swing", {"do": "swing", "channels": [v.ch for v in vs], "value": round(max(0.15, min(0.35, g.swing)), 2)})  # fmt: skip


def _all_centre(vs: list[Voice], song: model.Project, steps: int) -> Iterator[Tip]:
    free = [v for v in vs if v.kind not in {"kick", "snare", "clap", "lead", "vocal", *LOW}]
    if len(vs) >= 6 and len(free) >= 3 and all(abs(v.pan) < 0.05 for v in vs):
        v = min(
            free,
            key=lambda v: (["perc", "shaker", "hats", "arp", "pluck", "bell", v.kind]).index(
                v.kind
            ),
        )
        yield Tip("all-centre", 2.5, f"All {len(vs)} parts sit in the middle",
                  "Kick, bass and lead belong there. Move the small things aside and the big ones have room.",
                  f"{v.name} to the right", {"do": "pan", "channels": [v.ch], "value": 0.35})  # fmt: skip


Finder = Callable[[list[Voice], model.Project, int], Iterator[Tip]]
FIND: dict[str, Finder] = {
    "kick-bass": _kick_bass, "low-chords": _low_chords, "flat": _flat, "hats-loud": _hats_loud,
    "dry-lead": _dry_lead, "masks": _masks, "bass-hall": _bass_hall, "busy-lead": _busy_lead,
    "straight": _straight, "all-centre": _all_centre,
}  # fmt: skip
TIPS = (*FIND, "one-section", "same-long")
LONG = 16  # bars without a change


def _one_section(song: model.Project, pat: model.Pattern, vs: list[Voice]) -> Iterator[Tip]:
    if len(vs) >= 5 and len(song.jam) <= 1 and not song.clips:
        yield Tip("one-section", 2, f"{len(vs)} parts, and only one section",
                  "The same loop for a whole song wears thin. Copy it, take something out, and you have a verse.",
                  "New section", {"do": "section"})  # fmt: skip


def _same_long(song: model.Project) -> Iterator[Tip]:
    """A stretch of the main playlist where the very same thing goes round."""
    quiet = model.silent_lanes(song.lanes)
    clips = [c for c in song.clips if not c.mute and c.lane not in quiet]
    if not clips or song.outside or song.automation:
        return
    size = {p.id: p.bars for p in song.patterns}

    def plays(bar: int) -> frozenset[tuple[str, int]]:
        return frozenset(
            (c.pattern, c.lane)
            for c in clips
            if c.start < bar + 0.99 and c.start + c.bars > bar + 0.01
        )

    begun, now = 0, frozenset[tuple[str, int]]()
    runs: list[tuple[int, int, frozenset[tuple[str, int]]]] = []
    for bar in range(song.length() + 1):
        here = plays(bar)
        if here != now:
            runs.append((begun, bar - begun, now))
            begun, now = bar, here
    runs.append((begun, song.length() - begun, now))
    for at, long, what in sorted(runs, key=lambda r: -r[1]):
        if long < LONG or not what or max(size.get(p, 99) for p, _ in what) > 8:
            continue
        end = at + 15
        yield Tip("same-long", 5, f"Nothing changes from bar {at + 1} to bar {at + long}",
                  "After sixteen bars of the same, the ear moves on. One bar without drums makes it listen again.",
                  f"No drums in bar {end + 1}",
                  {"plan": {"act": "mute", "parts": ["drums"], "window": {"from": end, "to": end + 1}}})  # fmt: skip
        return


def _tried_on_main(
    song: model.Project, plan: dict[str, Any], only: list[int] | None = None
) -> bool:
    """Does the main playlist change by that plan? With `only`: the sound of these channels alone."""
    from fruitylang.studio import mainlist

    if plan.get("act") in ("add", "play", "show", "stop"):
        return True
    desk = _Copy(song)
    try:
        if not mainlist.act(cast("Studio", desk), {"plan": plan})["changed"]:
            return False
    except (ValueError, KeyError):
        return False
    if only is None:
        return True

    def sound(p: model.Project, i: int) -> tuple[Any, ...]:
        r = p.rack[i]
        s = p.mixer.get(str(r.insert or -1))
        return r.volume, r.pan, r.insert, s.model_dump() if s else None

    turned = [i for i in range(len(song.rack)) if sound(song, i) != sound(desk.project, i)]
    return turned == sorted(only)


class _Copy:
    """A copy of the song to try things on: nothing here reaches the real one."""

    def __init__(self, song: model.Project) -> None:
        self.lock, self.project = threading.RLock(), song.model_copy(deep=True)

    def put(self, doc: dict[str, Any], **_how: Any) -> dict[str, Any]:
        self.project = model.Project.model_validate(doc)
        return {}


def _tried(song: model.Project, pid: str, t: Tip, kinds: Any) -> bool:
    from fruitylang.studio import create

    if t.fix["do"] == "section":
        return True
    desk = _Copy(song)
    before = desk.project.model_dump()
    try:
        create.change(cast("Studio", desk), {**t.fix, "pattern": pid, "kinds": kinds or {}})
    except (ValueError, KeyError):
        return False
    return desk.project.model_dump() != before


def tip(studio: Studio, body: dict[str, Any]) -> dict[str, Any] | None:
    """{"pattern"?, "screen"?: "main", "kinds"?: {channel: part}, "skip"?: [ids], "only"?: [ids]}:
    the one thing most worth tuning, or None: {"id", "saw", "why", "label", "screen", "pattern",
    "fix"}. On the main playlist `fix` is a plan for it, else a body for /create/change."""
    main = body.get("screen") == "main"
    skip, only = set(cast("list[str]", body.get("skip") or [])), body.get("only")
    may = {i for i in TIPS if i not in skip and (only is None or i in only)}
    with studio.lock:
        song = studio.project.model_copy(deep=True)
    said: Any = body.get("kinds")
    kinds = cast("dict[str, Any]", said) if isinstance(said, dict) else {}
    found: list[tuple[Tip, str]] = []
    if main:
        quiet = model.silent_lanes(song.lanes)
        used = {c.pattern for c in song.clips if not c.mute and c.lane not in quiet}
        some = [p for p in song.patterns if p.id in used]
        found += [(t, "") for t in _same_long(song)]
        kinds = {}  # what the page calls the loop's channels says nothing about the others
    else:
        one = song.pattern(str(body.get("pattern") or ""))
        some = [one] if one else []
    for pat in some:
        vs = _voices(song, pat, {"kinds": kinds})
        for name, find in FIND.items():
            if name in may:
                found += [(t, pat.id) for t in find(vs, song, pat.steps())]
        if not main:
            found += [(t, pat.id) for t in _one_section(song, pat, vs)]
    for t, pid in sorted(found, key=lambda x: -x[0].weight):
        if t.id not in may:
            continue
        fix, saw = t.fix, t.saw
        if main:
            if "plan" not in fix:
                if fix["do"] not in ("fx", "level", "pan"):
                    continue  # notes: a loop's business
                heard_as = next(
                    k for c, k in _loop(song, {}, song.pattern(pid)) if c == fix["channels"][0]
                )
                plan = {"act": "change", "how": fix["do"], "parts": [heard_as], "value": fix.get("value", 1), "what": fix.get("what", "")}  # fmt: skip
                fix, only_here = (
                    {"plan": {k: v for k, v in plan.items() if v}},
                    cast("list[int]", t.fix["channels"]),
                )
            else:
                only_here = None
            if not _tried_on_main(song, fix["plan"], only_here):
                continue
        elif not _tried(song, pid, t, kinds):
            continue
        return {"id": t.id, "saw": saw, "why": t.why, "label": t.label, "pattern": pid,
                "screen": "main" if main else "loop", "fix": fix}  # fmt: skip
    return None
