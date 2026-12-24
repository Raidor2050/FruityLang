"""Playlists of the Mix/DJ crate: songs in an order that is kept.

They hold which songs, not the songs themselves: one song can be in many. They are saved the
moment they change, and can be written as .m3u8, which rekordbox and every player read.
"""

# pyright: basic
from __future__ import annotations

import json
import re
import secrets
import time
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlparse

from fruitylang.studio.djears import put

if TYPE_CHECKING:
    from fruitylang.studio.djbox import Box

MANY = 500  # playlists


def read_m3u(text: str, base: Path | None = None) -> list[Path]:
    """The files a .m3u or .m3u8 names. Short names count from the folder it is in."""
    out = []
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("file:"):
            line = re.sub(r"^/(?=[A-Za-z]:)", "", unquote(urlparse(line).path))
        elif re.match(r"\w{2,}://", line):  # a stream isn't a file
            continue
        p = Path(line)
        if not p.is_absolute():
            if base is None:
                continue
            p = base / p
        out.append(p)
    return out


class Lists:
    def __init__(self, box: Box, path: Path) -> None:
        self.box, self.path, self.lock = box, path, box.lock
        self.rows: list[dict[str, Any]] = []
        self._read = False

    def _load(self) -> None:
        if self._read:
            return
        self._read = True
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            self.rows = [
                {"id": str(r["id"]), "name": str(r["name"]), "made": r.get("made", 0),
                 "tracks": [str(t) for t in r["tracks"]]} for r in doc["lists"]
            ]  # fmt: skip
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            # never written over: the user's playlists may still be read by a person
            aside = self.path.with_name(f"playlists {time.strftime('%Y-%m-%d %H.%M.%S')} old.json")
            if self.path.is_file():
                self.path.replace(aside)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        put(self.path, {"version": 1, "lists": self.rows})
        self.box.say("lists", lists=self.rows)

    def all(self) -> list[dict[str, Any]]:
        with self.lock:
            self._load()
            return self.rows

    def _row(self, which: str) -> dict[str, Any]:
        self._load()
        if got := next((r for r in self.rows if r["id"] == which), None):
            return got
        raise ValueError("That playlist isn't there any more")

    def _name(self, name: Any, but: str = "") -> str:
        """Never two of the same name."""
        name = " ".join(str(name or "").split())[:80] or "Playlist"
        have = {r["name"].lower() for r in self.rows if r["id"] != but}
        got, n = name, 2
        while got.lower() in have:
            got, n = f"{name} {n}", n + 1
        return got

    def _known(self, ids: Iterable[Any]) -> list[str]:
        """Songs of the crate, each once, in this order."""
        return [i for i in dict.fromkeys(map(str, ids)) if i in self.box.rows]

    def make(self, body: dict[str, Any]) -> dict[str, Any]:
        """{"name"?, "tracks"?: ids, "id"?, "at"?: to bring back one that was deleted}"""
        with self.lock:
            self._load()
            self.box._load()
            if len(self.rows) >= MANY:
                raise ValueError(f"{MANY} playlists is the most there can be")
            which = str(body.get("id") or "")
            if not re.fullmatch(r"p[0-9a-f]{10}", which) or any(
                r["id"] == which for r in self.rows
            ):
                which = f"p{secrets.token_hex(5)}"
            row = {"id": which, "name": self._name(body.get("name")), "made": round(time.time()),
                   "tracks": self._known(body.get("tracks") or [])}  # fmt: skip
            at = body.get("at")
            self.rows.insert(len(self.rows) if at is None else max(0, int(at)), row)
            self._save()
            return row

    def change(self, which: str, body: dict[str, Any]) -> dict[str, Any]:
        """{"name"?, "tracks"?: all of them in order, "remove"?: ids, "add"?: ids, "before"?: the
        song they go in front of, "place"?: where the playlist itself stands}"""
        with self.lock:
            r = self._row(which)
            self.box._load()
            if "name" in body:
                r["name"] = self._name(body["name"], which)
            if "tracks" in body:
                r["tracks"] = self._known(body["tracks"])
            if gone := set(map(str, body.get("remove") or [])):
                r["tracks"] = [t for t in r["tracks"] if t not in gone]
            if new := self._known(body.get("add") or []):
                before = str(body.get("before") or "")
                if "before" in body:  # put there, also when they were in it already
                    rest = [t for t in r["tracks"] if t not in new]
                    after = (
                        r["tracks"][r["tracks"].index(before) :] if before in r["tracks"] else []
                    )
                    at = next((rest.index(t) for t in after if t in rest), len(rest))
                    r["tracks"] = rest[:at] + new + rest[at:]
                else:
                    r["tracks"] += [t for t in new if t not in r["tracks"]]
            if "place" in body:
                self.rows.remove(r)
                self.rows.insert(max(0, int(body["place"])), r)
            self._save()
            return r

    def drop(self, which: str) -> dict[str, Any]:
        """The playlist only. Its songs stay in the crate."""
        with self.lock:
            r = self._row(which)
            at = self.rows.index(r)
            self.rows.remove(r)
            self._save()
            return {**r, "at": at}

    def forget(self, track: str, now: str = "") -> None:
        """A song left the crate, or turned out to be another one of it."""
        with self.lock:
            self._load()
            hit = False
            for r in self.rows:
                if track in r["tracks"]:
                    hit = True
                    new = [now if t == track else t for t in r["tracks"]]
                    r["tracks"] = [t for t in dict.fromkeys(new) if t]
            if hit:
                self._save()

    def write(self, which: str, folder: Path) -> dict[str, Any]:
        """As .m3u8, a new file each time."""
        with self.lock:
            r = self._row(which)
            self.box._load()
            songs = [self.box.rows[t] for t in r["tracks"] if t in self.box.rows]
        if not songs:
            raise ValueError("That playlist is empty")
        lines = ["#EXTM3U", f"#PLAYLIST:{r['name']}"]
        for s in songs:
            name = f"{s['artist']} - {s['title']}" if s.get("artist") else s["title"]
            name = " ".join(name.split())
            lines += [f"#EXTINF:{round(s.get('seconds') or -1)},{name}", s["path"]]
        folder.mkdir(parents=True, exist_ok=True)
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", r["name"]).strip(" .") or "Playlist"
        path, n = folder / f"{base}.m3u8", 2
        while path.exists():
            path, n = folder / f"{base} {n}.m3u8", n + 1
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"path": str(path), "name": path.name, "songs": len(songs)}
