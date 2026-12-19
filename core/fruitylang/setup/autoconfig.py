"""Zero-touch wiring on Windows: loopMIDI ports and FL Studio's MIDI settings.

Both apps keep their settings in the registry (checked on FL 21.2 and loopMIDI 1.0.16):

* loopMIDI: ``HKCU\\Software\\Tobias Erichsen\\loopMIDI\\Ports``, one DWORD per port
  name. loopMIDI reads it when it starts, so new ports need a (re)start.
* FL 21: ``HKCU\\Software\\Image-Line\\FL Studio 21\\Devices\\MIDI input|output\\<port>``.
  FL reads these at start-up and writes them back when it quits, so we only write
  while FL is closed (otherwise FL would overwrite us).

Every value we change is saved to ``~/FruityLang/backups/<time>/registry.json``
first. Nothing here runs on other platforms (macOS uses IAC/virtual ports).
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fruitylang.bridge.rtmidi_transport import IN_PORT, OUT_PORT
from fruitylang.fl_files import HARDWARE_FOLDER
from fruitylang.paths import fruity_home

NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # no command window flashing up
LOOPMIDI_KEY = r"Software\Tobias Erichsen\loopMIDI"
FL_DEVICES_KEY = r"Software\Image-Line\FL Studio 21\Devices"
SCRIPT_TYPE = "-3"  # FL's "Type" for an input driven by a controller script
PARK_PORT = 199  # where output 'FruityLang Out' goes so FL can't pair it with the script
LOOPMIDI_PATHS = (
    r"C:\Program Files (x86)\Tobias Erichsen\loopMIDI\loopMIDI.exe",
    r"C:\Program Files\Tobias Erichsen\loopMIDI\loopMIDI.exe",
)
LOOPMIDI_URL = "https://www.tobias-erichsen.de/software/loopmidi.html"


class FlIsRunning(Exception):
    """FL rewrites its MIDI settings when it quits, so we can't change them while it runs."""


@dataclass
class Result:
    changed: list[str] = field(default_factory=list[str])
    notes: list[str] = field(default_factory=list[str])
    backup: Path | None = None


def supported() -> bool:
    return sys.platform == "win32"


# ── registry helpers (winreg is imported lazily: Windows only) ────────────


def _read_values(path: str) -> dict[str, Any] | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            out: dict[str, Any] = {}
            i = 0
            while True:
                try:
                    name, value, _kind = winreg.EnumValue(k, i)
                except OSError:
                    return out
                out[name] = value
                i += 1
    except OSError:
        return None


def _subkeys(path: str) -> list[str]:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            names: list[str] = []
            i = 0
            while True:
                try:
                    names.append(winreg.EnumKey(k, i))
                except OSError:
                    return names
                i += 1
    except OSError:
        return []


def _write(path: str, values: dict[str, Any]) -> None:
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
        for name, value in values.items():
            kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ
            winreg.SetValueEx(k, name, 0, kind, value)


def _backup(snapshot: dict[str, Any]) -> Path:
    folder = fruity_home() / "backups" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "registry.json"
    path.write_text(json.dumps(snapshot, indent=2, default=str), encoding="utf-8")
    return path


# ── loopMIDI ──────────────────────────────────────────────────────────────


def loopmidi_exe() -> Path | None:
    for p in LOOPMIDI_PATHS:
        if Path(p).is_file():
            return Path(p)
    return None


def loopmidi_running() -> bool:
    return any(p.name.lower() == "loopmidi.exe" for p in _processes())


def loopmidi_ports() -> list[str]:
    return sorted((_read_values(LOOPMIDI_KEY + r"\Ports") or {}).keys())


def ensure_loopmidi_ports(names: tuple[str, ...] = (OUT_PORT, IN_PORT)) -> list[str]:
    """Add our port names to loopMIDI's saved ports. Returns the names that were missing."""
    have = set(loopmidi_ports())
    missing = [n for n in names if n not in have]
    if missing:
        _write(LOOPMIDI_KEY + r"\Ports", {n: 1 for n in missing})
    return missing


def start_loopmidi() -> bool:
    """Start loopMIDI minimised (it then lives in the tray). False if it isn't installed."""
    exe = loopmidi_exe()
    if exe is None:
        return False
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    startup = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
    startup.dwFlags |= 0x00000001  # STARTF_USESHOWWINDOW
    startup.wShowWindow = 7  # SW_SHOWMINNOACTIVE
    subprocess.Popen([str(exe)], creationflags=flags, startupinfo=startup, close_fds=True)
    return True


def stop_loopmidi() -> None:
    subprocess.run(
        ["taskkill", "/IM", "loopMIDI.exe", "/F"],
        capture_output=True,
        check=False,
        timeout=10,
        creationflags=NO_WINDOW,
    )


def restart_loopmidi() -> str:
    """Restart loopMIDI to revive a dead port. Every loopMIDI port drops for a moment, and FL
    has to be restarted after, so this only runs when the user asks for it."""
    stop_loopmidi()
    time.sleep(1)
    return ensure_ports_live()


def ensure_ports_live(*, restart_if_missing: bool = False, wait: float = 6.0) -> str:
    """Make sure both FruityLang ports exist right now.

    Returns "ok", "started" (we started loopMIDI), "restarted", "not_installed" or "missing".
    """
    from fruitylang.bridge.rtmidi_transport import list_ports

    def live() -> bool:
        try:
            ins, outs = list_ports()
        except Exception:
            return False
        return any(p.startswith(OUT_PORT) for p in outs) and any(p.startswith(IN_PORT) for p in ins)

    if live():
        return "ok"
    if loopmidi_exe() is None:
        return "not_installed"
    added = ensure_loopmidi_ports()
    outcome = "started"
    if loopmidi_running():
        if not (added or restart_if_missing):
            return "missing"
        stop_loopmidi()  # loopMIDI only reads its port list at start-up
        time.sleep(1)
        outcome = "restarted"
    start_loopmidi()
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if live():
            return outcome
        time.sleep(0.25)
    return "missing"


