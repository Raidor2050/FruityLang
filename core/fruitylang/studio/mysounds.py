# ruff: noqa: E501
"""The sounds made for you: put on a channel, kept, found again by name.

`crafting.py` makes one from words. Here it goes on a part of the song, with a choice of others like
it, and what you keep goes on your own shelf ("Yours"): my-sounds.json in your FruityLang folder,
and a preset file each in "Your sounds", which FL Studio opens as well.
"""

from __future__ import annotations

import json
import random
import re
import threading
import time
from typing import TYPE_CHECKING, Any, cast

from fruitylang.paths import fruity_home
from fruitylang.studio import crafting, habits, suite, voices

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

_lock = threading.RLock()
# what was made last, for each channel: the words, and which presets it has been
_made: dict[int, dict[str, Any]] = {}


def _file() -> Any:
    return fruity_home() / "my-sounds.json"


def all_of_them() -> list[dict[str, Any]]:
    """Your sounds, the newest first."""
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(got, list):
        return []
    some = [cast("dict[str, Any]", x) for x in cast("list[Any]", got) if isinstance(x, dict)]
    return [x for x in some if isinstance(x.get("name"), str) and x.get("base") in _places()]


def _places() -> dict[str, tuple[int, int]]:
    return {
        f"{p['name']}: {s['name']}": (i, n)
        for i, p in enumerate(suite.plugins())
        if p["kind"] == "instrument"
        for n, s in enumerate(p["presets"])
    }


