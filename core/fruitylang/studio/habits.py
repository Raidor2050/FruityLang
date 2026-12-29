# ruff: noqa: E501
"""How you say things, and what you usually do next: learned as you use Create, kept only here.

What it keeps, in habits.json in your FruityLang folder, and nowhere else:
- phrases: words of yours that needed the language model, or that you corrected, and what they
  turned out to mean. "The bass is asleep" once explained works for the drums too.
- steps: what you did after what, so the next thing you usually do is one press away.
- much: whether "louder" is usually not enough for you, or too much.
- lean: which way you turned a made sound, or what the sounds you kept had in common.
Settings shows it, and forgets any of it, or stops learning.
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any, cast

from fruitylang.paths import fruity_home

MOST = 400  # phrases
_lock = threading.RLock()
_now: dict[str, Any] | None = None
_at = 0.0
Book = dict[str, Any]


def _file() -> Any:
    return fruity_home() / "habits.json"


def _fresh() -> Book:
    return {"on": True, "phrases": {}, "steps": {}, "much": {}, "lean": {}, "rows": {}}


def book() -> Book:
    """All of it. Read again when the file changed."""
    global _now, _at
    with _lock:
        f = _file()
        try:
            at = f.stat().st_mtime
        except OSError:
            at = 0.0
        if _now is None or at != _at:
            got = _fresh()
            if at:
                try:
                    said = json.loads(f.read_text(encoding="utf-8"))
                    if isinstance(said, dict):
                        for k, v in cast("Book", said).items():
                            if k in got and isinstance(v, type(got[k])):
                                got[k] = v
                except (OSError, ValueError):
                    pass
            _now, _at = got, at
        return _now


def _save() -> None:
    global _at
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(book_now(), indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)
    _at = f.stat().st_mtime


def book_now() -> Book:
    return _now if _now is not None else book()


# ── phrases ──────────────────────────────────────────────────────────────


def _words(text: str) -> str:
    t = re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("'", "").replace("\u2019", ""))
    return " ".join(t.split())


def _slots(text: str, order: str) -> tuple[str, str]:
    """ "the bass is asleep", "make the bass punchier" -> with {} where the part is, when both have
    the same one: what is true of the bass is true of the drums."""
    from fruitylang.studio import create

    part = create.part_said(order)[0]
    if part and create.part_said(text)[0] == part:
        a, b = _part_words(text, part), _part_words(order, part)
        if a and b:
            return (re.sub(rf"\b{re.escape(a)}\b", "{}", text, count=1),
                    re.sub(rf"\b{re.escape(b)}\b", "{}", order, count=1))  # fmt: skip
    return text, order


def _part_words(text: str, part: str) -> str:
    """The words that name the part: the fewest that still mean it."""
    from fruitylang.studio import create

    ws = text.split()
    for n in (1, 2, 3):
        for i in range(len(ws) - n + 1):
            some = " ".join(ws[i : i + n])
            if create.part_said(some)[0] == part:
                return some
    return ""


def known(text: str) -> str:
    """What you meant by this before, or ""."""
    b = book()
    if not b["on"]:
        return ""
    t = _words(text)
    if t in b["phrases"]:
        return str(b["phrases"][t]["do"])
    from fruitylang.studio import create

    part = create.part_said(t)[0]
    if part:
        w = _part_words(t, part)
        got = b["phrases"].get(re.sub(rf"\b{re.escape(w)}\b", "{}", t, count=1)) if w else None
        if got:
            return str(got["do"]).replace("{}", w)
    return ""


def learn(text: str, order: str, told: bool = False) -> None:
    """These words meant this. `told`: you said so, instead of it only having worked."""
    b = book()
    say, order = _words(text), " ".join(order.split())
    if not b["on"] or not say or not order or len(say) > 160:
        return
    say, order = _slots(say, order)
    with _lock:
        had = b["phrases"].get(say)
        if had and had["do"] != order and had.get("told") and not told:
            return  # what you said yourself counts more than a guess that worked
        same: dict[str, Any] = had if had and had["do"] == order else {"do": order, "n": 0}
        b["phrases"].pop(say, None)
        b["phrases"][say] = {**same, "n": same["n"] + 1, "at": int(time.time()),
                             **({"told": True} if told or same.get("told") else {})}  # fmt: skip
        while len(b["phrases"]) > MOST:
            b["phrases"].pop(next(iter(b["phrases"])))
        _save()


def wrong(text: str, order: str) -> None:
    """These words didn't mean that: it isn't taken that way again."""
    b = book()
    say = _words(text)
    with _lock:
        for k in (say, _slots(say, " ".join(order.split()))[0]):
            if k in b["phrases"] and not b["phrases"][k].get("told"):
                b["phrases"].pop(k)
        if b["on"] and say:
            no = b["phrases"].setdefault("!" + say, {"do": "", "n": 0, "not": []})
            no["not"] = [*[x for x in no["not"] if x != order], order][-6:]
        _save()


def not_that(text: str) -> list[str]:
    got = book()["phrases"].get("!" + _words(text))
    return list(got["not"]) if got else []


# ── what usually comes next ──────────────────────────────────────────────

_last: dict[str, Any] = {"key": "", "row": [], "at": 0.0, "order": ""}
_DULL = {"play", "stop", "undo", "redo", "none", "help", "save", "ask", "nice", "facts", "screen",
         "view", "app", "teach", "sounds", "maybe", "next"}  # fmt: skip
STEPS = {  # an action as something to say, when no words of yours were short enough
    "add": "add {part}", "remove": "remove {part}", "louder": "make {part} louder",
    "quieter": "make {part} quieter", "busier": "make {part} busier", "simpler": "make {part} simpler",
    "mix": "mix it", "send": "send it", "section": "now the {part}", "whole": "make a whole {what} track",
    "human": "make it more human", "swing": "add some swing", "fill": "add a drum fill",
    "faster": "faster", "slower": "slower", "sound": "try another sound for {part}", "vary": "give me another {part}",
}  # fmt: skip


def _order(cmd: dict[str, Any]) -> str:
    """An order in Create's own words for something that was done."""
    do, part, what = str(cmd.get("do", "")), str(cmd.get("part") or ""), str(cmd.get("what") or "")
    name = {"keys": "piano", "bell": "bells", "perc": "percussion", "vocal": "vocals", "log": "log drum"}.get(part, part)  # fmt: skip
    if do == "fx" and what:
        way = float(cmd.get("value") or 1)
        words = {"dark": "darker", "bright": "brighter", "warm": "warmer", "punch": "punchier"}
        if way > 0 and name:
            return (
                f"make the {name} {words[what]}" if what in words else f"add {what} to the {name}"
            )
        return ""
    form = STEPS.get(do, "")
    if "{part}" in form:
        if not name:
            return ""
        the = name if do in ("add", "section", "vary") else f"the {name}"
        return form.replace("{part}", the)
    if "{what}" in form:
        return form.replace("{what}", what) if what else ""
    return form


