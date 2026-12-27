"""What FruityLang does its own way on a Mac: its app folder, the window's permissions, listening to
what plays, choosing a folder, and swapping itself for a newer version."""

# pyright: basic
from __future__ import annotations

import contextlib
import logging
import os
import platform
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from typing import Any

log = logging.getLogger("fruitylang.mac")
ON = sys.platform == "darwin"
APP = "FruityLang.app"
EXE = "Contents/MacOS/FruityLang"
SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_"


def chip() -> str:
    """Which of the two Mac downloads fits: arm64 (M1 and later) or x86_64 (Intel). A copy for Intel
    also runs on an M chip, only slower: then the right one is offered."""
    if platform.machine() == "arm64":
        return "arm64"
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        asked = ["sysctl", "-n", "sysctl.proc_translated"]
        if subprocess.run(asked, capture_output=True, text=True, timeout=5).stdout.strip() == "1":
            return "arm64"
    return "x86_64"


def asset() -> str:
    return f"FruityLang-Mac-{chip()}.zip"


def bundle(exe: str | Path | None = None) -> Path | None:
    """The .app that a program is in."""
    p = Path(exe or sys.executable)
    return next((a for a in p.parents if a.suffix == ".app"), None)


# ── processes ─────────────────────────────────────────────────────────────


def parents() -> dict[int, int]:
    out: dict[int, int] = {}
    with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
        said = subprocess.run(
            ["ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=5
        )
        for line in said.stdout.splitlines():
            pid, up = line.split()
            out[int(pid)] = int(up)
    return out


def program(pid: int) -> str:
    """The path of the program with that number, or ""."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        return subprocess.run(
            ["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True, timeout=5
        ).stdout.strip()
    return ""


def is_ours(pid: int) -> bool:
    return pid > 1 and pid != os.getpid() and Path(program(pid)).name == "FruityLang"


# ── the Finder and the settings ───────────────────────────────────────────


def reveal(path: str | Path, *, inside: bool = False) -> None:
    subprocess.Popen(["open", *([] if inside else ["-R"]), str(path)], close_fds=True)


def privacy(page: str) -> None:
    subprocess.Popen(["open", SETTINGS + page], close_fds=True)


def choose_folder(title: str) -> str:
    """The Mac's own box to choose a folder. "" when they change their mind."""
    words = title.replace("\\", "").replace('"', "'")
    script = f'activate\nPOSIX path of (choose folder with prompt "{words}")'
    said = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
    return said.stdout.strip() if said.returncode == 0 else ""


# ── listening to what plays ───────────────────────────────────────────────


class Output:
    """Everything the Mac plays (plugins/src/mac/tap.mm). The same shape as levels.Output."""

    rate = 44100

    def __init__(self, stereo: bool = False) -> None:
        import numpy as np

        from fruitylang.studio import suite

        self.stereo, self.d = stereo, suite.dll()
        if self.d is None:
            raise OSError("no sound engine")
        self.room = np.zeros((8192, 2), np.float32)
        self.ptr: Any = self.d.lang_tap(0, 0)
        if self.d.lang_tap_state(self.ptr) != 1:
            self.close()
            raise OSError("this Mac doesn't let FruityLang listen (macOS 14.2 or newer can)")

    def moved(self) -> bool:
        return False  # it listens to the programs, not to one pair of speakers

    def read(self) -> list[Any]:
        out: list[Any] = []
        while n := self.d.lang_tap_read(self.ptr, self.room.ctypes.data, len(self.room)):
            x = self.room[:n].copy()
            out.append(x if self.stereo else x.mean(axis=1))
        return out

    def close(self) -> None:
        if self.ptr:
            self.d.lang_tap_close(self.ptr)
            self.ptr = None


class Own:
    """What FruityLang itself plays, for the lights that move with the music: hearing everything
    would make the Mac ask to record its sound, only for looks."""

    rate = 48000

    def __init__(self) -> None:
        import ctypes

        import numpy as np

        from fruitylang.studio import suite

        self.d = suite.dll()
        if self.d is None:
            raise OSError("no sound engine")
        self.d.lang_own.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint64)]
        self.room, self.at = np.zeros((8192, 2), np.float32), ctypes.c_uint64()

    def moved(self) -> bool:
        return False

    def read(self) -> list[Any]:
        import ctypes

        n = self.d.lang_own(self.room.ctypes.data, len(self.room), ctypes.byref(self.at))
        return [self.room[:n].mean(axis=1)] if n else []

    def close(self) -> None:
        pass


# ── the window ────────────────────────────────────────────────────────────


def allow_recording() -> None:
    """Let our own page use the microphone and the camera without a browser's question. The Mac's
    own question, asked once, still decides. Before the window is made."""
    try:
        import objc  # pyright: ignore
        from webview.platforms.cocoa import BrowserView

        def ask(self: Any, view: Any, origin: Any, frame: Any, kind: Any, decide: Any) -> None:
            ours = str(origin.host()) == "127.0.0.1"
            decide(1 if ours else 0)  # grant, or ask

        name = (
            "webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:"
        )
        objc.classAddMethods(
            BrowserView.BrowserDelegate,
            [objc.selector(ask, selector=name.encode(), signature=b"v@:@@@q@?")],
        )
        objc.registerMetaDataForSelector(
            b"NSObject", name.encode(),
            {"arguments": {6: {"callable": {"retval": {"type": b"v"},
             "arguments": {0: {"type": b"^v"}, 1: {"type": b"q"}}}}}},
        )  # fmt: skip
    except Exception as e:  # the page then asks, as in a browser
        log.warning("microphone permission: %s", e)


