"""Updates from GitHub releases: check, download, verify, swap the exe, restart.

The GitHub repo is the hub. ``tools/release.py`` publishes a release holding ``FruityLang.exe``;
every installed copy looks at the latest release and offers it. A download is only used if its
SHA-256 matches the one GitHub lists and the new program starts and reports its version. The old
exe stays next to it until the new one has run, and comes back if anything goes wrong.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fruitylang import __version__
from fruitylang.paths import home_dir

REPO = "Raidor2050/FruityLang"
ASSET = "FruityLang.exe"
ENV_URL = "FRUITY_UPDATE_URL"  # a test server, instead of GitHub
EVERY = 6 * 3600.0
_NO_WINDOW = 0x08000000


def latest_url() -> str:
    return os.environ.get(ENV_URL) or f"https://api.github.com/repos/{REPO}/releases/latest"


def parse(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version.split("+")[0])[:3])


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


class UpdateError(ValueError):
    """Something the person can read."""


class NothingYet(UpdateError):
    """The repo has no release."""


def _open(url: str, timeout: float = 20.0) -> Any:
    local = bool(os.environ.get(ENV_URL))
    if not url.startswith("https://") and not (local and url.startswith("http://127.0.0.1")):
        raise UpdateError("The update has an unsafe address, so it wasn't downloaded")
    headers = {"User-Agent": "FruityLang", "Accept": "application/vnd.github+json, */*"}
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def _card() -> dict[str, Any] | None:
    """The newest release's own `latest.json`. Unlike GitHub's API, which answers 60 questions an
    hour for everyone behind one address, a release's files are always there. None: ask the API."""
    if os.environ.get(ENV_URL):
        return None
    try:
        with _open(f"https://github.com/{REPO}/releases/latest/download/latest.json") as r:
            got: dict[str, Any] = json.loads(r.read(1 << 20))
        url, sha = str(got["url"]), str(got["sha256"]).lower()
        if not url.startswith(f"https://github.com/{REPO}/releases/download/"):
            return None
        if not parse(str(got["version"])) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            return None
        return {
            "version": str(got["version"]),
            "notes": str(got.get("notes") or "").strip()[:4000],
            "url": url,
            "size": int(got["size"]),
            "sha256": sha,
        }
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fetch_latest() -> dict[str, Any]:
    """{version, notes, url, size, sha256} of the newest release."""
    card = _card()
    if card is not None:
        return card
    try:
        with _open(latest_url()) as r:
            release: dict[str, Any] = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NothingYet("No update has been published yet") from None
        if e.code in (403, 429):
            raise UpdateError("GitHub is busy. Try again in an hour") from None
        raise UpdateError(f"GitHub answered with an error ({e.code})") from None
    except (OSError, ValueError) as e:
        if isinstance(e, UpdateError):
            raise
        raise UpdateError("Couldn't reach GitHub. Check your internet connection") from None
    assets: list[dict[str, Any]] = release.get("assets") or []
    asset = next((a for a in assets if a.get("name") == ASSET), None)
    digest = str(asset.get("digest") or "") if asset else ""
    return {
        "version": str(release.get("tag_name", "")).lstrip("v"),
        "notes": str(release.get("body") or "").strip()[:4000],
        "url": asset["browser_download_url"] if asset else None,
        "size": int(asset["size"]) if asset else 0,
        "sha256": digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
    }


def download(release: dict[str, Any], dest: Path, progress: Callable[[float], None]) -> Path:
    if not release["url"] or not release["sha256"]:
        raise UpdateError("That release has no verified FruityLang.exe to install")
    sha, got = hashlib.sha256(), 0
    try:
        with _open(release["url"], 60) as r, open(dest, "wb") as f:
            while chunk := r.read(1 << 18):
                f.write(chunk)
                sha.update(chunk)
                got += len(chunk)
                progress(min(1.0, got / max(1, release["size"])))
    except PermissionError:
        raise UpdateError("Windows won't let FruityLang write to its own folder") from None
    except OSError:
        dest.unlink(missing_ok=True)
        raise UpdateError("The download stopped early. Try again") from None
    if sha.hexdigest() != release["sha256"].lower():
        dest.unlink(missing_ok=True)
        raise UpdateError("The download didn't match its fingerprint, so it was thrown away")
    return dest


