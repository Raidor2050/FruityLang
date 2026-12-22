"""Trying arrangements out by ear, one straight after the other.

FL takes seconds to open a project and has no command to switch arrangements. So the song's
arrangements and a handful of new ones are laid out one after another in a project of their own,
which FL opens once. Going to another one is then only a jump: FL loops those bars, and the next
arrangement is heard at once, from the same place in the song. The song itself isn't touched
until one is picked.
"""

from __future__ import annotations

import contextlib
import math
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.flp import build as B
from fruitylang.paths import fruity_home
from fruitylang.studio import arrange, model
from fruitylang.studio.edits import new_id
from fruitylang.studio.player import Player

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

GAP = 4  # bars of silence, so nothing rings on into the next one
ROOM = model.MAX_BARS - GAP
MORE = 5  # new ones per go
SUFFIX = " tryouts"


@dataclass
class Try:
    arr: model.Arrangement  # its content, starting at bar 0
    form: str
    new: bool
    first: int = 0  # where it is in the tape
    bars: int = 0
    sections: list[model.Section] | None = None

    def show(self) -> dict[str, Any]:
        return {
            "id": self.arr.id, "name": self.arr.name, "new": self.new, "bars": self.bars,
            "sections": [s.model_dump() for s in self.sections or []],
            # audio only FL has
            "missing": any(not o.automation and not o.sound for o in self.arr.outside),
        }  # fmt: skip


