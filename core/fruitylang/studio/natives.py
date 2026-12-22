"""FL's own plugins in the song: their knobs belong to the song, and FL follows.

Turned here, a knob is heard at once (our stand-in, see stock.py), kept in the song and, when FL has
the song, turned there too. When FL is closed, busy or has another project, the turn is owed
(`late` on the channel or effect) and made good as soon as FL has the song (`pay`). Turned in FL's
own window, it comes into the song (`listen`), unless something of ours is still on its way there.
"""

# pyright: basic
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.studio import assets, catalog, model, stock, suite

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.natives")

CALM = 1.5  # s after a turn of ours before what FL says about knobs is news
NEAR = 0.01  # FL rounds: closer than this is the same place

Item = model.Instrument | model.Effect


def at_of(index: int, slot: int) -> str:
    return f"ch:{index}" if slot < 0 else f"fx:{index}:{slot}"


def place(at: str) -> tuple[int, int]:
    kind, *where = at.split(":")
    return int(where[0]), int(where[1]) if kind == "fx" else -1


def _beside(sound: str) -> list[catalog.Item]:
    """The samples in the same folder: the "presets" of a channel that plays one."""
    p = Path(sound)
    if p.suffix.lower() not in assets.SAMPLE_EXT or not p.is_file():
        return []
    some = sorted(x for x in p.parent.iterdir() if x.suffix.lower() in assets.SAMPLE_EXT)
    return [catalog.Item("instrument", x.stem, x.stem, "", str(x)) for x in some]


def item(p: model.Project, at: str) -> Item | None:
    index, slot = place(at)
    if slot < 0:
        return p.rack[index] if 0 <= index < len(p.rack) else None
    strip = p.mixer.get(str(index))
    return strip.effects.get(str(slot)) if strip else None


def what(it: Item | None) -> tuple[str, str] | None:
    """(plugin, preset) when it's one of FL's own."""
    if it is None:
        return None
    if isinstance(it, model.Instrument):
        return stock.what(it.sound) if it.sound else None
    return stock.what(it.preset, it.name)


def every(p: model.Project) -> list[tuple[str, Item, tuple[str, str]]]:
    """All of FL's plugins in the song, and where they are."""
    rows: list[tuple[str, Item]] = [(f"ch:{i}", r) for i, r in enumerate(p.rack)]
    rows += [
        (f"fx:{k}:{n}", fx) for k, s in p.mixer.items() for n, fx in s.effects.items() if fx
    ]  # fmt: skip
    return [(at, it, w) for at, it in rows if (w := what(it)) is not None]


def item_name(p: model.Project, at: str) -> str:
    it = item(p, at)
    return it.name if it is not None else at


