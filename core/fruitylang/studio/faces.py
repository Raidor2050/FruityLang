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
import dataclasses
import sys
import threading
import time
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

    def snap(self, hwnd: int, *, ask: bool = False, bare: bool = False) -> Picture | None:
        """The window's picture without its border. None when it won't give one.

        `ask`: have the window draw itself, instead of copying what's there. `bare`: it has no
        border at all.
        """
        u, g = self.u, self.g
        EDGE, TITLE = (0, 0) if bare else (globals()["EDGE"], globals()["TITLE"])
        _x, _y, w, h = self.rect(hwnd)
        if not (2 * EDGE < w <= MAX_SIDE and TITLE + EDGE < h <= MAX_SIDE):
            return None
        # A copy takes only the inside, so it comes out as it's sent; a window that draws
        # itself draws all of it, and the border is cut off after.
        bw, bh = (w, h) if ask else (w - 2 * EDGE, h - TITLE - EDGE)
        screen = u.GetWindowDC(hwnd)
        memory = g.CreateCompatibleDC(screen)
        bitmap = g.CreateCompatibleBitmap(screen, bw, bh)
        old = g.SelectObject(memory, bitmap)
        try:
            if not (
                u.PrintWindow(hwnd, memory, PW_RENDERFULLCONTENT)
                if ask
                else g.BitBlt(memory, 0, 0, bw, bh, screen, EDGE, TITLE, SRCCOPY)
            ):
                return None
            g.SelectObject(memory, old)
            head = _Header(ctypes.sizeof(_Header), bw, -bh, 1, 32)
            buf = ctypes.create_string_buffer(bw * bh * 4)
            g.GetDIBits(memory, bitmap, 0, bh, buf, ctypes.byref(head), 0)
        finally:
            g.SelectObject(memory, old)
            g.DeleteObject(bitmap)
            g.DeleteDC(memory)
            u.ReleaseDC(hwnd, screen)
        if not ask:
            return Picture(bw, bh, buf.raw, "")
        view = memoryview(buf)
        rows = [
            view[(y * w + EDGE) * 4 : (y * w + w - EDGE) * 4] for y in range(TITLE, h - EDGE)
        ]  # fmt: skip
        return Picture(w - 2 * EDGE, len(rows), b"".join(rows), "")


