# ruff: noqa: E501 -- sentences
# pyright: reportPrivateUsage=false
"""Create, when it talks: greets, says what was done and what makes sense next, answers, and plays
examples (lessons.py). The page (web/speak.js) says it out loud with a voice of Windows.

A turn never changes the song by itself: an order said in a talk goes back to the page
({"pass": true}) and runs the way it always did. Only "use", for an example that was pressed or
asked for, puts something in the loop, as one change that Undo takes back. What was talked about
last is in "mem", which the page only carries from turn to turn.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import genres, knowledge, lessons, model, sounding, suite
from fruitylang.studio import patterns as re
from fruitylang.studio.saying import aloud, sentences

if TYPE_CHECKING:
    from fruitylang.studio.lessons import Lesson
    from fruitylang.studio.service import Studio

Mem = dict[str, Any]
Reply = dict[str, Any]
Step = dict[str, Any]

# ── a reply ──────────────────────────────────────────────────────────────


def _refused(mem: Mem) -> list[str]:
    """The ideas that got a "no thanks"."""
    return list(cast("list[str]", mem.get("no") or []))


def _said(text: str) -> list[Step]:
    return [{"say": s, "aloud": aloud(s)} for s in sentences(text)]


def _reply(
    text: str,
    mem: Mem,
    acts: list[dict[str, Any]] | None = None,
    steps: list[Step] | None = None,
    **more: Any,
) -> Reply:
    """`text` is on the page, the steps are what is said and played, in turn."""
    return {
        "text": text,
        "script": _said(text) if steps is None else steps,
        "acts": acts or [],
        "mem": mem,
        **more,
    }


def _order(label: str, say: str) -> dict[str, Any]:
    return {"label": label, "say": say}


def _talk(label: str, text: str) -> dict[str, Any]:
    return {"label": label, "talk": text}


# ── what is in the song ──────────────────────────────────────────────────

DRUM = "drums"
GROUPS = (
    (DRUM, ("kick", "snare", "clap", "hats", "open", "perc", "shaker", "rim", "ride", "tom", "conga")),
    ("bass", ("sub", "808", "bass", "log")),
    ("chords", ("chords", "pad", "keys", "organ", "stab", "strings", "guitar", "arp", "harp", "orchestra")),
    ("tune", ("lead", "pluck", "bell", "mallet", "flute", "sax", "brass", "vocal", "winds")),
)  # fmt: skip
CALL = {DRUM: "drums", "bass": "a bass", "chords": "chords", "tune": "a melody"}


def _main(body: dict[str, Any]) -> bool:
    return body.get("screen") == "main"


def _has(song: model.Project, body: dict[str, Any]) -> list[str]:
    """Which of drums, bass, chords and a tune the loop has."""
    kinds = {k for _, k in knowledge._loop(song, body)}
    return [
        g
        for g, some in GROUPS
        if kinds & set(some) or (g == DRUM and any(knowledge._is_drum(k) for k in kinds))
    ]


def _list(some: list[str]) -> str:
    return some[0] if len(some) == 1 else ", ".join(some[:-1]) + " and " + some[-1]


def _where(song: model.Project, body: dict[str, Any]) -> str:
    """One true sentence about what is open."""
    if _main(body):
        n = len(song.sections)
        return (
            f"The main playlist has {n} section{'s'[: n != 1]}"
            if n
            else "The main playlist is open"
            if song.clips
            else "The main playlist is still empty"
        )
    has = _has(song, body)
    if not has:
        return ""
    key = f", in {_key(song.key)}" if song.key else ""
    return f"Your loop has {_list([CALL[g] for g in has])}, at {song.tempo:g} BPM{key}"


def _key(key: str) -> str:
    root, _, scale = key.partition(" ")
    return f"{root} {scale or 'major'}"


# ── what comes next ──────────────────────────────────────────────────────

BASS = {"trap": ("an 808", "add an 808"), "drill": ("a sliding 808", "add an 808"), "amapiano": ("a log drum bass", "add a log drum"), "dnb": ("a Reese bass", "add a reese bass"),
        "house": ("an offbeat bass", "add an offbeat bass")}  # fmt: skip


def _choices(song: model.Project, body: dict[str, Any]) -> list[dict[str, str]]:
    """What a loop like this could have next, the most useful first: id, order, what to say, why."""
    from fruitylang.studio import create

    has, genre = _has(song, body), create.genre_of(song)
    out: list[dict[str, str]] = []

    def one(key: str, label: str, order: str, say: str, why: str) -> None:
        out.append({"id": key, "label": label, "order": order, "say": say, "why": why})

    if not has:
        one(
            "drums",
            "Drums",
            "add drums",
            "Shall I start with drums?",
            "A groove gives everything else something to lean on.",
        )
        one(
            "chords",
            "Chords",
            "write chords",
            "Shall I start with a few chords?",
            "Chords set the mood, and the bass and the melody can follow them.",
        )
        one(
            "hum",
            "Hum it",
            "let me hum the lead",
            "Do you want to hum the tune in your head?",
            "A melody you already have is the best start there is.",
        )
        return out
    if DRUM not in has:
        one(
            "drums",
            "Drums",
            "add drums",
            "It has no drums yet. Shall I add some?",
            "Drums show how fast the rest really is.",
        )
    if "bass" not in has:
        name, order = BASS.get(genre, ("a bass", "add a bass"))
        one(
            "bass",
            f"{name[0].upper()}{name[1:]}",
            order,
            f"The low end is still empty. Shall I add {name}?",
            "The bass ties the drums to the chords.",
        )
    if "chords" not in has:
        one(
            "chords",
            "Chords",
            "add chords",
            "Shall I put some chords under it?",
            "Chords tell the listener how to feel about the rest.",
        )
    if "tune" not in has:
        one(
            "tune",
            "A melody",
            "add a melody",
            "It could use something to hum. Shall I write a melody?",
            "People remember the tune first.",
        )
        one(
            "hum",
            "I'll hum it",
            "let me hum the lead",
            "Or do you want to hum a melody yourself?",
            "Your own idea will fit you better than mine.",
        )
    sections = [j for j in song.jam if song.pattern(j.pattern) is not None]
    if len(has) >= 3 and len(sections) < 2:
        one(
            "section",
            "Next section",
            "now a chorus",
            "This loop is full enough to stand on. Shall I write a chorus from it?",
            "A second part makes a loop into the start of a song.",
        )
    if len(has) >= 2 and "tune" in has:
        one(
            "pump",
            "Pump the bass",
            "sidechain the bass to the kick",
            "Do you want the bass to step back for the kick?",
            "They share the low end, so taking turns makes both clearer.",
        )
    if len(sections) >= 2:
        one(
            "send",
            "Send it",
            "send it",
            "You have more than one section. Shall I put them on the main playlist?",
            "There you arrange and finish the song. Your sections stay here too.",
        )
    if song.clips and len(has) >= 3:
        one(
            "mix",
            "Mix it",
            "mix it",
            "Shall I balance the levels?",
            "It listens to every part and sets how loud each one is. Undo takes it back.",
        )
    one(
        "vary",
        "Another idea",
        "what's missing",
        "Shall I look for something that is still missing?",
        "Small things, such as a riser or a shaker, often finish a loop.",
    )
    return [
        c
        for c in out
        if c["order"].startswith("let me")
        or knowledge._works(cast("Studio", _Only(song)), c["order"], body)
    ] or out[-1:]


class _Only:
    def __init__(self, song: model.Project) -> None:
        self.project = song


def _suggest(studio: Studio, body: dict[str, Any], mem: Mem, before: str = "") -> Reply:
    """The next step, chosen from the song as it is now."""
    if _main(body):
        return _finish(studio, body, mem, before)
    no = _refused(mem)
    some = _choices(studio.project, body)
    left = [c for c in some if c["id"] not in no] or some
    first = left[0]
    text = f"{before} {first['say']}".strip()
    acts = [_order(c["label"], c["order"]) for c in left[:3]]
    keep = {
        "kind": "next",
        "offer": {"say": first["order"]},
        "of": first["id"],
        "why": first["why"],
        "no": no if left is not some else [],
    }
    return _reply(text, keep, acts)


def _finish(studio: Studio, body: dict[str, Any], mem: Mem, before: str) -> Reply:
    """On the main playlist: what nextstep.py sees there."""
    from fruitylang.studio import nextstep

    if not studio.project.clips:
        text = f"{before} The main playlist is still empty. Build a loop first, then send it here.".strip()
        return _reply(text, {"kind": "next"}, [_order("Go to the loop", "now on the loop")])
    no = _refused(mem)
    found = cast("list[dict[str, Any]]", (nextstep.look(studio, {}) or {}).get("steps") or [])
    s = next((s for s in found if s.get("key") not in no and s.get("saw")), None)
    if s is None:
        text = f"{before} Nothing stands out on the main playlist. Listen to it from the start once, and say what bothers you.".strip()
        return _reply(
            text, {"kind": "next", "no": no}, [_order("Play it", "play the main playlist")]
        )
    act = cast("dict[str, Any] | None", s.get("act"))
    fix = act if act and act.get("how") == "fix" else None
    saw = _stop(str(s["saw"]))
    ask = f" I could do this: {_small(_stop(str(fix['label'])))} Shall I?" if fix else ""
    keep: Mem = {"kind": "next", "of": s["key"], "why": str(s.get("why") or ""), "no": no}
    if fix:
        keep["offer"] = {"fix": s["key"], "label": fix["label"]}
    acts = [{"label": fix["label"], "fix": s["key"]}] if fix else []
    return _reply(
        f"{before} {'Next' if before else 'On the main playlist'}: {_small(saw)}{ask}".strip(),
        keep,
        [*acts, _talk("Something else", "something else")],
    )


def _small(text: str) -> str:
    """A sentence that goes on after a colon. "I" and "EQ" stay as they are."""
    return text[0].lower() + text[1:] if text[1:2].islower() or text[:2] == "A " else text


def _stop(text: str) -> str:
    t = text.strip()
    return t if t.endswith((".", "!", "?")) else f"{t}."


# ── examples ─────────────────────────────────────────────────────────────


def _usable(x: Lesson) -> bool:
    return bool(x.groove) or (
        x.use >= 0 and bool(x.key) and all(not p.moves for p in x.takes[x.use].parts)
    )


def _name(x: Lesson) -> str:
    """ "A minor chord. " before what there is to say about it."""
    if x.kind not in PURE or "~" in x.id or x.id.startswith("both-"):
        return ""
    if x.kind == "scale":
        return f"The {x.title}. "
    letter = x.title[1:2] == " "  # "an F sharp minor chord", "an octave"
    return f"A{'n' if x.title[0] in ('AEF' if letter else 'aeio') else ''} {x.title}. "


def _play(x: Lesson, mem: Mem, before: str = "", main: bool = False, brief: bool = False) -> Reply:
    """An example: what it is, then it plays, take by take."""
    say = f"{before} {'' if brief else _name(x) + x.say}".strip()
    keep: Mem = {"kind": "lesson", "topic": x.id, "no": _refused(mem)}
    if not sounding.able():
        return _reply(f"{say} I can't play it here: that needs Windows.".strip(), keep)
    steps = _said(say) if say else []
    plays: list[dict[str, Any]] = []
    for i, t in enumerate(x.takes):
        if t.before and len(x.takes) > 1:
            steps.append({"say": t.before, "aloud": aloud(t.before), "quiet": True})
        steps.append({"play": x.id, "take": i, "label": t.label})
        plays.append({"play": x.id, "take": i, "label": t.label})
    acts: list[dict[str, Any]] = []
    if _usable(x):
        acts.append({"label": "Use it in my loop", "use": x.id})
        keep["offer"] = {"use": x.id}
    if x.why:
        acts.append(_talk("Why?", "why"))
    if lessons.more(x.id):
        acts.append(_talk("Another", "another example"))
    return _reply(say or x.title.capitalize(), keep, acts, steps, plays=plays, title=x.title)


def _here(studio: Studio, x: Lesson, body: dict[str, Any], mem: Mem) -> Reply:
    """ "How do I do that here?": the order that does it, or the example itself."""
    do = [(label, say) for label, say in x.do if knowledge._works(studio, say, body)]
    keep = {**mem, "kind": "lesson", "topic": x.id}
    if do:
        label, say = do[0]
        where = "on the main playlist" if _main(body) else "in your loop"
        return _reply(
            f"Say “{say}”, and I do it {where}. Shall I?",
            {**keep, "offer": {"say": say}},
            [_order(label, say)],
        )
    if _usable(x):
        return _reply(
            f"I can put this one in your loop{', moved into its key' if studio.project.key and not x.groove else ''}. Shall I?",
            {**keep, "offer": {"use": x.id}},
            [{"label": "Use it in my loop", "use": x.id}],
        )
    if x.do:
        return _reply(
            f"You would say “{x.do[0][1]}”. There is nothing here to do it to yet, so let's make that part first.",
            keep,
            [_order("What's missing?", "what's missing")],
        )
    return _reply(
        "There's no single order for that one. Try it by hand in the piano roll or the mixer, and ask me about any step.",
        keep,
        [_order("Open the piano roll", "open the piano roll")],
    )


def use(studio: Studio, body: dict[str, Any]) -> Reply:
    """An example into Create's loop, never onto the main playlist: {"use": id, "pattern"?}."""
    from fruitylang.studio import create, dress, making

    x = lessons.get(str(body.get("use", "")))
    if not _usable(x):
        raise ValueError("That one is only for listening")
    if x.groove:
        got = create.add_groove(studio, {"pattern": body.get("pattern"), "groove": x.groove})
        return {**got, "used": f"“{got['groove']}” is in the loop now"}
    take = x.takes[x.use]
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        create.ours(song)
        pat = create.pattern_of(song, body.get("pattern"), 1)
        fresh = not (pat.rows or pat.notes or pat.roll)
        move, key = _moved(x.key, song.key)
        ends = max(n[0] + n[1] for p in take.parts for n in p.notes) / 4
        bars = next((b for b in (1, 2, 4, 8) if b >= ends - 0.13), 8)
        if fresh:
            pat.bars = bars
        create.tile(pat, bars)
        added: list[dict[str, Any]] = []
        parts: dict[str, list[sounding.Note]] = {}
        for p in take.parts:  # the roots under a chord are for a loop without a bass
            if p.sound not in parts:
                parts[p.sound] = list(p.notes)
            elif "bass" not in _has(song, body):
                parts[p.sound] += p.notes
        step = bars * 16
        for sound, some in parts.items():
            one = len(some) == len({round(n[0], 1) for n in some})
            part = "bass" if max(n[2] for n in some) < 50 else "lead" if one else "chords"
            ch = create.new_part(
                song, part, [], sound if ": " in sound else f"The LangLibrary: {sound}"
            )
            ins = song.rack[ch]
            notes = [
                (round(a * 4, 3) + at, max(0.25, round(b * 4, 3)), k + move, round(v * 127))
                for at in range(0, pat.steps(), step)
                for a, b, k, v in sorted(some)
                if a * 4 < step
            ]
            making.put_notes(pat, ch, notes, False)
            added.append({"part": part, "channel": ch, "name": ins.name, "color": ins.color})
        if not song.key:
            song.key = key
        dress.finish(song, create.genre_of(song))
        studio.put(song.model_dump())
    moved = f", moved to {key}" if move else ""
    return {
        "pattern": pat.id,
        "name": pat.name,
        "bars": pat.bars,
        "added": added,
        "used": f"{x.title.capitalize()} is in the loop now{moved}",
    }