def dress(window: Any) -> None:
    """A black title bar, and every picture the screen can show: 120 a second on a MacBook Pro."""

    def do() -> None:
        import AppKit  # pyright: ignore

        w = window.native
        if w is None:
            return
        w.setAppearance_(AppKit.NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))
        w.setTitlebarAppearsTransparent_(True)
        w.setBackgroundColor_(AppKit.NSColor.blackColor())
        with contextlib.suppress(Exception):  # pywebview paints the bar grey after that
            bar = w.contentView().superview().subviews().lastObject()
            bar.setBackgroundColor_(AppKit.NSColor.blackColor())
        with contextlib.suppress(Exception):
            from webview.platforms.cocoa import BrowserView

            view = BrowserView.instances[window.uid].webview
            # the first click on the window counts, and no rubber band around the page
            prefs = view.configuration().preferences()
            for f in type(prefs)._features():
                if str(f.key()) == "PreferPageRenderingUpdatesNear60FPSEnabled":
                    prefs._setEnabled_forFeature_(False, f)

    try:
        from PyObjCTools import AppHelper  # pyright: ignore

        AppHelper.callAfter(do)
    except Exception as e:
        log.warning("the window's looks: %s", e)


def is_fullscreen(window: Any) -> bool:
    with contextlib.suppress(Exception):
        return bool(window.native.styleMask() & (1 << 14))
    return False


# ── the page ──────────────────────────────────────────────────────────────

WORDS = (
    ("Ctrl+Shift+", "⇧⌘"), ("Ctrl+", "⌘"), ("Ctrl ", "⌘"), ("Windows settings", "System Settings"),
    ("Windows' settings", "System Settings"), ("Windows' ", "the Mac's "), ("Windows", "macOS"),
    ("this PC", "this Mac"), ("your PC", "your Mac"), ("the PC", "the Mac"),
    ("Explorer", "the Finder"),
)  # fmt: skip


@cache
def _served(path: str, _changed: float) -> str:
    text = Path(path).read_text("utf-8")
    if path.endswith(".css"):  # what Safari's engine calls it before macOS 15
        return re.sub(r"(?<![-\w])backdrop-filter:([^;}]+)",
                      r"-webkit-backdrop-filter:\1;backdrop-filter:\1", text)  # fmt: skip
    for pc, here in WORDS:
        text = text.replace(pc, here)
    if path.endswith("index.html"):
        text = text.replace(
            "<script src=", '<script src="/studio/mac.js"></script>\n<script src=', 1
        )
    return text


def served(file: Path) -> str | None:
    """A page, style or script of the Studio in the Mac's words. None: it goes out as it is."""
    if not ON or file.suffix not in (".js", ".css", ".html"):
        return None
    return _served(str(file), file.stat().st_mtime)


# ── a newer version ───────────────────────────────────────────────────────


def place() -> Path:
    from fruitylang.paths import fruity_home

    f = fruity_home() / "cache" / "update" / "FruityLang.zip"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.unlink(missing_ok=True)
    return f


def swap(source: Path) -> str:
    """Put the app in `source` (a .zip) where this one is: it must run and say its version first."""
    import shutil

    from fruitylang import update

    here = bundle()
    if here is None:
        raise update.UpdateError("This is the source version: it updates with git, not from a file")
    if "/AppTranslocation/" in str(here) or str(here).startswith("/Volumes/"):
        raise update.UpdateError("Drag FruityLang into Applications first, then open it from there")
    if not os.access(here.parent, os.W_OK):
        raise update.UpdateError(f"FruityLang may not change {here.parent}. Drag the new version "
                                 "from the website there")  # fmt: skip
    room = here.with_name(".FruityLang-new")
    shutil.rmtree(room, ignore_errors=True)
    old = here.with_name(".FruityLang-old.app")
    try:
        subprocess.run(["ditto", "-x", "-k", str(source), str(room)], check=True,
                       capture_output=True)  # fmt: skip
        new = room / APP
        version = update.probe(new / EXE)
        shutil.rmtree(old, ignore_errors=True)
        os.replace(here, old)
        try:
            os.replace(new, here)
        except OSError:
            os.replace(old, here)
            raise
    except (OSError, subprocess.SubprocessError) as e:
        update.note(f"swapping failed: {e}")
        raise update.UpdateError(f"The new version couldn't be put in place ({e})") from None
    finally:
        shutil.rmtree(room, ignore_errors=True)
        if source.parent.name == "update":  # our own download, not a file someone chose
            source.unlink(missing_ok=True)
    return version


def relaunch() -> subprocess.Popen[Any]:
    """Open the new app. `-W` keeps this waiting for as long as it is open."""
    from fruitylang import update

    here = bundle()
    assert here is not None
    return subprocess.Popen(
        ["open", "-n", "-W", str(here), "--args", "--after-update"], env=update.clean_env(),
        close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )  # fmt: skip


def tidy() -> bool:
    import shutil

    here = bundle()
    if here is None:
        return True
    old = here.with_name(".FruityLang-old.app")
    shutil.rmtree(old, ignore_errors=True)
    return not old.exists()


def close_window(pid: int) -> None:
    import time

    for how in (15, 9):  # please, then now
        if not is_ours(pid):
            return
        with contextlib.suppress(OSError):
            os.kill(pid, how)
        time.sleep(1.2)
