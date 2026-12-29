"""When FruityLang is closed, all of it ends: the sound, the engine and every helper program.

The engine (`fruityd`) is a program beside the window, so that a stuck engine never takes the
window along. That is also why it has to be told, or to notice, that the window is gone. `Doors`
does both. Helpers (an export, a song taken apart, Claude) are started with `run`: they end with
the engine even if it is killed, and `end` ends all of one. In the packed app a helper is two
programs, and ending only the first would leave the one that does the work.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger("fruitylang.ending")
WINDOWS = sys.platform == "win32"
IDLE = 600.0  # with no window, no page and nobody asking anything for this long, it ends by itself
PATIENCE = 6.0  # for a proper end. After that it is over anyway

_mine: dict[int, tuple[subprocess.Popen[Any], Any]] = {}  # pid -> the helper, and its job
_lock = threading.Lock()


# ── helpers ────────────────────────────────────────────────────────────────


def _job() -> Any:
    """A Windows job: all in it end when its last handle closes, so also when we are killed."""
    import ctypes
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    job = k.CreateJobObjectW(None, None)
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, of which only LimitFlags is set
    size, at = (144, 16) if ctypes.sizeof(ctypes.c_void_p) == 8 else (112, 16)
    info = (ctypes.c_ubyte * size)()
    ctypes.c_uint32.from_buffer(info, at).value = 0x2000  # KILL_ON_JOB_CLOSE
    if not job or not k.SetInformationJobObject(job, 9, info, size):
        return None
    return job


def _close(job: Any, *, kill: bool = False) -> None:
    import ctypes
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32")
    k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
    k.CloseHandle.argtypes = [w.HANDLE]
    if kill:
        k.TerminateJobObject(job, 1)
    k.CloseHandle(job)


def _tie(p: subprocess.Popen[Any]) -> Any:
    """Its job, which it is in before it does anything: it was started standing still."""
    import ctypes
    from ctypes import wintypes as w

    k, handle = ctypes.WinDLL("kernel32"), int(p._handle)  # type: ignore[attr-defined]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.AssignProcessToJobObject.restype = w.BOOL
    try:
        job = _job()
        if job and not k.AssignProcessToJobObject(job, handle):
            _close(job)
            job = None
        return job
    finally:
        go = ctypes.WinDLL("ntdll").NtResumeProcess
        go.argtypes = [w.HANDLE]
        go(handle)


def run(cmd: Any, **how: Any) -> subprocess.Popen[Any]:
    """`subprocess.Popen` for a helper that must not outlive us."""
    if WINDOWS:
        how["creationflags"] = how.get("creationflags", 0) | 0x4  # CREATE_SUSPENDED
    else:
        how.setdefault("start_new_session", True)  # a group, to end it with all it starts
        how["env"] = {**(how.get("env") or os.environ), "FRUITY_PARENT": str(os.getpid())}
    p = subprocess.Popen(cmd, **how)
    job = _tie(p) if WINDOWS else None
    with _lock:
        for pid, (old, its) in list(_mine.items()):
            if old.poll() is not None:
                del _mine[pid]
                if its:
                    _close(its)
        _mine[p.pid] = (p, job)
    return p


def end(p: subprocess.Popen[Any] | None) -> None:
    """End a helper and whatever it started, now."""
    if p is None:
        return
    with _lock:
        _, job = _mine.pop(p.pid, (p, None))
    if job:
        _close(job, kill=True)
    elif sys.platform != "win32" and p.poll() is None:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, 9)
    if p.poll() is None:
        with contextlib.suppress(OSError):
            p.kill()


def end_all() -> None:
    with _lock:
        some = [p for p, _ in _mine.values()]
    for p in some:
        end(p)


def busy() -> bool:
    with _lock:
        return any(p.poll() is None for p, _ in _mine.values())


def with_parent() -> None:
    """In a helper on a Mac, where nothing ends it with the engine: it looks for itself."""
    up = os.environ.get("FRUITY_PARENT", "")
    if WINDOWS or not up.isdigit():
        return

    def look() -> None:
        while os.getppid() == int(up):
            time.sleep(1)
        os._exit(0)

    threading.Thread(target=look, name="fruity-parent", daemon=True).start()


# ── the window ─────────────────────────────────────────────────────────────


class _Window:
    """One open window, by its process. The handle keeps its number from being given to another."""

    def __init__(self, pid: int) -> None:
        self.pid, self.handle = pid, None
        if WINDOWS:
            import ctypes
            from ctypes import wintypes as w

            self._k = ctypes.WinDLL("kernel32")
            self._k.OpenProcess.restype = w.HANDLE
            self._k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
            self._k.CloseHandle.argtypes = [w.HANDLE]
            self.handle = self._k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE

    def there(self) -> bool:
        if WINDOWS:
            return bool(self.handle) and self._k.WaitForSingleObject(self.handle, 0) != 0
        # one this engine started itself stays listed after its end until somebody asks how it ended
        if sys.platform != "win32":
            with contextlib.suppress(OSError):
                if os.waitpid(self.pid, os.WNOHANG)[0] == self.pid:
                    return False
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass
        return True

    def close(self) -> None:
        if WINDOWS and self.handle:
            self._k.CloseHandle(self.handle)
            self.handle = None


class Doors:
    """Who has FruityLang open. When the last window goes, `hush` stops the sound at once and
    `stop` ends the engine. An engine without a window (Claude or a script started it) ends when
    nobody has asked for anything in a while, unless it was started to `stay`."""

    def __init__(
        self, hush: Callable[[], None], stop: Callable[[], None],
        stay: Callable[[], bool] = lambda: False, *, idle: float = IDLE, every: float = 1.0,
    ) -> None:  # fmt: skip
        self.hush, self.stop, self.stay = hush, stop, stay
        self.idle, self.every = idle, every
        self.windows: dict[int, _Window] = {}
        self.pages = 0  # open web sockets: also a page in a browser
        self.back = 4.0  # s a page has to come back after a knock
        self._ears: dict[asyncio.Future[Any], asyncio.AbstractEventLoop] = {}
        self.leaving = False
        self.last = time.monotonic()
        self._lock = threading.Lock()
        self._look = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, name="fruity-doors", daemon=True).start()

    def opened(self, pid: int) -> bool:
        """A window says it's here. False: too late, this engine is ending."""
        with self._lock:
            if self.leaving:
                return False
            if pid not in self.windows:
                self.windows[pid] = _Window(pid)
            return True

    def closed(self, pid: int) -> None:
        """A window says it goes. One that can't say so is noticed within a second."""
        with self._lock:
            gone = self.windows.pop(pid, None)
        if gone:
            gone.close()
            self._gone()

    def look(self) -> None:
        with self._lock:
            gone = [self.windows.pop(pid) for pid, w in list(self.windows.items()) if not w.there()]
        for w in gone:
            w.close()
        if gone:
            self._gone()
        elif self._forgotten():
            log.warning("nobody has used it for a while: ending")
            self._leave()

    def _forgotten(self) -> bool:
        if self.windows or self.pages or time.monotonic() - self.last < self.idle:
            return False
        return not (self.stay() or busy())

    def _gone(self) -> None:
        if self.windows:
            return
        with contextlib.suppress(Exception):
            self.hush()
        threading.Thread(target=self._after, name="fruity-leaving", daemon=True).start()

    def _after(self) -> None:
        """The page's last save may still be on its way. Its sockets go right after it."""
        until, knocked = time.monotonic() + 3, False
        while not self.windows and not self.leaving:
            if self.pages:
                time.sleep(0.05)
                if not knocked and time.monotonic() > until:
                    knocked = True
                    self._knock()
                continue
            time.sleep(self.back if knocked else 0.3)
            if not self.pages:  # else: open in a browser as well, until that goes too
                self._leave()
                return

    def _knock(self) -> None:
        """Let go of every page. One that is really open is back within a second or two; the
        remains of a window that was killed (a Mac keeps them for a while) are not."""
        with self._lock:
            ears, self._ears = self._ears, {}
        for ear, loop in ears.items():
            with contextlib.suppress(RuntimeError):  # its loop is over
                loop.call_soon_threadsafe(ear.cancel)

    def _leave(self) -> None:
        with self._lock:
            if self.windows or self.leaving:
                return  # opened again meanwhile
            self.leaving = True
        self.stop()

    def _run(self) -> None:
        while not self.leaving:
            self._look.wait(self.every)
            try:
                self.look()
            except Exception as e:
                log.warning("doors: %s", e)

    def around(self, app: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
        """The web app, with its pages and calls counted."""

        async def counted(scope: Any, receive: Any, send: Any) -> None:
            page = scope["type"] == "websocket"
            if scope.get("path") != "/pulse":
                self.last = time.monotonic()
            self.pages += page

            async def hear() -> Any:
                ear = asyncio.ensure_future(receive())
                with self._lock:
                    self._ears[ear] = asyncio.get_running_loop()
                try:
                    return await ear
                except asyncio.CancelledError:
                    with self._lock:
                        knocked = ear not in self._ears
                    if knocked:
                        return {"type": "websocket.disconnect", "code": 1012}
                    raise
                finally:
                    with self._lock:
                        self._ears.pop(ear, None)

            try:
                await app(scope, hear if page else receive, send)
            finally:
                if page:
                    self.pages -= 1
                    self.last = time.monotonic()

        return counted


def leave() -> None:
    """All is saved and closed: go now. Python's own way out waits for what plugins and .NET left
    running, which took longer than everything before it."""
    for out in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            out.flush()
    logging.shutdown()
    os._exit(0)


def last_word(tidy: Callable[[], None], after: float = PATIENCE) -> None:
    """However the proper end goes, in `after` seconds there is nothing left of it."""

    def over() -> None:
        time.sleep(after)
        with contextlib.suppress(Exception):
            tidy()
        end_all()
        os._exit(0)

    threading.Thread(target=over, name="fruity-end", daemon=True).start()
