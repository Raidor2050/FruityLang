"""Updates from GitHub releases: check, download, verify, swap the exe, restart.

The GitHub repo is the hub. ``tools/release.py`` publishes a release holding ``FruityLang.exe``;
every installed copy looks at the latest release and offers it. A download is only used if its
SHA-256 matches the one GitHub lists and the new program starts and reports its version. The old
exe stays next to it until the new one has run, and comes back if anything goes wrong.
"""

from __future__ import annotations

import contextlib
import errno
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
from http.client import HTTPException
from pathlib import Path
from typing import Any

from fruitylang import __version__, mac
from fruitylang.paths import home_dir

REPO = "Raidor2050/FruityLang"
ASSET = "FruityLang.exe"
ENV_URL = "FRUITY_UPDATE_URL"  # a test server, instead of GitHub
EVERY = 3600.0
INSTALLER = f"https://github.com/{REPO}/releases/latest/download/" + (
    f"FruityLang-Mac-{mac.chip()}.dmg" if mac.ON else "Install.FruityLang.exe"
)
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


def _open(url: str, timeout: float = 20.0, start: int = 0) -> Any:
    local = bool(os.environ.get(ENV_URL))
    if not url.startswith("https://") and not (local and url.startswith("http://127.0.0.1")):
        raise UpdateError("The update has an unsafe address, so it wasn't downloaded")
    headers = {"User-Agent": "FruityLang", "Accept": "application/vnd.github+json, */*"}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def _card() -> dict[str, Any] | None:
    """The newest release's own `latest.json`. Unlike GitHub's API, which answers 60 questions an
    hour for everyone behind one address, a release's files are always there. None: ask the API."""
    if os.environ.get(ENV_URL):
        return None
    try:
        with _open(f"https://github.com/{REPO}/releases/latest/download/latest.json") as r:
            got: dict[str, Any] = json.loads(r.read(1 << 20))
        if mac.ON:  # its own files, in the same card
            got = {**got, **got["mac"][mac.chip()]}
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
    asset = next((a for a in assets if a.get("name") == (mac.asset() if mac.ON else ASSET)), None)
    if mac.ON and asset is None:
        raise NothingYet("The newest version isn't ready for the Mac yet")
    digest = str(asset.get("digest") or "") if asset else ""
    return {
        "version": str(release.get("tag_name", "")).lstrip("v"),
        "notes": str(release.get("body") or "").strip()[:4000],
        "url": asset["browser_download_url"] if asset else None,
        "size": int(asset["size"]) if asset else 0,
        "sha256": digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
    }


def note(text: str) -> None:
    """A line in run/update.log, so a PC where updating fails can say why."""
    with contextlib.suppress(OSError):
        f = Path(home_dir()) / "run" / "update.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.is_file() and f.stat().st_size > 200_000:
            f.unlink()
        with open(f, "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {__version__}: {text}\n")


def _patiently(do: Callable[[], Any], seconds: float = 20.0) -> Any:
    """Antivirus programs hold a new file for a moment to look at it: try until they let go."""
    end = time.monotonic() + seconds
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.25)


def place_for(target: Path) -> Path:
    """Where the download goes: beside the program. One that got stuck may still be in use."""
    if mac.ON:
        return mac.place()
    for name in ("new", *(f"new{i}" for i in range(1, 9))):
        spot = target.with_name(f"{target.stem}.{name}.exe")
        try:
            spot.unlink(missing_ok=True)
            return spot
        except OSError:
            continue
    return target.with_name(f"{target.stem}.new9.exe")


def download(release: dict[str, Any], dest: Path, progress: Callable[[float], None]) -> Path:
    """Get the new program and check it. A connection that breaks goes on where it was."""
    if not release["url"] or not release["sha256"]:
        raise UpdateError("That release has no verified FruityLang.exe to install")
    sha, got, whole, tries = hashlib.sha256(), 0, int(release["size"]), 0
    try:
        with open(dest, "wb") as f:
            while True:
                before = got
                try:
                    with _open(release["url"], 60, got) as r:
                        if got and r.status != 206:  # this server only starts from the top
                            f.seek(0)
                            f.truncate()
                            sha, got = hashlib.sha256(), 0
                        while chunk := r.read(1 << 18):
                            f.write(chunk)
                            sha.update(chunk)
                            got += len(chunk)
                            progress(min(1.0, got / max(1, whole)))
                    if got >= whole:
                        break
                except (urllib.error.URLError, TimeoutError, ConnectionError, HTTPException) as e:
                    note(f"the download broke at {got} of {whole}: {e}")
                tries = 0 if got > before else tries + 1
                if tries >= 5:
                    raise ConnectionError
                time.sleep(min(8.0, 0.5 * 2**tries))
    except PermissionError:
        raise UpdateError("FruityLang may not write to its own folder") from None
    except OSError as e:
        with contextlib.suppress(OSError):
            dest.unlink(missing_ok=True)
        if e.errno == errno.ENOSPC:
            raise UpdateError("There isn't enough room on this drive for the update") from None
        raise UpdateError("The download stopped early. Try again") from None
    if sha.hexdigest() != release["sha256"].lower():
        with contextlib.suppress(OSError):
            dest.unlink(missing_ok=True)
        raise UpdateError("The download didn't match its fingerprint, so it was thrown away")
    return dest


