"""The Studio's page in three pieces instead of 118: the page, all its styles, all its scripts.

The files stay as they are written; they are put together here, in the order index.html names them.
The two large pieces have their contents' fingerprint in their name, so the window keeps them, and
what it made of them, until they change.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fruitylang import mac

SCRIPT = re.compile(r'<script src="/studio/([\w-]+\.js)"></script>\n?')
STYLE = re.compile(r'<link rel="stylesheet" href="/studio/([\w-]+\.css)">\n?')
KEEP = {"Cache-Control": "max-age=31536000, immutable"}


class Pages:
    def __init__(self, web: Path) -> None:
        self.web = web
        self._seen: tuple[int, ...] = ()
        self._page = ""
        self._pieces: dict[str, bytes] = {}

    def _read(self, name: str) -> str:
        f = self.web / name
        text = mac.served(f)
        return f.read_text("utf-8") if text is None else text

    def _look(self) -> None:
        with os.scandir(self.web) as files:
            seen = tuple(f.stat().st_mtime_ns for f in files)
        if seen == self._seen:
            return
        page, pieces = self._read("index.html"), dict[str, bytes]()
        for kind, tag, end in (
            (STYLE, '<link rel="stylesheet" href="/studio/{}">\n', "css"),
            (SCRIPT, '<script src="/studio/{}"></script>\n', "js"),
        ):
            names = kind.findall(page)
            both = "\n".join(self._read(n) + (";" if end == "js" else "") for n in names).encode()
            name = f"all-{hashlib.sha256(both).hexdigest()[:16]}.{end}"
            pieces[name] = both
            last = list(kind.finditer(page))[-1]
            page = page[: last.start()] + tag.format(name) + page[last.end() :]
            page = kind.sub(lambda m, own=name: m[0] if m[1] == own else "", page)
        self._page, self._pieces, self._seen = page, pieces, seen

    def page(self) -> str:
        self._look()
        return self._page

    def piece(self, name: str) -> bytes | None:
        return self._pieces.get(name)
