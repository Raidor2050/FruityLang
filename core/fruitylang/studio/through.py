"""Hear yourself: the microphone into a mixer track, through its effects, to the speakers.

The sound engine does the work (plugins/src/mic.h). Here is which track, which microphone and how
loud, what is said when it doesn't go, and above all when it is over: a microphone never stays open
behind anyone's back. It is off at every start, when another song is opened, when its track goes,
when FL Studio plays and when the last window closes. Nothing of it is kept in the song; only the
chosen microphone and its level are remembered, never that it was on.
"""

from __future__ import annotations

import ctypes
import logging
import math
import re
import sys
import threading
import time
from typing import TYPE_CHECKING, Any

from fruitylang.setup import locate
from fruitylang.studio import model, suite

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.through")

Mic = dict[str, str]  # {"id", "name"}

LOOK = 0.2  # s between two looks at how it goes
TRACKS = 127  # of the mixer, the master among them
SOFTEST, LOUDEST = -40.0, 24.0  # dB
WORDS = {0: "opening", 1: "opening", 2: "on", 3: "howl", 4: "moved", -1: "none", -2: "denied"}
WHY = {
    "none": "No microphone was found. Plug one in, then switch this on again.",
    "denied": "Windows keeps the microphone from FruityLang. Open Settings > Privacy > Microphone "
    "and let desktop apps use it.",
    "howl": "It began to howl, so it was switched off. Use headphones, then switch it on again.",
    "moved": "The sound went to other speakers, so the microphone was switched off. Check your "
    "headphones, then switch it on again.",
    "lost": "The microphone stopped answering. Check that it's plugged in, then switch it on "
    "again.",
}
MAC_DENIED = (
    "Your Mac keeps the microphone from FruityLang. Open System Settings > Privacy & Security > "
    "Microphone and allow it."
)
NO_ENGINE = "FruityLang's sound engine isn't here, so you can't hear yourself."
GONE = "That mixer track is gone, so the microphone was switched off."
OTHER = "The microphone you chose isn't there, so this is the computer's usual one."


class Wire:
    """The microphone in the sound engine."""

    real = True

    @property
    def able(self) -> bool:
        return hasattr(suite.dll(), "lang_mic")

    def mics(self) -> list[Mic]:
        """Every microphone there is, the computer's usual one first."""
        buf = ctypes.create_string_buffer(16384)
        suite.dll().lang_mics(buf, len(buf))
        rows = [x.split("\t", 1) for x in buf.value.decode("utf-8", "replace").splitlines()]
        return [{"id": r[0], "name": r[1]} for r in rows if len(r) == 2]

    def mic(self, bus: int, which: str = "") -> None:
        """Into this mixer track. Below 0: off, and the device is let go."""
        suite.dll().lang_mic(bus, which)

    def gain(self, much: float) -> None:
        suite.dll().lang_mic_gain(ctypes.c_float(much))

    def state(self) -> tuple[int, float, float]:
        """(how it goes, the peak since the last look, ms to the speakers)"""
        to = (ctypes.c_float * 4)()
        suite.dll().lang_mic_state(to)
        return round(to[0]), float(to[1]), float(to[2])


class Pretend:
    """The simulator's microphone: no device, and a level that goes up and down."""

    real = False
    able = True

    def __init__(self) -> None:
        self.bus = -1

    def mics(self) -> list[Mic]:
        return [{"id": "sim", "name": "Simulated microphone"}]

    def mic(self, bus: int, which: str = "") -> None:
        self.bus = bus

    def gain(self, much: float) -> None:
        pass

    def state(self) -> tuple[int, float, float]:
        if self.bus < 0:
            return 0, 0.0, 0.0
        return 2, 0.3 + 0.2 * math.sin(time.monotonic() * 3), 12.0


def _plain(name: str) -> str:
    """A microphone's name as it can be compared. Browsers put "Default - " before it, and the
    maker's numbers, as in "(1234:5678)", behind it."""
    name = re.sub(r"\s*\([0-9a-f]{4}:[0-9a-f]{4}\)\s*$", "", name.casefold().strip())
    name = re.sub(r"^(default|communications)\s+-\s+", "", name)
    return " ".join(re.findall(r"\w+", name))


def pick(want: str, mics: list[Mic]) -> Mic | None:
    """The microphone someone means, by its id or by a name as a browser writes it."""
    for key in ("id", "name"):
        for m in mics:
            if m[key] == want:
                return m
    plain = _plain(want)
    if not plain:
        return None
    names = [(_plain(m["name"]), m) for m in mics]
    for name, m in names:
        if name == plain:
            return m
    # a system in another language has its own word for "Default": the name is in there somewhere
    inside = [(len(n), i) for i, (n, _) in enumerate(names) if n and f" {n} " in f" {plain} "]
    if inside:
        return mics[max(inside, key=lambda x: (x[0], -x[1]))[1]]
    around = [m for n, m in names if f" {plain} " in f" {n} "]
    return around[0] if len(around) == 1 else None


