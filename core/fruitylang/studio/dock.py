"""A VST3's own window, in its box on the page.

The plugin draws and is used by itself, at full speed: its window has no frame and is kept exactly
over the place the page leaves for it. It shows only while FruityLang is the window in front and
nothing of the page lies over that place; the page has a picture of it for the other moments.

The page's window belongs to another program (the app's, or a browser). It isn't tied to ours: a
plugin that hangs must not take the app along. So it is watched instead, a few times a second.
"""

# pyright: basic
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

from fruitylang.studio import foreign
from fruitylang.studio.faces import Picture, _Windows

PAGE = "Chrome_RenderWidgetHostHWND"  # what a page is drawn in, in the app as in a browser
QUIET = 3.0  # s without a word from the page: it's gone


@dataclass
class _Docked:
    unit: Any
    box: dict[str, float]
    page: int  # the page's window
    heard: float
    window: int = 0
    size: tuple[int, int] = (0, 0)
    last: tuple[int, int, bool] | None = None


class Dock:
    def __init__(self) -> None:
        self._all: dict[str, _Docked] = {}
        self._lock = threading.RLock()
        self._win: _Windows | None = None
        self._watch: threading.Thread | None = None

    @property
    def win(self) -> _Windows:
        if self._win is None:
            self._win = _Windows()
            u = self._win.u
            u.GetForegroundWindow.restype = ctypes.c_void_p
            u.GetForegroundWindow.argtypes = ()
        return self._win

    def _page(self, box: dict[str, float]) -> int:
        """The window of a page that large: the one in front first."""
        win = self.win
        front = win.u.GetForegroundWindow() or 0
        tops = [front, *(h for h in win.all() if h != front and win.u.IsWindowVisible(h))]
        for top in tops:
            for hwnd in (h for h in win.all(top) if win.kind(h) == PAGE):
                _x, _y, w, h = win.rect(hwnd)
                kx, ky = w / max(1.0, box["w"]), h / max(1.0, box["h"])
                if win.u.IsWindowVisible(hwnd) and abs(kx - ky) < 0.012 and 0.45 < kx < 4.1:
                    return hwnd
        return 0

    def open(self, at: str, unit: Any, box: dict[str, float]) -> dict[str, Any]:
        if sys.platform != "win32":
            return {}
        with self._lock:
            page = self._page(box)
            if not page:
                return {}
            d = self._all[at] = _Docked(unit, dict(box), page, time.monotonic())
            self._put(d)
            if not d.window:
                del self._all[at]
                return {}
            if self._watch is None or not self._watch.is_alive():
                self._watch = threading.Thread(target=self._go, name="fruity-dock", daemon=True)
                self._watch.start()
            return self.size(at) or {}

    def move(self, at: str, box: dict[str, float]) -> None:
        with self._lock:
            if d := self._all.get(at):
                d.box, d.heard = dict(box), time.monotonic()
                self._put(d)

    def drop(self, at: str) -> None:
        with self._lock:
            self._all.pop(at, None)

    def size(self, at: str) -> dict[str, float] | None:
        """How large it is, in the page's pixels."""
        with self._lock:
            d = self._all.get(at)
            if d is None:
                return None
            k = self._scale(d)
            return {"w": d.size[0] / k, "h": d.size[1] / k}

    def picture(self, at: str) -> Picture | None:
        with self._lock:
            d = self._all.get(at)
            return self.win.snap(d.window, ask=True, bare=True) if d and d.window else None

    def _scale(self, d: _Docked) -> float:
        return max(0.1, self.win.rect(d.page)[2] / max(1.0, d.box["w"]))

    def _put(self, d: _Docked) -> None:
        win = self.win
        there = bool(win.u.IsWindow(d.page))
        x, y, _w, _h = win.rect(d.page) if there else (0, 0, 0, 0)
        k = self._scale(d) if there else 1.0
        show = bool(d.box.get("show")) and there and self._in_front(d)
        at = (round(x + d.box["x"] * k), round(y + d.box["y"] * k), show)
        if at != d.last or not d.window:
            d.window, *size = foreign.dock(d.unit, *at)
            d.size, d.last = (size[0], size[1]), at
        else:
            d.size = win.rect(d.window)[2:]

    def _in_front(self, d: _Docked) -> bool:
        """Is the page's program the one being used, or a plugin of ours (its menus too)?"""
        win = self.win
        front = win.u.GetForegroundWindow() or 0
        top = win.u.GetAncestor(d.page, 2)
        return bool(front) and (front == top or win.owner(front) == os.getpid()) and not (
            win.u.IsIconic(top)
        )  # fmt: skip

    def _go(self) -> None:
        while True:
            time.sleep(0.05)
            with self._lock:
                if not self._all:
                    return
                for at, d in list(self._all.items()):
                    if time.monotonic() - d.heard > QUIET:
                        d.box["show"] = False
                    if time.monotonic() - d.heard > 40 * QUIET:
                        foreign.edit(d.unit, False)
                        del self._all[at]
                        continue
                    try:
                        self._put(d)
                    except (OSError, ctypes.ArgumentError):
                        del self._all[at]