def _write(some: list[dict[str, Any]]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(some, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def _preset(name: str, base: str, knobs: dict[str, float]) -> Any:
    clean = re.sub(r'[<>:"/\\|?*]+', " ", name).strip(" .") or "Sound"
    out = fruity_home() / "Your sounds" / f"{clean}.fst"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(suite.fst(*_places()[base], knobs))
    return out


def by_name(text: str) -> dict[str, Any] | None:
    """One of yours that is named in what was said."""
    t = " " + " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()) + " "
    some = [x for x in all_of_them() if f" {str(x['name']).lower()} " in t]
    return max(some, key=lambda x: len(x["name"])) if some else None


def _on(studio: Studio, ch: int, base: str, knobs: dict[str, float], part: str) -> None:
    """A sound onto a channel, as loud as the part should be. One step to undo."""
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        if not 0 <= ch < len(song.rack):
            raise ValueError("That channel isn't there any more")
        ins = song.rack[ch]
        fresh = str(suite.preset_file(suite.plugins()[_places()[base][0]], _places()[base][1]))
        was, now = voices.level(part, ins.sound), voices.level(part, fresh)
        ins.volume = round(max(0.1, min(1.0, (ins.volume or voices.USUAL) * now / was)), 3)
        ins.sound, ins.knobs, ins.state, ins.fresh = fresh, dict(knobs), "", True
        studio.put(song.model_dump())


def _now(studio: Studio, ch: int) -> tuple[str, dict[str, float]] | None:
    song = studio.project
    if not 0 <= ch < len(song.rack):
        return None
    ins = song.rack[ch]
    name = voices.named(ins.sound)
    return (name, dict(ins.knobs)) if name in _places() else None


def make(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"channel", "part"?, "said"?: words, "traits"?: {trait: how much}, "how"?: "new" (the
    default), "more" (the sound that is there, further that way) or "again" (another for the same
    words)}: a new sound for that part. {"name", "traits", "base", "id"...}."""
    ch, part = int(body["channel"]), str(body.get("part") or "lead")
    how, had = str(body.get("how") or "new"), _made.get(ch)
    said = str(body.get("said") or "")[:300]
    want = {
        str(k): max(-2.0, min(2.0, float(v)))
        for k, v in cast("dict[str, Any]", body.get("traits") or {}).items()
        if k in crafting.HOW
    } or crafting.traits(said)
    if how == "again":
        if not had:
            raise ValueError("Say what it should sound like first")
        want, said = had["want"], had["said"]
        habits.liked(want, had["moved"], -0.5)  # not that one
    if not want:
        raise ValueError(
            "Say how it should sound: dark, wide, rough, like glass, like a chainsaw..."
        )
    start = None
    if how == "more":
        start = _now(studio, ch)
        if start is None:
            raise ValueError(
                "That sound isn't one of FruityLang's own. Say “make me a ... sound” for a new one"
            )
    avoid = tuple(had["bases"]) if had and how == "again" else ()
    t0 = time.monotonic()
    made = crafting.craft(
        want, part, random.randrange(1 << 30), start, habits.lean(), avoid,
        1.0 if how == "more" else crafting.TIME,
    )  # fmt: skip
    _on(studio, ch, made.base, made.knobs, part)
    usual = {**crafting.base_of(made.plugin, made.preset), **(start[1] if start else {})}
    moved = {k: v - usual.get(k, 0.5) for k, v in made.knobs.items() if k not in ("volume", "mode") and crafting.slides(k)}  # fmt: skip
    # only what the words asked for says something about how you like them
    asked = {t[0] for w in want for t in crafting.recipe(w)}
    moved = {k: v for k, v in moved.items() if k in asked and abs(v) > 0.02}
    every: dict[str, float] = {**(had["want"] if had and how == "more" else {}), **want}
    _made[ch] = {"want": every, "said": said, "moved": moved, "bases": [*avoid, made.base][-12:],
                 "name": made.name, "base": made.base, "knobs": made.knobs, "part": part}  # fmt: skip
    return {**made.as_dict(), "channel": ch, "traits": [t for t, m in sorted(want.items(), key=lambda x: -x[1]) if m > 0],
            "seconds": round(time.monotonic() - t0, 1), "tried": made.tried}  # fmt: skip


def keep(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"channel", "name"?}: what that channel sounds like now, onto your shelf."""
    ch = int(body["channel"])
    now, had = _now(studio, ch), _made.get(ch)
    if now is None:
        raise ValueError("Only sounds of FruityLang's own plugins can be kept here")
    base, knobs = now
    if had and had["base"] != base:
        had = None
    name = " ".join(str(body.get("name") or (had or {}).get("name") or "").split())[:40]
    name = name or f"My {base.split(': ', 1)[1]}"
    with _lock:
        some = all_of_them()
        key = crafting.key_of(base, knobs)
        names = {x["name"] for x in some if x["id"] != key}
        n, first = 2, name
        while name in names:
            name, n = f"{first} {n}", n + 1
        one = {
            "id": key, "name": name, "base": base, "knobs": knobs, "at": int(time.time()),
            "part": str(body.get("part") or (had or {}).get("part") or "lead"),
            "words": (had or {}).get("said", ""), "traits": [t for t, m in (had or {}).get("want", {}).items() if m > 0],
        }  # fmt: skip
        _write([one, *[x for x in some if x["id"] != key]][:2000])
    _preset(name, base, knobs)
    if had:
        habits.liked(had["want"], had["moved"], 1.0)
    return one


def use(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"channel", "id", "part"?}: one of yours on a channel."""
    one = next((x for x in all_of_them() if x["id"] == body.get("id")), None)
    if one is None:
        raise ValueError("That sound isn't on your shelf any more")
    ch, part = int(body["channel"]), str(body.get("part") or one["part"])
    _on(studio, ch, one["base"], one["knobs"], part)
    _made[ch] = {"want": dict.fromkeys(one.get("traits") or [], 1.0), "said": one.get("words", ""), "moved": {},
                 "bases": [one["base"]], "name": one["name"], "base": one["base"], "knobs": one["knobs"], "part": part}  # fmt: skip
    return {**one, "channel": ch}


def change(body: dict[str, Any]) -> list[dict[str, Any]]:
    """{"id", "name"} names one of yours; {"id", "remove": true} takes it off the shelf."""
    with _lock:
        some = all_of_them()
        one = next((x for x in some if x["id"] == body.get("id")), None)
        if one is None:
            raise ValueError("That sound isn't on your shelf any more")
        file = fruity_home() / "Your sounds" / f"{one['name']}.fst"
        if body.get("remove"):
            some.remove(one)
            file.unlink(missing_ok=True)
        else:
            name = " ".join(str(body.get("name") or "").split())[:40]
            if not name:
                raise ValueError("Give it a name")
            if any(x["name"].lower() == name.lower() and x is not one for x in some):
                raise ValueError("Another of your sounds has that name")
            file.unlink(missing_ok=True)
            one["name"] = name
            _preset(name, one["base"], one["knobs"])
        _write(some)
        return some