def _moved(own: str, songs: str) -> tuple[int, str]:
    """How far to move an example so that it is in the song's key: as few semitones as possible."""
    if not songs:
        return 0, own
    root, scale = genres.parse_key(own)
    to, theirs = genres.parse_key(songs)

    def bright(s: str | None) -> bool:
        return (s or "major") in ("major", "lydian", "mixolydian")

    if bright(scale) != bright(theirs):  # its relative: the same notes
        to = (to + 3) % 12 if bright(scale) else (to - 3) % 12
    move = (to - root + 6) % 12 - 6
    return move, songs


# ── what was said ────────────────────────────────────────────────────────

_PLEASE = r"(?:(?:ok|okay|so|and|but|well|um|uh|oh|hey|please|now|then) )*"
YES = re.compile(
    rf"{_PLEASE}(?:yes|yeah|yep|yup|sure|ok|okay|alright|all right|please|go ahead|do it|do that|sounds? good|lets do (?:it|that)|of course|why not|absolutely|definitely|i do|yes i do|id like that|i would)(?: (?:please|do it|do that|sure|thanks|thank you|lets do it|go ahead|sounds good|i do|then))*"
)
NO = re.compile(
    rf"{_PLEASE}(?:no|nope|nah|not now|not really|not yet|maybe later|later|skip|skip it|skip that|rather not|i dont want that|dont)(?: (?:thanks|thank you|please|not now|its fine|im good))*|something else|something different|other ideas?|another (?:idea|suggestion)"
)
WHY = re.compile(
    rf"{_PLEASE}(?:why|how come|why is that|why not|why so|why does (?:that|it|this) (?:work|sound (?:good|like that|so good))|whats the reason|how does (?:that|it) work|tell me why|explain(?: that| it| more)?|tell me more|more(?: about (?:that|it))?|go deeper)"
)
SHOW = re.compile(
    rf"{_PLEASE}(?:(?:can you |could you |will you )?(?:show|play|give) (?:it to )?me(?: (?:it|that|one|an example|how (?:that|it) sounds))?|(?:can|could|may) i hear (?:it|that|one|an example)|let me hear(?: (?:it|that|one|an example))?|(?:play|hear) (?:an example|one)|an example|example|for example|demonstrate(?: it)?|i want to hear (?:it|that)|how does (?:that|it) sound|what does (?:that|it) sound like)"
)
AGAIN = re.compile(
    rf"{_PLEASE}(?:(?:play|hear|show me|do) (?:it|that|them) (?:again|once more|one more time)|again|once more|one more time|replay(?: (?:it|that))?|let me hear (?:it|that) again|play (?:it|that))"
)
ANOTHER = re.compile(
    rf"{_PLEASE}(?:(?:show me |play me |play |give me |can i hear |let me hear )?(?:another|one more|more|a different|a second|other)(?: (?:one|example|examples|version|way|beat|chord|sound|pattern))?|next (?:one|example)|something else like (?:it|that))"
)
HERE = re.compile(
    rf"{_PLEASE}(?:how (?:do|can|would) (?:i|you|we) (?:do|make|get|use|add) (?:that|this|it|one)(?: here| in (?:my|the|this) (?:song|loop|beat)| in fruity ?lang)?|(?:can|could) (?:you|i|we) (?:do|use|have|get) (?:that|this|it) (?:here|in (?:my|the|this) (?:song|loop|beat))|how do i do that)"
)
USE = re.compile(
    rf"{_PLEASE}(?:(?:use|take|keep|add|put|i want|ill take|id like|give me) (?:it|that|this|that one|this one)(?: please)?(?: (?:in|to|into) (?:my|the|this) (?:loop|song|beat))?(?: please)?|put (?:it|that) in)"
)
NEXT = re.compile(
    rf"{_PLEASE}(?:next|whats next|what now|now what|what (?:should|could|can|do) (?:i|we) do(?: next| now)?|what comes next|go on|continue|carry on|and now|im stuck|i am stuck|i dont know(?: what to do)?|no idea|what do you (?:suggest|think)|what would you do|guide me|help me(?: (?:to )?(?:build|make|write|finish|start) (?:a|my|the|this) (?:song|beat|track|loop))?|help|suggest something|where (?:do|should) (?:i|we) start|how do (?:i|we) start(?: a (?:song|beat))?|(?:how (?:do|can) (?:i|you|we) )(?:make|build|write|create|start) (?:a|my|my own|my first) (?:song|beat|track|loop)|start over with me)"
)
HELLO = re.compile(
    r"(?:hey |hi |oh )?(?:hi|hello|hey|good (?:morning|afternoon|evening)|greetings|howdy)(?: (?:there|create|flang|fruity ?lang|computer))*(?: how are you)?|how are you|you there"
)
THANKS = re.compile(
    r"(?:ok |okay |oh |great |cool |nice )*(?:thanks|thank you|thx|cheers|much appreciated)(?: (?:so much|very much|a lot|you|create|mate|that helps|for (?:that|your help|the help)))*"
)
BYE = re.compile(
    r"(?:ok |okay )*(?:bye|goodbye|good night|see you|see ya|im done(?: for today)?|thats (?:all|it)(?: for today)?)(?: create| later)?"
)
WHO = re.compile(
    r"(?:who|what) are you|whats your name|are you (?:a |an )?(?:real|human|robot|ai|person|computer|claude)(?: person)?|what is your name|are you real"
)
REPEAT = re.compile(
    rf"{_PLEASE}(?:say (?:that|it) again|repeat (?:that|it)|repeat|what did you say|pardon|come again|sorry what|i didnt (?:hear|catch|get) that)(?: please)?"
)
RATE = re.compile(
    r"(?:please |can you |could you )*(?:speak|talk)(?: a (?:bit|little))?(?: more)? (slow|slower|slowly|fast|faster|quicker|quickly)(?: please)?|(?:you )?(?:speak|talk|are speaking|are talking|youre talking|youre speaking) too (fast|slow)(?:ly)?"
)
HUSH = re.compile(
    r"(?:please |ok |okay )*(?:stop (?:talking|speaking)|be quiet|shut up|shush|shh+|quiet|silence|hush|dont (?:talk|speak)|no (?:more )?(?:talking|speaking)|(?:turn|switch) off (?:your |the )?(?:voice|speak|talking|speech)|(?:turn|switch) (?:your |the )?(?:voice|speak|speech) off|speak off|voice off|mute yourself)(?: please)?"
)