def _usual(want: str) -> bool:
    return not want.strip() or want.strip().casefold() in ("default", "communications")


def tracks(p: model.Project) -> int:
    """How many mixer tracks the song shows (service.py `strips`)."""
    used = [*(int(k) for k in p.mixer), *(r.insert or 0 for r in p.rack)]
    return min(TRACKS, max([8, *used]) + 2)


class Through:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.wire: Any = Pretend() if studio.engine.fake else Wire()
        self.lock = threading.RLock()  # held for a moment only, and never while the song is asked
        self._one = threading.Lock()  # one change at a time
        self.on = False
        self.track = 0
        self.state, self.why = "off", ""
        kept = locate.load_config()
        its: Any = kept.get("hear_mic")
        if not isinstance(its, dict):
            its = {"id": "", "name": ""}
        self._choice: Mic = {k: str(its.get(k) or "") for k in ("id", "name")}  # pyright: ignore
        self._mic: Mic = dict(self._choice)  # the one that is used
        try:
            self.gain = self._fits(float(kept.get("hear_gain") or 0))
        except (TypeError, ValueError):
            self.gain = 0.0
        self._peak = self._ms = 0.0
        self._offs = 0  # counts the times it went off: an opening that began before is void
        self._shut = False
        self._room = tracks(studio.project)
        self._wake = threading.Event()
        self._stale = False  # the engine hasn't got the song as it is now
        self._thread: threading.Thread | None = None
        self._told = self._told_of(self._now())
        studio.here.emptied = self._again

    @staticmethod
    def _fits(gain: float) -> float:
        if not math.isfinite(gain):
            raise ValueError("gain is a number of dB")
        return round(max(SOFTEST, min(LOUDEST, gain)), 2)

    # ── what the page asks ────────────────────────────────────────────────

    def get(self, mics: list[Mic] | None = None) -> dict[str, Any]:
        """How it is now. Cheap: the page asks ten times a second."""
        with self.lock:
            self._look()
            level, self._peak = self._peak, 0.0
            out = {**self._now(), "level": round(min(1.0, level), 3)}
        return out if mics is None else {**out, "mics": mics}

    def mics(self) -> list[Mic]:
        return self.wire.mics() if self.wire.able else []

    def set(self, want: dict[str, Any]) -> dict[str, Any]:
        """{"on"?, "track"?, "mic"? (an id or a name), "gain"? (dB)}"""
        on = want.get("on")
        if on is not None and not isinstance(on, bool):
            raise ValueError("on is true or false")
        track = int(want["track"]) if "track" in want else self.track
        if not 0 <= track < TRACKS:
            raise ValueError(f"The mixer's tracks go from 0, the master, to {TRACKS - 1}")
        gain = self._fits(float(want["gain"])) if "gain" in want else self.gain
        with self._one:
            began = self._offs
            mics = self.mics()
            moved = track != self.track
            with self.lock:
                self.track = track
                if gain != self.gain:
                    self.gain = gain
                    if self.on:
                        self.wire.gain(self._much())
                    self._keep(hear_gain=gain)
                if "mic" in want:
                    moved = self._choose(str(want["mic"] or ""), mics) or moved
                going = self.on
            if on is False:
                self.off()
            elif (going and moved) or (on and not going):
                self._open(mics, began)
            with self.lock:
                self._tell()
            return self.get(mics)

    def _choose(self, want: str, mics: list[Mic]) -> bool:
        """Remember which one. True when it's another than before."""
        found = None if _usual(want) else pick(want, mics)
        new = dict(found) if found else {"id": "", "name": "" if _usual(want) else want[:200]}
        if new == self._choice:
            return False
        self._choice = new
        self._mic = dict(new)
        self._keep(hear_mic=new)
        return True

    @staticmethod
    def _keep(**what: Any) -> None:
        """For the next start. A file that is held for a moment doesn't stop the microphone."""
        try:
            locate.save_config(**what)
        except OSError as e:
            log.warning("not remembered: %s", e)

    def _much(self) -> float:
        return 10 ** (self.gain / 20)

    # ── on ────────────────────────────────────────────────────────────────

    def _in_fl(self) -> str:
        """Why it can't be heard here: FL Studio has the song. "" when we play it."""
        s = self.studio
        if not self.wire.real or s.engine.apart:
            return ""
        if s.player.playing:
            fl, why = not s.player.alone, ""
        else:
            who, why = s.turns.who()
            # a song with nothing in it is nobody's yet
            fl = who == "fl" and bool(s.project.rack or s.project.base)
        if not fl:
            return ""
        said = f" ({why})" if why else ""
        return f"FL Studio plays this song{said}, so your microphone can't go through this mixer."

    def _open(self, mics: list[Mic], began: int) -> None:
        if not self.wire.able:
            self.off(NO_ENGINE)
            return
        if fl := self._in_fl():
            self.off(fl)
            return
        if not mics:
            self._end("none", WHY["none"])
            return
        s = self.studio
        usual = not (self._choice["id"] or self._choice["name"])
        found = next((m for m in mics if m["id"] == self._choice["id"]), None)
        if found is None and not usual:
            found = pick(self._choice["name"], mics)
        if self.wire.real:  # its effects stand ready, and the track itself if nothing is on it yet
            s.here.mic = self.track
            playing = next((p for p in (s.player, s.tryouts.player) if p.playing), None)
            playing.refresh() if playing else s.ready_here()
        with self.lock:
            if began != self._offs or self._shut:  # another song, or the window went, meanwhile
                if not self.on:
                    s.here.mic = -1
                return
            self._mic = dict(found) if found else {"id": "", "name": mics[0]["name"]}
            self.why = "" if found or usual else OTHER
            self.wire.gain(self._much())
            self.wire.mic(self.track, self._mic["id"])
            self._room = tracks(s.project)
            s.ears.aside = True
            if not self.on:
                self.on, self.state, self._peak = True, "opening", 0.0
                self._thread = threading.Thread(target=self._run, name="fruity-mic", daemon=True)
                self._thread.start()
            self._look()

    def _run(self) -> None:
        me = threading.current_thread()
        while True:
            self._wake.wait(LOOK)
            self._wake.clear()
            with self.lock:
                if self._thread is not me:
                    return
                try:
                    self._look()
                except Exception as e:  # nobody would watch over it any more
                    log.warning("microphone: %s", e)
                    self.off()
                    return
                stale, self._stale = self._stale and self.on, False
            try:
                s = self.studio
                if stale and self.wire.real and not s.tryouts.player.playing:
                    s.ready_here()
                if self.wire.real and s.player.playing and (fl := self._in_fl()):
                    self.off(fl)
            except Exception as e:
                log.warning("microphone: %s", e)

    def _look(self) -> None:
        """How the engine says it goes."""
        if not self.on:
            return
        code, peak, self._ms = self.wire.state()
        self._peak = max(self._peak, peak)
        state = WORDS.get(code, "lost")
        if state in ("opening", "on"):
            self.state = state
            self._tell()
        else:
            why = MAC_DENIED if state == "denied" and sys.platform == "darwin" else WHY[state]
            self._end(state, why)

    # ── off ───────────────────────────────────────────────────────────────

    def off(self, why: str = "") -> None:
        self._end("off", why)

    def close(self) -> None:
        self._shut = True
        self.off()

    def _end(self, state: str, why: str) -> None:
        with self.lock:
            self._offs += 1
            was, self.on, self._thread = self.on, False, None
            self.studio.here.mic = -1
            self.studio.ears.aside = False
            self.state, self.why, self._peak, self._ms = state, why, 0.0, 0.0
            if was:
                self.wire.mic(-1)
                self._wake.set()
            self._tell()

    def changed(self, other: bool = False) -> None:
        """The song is another one (`other`), or the same with something changed."""
        if other:
            self.off()
        with self.lock:
            had, self._room = self._room, tracks(self.studio.project)
            if not self.on:
                return
            if self._room <= self.track < had:
                self.off(GONE)
                return
        self._again()

    def _again(self) -> None:
        """The engine needs the song again: it changed, or something else was worked out there."""
        if self.on:
            self._stale = True
            self._wake.set()

    # ── telling ───────────────────────────────────────────────────────────

    def _now(self) -> dict[str, Any]:
        return {
            "on": self.on, "track": self.track, "mic": self._mic["id"], "name": self._mic["name"],
            "gain": self.gain, "state": self.state, "level": round(min(1.0, self._peak), 3),
            "ms": round(self._ms, 1), "why": self.why,
        }  # fmt: skip

    def _tell(self) -> None:
        """Every page hears of a change; the level and the delay are asked for."""
        now = self._now()
        if (new := self._told_of(now)) != self._told:
            self._told = new
            self.studio.emit({"type": "mic", "event": "mic", **now})

    @staticmethod
    def _told_of(now: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in now.items() if k not in ("level", "ms")}
