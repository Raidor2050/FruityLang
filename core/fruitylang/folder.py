"""FruityLang on Windows is a small program and a folder of parts beside it.

    FruityLang.exe              starts at once: nothing has to be unpacked first
    FruityLang-0.41.0\\          its parts. Each version has its own, so an update puts the next
                                one beside it and swaps only the small program

What people download is one file, the carrier (carrier.py), with both packed inside. Only the
standard library here: the carrier is made of this.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sys
import tarfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fruitylang import __version__
from fruitylang.paths import home_dir

APP = "FruityLang"
PARTS = re.compile(rf"{APP}-(\d+(?:\.\d+)+)(\.part|\.gone)?", re.I)
NO_WINDOW = 0x08000000


class UpdateError(ValueError):
    """Something the person can read."""


def note(text: str) -> None:
    """A line in run/update.log, so a PC where updating fails can say why."""
    with contextlib.suppress(OSError):
        f = Path(home_dir()) / "run" / "update.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.is_file() and f.stat().st_size > 200_000:
            f.unlink()
        with open(f, "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {__version__}: {text}\n")


def patiently(do: Callable[[], Any], seconds: float = 20.0) -> Any:
    """Antivirus programs hold a new file for a moment to look at it: try until they let go."""
    end = time.monotonic() + seconds
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.25)


def clean_env() -> dict[str, str]:
    """A packed program must use its own parts, not borrow ours."""
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def hide_own_console() -> None:
    """Double-clicked: Windows gave us a console of our own. Hide it.

    Started from a terminal, the console is shared (more than one process on it): leave it.
    """
    if sys.platform != "win32":
        return
    import ctypes

    k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    procs = (ctypes.c_uint * 16)()
    n = int(k32.GetConsoleProcessList(procs, 16))
    ours = {os.getpid(), os.getppid()}  # us and what unpacked us
    if 0 < n <= 16 and all(int(procs[i]) in ours for i in range(n)):
        ctypes.windll.user32.ShowWindow(k32.GetConsoleWindow(), 0)  # type: ignore[attr-defined]


def free_name(target: Path) -> Path:
    """A name beside the program for the next one. One that got stuck may still be in use."""
    for name in ("new", *(f"new{i}" for i in range(1, 9))):
        spot = target.with_name(f"{target.stem}.{name}.exe")
        try:
            spot.unlink(missing_ok=True)
            return spot
        except OSError:
            continue
    return target.with_name(f"{target.stem}.new9.exe")


# ── the parts ──────────────────────────────────────────────────────────────


def parts_of(exe: Path, version: str = __version__) -> Path | None:
    """The folder that `exe` needs beside it. None for the source version and older ones."""
    folder = exe.with_name(f"{APP}-{version}")
    return folder if folder.is_dir() else None


def put_parts(folder: Path, version: str, fill: Callable[[Path], None]) -> Path:
    """`folder`/FruityLang-version, whole or not at all. `fill` puts everything in a new folder."""
    there = folder / f"{APP}-{version}"
    half, gone = (there.with_name(there.name + end) for end in (".part", ".gone"))
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(half, ignore_errors=True)
    shutil.rmtree(gone, ignore_errors=True)
    try:
        if there.exists():
            try:
                there.rename(gone)
            except OSError:  # a FruityLang of this very version is open: its parts are good
                return there
        fill(half)
        patiently(lambda: half.rename(there))
    except OSError as e:
        with contextlib.suppress(OSError):
            if gone.exists() and not there.exists():
                gone.rename(there)
        note(f"the parts didn't get in place: {e}")
        raise UpdateError(
            "There isn't enough room on this drive for FruityLang"
            if e.errno == 28
            else f"FruityLang may not write to {folder}"
        ) from None
    finally:
        shutil.rmtree(half, ignore_errors=True)
        shutil.rmtree(gone, ignore_errors=True)
    return there


def unpack(payload: Path, folder: Path, version: str) -> Path:
    """Put what the carrier brought into `folder`. The small program gets a name of its own."""
    spot = free_name(folder / f"{APP}.exe")

    def fill(to: Path) -> None:
        to.mkdir()
        with tarfile.open(payload, "r:xz") as tar:
            tar.extractall(to, filter="data")
        (to / f"{APP}.exe").rename(spot)

    if put_parts(folder, version, fill) and not spot.is_file():  # its parts were in use
        with tarfile.open(payload, "r:xz") as tar:
            f = tar.extractfile(f"{APP}.exe")
            assert f is not None
            spot.write_bytes(f.read())
    return spot


# ── in and out ─────────────────────────────────────────────────────────────


def swap(target: Path, new: Path) -> Path:
    """Put `new` where `target` is. Windows can rename a running exe, just not overwrite it."""
    old = target.with_name(target.stem + ".old.exe")
    for attempt in range(20):  # a leftover from last time may still be in use
        try:
            old.unlink(missing_ok=True)
            break
        except OSError:
            old = target.with_name(f"{target.stem}.old{attempt}.exe")
    try:
        patiently(lambda: os.replace(target, old))
        try:
            patiently(lambda: os.replace(new, target))
        except OSError:
            patiently(lambda: os.replace(old, target))
            raise
    except OSError as e:
        note(f"swapping failed: {e}")
        raise UpdateError(f"Windows wouldn't replace FruityLang.exe ({e.strerror})") from None
    if getattr(sys, "frozen", False) and target.resolve() == Path(sys.executable).resolve():
        read_from(old)
    return old


def read_from(exe: Path) -> None:
    """This program still loads parts of itself from its own file, which just moved."""
    with contextlib.suppress(Exception):
        import pyimod02_importers as loader  # pyright: ignore

        loader.pyz_archive._filename = str(exe)  # pyright: ignore


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def tidy(target: Path, version: str = __version__) -> bool:
    """Remove what updates leave beside the program. False: something still holds a file. Parts
    of a newer version stay, since another program may be putting them there this moment."""
    clean = True
    for kind in ("old", "new"):
        for f in target.parent.glob(f"{target.stem}.{kind}*.exe"):
            try:
                f.unlink()
            except OSError:
                clean = False
    for d in list(target.parent.glob(f"{APP}-*")):
        m = PARTS.fullmatch(d.name)
        if m is None or not d.is_dir() or _number(m[1]) >= _number(version):
            continue
        try:  # one that is in use can't be renamed, so it goes as a whole or not at all
            aside = d if m[2] else d.rename(d.with_name(d.name + ".gone"))
            shutil.rmtree(aside)
        except OSError:
            clean = False
    return clean
