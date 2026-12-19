"""What each plugin looks like.

The pictures belong to the plugins' makers, so none ship with FruityLang. A plugin shows, in
order: the picture its user chose, its maker's own (saved once to ~/FruityLang/Plugin images from
the addresses in art.json), or the small one FL keeps beside it in its plugin database.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import struct
import threading
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import assets

MANUAL = "https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/"
HOSTS = ("https://www.image-line.com/", "https://cdn.shopify.com/")
LIMIT = 12_000_000
KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def folder() -> Path:
    return fruity_home() / "Plugin images"


def key(name: str) -> str:
    """A plugin's file name: safe, and the same for "Minisynth" and "MiniSynth"."""
    return re.sub(r"[^\w ()&+-]", "_", name).strip().lower()[:100] or "_"


def measure(b: bytes) -> tuple[str, int, int] | None:
    """(extension, width, height) if these bytes are a picture we can show."""
    with contextlib.suppress(struct.error, IndexError):
        if b[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", b[16:24])
            return ".png", w, h
        if b[:6] in (b"GIF87a", b"GIF89a"):
            w, h = struct.unpack("<HH", b[6:10])
            return ".gif", w, h
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            if b[12:16] == b"VP8X":
                return (
                    ".webp",
                    1 + int.from_bytes(b[24:27], "little"),
                    1 + int.from_bytes(b[27:30], "little"),
                )
            if b[12:16] == b"VP8L":
                bits = int.from_bytes(b[21:25], "little")
                return ".webp", 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
            w, h = struct.unpack("<HH", b[26:30])
            return ".webp", w & 0x3FFF, h & 0x3FFF
        if b[:2] == b"\xff\xd8":
            i = 2
            while i < len(b) - 9:
                if b[i + 1] in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", b[i + 5 : i + 9])
                    return ".jpg", w, h
                i += 2 + struct.unpack(">H", b[i + 2 : i + 4])[0]
    return None


_seen: dict[tuple[str, float], tuple[int, int] | None] = {}


def _size(p: Path) -> tuple[int, int] | None:
    try:
        stamp = (str(p), p.stat().st_mtime)
        if stamp not in _seen:
            with open(p, "rb") as f:
                got = measure(f.read(200_000))
            _seen[stamp] = (got[1], got[2]) if got and got[1] > 8 and got[2] > 8 else None
        return _seen[stamp]
    except OSError:
        return None


def _saved() -> dict[str, Path]:
    d = folder()
    return {p.stem: p for p in d.iterdir() if p.suffix in KINDS} if d.is_dir() else {}


def _pick(name: str, fst: str, saved: dict[str, Path]) -> Path | None:
    k = key(name)
    spots = [saved.get("my " + k), saved.get(k)]
    if fst:
        spots.append(Path(fst).with_suffix(".png"))
    return next((p for p in spots if p is not None and _size(p)), None)


def describe(plugins: list[dict[str, Any]]) -> None:
    """Add "art": [width, height, version] and "mine" to each plugin that has a picture."""
    saved = _saved()
    for p in plugins:
        pic = _pick(p["name"], p["path"], saved)
        size = _size(pic) if pic else None
        p["art"] = [*size, int(pic.stat().st_mtime)] if pic and size else None
        p["mine"] = "my " + key(p["name"]) in saved


def picture(name: str, fst: str) -> tuple[Path, str]:
    pic = _pick(name, fst, _saved())
    if pic is None:
        raise FileNotFoundError("no picture for that plugin")
    return pic, KINDS[pic.suffix.lower()]


def _write(stem: str, data: bytes) -> None:
    got = measure(data)
    if got is None:
        raise ValueError("That isn't a picture. Use a PNG, JPG, WebP or GIF")
    if len(data) > LIMIT:
        raise ValueError("That picture is too big. Keep it under 12 MB")
    folder().mkdir(parents=True, exist_ok=True)
    tmp = folder() / (stem + ".part")
    tmp.write_bytes(data)
    for ext in KINDS:
        if ext != got[0]:
            (folder() / (stem + ext)).unlink(missing_ok=True)
    tmp.replace(folder() / (stem + got[0]))


def choose(name: str, data: bytes) -> None:
    _write("my " + key(name), data)


def forget(name: str) -> None:
    for ext in KINDS:
        (folder() / f"my {key(name)}{ext}").unlink(missing_ok=True)


# ── saving the makers' own ─────────────────────────────────────────────────

_busy = threading.Lock()
_failed: set[str] = set()


def addresses() -> dict[str, str]:
    raw: dict[str, str] = json.loads(
        (Path(__file__).parent / "art.json").read_text(encoding="utf-8")
    )
    return {
        key(n): u if u.startswith("https://") else MANUAL + urllib.parse.quote(u)
        for n, u in raw.items()
    }


def fetch(names: list[str], done: Callable[[str], None]) -> None:
    """Save the missing ones in the background, one at a time. Offline: the next run tries again."""
    saved, known = _saved(), addresses()
    want = [n for n in names if key(n) in known and key(n) not in saved and key(n) not in _failed]
    if not want or not _busy.acquire(blocking=False):
        return

    def go() -> None:
        try:
            misses = 0
            for n in want:
                try:
                    request = urllib.request.Request(
                        known[key(n)], headers={"User-Agent": "FruityLang"}
                    )
                    with urllib.request.urlopen(request, timeout=20) as r:
                        if not r.geturl().startswith(HOSTS):
                            raise ValueError("sent somewhere else")
                        _write(key(n), r.read(LIMIT + 1))
                    misses = 0
                    done(n)
                except (OSError, ValueError):
                    _failed.add(key(n))
                    misses += 1
                    if misses >= 4:  # offline, or the site moved
                        _failed.difference_update(key(x) for x in want[-misses:])
                        return
        finally:
            _busy.release()

    threading.Thread(target=go, name="fruity-art", daemon=True).start()


# ── adding a plugin ────────────────────────────────────────────────────────


def plugin_folder() -> Path:
    """Where this user's own VSTs go: the folder they chose in FL, or FruityLang's own."""
    chosen = next((d for d in assets.extra_vst_folders() if d.is_dir()), None)
    return chosen or fruity_home() / "VST plugins"


def _place(target: Path, write: Callable[[Path], None]) -> Path:
    if target.exists():
        raise ValueError(f"{target.name} is already in {target.parent}. Nothing was changed")
    target.parent.mkdir(parents=True, exist_ok=True)
    write(target)
    return target


def add(filename: str, data: bytes, kind: str, fl_user: Path | None) -> dict[str, Any]:
    """Put a .vst3, .dll, .fst or a .zip of them where FL looks. Never replaces a file."""
    p = Path(re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename))
    ext = p.suffix.lower()
    if ext == ".fst":
        if fl_user is None:
            raise ValueError("Open FL Studio once first, so it makes its own folders")
        side = "Effects" if kind == "effect" else "Generators"
        spot = fl_user / "Presets" / "Plugin database" / side / "Added" / p.name
        _place(spot, lambda t: _bytes(t, data))
        return {"name": p.stem, "scan": False, "where": str(spot.parent)}
    home = plugin_folder()
    if ext in (".vst3", ".dll"):
        if data[:2] != b"MZ":
            raise ValueError("That isn't a Windows plugin")
        _place(home / p.name, lambda t: _bytes(t, data))
        return {"name": p.stem, "scan": True, "where": str(home)}
    if ext == ".zip":
        return _unzip(p.stem, data, home)
    if ext in (".exe", ".msi"):
        raise ValueError("That's an installer. Run it, then scan in FL's Plugin Manager")
    raise ValueError("Use a .vst3, .dll or .fst file, or a .zip with one inside")


