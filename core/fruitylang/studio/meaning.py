# ruff: noqa: E501
"""What was meant, when it wasn't said the way Create knows.

Three things know something about a sentence:
1. the rules (orders.py), exact and quick, but they only know their own words: "the kick gets
   drowned out by the synths" is a kick to them, and they'd add one;
2. what you taught it, or it learned from you (habits.py);
3. the language model (little.py), which has a feeling for the rest and says it as an order.

Whatever comes out is an order the rules understood, so nothing else can ever be done. `took` says
what the words were taken as, so you see it; when it isn't sure it asks first (do "maybe").
"""

from __future__ import annotations

import re
from dataclasses import replace
from functools import cache
from pathlib import Path

from fruitylang.studio import create, habits, little

Command = create.Command
SURE = 0.6  # do it, and say what it was taken as
ASK = 0.16  # ask whether that was it
UNSURE = 0.08  # and with only a name to go by, already here
OVER = 0.5  # as sure as it has to be to know better than the rules
# what the rules are always right about: they took exact words for it
FIRM = {"teach", "screen", "view", "look", "main", "sections", "goto", "playall", "ask", "nice",
        "tuneup", "playin", "voice", "facts", "help", "app", "sounds", "craft", "mine", "read", "tempo", "bars",
        "pitch", "hear"}  # fmt: skip
_FILL = """
a an the i im me my mine we us our you your it its is are be was that this these those them
they to of in on at for from by with and or but so just now then please can could would will do
dont not no yes ok okay hey well um uh oh like really very much too more less some any all here
there up down out off back over again one also if when what how have has had get got go going
want need let lets think feel feels sound sounds bit little lot maybe kind sort thing stuff man
bro dude thanks thank make give put
"""
FILL = frozenset(_FILL.split())


@cache
def plain() -> frozenset[str]:
    """The words the rules know (tools/teach_words.py words)."""
    f = Path(__file__).with_name("plain_words.txt")
    return frozenset(f.read_text("utf-8").split()) if f.is_file() else frozenset()


def strange(text: str) -> list[str]:
    """The words the rules don't know: with none, what they made of it is what was meant."""
    return [
        w
        for w in create.words(text)
        if len(w) > 1 and w not in FILL and not w.isdigit() and w not in plain()
    ]  # a letter by itself is a chord or a key


def _musical(text: str) -> bool:
    """Does it have a word that has to do with music at all?"""
    return any(len(w) > 1 and w not in FILL and w in plain() for w in create.words(text))


def _same(a: list[Command], b: list[Command]) -> bool:
    def key(c: Command) -> tuple[str, str, str]:
        return c.do, c.part, c.what if c.do in ("fx", "key", "section") else ""

    return [key(c) for c in a] == [key(c) for c in b]


# words that point at what is here, not at music in general
_OURS = re.compile(r"\b(?:my|this|that|those|these|there|here|the|i|we)\b")
# what the rules make of a sentence when they only know some of its words
GUESSED = {"add", "louder", "quieter", "remove", "stop", "whole", "fx", "pan"}
_ASKS = re.compile(r"^(?:(?:can|could|would|please|now|ok|okay|hey|and|then|lets|let|you|we|us|i|id|me|"
                   r"to|just|also|want|need|like|love|have|get) )*(?:add|give|want|need|like|love|have|get|put|"
                   r"throw|drop|bring|write|create|play|make|start|another|more|some|a|an)\b")  # fmt: skip


def _loose(rules: list[Command], text: str) -> bool:
    """The rules only heard the name of a part, or a stray word, in a longer sentence."""
    t = " ".join(create.words(text))
    adds = [
        c
        for c in rules
        if c.do in ("add", "none", "louder")
        and not c.groove
        and not c.lead_in
        and (not c.what or (bool(strange(text)) and not _ASKS.search(t)))
    ]
    if (
        not adds
        or (len(adds) < len(rules) and not strange(text))
        or (len(rules) == 1 and rules[0].do == "louder" and rules[0].part)
    ):
        return False
    return len(t.split()) >= 3 and (bool(strange(text)) or not _ASKS.search(t))


@cache
def _called() -> list[tuple[re.Pattern[str], str]]:
    return [(re.compile(rf"\b{re.escape(w)}s?\b"), kind) for kind, p in create.PARTS.items()
            for w in p.words if w not in create.GENERIC]  # fmt: skip


def parts(text: str) -> set[str]:
    """Every part a sentence names."""
    t = " ".join(create.words(text))
    out = {kind for p, kind in _called() if p.search(t)}
    for n, w in enumerate(create.words(t)):  # "melody", "beat", "synth": as the rules hear them
        kind = create.find_part(w) or (create.find_part(w[:-1]) if w.endswith("s") else "")
        out |= {kind} if kind and n >= 0 else set()
    return out


