"""FL's own plugin windows, shown and used inside the Studio.

FL opens the window as always; this copies what Windows has drawn of it, which FL doesn't notice,
and passes the mouse on to it. A window that can't be copied (some draw with the graphics card)
is asked to draw itself, which holds FL up, so that happens far less often.

The window itself stays where it is: putting it inside ours would tie FL's windows to a second
program, and a crash of one could take the other along.

FL has to be showing (behind everything is fine), since Windows draws nothing for a minimised
program. Nothing here waits for FL's window: one that is stuck would stop us too.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
import zlib
from ctypes import wintypes
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

FORM = "TPluginForm"
MAIN = "TFruityLoopsMainForm"
EDGE, TITLE = 6, 28  # FL's border and title bar: ours replaces them
PW_RENDERFULLCONTENT = 2
SRCCOPY = 0x00CC0020
SHARE = 8  # a window that must draw itself gets at most 1/8 of FL's time for it
SHOW_NOACTIVATE, BOTTOM = 4, 1
NOSIZE_NOMOVE_NOACTIVATE_ASYNC = 0x4013
WM_CLOSE, MOVE, DOWN, UP, DOUBLE, WHEEL = 0x0010, 0x0200, 0x0201, 0x0202, 0x0203, 0x020A
RDOWN, RUP = 0x0204, 0x0205
EVENTS = {"move": MOVE, "down": DOWN, "up": UP, "double": DOUBLE, "rdown": RDOWN, "rup": RUP}
MAX_SIDE = 4096


class Closed(ValueError):
    """The window isn't there any more."""


class _Header(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
        ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
        ("image", wintypes.DWORD), ("xppm", wintypes.LONG), ("yppm", wintypes.LONG),
        ("used", wintypes.DWORD), ("important", wintypes.DWORD),
    )  # fmt: skip


@dataclass(frozen=True)
class Picture:
    width: int
    height: int
    pixels: bytes  # blue, green, red, unused: the order Windows keeps them in
    mark: str  # changes with the picture