def _bytes(target: Path, data: bytes) -> None:
    target.write_bytes(data)


def _unzip(stem: str, data: bytes, home: Path) -> dict[str, Any]:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("That zip is damaged") from None
    with z:
        files = [i for i in z.infolist() if not i.is_dir()]
        for i in files:
            parts = Path(i.filename.replace("\\", "/")).parts
            if ".." in parts or Path(i.filename).is_absolute() or ":" in i.filename:
                raise ValueError("That zip has unsafe paths in it")
        if sum(i.file_size for i in files) > 2_000_000_000:
            raise ValueError("That zip is too big")
        found = [i for i in files if Path(i.filename).suffix.lower() in (".vst3", ".dll")]
        if not found:
            exe = any(i.filename.lower().endswith((".exe", ".msi")) for i in files)
            raise ValueError(
                "That zip holds an installer. Unpack it, run it, then scan in FL"
                if exe
                else "There's no .vst3 or .dll in that zip"
            )
        spot = _place(home / stem, lambda t: t.mkdir())
        try:
            z.extractall(spot)
        except (OSError, RuntimeError, zipfile.BadZipFile) as e:
            shutil.rmtree(spot, ignore_errors=True)  # only what we just made
            raise ValueError(f"Couldn't unpack it: {e}") from None
    return {"name": Path(found[0].filename).stem, "scan": True, "where": str(spot)}
