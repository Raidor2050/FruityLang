# ruff: noqa: E501
"""Many things asked for in one breath, and who each of them is about.

`create.parse` knows one request. This is what is around it: where one request ends when nobody says
"and" ("add a bass make it darker mute the hats"), what "it" and "them" are, parts that share an
order ("make the bass and the lead darker"), "everything except the drums", orders for later ("in
four bars drop the drums", "mute the hats for two bars"), a tempo or a key said in passing, and
words that are about the app and not the music: which screen, the background, the presets. You can
teach it words of your own too: "when I say lights out, mute the drums and muffle the chords"."""

from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from typing import Any, cast

from fruitylang.paths import fruity_home
from fruitylang.studio import create, knowledge, looks, mainsay, pitching, spoken, voices, writes

Command = create.Command
_POLITE = re.compile(
    r"^(?:(?:ok|okay|alright|please|can you|could you|and|then|also|just|hey|so|um|uh|now|lets|let us|"
    r"i want to|i wanna|we should|id like to) )+"
)
# what can be asked of "it", "them", or of several parts at once
CARRY = {"fx", "dry", "louder", "quieter", "pan", "level", "mute", "unmute", "solo", "octave", "sound",
         "short", "long", "broken", "strum", "sevenths", "harmony", "layer", "reverse", "transpose",
         "quick", "slow", "human", "swing", "tight", "remove", "busier", "simpler", "roll", "lock",
         "become", "vary", "tune", "thin"}  # fmt: skip
HOLDS = {"mute": "unmute", "solo": "unmute", "unmute": "mute", "fx": "fx", "louder": "quieter",
         "quieter": "louder", "octave": "octave"}  # fmt: skip  # what ends it, after "for 4 bars"
NOT_LATER = {"voice", "bars", "playin", "none", "help", "ask", "main", "sections", "teach", "whole"}
_IT = re.compile(r"\b(it|its|that|them|those|these|both|this)\b")
_BUT = re.compile(
    r"\b(everything|everybody|all|all of it|all of them|the rest)( else)? (?:except(?: for)?|but(?: not)?|apart from|"
    r"besides|other than|without) ((?:(?:the|my|and|or) )*[a-z0-9 ]+?)(?= (?:is|a bit|a little|a lot|much|way|louder|quieter|"
    r"darker|brighter|softer|warmer|wider|busier|simpler|up|down|by|with|to|into|in|for|swing|reversed?|backwards)\b|$)"
)
_STRONG = {"add", "make", "give", "remove", "mute", "unmute", "solo", "turn", "play", "pan", "undo",
           "change", "put", "bring", "send", "create", "set", "replace", "swap", "delete", "show",
           "open", "distort", "quantize", "move"}  # fmt: skip
_JOINS = {"to", "and", "me", "let", "lets", "i", "you", "can", "could", "please", "dont", "cant", "wont", "the", "a",
          "an", "or", "not", "just", "then", "now", "well", "ill", "we", "it", "that", "wanna", "drum", "chord", "say",
          "guitar", "sax", "piano", "lead", "of", "with", "but", "also", "synth", "my", "some", "hey"}  # fmt: skip
_BARS = r"(a|one|two|three|four|five|six|seven|eight|twelve|sixteen|\d{1,2}) (?:more )?bars?"

_NUMBER = rf"(?:(?:\d{{2,3}}|and|a|hundred|{'|'.join([*create.NUMBERS, *create.TENS])}) )+"

VIEWS = {
    "mixer": "mixer", "mixing desk": "mixer", "piano roll": "roll", "note editor": "roll", "channel rack": "rack",
    "rack": "rack", "plugins": "plugins", "plugin list": "plugins", "vsts": "plugins", "effects list": "plugins",
    "record tab": "record", "recorder": "record", "dj tab": "dj", "dj decks": "dj", "decks": "dj", "mix tab": "dj",
    "dj mode": "dj", "3d tab": "space", "3d view": "space", "3d playlist": "space", "playlist tab": "playlist",
    "make tab": "make", "guide": "make", "guided tour": "make", "questions": "make",
}  # fmt: skip


# ── words of your own ────────────────────────────────────────────────────


def _book() -> Any:
    return fruity_home() / "create-words.json"


