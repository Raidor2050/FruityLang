"""Live pattern player: plays the studio arrangement through FL, bar by bar.

FL's API can't place playlist clips, so FL plays one 2-bar pattern ("FruityLang Live") on loop
in pattern mode, and we keep rewriting the half that isn't playing with the next song bar.
Each half is a whole bar, so a rewrite has a full bar (~2 s at 120 BPM) to land: no timing
games. Measured on FL 21.2: a 32-step pattern loops at 768 ticks (2 bars at PPQ 96).
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from fruitylang.studio.model import STEPS_PER_BAR, Project

log = logging.getLogger("fruitylang.studio")

Raw = Callable[[str, dict[str, Any] | None], Any]
POLL = 0.03  # s between position reads


class Player:
    def __init__(
        self,
        raw: Raw,
        project: Callable[[], Project],
        emit: Callable[[dict[str, Any]], None],
    ) -> None:
        self.raw = raw
        self.project = project
        self.emit = emit
        self.mode = "song"  # or "pattern"
        self.pattern_id: str | None = None
        self.playing = False
        self.bar = 0  # song bar now sounding
        self._half = 0
        self._written: set[int] = set()  # channels with steps in the live pattern
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.RLock()

    # ── what to play ──────────────────────────────────────────────────────

    def _length(self) -> int:
        if self.mode == "pattern":
            pat = self.project().pattern(self.pattern_id or "")
            return pat.bars if pat else 1
        return self.project().length()

    def _content(self, bar: int) -> dict[int, list[int]]:
        proj = self.project()
        if self.mode == "pattern":
            pat = proj.pattern(self.pattern_id or "")
            return pat.bar(bar) if pat else {}
        return proj.song_bar(bar)

    def _next(self, bar: int) -> int | None:
        n = bar + 1
        if n < self._length():
            return n
        return 0 if (self.mode == "pattern" or self.project().loop) else None

    def _write(self, half: int, bar: int | None) -> None:
        content = self._content(bar) if bar is not None else {}
        channels = set(content) | self._written
        rows = [
            {
                "index": ch,
                "bits": [1 if v else 0 for v in content.get(ch, [0] * STEPS_PER_BAR)],
                "vel": [v or None for v in content.get(ch, [0] * STEPS_PER_BAR)],
            }
            for ch in sorted(channels)
        ]
        if rows:
            self.raw("steps.write", {"start": half * STEPS_PER_BAR, "rows": rows})
        self._written = channels

    # ── control ───────────────────────────────────────────────────────────

    def play(self, mode: str = "song", start: int = 0, pattern: str | None = None) -> None:
        self.stop()
        with self._lock:
            self.mode = "pattern" if mode == "pattern" else "song"
            self.pattern_id = pattern
            self.bar = max(0, min(start, self._length() - 1))
            self.raw("live.prepare", {})
            self._written = self.project().channels()
            self._half = 0
            self._write(0, self.bar)
            self._write(1, self._next(self.bar))
            self.raw("transport.set_position", {"ticks": 0, "mode": "pattern"})
            self.raw("transport.play", {})
            self.playing = True
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="fruity-player", daemon=True)
            self._thread.start()
        self._announce()

    def stop(self) -> None:
        thread = self._thread
        if thread is not None:
            self._stop.set()
            thread.join(timeout=2)
        self._thread = None
        if self.playing:
            self.playing = False
            with contextlib.suppress(Exception):
                self.raw("transport.stop", {})
            self._announce()

    def refresh(self) -> None:
        """The project changed: rewrite what's sounding now and next."""
        if not self.playing:
            return
        with self._lock:
            self._write(self._half, self.bar)
            self._write(1 - self._half, self._next(self.bar))

    def _announce(self) -> None:
        self.emit(
            {
                "event": "player",
                "playing": self.playing,
                "mode": self.mode,
                "bar": self.bar,
                "pattern": self.pattern_id,
                "length": self._length(),
            }
        )

    def _run(self) -> None:
        bar_ticks = None
        while not self._stop.wait(POLL):
            try:
                state = self.raw("transport.get_state", {})
                if bar_ticks is None:
                    bar_ticks = int(state.get("ppq", 96)) * 4
                if not state.get("playing"):
                    self.playing = False  # stopped in FL itself
                    self._announce()
                    return
                half = (int(state.get("ticks", 0)) // bar_ticks) % 2
                frac = (int(state.get("ticks", 0)) % bar_ticks) / bar_ticks
                if half != self._half:
                    with self._lock:
                        nxt = self._next(self.bar)
                        if nxt is None:  # song over
                            self.playing = False
                            self.raw("transport.stop", {})
                            self._announce()
                            return
                        self._half = half
                        self.bar = nxt
                        self._write(1 - half, self._next(self.bar))
                    self._announce()
                self.emit({"event": "tick", "bar": self.bar, "frac": round(frac, 3)})
            except Exception as e:  # a hiccup on the link: keep going, FL keeps looping
                log.warning("player: %s", e)
                time.sleep(0.2)
