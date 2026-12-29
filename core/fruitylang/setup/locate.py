"""Find FL Studio and Claude Code on any Windows PC, wherever they were installed.

Looks from the most to the least certain: what the person chose, what is running, what the
program wrote to the registry, then the usual folders on every fixed drive.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home

FL_NAMES = ("FL64.exe", "FL.exe")
SUPPORTED = 21
_seen: Path | None = None  # looking through every drive once is enough
_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


# ── what the person chose, kept between runs ───────────────────────────────


def _config() -> Path:
    return fruity_home() / "config.json"


def load_config() -> dict[str, Any]:
    try:
        data: Any = json.loads(_config().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def save_config(**values: Any) -> None:
    path = _config()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({**load_config(), **values}, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ── FL Studio ──────────────────────────────────────────────────────────────


def fl_version(exe: Path) -> int | None:
    """The major version, from the file itself or else the folder's name."""
    if sys.platform == "win32":
        import ctypes

        dll = ctypes.WinDLL("version")
        size = dll.GetFileVersionInfoSizeW(str(exe), None)
        if size:
            buf = ctypes.create_string_buffer(size)
            ptr, n = ctypes.c_void_p(), ctypes.c_uint()
            if dll.GetFileVersionInfoW(str(exe), 0, size, buf) and dll.VerQueryValueW(
                buf, "\\", ctypes.byref(ptr), ctypes.byref(n)
            ):
                info = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32))
                major = int(info[2]) >> 16
                if major:
                    return major
    m = re.search(r"FL Studio (\d+)", str(exe.parent))
    return int(m[1]) if m else None


def _exe_in(folder: str | Path) -> Path | None:
    p = Path(folder)
    if p.name.lower() in ("fl64.exe", "fl.exe"):
        return p if p.is_file() else None
    return next((p / n for n in FL_NAMES if (p / n).is_file()), None)


def _registry() -> Iterator[str]:
    """Every place FL's installer records itself."""
    if sys.platform != "win32":
        return
    import winreg

    hives = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
    for hive in hives:
        for wow in views:
            flags = winreg.KEY_READ | wow
            try:
                with winreg.OpenKey(hive, r"Software\Image-Line\Shared\Paths", 0, flags) as k:
                    yield str(winreg.QueryValueEx(k, "FL Studio")[0])
            except OSError:
                pass
            try:
                with winreg.OpenKey(hive, _UNINSTALL, 0, flags) as k:
                    names = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
                    for name in names:
                        if not name.lower().startswith("fl studio"):
                            continue
                        with winreg.OpenKey(k, name) as sub:
                            for value in ("InstallLocation", "DisplayIcon", "UninstallString"):
                                try:
                                    text = str(winreg.QueryValueEx(sub, value)[0])
                                except OSError:
                                    continue
                                path = Path(text.strip('"').split(",")[0])
                                yield str(path.parent if path.suffix.lower() == ".exe" else path)
            except OSError:
                pass


def drives() -> list[Path]:
    """Fixed drives only: asking a network drive or an empty card reader can take seconds."""
    if sys.platform != "win32":
        return []
    import ctypes

    k32 = ctypes.WinDLL("kernel32")
    mask = k32.GetLogicalDrives()
    roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
    return [Path(r) for r in roots if k32.GetDriveTypeW(r) == 3]


def _folders(roots: list[Path]) -> Iterator[Path]:
    for root in roots:
        for base in ("Program Files", "Program Files (x86)", "", "Programs", "Apps", "Music"):
            for inner in ("Image-Line", ""):
                parent = root / base / inner
                try:
                    yield from (d for d in parent.glob("FL Studio*") if d.is_dir())
                except OSError:
                    continue


def fl_candidates(roots: list[Path] | None = None) -> list[Path]:
    """Every FL Studio found, FL 21 first."""
    found: list[Path] = []
    places: list[str | Path] = [*_registry(), *_folders(drives() if roots is None else roots)]
    for place in places:
        exe = _exe_in(place)
        if exe is not None and exe not in found:
            found.append(exe)
    return sorted(found, key=lambda e: fl_version(e) != SUPPORTED)  # stable: registry first


def fl_exe() -> Path | None:
    chosen = load_config().get("fl_exe")
    if chosen:
        exe = _exe_in(str(chosen))
        if exe is not None:
            return exe
    global _seen
    if _seen is None or not _seen.is_file():
        _seen = next(iter(fl_candidates()), None)
    return _seen


def choose_fl(path: str | Path) -> Path:
    """The person pointed at FL (the program or its folder): remember it."""
    exe = _exe_in(path)
    if exe is None:
        raise ValueError("There's no FL64.exe there")
    save_config(fl_exe=str(exe))
    return exe


# ── Claude Code ────────────────────────────────────────────────────────────


def _newest(folder: Path, pattern: str) -> Path | None:
    def key(p: Path) -> list[int]:
        return [int(n) for n in re.findall(r"\d+", str(p.relative_to(folder)))]

    try:
        return max((p for p in folder.glob(pattern) if p.is_file()), key=key, default=None)
    except OSError:
        return None


def claude_cli() -> str | None:
    """The real program, not npm's .cmd shim (cmd.exe would reinterpret arguments)."""
    windows = sys.platform == "win32"
    inner = Path("node_modules/@anthropic-ai/claude-code/bin/claude.exe")
    found = shutil.which("claude")
    if found and (not windows or found.lower().endswith(".exe")):
        return found
    home = Path.home()
    places = [Path(found).parent / inner] if found else []
    places.append(home / ".local" / "bin" / ("claude.exe" if windows else "claude"))
    if not windows:  # an app opened from the Finder has a PATH without any of these
        places += [
            home / ".claude/local/claude", Path("/opt/homebrew/bin/claude"),
            Path("/usr/local/bin/claude"), home / ".npm-global/bin/claude",
            home / ".volta/bin/claude", home / ".bun/bin/claude",
        ]  # fmt: skip
        inside = home / "Library/Application Support/Claude/claude-code"
        places += [
            p for p in (
                _newest(home / ".nvm/versions/node", "*/bin/claude"),
                _newest(inside, "*/claude.app/Contents/MacOS/claude"),
                _newest(inside, "*/claude"),
                _newest(home / ".vscode/extensions", "anthropic.claude-code-*/resources/**/claude"),
                _newest(home / ".cursor/extensions", "anthropic.claude-code-*/resources/**/claude"),
            ) if p is not None
        ]  # fmt: skip
    if windows:
        roaming = Path(os.environ.get("APPDATA", home / "AppData/Roaming"))
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
        places += [roaming / "npm" / inner, local / "Microsoft/WinGet/Links/claude.exe"]
        bundled = (
            _newest(roaming / "Claude" / "claude-code", "*/claude.exe"),
            _newest(home / ".vscode/extensions", "anthropic.claude-code-*/resources/**/claude.exe"),
        )
        places += [p for p in bundled if p is not None]
    return next((str(p) for p in places if p.is_file()), None)
