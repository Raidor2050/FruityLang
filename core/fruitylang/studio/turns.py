"""One of the two plays, never both: who has the music, FruityLang or FL Studio.

There are two things that can make sound: our own player (studio/here.py) and FL. `who` says which
of them plays when play is pressed in FruityLang. That's FruityLang, and FL is the copy that keeps
up, but for the few things only FL can do. Keys sound where the music is.

Whoever was told to play last has the turn, and the other one is quiet:

* Play here while FL plays: FL is stopped first, and what still rings there gets a moment to end.
* Play in FL while we play: we stop, echoes and reverbs too. When FL has this song, we follow FL
  from there.
* Play in FL while nothing plays here: when FL has this song, the app shows it playing, and the
  app's own stop, pause and seek work on it. Changes FL hasn't got yet are brought there first.

What FL is doing is known from what it says itself (within 50 ms) and from the mirror's looks (every
second at most). Something heard is never acted on by itself: it may be from just before we stopped
FL. FL is asked once more, and that answer counts.
"""

# pyright: basic
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.setup import locate

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.turns")

FRESH = 1.2  # s that "FL isn't playing" is believed without asking
AFTER = 0.25  # s after a start or stop of ours before what FL says is about something new
HERE_TOO = "FRUITY_SOUND"  # set: the simulator plays too ("silent": all but the speakers)
GIVES_UP = 0.4  # s FL gets to stop, and then again for what still rings there
SILENT = 0.004  # a level nobody hears under music that starts


