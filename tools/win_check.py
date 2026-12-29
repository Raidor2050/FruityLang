"""Installs what tools/build_exe.py made, runs it, installs over it while it runs, and removes it.
For GitHub's Windows machines: it writes to PATH and to the list of installed programs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
HIDDEN = 0x00000008 | 0x00000200  # on its own


def ask(*cmd: str | Path, most: float = 400) -> str:
    t = time.monotonic()
    r = subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True, check=False, timeout=most,
        stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace",
    )  # fmt: skip
    print(f"{time.monotonic() - t:6.1f} s  {' '.join(Path(cmd[0]).name.split())} {cmd[1:]}")
    print("   ", (r.stdout + r.stderr).strip().replace("\n", "\n    ")[:1500], flush=True)
    assert r.returncode == 0, r.returncode
    return r.stdout.strip()


def until(what: Any, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.3)
    return False


def main() -> int:
    if not os.environ.get("GITHUB_ACTIONS"):
        print("This changes PATH and the installed programs: it is for GitHub's machines")
        return 1
    dist = Path(os.environ.get("FRUITY_DIST") or ROOT / "dist")
    work = Path(tempfile.mkdtemp())
    os.environ["FRUITY_HOME"] = str(work / "home")
    os.environ["FRUITY_STAY"] = "1"
    setup, at = work / "Install FruityLang.exe", work / "Programs" / "FruityLang"
    shutil.copy2(dist / "FruityLang.exe", setup)
    install = ("--install", "--quiet", "--dir", at, "--no-claude")
    ask(setup, *install)
    exe = at / "FruityLang.exe"
    version = ask(exe, "version")
    assert (at / f"FruityLang-{version}").is_dir()
    assert ask("cmd", "/c", at / "bin" / "fruity.cmd", "version") == version
    t = time.monotonic()
    subprocess.Popen(
        [str(exe), "--daemon"], creationflags=HIDDEN, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    card = work / "home" / "run" / "daemon.json"

    def answers() -> bool:
        try:
            c = json.loads(card.read_text("utf-8"))
            url = f"http://127.0.0.1:{c['port']}/studio"
            return urllib.request.urlopen(url, timeout=5).status == 200
        except (OSError, ValueError, KeyError):
            return False

    assert until(answers, 60), "the engine doesn't answer"
    print(f"{time.monotonic() - t:6.1f} s  until the page is there", flush=True)
    ask(setup, *install)  # over a running one, of the same version
    assert ask(exe, "version") == version
    print(sorted(p.name for p in at.iterdir()))
    ask(exe, "--uninstall", "--quiet")
    gone = until(lambda: not at.exists() or not any(at.iterdir()), 60)
    print("left:", [p.name for p in at.iterdir()] if at.exists() else "nothing")
    assert gone
    print("all good")
    return 0


if __name__ == "__main__":
    sys.exit(main())
