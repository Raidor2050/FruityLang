"""The hand in FL: what's changed here is changed there too, at once and without a file.

FL's scripts can set steps, levels, names, colours, mutes, the tempo, knobs, and how much of an
effect is mixed in. They can't place a clip, write the piano roll or load a plugin: those need a
project file, and FL holds everything up for seconds while it opens one. So every change is looked
at here first. When FL can be told all of it, the song and FL are in step again (`at`) and no file
is needed; otherwise FL is told what it can be, and the file brings the rest later (files.py).

It works on a thread of its own: FruityLang never waits for FL, and while FL is slow only the last
state of the song matters. What was sent is remembered (`sent`), so that it isn't taken for
something the user did in FL when it comes back with FL's own save (mirror.py).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import TYPE_CHECKING, Any

from fruitylang.studio import model

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.studio")
Call = tuple[str, dict[str, Any]]
STEPS = 512  # as many as FL's step sequencer has
KEEP = 40  # values remembered per thing sent
NEAR = 0.002


def _number(color: str) -> int:
    return int(color.lstrip("#"), 16)


def _row(pat: model.Pattern, key: str) -> tuple[list[int], list[int]]:
    """A velocity and a note for every step of one channel."""
    pad = [0] * pat.steps()
    vel = (pat.rows.get(key, []) + pad)[: pat.steps()]
    pitch = (pat.notes.get(key, []) + pad)[: pat.steps()]
    return vel, [n or model.ROOT for n in pitch]


def played(notes: list[Any]) -> list[tuple[int, int, int]] | None:
    """Notes of a project file as steps: (step, note, velocity). None: they're more than that."""
    if any(abs(n[0] - round(n[0])) > 0.02 or n[1] > 1.02 for n in notes):
        return None
    return sorted((round(n[0]), int(n[2]), int(n[3])) for n in notes)


def _alike(a: Any, b: Any) -> bool:
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) < NEAR
    return a == b


