"""Build the standalone FruityLang executable with PyInstaller.

    cd core
    uv run python ../tools/build_exe.py            # -> dist/FruityLang.exe

One file holds the console (double-click), the `fruity` CLI (any arguments)
and the daemon (`--daemon`, started by the CLI). The FL-side scripts ship
inside it, so `FruityLang.exe setup` installs them without the source tree.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
DIST = ROOT / "dist"
WORK = ROOT / "build" / "pyinstaller"
SEP = ";" if sys.platform == "win32" else ":"


def main() -> int:
    entry = WORK / "fruitylang_entry.py"
    WORK.mkdir(parents=True, exist_ok=True)
    entry.write_text("from fruitylang.launcher import main\n\nmain()\n", encoding="utf-8")
    fl_dir = ROOT / "fl" / "Hardware" / "FruityLang"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--console",
        "--name",
        "FruityLang",
        "--distpath",
        str(DIST),
        "--workpath",
        str(WORK),
        "--specpath",
        str(WORK),
        "--paths",
        str(CORE),
        # FL-side files, where fl_files.hardware_dir() looks first in a packaged build
        "--add-data",
        f"{fl_dir / 'device_FruityLang.py'}{SEP}fruitylang/_fl",
        "--add-data",
        f"{fl_dir / 'fruity_wire.py'}{SEP}fruitylang/_fl",
        "--add-data",
        f"{CORE / 'fruitylang' / 'dsl' / 'grammar.lark'}{SEP}fruitylang/dsl",
        # lazily imported modules PyInstaller can't see
        "--collect-submodules",
        "fruitylang",
        "--collect-submodules",
        "uvicorn",
        "--collect-data",
        "lark",
        "--hidden-import",
        "rtmidi",
        # dev-only packages that would only add weight
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "pyright",
        "--exclude-module",
        "build_lib",
        str(entry),
    ]
    print("building FruityLang.exe ...", flush=True)
    result = subprocess.run(args, cwd=CORE, check=False)
    if result.returncode:
        return result.returncode
    exe = DIST / ("FruityLang.exe" if sys.platform == "win32" else "FruityLang")
    shutil.rmtree(WORK / "FruityLang", ignore_errors=True)
    print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
