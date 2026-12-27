"""The channel rack and the mixer's slots, put in another order.

A channel is known by its place: patterns, automation and controller links all name its number. So
when one is taken out, copied or moved, everything that names a number follows.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fruitylang.studio.model import Automation, Project

SLOTS = 10


def solo(p: Project, index: int, on: bool, *, also: bool = False) -> None:
    """Hear only this channel (`also`: with the ones soloed already). Off again, every channel is
    as it was."""
    if not any(r.solo for r in p.rack):
        for r in p.rack:
            r.held = r.mute
    for i, r in enumerate(p.rack):
        r.solo = on if i == index else r.solo and also
    some = any(r.solo for r in p.rack)
    for r in p.rack:
        r.mute = not r.solo if some else r.held


def _automations(p: Project, keep: Callable[[Automation], bool]) -> None:
    for holder in (p, *p.arrangements):
        holder.automation = [a for a in holder.automation if keep(a)]


def _links(p: Project, where: str, now: Callable[[str], str | None]) -> None:
    """Controller links to a place: "ch:3:volume" and "knob:ch:3:cutoff"."""
    kept: list[Any] = []
    for link in p.links:
        m = re.match(rf"((?:knob:)?{where}:)([\d:]*\d)(:.*)$", link.to)
        if m:
            to = now(m[2])
            if to is None:
                continue
            link.to = m[1] + to + m[3]
        kept.append(link)
    p.links = kept


def _follow(p: Project, now: dict[int, int]) -> None:
    """Channel numbers from before -> now. One that isn't named is gone."""
    for pat in p.patterns:
        for part in ("rows", "notes", "roll", "lens"):
            old: dict[str, Any] = getattr(pat, part)
            setattr(pat, part, {str(now[int(k)]): v for k, v in old.items() if int(k) in now})

    def there(a: Automation) -> bool:
        if a.target.on == "channel":
            if a.target.index not in now:
                return False
            a.target.index = now[a.target.index]
        return True

    for lane in (x for holder in (p, *p.arrangements) for x in holder.lanes):
        lane.plays = None if lane.plays is None else now.get(lane.plays)
    _automations(p, there)
    _links(p, "ch", lambda n: str(now[int(n)]) if int(n) in now else None)


def _at(p: Project, index: int) -> None:
    if not 0 <= index < len(p.rack):
        raise ValueError(f"there's no channel {index} in this song's rack")


def remove(p: Project, index: int) -> None:
    """A channel, and what it plays."""
    _at(p, index)
    alone = p.rack.pop(index).solo
    _follow(p, {i: i - (i > index) for i in range(len(p.rack) + 1) if i != index})
    if alone and not any(r.solo for r in p.rack):
        for r in p.rack:
            r.mute = r.held


def move(p: Project, index: int, to: int) -> None:
    _at(p, index)
    to = max(0, min(len(p.rack) - 1, to))
    order = list(range(len(p.rack)))
    order.insert(to, order.pop(index))
    p.rack = [p.rack[i] for i in order]
    _follow(p, {was: n for n, was in enumerate(order)})


def duplicate(p: Project, index: int) -> None:
    """The same sound once more, right below it, playing nothing yet."""
    _at(p, index)
    one = p.rack[index].model_copy(deep=True)
    base = re.sub(r" \d+$", "", one.name)
    n, taken = 2, {r.name for r in p.rack}
    while f"{base} {n}" in taken:
        n += 1
    one.name, one.solo, one.fresh = f"{base} {n}", False, True
    p.rack.append(one)
    move(p, len(p.rack) - 1, index + 1)


def effect(p: Project, at: tuple[int, int], to: tuple[int, int | None], *, copy: bool) -> None:
    """An effect to another place in its chain, or to another mixer track. Automation and links
    stay with it. `to`'s slot None: the end."""
    from fruitylang.studio.model import Strip

    (a, slot), (b, place) = at, to
    strip = p.mixer.get(str(a))
    fx = strip.effects.get(str(slot)) if strip else None
    if strip is None or fx is None:
        raise ValueError("there's no effect of this song there")
    there = p.mixer.setdefault(str(b), Strip(fresh=False))

    def chain(s: Strip) -> list[int]:
        return sorted(int(k) for k, v in s.effects.items() if v is not None)

    mine: list[tuple[int, int] | None] = [(b, k) for k in chain(there)]
    n = len(mine) if place is None else sum(1 for x in mine if x and x[1] < place)
    if a == b and not copy:  # it leaves its own place first
        i = mine.index((a, slot))
        mine.pop(i)
        n -= i < n
    if len(mine) >= SLOTS:
        raise ValueError("All ten slots of that mixer track are full")
    mine.insert(n, None if copy else (a, slot))
    new = {str(k): (fx if w is None or w == (a, slot) else there.effects[str(w[1])])
           for k, w in enumerate(mine)}  # fmt: skip
    if copy:
        i = str(mine.index(None))
        new[i] = fx.model_copy(deep=True, update={"fresh": True})
    now = {w: (b, k) for k, w in enumerate(mine) if w is not None}
    gone = {k: None for k in there.effects if k not in new}
    if a != b and not copy:
        strip.effects[str(slot)] = None
    there.effects = {**new, **gone}

    def follow(x: Automation) -> bool:
        t = x.target
        if t.on == "effect" and (t.index, t.slot) in now:
            t.index, t.slot = now[t.index, t.slot or 0]
        return True

    _automations(p, follow)

    def renamed(old: str) -> str:
        i, _, k = old.partition(":")
        x = now.get((int(i), int(k))) if k else None
        return f"{x[0]}:{x[1]}" if x else old

    _links(p, "fx", renamed)
