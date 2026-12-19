"""Free sounds: public-domain (CC0) sample libraries, fetched one sound at a time.

``pools.json`` lists the files of two CC0 collections at a fixed commit. A sound is downloaded
from GitHub the first time it's previewed or used, checked to be audio, and kept in
~/FruityLang/Samples/Free. Nothing about the user is sent.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home

INDEX = Path(__file__).with_name("pools.json")
HOST = "https://raw.githubusercontent.com/"
MAX_BYTES = 60_000_000
MAGIC = (b"RIFF", b"fLaC", b"OggS")
_lock = threading.Lock()


@cache
def _pools() -> list[dict[str, Any]]:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def credits() -> list[dict[str, Any]]:
    return [
        {**{k: p[k] for k in ("name", "by", "license", "home")}, "count": len(p["sounds"])}
        for p in _pools()
    ]


def listing() -> list[dict[str, Any]]:
    """Shaped like the library's sounds; ``path`` is ``free:<pool>/<number>``."""
    return [
        {"kind": "free", "name": name, "group": group, "path": f"free:{i}/{n}", "loadable": True}
        for i, p in enumerate(_pools())
        for n, (group, name, _file) in enumerate(p["sounds"])
    ]


def is_free(path: str) -> bool:
    return path.startswith("free:")


def fetch(ref: str) -> Path:
    """The sound on disk, downloading it the first time."""
    m = re.fullmatch(r"free:(\d+)/(\d+)", ref)
    pools = _pools()
    if not m or int(m[1]) >= len(pools) or int(m[2]) >= len(pools[int(m[1])]["sounds"]):
        raise ValueError("that sound isn't in the free library")
    pool = pools[int(m[1])]
    group, name, file = pool["sounds"][int(m[2])]
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", f"{group} {name}").strip()[:90]
    dst = fruity_home() / "Samples" / "Free" / pool["name"] / f"{clean}{Path(file).suffix.lower()}"
    with _lock:
        if dst.is_file():
            return dst
        url = pool["raw"] + urllib.parse.quote(file)
        if not url.startswith(HOST):
            raise ValueError("free sounds only come from GitHub")
        request = urllib.request.Request(url, headers={"User-Agent": "sample-library"})
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                data = r.read(MAX_BYTES + 1)
        except (urllib.error.URLError, TimeoutError) as e:
            raise ValueError(f"Couldn't download {name}: check your internet connection") from e
        if len(data) > MAX_BYTES or not data.startswith(MAGIC):
            raise ValueError(f"{name} didn't arrive as audio, so it wasn't kept")
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(dst)
    return dst
