"""Where the FL-side files (device script, wire codec) live on this machine."""

from __future__ import annotations

import re
from pathlib import Path

DEVICE_SCRIPT = "device_FruityLang.py"
WIRE_MODULE = "fruity_wire.py"
HARDWARE_FOLDER = "FruityLang"  # Settings/Hardware/<this>/


def hardware_dir() -> Path:
    """Folder holding ``device_FruityLang.py`` and ``fruity_wire.py``.

    In a source checkout that's ``fl/Hardware/FruityLang``. Packaged builds
    (M6) bundle the same files as ``fruitylang/_fl/``.
    """
    here = Path(__file__).resolve()
    bundled = here.parent / "_fl"
    if (bundled / DEVICE_SCRIPT).is_file():
        return bundled
    for parent in here.parents:
        candidate = parent / "fl" / "Hardware" / HARDWARE_FOLDER
        if (candidate / DEVICE_SCRIPT).is_file():
            return candidate
    raise FileNotFoundError("FL-side files not found (expected fl/Hardware/FruityLang/)")


def hardware_files() -> list[Path]:
    d = hardware_dir()
    return [d / DEVICE_SCRIPT, d / WIRE_MODULE]


def script_version() -> str:
    """SCRIPT_VERSION of the device script this app ships."""
    text = (hardware_dir() / DEVICE_SCRIPT).read_text(encoding="utf-8")
    m = re.search(r'^SCRIPT_VERSION = "([^"]+)"', text, re.MULTILINE)
    return m.group(1) if m else "?"
