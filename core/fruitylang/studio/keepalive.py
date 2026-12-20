"""The window looks after its engine: if `fruityd` freezes or dies, start another and carry on.

The song is written to disk at every edit, so a new engine picks up where the old one was. What
the page had not handed over yet is taken from the page first.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from typing import Any

from fruitylang.cli import remote

EVERY, WAIT, MISSES = 5.0, 5.0, 4  # stuck for about 40 s: no engine is that busy
UNSAVED = "typeof unsaved === 'function' && unsaved() ? JSON.stringify(P) : ''"
log = logging.getLogger("fruitylang.studio")


class KeepAlive:
    """`show` loads the Studio's address in the window; `ask` runs a line of script in the page."""

    def __init__(
        self, url: Callable[[], str], show: Callable[[str], None], ask: Callable[[str], Any], *,
        fake: bool = False,
    ) -> None:  # fmt: skip
        self.url, self.show, self.ask, self.fake = url, show, ask, fake
        self.card: dict[str, Any] | None = None
        self.misses = 0
        self.revived = 0
        self._stop = threading.Event()

    def start(self) -> None:
        self.card = remote.read_card(self.fake)
        threading.Thread(target=self._run, name="fruity-keepalive", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(EVERY):
            try:
                self.look()
            except Exception as e:  # never the reason the window goes wrong
                log.warning("keepalive: %s", e)

    def look(self) -> None:
        """One look at the engine. Acts when it has been stuck or gone for a while."""
        now = remote.read_card(self.fake)
        if now is None:
            self.misses = 0  # it was asked to stop (an update, `fruity daemon stop`)
            return
        if self.card is not None and now.get("started") != self.card.get("started"):
            if remote.pulse(now, WAIT) == "alive":  # something else started a new one: follow it
                self.card, self.misses = now, 0
                self.show(self.url())
            return
        self.card = now
        state = remote.pulse(now, WAIT)
        self.misses = 0 if state == "alive" else self.misses + 1
        if self.misses >= (MISSES if state == "stuck" else 2):
            self.revive(now)

    def revive(self, card: dict[str, Any]) -> None:
        self.misses = 0
        left = self._unsaved()
        remote.end_stuck(card)
        address = self.url()  # starts another
        self.card = remote.read_card(self.fake)
        if left and self.card:
            try:
                remote.put(self.card, "/api/v1/studio", left)
            except (OSError, remote.RpcError) as e:
                log.warning("what wasn't saved yet couldn't be handed over: %s", e)
        self.revived += 1
        log.warning("the engine stood still and was started again")
        self.show(address)

    def _unsaved(self) -> bytes:
        got: list[Any] = []
        t = threading.Thread(target=lambda: got.append(self.ask(UNSAVED)), daemon=True)
        t.start()
        t.join(3)  # a page that hangs too has nothing to give
        text = got[0] if got else ""
        try:
            return text.encode() if isinstance(text, str) and json.loads(text) else b""
        except ValueError:
            return b""