def alike(a: Picture, b: Picture, off: float = 0.03) -> bool:
    """Nearly the same picture? Looks at a few thousand points: meters move in between."""
    if (a.width, a.height) != (b.width, b.height):
        return False
    step = max(4, len(a.pixels) // 4096 // 4 * 4 + 4)
    pairs = [(a.pixels[i : i + 3], b.pixels[i : i + 3]) for i in range(0, len(a.pixels) - 3, step)]
    wrong = sum(max(abs(x - y) for x, y in zip(p, q, strict=True)) > 24 for p, q in pairs)
    return wrong <= len(pairs) * off


class _Windows:
    """The few Windows calls needed. Handles are 64-bit, so every one is declared."""

    def __init__(self) -> None:
        self.u: Any = ctypes.WinDLL("user32")
        self.g: Any = ctypes.WinDLL("gdi32")
        handle, number = ctypes.c_void_p, ctypes.c_int
        u, g = self.u, self.g
        for name in ("GetAncestor", "ChildWindowFromPointEx", "GetWindowDC", "FindWindowW"):
            getattr(u, name).restype = handle
        u.GetAncestor.argtypes = (handle, number)
        u.ChildWindowFromPointEx.argtypes = (handle, wintypes.POINT, number)
        u.GetWindowDC.argtypes = u.IsWindow.argtypes = u.IsIconic.argtypes = (handle,)
        u.IsWindowVisible.argtypes = u.IsHungAppWindow.argtypes = (handle,)
        u.ReleaseDC.argtypes = (handle, handle)
        u.PrintWindow.argtypes = (handle, handle, number)
        u.GetWindowRect.argtypes = u.ScreenToClient.argtypes = (handle, handle)
        u.ShowWindowAsync.argtypes = (handle, number)
        u.SetWindowPos.argtypes = (handle, handle, number, number, number, number, number)
        u.PostMessageW.argtypes = (handle, number, ctypes.c_size_t, ctypes.c_ssize_t)
        u.GetClassNameW.argtypes = u.InternalGetWindowText.argtypes = (
            handle, ctypes.c_wchar_p, number,
        )  # fmt: skip
        u.GetWindowThreadProcessId.argtypes = (handle, handle)
        for name in ("CreateCompatibleDC", "CreateCompatibleBitmap", "SelectObject"):
            getattr(g, name).restype = handle
        g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = g.DeleteObject.argtypes = (handle,)
        g.CreateCompatibleBitmap.argtypes = (handle, number, number)
        g.SelectObject.argtypes = (handle, handle)
        g.BitBlt.argtypes = (
            handle, number, number, number, number, handle, number, number, wintypes.DWORD,
        )  # fmt: skip
        g.GetDIBits.argtypes = (handle, handle, number, number, handle, handle, number)

    def rect(self, hwnd: int) -> tuple[int, int, int, int]:
        r = wintypes.RECT()
        self.u.GetWindowRect(hwnd, ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def kind(self, hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(128)
        self.u.GetClassNameW(hwnd, buf, 128)
        return buf.value

    def title(self, hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(256)
        self.u.InternalGetWindowText(hwnd, buf, 256)  # never asks the program, so never waits
        return buf.value

    def owner(self, hwnd: int) -> int:
        pid = wintypes.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def all(self, parent: int | None = None) -> list[int]:
        """Windows in the order they lie on screen, the front one first."""
        found: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd: int, _l: int) -> bool:
            found.append(hwnd)
            return True

        if parent is None:
            self.u.EnumWindows(each, 0)
        else:
            self.u.EnumChildWindows(ctypes.c_void_p(parent), each, 0)
        return found

    def snap(self, hwnd: int, *, ask: bool = False) -> Picture | None:
        """The window's picture without its border. None when it won't give one.

        `ask`: have the window draw itself, instead of copying what's there.
        """
        u, g = self.u, self.g
        _x, _y, w, h = self.rect(hwnd)
        if not (2 * EDGE < w <= MAX_SIDE and TITLE + EDGE < h <= MAX_SIDE):
            return None
        screen = u.GetWindowDC(hwnd)
        memory = g.CreateCompatibleDC(screen)
        bitmap = g.CreateCompatibleBitmap(screen, w, h)
        old = g.SelectObject(memory, bitmap)
        try:
            if not (
                u.PrintWindow(hwnd, memory, PW_RENDERFULLCONTENT)
                if ask
                else g.BitBlt(memory, 0, 0, w, h, screen, 0, 0, SRCCOPY)
            ):
                return None
            g.SelectObject(memory, old)
            head = _Header(ctypes.sizeof(_Header), w, -h, 1, 32)
            buf = ctypes.create_string_buffer(w * h * 4)
            g.GetDIBits(memory, bitmap, 0, h, buf, ctypes.byref(head), 0)
        finally:
            g.SelectObject(memory, old)
            g.DeleteObject(bitmap)
            g.DeleteDC(memory)
            u.ReleaseDC(hwnd, screen)
        view = memoryview(buf)
        rows = [
            view[(y * w + EDGE) * 4 : (y * w + w - EDGE) * 4] for y in range(TITLE, h - EDGE)
        ]  # fmt: skip
        pixels = b"".join(rows)
        return Picture(w - 2 * EDGE, len(rows), pixels, f"{zlib.crc32(pixels):08x}")


class Faces:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self._lock = threading.RLock()
        self._win: _Windows | None = None
        self._seen: tuple[float, set[int]] = (-9.0, set())
        self._held: int | None = None  # the control a drag started on keeps the mouse
        self._asks: dict[int, bool] = {}  # windows that have to draw themselves
        self._rest: dict[int, float] = {}  # not to be asked again before then
        self.used = -99.0  # when one last got the mouse

    @property
    def win(self) -> _Windows:
        if sys.platform != "win32" or self.studio.engine.fake:
            raise ValueError("Plugin windows need the real FL Studio")
        if self._win is None:
            self._win = _Windows()
        return self._win

    # ── opening ───────────────────────────────────────────────────────────

    def _main(self) -> tuple[int, int]:
        """FL's main window and process."""
        win = self.win
        pids = self._pids()
        for hwnd in win.all():
            if win.owner(hwnd) in pids and win.kind(hwnd) == MAIN:
                return hwnd, win.owner(hwnd)
        raise ValueError("FL Studio isn't open")

    def _forms(self, main: int) -> list[int]:
        win = self.win
        return [h for h in win.all(main) if win.kind(h) == FORM and win.u.IsWindowVisible(h)]

    def open(self, channel: int | None = None, insert: int = 0, slot: int = 0) -> dict[str, Any]:
        """Open a channel's window, or an effect's. FL stays behind everything else."""
        win, raw = self.win, self.studio.engine.raw
        with self._lock:
            main, _pid = self._main()
            if win.u.IsHungAppWindow(main):
                raise ValueError("FL is busy. Try again in a moment")
            if win.u.IsIconic(main):
                win.u.ShowWindowAsync(main, SHOW_NOACTIVATE)
                win.u.SetWindowPos(main, BOTTOM, 0, 0, 0, 0, NOSIZE_NOMOVE_NOACTIVATE_ASYNC)
                end = time.monotonic() + 3
                while win.u.IsIconic(main) and time.monotonic() < end:
                    time.sleep(0.05)
            if channel is not None:
                rack: list[dict[str, Any]] = raw("channels.list", {}) or []
                name = next((str(c["name"]) for c in rack if int(c["index"]) == channel), "")
                raw("channels.show_editor", {"index": channel})
            else:
                strips: list[dict[str, Any]] = raw("mixer.strips", {"count": insert + 1}) or []
                name = next((str(m["name"]) for m in strips if int(m["index"]) == insert), "")
                name = (
                    f"{raw('mixer.show_editor', {'index': insert, 'slot': slot})['plugin']} ({name}"
                )
            front = self._wait(main, name)
            if not front:
                raise ValueError("FL has no window for that")
            x, y, w, h = win.rect(front)
            del x, y
            return {
                "id": front,
                "title": self._plain(front),
                "width": w - 2 * EDGE,
                "height": h - TITLE - EDGE,
            }

    def _plain(self, hwnd: int) -> str:
        """The title without the little pictures FL puts in it."""
        return "".join(c for c in self.win.title(hwnd) if not "\ue000" <= c <= "\uf8ff").strip()

    def _wait(self, main: int, name: str) -> int:
        """The window in front once it's the one that was asked for."""
        end = time.monotonic() + 2.5
        while True:
            forms = self._forms(main)
            if forms and name.lower() in self._plain(forms[0]).lower():
                return forms[0]
            if time.monotonic() > end:
                break
            time.sleep(0.03)
        return next((h for h in forms if name.lower() in self._plain(h).lower()), 0)

    def _pids(self) -> set[int]:
        """FL's process, looked up at most every two seconds: pictures are asked for often."""
        at, pids = self._seen
        if time.monotonic() - at > 2:
            pids = {p.pid for p in self.studio.engine.detect_fl()}
            self._seen = (time.monotonic(), pids)
        return pids

    def _form(self, hwnd: int) -> int:
        """Only ever FL's plugin windows, whatever number is asked for."""
        win = self.win
        known = win.u.IsWindow(hwnd) and win.kind(hwnd) == FORM
        if not known or win.owner(hwnd) not in self._pids():
            raise Closed("that window was closed in FL")
        return hwnd

    # ── seeing and using it ───────────────────────────────────────────────

    def picture(self, hwnd: int, seen: str = "", *, front: bool = True) -> Picture | None:
        """What it looks like now; None when that's what was `seen` already (or FL is busy)."""
        win = self.win
        with self._lock:
            hwnd = self._form(hwnd)
            if not win.u.IsWindowVisible(hwnd):
                raise Closed("that window was closed in FL")
            main = win.u.GetAncestor(hwnd, 2)
            if win.u.IsHungAppWindow(main) or win.u.IsIconic(main):
                return None
            if self._covered(hwnd, main):  # another of FL's windows would be in the picture
                if front:
                    win.u.SetWindowPos(hwnd, None, 0, 0, 0, 0, NOSIZE_NOMOVE_NOACTIVATE_ASYNC)
                return None
            if time.monotonic() < self._rest.get(hwnd, 0.0):
                return None
            pic = self._snap(hwnd)
        return None if pic is None or pic.mark == seen else pic

    def _snap(self, hwnd: int) -> Picture | None:
        win = self.win
        if not self._asks.get(hwnd):
            pic = win.snap(hwnd)
            if hwnd in self._asks:
                return pic
            whole = win.snap(hwnd, ask=True)  # the first time: does the copy show everything?
            self._asks[hwnd] = whole is not None and not (pic is not None and alike(pic, whole))
            return whole or pic
        began = time.monotonic()
        pic = win.snap(hwnd, ask=True)
        now = time.monotonic()
        self._rest[hwnd] = now + (now - began) * SHARE
        return pic

    def _covered(self, hwnd: int, main: int) -> bool:
        win = self.win
        x, y, w, h = win.rect(hwnd)
        here = win.u.GetAncestor(hwnd, 1)
        for other in win.all(main):
            if other == hwnd:
                return False
            if win.u.GetAncestor(other, 1) != here or not win.u.IsWindowVisible(other):
                continue
            a, b, c, d = win.rect(other)
            if a < x + w and a + c > x and b < y + h and b + d > y:
                return True
        return False

    def mouse(self, hwnd: int, what: str, x: int, y: int, wheel: int = 0) -> None:
        """Pass the mouse on, in the picture's own pixels."""
        win = self.win
        with self._lock:
            hwnd = self._form(hwnd)
            self.used = time.monotonic()
            left, top, w, h = win.rect(hwnd)
            x, y = max(-w, min(2 * w, x + EDGE)), max(-h, min(2 * h, y + TITLE))
            target = self._held if what in ("move", "up", "rup") and self._held else None
            if target is None or not win.u.IsWindow(target):
                target = self._under(hwnd, left + x, top + y)
            point = wintypes.POINT(left + x, top + y)
            if what == "wheel":  # the only one that counts in screen pixels
                at = (point.y & 0xFFFF) << 16 | (point.x & 0xFFFF)
                win.u.PostMessageW(target, WHEEL, (wheel & 0xFFFF) << 16, at)
                return
            win.u.ScreenToClient(target, ctypes.byref(point))
            if what in ("down", "double", "rdown"):
                self._held = target
            button = 2 if what == "rdown" else 1 if what in ("down", "double") or (
                what == "move" and self._held
            ) else 0  # fmt: skip
            at = (point.y & 0xFFFF) << 16 | (point.x & 0xFFFF)
            win.u.PostMessageW(target, EVENTS[what], button, at)
            if what in ("up", "rup"):
                self._held = None

    def _under(self, hwnd: int, x: int, y: int) -> int:
        """The innermost control at a point of the screen."""
        win = self.win
        while True:
            point = wintypes.POINT(x, y)
            win.u.ScreenToClient(hwnd, ctypes.byref(point))
            inner = win.u.ChildWindowFromPointEx(hwnd, point, 1 | 2)  # not hidden or disabled
            if not inner or inner == hwnd:
                return hwnd
            hwnd = inner

    def close(self, hwnd: int) -> dict[str, Any]:
        self.win.u.PostMessageW(self._form(hwnd), WM_CLOSE, 0, 0)
        return {"closed": True}

    def front(self, hwnd: int) -> dict[str, Any]:
        """Show FL itself, with this window in it."""
        win = self.win
        main = win.u.GetAncestor(self._form(hwnd), 2)
        win.u.ShowWindowAsync(main, 5)
        win.u.SetForegroundWindow(ctypes.c_void_p(main))
        return {"shown": True}