def changed_rows(old: Picture | None, new: Picture) -> tuple[int, int]:
    """The rows that differ: the first, and the one after the last. (0, 0) when none do.
    A knob that turns changes a band of a few rows; only those need to travel."""
    if old is None or (old.width, old.height) != (new.width, new.height):
        return 0, new.height
    row, a, b = new.width * 4, old.pixels, new.pixels
    top, end = 0, new.height
    while top < end and a[top * row : (top + 1) * row] == b[top * row : (top + 1) * row]:
        top += 1
    if top == end:
        return 0, 0
    while a[(end - 1) * row : end * row] == b[(end - 1) * row : end * row]:
        end -= 1
    return top, end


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
        self._sent: dict[int, Picture] = {}  # the last picture each window gave
        self._last: dict[int, Picture] = {}  # the last one taken
        self._marks = 0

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
        """FL's open plugin windows, the front one first: in its main window, or loose on the
        desktop, where FL opens a good third of them."""
        win, pid = self.win, self.win.owner(main)
        loose = [h for h in win.all() if win.kind(h) == FORM and win.owner(h) == pid]
        inside = [h for h in win.all(main) if win.kind(h) == FORM]
        return [h for h in (*loose, *inside) if win.u.IsWindowVisible(h)]

    def open(
        self, channel: int | None = None, insert: int = 0, slot: int = 0, name: str = ""
    ) -> dict[str, Any]:
        """Open a channel's window, or an effect's. FL stays behind everything else. `name`:
        the channel's or the insert's, when the page knows it already (one question less)."""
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
                if not name:
                    rack: list[dict[str, Any]] = raw("channels.list", {}) or []
                    name = next((str(c["name"]) for c in rack if int(c["index"]) == channel), "")
                raw("channels.show_editor", {"index": channel})
            else:
                if not name:
                    strips: list[dict[str, Any]] = raw("mixer.strips", {"count": insert + 1}) or []
                    name = next((str(m["name"]) for m in strips if int(m["index"]) == insert), "")
                name = (
                    f"{raw('mixer.show_editor', {'index': insert, 'slot': slot})['plugin']} ({name}"
                )
            front = self._wait(main, name)
            if not front:
                raise ValueError("FL has no window for that")
            _x, _y, w, h = win.rect(front)
            if h < TITLE + EDGE + 20:
                self.fit(front)
                _x, _y, w, h = win.rect(front)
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
        win = self.win
        end = time.monotonic() + 2.5
        while True:
            forms = self._forms(main)
            fits = [h for h in forms if self._is(self._plain(h), name)]
            fronts = {next((h for h in forms if self._loose(h) is k), 0) for k in (True, False)}
            if got := next((h for h in fits if h in fronts), 0):
                if self._loose(got):  # it opens over everything the user has on screen
                    win.u.SetWindowPos(got, BOTTOM, 0, 0, 0, 0, NOSIZE_NOMOVE_NOACTIVATE_ASYNC)
                return got
            if time.monotonic() > end:
                break
            time.sleep(0.03)
        return next(iter(fits), 0)

    @staticmethod
    def _is(title: str, name: str) -> bool:
        """`name`: a channel's, or "plugin (insert". A window may spell its plugin out: Fruity 7
        Band EQ says Fruity 7 Band Equalizer."""
        title, name = title.lower(), name.lower()
        plugin, mark, where = name.rpartition(" (")
        return name in title or (
            bool(mark and plugin) and title.startswith(plugin) and f"({where}" in title
        )

    def _loose(self, hwnd: int) -> bool:
        return self.win.u.GetAncestor(hwnd, 2) == hwnd

    # for learning a window's face (skins.py)
    def loose(self, hwnd: int) -> bool:
        return self._loose(self._form(hwnd))

    def raise_(self, hwnd: int) -> None:
        """In front of FL's other windows, FL itself staying where it is."""
        self.win.u.SetWindowPos(hwnd, None, 0, 0, 0, 0, NOSIZE_NOMOVE_NOACTIVATE_ASYNC)
        time.sleep(0.1)

    def fit(self, hwnd: int) -> None:
        """Small enough, and far enough in, to be painted all of it."""
        win = self.win
        x, y, w, h = win.rect(hwnd)
        if self._loose(hwnd):
            left = top = 0
            wide, high = win.u.GetSystemMetrics(0), win.u.GetSystemMetrics(1) - 40
        else:
            left, top, wide, high = win.rect(win.u.GetAncestor(hwnd, 1))
        inside = x >= left and y >= top and x + w <= left + wide and y + h <= top + high
        if h < TITLE + EDGE + 20:  # rolled up: the Parametric EQ 2 comes like that at times
            w, h, inside = max(w, 760), 430, False
        if not inside:  # 0x4014: not in front, not active, don't wait
            w, h = (w, h) if w <= wide and h <= high else (min(w, 1000, wide), min(h, 640, high))
            win.u.SetWindowPos(hwnd, None, 0, 0, w, h, 0x4014)
            time.sleep(0.4)

    def now(self, hwnd: int) -> Picture:
        """What it looks like this very moment, whatever was seen before."""
        pic = self.win.snap(hwnd, ask=bool(self._asks.get(hwnd))) if self._form(hwnd) else None
        if pic is None:
            raise Closed("that window gives no picture")
        return pic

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
            if pic is None:
                return None
            # Its mark: the same as before while it looks the same (a compare is far quicker
            # than a checksum of a few megabytes).
            last = self._last.get(hwnd)
            if last is not None and last.pixels == pic.pixels:
                pic = last
            else:
                self._marks += 1
                pic = dataclasses.replace(pic, mark=f"{self._marks:x}")
                self._last[hwnd] = pic
        return None if pic.mark == seen else pic

    def frame(
        self, hwnd: int, seen: str = "", *, front: bool = True
    ) -> tuple[Picture, int, int] | None:
        """Like `picture`, with the rows that changed since `seen`, when that was the last one."""
        pic = self.picture(hwnd, seen, front=front)
        if pic is None:
            return None
        with self._lock:
            old = self._sent.get(hwnd)
            top, end = changed_rows(old if old is not None and old.mark == seen else None, pic)
            self._sent[hwnd] = pic
        return pic, top, end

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

    def click(self, hwnd: int, x: int, y: int) -> None:
        """A click on a tab. FL's synths look where the mouse really is, so it goes there for a
        moment, and back."""
        user, was = self.win.u, wintypes.POINT()
        left, top, _w, _h = self.win.rect(self._form(hwnd))
        user.GetCursorPos(ctypes.byref(was))
        user.SetCursorPos(left + x + EDGE, top + y + TITLE)
        try:
            for what, rest in (("move", 0.05), ("down", 0.06), ("up", 0.05)):
                self.mouse(hwnd, what, x, y)
                time.sleep(rest)
        finally:
            user.SetCursorPos(was.x, was.y)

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