class Turns:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.fl: bool | None = None  # is FL playing, as last heard
        self.at = 0.0  # and when that was
        self.head = 0  # where FL's playhead stood, in ticks
        self.ppq = 96
        self.quiet = True  # FL has been silent since we began to play: a play there is a new one
        self.deaf = False  # the speakers are FL's alone: it plays what it has
        self._cued = 0.0  # when we last moved FL's playhead ourselves
        self._busy = threading.Lock()

    # ── who plays ─────────────────────────────────────────────────────────

    def who(self) -> tuple[str, str]:
        """("here" or "fl", why FL): who plays the open song when play is pressed here."""
        s = self.studio
        p, fake = s.project, s.engine.fake
        if s.engine.apart:
            return "here", ""
        if not p.rack or not s.here.able:
            return "fl", ""
        if fake:
            return ("here" if os.environ.get(HERE_TOO) else "fl"), ""
        if not s.engine.link():
            return "here", ""
        if s.tryouts.showing():
            return "fl", "it has the sounds you're trying"
        if p.base:
            return "fl", "this song began as an FL project"
        if p.outside:
            return "fl", "the playlist has clips only FL can play"
        if not s.here.sounds(p):
            return "fl", "a channel only FL has plays in it"
        if locate.load_config().get("sound") == "fl":
            return "fl", "that's what you chose in Settings"
        if s.files.ours() and s.player.taking:
            return "fl", "it keeps time for the recording"
        if s.files.ours() and self.deaf:
            return "fl", "it keeps the speakers to itself"
        return "here", ""

    # ── what FL says ──────────────────────────────────────────────────────

    def heard(self, state: dict[str, Any]) -> None:
        """Something FL said about itself. Called where nothing may wait for FL."""
        if state.get("playing") is None:
            return
        self.fl, self.at = bool(state["playing"]), time.monotonic()
        self.ppq = int(state.get("ppq") or self.ppq)
        s = self.studio
        if not self.fl:
            self.quiet = True
            self._moved(state)
            return
        if s.files.busy or s.tryouts.player.playing:
            return
        if (not s.player.playing or s.player.alone) and not self._busy.locked():
            threading.Thread(target=self._settle, name="fruity-turns", daemon=True).start()

    def _moved(self, state: dict[str, Any]) -> None:
        """FL's playhead was put somewhere else while nothing plays: ours goes along."""
        if "ticks" not in state:
            return
        was, self.head = self.head, int(state["ticks"])
        now = time.monotonic()
        p = self.studio.player
        if (
            self.head == was or state.get("loop") != "song" or p.playing
            or now - p.moved < 0.6 or now - self._cued < 0.6
        ):  # fmt: skip
            return
        threading.Thread(target=self._show_head, args=(self.head,), daemon=True).start()

    def _show_head(self, ticks: int) -> None:
        if self.has_song():
            self.studio.emit({"event": "head", "at": round(ticks / (self.ppq * 4), 3)})

    def _settle(self) -> None:
        """FL plays and it isn't us who had it play. Whose turn is it?"""
        if not self._busy.acquire(blocking=False):
            return
        try:
            s, p = self.studio, self.studio.player
            time.sleep(max(0.0, p.moved + AFTER - time.monotonic()))
            state: dict[str, Any] = s.engine.raw("transport.get_state", {}) or {}
            if not state.get("playing"):
                self.fl, self.quiet = False, True
                return
            if s.files.busy:
                return
            if p.playing and p.alone:
                if not self.quiet:  # it's still what played before us
                    self.hush()
                    return
                p.stop()  # play was pressed in FL: FL has it now
                s.here.cut()
                s.emit({"event": "yield", "text": "Playing in FL Studio"})
            if not p.playing:
                s.here.cut()  # what still rang from before
                if self.has_song():
                    self._take_up(state)
        except Exception as e:  # FL is busy, or just closing. The next look tries again
            log.info("turns: %s", e)
        finally:
            self._busy.release()

    def _take_up(self, state: dict[str, Any]) -> None:
        """FL plays this song: show it as ours, or have it play the song as it is now."""
        s, p = self.studio, self.studio.player
        mode = "song" if state.get("loop") == "song" else "pattern"
        pid = None
        if mode == "pattern":
            pid = s.mirror.named(int(state.get("pattern") or 0))
            if pid is None:
                return  # a pattern only FL has
        ticks, bar_ticks = int(state.get("ticks") or 0), int(state.get("ppq") or 96) * 4
        old = bool(s.project.linked) and s.files.stale()
        if old and not state.get("recording"):
            log.info("FL has an older version of the song: bringing it there first")
            s.engine.raw("transport.stop", {})
            at = ticks / bar_ticks
            p.play(mode, int(at), pid, into=at % 1 if mode == "song" else 0.0, in_fl=True)
            return
        p.take_up(mode, pid, ticks / bar_ticks, recording=bool(state.get("recording")))

    # ── what we do ────────────────────────────────────────────────────────

    def has_song(self) -> bool:
        """Does FL have the song that's open here? Ours, or the user's own project it's read
        from."""
        s = self.studio
        p = s.project
        if s.engine.link() is None:
            return False
        if p.linked:
            return s.files.ours()
        return bool(p.base) and s.files.title() == Path(p.base).stem

    def hush(self) -> None:
        """We are about to play: FL is quiet when this comes back. An FL that doesn't answer
        doesn't hold us up for long; it's stopped once it's heard playing."""
        s = self.studio
        if s.engine.link() is None:
            self.quiet = True
            return
        if self.fl is False and time.monotonic() - self.at < FRESH:
            self.quiet = True
            return
        self.quiet = False
        try:
            was = s.engine.raw("transport.stop", {}) or {}
            end = time.monotonic() + GIVES_UP
            playing = bool((was.get("before") or {}).get("playing"))
            while playing and time.monotonic() < end:
                playing = bool(s.engine.raw("transport.get_state", {}).get("playing"))
                if playing:
                    time.sleep(0.02)
            self.fl, self.at, self.quiet = playing, time.monotonic(), not playing
            if (was.get("before") or {}).get("playing"):
                self._ring_out()
        except Exception as e:
            log.info("FL can't be stopped now: %s", e)

    def _ring_out(self) -> None:
        """FL's effects go on for a moment after it stops: an echo of its music under ours. A second
        stop ends most of them; the rest gets until GIVES_UP."""
        raw = self.studio.engine.raw
        raw("transport.stop", {})
        end = time.monotonic() + GIVES_UP
        while time.monotonic() < end:
            state = raw("transport.get_state", {"tracks": [0]}) or {}
            if max(state.get("peaks") or [0]) < SILENT:  # an older script doesn't say
                return
            time.sleep(0.02)

    def no_sound(self) -> bool:
        """Our own player can't get at the speakers. True when FL can play the song instead, which
        it then does until FruityLang is started again."""
        fl = self.has_song()
        self.deaf = fl
        text = "FL Studio keeps the speakers to itself, so it plays the song"
        other = "Another program keeps the speakers to itself. Close it, then play again"
        self.studio.emit({"event": "yield", "text": text if fl else other})
        return fl

    def cue(self, bar: float) -> bool:
        """FL's playhead goes where ours stands, so play in FL starts there too."""
        s = self.studio
        if s.player.playing or self.fl or s.files.busy or not self.has_song():
            return False
        self._cued = time.monotonic()
        ticks = round(max(0.0, bar) * self.ppq * 4)
        self.head = ticks
        args = {"ticks": ticks, "mode": "song"}
        s.engine.latest(("cue",), "transport.set_position", args)
        return True