class Natives:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self._turned: dict[str, float] = {}  # where -> when a knob of it was last turned here
        self._mute: set[str] = set()  # plugins FL didn't answer about: not asked again

    def _fl(self, busy: bool = False) -> bool:
        """Has FL this song, and time for a question?"""
        s = self.studio
        return bool(s.engine.link()) and (busy or not s.files.busy) and s.files.ours()

    # ── what a panel shows ────────────────────────────────────────────────

    def params(
        self, index: int, slot: int, start: int = 0, find: str = "",
        whole: bool = False, light: bool = False,
    ) -> dict[str, Any]:  # fmt: skip
        """A plugin's knobs. One of FL's in the song: as the song has them, with FL's own answer
        when it's there. Anything else only FL knows. `whole`: every knob at once, as the song has
        them, without asking FL. `light`: only where they stand."""
        ask = {"index": index, "slot": slot, "find": find, "start": start}
        at = at_of(index, slot)
        it = item(self.studio.project, at)
        w = what(it)
        if w is None or it is None:
            return self.studio.engine.raw("plugin.params", ask)
        fl = self._fl()
        if light:
            return {"values": stock.values(*w, it.knobs)}
        if whole and (out := stock.params(*w, it.knobs, start, find, 4096)):
            return {**out, "fl": fl, **self.sounds(it, w)}
        if fl and w[0] not in self._mute:
            try:
                got = self.studio.engine.raw("plugin.params", ask)
            except Exception as e:
                log.info("%s: FL doesn't say: %s", w[0], e)
                self._mute.add(w[0])
            else:
                if not it.knobs and not it.late:
                    all_ = not start and not find and got["more"] is None
                    stock.learn(*w, got["plugin"], got["params"], start, all_)
                rows = self._ours(at, w, got["params"])
                stock.worded(w[0], rows)
                return {**got, "params": rows, "fl": True, "sure": True, **self.sounds(it, w)}
        out = stock.params(*w, it.knobs, start, find)
        if out is None:
            raise ValueError("Its knobs show here once FL Studio has had this song open")
        return {**out, "fl": fl, **self.sounds(it, w)}

    def _ours(self, at: str, w: tuple[str, str], rows: list[dict[str, Any]]) -> list[Any]:
        """FL's rows. Turned in FL, they come into the song; turned here a moment ago, or not
        there yet, they stand as the song has them."""
        self._adopt(at, w, rows)
        it = item(self.studio.project, at)
        busy = time.monotonic() - self._turned.get(at, 0) < CALM
        out: list[Any] = []
        for r in rows:
            v = it.knobs.get(str(r["param"])) if it else None
            if v is None or not (busy or (it and it.late)) or abs(v - r["value"]) < NEAR:
                out.append(r)
            else:
                out.append({**r, "value": v, "text": stock.text(w[0], str(r["param"]), v)})
        return out

    def _adopt(self, at: str, w: tuple[str, str], rows: list[dict[str, Any]]) -> bool:
        s = self.studio
        if time.monotonic() - self._turned.get(at, 0) < CALM or s.turns.fl:
            return False  # automation moves knobs while FL plays
        with s.lock:
            it = item(s.project, at)
            if it is None or it.late or it.fresh or what(it) != w:
                return False
            if not stock.known(*w) and not it.knobs:
                return False
            now, moved = stock.values(*w, it.knobs), {}
            for r in rows:
                n, v = str(r["param"]), float(r["value"])
                a = now.get(n)
                if (
                    a is None
                    or not 0 <= v <= 1
                    or abs(a - v) < NEAR
                    or stock.text(w[0], n, a) == r["text"]
                ):
                    continue
                moved[n] = v
            if not moved:
                return False
            p = s.project.model_copy(deep=True)
            mine = item(p, at)
            if mine is None:
                return False
            mine.knobs = {**mine.knobs, **moved}
            s.adopt(p)
        for n, v in moved.items():
            s.here.turn(at, n, v)
        return True

    def listen(self, some: list[str], *, busy: bool = False) -> None:
        """FL's file says these were changed there: what are they now?"""
        for at in some:
            w = what(item(self.studio.project, at))
            if w is None or w[0] in self._mute or not self._fl(busy):
                continue
            index, slot = place(at)
            start: int | None = 0
            try:
                while start is not None:
                    ask = {"index": index, "slot": slot, "start": start}
                    got = self.studio.engine.raw("plugin.params", ask)
                    self._adopt(at, w, got["params"])
                    start = got["more"] if (got["more"] or 0) < 256 else None
            except Exception as e:
                log.info("%s: %s", at, e)
                self._mute.add(w[0])

    def without(self) -> list[str]:
        """The effects that are left out when the song plays here."""
        return sorted({
            it.name.split(":")[0]
            for _, it, _ in every(self.studio.project)
            if isinstance(it, model.Effect) and it.on and it.mix > 0
            and not self.sounds(it, what(it) or ("", ""))["here"]
        })  # fmt: skip

    @staticmethod
    def sounds(it: Item, w: tuple[str, str]) -> dict[str, Any]:
        """What plays in its place here, in words."""
        if isinstance(it, model.Instrument):
            from fruitylang.studio.here import Here

            near = Here.like(it.name, it.sound) if suite.plugins() else None
            if near is None:  # it makes no sound: nothing is missing here
                return {"here": "FruityLang" if suite.plugins() else "", "same": True}
            return {"here": suite.plugins()[near[0]]["presets"][near[1]]["name"], "same": False}
        near = stock.stand(it.preset, it.name, it.knobs) if suite.plugins() else None
        if near is None:
            return {"here": "", "same": False}
        name = "" if near[0] == "stand" else (suite.by_name(near[0]) or {"name": ""})["name"]
        return {
            "here": name or "FruityLang",
            "same": near[0] == "stand" and w[0] not in stock.LOOSE,
        }

    # ── a knob ────────────────────────────────────────────────────────────

    def turning(self, at: str) -> None:
        self._turned[at] = time.monotonic()

    def set(self, index: int, slot: int, param: int, value: float) -> dict[str, Any]:
        """A knob, for good: heard, kept in the song, and turned in FL."""
        s, at = self.studio, at_of(index, slot)
        w = what(item(s.project, at))
        if w is None:
            args = {"index": index, "slot": slot, "param": param, "value": value}
            return s.engine.raw("plugin.set", args)
        p = stock.about(w[0])
        listed = {n for n, _ in p["knobs"]} if p else set()
        if p and listed and max(listed) + 1 == len(listed) < 128 and param not in listed:
            raise ValueError(f"{p['name']} has no knob {param}")
        value = max(0.0, min(1.0, float(value)))
        s.turn(at, str(param), value)
        with s.lock:
            song = s.project.model_copy(deep=True)
            it = item(song, at)
            if it is not None:
                it.knobs[str(param)] = value
                s.put(song.model_dump())
        return {"value": value, "text": stock.text(w[0], str(param), value)}

    def preset(self, index: int, slot: int, by: int) -> dict[str, Any]:
        """The next or previous preset: here first, and FL gets it with the song. A plugin that
        isn't in the song has them only in FL."""
        s, at = self.studio, at_of(index, slot)
        it = item(s.project, at)
        w = what(it)
        kind = "instrument" if slot < 0 else "effect"
        now = (it.sound if isinstance(it, model.Instrument) else it.preset) if it else ""
        ours = suite.what(now) if now else None
        name = suite.plugins()[ours[0]]["name"].lower() if ours else w[0] if w else ""
        some = [
            i for i in catalog.items()
            if name and i.kind == kind and i.plugin.lower() == name and i.preset
        ]  # fmt: skip
        if not some and s.engine.apart:
            some = _beside(now)
        if it is None or not some:
            if s.engine.apart:
                raise ValueError("It has no presets here. Its own window may have some")
            args = {"index": index, "slot": slot, "by": by}
            return s.engine.raw("plugin.preset", args) or {}
        paths = [i.path.lower() for i in some]
        n = paths.index(now.lower()) + by if now.lower() in paths else 0 if by > 0 else -1
        new = some[n % len(some)]
        with s.lock:
            song = s.project.model_copy(deep=True)
            mine = item(song, at)
            if isinstance(mine, model.Instrument):
                mine.sound, mine.knobs, mine.state = new.path, {}, ""
                mine.source, mine.pitch = "", 0
            elif mine is not None:
                title = new.plugin if ours else f"{new.plugin}: {new.preset}"
                mine.name, mine.preset, mine.knobs, mine.state = title, new.path, {}, ""
            s.put(song.model_dump())
        return {"name": new.preset, "path": new.path}

    # ── what FL is owed ───────────────────────────────────────────────────

    def owed(self) -> bool:
        return any(it.late for _, it, _ in every(self.studio.project))

    def pay(self) -> bool:
        """Turn in FL what was turned here while it didn't have the song. True when FL has all."""
        s = self.studio
        some = [(at, dict(it.late)) for at, it, _ in every(s.project) if it.late and not it.fresh]
        if not some:
            return True
        if s.engine.fake or not self._fl():
            return False
        calls: list[tuple[str, dict[str, Any]]] = []
        for at, late in some:
            index, slot = place(at)
            calls += [
                ("plugin.set", {"index": index, "slot": slot, "param": int(k), "value": v})
                for k, v in late.items()
            ]
            self.turning(at)
        try:
            s.engine.newest.flush()
            done = s.engine.many(calls)
        except Exception as e:
            log.info("FL didn't take the knobs: %s", e)
            return False
        # one that FL refuses (a knob it hasn't got) would be refused every time
        lost = [r for r in done if isinstance(r, Exception)]
        if lost:
            log.info("FL refused %d of %d knobs: %s", len(lost), len(calls), lost[0])
            if len(lost) == len(calls) and getattr(lost[0], "code", "") == "timeout":
                return False
        with s.lock:
            for at, late in some:
                it = item(s.project, at)
                if it is not None:  # turned again meanwhile: that one is still owed
                    it.late = {k: v for k, v in it.late.items() if late.get(k) != v}
            model.save(s.project, s.path)
        return True


def made_in_fl(name: str) -> model.Effect | None:
    """An effect the user put in FL's mixer, as the song keeps it: when it's one of FL's own."""
    if stock.what("", name) is None:
        return None
    try:
        path = catalog.effect(name)
    except Exception:
        return None
    if catalog.plugin_of(path).lower() != name.lower():
        return None
    return model.Effect(name=name, preset=str(path), fresh=False)