# ── FL Studio 21 MIDI settings ────────────────────────────────────────────


def fl_midi_settings() -> dict[str, dict[str, dict[str, Any]]]:
    """{'input': {port: values}, 'output': {port: values}} as FL saved them."""
    out: dict[str, dict[str, dict[str, Any]]] = {"input": {}, "output": {}}
    for side, sub in (("input", "MIDI input"), ("output", "MIDI output")):
        for name in _subkeys(f"{FL_DEVICES_KEY}\\{sub}"):
            out[side][name] = _read_values(f"{FL_DEVICES_KEY}\\{sub}\\{name}") or {}
    return out


def fl_configured(settings: dict[str, dict[str, dict[str, Any]]] | None = None) -> bool:
    s = settings if settings is not None else fl_midi_settings()
    inp = s["input"].get(OUT_PORT, {})
    port = str(inp.get("Port", "-1"))
    return (
        str(inp.get("Enabled")) == "1"
        and str(inp.get("Type")) == SCRIPT_TYPE
        and inp.get("ScriptFolder") == HARDWARE_FOLDER
        and port != "-1"
        and str(s["output"].get(IN_PORT, {}).get("Port", "-1")) == port
        and _parked(s, int(port))
    )


def _used_ports(settings: dict[str, dict[str, dict[str, Any]]]) -> set[int]:
    """Ports taken by devices other than the two FruityLang ports."""
    used: set[int] = set()
    for side in ("input", "output"):
        for name, vals in settings[side].items():
            if name in (OUT_PORT, IN_PORT):
                continue
            with contextlib.suppress(ValueError):
                used.add(int(str(vals.get("Port", "-1"))))
    used.discard(-1)
    return used


def _parked(settings: dict[str, dict[str, dict[str, Any]]], port: int) -> bool:
    """Is output 'FruityLang Out' on a port of its own (not none, not ours, not shared)?

    FL 21 pairs a script's input with the output of the same name. If that output has
    no port, FL gives it the script's port at start-up, so every reply loops back into
    FL's own input, and a multi-frame reply hangs FL. A dedicated port stops that.
    """
    try:
        parked = int(str(settings["output"].get(OUT_PORT, {}).get("Port", "-1")))
    except ValueError:
        return False
    return parked >= 0 and parked != port and parked not in _used_ports(settings)


def pick_port(settings: dict[str, dict[str, dict[str, Any]]]) -> int:
    """Our current port if set, else the lowest port no other device uses."""
    current = str(settings["input"].get(OUT_PORT, {}).get("Port", "-1"))
    if current not in ("-1", ""):
        return int(current)
    used = _used_ports(settings)
    return next(p for p in range(1, 256) if p not in used)


def pick_park_port(settings: dict[str, dict[str, dict[str, Any]]], port: int) -> int:
    """Where to park output 'FruityLang Out': its current port if fine, else 199 or below."""
    if _parked(settings, port):
        return int(str(settings["output"][OUT_PORT]["Port"]))
    used = _used_ports(settings) | {port}
    return next(p for p in range(PARK_PORT, 0, -1) if p not in used)


def configure_fl(*, fl_running: bool) -> Result:
    """Point FL's MIDI settings at FruityLang: input script + matching output, no loop."""
    settings = fl_midi_settings()
    result = Result()
    if fl_configured(settings):
        result.notes.append("FL's MIDI settings already point at FruityLang")
        return result
    if fl_running:
        raise FlIsRunning()
    port = str(pick_port(settings))
    result.backup = _backup({"fl_midi": settings, "loopmidi_ports": loopmidi_ports()})
    _write(
        f"{FL_DEVICES_KEY}\\MIDI input\\{OUT_PORT}",
        {"Type": SCRIPT_TYPE, "ScriptFolder": HARDWARE_FOLDER, "Port": port, "Enabled": "1"},
    )
    _write(f"{FL_DEVICES_KEY}\\MIDI output\\{IN_PORT}", {"Port": port})
    # Park the same-named output on a port of its own: see _parked().
    park = str(pick_park_port(settings, int(port)))
    _write(f"{FL_DEVICES_KEY}\\MIDI output\\{OUT_PORT}", {"Port": park})
    # The other loopMIDI port must not be a second FruityLang input.
    if str(settings["input"].get(IN_PORT, {}).get("Enabled", "0")) == "1":
        _write(f"{FL_DEVICES_KEY}\\MIDI input\\{IN_PORT}", {"Enabled": "0"})
    result.changed.append(
        f"FL: input '{OUT_PORT}' runs the FruityLang script on port {port}; "
        f"output '{IN_PORT}' on port {port}; output '{OUT_PORT}' parked on port {park}"
    )
    return result


# ── processes ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Proc:
    pid: int
    name: str


def _processes() -> list[_Proc]:
    if sys.platform != "win32":
        return []
    out = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
        creationflags=NO_WINDOW,
    ).stdout
    procs: list[_Proc] = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[1].isdigit():
            procs.append(_Proc(int(parts[1]), parts[0]))
    return procs


def fl_running() -> bool:
    return any(p.name.lower() in ("fl64.exe", "fl.exe") for p in _processes())


def open_download_page() -> None:
    if sys.platform == "win32":
        os.startfile(LOOPMIDI_URL)  # type: ignore[attr-defined]