class Hand:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.at = ""  # the song as FL has it in memory, when that's more than its file has
        self.sent: dict[tuple[str, ...], list[tuple[float, Any]]] = {}
        self._told: model.Project | None = None  # the song FL was last told of
        self._all = False  # and that was all there is to it
        self._had: model.Project | None = None  # the song when FL last had all of it
        self._from: model.Project | None = None  # the song at the start of what's to be told
        self._calls: list[Call] = []
        self._wake, self._idle = threading.Event(), threading.Event()
        self._idle.set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = False

    # ── is FL in step ─────────────────────────────────────────────────────

    def has(self, mark: str) -> bool:
        return bool(self.at) and self.at == mark

    def agreed(self, song: model.Project) -> None:
        """FL has exactly this, in memory at least."""
        self.at, self._told, self._all = self.studio.files.fingerprint(song), song, True

    def forget(self) -> None:
        """FL closed the project or opened it again: only the file counts."""
        self.at, self._told, self._all = "", None, False
        self.sent.clear()

    def lacks(self) -> str:
        """What FL doesn't have yet, in a few words."""
        a, b = self._had, self.studio.project
        if a is None or a.linked != b.linked:
            return "what's new"
        out: list[str] = []
        if [(r.sound, r.knobs) for r in a.rack] != [(r.sound, r.knobs) for r in b.rack]:
            out.append("new sounds")
        if [
            (k, n, f and f.preset) for k, s in sorted(a.mixer.items()) for n, f in s.effects.items()
        ] != [
            (k, n, f and f.preset) for k, s in sorted(b.mixer.items()) for n, f in s.effects.items()
        ]:
            out.append("new effects")
        if [(p.id, p.roll, p.bars) for p in a.patterns] != [
            (p.id, p.roll, p.bars) for p in b.patterns
        ]:
            out.append("new notes")
        if a.clips != b.clips or a.automation != b.automation or a.arrangement != b.arrangement:
            out.append("changes in the playlist")
        if not out:
            return "what's new"
        return out[0] if len(out) == 1 else f"{', '.join(out[:-1])} and {out[-1]}"

    def saved(self, when: float) -> bool:
        """FL's file was written at `when`. Is all that was sent in it? What is, is done with."""
        for key, some in list(self.sent.items()):
            left = [(t, v) for t, v in some if t >= when - 0.3]
            if left:
                self.sent[key] = left
            else:
                self.sent.pop(key, None)
        return not self.sent

    # ── telling FL ────────────────────────────────────────────────────────

    def follow(self, old: model.Project, new: model.Project, calls: list[Call]) -> None:
        """The song went from `old` to `new`. `calls`: what's known to be needed for that."""
        with self._lock:
            if self._from is None:
                self._from = old
            self._calls += calls
            self._idle.clear()
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="fl-hand", daemon=True)
                self._thread.start()
        self._wake.set()

    def settle(self, seconds: float = 3.0) -> bool:
        """Wait until FL has been told everything."""
        return self._idle.wait(seconds)

    def close(self) -> None:
        self._stop = True
        self._wake.set()

    def _run(self) -> None:
        while not self._stop:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                old, self._from = self._from, None
                calls, self._calls = self._calls, []
            if old is not None and not self._stop:
                try:
                    self._tell(old, self.studio.project, calls)
                except Exception as e:  # FL is busy or gone: the file brings it
                    log.info("FL wasn't told: %s", e)
            with self._lock:
                if self._from is None:
                    self._idle.set()
            self.studio.mirror.tell_sync()

    def _tell(self, old: model.Project, new: model.Project, calls: list[Call]) -> None:
        s = self.studio
        if old.linked != new.linked or s.engine.fake or s.files.busy or not s.files.ours():
            return
        # edits come faster than FL is told: it may have some of these already
        old = self._told if self._told is not None and self._told.linked == new.linked else old
        in_step = (old is self._told and self._all) or not s.files.stale(old)
        self._had = old if in_step else self._had
        rest, slots = self.reached(old, new), self.slots(old, new)
        more, rows = self.labels(old, new), self.steps(old, new)
        s.engine.newest.flush()
        now, failed = time.time(), False
        for r in s.engine.many(calls + more) if calls or more else []:
            if isinstance(r, Exception):
                failed = True
                log.info("FL refused: %s", r)
        for n, some in rows:
            failed = not self._write(n, some) or failed
        if slots and not self._mixed(slots):
            s.files.sync()  # FL's script is from before this: it opens the song again
            return
        if model.silent_lanes(old.lanes) != model.silent_lanes(new.lanes) and not s.tell_lanes(new):
            failed = True
        self._note(old, new, now)
        s.natives.pay()
        mark = s.files.fingerprint(new) if in_step and not failed else ""
        if mark and s.files.fingerprint(rest) == mark:
            self.at, self._told, self._all, self._had = mark, new, True, new
        elif not failed:
            self._told, self._all = new, False
        else:
            self.at = ""

    def _write(self, n: int, rows: list[dict[str, Any]]) -> bool:
        """Steps into one of FL's patterns. FL writes into the pattern it's on, so it goes there
        and back again; not while it's playing that pattern, which would be heard."""
        raw = self.studio.engine.raw
        try:
            now = raw("transport.get_state", {})
            if now["playing"] and now["loop"] == "pattern" and now["pattern"] != n:
                return False
            back = raw("patterns.select", {"index": n})["before"]["index"]
            try:
                raw("patterns.write", {"index": n, "rows": rows})
            finally:
                if back != n:
                    raw("patterns.select", {"index": back, "back": True})
        except Exception as e:
            log.info("FL's steps: %s", e)
            return False
        return True

    def _mixed(self, slots: list[Call]) -> bool:
        for (_, want), got in zip(slots, self.studio.engine.many(slots), strict=False):
            if isinstance(got, Exception):
                log.info("FL's effect: %s", got)
                return False
            if abs(got["mix"] / 12800 - want["mix"]) > 0.01 or bool(got["on"]) != want["on"]:
                log.info("FL's effect is at %s, not %s", got, want)
                return False
        return True

    def steps(
        self, old: model.Project, new: model.Project
    ) -> list[tuple[int, list[dict[str, Any]]]]:
        """Per pattern of FL's, the channels whose steps changed."""
        was = {p.id: p for p in old.patterns}
        out: list[tuple[int, list[dict[str, Any]]]] = []
        for pat in new.patterns:
            before = was.get(pat.id)
            rows = self._rows(before, pat) if before is not None and before != pat else []
            if rows and (n := self.studio.mirror.number(pat.id)) is not None:
                out.append((n, rows))
        return out

    def labels(self, old: model.Project, new: model.Project) -> list[Call]:
        """The tempo, names and colours."""
        out: list[Call] = []
        if new.tempo and new.tempo != old.tempo:
            out.append(("transport.set_tempo", {"bpm": new.tempo}))
        was = {p.id: p for p in old.patterns}
        for pat in new.patterns:
            before = was.get(pat.id)
            if before is None or before == pat:
                continue
            n = self.studio.mirror.number(pat.id)
            if n is None:
                continue
            if pat.name != before.name:
                out.append(("patterns.set_name", {"index": n, "name": pat.name}))
            if pat.color != before.color:
                out.append(("patterns.set_color", {"index": n, "color": _number(pat.color)}))
        for i, (a, b) in enumerate(zip(old.lanes, new.lanes, strict=False)):
            if a.name != b.name:
                out.append(("playlist.set_name", {"index": i + 1, "name": b.name}))
        for i, (a, b) in enumerate(zip(old.rack, new.rack, strict=False)):
            if a.color != b.color and b.color:
                out.append(("channels.set_color", {"index": i, "color": _number(b.color)}))
        for key, b in new.mixer.items():
            a = old.mixer.get(key)
            if b.color and (a is None or a.color != b.color):
                out.append(("mixer.set_color", {"index": int(key), "color": _number(b.color)}))
        return out

    @staticmethod
    def _rows(old: model.Pattern, new: model.Pattern) -> list[dict[str, Any]]:
        if old.bars != new.bars or new.steps() > STEPS:
            return []
        out: list[dict[str, Any]] = []
        for key in sorted({*old.rows, *new.rows}, key=int):
            if key in old.roll or key in new.roll or _row(old, key) == _row(new, key):
                continue  # what's in the piano roll isn't steps
            vel, pitch = _row(new, key)
            out.append({"index": int(key), "vel": vel, "pitch": pitch})
        return out

    @staticmethod
    def slots(old: model.Project, new: model.Project) -> list[Call]:
        """Effects turned on or off, or mixed in more or less."""
        out: list[Call] = []
        for key, strip in new.mixer.items():
            had = old.mixer.get(key, model.Strip()).effects
            for slot, b in strip.effects.items():
                a = had.get(slot)
                if a is None or b is None or a.preset != b.preset or (a.mix, a.on) == (b.mix, b.on):
                    continue
                out.append(
                    ("mixer.slot", {"index": int(key), "slot": int(slot), "mix": b.mix, "on": b.on})
                )
        return out

    def reached(self, old: model.Project, new: model.Project) -> model.Project:
        """The song FL ends up with, when all it can be told live is told."""
        x = old.model_copy()  # copies of what's changed below, nothing more: songs get big
        x.tempo = new.tempo
        x.rack = [r.model_copy() for r in old.rack]
        x.lanes = [t.model_copy() for t in old.lanes]
        x.patterns = [
            p.model_copy(update={"rows": dict(p.rows), "notes": dict(p.notes)})
            for p in old.patterns
        ]
        x.mixer = {
            k: s.model_copy(
                update={"effects": {n: f and f.model_copy() for n, f in s.effects.items()}}
            )
            for k, s in old.mixer.items()
        }
        for a, b in zip(x.rack, new.rack, strict=False):
            for k in ("name", "color", "insert", "volume", "pan"):
                if getattr(b, k) or k in ("insert", "volume", "pan"):
                    setattr(a, k, getattr(b, k))
        for key, b in new.mixer.items():
            a = x.mixer.setdefault(key, model.Strip(fresh=False))
            for k in ("name", "color", "volume", "pan", "mute", "solo"):
                if getattr(b, k) is not None and (b.color or k != "color"):
                    setattr(a, k, getattr(b, k))
            for slot, fx in b.effects.items():
                if fx is None:
                    a.effects.setdefault(slot, None)
                elif (had := a.effects.get(slot)) is not None:
                    had.mix, had.on = fx.mix, fx.on
        for a, b in zip(x.lanes, new.lanes, strict=False):
            a.name, a.mute, a.solo = b.name, b.mute, b.solo
        now = {p.id: p for p in new.patterns}
        for a in x.patterns:
            b = now.get(a.id)
            if b is None or self.studio.mirror.number(a.id) is None:
                continue
            for row in self._rows(a, b):
                key = str(row["index"])
                a.rows.pop(key, None)
                a.notes.pop(key, None)
                if key in b.rows:
                    a.rows[key] = b.rows[key]
                if key in b.notes:
                    a.notes[key] = b.notes[key]
            a.name, a.color, a.made = b.name, b.color, b.made
        return x

    # ── what comes back ───────────────────────────────────────────────────

    def _note(self, old: model.Project, new: model.Project, when: float) -> None:
        def add(value: Any, *key: str) -> None:
            some = self.sent.setdefault(key, [])
            some.append((when, value))
            del some[:-KEEP]

        for i, (a, b) in enumerate(zip(old.rack, new.rack, strict=False)):
            for k in ("name", "color", "insert", "volume", "pan"):
                if getattr(a, k) != getattr(b, k):
                    add(getattr(b, k), "channel", str(i), k)
        for key, b in new.mixer.items():
            a = old.mixer.get(key, model.Strip())
            for k in ("name", "color", "volume", "pan"):
                if getattr(a, k) != getattr(b, k):
                    add(getattr(b, k), "insert", key, k)
            for slot, fx in b.effects.items():
                had = a.effects.get(slot)
                if fx and had and (had.mix, had.on) != (fx.mix, fx.on):
                    add((round(fx.mix, 2), fx.on), "insert", key, "mix", slot)
        was = {p.id: p for p in old.patterns}
        for b in new.patterns:
            a = was.get(b.id)
            if a is None or a == b:
                continue
            for k in ("name", "color"):
                if getattr(a, k) != getattr(b, k):
                    add(getattr(b, k), "pattern", b.id, k)
            for row in self._rows(a, b):
                steps = [
                    (s, n, v)
                    for s, (v, n) in enumerate(zip(row["vel"], row["pitch"], strict=True))
                    if v
                ]
                add(steps, "pattern", b.id, "notes", str(row["index"]))

    def _ours(self, value: Any, *key: str) -> bool:
        return any(_alike(v, value) for _, v in self.sent.get(key, []))

    def without_ours(
        self, old: dict[str, Any], new: dict[str, Any], ids: dict[str, Any]
    ) -> dict[str, Any]:
        """FL's file, with everything that only came from here as it was: what's left to see is
        what the user did in FL. The song here may have moved on since it was sent."""
        if not self.sent:
            return new
        was = {c["id"]: c for c in old["channels"]}
        chans = [dict(c) for c in new["channels"]]
        index = {str(c["id"]): str(i) for i, c in enumerate(chans)}
        for i, c in enumerate(chans):
            for k in ("name", "color", "insert", "volume", "pan"):
                if c["id"] in was and self._ours(c[k], "channel", str(i), k):
                    c[k] = was[c["id"]][k]
        inserts = {i: dict(s) for i, s in new["inserts"].items()}
        for i, s in inserts.items():
            a = old["inserts"].get(i)
            if a is None:
                continue
            for k in ("name", "color", "volume", "pan"):
                if self._ours(s[k], "insert", i, k):
                    s[k] = a[k]
            if "mix" in a and "mix" in s:
                s["mix"] = {
                    n: a["mix"][n]
                    if n in a["mix"] and self._ours((round(v[0], 2), v[1]), "insert", i, "mix", n)
                    else v
                    for n, v in s["mix"].items()
                }
        pats: dict[str, Any] = {}
        for n, p in new["patterns"].items():
            a, pid = old["patterns"].get(n), ids["patterns"].get(n, "")
            p = {**p, "notes": dict(p["notes"])}
            pats[n] = p
            if a is None:
                continue
            for k in ("name", "color"):
                if self._ours(p[k], "pattern", pid, k):
                    p[k] = a[k]
            for chan in {*a["notes"], *p["notes"]}:
                steps = played(p["notes"].get(chan, []))
                key = ("pattern", pid, "notes", index.get(chan, ""))
                if steps is not None and any(steps == v for _, v in self.sent.get(key, [])):
                    if chan in a["notes"]:
                        p["notes"][chan] = a["notes"][chan]
                    else:
                        p["notes"].pop(chan, None)
        return {**new, "channels": chans, "inserts": inserts, "patterns": pats}