def clean_env() -> dict[str, str]:
    """A one-file build must unpack its own copy, not borrow ours (it goes when we exit)."""
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def probe(exe: Path) -> str:
    """Start the new program once: it must run and say its version."""
    try:
        out = subprocess.run(
            [str(exe), "version"], capture_output=True, text=True, timeout=90, check=False,
            env=clean_env(), stdin=subprocess.DEVNULL,
            creationflags=_NO_WINDOW if os.name == "nt" else 0,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        raise UpdateError("The new version doesn't start here, so nothing was changed") from None
    version = out.stdout.strip()
    if out.returncode or not re.fullmatch(r"\d+(\.\d+)+\S*", version):
        raise UpdateError("The new version doesn't start here, so nothing was changed")
    return version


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
        os.replace(target, old)
        try:
            os.replace(new, target)
        except OSError:
            os.replace(old, target)
            raise
    except OSError as e:
        raise UpdateError(f"Windows wouldn't replace FruityLang.exe ({e.strerror})") from None
    if frozen() and target.resolve() == Path(sys.executable).resolve():
        _read_from(old)
    return old


def _read_from(exe: Path) -> None:
    """This program still loads parts of itself from its own file, which just moved."""
    with contextlib.suppress(Exception):
        import pyimod02_importers as loader  # pyright: ignore

        loader.pyz_archive._filename = str(exe)  # pyright: ignore


def hold() -> None:
    """This program loads parts of itself from its own file, when they're first needed. That file
    can be put aside for a newer one while it runs (an update, a new build): then the parts come
    from where it went, found by its number on the drive, which a rename doesn't change."""
    if not frozen():
        return
    with contextlib.suppress(Exception):
        import pyimod02_importers as loader  # pyright: ignore

        guard(loader.pyz_archive)  # pyright: ignore


def guard(archive: Any) -> None:
    mine = os.stat(archive._filename).st_ino
    extract = archive.extract

    def careful(name: str, raw: bool = False) -> Any:
        try:
            here = os.stat(archive._filename).st_ino == mine
        except OSError:
            here = False
        if not here:
            now = Path(archive._filename)
            for exe in now.parent.glob("*.exe"):
                with contextlib.suppress(OSError):
                    if exe.stat().st_ino == mine:
                        archive._filename = str(exe)
                        break
            else:
                raise ImportError("FruityLang was updated while it was open. Close it and open "
                                  "it again")  # fmt: skip
        return extract(name, raw)

    archive.extract = careful


def tidy(target: Path) -> None:
    for f in target.parent.glob(target.stem + ".old*.exe"):
        with contextlib.suppress(OSError):
            f.unlink()


def apply_file(source: Path, target: Path | None = None) -> str:
    """Install a build straight from a file: verify it runs, then swap it in."""
    import shutil

    if target is None:
        if not frozen():
            raise UpdateError("This is the source version: it updates with git, not from a file")
        target = Path(sys.executable)
    if not source.is_file():
        raise UpdateError(f"There's no file at {source}")
    new = target.with_name(target.stem + ".new.exe")
    if source.resolve() != new.resolve():
        shutil.copyfile(source, new)
    try:
        version = probe(new)
        swap(target, new)
    finally:
        new.unlink(missing_ok=True)
    return version


# ── restarting ─────────────────────────────────────────────────────────────


def window_file() -> Path:
    return Path(home_dir()) / "run" / "window.json"


def note_window() -> None:
    """The Studio window leaves its process id, so an update can close and reopen it."""
    f = window_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"pid": os.getpid(), "exe": sys.executable}), encoding="utf-8")


def relaunch(exe: Path) -> None:
    """Start the new program detached; it closes the old window and daemon itself."""
    flags = 0x00000008 | 0x00000200 | 0x01000000 if os.name == "nt" else 0
    args = [str(exe), "--after-update"]
    quiet: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL}
    quiet["stderr"] = subprocess.DEVNULL
    try:  # out of the old program's job, if Windows allows it
        subprocess.Popen(args, env=clean_env(), close_fds=True, creationflags=flags, **quiet)
    except OSError:
        flags &= ~0x01000000
        subprocess.Popen(args, env=clean_env(), close_fds=True, creationflags=flags, **quiet)