_ASK = r"(?:(?:can|could|will|would) you )?(?:please )?(?:tell me |explain |show me |teach me )?"
_COMPARE = [
    re.compile(rf"^{_ASK}(?:whats |what is |what are |play me |hear |let me hear )?(?:the )?(?:differences? between|difference of) (.+?) (?:and|vs|versus|or) (.+)$"),
    re.compile(r"^how (?:do|does|is|are) (.+?) (?:differ|different) from (.+)$"),
    re.compile(rf"^{_ASK}(?:compare|contrast) (.+?) (?:and|with|to|vs|versus|against) (.+)$"),
    re.compile(rf"^{_ASK}(.+?) (?:vs|versus|compared to|compared with|against) (.+)$"),
]  # fmt: skip
_SOUNDS = re.compile(
    rf"^{_ASK}(?:(?:what|how) (?:does|do|would|will|did) (?P<what>.+?) (?:(?:sound|sound like|do)(?: (?:to|on|with) (?:(?:a|an|the|my) )?(?P<on>.+))?)|(?:what|how) (?P<what2>.+?) (?:sounds?|sounds? like|does)(?: (?:to|on|with) (?:(?:a|an|the|my) )?(?P<on2>.+))?|whats (?:the sound of )?(?P<what3>.+?) sound like)$"
)
_EXAMPLE = re.compile(
    rf"^{_ASK}(?:play|show|give|let|hear|demonstrate|i want to hear|i would like to hear|id like to hear|can i hear|may i hear)(?: me| us)?(?: hear)? (?:what )?(?:(?:an? |some )?(?:example|examples|sample|the sound|demo|demonstration)s? (?:of|for|with) )?(.+?)(?: (?:sounds?|sounds like|is))?(?: please)?$"
)
_LISTEN = re.compile(
    r"\b(?:hear|example|examples|demo|demonstrate|demonstration|the sound of|sounds?)\b"
)
_WHAT = re.compile(
    rf"^{_ASK}(?:whats|what is|what are|whats an?|explain|define|describe|tell me about|teach me(?: about)?|talk about)(?: an?| the)? (.+?)(?: (?:mean|means|exactly|in music|please))*$"
)
_OF_MINE = re.compile(r"\b(?:my|the|this|it|that|here)\b")
PURE = {"interval", "chord", "scale"}


