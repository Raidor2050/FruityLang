"""Everything FruityLang writes stays in its own folder, and that folder can be on any drive.

The folder is `~/FruityLang` (paths.py). Moved elsewhere, a link stays in its place, so every path
in songs, recordings and FL projects goes on working. The program unpacks itself into it too
(tools/build_exe.py), and temporary files go there, not into Windows' own folder.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from fruitylang.paths import ENV_HOME, home_dir

DAY = 86400.0
NAME = "FruityLang"


def begin() -> None:
    """At the start of the program: temporary files here, and nothing left of earlier runs."""
    tmp = Path(home_dir()) / "cache" / "tmp"
    try:
        tmp.mkdir(parents=True, exist_ok=True)
    except OSError:
        return  # a full or missing drive: Windows' own folder it is
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["TMPDIR"] = str(tmp)
    tempfile.tempdir = str(tmp)
    work = [tmp.with_name(n) for n in ("export", "mix", "render", "stems")]  # of helpers killed
    for old in [f for d in (tmp, *work) if d.is_dir() for f in d.iterdir()]:
        with contextlib.suppress(OSError):
            if time.time() - old.stat().st_mtime > DAY:
                shutil.rmtree(old) if old.is_dir() else old.unlink()
    if getattr(sys, "frozen", False):
        unpacked = Path(home_dir()) / "cache" / "app"
        before = Path(os.environ.get("LOCALAPPDATA", "")) / "Temp"  # where it went until 0.13.0
        own = Path(getattr(sys, "_MEIPASS", ""))

        def clean() -> None:
            for folder in (unpacked, before):
                sweep(folder, own)

        threading.Thread(target=clean, name="fruity-sweep", daemon=True).start()  # can be slow


def sweep(folder: Path, own: Path) -> int:
    """Remove what earlier runs of ours unpacked there and couldn't clean up. One that is running
    can't be renamed, so it's safe."""
    gone = 0
    with contextlib.suppress(OSError):
        for old in list(folder.glob("_MEI*")):
            if old.name.lower() == own.name.lower() or not (old / "fruitylang").is_dir():
                if old.name.endswith(".gone"):  # begun by a run that ended before it was done
                    shutil.rmtree(old, ignore_errors=True)
                continue
            with contextlib.suppress(OSError):
                if time.time() - old.stat().st_mtime < 60:
                    continue  # it may be starting this moment
                aside = old.rename(old.with_name(old.name + ".gone"))
                shutil.rmtree(aside, ignore_errors=True)
                gone += 1
    return gone


ONLY_FASTER = ("Cache", "Code Cache", "GPUCache")  # the window can do without them


def trim(web: Path, most: float = 150e6) -> None:
    """What the window keeps to be faster, not its settings or sign-ins: away when it grew large."""
    kept = [web / "EBWebView" / "Default" / n for n in ONLY_FASTER]
    if sum(size(d) for d in kept if d.is_dir()) > most:
        for d in kept:
            shutil.rmtree(d, ignore_errors=True)


def web_folder() -> str:
    """Where the app window keeps its settings and sign-ins; what it had before comes along."""
    to = Path(home_dir()) / "cache" / "web"
    old = Path(os.environ.get("APPDATA", "")) / "pywebview"
    if not to.exists() and (old / "EBWebView").is_dir() and not os.environ.get(ENV_HOME):
        half = to.with_name("web.new")
        shutil.rmtree(half, ignore_errors=True)
        with contextlib.suppress(OSError, shutil.Error):
            skip = shutil.ignore_patterns("*Cache*", "*cache*", "BrowserMetrics*", "Crashpad")
            shutil.copytree(old, half, ignore=skip)
            half.rename(to)
    trim(to)
    return str(to)


# ── on another drive ──────────────────────────────────────────────────────


def size(folder: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            with contextlib.suppress(OSError):
                total += os.path.getsize(os.path.join(root, f))
    return total


def places() -> dict[str, Any]:
    """Where the files are now, how large, and the drives they could go to."""
    home = Path(home_dir())
    real = Path(os.path.realpath(home))
    drives: list[dict[str, Any]] = []
    if sys.platform == "win32":
        import ctypes

        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            root = f"{letter}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) != 3 or real.drive[:1].upper() == letter:
                continue  # 3: a fixed drive, not a stick that can be pulled out
            with contextlib.suppress(OSError):
                drives.append({"path": f"{root}{NAME}", "free": shutil.disk_usage(root).free})
    return {"home": str(real), "size": _size_soon(real), "drives": drives}


_sizes: dict[Path, tuple[float, int]] = {}


def _size_soon(folder: Path) -> int:
    """`size` walks through every file: what it was is said at once, and looked at again behind."""
    at, was = _sizes.get(folder, (0.0, -1))
    if was < 0:
        _sizes[folder] = (time.monotonic(), size(folder))
    elif time.monotonic() - at > 30:
        _sizes[folder] = (time.monotonic(), was)

        def again() -> None:
            _sizes[folder] = (time.monotonic(), size(folder))

        threading.Thread(target=again, name="fruity-size", daemon=True).start()
    return _sizes[folder][1]


SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$p = Get-Content -Raw -Encoding UTF8 $args[0] | ConvertFrom-Json
function Note($t) { Add-Content -Encoding UTF8 -LiteralPath $p.log -Value $t }
function Start-App { if ($p.exe) { Start-Process -FilePath $p.exe } }
try {
  Start-Sleep -Milliseconds 900
  foreach ($id in $p.pids) { Stop-Process -Id $id -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 2
  robocopy $p.from $p.to /E /COPY:DAT /DCOPY:DAT /R:3 /W:1 /XD "$($p.from)\cache\app" /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "copying failed ($LASTEXITCODE)" }
  $old = "$($p.from).old"
  $done = $false
  foreach ($i in 1..20) { try { Rename-Item -LiteralPath $p.from -NewName (Split-Path $old -Leaf); $done = $true; break } catch { Start-Sleep -Milliseconds 700 } }
  if (-not $done) { throw 'the old folder is in use' }
  try { New-Item -ItemType Junction -Path $p.link -Target $p.to | Out-Null }
  catch { Rename-Item -LiteralPath $old -NewName (Split-Path $p.from -Leaf); throw }
  Note 'moved'
  Start-App
  Start-Sleep -Seconds 4
  Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
} catch { Note "not moved: $_"; Start-App }
"""  # noqa: E501