def taught() -> dict[str, str]:
    """What you taught it: your words -> what they ask for."""
    try:
        got = json.loads(_book().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return (
        {str(k): str(v) for k, v in cast("dict[Any, Any]", got).items()}
        if isinstance(got, dict)
        else {}
    )


def teach(say: str, do: str) -> dict[str, str]:
    """Your words for something; an empty `do` forgets them."""
    say = " ".join(create.words(say))
    book = taught()
    if do.strip():
        if not say or len(say) > 60:
            raise ValueError("Say it as: when I say lights out, mute the drums")
        if not parse_all(do):
            raise ValueError(f"“{do}” isn't something I can do yet")
        book[say] = " ".join(create.words(do))[:300]
        while len(book) > 200:
            book.pop(next(iter(book)))
    else:
        if say not in book:
            raise ValueError(f"I don't know “{say}”")
        book.pop(say)
    _book().parent.mkdir(parents=True, exist_ok=True)
    _book().write_text(json.dumps(book, indent=1, ensure_ascii=False), encoding="utf-8")
    return book


def _teaching(t: str) -> Command | None:
    m = re.match(r"(?:ok |okay |now |so |and )*(?:when|whenever|if|every time) i say (.+)$", t)
    if m:
        rest = m[1].split()
        for i in range(1, min(7, len(rest))):  # the words end where the orders begin
            order = re.sub(r"^(?:then|you|do|please|i want you to|it means|that means) ", "",
                           " ".join(rest[i:]))  # fmt: skip
            first = order.split()[0] if order else ""
            asked = (
                _run(order, "", False, "")
                if first in _STRONG
                or create.VERBS.match(order)
                or sung(re.split(r" (?:and|then) ", order)[0])
                else []
            )
            if asked and all(c.do != "none" for c, _ in asked):
                return Command("teach", text=t, plan={"say": " ".join(rest[:i]), "do": order})
        return Command("ask", text=t, what="Say it as: when I say lights out, mute the drums")
    m = re.fullmatch(r"(?:forget|unlearn) (?:the words |what )?(.+?)(?: means)?", t)
    if m and m[1] in taught():
        return Command("teach", text=t, plan={"say": m[1], "do": ""})
    if re.fullmatch(
        r"what (?:did i teach you|have i taught you|are my (?:own )?(?:words|commands))", t
    ):
        return Command("teach", text=t, plan={"list": True})
    return None


# ── a sound made to order ────────────────────────────────────────────────

_NEW = (r"(?:design|craft|create|build|invent|generate|synthesi[sz]e|sculpt|forge|cook up|come up with|"
        r"make me|make up|make|give me|i want|i need|i imagine|i am after|get me)")  # fmt: skip
_THING = r"(?:sound|preset|patch|tone|timbre|voice)"


def _mine(t: str) -> Command | None:
    """One of the sounds you kept, by the name it has on your shelf."""
    from fruitylang.studio import mysounds

    s = _POLITE.sub("", t)
    if re.fullmatch(
        r"(?:(?:show|list|open|play|what are|browse)(?: me)? )?(?:all )?my (?:own |saved |kept )?(?:sounds|presets|patches)",
        s,
    ):
        return Command("mine", text=t)
    asked = re.match(r"(?:use|try|load|give me|put|play|add|i want|switch|change|set|make) ", s)
    if not asked and len(s.split()) > 5:
        return None
    one = mysounds.by_name(s)
    if one is None:
        return None
    left = " ".join(s.replace(str(one["name"]).lower(), " ").split())
    part = create.part_said(left)[0]
    return Command("mine", part=part, parts=(part,) if part else (), text=t, what=one["id"],
                   plan={"name": one["name"], "part": one["part"]})  # fmt: skip


def crafts(t: str) -> Command | None:
    """ "Make me a dark rough bass sound", "the lead should sound like a chainsaw": a new sound, from
    what the words say about it (crafting.py)."""
    from fruitylang.studio import crafting

    m = re.fullmatch(r"(?:craft ([a-z0-9 ]+?)|turn) sound((?: [a-z]+)+)", t)
    if m and all(w in crafting.HOW for w in m[2].split()):  # as the language model says it
        part = create.part_said(m[1])[0] if m[1] else ""
        return Command("craft", part=part, parts=(part,) if part else (), text=t,
                       plan={"traits": {w: 1.0 for w in m[2].split()}, "more": not m[1]})  # fmt: skip
    s = _POLITE.sub("", t)
    likeness = re.search(rf"\bsounds? (?:just |more |exactly |a bit |kind of )?like (?!(?:it|its|that|this|he|she|they)\b)|{_THING} like (?:a|an|the) ", s)  # fmt: skip
    made = re.match(rf"{_NEW} (?:me |us )?(?:a |an |some |another )?(?:(?:brand )?(?:new|unique|custom|own|original) )?"
                    rf".*\b{_THING}\b", s)  # fmt: skip
    loud = re.match(r"(?:design|craft|create|build|invent|generate|synthesi[sz]e|sculpt|forge)\b|.*\b(?:new|unique|custom|original) \w+", s)  # fmt: skip
    if not (likeness or (made and (loud or re.match(r"(?:make|give) me|make (?:a|an)\b|come up|cook up|i (?:want|need|imagine)", s)))):  # fmt: skip
        return None
    if re.search(
        r"\b(?:another|different|other|next|previous|better|nicer|cooler) (?:\w+ )?(?:sound|preset|patch)\b",
        s,
    ):
        return None  # that is one from the shelf
    before, *after = re.split(r"\blike (?:a |an |the )?", s, maxsplit=1)
    if after and not loud and create.part_said(after[0])[0] and len(after[0].split()) == 1:
        return None  # "make the lead sound like a flute": it becomes one
    who, _ = create.part_said(before)
    p = create.PARTS.get(who)
    if who in ("drums", "vocal") or (p is not None and p.drum):
        return None
    if (
        likeness
        and not made
        and re.search(r"\bsounds\b", before + " " + s[: likeness.end()])
        and not re.search(
            r"\b(?:so|until|till) (?:that )?(?:it|the [a-z]+) sounds\b|^(?:make|turn|craft|design)\b",
            s,
        )
    ):
        return None  # "it sounds like a toy": what is wrong, not what is wanted
    words = re.sub(rf"\b{_THING}s?\b", " ", s)
    got = crafting.traits(words)
    if not got or (
        likeness and not made and not any(t in crafting.traits(s[likeness.start() :]) for t in got)
    ):
        return None
    return Command("craft", part=who, parts=(who,) if who else (), text=t, plan={"traits": got})


# ── about the app, not the music ─────────────────────────────────────────

_GO = (
    r"(?:go|come|get|take me|bring me|lets go|switch|jump|change|move|fly|head|return|show me|show|open(?: up)?|"
    r"enter|bring up|bring in|pull up|leave)"
)
_LOOP = r"(?:the |my |our )?(?:loop|tunnel|pattern)(?: screen| view| mode| tab)?"
_SONG = rf"(?:the |my |our )?(?:{mainsay.MAIN})(?: screen| view| mode| tab)?"
_TO_SONG = re.compile(
    rf"(?:now )?(?:on|in|to|onto|over to)(?: to)? {_SONG}|{_GO}(?: over| back)*(?: to| on| in| into)? {_SONG}|"
    rf"(?:now )?{_SONG} (?:mode|screen|view|now)|back (?:to|on) {_SONG}"
)
_TO_LOOP = re.compile(
    rf"(?:now )?(?:on|in|to|onto|over to) {_LOOP}|{_GO}(?: over| back)*(?: to| on| in| into)? {_LOOP}|"
    rf"back (?:to|on) {_LOOP}|(?:now )?(?:the )?(?:loop|tunnel) (?:mode|screen|view|now)|"
    rf"(?:leave|close|hide|exit|get out of|out of) {_SONG}"
)


def screen(t: str, polite: bool = True) -> str:
    """ "Now on the main playlist" -> "main", "now on the loop" -> "loop", or ""."""
    said = re.sub(r"(?: please| again| then)+$", "", t)
    now = re.match(r"(?:(?:and|ok|okay|so|then|alright) )*now ", said) is not None
    s = re.sub(
        r"^(?:(?:and|ok|okay|so|then|alright|please|now|lets|can you|can we|can i|i want to) )+",
        "",
        said,
    )
    if _TO_LOOP.fullmatch(s) and (now or not re.fullmatch(rf"(?:on|in|to) {_LOOP}", s)):
        return "loop"
    if _TO_SONG.fullmatch(s) and (
        now or not re.fullmatch(rf"(?:on|in|to|onto|over to) {_SONG}", s)
    ):
        return "main"
    return ""


def _begins(ws: list[str]) -> tuple[str, int]:
    """A sentence that starts with a change of screen: "now on the main playlist move the drums to
    bar 9". Which, and how many words that took."""
    if not ws or ws[0] not in ("now", "ok", "okay", "and", "then", "so", "go", "back"):
        return "", 0
    for n in range(min(9, len(ws)), 2, -1):
        head = " ".join(ws[:n])
        rest = ws[n : n + 2]
        if re.search(rf"\b(?:{mainsay.MAIN}|loop|tunnel)$", head):
            to = screen(head)
            if to and rest[:1] not in (["mode"], ["screen"], ["view"], ["longer"], ["shorter"]):
                return to, n
    return "", 0


def sung(t: str, main: bool = False) -> Command | None:
    """About your recorded voice ("make my voice deeper"), or hearing yourself. `instead`: what a
    written vocal part does with the same words, for a song nobody has sung in."""
    got = pitching.order(t)
    if got is None:
        return None
    cmd = Command(text=t, **got)
    if cmd.do == "pitch":
        with pitching.aside():
            old = create.on_main(t, t) if main else create.parse(t)
        how = str(old.plan.get("how") or "") if old.do == "main" else old.do
        if how in pitching.NOTES or (how == "human" and cmd.plan.get("ask") == "less"):
            cmd.plan["instead"] = old.as_dict()
    return cmd


def app(t: str) -> Command | None:
    """What is asked of the app itself: a screen, the picture, the presets, a switch; and of your
    recorded voice, which is the same on every screen."""
    own = sung(t)
    if own is not None:
        return own
    to = screen(t)
    if to:
        return Command("screen", what=to, text=t)
    s = re.sub(r"(?: please| now)+$", "", _POLITE.sub("", t))
    m = re.fullmatch(
        rf"{_GO}(?: over| back)*(?: to| on| in| into)? (?:the |my )?(.+?)(?: tab| view| page)?", s
    )
    if m and (m[1] in VIEWS or f"{m[1]} tab" in VIEWS):
        return Command("view", what=VIEWS.get(m[1]) or VIEWS[f"{m[1]} tab"], text=t)
    m = re.fullmatch(r"(?:turn |switch )?(?:the )?(?:metronome|click(?: track)?)(?: (on|off))?|(?:turn|switch) (on|off) the "
                     r"(?:metronome|click(?: track)?)|(start|stop|kill|mute) the (?:metronome|click(?: track)?)", s)  # fmt: skip
    if m:
        off = "off" in m.groups() or m[3] in ("stop", "kill", "mute")
        return Command("app", what="metro", value=-1.0 if off else 1.0, text=t)
    if re.fullmatch(r"(?:go |make it |enter |leave |exit )?full ?screen(?: mode)?(?: on| off)?", s):
        return Command("app", what="full", text=t)
    if re.fullmatch(r"(?:start |make |open |give me )?(?:a )?(?:brand )?new (?:song|project)", s):
        return Command("app", what="new", text=t)
    if re.fullmatch(r"(?:hide|clear away) (?:everything|the (?:buttons|controls|interface|ui))|zen(?: mode)?|"
                    r"just the (?:visuals|background|tunnel)|clean screen", s):  # fmt: skip
        return Command("app", what="zen", text=t)
    if re.fullmatch(r"(?:open|show)(?: me)? (?:the )?settings", s):
        return Command("app", what="settings", text=t)
    if re.search(
        r"\b(?:master|overall|whole mix|main) volume\b|\bmaster (?:up|down|to|at|louder|quieter)\b|\bthe master\b",
        s,
    ):
        n = create.number(s.split())
        down = re.search(r"\b(?:down|lower|quieter|softer|less)\b", s)
        up = re.search(r"\b(?:up|higher|louder|more|raise|boost)\b", s)
        if n or down or up:
            return Command("app", what="master", text=t, value=n or (-10.0 if down else 10.0),
                           hints=() if n else ("by",))  # fmt: skip
    seen = sounds(s, t)
    if seen:
        return seen
    if tuned := _tune(s, t):
        return tuned
    plan = None if create.groove_in(s) else looks.look(re.sub(r"^(?:i want|lets) ", "", s))
    if plan:
        return Command("look", text=t, plan=plan)
    return None


def _tune(s: str, t: str) -> Command | None:
    part, _ = create.part_said(s)
    who = r"(?:it|this|that|them|everything|all of it|all|the (?:song|loop|notes?|tune|whole thing)|(?:the |my )?[a-z0-9 ]{2,14}?)"
    if re.fullmatch(
        rf"(?:tune|retune|re tune) {who}(?: (?:to|with) (?:the key|each other|the song|the rest))?|"
        rf"(?:put|get|bring|make|pull|force|keep|snap|lock) {who} (?:be )?(?:back )?(?:in|into|in to|to|onto)(?: the)? (?:tune|key|scale|right notes)|"
        rf"(?:fix|correct|clean up) (?:the |all the |any )?(?:wrong |bad |off |sour )?(?:notes|tuning|pitch|intonation)(?: (?:of|in|on) .+)?|"
        rf"{who}(?: is| are|s| sounds?)?(?: a bit| a little| all| so| kind of)? (?:out of tune|off key|out of key|off pitch|not in tune|not in key)",
        s,
    ):
        whole = not part
        return Command("tune", part=part, parts=(part,) if part else (), all=whole, text=t)
    return None


_SOUND = r"(?:sounds?|presets?|patch(?:es)?|instruments?|voices?|tones?)"


def sounds(s: str, t: str) -> Command | None:
    """Presets: which there are, the next one, one by its name, one of a plugin's."""
    part, _ = create.part_said(s)
    m = re.fullmatch(
        rf"(?:(?:what|which)|(?:show|give|list|browse|find|read|play)(?: me)?(?: all| some)?(?: of)?|let me (?:see|browse|hear)|browse)"
        rf"(?: the| your| my| a list of| all the)* ?(.*?) ?{_SOUND}(?: (?:do (?:you|we|i) have|are there|can i use|you have|there are|you got|are in here))?",
        s,
    )
    if m and (
        part or not m[1] or m[1] in ("other", "available", "different") or voices.plugin_in(m[1])
    ):
        hints = create.hints_in(s, part) if part else ()
        return Command("sounds", part=part, hints=hints, what=voices.plugin_in(m[1]), text=t)
    m = re.fullmatch(
        rf"(?:what|which) {_SOUND} (?:is|are|does) (?:this|that|it|the .+?)(?: on| using| use| playing)?",
        s,
    )
    if m:
        return Command("sounds", part=part, what="?", text=t)
    m = re.fullmatch(rf"(?:try |use |go to |play )?(?:the )?(next|previous|last|prev|random)(?: one)? {_SOUND}(?: (?:for|on|of) .+)?|"
                     rf"(?:go )?(back) (?:a|one) {_SOUND}", s)  # fmt: skip
    if m:
        way = m[1] or m[2]
        back = way in ("previous", "last", "prev", "back")
        return Command("sound", part=part, value=-1.0 if back else 0.0, hints=(), text=t,
                       what="random" if way == "random" else "")  # fmt: skip
    # by name, perhaps misheard or only half of it, and what should play it
    named = voices.find(s)
    if named is None:
        return None
    full, kind, where = named
    if where:  # "... for the bass", "on the lead": the part that is named beside the sound
        part, _ = create.part_said(where)
    else:
        part = ""
    fresh = re.match(r"(?:an?|some|add|give me|i want|i need|bring in|throw in|create|write)\b", s)
    if part and part != "drums" and not create.PARTS[part].drum:
        return Command("sound", part=part, parts=(part,), sound=full, text=t)
    if fresh:
        return Command("add", part=kind, sound=full, text=t)
    return Command("sound", sound=full, text=t, hints=(kind,))


# ── one breath, many requests ────────────────────────────────────────────


def _cuts(t: str, main: bool) -> list[tuple[int, int]]:
    """Requests as `spoken.clauses` finds them, and cut again where a new order simply begins."""
    ws = t.split()
    out: list[tuple[int, int]] = []
    for a, b in spoken.clauses(t):
        at = a
        for i in range(a + 2, b - 1):
            if (
                i - at < 2
                or ws[i] not in _STRONG
                or (ws[i - 1] in _JOINS and not _ends_it(ws[at:i]))
            ):
                continue
            left, right = " ".join(ws[at:i]), " ".join(ws[i:b])
            if _when(left)[0] and _means(left, main) and _means(right, main):
                out.append((at, i))
                at = i
        out.append((at, b))
    return out


def _ends_it(ws: list[str]) -> bool:
    """ "put reverb on it | mute the drums": the "it" closes the first order."""
    return len(ws) > 2 and ws[-1] in ("it", "that", "them", "lead", "piano", "guitar", "sax", "synth") and ws[
        -2] in ("on", "to", "the", "my", "from", "off", "of")  # fmt: skip


def _means(s: str, main: bool) -> bool:
    if app(s) or (not main and create.parse(s).do != "none"):
        return True
    return main and create.on_main(s, s).plan.get("act") != "?"


def _count(word: str) -> float:
    return (
        1.0 if word == "a" else float(int(word) if word.isdigit() else create.NUMBERS.get(word, 1))
    )


def _when(s: str) -> tuple[str, float, float, bool]:
    """The words without their time, bars to wait, bars it lasts, and is that after the last one?"""
    wait = lasts = 0.0
    after = False
    m = re.search(
        rf"(?:^|\b)(?:(in|after|wait|give it)(?: another)? {_BARS}(?: from now)?(?: then)?|{_BARS} (?:from now|later))\b",
        s,
    )
    if m and (m.start() == 0 or m.end() == len(s) or re.match(r"(and|then) ", s)):
        wait, after = _count(m[2] or m[3]), m[1] in ("after", "wait", "give it") or "later" in m[0]
        s = f"{s[: m.start()]} {s[m.end() :]}"
    m = re.search(r"\b(?:on|at|from) the next bar\b", s)
    if m and not wait:
        wait, s = 0.001, f"{s[: m.start()]} {s[m.end() :]}"
    m = re.search(rf"\b(?:just |only )?for (?:the next )?{_BARS}\b", s)
    if m:
        lasts, s = _count(m[1]), f"{s[: m.start()]} {s[m.end() :]}"
    return " ".join(s.split()), wait, lasts, after


def _by(s: str, cmd: Command) -> Command:
    """How much louder: "by 6 dB", "20 percent", "twice as loud"."""
    if cmd.do not in ("louder", "quieter"):
        return cmd
    m = re.search(r"\b(?:by |another )?(\w+) (?:db|decibels?|d b)\b", s)
    if m:
        n = (
            float(m[1])
            if m[1].isdigit()
            else float(create.NUMBERS.get(m[1], 0) or create.TENS.get(m[1], 0))
        )
        return replace(cmd, value=max(0.25, min(9.0, n / 2))) if n else cmd
    if re.search(r"\b(twice|double|half) as (loud|quiet)\b|\bhalf the volume\b", s):
        return replace(cmd, value=3.0)
    m = re.search(r"\bby (.+?) percent\b", s)
    n = create.number(m[1].split()) if m else 0
    if n:
        return replace(
            cmd, value=round(max(0.2, min(9.0, math.log(1 + n / 100) / math.log(1.26))), 2)
        )
    return cmd


_BUT_LAST = re.compile(
    r"\b(everything|everybody|all of it|all of them|the rest) (.{3,40}?) (?:except(?: for)?|but(?: not)?|apart from|besides|"
    r"other than) ((?:(?:the|my|and|or) )*[a-z0-9 ]+)$"
)


def _but(s: str) -> Command | None:
    """ "Everything except the drums quieter", "reverb on everything but the kick and the bass"."""
    s = _BUT_LAST.sub(r"\1 except \3 \2", s)  # "everything quieter except the drums"
    m = _BUT.search(s)
    if not m or re.match(
        r"(?:mute|remove|delete|solo|kill|take out|lose|drop|get rid of|cut|silence|unmute)\b", s
    ):
        return None
    left = list(
        dict.fromkeys(p for w in re.split(r"\b(?:and|or)\b", m[3]) if (p := create.part_said(w)[0]))
    )
    if not left:
        return None
    cmd = create.parse(f"{s[: m.start()]}everything{s[m.end(3) :]}")
    if cmd.do not in CARRY or cmd.part:
        return None
    return _by(s, replace(cmd, all=True, but=tuple(left), text=s))


def _aside(s: str) -> tuple[str, list[Command], list[Command]]:
    """A tempo and a key said in passing: "sad chords in d minor at 140 bpm" is three requests."""
    first: list[Command] = []
    then: list[Command] = []
    m = re.search(
        rf" (?:at|in|with a tempo of|and) (?:a tempo of |about |around )?({_NUMBER})(?:bpm|beats a minute)\b",
        s,
    )
    if m and create.number(m[1].split()):
        then.append(
            Command("tempo", value=max(40.0, min(300.0, create.number(m[1].split()))), text=s)
        )
        s = f"{s[: m.start()]}{s[m.end() :]}"
    m = re.search(r" in (?:the key of )?[a-g](?: sharp| flat)? (?:minor|major)\b", s)
    if m:
        first.append(Command("key", what=writes.named_key(m[0].strip()), text=s))
        s = f"{s[: m.start()]}{s[m.end() :]}"
    return s.strip(), first, then


def _open(s: str) -> bool:
    """ "Make the bass", "turn the drums": what should happen to it comes later."""
    s = _POLITE.sub("", s)
    m = re.fullmatch(
        r"(?:(?:make|turn|get|set|pan|have|let|push|bring|keep) )?(?:both )?(?:the|my) (.+)", s
    )
    return bool(m) and _only_part(m[1] if m else "")


def _only_part(s: str) -> bool:
    if not create.part_said(s)[0]:
        return False
    for w in sorted(
        {w for p in create.PARTS.values() for w in p.words} | {"drums", "beat"},
        key=len,
        reverse=True,
    ):
        if s == w:
            return True
    return False


def _timed(s: str, about: tuple[str, ...]) -> list[Command]:
    """ "In two bars mute the hats", "distort the bass for a bar"; nothing when no time is said."""
    bare, wait, lasts, after = _when(s)
    if not (wait or lasts) or not bare:
        return []
    some = _each(bare, about)
    if lasts:  # "drop the drums for four bars": they come back
        some = [
            replace(c, do="mute") if c.do == "remove" and c.part and not c.hints else c
            for c in some
        ]
    if any(c.do in NOT_LATER or (lasts and c.do not in HOLDS) for c in some):
        return []
    how = {k: v for k, v in {"wait": wait, "lasts": lasts, "after": after}.items() if v}
    return [replace(c, text=s, when=how) for c in some]


def _each(s: str, about: tuple[str, ...]) -> list[Command]:
    """One request's words, as commands."""
    but = _but(s)
    if but:
        return [but]
    later = _timed(s, about)
    if later:
        return later
    said, first, then = _aside(s)
    if first or then:
        main = create.parse(said)
        if main.do == "whole":  # it reads the key in the words itself
            return [replace(main, text=s), *then]
        if main.do in ("add", "vary", "become"):
            return [*first, replace(main, text=said), *then]
    cmd = _by(s, create.parse(s))
    if cmd.do == "none" and about and len(s.split()) <= 4 and not create.VERBS.search(s):
        name = "drums" if about[0] == "drums" else create.PARTS[about[0]].words[0]
        again = create.parse(
            _more(f"make the {name} {_POLITE.sub('', s)}")
        )  # "...and warm and slow"
        if again.do in CARRY:
            cmd = replace(again, text=s, parts=about, part=about[0])
    if cmd.do == "none" and about and _IT.search(s):  # "bring them back"
        name = "drums" if about[0] == "drums" else create.PARTS[about[0]].words[0]
        again = create.parse(_IT.sub(f"the {name}", s, count=1))
        if again.do in CARRY:
            cmd = replace(again, text=s, parts=about, part=about[0])
    if about and cmd.do in CARRY and not cmd.part and not cmd.all:
        alone = len(s.split()) <= 3 and not re.search(r"\b(everything|all|whole)\b", s)
        if _IT.search(s) or alone:  # "add a bass and put reverb on it"
            cmd = replace(cmd, part=about[0], parts=about)
    return [cmd]


_HERE = re.compile(
    r"(?:send|put|bring|drop|add|copy|get|place) (?:in )?(?:the |this |my |that )?(?:loop|beat|pattern|one from create)"
    r"(?: (?:here|in|over|over here|in here|on it|to it))?(?: ((?:at|before|after|on|to|from) .+))?$"
)


def _run(t: str, before: str, main: bool, about: str) -> list[tuple[Command, int]]:
    """What a sentence asks for, without words that were taught."""
    ws = t.split()
    out: list[tuple[Command, int]] = []
    topic = tuple(about.split()) if about else ()
    cuts = _cuts(t, main)
    waited = 0.0
    i = 0

    def put(cmd: Command, end: int) -> None:
        nonlocal topic, waited
        if cmd.when:
            when = dict(cmd.when)
            if when.pop("after", 0) and waited:
                when["wait"] = when.get("wait", 0) + waited
            waited = when.get("wait", waited)
            cmd = replace(cmd, when=when)
        out.append((cmd, end))
        if cmd.part and cmd.do != "main":
            topic = tuple(cmd.parts or (cmd.part,)) if cmd.part != "drums" else ("drums",)

    while i < len(cuts):
        a, b = cuts[i]
        s = " ".join(ws[a:b])
        here = _HERE.match(_POLITE.sub("", s)) if main else None
        if here:  # "send the loop here", on the main playlist's own screen
            put(
                create.on_main(f"send this loop to the main playlist {here[1] or ''}".strip(), s), b
            )
            i += 1
            continue
        own = app(s)
        if own is None and topic == ("vocal",) and _IT.search(s):  # "tune my voice, make it deeper"
            own = sung(_IT.sub("my voice", s, count=1), main)
            own = replace(own, text=s) if own else None
        elif own is not None and own.do == "pitch" and main:
            own = sung(s, main) or own
        ink = _picture(ws, cuts, i)
        if ink:  # "purple and orange stars": one picture, whatever stands between
            i, own = ink
            b = cuts[i][1]
        if own is None and out and out[-1][0].do == "look" and re.fullmatch(
            r"(?:a (?:bit|little|lot) |much |make it |way )*(?:slow|fast|bright|dark|dimm|calm|wild|craz|gentl)(?:er|ier|e?r?)|"
            r"(?:make it )?(?:spin|glow|slowly|calm|spinning|glowing)(?: it)?", _POLITE.sub("", s)):  # fmt: skip
            plan = looks.look(
                f"make the background {_POLITE.sub('', s)}"
            )  # "rainbow colours and slower"
            own = Command("look", text=s, plan=plan) if plan else None
        if (
            own is None
            and i == 0
            and ws[0] in ("now", "ok", "okay", "and", "then", "so", "go", "back")
        ):
            to, n = _begins(ws[a:b])
            if to:
                put(Command("screen", what=to, text=" ".join(ws[a : a + n])), a + n)
                main, before = to == "main", ""
                cuts[i] = (a + n, b)
                continue
        if own is not None:
            if own.do in ("tune", "sound") and not own.part and not own.all and topic:
                own = replace(own, part=topic[0], parts=topic)
            if (
                own.do == "tune"
                and topic
                and _IT.search(s)
                and not re.search(r"\beverything|all\b", s)
            ):
                own = replace(own, part=topic[0], parts=topic, all=False)
            if main and own.do in ("sound", "tune") and (own.sound or own.do == "tune"):  # there
                plan = {
                    "act": "change",
                    "how": own.do,
                    "sound": own.sound,
                    "parts": list(own.parts),
                }
                own = Command("main", text=s, plan={k: v for k, v in plan.items() if v})
            if not (main and own.do in ("sound", "add")):
                put(own, b)
                if own.do == "screen":
                    main, before = own.what == "main", ""
                i += 1
                continue
        # everything up to the next word about the app is one piece, for the parser that knows
        # which "and" belongs inside a request
        special = (
            main
            or mainsay.named(" ".join(ws[a:]))
            or not (_fancy(s, topic) or _shares(ws, cuts, i))
        )
        if special:
            seen = topic or ((create.part_said(s)[0],) if create.part_said(s)[0] else ())
            j = i + 1
            while j < len(cuts) and app(" ".join(ws[cuts[j][0] : cuts[j][1]])) is None:
                here = " ".join(ws[cuts[j][0] : cuts[j][1]])
                plain_cut = cuts[j][0] > cuts[j - 1][1]  # joined by a word, not by our own cut
                if not (main or mainsay.named(" ".join(ws[a:]))) and (not plain_cut or _fancy(here, seen)
                                                                     or _shares(ws, cuts, j)):  # fmt: skip
                    break
                j += 1
            upto = cuts[j - 1][1]
            got = create.requests(" ".join(ws[a:upto]), "main" if main else before, main)
            for cmd, end in got:
                put(_told(cmd, topic), a + end)
                before = cmd.do
            i = j
            continue
        shared = _group(ws, cuts, i)
        if shared:  # "make the bass and the lead darker"
            j, parts, order = shared
            made = _each(order, ())
            for cmd in made:
                if cmd.do in CARRY:
                    cmd = replace(
                        cmd, part=parts[0], parts=tuple(parts), text=" ".join(ws[a : cuts[j][1]])
                    )
                put(cmd, cuts[j][1])
                before = cmd.do
            i = j + 1
            continue
        for cmd in _each(s, topic):
            if cmd.do != "none":
                put(cmd, b)
                before = cmd.do
        i += 1
    return out


def _picture(ws: list[str], cuts: list[tuple[int, int]], i: int) -> tuple[int, Command] | None:
    """Colours, places and shapes over several clauses: the last of them, and all in one."""
    names = "|".join(
        sorted(
            {*looks.COLORS, *looks.PALETTES, *looks.SCENES, *looks.SHAPES}, key=len, reverse=True
        )
    )

    def inky(s: str, first: bool) -> bool:
        s = _POLITE.sub("", s)
        if re.fullmatch(
            rf"(?:(?:make (?:it|the background)|the|a|an|some|in|with|dark|light|bright|deep) )*(?:{names})(?: (?:{names}))*",
            s,
        ):
            return True
        said = app(s)
        return (
            said is not None
            and said.do == "look"
            and (first or re.search(rf"^(?:some |the |a )?(?:{names})\b", s) is not None)
        )

    j = i
    while j < len(cuts) and inky(" ".join(ws[cuts[j][0] : cuts[j][1]]), j == i):
        j += 1
    for end in range(j - 1, i, -1):
        text = " ".join(ws[cuts[i][0] : cuts[end][1]])
        said = app(text)
        if said is not None and said.do == "look":
            return end, said
    return None


def _told(cmd: Command, topic: tuple[str, ...]) -> Command:
    """The same words, with who "it" is."""
    cmd = _by(cmd.text, cmd)
    if topic and cmd.do in CARRY and not cmd.part and not cmd.all and _IT.search(cmd.text):
        return replace(cmd, part=topic[0], parts=topic)
    return cmd


def _fancy(s: str, topic: tuple[str, ...]) -> bool:
    """It needs more than `create.parse`: a time, a "but", a key in passing, an "it", a shared order."""
    if ((_BUT.search(s) or _BUT_LAST.search(s)) and _but(s)) or _timed(s, topic):
        return True
    if _aside(s)[1:] != ([], []):
        return True
    if not topic or create.part_said(s)[0]:
        return False
    cmd = create.parse(s)
    return (cmd.do in CARRY or cmd.do == "none") and (
        len(_POLITE.sub("", s).split()) <= 3 or bool(_IT.search(s))
    )


def open_now(done: list[str], more: list[str]) -> bool:
    """While someone still talks: "make the bass and the..." isn't a request for a bass."""
    if not more or more[0] not in ("and", "plus", "with"):
        return False
    return _open(" ".join(done[_last(done) :])) and len(more) < 6


def _last(ws: list[str]) -> int:
    return spoken.clauses(" ".join(ws))[-1][0] if ws else 0


def _shares(ws: list[str], cuts: list[tuple[int, int]], i: int) -> bool:
    return _group(ws, cuts, i) is not None


def _group(ws: list[str], cuts: list[tuple[int, int]], i: int) -> tuple[int, list[str], str] | None:
    """Parts that share the order the last of them brings: (its clause, the parts, the order)."""
    first = " ".join(ws[cuts[i][0] : cuts[i][1]])
    if not _open(first):
        return None
    parts = [create.part_said(first)[0]]
    verb = re.match(r"(make|turn|get|set|pan|have|let|push|bring|keep)\b", _POLITE.sub("", first))
    for j in range(i + 1, min(i + 6, len(cuts))):
        s = " ".join(ws[cuts[j][0] : cuts[j][1]])
        part, _ = create.part_said(s)
        if not part or create.VERBS.match(s) or not re.match(r"(?:the |my )?\w", s):
            return None
        parts.append(part)
        if _only_part(re.sub(r"^(?:the|my) ", "", s)):
            continue
        order = f"{verb[1]} {s}" if verb else s
        if any(c.do in CARRY and c.part == part for c in _each(order, ())):
            return j, list(dict.fromkeys(parts)), order
        return None
    return None


def _reads(t: str, before: str, main: bool, about: str) -> list[tuple[Command, int]]:
    """ "Analyze the mixer", "what chords is the clip on track 3": something to read (reading.py)."""
    from fruitylang.studio import reading

    n = len(t.split())
    got = reading.ask(t, main)
    if got:
        return [(Command("read", text=t, plan=got), n)]
    m = re.match(
        r"(.+?) (?:and then|and|then) ((?:analy[sz]e|check|read|look at|listen to|tell me) .+)$", t
    )
    got = reading.ask(m[2], main) if m else None
    if m and got:
        return [*parse_all(m[1], before, main, about), (Command("read", text=m[2], plan=got), n)]
    return []


def parse_all(
    text: str, before: str = "", main: bool = False, about: str = ""
) -> list[tuple[Command, int]]:
    """Everything a sentence asks for, in order, each with how many of its words it reaches to.
    `before`: what was done just before; `main`: the main playlist's screen is open, so what is said
    is about that; `about`: the parts the last request was about, for "it"."""
    t = _more(" ".join(create.words(_stops(text))))
    # "pump the bass with the kick" is one thing, not a kick as well
    t = re.sub(
        r"\b(?:pump|duck|sidechain) (.+?) (?:with|to|against|from|under|off) (?:the )?kick\b",
        r"sidechain \1",
        t,
    )
    ws = t.split()
    if not ws:
        return []
    lesson = _teaching(t) or (sung(t, main) if t not in taught() else None) or _mine(t) or crafts(t)
    if lesson:
        return [(lesson, len(ws))]
    looked = _reads(t, before, main, about)
    if looked:
        return looked
    ask = knowledge.pieces(t)
    if ask:  # a question is never an order: "what is sidechain" doesn't pump anything
        first, asked, rest = ask
        n = len(ws) - len(rest.split())
        out = parse_all(first, before, main, about) if first else []
        out.append((Command(**asked), n))
        return [*out, *((c, e + n) for c, e in (parse_all(rest, "", main, about) if rest else []))]
    book = taught()
    for say in sorted(book, key=len, reverse=True):
        n = say.split()
        for i in range(len(ws) - len(n) + 1):
            if ws[i : i + len(n)] == n and (len(n) > 1 or len(ws) == 1):
                left = _run(" ".join(ws[:i]), before, main, about) if i else []
                mine = [
                    (replace(c, text=say), i + len(n)) for c, _ in _run(book[say], "", main, about)
                ]
                rest = parse_all(" ".join(ws[i + len(n) :]), "", main, about)
                return [*left, *mine, *((c, e + i + len(n)) for c, e in rest)]
    return _run(t, before, main, about)


MORE = {"warm": "warmer", "wide": "wider", "dark": "darker", "bright": "brighter", "loud": "louder",
        "quiet": "quieter", "soft": "softer", "short": "shorter", "long": "longer", "deep": "deeper",
        "slow": "slower", "fast": "faster", "busy": "busier", "simple": "simpler"}  # fmt: skip


def _more(t: str) -> str:
    """ "Make the pad warm" is about the pad there is: warmer. (The same number of words.)"""
    adj = "|".join(MORE)

    def put(m: re.Match[str]) -> str:
        return m[0][: m.start(2) - m.start()] + MORE[m[2]] if _only_part(m[1]) else m[0]

    return re.sub(rf"\b(?:make|get|want) (?:the|my) ([a-z0-9]+(?: [a-z0-9]+)?) ({adj})\b", put, t)


def _stops(text: str) -> str:
    """Written with commas and full stops: "add a bass, make it darker. Mute the hats"."""
    verbs = "|".join(sorted(_STRONG | {"now", "then", "take", "go", "drop", "lose"}))
    text = re.sub(rf"[,;.!?]\s+(?=(?:{verbs})\b)", " then ", text, flags=re.I)
    # "add a bass, what is a reese?"
    text = re.sub(
        r"(?<=\w)[,;.!?]\s+(?=(?:what|why|how|who|where|should i|explain)\b)",
        " then ",
        text,
        flags=re.I,
    )
    return re.sub(r"[;.!?]\s+(?=\w)", " then ", text) if re.search(r"[.!?;]\s+\w", text) else text
