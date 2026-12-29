"""MIDI keyboards, heard by FruityLang's own engine (plugins/src/midi.cpp).

A key sounds in the keyboard's own message, on the channel the page has chosen, before anything
here knows of it. The page is told after, for its picture and for what is being recorded. While
FL is linked live, keyboards are left to FL and to the page, as before.
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.keyboard")

LOOK = 2.0  # s between looks for a keyboard that was plugged in
ASK = 0.006  # s: what is played this close together is told together


class Keyboard:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.names: list[str] = []
        self.decks: list[bool] = []  # which of them are DJ controllers
        self.away = False  # another window is in front
        self._to = -1
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def native(self) -> bool:
        s = self.studio
        return s.engine.apart and s.here.able

    def state(self) -> dict[str, object]:
        return {"native": self.native, "names": self.names, "decks": self.decks}

    def lights(self, rows: list[list[int]]) -> dict[str, int]:
        """Light the controllers up: what an app sends back to them."""
        sent = 0
        if rows and self.native:
            for port, deck in enumerate(self.decks):
                if deck:
                    sent = max(sent, self.studio.here.light(port, rows[:256]))
        return {"sent": sent}

    def light(self, port: int, rows: list[list[int]]) -> None:
        """The same for one controller: its buttons show what is on."""
        if self.native and 0 <= port < len(self.names):
            self.studio.here.light(port, rows[:256])

    def owned(self, ports: list[dict[str, Any]]) -> None:
        """What is linked on each port, by its place in `names`, plays no notes."""
        if not self.native:
            return
        for i, p in enumerate(ports[: len(self.names)]):
            rows = [(int(s), int(n)) for s, n in p.get("rows", [])][:4096]
            self.studio.here.owned(i, bool(p.get("still")), rows)

    def start(self) -> None:
        if self._thread is None and self.studio.here.able and not self.studio.engine.fake:
            self._thread = threading.Thread(target=self._run, name="fruity-keyboard", daemon=True)
            self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            with contextlib.suppress(Exception):
                self.studio.here.keyboards(False)

    def play(self, channel: int) -> None:
        """The channel the keys play from now on, -1 for none."""
        s = self.studio
        self._to = channel
        if not self.native:
            return
        if channel >= 0 and not s.player.playing:
            s.ready_here()
        s.here.keyboard_to(channel)

    def refresh(self) -> None:
        """The song changed: the keys play it as it is now."""
        if self.names and self._to >= 0 and self.native:
            self.studio.ready_here()

    def _wanted(self) -> bool:
        """FL can't open a keyboard that is open here: while someone works in FL it's FL's."""
        return self.native and not (self.away and bool(self.studio.engine.look_for_fl()))

    def _run(self) -> None:
        here, looked, told = self.studio.here, 0.0, 0.0
        while not self._stop.wait(0 if self.names else 0.25):
            try:
                if time.monotonic() - looked > LOOK:
                    looked = time.monotonic()
                    names = here.keyboards(self._wanted())
                    if names != self.names:
                        self.names = names
                        self.decks = [here.decks(i) for i in range(len(names))]
                        self.studio.emit({"event": "keyboards", **self.state()})
                if not self.names or not here.wait_played(250):
                    continue
                self._stop.wait(ASK if time.monotonic() - told < 0.05 else 0)
                told, rows = time.monotonic(), here.played()
                if rows:
                    self.studio.emit(
                        {"event": "midi", "to": self._to,
                         "rows": [[round(ago, 2), s, n, v] for ago, s, n, v in rows]}
                    )  # fmt: skip
            except Exception as e:
                log.warning("keyboard: %s", e)
                self._stop.wait(1.0)