def check(to: str) -> tuple[Path, Path]:
    """(from, to) when the files can go there; says why not otherwise."""
    if os.environ.get(ENV_HOME):
        raise ValueError(f"{ENV_HOME} says where the files are: change that instead")
    link = Path(home_dir())
    target = Path(to.strip().strip('"'))
    if not target.is_absolute() or not Path(target.anchor).is_dir():
        raise ValueError("Say a whole path, such as D:\\FruityLang")
    if target.name.lower() != NAME.lower():
        target = target / NAME
    now = Path(os.path.realpath(link))
    if target == now or now in target.parents or target in now.parents:
        raise ValueError("They are there already")
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"{target} isn't empty")
    if os.path.normcase(str(now)) != os.path.normcase(str(link)):
        raise ValueError(f"They have been moved to {now} before. Move them back by hand first")
    free = shutil.disk_usage(target.anchor).free
    if free < size(now) * 1.15 + 200e6:
        raise ValueError(f"There isn't enough room on {target.anchor}")
    return now, target


def move(to: str, pids: list[int]) -> dict[str, Any]:
    """Close the app, move everything, leave a link, and open it again. A program of its own does
    it, since ours can't move the folder it runs from."""
    now, target = check(to)
    target.mkdir(parents=True, exist_ok=True)
    work = target.parent / f"{NAME}-move"
    work.mkdir(exist_ok=True)
    exe = sys.executable if getattr(sys, "frozen", False) else ""
    plan = {
        "from": str(now), "to": str(target), "link": str(now), "exe": exe, "pids": pids,
        "log": str(work / "log.txt"),
    }  # fmt: skip
    (work / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (work / "move.ps1").write_text(SCRIPT, encoding="utf-8-sig")
    flags = 0x08000000 | 0x00000200 if os.name == "nt" else 0  # no window of its own
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(work / "move.ps1"),
         str(work / "plan.json")],
        close_fds=True, creationflags=flags, cwd=target.anchor, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    return {"moving": str(target)}
