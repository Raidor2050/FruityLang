"""The words of a song, beside its video on the song screen.

They come from LRCLIB, a free database that listeners fill for music players: its search is asked
for the song that is open, nothing else. What it gives is shown and forgotten: the words belong to
whoever wrote them, so they aren't kept on this PC, put in a song or exported.
"""

from __future__ import annotations

import re
import urllib.error
from typing import Any

from fruitylang.studio import reference, tunes

BASE = "https://lrclib.net/api"
STAMP = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
MOST = 400  # lines


def timed(text: str) -> list[list[Any]]:
    """LRC to [[second, words], ...], in order. A line can carry several times."""
    out: list[list[Any]] = []
    for line in text.splitlines():
        stamps = STAMP.findall(line)
        words = STAMP.sub("", line).strip()
        words = re.sub(r"<\d+:\d+(?:\.\d+)?>\s*", "", words)  # times of single words
        for minutes, sec in stamps:
            out.append([round(int(minutes) * 60 + float(sec.replace(":", ".")), 2), words])
    return sorted(out, key=lambda x: x[0])[:MOST]


def _ask(path: str, params: dict[str, Any]) -> Any:
    try:
        return reference._get(f"{BASE}/{path}", params, timeout=12)  # pyright: ignore[reportPrivateUsage]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _best(rows: list[Any], title: str, artist: str, seconds: float) -> dict[str, Any] | None:
    """The row that is this song: its name first, then with times, then the length closest to the
    video's."""

    def worth(r: dict[str, Any]) -> float:
        name = f"{r.get('artistName') or ''} {r.get('trackName') or ''}"
        near = tunes.near(name, title, artist)
        off = abs(float(r.get("duration") or 0) - seconds) if seconds else 0.0
        words = 0.25 if r.get("syncedLyrics") else 0.0 if r.get("plainLyrics") else -0.2
        return -1.0 if near < 0.55 else near + words - min(0.6, off / 50)

    good: list[dict[str, Any]] = [r for r in rows if isinstance(r, dict)]
    best = max(good, key=worth, default=None)
    return best if best is not None and worth(best) > 0 else None


def find(title: str, artist: str = "", seconds: float = 0) -> dict[str, Any]:
    """{"kind": "timed"|"plain"|"instrumental"|"", "lines": [[second or null, words], ...]}."""
    title, artist = title.strip()[:120], artist.strip()[:80]
    if not title:
        raise ValueError("which song?")
    none: dict[str, Any] = {"kind": "", "lines": [], "album": "", "from": "LRCLIB"}
    row = None
    try:
        for ask in (
            {"track_name": title, "artist_name": artist} if artist else {},
            {"q": f"{artist} {title}".strip()},
        ):
            if ask:
                row = _best(_ask("search", ask) or [], title, artist, seconds)
            if row:
                break
    except (OSError, ValueError) as e:
        raise ValueError("The lyrics database can't be reached right now") from e
    if row is None:
        return none
    about = {**none, "album": str(row.get("albumName") or "")[:80]}
    if lines := timed(str(row.get("syncedLyrics") or "")):
        return {**about, "kind": "timed", "lines": lines, "seconds": row.get("duration")}
    if plain := str(row.get("plainLyrics") or "").strip():
        return {
            **about,
            "kind": "plain",
            "lines": [[None, x.strip()] for x in plain.splitlines()][:MOST],
        }
    return {**about, "kind": "instrumental"} if row.get("instrumental") else none
