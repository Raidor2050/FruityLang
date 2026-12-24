"""Two hands on one song: what one changed is kept beside what the other changed.

The page saves the whole song, and so does everything else that works on it. When something changed
in between, the page's copy lacks that, and simply writing it would take the change back. So the
page says which copy it started from, and each side's own changes are put together. Where both
changed the very same thing, the hand on the page wins.
"""

# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownMemberType=false
from __future__ import annotations

import json
from collections import OrderedDict
from typing import Any

KEEP = 40  # copies a page may still have started from


def _named(*lists: list[Any]) -> bool:
    """Lists of things with an id of their own: patterns, clips, arrangements."""
    return all(isinstance(x, dict) and x.get("id") for xs in lists for x in xs)


def _notes(*lists: list[Any]) -> bool:
    return all(isinstance(x, list) for xs in lists for x in xs)


def _by_id(base: list[Any], theirs: list[Any], mine: list[Any]) -> list[Any]:
    b, t = {x["id"]: x for x in base}, {x["id"]: x for x in theirs}
    out: list[Any] = []
    for x in mine:
        i = x["id"]
        if i in t:
            out.append(merge(b.get(i, {}), t[i], x))
        elif i not in b or b[i] != x:  # new here, or gone there but worked on here
            out.append(x)
    here = {x["id"] for x in mine}
    at = 0
    for x in theirs:  # new there: after what it stands behind
        i = x["id"]
        if i in here:
            at = next(n for n, y in enumerate(out) if y["id"] == i) + 1
        elif i not in b or b[i] != x:
            out.insert(at, x)
            at += 1
    return out


def _bag(base: list[Any], theirs: list[Any], mine: list[Any]) -> list[Any]:
    """Free notes have no names: what they added comes in, what they took out goes."""
    added, gone = list(theirs), []
    for x in base:
        if x in added:
            added.remove(x)
        else:
            gone.append(x)
    out = list(mine)
    for x in gone:
        if x in out:
            out.remove(x)
    return out + [x for x in added if x not in out]


def merge(base: Any, theirs: Any, mine: Any) -> Any:
    """`mine` with what `theirs` changed since `base`."""
    if mine == theirs or theirs == base:
        return mine
    if mine == base:
        return theirs
    if isinstance(theirs, dict) and isinstance(mine, dict):
        old: dict[str, Any] = base if isinstance(base, dict) else {}  # pyright: ignore
        out: dict[str, Any] = {}
        for k in [*mine, *(k for k in theirs if k not in mine)]:  # pyright: ignore
            if k in mine and k in theirs:
                out[k] = merge(old.get(k), theirs[k], mine[k])
            elif k in mine:
                if k not in old or old[k] != mine[k]:  # not simply taken out over there
                    out[k] = mine[k]
            elif k not in old or old[k] != theirs[k]:
                out[k] = theirs[k]
        return out
    if isinstance(theirs, list) and isinstance(mine, list):
        old_list: list[Any] = base if isinstance(base, list) else []  # pyright: ignore
        lists: tuple[list[Any], ...] = (old_list, theirs, mine)
        if any(lists) and _named(*lists):
            return _by_id(*lists)
        if any(lists) and _notes(*lists):
            return _bag(*lists)
        if len(old_list) == len(theirs) == len(mine):
            return [merge(*x) for x in zip(*lists, strict=True)]
    return mine


class Copies:
    """The copies of the song pages may have started from, by what they were called."""

    def __init__(self) -> None:
        self._kept: OrderedDict[str, tuple[int, str]] = OrderedDict()

    def keep(self, name: str, song: int, doc: dict[str, Any]) -> str:
        self._kept[name] = song, json.dumps(doc)
        while len(self._kept) > KEEP:
            self._kept.popitem(last=False)
        return name

    def get(self, name: str) -> tuple[int, dict[str, Any]] | None:
        got = self._kept.get(name)
        return (got[0], json.loads(got[1])) if got else None
