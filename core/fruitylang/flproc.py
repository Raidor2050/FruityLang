"""Is FL Studio running? Stdlib only (ctypes on Windows, `ps` elsewhere).

Lets FruityLang tell "FL isn't running" apart from "FL is running but the
FruityLang script isn't enabled", and link up by itself when FL starts, even
when FL sits minimised or in the background.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

# FL's executables on Windows; FL64.exe is the usual one. On macOS the app is "FL Studio N".
WINDOWS_NAMES = frozenset({"fl64.exe", "fl.exe", "fl64 (scaled).exe", "fl (scaled).exe"})
MAC_MARKER = "/FL Studio"


@dataclass(frozen=True)
class FlProcess:
    pid: int
    name: str
    path: str = ""


def find_fl() -> list[FlProcess]:
    """Running FL Studio processes (empty if none, or if we can't tell)."""
    try:
        if sys.platform == "win32":
            return _find_windows()
        return _find_posix()
    except Exception:
        return []


class Finder:
    """`find_fl`, for asking often. Going through every program on the computer takes about 12 ms;
    asking whether the ones it found are still there takes nothing. So it goes through them
    again only when one is gone, and otherwise every `every` seconds."""

    def __init__(self, every: float = 2.0, none: float = 0.5) -> None:
        self.every, self.none = every, none
        self._lock = threading.Lock()
        self._found: list[FlProcess] = []
        self._at = -1e9

    def __call__(self) -> list[FlProcess]:
        with self._lock:
            old = time.monotonic() - self._at
            if old > (self.every if self._found else self.none) or not all(
                _alive(p.pid) for p in self._found
            ):
                self._found, self._at = find_fl(), time.monotonic()
            return list(self._found)


def _alive(pid: int) -> bool:
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = wintypes.HANDLE
    handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return False
    try:
        return k32.WaitForSingleObject(wintypes.HANDLE(handle), 0) == 0x102  # still running
    finally:
        k32.CloseHandle(wintypes.HANDLE(handle))


def fl_running() -> bool:
    return bool(find_fl())


def _find_windows() -> list[FlProcess]:
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    some = [(pid, name) for pid, _, name in _snapshot(k32) if name.lower() in WINDOWS_NAMES]
    return [FlProcess(pid, name, _image_path(k32, pid)) for pid, name in some]


def parents() -> dict[int, int]:
    """Every process that runs, and the one that started it."""
    if sys.platform == "darwin":
        from fruitylang import mac

        return mac.parents()
    if sys.platform != "win32":
        return {}
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    return {pid: up for pid, up, _ in _snapshot(k32)}


def _snapshot(k32: Any) -> list[tuple[int, int, str]]:
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if snap in (None, wintypes.HANDLE(-1).value):
        return []
    found: list[tuple[int, int, str]] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            found.append(
                (int(entry.th32ProcessID), int(entry.th32ParentProcessID), str(entry.szExeFile))
            )
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return found


def _image_path(k32: object, pid: int) -> str:
    import ctypes
    from ctypes import wintypes

    handle = k32.OpenProcess(0x1000, False, pid)  # type: ignore[attr-defined]  # QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):  # type: ignore[attr-defined]
            return buf.value
        return ""
    finally:
        k32.CloseHandle(handle)  # type: ignore[attr-defined]


def image_path(pid: int) -> str:
    """The program behind a process id ("" when there is none). Windows only."""
    import ctypes

    return _image_path(ctypes.windll.kernel32, pid)  # type: ignore[attr-defined]


def _find_posix() -> list[FlProcess]:
    out = subprocess.run(
        ["ps", "-axo", "pid=,comm="], capture_output=True, text=True, timeout=3, check=False
    ).stdout
    found: list[FlProcess] = []
    for line in out.splitlines():
        pid, _, comm = line.strip().partition(" ")
        if MAC_MARKER in comm and pid.isdigit() and int(pid) != os.getpid():
            found.append(FlProcess(int(pid), os.path.basename(comm), comm))
    return found