def _lesson(t: str, orders: list[Any]) -> Lesson | None:
    """The example those words ask for."""
    for ask in _COMPARE:
        m = ask.match(t)
        if m and m[1] and m[2]:
            both = lessons.compared(m[1], m[2])
            if both and both.kind == "compare" and knowledge.best(t)[1] >= knowledge.SURE:
                a, b = (lessons.get(k).kind for k in both.id.split("+"))
                both = both if a == b else None  # "a verse and a chorus" isn't about the effect
            if both:
                return both
    m = _SOUNDS.match(t)
    if m:
        what = m["what"] or m["what2"] or m["what3"]
        on = m["on"] or m["on2"] or ""
        x, fit = lessons.find(f"{what} {on}".strip())
        if x and fit >= lessons.SURE and not re.search(r"\b(?:my|this|it|that)\b", what):
            return x
    m = _EXAMPLE.match(t)
    if m:
        x, fit = lessons.find(m[1])
        # "play me a blues progression" is to hear it, "give me one" is to have it
        hear = x is not None and (
            x.kind in PURE or (x.kind == "progression" and re.search(r"\b(?:play|show|hear)\b", t))
        )
        if (
            x
            and fit >= lessons.SURE
            and not _OF_MINE.search(m[1])
            and (_LISTEN.search(t) or hear or not orders)
        ):
            return x
    m = _WHAT.match(t)
    if m:
        x, fit = lessons.find(m[1])
        if (
            x
            and fit >= 0.8
            and not re.search(
                r"\b(?:my|this|it|here|bpm|tempo|best|used|history|first|invented)\b", m[1]
            )
        ):
            return x
    if not orders and not knowledge.shaped(t):
        x, fit = lessons.find(t)
        if x and fit >= 0.99:
            return x
    return None


