"""Start FruityLang's daemon when you log in (Windows), so FL links up the moment it opens.

Uses the per-user Run key (no admin rights): ``HKCU\\...\\CurrentVersion\\Run\\FruityLang``.
The command starts the daemon detached and exits, so no window stays open.
"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "FruityLang"


def command(exe: Path | None = None) -> str:
    """What Windows runs at login: `exe`, or else this program, with --start-daemon."""
    if exe is not None:
        return f'"{exe}" --start-daemon'
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --start-daemon'
    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pythonw}" -m fruitylang.launcher --start-daemon'


def enabled() -> str | None:
    """The registered command, or None."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, VALUE)[0])
    except OSError:
        return None


def enable(exe: Path | None = None) -> str:
    import winreg

    cmd = command(exe)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, cmd)
    return cmd


def disable() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE)
        return True
    except OSError:
        return False