def is_ours(pid: int, folder: Path) -> bool:
    """Is that process id still a FruityLang from this folder? Ids get reused."""
    import ctypes

    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k32.OpenProcess(0x1000, False, pid))
    if not h.value:
        return False
    buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_uint(1024)
    ok = k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k32.CloseHandle(h)
    p = Path(buf.value)
    return bool(ok) and p.name.lower().startswith("fruitylang") and p.parent == folder


def finish() -> None:
    """Runs in the new program: let go of the old window and daemon."""
    from fruitylang.cli import remote

    time.sleep(0.6)  # the old window is still saving the song
    here = Path(sys.executable).resolve()
    with contextlib.suppress(OSError, ValueError, KeyError):
        pid = int(json.loads(window_file().read_text(encoding="utf-8"))["pid"])
        for force in ([], ["/F"]):
            if os.name == "nt" and is_ours(pid, here.parent):
                subprocess.run(
                    ["taskkill", "/PID", str(pid), *force],
                    capture_output=True,
                    check=False,
                    creationflags=_NO_WINDOW,
                )
                time.sleep(1.2)
    remote.stop_daemon(fake=False)


# ── what the Studio shows ──────────────────────────────────────────────────


class Updater:
    def __init__(self, emit: Callable[[str, dict[str, Any]], None]) -> None:
        self._emit = emit
        self._lock = threading.Lock()
        self._release: dict[str, Any] | None = None
        self._checked = 0.0
        self._error: str | None = None
        self._busy: str | None = None
        self._progress = 0.0

    def state(self) -> dict[str, Any]:
        r = self._release
        newer = bool(r and parse(r["version"]) > parse(__version__))
        return {
            "version": __version__,
            "latest": r["version"] if r else None,
            "newer": newer,
            "ready": newer and bool(r and r["url"] and r["sha256"]),
            "notes": r["notes"] if r and newer else "",
            "size": r["size"] if r else 0,
            "source": not frozen(),
            "checked": self._checked or None,
            "error": self._error,
            "busy": self._busy,
            "progress": round(self._progress, 3),
            "page": f"https://github.com/{REPO}/releases",
        }

    def _tell(self) -> dict[str, Any]:
        state = self.state()
        self._emit("studio", {"event": "update", **state})
        return state

    def check(self) -> dict[str, Any]:
        try:
            self._release, self._error = fetch_latest(), None
        except NothingYet:
            self._release = self._error = None
        except UpdateError as e:
            self._error = str(e)
        self._checked = time.time()
        return self._tell()

    def due(self) -> bool:
        return time.time() - self._checked > EVERY

    def install(self) -> dict[str, Any]:
        """Download and swap in the background; the Studio restarts itself after."""
        if not frozen():
            raise UpdateError("This is the source version: update it with git pull")
        if not self.state()["ready"]:
            raise UpdateError("There's nothing newer to install")
        if not self._lock.acquire(blocking=False):
            return self.state()
        self._busy, self._progress, self._error = "Downloading", 0.0, None
        threading.Thread(target=self._install, name="fruity-update", daemon=True).start()
        return self.state()

    def _install(self) -> None:
        shown = 0.0

        def progress(p: float) -> None:
            nonlocal shown
            self._progress = p
            if p - shown >= 0.02 or p >= 1:
                shown = p
                self._tell()

        try:
            assert self._release is not None
            target = Path(sys.executable)
            new = download(self._release, target.with_name(target.stem + ".new.exe"), progress)
            self._busy = "Installing"
            self._tell()
            apply_file(new, target)
            self._busy = "Restarting"
            self._tell()
            time.sleep(0.4)
            relaunch(target)
        except UpdateError as e:
            self._error, self._busy = str(e), None
            self._tell()
        except Exception as e:
            self._error, self._busy = f"The update failed: {e}", None
            self._tell()
        finally:
            self._lock.release()
