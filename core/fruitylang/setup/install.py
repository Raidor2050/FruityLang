"""Find FL Studio's user data folder and install the FL-side scripts into it."""

from __future__ import annotations

import os
import shutil
import sys
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from fruitylang.fl_files import HARDWARE_FOLDER, hardware_files

ENV_FL_DIR = "FRUITY_FL_USER_DIR"
ENV_HOME = "FRUITY_HOME"


def fruity_home() -> Path:
    """Where FruityLang keeps its own files (backups, exports, journal)."""
    return Path(os.environ.get(ENV_HOME) or Path.home() / "FruityLang")


def _documents_dirs() -> list[Path]:
    home = Path.home()
    dirs: list[Path] = []
    if sys.platform == "win32":
        try:
            import winreg

            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                dirs.append(Path(winreg.QueryValueEx(k, "Personal")[0]))
        except OSError:
            pass
        dirs.append(home / "OneDrive" / "Documents")
    dirs.append(home / "Documents")
    return dirs


def candidate_fl_dirs() -> list[Path]:
    override = os.environ.get(ENV_FL_DIR)
    if override:
        return [Path(override)]
    seen: list[Path] = []
    for docs in _documents_dirs():
        p = docs / "Image-Line" / "FL Studio"
        if p not in seen:
            seen.append(p)
    return seen


def find_fl_user_dir(explicit: Path | None = None) -> Path | None:
    """FL's user data folder (the one containing ``Settings/``), if found."""
    for p in [explicit] if explicit else candidate_fl_dirs():
        if (p / "Settings").is_dir():
            return p
    return None


def hardware_target(fl_user_dir: Path) -> Path:
    return fl_user_dir / "Settings" / "Hardware" / HARDWARE_FOLDER


class FileState(StrEnum):
    MISSING = "missing"
    CURRENT = "current"
    OUTDATED = "outdated"


def installed_state(fl_user_dir: Path) -> dict[str, FileState]:
    target = hardware_target(fl_user_dir)
    out: dict[str, FileState] = {}
    for src in hardware_files():
        dst = target / src.name
        if not dst.is_file():
            out[src.name] = FileState.MISSING
        elif dst.read_bytes() == src.read_bytes():
            out[src.name] = FileState.CURRENT
        else:
            out[src.name] = FileState.OUTDATED
    return out


@dataclass(frozen=True)
class Installed:
    name: str
    path: Path
    action: str  # "installed" | "updated" | "unchanged"
    backup: Path | None = None


def install(fl_user_dir: Path, *, backup_root: Path | None = None) -> list[Installed]:
    """Copy the device script + wire codec into FL. Changed files are backed up first."""
    target = hardware_target(fl_user_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backups = (backup_root or fruity_home() / "backups") / stamp
    results: list[Installed] = []
    for src in hardware_files():
        dst = target / src.name
        if dst.is_file():
            if dst.read_bytes() == src.read_bytes():
                results.append(Installed(src.name, dst, "unchanged"))
                continue
            backups.mkdir(parents=True, exist_ok=True)
            saved = backups / src.name
            shutil.copy2(dst, saved)
            shutil.copyfile(src, dst)
            results.append(Installed(src.name, dst, "updated", saved))
        else:
            shutil.copyfile(src, dst)
            results.append(Installed(src.name, dst, "installed"))
    return results