def did(cmd: dict[str, Any]) -> dict[str, Any]:
    """Something was done in Create. What you usually do next: {"next": [orders]}, and a row of
    steps you keep repeating: {"row": [orders]}."""
    b = book()
    order = _order(cmd)
    if not b["on"] or str(cmd.get("do")) in _DULL or not order:
        if str(cmd.get("do")) in ("undo",):
            _much_undone()
        return {"next": []}
    with _lock:
        now = time.time()
        if now - _last["at"] > 1800:  # another sitting
            _last.update(key="", row=[])
        was = _last["key"]
        _much(cmd, order == _last["order"] and now - _last["at"] < 60)
        if was and was != order:
            some = b["steps"].setdefault(was, {})
            some[order] = some.get(order, 0) + 1
            if len(some) > 12:
                some.pop(min(some, key=lambda k: some[k]))
            if len(b["steps"]) > 300:
                b["steps"].pop(next(iter(b["steps"])))
        row = [*_last["row"], order][-4:]
        _last.update(key=order, order=order, row=row, at=now)
        often = _rows(b, row)
        _save()
        after = b["steps"].get(order, {})
        total = sum(after.values())
        usual = [
            k for k, n in sorted(after.items(), key=lambda x: -x[1]) if n >= 2 and n / total >= 0.3
        ]
        return {"next": usual[:2], **({"row": often} if often else {})}