def _plugin(t: str) -> dict[str, Any] | None:
    """A plugin of FruityLang's own that is asked about."""
    m = re.match(
        rf"^{_ASK}(?:what (?:is|does)|whats|tell me about|explain|describe|what kind of plugin is|how does|how do i use|show me|play me|let me hear)(?: the)? (.+?)(?: (?:do|does|for|like|sound|sound like|sounds like|work|plugin|again|here))*$",
        t,
    )
    said = re.sub(r"[^a-z0-9]", "", m[1].removesuffix(" plugin")) if m else ""
    for p in suite.plugins():
        name = re.sub(r"[^a-z0-9]", "", p["name"].lower())
        if said and said in (name, name.removeprefix("the"), p["id"]):
            return p
    return None


def _about(p: dict[str, Any], mem: Mem) -> Reply:
    what = str(p["tag"]).split("|")[-1].lower()
    kind = "effect" if p["kind"] == "effect" else "instrument"
    what = {
        "synth": "instrument",
        "drum": "drum machine",
        "dynamics": "dynamics effect",
        "time": "effect that plays with time",
        "recorder": "recorder",
    }.get(what, f"{what} {kind}")
    some = [s["name"] for s in p["presets"]]
    picks = list(dict.fromkeys((some[0], some[len(some) // 3], some[2 * len(some) // 3])))
    a = "an" if what[0] in "aeio" else "a"
    known = {g.name.lower() for g in genres.BY_ID.values()}
    genre = f", made for {p['genre'].lower()}" if p["genre"].lower() in known else ""
    first = f"{p['name']} is {a} {what} of FruityLang's own{genre}. {_stop(p['line'])}"
    text = f"{first} It has {len(some)} sound{'s' * (len(some) > 1)}, such as {_list(picks)}."
    acts = [_order("Show the plugins", "open the plugins")]
    keep: Mem = {"kind": "plugin", "no": _refused(mem)}
    if p["id"] != "takeone" and sounding.able():
        keep |= {"topic": f"plugin:{p['id']}", "offer": {"lesson": f"plugin:{p['id']}"}}
        return _reply(f"{text} Want to hear it?", keep, [_talk("Hear it", "yes"), *acts])
    return _reply(text, keep, acts)


# moods, for somebody who only knows how it should feel: (words, order, what to say)
MOODS: list[tuple[str, str, str]] = [
    (r"sad|melancholic|heartbroken|crying|depressed|lonely|emotional", "sad chords", "Sad it is. Slow minor chords are a good place to begin"),
    (r"happy|joyful|cheerful|uplifting|fun|summer|sunny", "happy chords", "Happy, then. Bright major chords will set the tone"),
    (r"dark|scary|evil|creepy|horror|angry|aggressive", "dark chords", "Dark. Low minor chords first, then something heavy under them"),
    (r"chill|calm|relax(?:ing|ed)?|peaceful|sleep|study|soft|cozy", "a lofi beat", "Calm. A soft lo-fi beat gives you something to float on"),
    (r"dreamy|space|floating|ambient|ethereal", "a dreamy pad", "Dreamy. Let's start with one wide pad and take our time"),
    (r"epic|cinematic|film|movie|trailer|orchestral", "a cinematic beat", "Big, then. Low war drums first, strings after that"),
    (r"energetic|party|dance|club|hype|gym|workout", "a house beat", "Something to move to. Four on the floor never fails here"),
    (r"romantic|love|wedding|sexy|smooth", "smooth r&b chords", "Smooth. Rich seventh chords say most of it already"),
]  # fmt: skip
_WISH = re.compile(
    r"\b(?:i (?:want|would like|wanna|need|feel(?: like)?|am|like)|id like|im(?: feeling)?|help me|lets|we (?:want|could)|something|make|for (?:a|my))\b"
)


def _wish(t: str, studio: Studio, body: dict[str, Any], mem: Mem) -> Reply | None:
    """ "I want to make a sad song", "it's for a film": a first step for it, offered."""
    if not _WISH.search(t) and len(t.split()) > 3:
        return None
    for ask, order, say in MOODS:
        if re.search(rf"\b(?:{ask})\b", t):
            where = " That goes in Create's loop, not on the main playlist." if _main(body) else ""
            keep: Mem = {
                "kind": "next",
                "offer": {"say": order},
                "of": "mood",
                "why": "A first sound that has the right mood pulls everything after it the same way.",
                "no": _refused(mem),
            }
            return _reply(
                f"{say}. Shall I?{where}",
                keep,
                [_order("Yes, do it", order), _talk("Something else", "something else")],
            )
    return None


def talk(studio: Studio, body: dict[str, Any]) -> Reply:
    """One turn. {"do": "hello"} | {"do": "say", "text", "always"?: answer, never "pass"} | {"do": "did",
    "text", "what": [orders' kinds], "said": the caption, "bad"?} | {"do": "use", "use": id} |
    {"do": "aloud", "text"}: how to say it | {"do": "duck", "to": 0 to 1}, with where the page is
    ("screen", "pattern", "kinds") and "mem" of the turn before. The reply:
    {"text", "script": [{"say", "aloud"} | {"play": id, "take", "label"}], "acts": [{"label", "say" |
    "talk" | "use" | "fix"}], "plays"?, "mem"}, or {"pass": true} for an order."""
    mem = cast("Mem", body.get("mem")) if isinstance(body.get("mem"), dict) else {}
    does: dict[str, Callable[[], Reply]] = {
        "hello": lambda: _hello(studio, body),
        "did": lambda: _did(studio, body, mem),
        "use": lambda: _used(studio, body, mem),
        "fix": lambda: _fixed(studio, body, mem),
        "say": lambda: _say(studio, body, mem),
        "aloud": lambda: _reply(str(body.get("text", ""))[:1200], mem),
        "duck": lambda: duck(float(body.get("to", 1))),
    }
    do = does.get(str(body.get("do", "say")))
    if do is None:
        raise ValueError("I don't know that kind of turn")
    at = "main" if _main(body) else "loop"
    if mem.get("at") not in (
        None,
        at,
    ):  # the other screen is open now: "yes" was meant for the first
        mem = {k: v for k, v in mem.items() if k != "offer" or "lesson" in (v or {})}
    out = do()
    if "mem" in out:
        out["mem"] = {**out["mem"], "at": "loop" if out.get("made") else at}
    return out


def _warm() -> None:
    """What the first question needs, while the greeting is being said."""
    lessons.find("warm up")
    lessons.by_fact()
    knowledge.best("warm up")


class _Duck:
    """The music steps back while something is said, and always comes up again."""

    FULL, BACK = 0.9, 12.0  # the player's own level (host.cpp); seconds until it returns by itself

    def __init__(self) -> None:
        self.now, self.turn, self.lock = 1.0, 0, threading.Lock()

    def loud(self, level: float) -> None:
        suite.dll().lang_loud(self.FULL * level)

    def to(self, level: float) -> None:
        with self.lock:
            self.turn += 1
            turn = self.turn
        threading.Thread(
            target=self._go, args=(level, turn), name="fruity-duck", daemon=True
        ).start()

    def _go(self, level: float, turn: int) -> None:
        self._slide(level, turn)
        if level < 1:
            time.sleep(self.BACK)
            self._slide(1.0, turn)

    def _slide(self, level: float, turn: int) -> None:
        start = self.now
        for i in range(1, 13):
            with self.lock:
                if turn != self.turn:
                    return
                self.now = start + (level - start) * i / 12
                self.loud(self.now)
            time.sleep(0.012)


_duck = _Duck()


def duck(to: float) -> Reply:
    if suite.dll() is not None and os.environ.get("FRUITY_SOUND") != "silent":
        _duck.to(max(0.0, min(1.0, to if to == to else 1.0)))
    return {}


def _hello(studio: Studio, body: dict[str, Any]) -> Reply:
    threading.Thread(target=_warm, name="fruity-talk", daemon=True).start()
    where = _where(studio.project, body)
    if where and not _main(body):
        return _suggest(studio, body, {}, f"Hello. {where}.")
    if _main(body):
        return _reply(
            f"Hello. {where}. Ask me what is missing, or tell me what to change.",
            {"kind": "hello"},
            [_talk("What's missing?", "what should I do next")],
        )
    text = "Hello, I'm Create. What would you like to make? Name a genre or a mood, or ask me anything about music."
    return _reply(
        text,
        {"kind": "hello"},
        [
            _order("A house beat", "a house beat"),
            _talk("Something sad", "I want to make a sad song"),
            _talk("Help me start", "help me"),
        ],
    )


# orders that build the song: after them a next step makes sense
BUILDS = {"add", "whole", "section", "send", "groove", "become", "vary", "hum"}
_AS_IS = {
    "play",
    "playall",
    "stop",
    "screen",
    "view",
    "app",
    "ask",
    "help",
    "facts",
    "nice",
    "none",
    "look",
    "sounds",
    "teach",
    "voice",
    "playin",
    "again",
    "undo",
    "redo",
    "goto",
}


def _did(studio: Studio, body: dict[str, Any], mem: Mem) -> Reply:
    """After an order: what the page says it did, in its own words, and the next step."""
    what = [str(w) for w in cast("list[Any]", body.get("what") or [])]
    said = str(body.get("said", "")).strip()[:300]
    if body.get("bad"):
        return _reply(_stop(said) if said else "That didn't work.", {"kind": "did"})
    if not said or all(w in _AS_IS for w in what):
        return {
            "text": "",
            "script": [],
            "acts": [],
            "mem": {"kind": "did", "no": _refused(mem)},
        }
    done = _stop(said)
    if BUILDS & set(what) and body.get("guide", True) and not _main(body):
        nxt = _suggest(studio, body, {"no": _refused(mem)})
        n = int(mem.get("n") or 0) + 1  # not after every single one: it is your song
        if n % 3 != 2:
            nxt["mem"]["n"] = n
            nxt["script"] = [*_said(done), *nxt["script"]]
            return {**nxt, "hint": nxt["text"]}
        return _reply(done, {"kind": "did", "no": _refused(mem), "n": n})
    return _reply(done, {"kind": "did", "no": _refused(mem), "n": mem.get("n") or 0})


def _used(studio: Studio, body: dict[str, Any], mem: Mem) -> Reply:
    got = use(studio, body)
    after = {**body, "pattern": got["pattern"], "screen": "loop"}
    where = " That is Create's loop. The main playlist is as it was." if _main(body) else ""
    out = _suggest(studio, after, {"no": _refused(mem)}, f"{got['used']}.{where}")
    return {**out, "made": {k: v for k, v in got.items() if k != "used"}}


def _fixed(studio: Studio, body: dict[str, Any], mem: Mem) -> Reply:
    from fruitylang.studio import nextstep

    if not _main(body):
        raise ValueError("That was about the main playlist. Nothing was changed")
    nextstep.look(studio, {"fix": str(body.get("fix", ""))})
    out = _finish(
        studio,
        body,
        {"no": _refused(mem)},
        "Done, on the main playlist.",
    )
    return {**out, "changed": True}


def _say(studio: Studio, body: dict[str, Any], mem: Mem) -> Reply:
    from fruitylang.studio import create

    raw = " ".join(str(body.get("text", "")).split())[:400]
    t = " ".join(create.words(raw))
    on, topic = mem.get("kind"), str(mem.get("topic") or "")
    offer = cast("dict[str, Any]", mem.get("offer") or {})
    keep = {**mem, "offer": None}
    if REPEAT.fullmatch(t):
        return {"text": "", "script": [], "acts": [], "mem": mem, "repeat": True}
    m = RATE.fullmatch(t)
    if m:
        slower = (m[1] or "").startswith("slow") or m[2] == "fast"
        return _reply(
            "Slower, then." if slower else "A bit faster, then.", mem, rate=-1 if slower else 1
        )
    if HUSH.fullmatch(t):
        return {
            "text": "Quiet now. Press Speak when you want me back",
            "script": [],
            "acts": [],
            "mem": {},
            "off": True,
        }
    if offer and YES.fullmatch(t):
        if offer.get("say"):
            return {
                "pass": True,
                "text": offer["say"],
                "instead": True,
                "mem": {"no": _refused(mem), "n": 0},
            }
        if offer.get("lesson"):
            return _play(lessons.get(str(offer["lesson"])), mem, brief=on == "plugin")
        if offer.get("use"):
            return _used(studio, {**body, "use": offer["use"]}, mem)
        if offer.get("fix"):
            return _fixed(
                studio, {**body, "fix": offer["fix"], "label": offer.get("label", "")}, mem
            )
    if YES.fullmatch(t) and t not in ("ok", "okay", "alright", "all right"):
        return _reply(
            "Yes to what? Tell me what you would like, or ask me what comes next.",
            keep,
            [_talk("What's next?", "what's next")],
        )
    if on == "next" and NO.fullmatch(t):
        no = [*_refused(mem), str(mem.get("of", ""))]
        return _suggest(studio, body, {"no": no}, "Fine.")
    if offer and NO.fullmatch(t):
        return _reply("All right. What would you like instead?", {**keep, "kind": "hello"})
    if on in ("lesson", "plugin", "fact", "next", "played"):
        got = _follow(studio, t, body, mem, topic)
        if got:
            return got
    if NEXT.fullmatch(t):
        return _suggest(
            studio,
            body,
            mem,
            "" if _where(studio.project, body) else "Let's build one step by step.",
        )
    if HELLO.fullmatch(t):
        return _hello(studio, body)
    if THANKS.fullmatch(t):
        return _reply("You're welcome.", mem)
    if BYE.fullmatch(t):
        return _reply("Goodbye. Your song is saved as you go.", {})
    if WHO.fullmatch(t):
        return _reply(
            "I'm Create, the part of FruityLang you can talk to. I'm a program, not a person. What I know about music is written down on this computer, and I work without the internet.",
            {"kind": "hello"},
        )
    p = _plugin(t)
    if p:
        return (
            _about(p, mem)
            if not re.match(r"^(?:play|let|show)\b", t) or p["id"] == "takeone"
            else _play(lessons.get(f"plugin:{p['id']}"), mem)
        )
    orders = knowledge._orders(t, _main(body))
    asks = knowledge.heard(t) or {}
    if (
        knowledge.pieces(t) and orders and asks.get("what") != "know"
    ):  # an order and a question in one breath
        return {"pass": True, "mem": keep}
    # "F#m7" and "R&B" lose their signs in `t`
    x = _lesson(t, orders) or _lesson(re.sub(r"[^a-z0-9#& ]", "", raw.lower()), orders)
    if x:
        return _play(x, mem)
    if (
        asks.get("what") == "know"
        or body.get("always")
        or (knowledge.shaped(t) and not orders and not asks)
    ):
        return _answer(studio, body, mem)
    if orders or asks:
        return {"pass": True, "mem": keep}
    return _wish(t, studio, body, mem) or {"pass": True, "mem": keep}


def _follow(studio: Studio, t: str, body: dict[str, Any], mem: Mem, topic: str) -> Reply | None:
    """ "Why?", "show me", "another example", "how do I do that here": about what was said last."""
    x = _known(topic)
    if WHY.fullmatch(t):
        why = str(mem.get("why") or "") or (x.why if x else "")
        fact = next((f for f in knowledge.facts() if x and f.name == x.fact), None)
        deep = t.startswith(("tell me more", "more", "go deeper", "explain"))
        if fact and (deep or not why):
            return _reply(fact.text, {**mem, "why": ""}, _does(studio, fact.does, body))
        if why:
            acts = _does(studio, fact.does, body) if fact else []
            return _reply(why, {**mem, "why": ""}, acts)
        return _reply(
            "I only know that it is so, not a better reason. Trust your ears on this one.",
            mem,
            _claude(str(mem.get("asked") or "")),
        )
    if x is None:
        return None
    if HERE.fullmatch(t):
        return _here(studio, x, body, mem)
    if USE.fullmatch(t) and _usable(x):
        return _used(studio, {**body, "use": x.id}, mem)
    if ANOTHER.fullmatch(t):
        new = lessons.more(x.id)
        return (
            _play(new, mem)
            if new
            else _reply("That is the only one I have of it. Ask me for something close to it.", mem)
        )
    if SHOW.fullmatch(t):
        return _play(x, mem, brief=mem.get("kind") == "lesson")
    if AGAIN.fullmatch(t):
        return _play(x, mem, brief=True)
    return None


def _known(key: str) -> Lesson | None:
    try:
        return lessons.get(key) if key else None
    except ValueError:
        return None


def _does(
    studio: Studio, does: tuple[tuple[str, str], ...], body: dict[str, Any]
) -> list[dict[str, Any]]:
    return [_order(a, b) for a, b in does if knowledge._works(studio, b, body)]


def _claude(asked: str) -> list[dict[str, Any]]:
    """A button for Claude, only when it is on this computer. Nothing is sent before it is pressed."""
    from fruitylang.setup.locate import claude_cli

    return [{"label": "Ask Claude", "claude": asked}] if asked and claude_cli() else []


# "how do I record my voice" asks where the button is, before it asks for good advice
_IN_APP = [
    (re.compile(rf"\b(?:how|where)\b.*\b{ask}\b"), fact)
    for ask, fact in (
        (r"record(?: (?:my|a|the))?(?: (?:voice|vocals?|singing|guitar|microphone|mic))?", "app-record"), (r"(?:hum|sing)(?: .*)?(?:in|here|melody|tune)", "app-humming"), (r"automate", "app-automation"),
        (r"(?:change|set|switch) (?:the |my )?(?:key|tempo|bpm)", "app-tempo-key"), (r"(?:use|load|add|install|open) (?:a |my |an? |other )?(?:vsts?|plugins?)", "app-vst"), (r"(?:save|open) (?:a|my|the|this)? ?(?:song|project)", "app-save"),
        (r"(?:arrange|turn (?:my|this|the|a) loop into)", "app-arrange"), (r"(?:change|swap|pick|choose) (?:the |my |a )?(?:sound|preset|instrument)", "app-presets"),
    )
]  # fmt: skip


def _answer(studio: Studio, body: dict[str, Any], mem: Mem) -> Reply:
    """A question about music or about FruityLang: the fact, and something to hear if there is."""
    raw = " ".join(str(body.get("text", "")).split())[:400]
    r: Reply = knowledge.answer(studio, body)
    name = next((f for ask, f in _IN_APP if ask.search(raw.lower())), "")
    mine = next((f for f in knowledge.facts() if f.name == name and f.name != r.get("id")), None)
    if mine:
        r = {"sure": True, "id": mine.name, "text": mine.text, "do": _does(studio, mine.does, body)}
    no = _refused(mem)
    if not r["sure"]:
        acts = _claude(raw)
        text = "I don't know that one, and I won't guess."
        text += (
            " Claude may know: press the button and I'll ask."
            if acts
            else " Try it in other words, or ask me something close to it."
        )
        return _reply(
            text,
            {"kind": "fact", "asked": raw, "no": no},
            acts or [_talk(q, q) for q in r["ask"][:2]],
        )
    key = lessons.by_fact().get(str(r.get("id", "")))
    if not key and not str(r.get("id", "")).startswith("app-"):
        x, fit = lessons.find(raw)
        key = x.id if x and fit >= lessons.SURE else ""
    keep: Mem = {"kind": "fact", "asked": raw, "no": no}
    acts = [_order(d["label"], d["say"]) for d in r["do"][:2]]
    text = str(r["text"])
    here = r.get("here")
    if here:
        text += f" Here: {_stop(here['saw'])}"
    if key and sounding.able():
        keep |= {"topic": key, "offer": {"lesson": key}}
        return _reply(
            f"{text} Want to hear it?",
            keep,
            [_talk("Hear it", "yes"), *acts],
            **({"here": here} if here else {}),
        )
    if r["do"]:
        keep["offer"] = {"say": r["do"][0]["say"]}
    return _reply(text, keep, acts, **({"here": here} if here else {}))


def sound(key: str, take: int) -> bytes:
    """An example as a WAV file."""
    x = lessons.get(key[:80])
    if not 0 <= take < len(x.takes):
        raise ValueError("There's no such example")
    return sounding.files(x.id, x.takes, x.together)[take]
