"""The MIDI library: songs that were looked up or sent to the playlist, kept in ``MIDI``.

Each song has a folder with its key, tempo and chords (``song.json``) and one MIDI file per part,
so opening it again asks nobody, and the files can be dragged into any program.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, cast

from fruitylang.paths import fruity_home
from fruitylang.studio import reference

FACTS = ("key", "tempo", "time", "year", "genre", "genres", "chords", "seen")
SHOWN = ("video", "full", "channel", "length", "views", "age", "official")


def folder() -> Path:
    return fruity_home() / "MIDI"


def _place(title: str, artist: str) -> Path:
    name = " - ".join(x for x in (artist.strip(), title.strip()) if x)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name)
    return folder() / (re.sub(r"\s+", " ", name).strip(" .")[:90] or "Song")


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads((path / "song.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return cast("dict[str, Any]", data) if isinstance(data, dict) else {}


def save(song: dict[str, Any]) -> dict[str, Any]:
    """Keep a song: its facts, and the parts written over them in its own key."""
    title, artist = str(song.get("title") or "")[:120], str(song.get("artist") or "")[:80]
    if not title.strip():
        raise ValueError("which song?")
    body = {**song, "to": song.get("key") or "", "parts": None}
    made = reference.preview(body)
    path = _place(title, artist)
    path.mkdir(parents=True, exist_ok=True)
    tracks = [(p["name"], p["part"] == "drums", [tuple(n) for n in p["notes"]])
              for p in made["parts"] if p["notes"]]  # fmt: skip
    for t in tracks:
        (path / f"{t[0]}.mid").write_bytes(reference.midi_file(made["pace"], [t]))
    (path / "All parts.mid").write_bytes(reference.midi_file(made["pace"], tracks))
    row = {**reference.blank(title, artist), **{k: song[k] for k in SHOWN if song.get(k)}}
    row |= {k: song[k] for k in FACTS if song.get(k)}
    row |= {"genre": made["genre"], "at": int(time.time())}
    tmp = path / "song.tmp"
    tmp.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path / "song.json")
    return {**row, "saved": path.name}


def rows() -> list[dict[str, Any]]:
    """Every kept song, the newest first."""
    try:
        found = [(p, _read(p)) for p in folder().iterdir() if p.is_dir()]
    except OSError:
        return []
    songs = [{**d, "saved": p.name} for p, d in found if d.get("title")]
    return sorted(songs, key=lambda s: -float(s.get("at") or 0))[:400]


def _own(name: str) -> Path:
    path = folder() / name
    if path.parent != folder() or not (path / "song.json").is_file():
        raise ValueError("that song isn't in the library")
    return path


def remove(name: str) -> dict[str, Any]:
    """Take a song out: only the files we wrote. Anything else in its folder stays."""
    path = _own(name)
    for f in ("song.json", "All parts.mid", *(f"{x}.mid" for x in reference.LABEL.values())):
        (path / f).unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        path.rmdir()  # only when nothing else is in it
    return {"removed": name}


def show(name: str = "") -> dict[str, Any]:
    """Open the library, or one song's files, in Explorer."""
    path = _own(name) if name else folder()
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)
    return {"path": str(path)}