def _rows(b: Book, row: list[str]) -> list[str]:
    """Three steps in the same order for the third time: worth a word of its own."""
    if len(row) < 3 or len(set(row[-3:])) < 3:
        return []
    k = " then ".join(row[-3:])
    b["rows"][k] = b["rows"].get(k, 0) + 1
    while len(b["rows"]) > 200:
        b["rows"].pop(next(iter(b["rows"])))
    return row[-3:] if b["rows"][k] == 3 else []


def _way(cmd: dict[str, Any]) -> str:
    do = str(cmd.get("do"))
    if do == "fx":
        return f"fx {cmd.get('what')}" if float(cmd.get("value") or 1) > 0 else ""
    return do if do in ("louder", "quieter") else ""


def _much(cmd: dict[str, Any], again: bool) -> None:
    """The same thing twice in a row: once wasn't enough."""
    k, b = _way(cmd), book()
    if k and again:
        b["much"][k] = min(6, b["much"].get(k, 0) + 1)
    _last["way"] = k


def _much_undone() -> None:
    k, b = _last.get("way"), book()
    if k and time.time() - _last["at"] < 20 and b["on"]:
        b["much"][k] = max(-6, b["much"].get(k, 0) - 1)
        _last["way"] = ""
        _save()


def much(cmd: dict[str, Any]) -> float:
    """By how much an order is taken more, or less, than usual: 1 is as said."""
    b = book()
    n = b["much"].get(_way(cmd), 0) if b["on"] else 0
    return 1.5 if n >= 3 else 0.6 if n <= -3 else 1.0


# ── sounds ───────────────────────────────────────────────────────────────


def lean() -> dict[str, dict[str, float]]:
    """How far you want the knobs of each trait from where they'd be."""
    b = book()
    return b["lean"] if b["on"] else {}


def liked(words: dict[str, float], moved: dict[str, float], how: float) -> None:
    """A made sound was kept (+) or turned away (-). `moved`: its knobs, from where such words
    usually put them. A little of that is remembered for every word that was said."""
    b = book()
    some = [t for t, m in words.items() if m > 0]
    if not b["on"] or not some or not moved:
        return
    with _lock:
        for t in some:
            mine = b["lean"].setdefault(t, {})
            for k, by in moved.items():
                x = mine.get(k, 0.0) * 0.9 + max(-0.4, min(0.4, by)) * how * 0.3 / len(some) ** 0.5
                if abs(x) < 0.004:
                    mine.pop(k, None)
                else:
                    mine[k] = round(max(-0.25, min(0.25, x)), 4)
            for k in sorted(mine, key=lambda k: abs(mine[k]))[: max(0, len(mine) - 16)]:
                mine.pop(k)
        _save()


# ── what is known about you, to see and forget ───────────────────────────


def shown() -> dict[str, Any]:
    b = book()
    said = [{"say": k.replace("{}", "…"), "key": k, "do": v["do"].replace("{}", "…"), "n": v["n"],
             "told": bool(v.get("told"))}
            for k, v in reversed(b["phrases"].items()) if not k.startswith("!")]  # fmt: skip
    then = sorted(((n, a, z) for a, some in b["steps"].items() for z, n in some.items() if n >= 2),
                  reverse=True)  # fmt: skip
    return {"on": b["on"], "phrases": said, "steps": [{"after": a, "then": z, "n": n} for n, a, z in then[:20]],
            "sounds": sorted(b["lean"]), "much": {k: much({"do": k.split()[0], "what": k.partition(" ")[2]}) for k, n in b["much"].items() if abs(n) >= 3}}  # fmt: skip


def change(body: dict[str, Any]) -> dict[str, Any]:
    """{"on": bool} | {"forget": a phrase's key} | {"forget_all": true}."""
    global _now
    b = book()
    with _lock:
        if "on" in body:
            b["on"] = bool(body["on"])
        if body.get("forget"):
            b["phrases"].pop(str(body["forget"]), None)
        if body.get("forget_all"):
            _now = {**_fresh(), "on": b["on"]}
            _last.update(key="", row=[], order="")
        _save()
    return shown()