class Tryouts:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.tries: list[Try] = []
        self.patterns: list[model.Pattern] = []
        self.tape = model.Project()
        self.song = ""  # whose they are
        self.at: int | None = None
        self.opened = False
        self._lock = threading.RLock()
        self._wrote: tuple[Path, int] | None = None
        self.player = Player(
            studio.engine.raw, lambda: self.tape, self._emit, lambda: True
        )  # fmt: skip
        # by itself, FruityLang needs nothing opened: going to another one is only a jump
        self.player.here, self.player.here_now = studio.here, lambda: studio.engine.apart

    def state(self) -> dict[str, Any]:
        return {
            "tries": [t.show() for t in self.tries], "at": self.at, "song": self.song,
            "open": self.showing(), "playing": self.player.playing,
        }  # fmt: skip

    def _emit(self, event: dict[str, Any]) -> None:
        """The player counts bars of the tape; everyone else counts bars of the arrangement."""
        t = self.tries[self.at] if self.at is not None and self.at < len(self.tries) else None
        first = t.first if t else 0
        if event["event"] == "tick":
            event = {**event, "event": "tryout", "i": self.at, "bar": event["bar"] - first}
        elif event["event"] == "player":
            event = {**event, "mode": "tryout", "bar": event["bar"] - first, "i": self.at}
        self.studio.emit(event)

    # ── making them ───────────────────────────────────────────────────────

    def start(
        self, form: str | None = None, length: str | None = None, seed: int | None = None
    ) -> dict[str, Any]:
        """The song's own arrangements and new ones, opened in FL ready to flip through."""
        s = self.studio
        self.stop()
        with self._lock:
            with s.lock:
                if s.files.ours():
                    with contextlib.suppress(Exception):
                        s.mirror.pull()
                song = s.project.model_copy(deep=True)
            self.make(song, s.names(), random.Random(seed), form, length)
            self.opened = False
            if s.engine.apart:
                self.opened = s.here.able
            elif not s.engine.fake:
                self.opened = bool(s.files.open(self._build(song))["opened"])
        return self.state()

    def make(
        self, song: model.Project, names: dict[str, str], rnd: random.Random,
        form: str | None = None, length: str | None = None,
    ) -> None:  # fmt: skip
        tries: list[Try] = []
        for a in song.every():
            if a.clips or a.automation:
                one = song.model_copy(deep=True)
                one.show(a.id)
                tries.append(Try(a.model_copy(deep=True), a.name, False,
                                 sections=arrange.sections(one)))  # fmt: skip
        # the open one first, then at most two others: the new ones need room
        tries.sort(key=lambda t: t.arr.id != song.arrangement)
        tries = tries[:3]
        work = song.model_copy(deep=True)
        taken, used = {a.name for a in song.arrangements}, {t.form for t in tries}
        choices = [f for f in arrange.forms(song.genre) if f not in used]
        rnd.shuffle(choices)
        real = set(arrange.known(song.genre))
        own = set(arrange.FORMS.get(song.genre, {})) | real
        choices.sort(key=lambda f: f not in own)
        for i in range(MORE):
            one = work.model_copy(deep=True)
            one.take = arrange.signature(one)  # written over in this copy, not set aside
            pick = form or (choices[i % len(choices)] if choices else None)
            arrange.shuffle(one, names, rnd, form=pick, length=length, most=72)
            made = next(a for a in one.every() if a.id == one.arrangement)
            made = made.model_copy(deep=True, update={"id": new_id("arr")})
            made.name = arrange.free(arrange.base_name(made.name), taken)
            taken.add(made.name)
            tries.append(Try(made, pick or made.name, True, sections=made.sections))
            work.patterns = one.patterns  # builds and fills made for one serve the next
        self._lay_out(song, work.patterns, tries)

    def _lay_out(
        self, song: model.Project, patterns: list[model.Pattern], tries: list[Try]
    ) -> None:
        tape = song.model_copy(deep=True)
        tape.name = song.name[:40] + SUFFIX
        tape.patterns = [p.model_copy(deep=True) for p in patterns]
        tape.arrangements = [model.Arrangement(id="tape", name="Tryouts")]
        tape.arrangement = "tape"
        tape.clips, tape.automation, tape.outside, tape.sections = [], [], [], []
        tape.lanes, tape.loop, tape.span = [], True, None
        kept: list[Try] = []
        at, off = 0, 0
        for t in tries:
            t.bars = math.ceil(max(x.start + x.bars for x in (*t.arr.clips, *t.arr.automation)))
            if at + t.bars > ROOM or off + len(t.arr.lanes) > B.TRACKS:
                continue
            t.first = at
            # every one on tracks of its own, with the mutes it has
            tape.lanes += [x.model_copy() for x in t.arr.lanes]
            for c in t.arr.clips:
                tape.clips.append(
                    c.model_copy(
                        update={"id": new_id("c"), "start": c.start + at, "lane": c.lane + off}
                    )
                )
            for a in t.arr.automation:
                new = a.model_copy(deep=True)
                new.id, new.name = new_id("a"), f"{a.name} {len(kept) + 1}"
                new.start, new.lane = a.start + at, a.lane + off
                tape.automation.append(new)
            tape.sections.append(model.Section(name=t.arr.name, start=at, bars=t.bars))
            kept.append(t)
            at = math.ceil((at + t.bars + GAP) / 4) * 4
            off += len(t.arr.lanes)
        while len(tape.lanes) < 8:
            tape.lanes.append(model.Lane(name=f"Track {len(tape.lanes) + 1}"))
        self.tape, self.tries, self.patterns = tape, kept, tape.patterns
        self.song, self.at = song.name, None

    def _build(self, song: model.Project) -> Path:
        files = self.studio.files
        with self.studio.lock:
            base, _real = files.base()
            out = files.to_song(self.tape, base, song.tempo or 130.0, {})
            data = B.build(out, base, files.blank())
        folder = fruity_home() / "Projects" / files.safe_name(song.name)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{files.safe_name(self.tape.name)}.flp"
        n = 2
        # the last tryouts may go, unless something was saved over them in FL
        while path.exists() and self._wrote != (path, path.stat().st_mtime_ns):
            path = folder / f"{files.safe_name(self.tape.name)} {n}.flp"
            n += 1
        path.write_bytes(data)
        self._wrote = (path, path.stat().st_mtime_ns)
        return path

    # ── hearing them ──────────────────────────────────────────────────────

    def showing(self) -> bool:
        """Does FL have the tryouts open?"""
        if not self.tries or not self.opened:
            return False
        if self.studio.engine.apart:
            return self.studio.project.name == self.song
        return self.studio.files.title() == self.tape.name

    def play(self, i: int, bar: int | None = None) -> dict[str, Any]:
        """Hear one. While another is playing, carry on from the same bar of this one."""
        if not 0 <= i < len(self.tries):
            raise ValueError(f"there's no tryout {i}")
        s, t = self.studio, self.tries[i]
        with self._lock:
            if not self.player.playing and not self.showing():
                raise ValueError("The tryouts aren't open in FL. Press Try again")
            s.player.stop()
            old = self.tries[self.at] if self.at is not None else t
            if bar is None:
                bar = max(0, self.player.bar - old.first) if self.player.playing else 0
            start = t.first + (bar if bar < t.bars else 0)
            self.at = i
            if self.player.playing:
                self.player.jump((t.first, t.bars), start)
            else:
                self.tape.span = (t.first, t.bars)
                self.player.play("song", start)
        return {"at": i, "bar": start - t.first}

    def stop(self) -> None:
        self.player.stop()

    # ── picking one ───────────────────────────────────────────────────────

    def use(self, i: int) -> dict[str, Any]:
        """Make it the song's open arrangement (a new one joins the others)."""
        if not 0 <= i < len(self.tries):
            raise ValueError(f"there's no tryout {i}")
        s, t = self.studio, self.tries[i]
        self.stop()
        with s.lock:
            song = s.project.model_copy(deep=True)
            if song.name != self.song:
                raise ValueError("These were made for another song")
            if not t.new:
                song.show(t.arr.id)
            else:
                used = {c.pattern for c in t.arr.clips}
                have = {p.id for p in song.patterns}
                song.patterns += [p for p in self.patterns if p.id in used - have]
                missing = used - {p.id for p in song.patterns}
                if missing:
                    raise ValueError("Some of its patterns were deleted since. Press Try again")
                arrange.add(song, t.arr.name, copy=False)
                for k in ("lanes", "clips", "automation", "sections"):
                    setattr(song, k, [x.model_copy(deep=True) for x in getattr(t.arr, k)])
                names = {a.name for a in song.all_automation()}
                names -= {a.name for a in song.automation}
                for a in song.automation:
                    a.id, a.name = new_id("a"), arrange.free(a.name, names)
                    names.add(a.name)
                t.new, t.arr.id = False, song.arrangement
            out = s.put(song.model_dump(), follow=False)
        self.back()
        return {**out, **s.forms()}

    def back(self) -> None:
        """Give FL the song itself again, when it still has the tryouts open."""
        self.stop()
        if self.studio.engine.fake or self.studio.engine.apart or not self.showing():
            return
        threading.Thread(target=self._reopen, name="fruity-back", daemon=True).start()

    def _reopen(self) -> None:
        with contextlib.suppress(Exception):
            time.sleep(0.05)
            self.studio.files.open()