def _fit(text: str, wrong: list[str]) -> list[little.Meant]:
    """What the model makes of it, without what can't be: a part or a number nobody named, and
    what you said it wasn't. The rest share what it was sure of."""
    said, nums = parts(text), set(re.findall(r"\d+", text))
    kin = {"bass", "sub", "808"}
    out: list[little.Meant] = []
    lost = 0.0
    for m in little.options(" ".join(create.words(text))):
        named = parts(m.text) if m.text else set[str]()
        new = named - said - (kin if said & kin else set())
        if (
            m.text in wrong
            or set(re.findall(r"\d+", m.text)) - nums
            or (new and (said or not m.text.startswith("add ")))
        ):
            lost += m.sure
        else:
            out.append(m)
    share = 1 / max(0.35, 1 - lost)
    once: dict[str, float] = {}
    for m in out:
        text = _once(m.text)
        once[text] = once.get(text, 0.0) + m.sure * share
    return [little.Meant(k, min(1.0, v)) for k, v in sorted(once.items(), key=lambda x: -x[1])]


def _once(order: str) -> str:
    """ "Make the piano darker then make it darker" is one order said twice."""
    out: list[str] = []
    for one in order.split(" then "):
        same = re.sub(r"\bthe [a-z0-9 ]+? (?=[a-z]+er$|dry$|wide$)", "it ", out[-1]) if out else ""
        if one not in out and one != same:
            out.append(one)
    return " then ".join(out)


def waits(cmd: Command, text: str) -> bool:
    """While someone still talks: this may well be the start of something said another way."""
    return cmd.do not in FIRM and bool(strange(text)) and _loose([cmd], text)


def understand(
    text: str, main: bool = False, about: str = "", before: str = "", spoken: bool = False
) -> list[Command]:
    """Everything a sentence asks for, in order. `spoken`: heard in a room, where most of what is
    said that isn't an order isn't one."""
    out = _understand(text, main, about, before)
    if spoken and out and out[0].do == "maybe" and not create.part_said(text)[0]:
        return []
    by = {id(c): habits.much(c.as_dict()) for c in out}
    return [replace(c, value=(c.value or 1) * by[id(c)]) if by[id(c)] != 1 else c for c in out]


def _understand(text: str, main: bool, about: str, before: str) -> list[Command]:
    before_ = habits.known(text)
    if before_:
        got = _orders(before_, main, about, text)
        if got:
            return got
    rules = [c for c, _ in create.parse_all(text, before, main, about) if c.do != "none"]
    firm = any(c.do in FIRM or c.when or c.plan or c.but or c.groove for c in rules)
    if len(rules) == 1 and rules[0].what == "know":
        return _here(text, main, about) or rules
    if firm and not (len(rules) == 1 and rules[0].groove and strange(text)):
        return rules
    odd = strange(text)
    plainly = len(create.words(text)) < 5 or any(c.do not in GUESSED for c in rules)
    if rules and not odd and not _loose(rules, text) and plainly:
        return rules
    if len(create.words(text)) < 2 and rules:
        return rules
    some = _fit(text, habits.not_that(text))
    best = next(iter(some), None)
    if best is None:
        return rules
    if not rules and best.sure < 0.75 and not _musical(text):
        return []  # nobody named anything that is here: more likely talk
    if not best.text:  # not about the music, it says
        return rules if rules and (best.sure < 0.75 or not odd) else []
    mine = _orders(best.text, main, about, text)
    if not mine:
        return rules
    if rules and _same(rules, mine):
        return rules
    if rules and _loose(rules, text):  # hardly more than a name: worth asking about at least
        return (
            mine
            if best.sure >= SURE
            else [_maybe(text, some, rules)]
            if best.sure >= UNSURE
            else rules
        )
    if rules and best.sure < (OVER if odd else 0.8):
        return rules
    return mine if best.sure >= SURE else [_maybe(text, some, rules)] if best.sure >= ASK else rules


def _here(text: str, main: bool, about: str) -> list[Command]:
    """A question the book of music knowledge would take, when it is about this very song."""
    if not _OURS.search(" ".join(create.words(text))):
        return []
    best = next(iter(_fit(text, habits.not_that(text))), None)
    mine = _orders(best.text, main, about, text) if best and best.sure >= SURE else []
    return mine if mine and all(c.do == "read" for c in mine) else []


def _maybe(text: str, some: list[little.Meant], rules: list[Command]) -> Command:
    """ "Did you mean ...?", with what it could be."""
    could = [m.text for m in some if m.text and m.sure > 0.04 and _orders(m.text, False, "", "")]
    said = habits._order(rules[0].as_dict()) if rules else ""  # pyright: ignore[reportPrivateUsage]
    if said and said not in could:
        could.append(said)
    return Command("maybe", text=text, plan={"could": could[:3]})


def _orders(order: str, main: bool, about: str, text: str) -> list[Command]:
    """An order in Create's words, as commands that know what they were said as."""
    out = [c for c, _ in create.parse_all(order, "", main, about) if c.do != "none"]
    return [replace(c, took=order, said=text) if n == 0 else c for n, c in enumerate(out)]
