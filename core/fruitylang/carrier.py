"""What people download on Windows: one file that brings the program and its parts (folder.py).

* Called "Install FruityLang.exe" it opens the installer.
* An older FruityLang that updates puts it in the place of FruityLang.exe and starts it with
  ``--after-update``. It puts the real program there instead, and starts that.
* A newer one asks it with ``--unfold FOLDER`` to put everything there, and does the rest itself.

It takes a moment to start, which is why nothing goes on using it.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fruitylang import __version__, folder
from fruitylang.paths import home_dir

PAYLOAD = "FruityLang.tar.xz"
FROM = "FRUITY_CARRIER"  # tells the installer where this file is


def _engine() -> int:
    """The process id of the FruityLang engine that runs now, or 0."""
    with contextlib.suppress(OSError, ValueError, KeyError):
        card = Path(home_dir()) / "run" / "daemon.json"
        return int(json.loads(card.read_text(encoding="utf-8"))["pid"])
    return 0


def _until_gone(pid: int, seconds: float) -> None:
    """Wait for that program to end."""
    if sys.platform != "win32" or not pid:
        return
    import ctypes

    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k32.OpenProcess(0x00100000, False, pid))  # SYNCHRONIZE
    if h.value:
        k32.WaitForSingleObject(h, int(seconds * 1000))
        k32.CloseHandle(h)


def _start(exe: Path, args: list[str]) -> subprocess.Popen[bytes]:
    """On its own, as a double-click would."""
    return subprocess.Popen(
        [str(exe), *args], env=folder.clean_env(), close_fds=True, cwd=str(exe.parent),
        creationflags=0x00000008 | 0x00000200 if os.name == "nt" else 0,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip


def _say(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.WinDLL("user32").MessageBoxW(0, text, folder.APP, 0x30)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["version"]:
        print(__version__)
        return 0
    me, payload = Path(sys.executable), Path(__file__).with_name(PAYLOAD)
    if args[:1] == ["--unfold"]:
        try:
            print(folder.unpack(payload, Path(args[1]), __version__))
        except folder.UpdateError as e:
            print(e)
            return 3
        return 0
    folder.hide_own_console()
    installing = args[:1] in (["--install"], ["--uninstall"])
    if not installing and me.stem.lower().startswith("install"):
        installing, args = True, ["--install", *args]
    if not installing:
        try:
            real = folder.unpack(payload, me.parent, __version__)
            folder.swap(me, real)
        except folder.UpdateError as e:
            folder.note(f"the carrier can't unfold: {e}")  # then only for this once
            if args[:1] == ["--after-update"]:
                _say(f"{e}. Install FruityLang again to repair it.")
                return 1
        else:
            if args and args[:1] != ["--after-update"]:
                return subprocess.run([str(me), *args], env=folder.clean_env(), check=False,
                                      ).returncode  # fmt: skip
            before = _engine()
            child = _start(me, args)
            # the old program watches us: we stay until it has been closed
            end = time.monotonic() + 120
            while args and before and time.monotonic() < end and child.poll() is None:
                if _engine() != before:
                    _until_gone(before, 20)  # it says that we failed if we end before it does
                    break
                time.sleep(0.3)
            return 0
    with tempfile.TemporaryDirectory(dir=payload.parent, ignore_cleanup_errors=True) as tmp:
        try:
            real = folder.unpack(payload, Path(tmp), __version__)
            exe = real.rename(real.with_name(f"{folder.APP}.exe"))
        except (folder.UpdateError, OSError) as e:
            _say(f"FruityLang couldn't be unpacked: {e}")
            return 1
        env = {**folder.clean_env(), FROM: str(me)}
        return subprocess.run([str(exe), *args], env=env, check=False).returncode