def clean_env() -> dict[str, str]:
    """A one-file build must unpack its own copy, not borrow ours (it goes when we exit)."""
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


BLOCKED = {  # what Windows says when something on the PC keeps a program from starting
    225: "Your antivirus blocked the new version, so nothing was changed",
    1260: "A rule on this PC blocks the new version, so nothing was changed",
    4551: "Windows' Smart App Control blocked the new version, so nothing was changed",
}


def probe(exe: Path, patience: float = 300.0) -> str:
    """Start the new program once: it must run and say its version. The first start of a new file
    can take minutes on a slow PC, while it unpacks and the antivirus reads all of it."""
    no = "The new version doesn't start here, so nothing was changed"
    try:
        p: subprocess.Popen[str] = _patiently(
            lambda: subprocess.Popen(
                [str(exe), "version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, text=True, env=clean_env(),
                creationflags=_NO_WINDOW if os.name == "nt" else 0,
            )
        )  # fmt: skip
    except OSError as e:
        note(f"{exe.name} can't be started: {e}")
        raise UpdateError(BLOCKED.get(getattr(e, "winerror", 0) or 0, no)) from None
    try:
        said = p.communicate(timeout=patience)[0].strip()
    except subprocess.TimeoutExpired:
        note(f"{exe.name} said nothing for {patience:g} s")
        _end(p)
        raise UpdateError(
            "The new version took too long to start, so nothing was changed"
        ) from None
    if p.returncode or not re.fullmatch(r"\d+(\.\d+)+\S*", said):
        note(f"{exe.name} ended with {p.returncode} and said {said[:200]!r}")
        raise UpdateError(no)
    return said


def _end(p: subprocess.Popen[Any]) -> None:
    """End a program and what it started: ours is two, and the second would hold on to the file."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                       check=False, creationflags=_NO_WINDOW)  # fmt: skip
    with contextlib.suppress(OSError):
        p.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(5)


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
        _patiently(lambda: os.replace(target, old))
        try:
            _patiently(lambda: os.replace(new, target))
        except OSError:
            _patiently(lambda: os.replace(old, target))
            raise
    except OSError as e:
        note(f"swapping failed: {e}")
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
            app = mac.bundle(now)
            beside = app.parent.glob(f"*.app/{mac.EXE}") if app else now.parent.glob("*.exe")
            for exe in [
                *beside,
                *([app.with_name(".FruityLang-old.app") / mac.EXE] if app else []),
            ]:
                with contextlib.suppress(OSError):
                    if exe.stat().st_ino == mine:
                        archive._filename = str(exe)
                        break
            else:
                raise ImportError("FruityLang was updated while it was open. Close it and open "
                                  "it again")  # fmt: skip
        return extract(name, raw)

    archive.extract = careful


def tidy(target: Path) -> bool:
    """Remove what updates leave beside the program. False: something still holds a file."""
    if mac.ON:
        return mac.tidy()
    clean = True
    for kind in ("old", "new"):
        for f in target.parent.glob(f"{target.stem}.{kind}*.exe"):
            try:
                f.unlink()
            except OSError:
                clean = False
    return clean


def tidy_later(target: Path) -> None:
    """The old program takes a while to be gone: keep trying, beside everything else."""

    def work() -> None:
        for _ in range(40):
            if tidy(target):
                return
            time.sleep(3)

    threading.Thread(target=work, name="fruity-tidy", daemon=True).start()


def apply_file(source: Path, target: Path | None = None) -> str:
    """Install a build straight from a file: verify it runs, then swap it in."""
    import shutil

    if target is None:
        if not frozen():
            raise UpdateError("This is the source version: it updates with git, not from a file")
        target = Path(sys.executable)
    if not source.is_file():
        raise UpdateError(f"There's no file at {source}")
    if mac.ON:
        version = mac.swap(source)
        old = target.parents[2].with_name(".FruityLang-old.app") / mac.EXE
        if frozen() and target.resolve() == Path(sys.executable).resolve():
            _read_from(old)
        return version
    new = source if source.name.startswith(f"{target.stem}.new") else place_for(target)
    if source.resolve() != new.resolve():
        shutil.copyfile(source, new)
    try:
        version = probe(new)
        swap(target, new)
    finally:
        with contextlib.suppress(OSError):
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


def relaunch(exe: Path) -> subprocess.Popen[Any]:
    """Start the new program detached; it closes the old window and daemon itself."""
    if mac.ON:
        return mac.relaunch()
    flags = 0x00000008 | 0x00000200 | 0x01000000 if os.name == "nt" else 0
    args = [str(exe), "--after-update"]
    quiet: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL}
    quiet["stderr"] = subprocess.DEVNULL
    try:  # out of the old program's job, if Windows allows it
        return subprocess.Popen(args, env=clean_env(), close_fds=True, creationflags=flags, **quiet)
    except OSError:
        flags &= ~0x01000000
        return subprocess.Popen(args, env=clean_env(), close_fds=True, creationflags=flags, **quiet)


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


def windows(folder: Path) -> list[int]:
    """The process ids of every open Studio window of a FruityLang in this folder."""
    if os.name != "nt":
        return []
    import ctypes

    user, out = ctypes.WinDLL("user32"), list[int]()
    kind = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

    def look(hwnd: int, _: Any) -> int:
        text, pid = ctypes.create_unicode_buffer(64), ctypes.c_uint()
        user.GetWindowTextW(ctypes.c_void_p(hwnd), text, 64)
        if text.value == "FruityLang Studio":
            user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if pid.value != os.getpid() and is_ours(pid.value, folder):
                out.append(pid.value)
        return 1

    user.EnumWindows(kind(look), None)
    return out


def finish() -> None:
    """Runs in the new program: let go of the old windows and daemon."""
    from fruitylang.cli import remote

    note("started after an update")
    time.sleep(0.6)  # the old window is still saving the song
    here = Path(sys.executable).resolve()
    pids: list[int] = []
    with contextlib.suppress(OSError, ValueError, KeyError):
        pids = [int(json.loads(window_file().read_text(encoding="utf-8"))["pid"])]
    with contextlib.suppress(Exception):  # it can be open more than once
        pids += [p for p in windows(here.parent) if p not in pids]
    if mac.ON:
        for pid in pids:
            mac.close_window(pid)
    for force in ([], ["/F"]):
        left = [p for p in pids if os.name == "nt" and is_ours(p, here.parent)]
        for pid in left:
            subprocess.run(
                ["taskkill", "/PID", str(pid), *force],
                capture_output=True,
                check=False,
                creationflags=_NO_WINDOW,
            )
        if left:
            time.sleep(1.2)
    remote.stop_daemon(fake=False)
    note("the old version is closed")


# ── what the Studio shows ──────────────────────────────────────────────────


class Updater:
    def __init__(self, emit: Callable[[str, dict[str, Any]], None]) -> None:
        self._emit = emit
        self._lock = threading.Lock()
        self._release: dict[str, Any] | None = None
        self._checked = 0.0
        self._error: str | None = None
        self._failed: str | None = None  # why the last try didn't work, until the next one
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
            "error": self._failed or self._error,
            "failed": self._failed is not None,
            "busy": self._busy,
            "progress": round(self._progress, 3),
            "page": f"https://github.com/{REPO}/releases",
            "installer": INSTALLER,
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
        self._busy, self._progress, self._failed = "Downloading", 0.0, None
        threading.Thread(target=self._install, name="fruity-update", daemon=True).start()
        return self.state()

    def _see(self, new: subprocess.Popen[Any], patience: float = 300.0) -> None:
        """The new program closes this one. Still here after a while: it didn't come up."""
        end = time.monotonic() + patience
        while time.monotonic() < end and new.poll() is None:
            time.sleep(0.5)
        note(f"still the old version: the new one ended with {new.poll()}")
        raise UpdateError("The new version is in, but it didn't open by itself. Close FruityLang "
                          "and open it again")  # fmt: skip

    def _install(self) -> None:
        shown = 0.0

        def progress(p: float) -> None:
            nonlocal shown
            self._progress = p
            if (now := time.monotonic()) - shown >= 0.25 or p >= 1:  # so the bar can glide
                shown = now
                self._tell()

        try:
            assert self._release is not None
            with contextlib.suppress(UpdateError):  # a newer one may be out since we looked
                newest = fetch_latest()
                if newest["url"] and newest["sha256"]:
                    self._release = newest
            target = Path(sys.executable)
            note(f"getting {self._release['version']}")
            new = download(self._release, place_for(target), progress)
            self._busy = "Installing"
            self._tell()
            apply_file(new, target)
            note("it's in place, restarting")
            self._busy = "Restarting"
            self._tell()
            time.sleep(0.4)
            self._see(relaunch(target))
        except UpdateError as e:
            note(str(e))
            self._failed, self._busy = str(e), None
            self._tell()
        except Exception as e:
            note(f"failed: {e!r}")
            self._failed, self._busy = f"The update failed: {e}", None
            self._tell()
        finally:
            self._lock.release()
