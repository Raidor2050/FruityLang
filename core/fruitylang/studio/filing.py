"""The Files tab: folders of the user's PC, and a file from them on the playlist.

Only folders, sounds and MIDI files are listed, and only those are read. A file that is used is
copied into FruityLang's own Samples folder, so the song still plays when the original moves.
"""

from __future__ import annotations

import io
import math
import os
import re
import string
import sys
from collections import OrderedDict
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.studio import midi, model
from fruitylang.studio.edits import new_id
from fruitylang.studio.record import COLORS, free_insert

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

SOUNDS = {".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff"}
NOTES = {".mid", ".midi"}
MOST = 1500  # entries of one folder
BIG = 400_000_000  # bytes
POINTS = 240  # of a sound's outline
HEARD = 32  # bars of a MIDI file that can be heard before it is used


def places() -> list[dict[str, str]]:
    """Where to begin: the folders people keep music in, and the drives."""
    home = Path.home()
    out = [
        {"name": n, "path": str(p)}
        for n, p in (
            ("Music", home / "Music"), ("Downloads", home / "Downloads"),
            ("Desktop", home / "Desktop"), ("Documents", home / "Documents"),
        )
        if p.is_dir()
    ]  # fmt: skip
    if sys.platform == "win32":
        out += [{"name": f"{d}:", "path": f"{d}:\\"} for d in string.ascii_uppercase
                if os.path.isdir(f"{d}:\\")]  # fmt: skip
    return out


def _kind(p: Path) -> str:
    s = p.suffix.lower()
    return "sound" if s in SOUNDS else "midi" if s in NOTES else ""


def listing(path: str = "") -> dict[str, Any]:
    """{"path", "up", "folders": [{name, path}], "files": [{name, path, kind, size}], "places"}."""
    spots = places()
    here = Path(path) if path else Path(spots[0]["path"] if spots else Path.home())
    if not here.is_absolute() or not here.is_dir():
        raise ValueError("That folder isn't there any more")
    folders: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    try:
        with os.scandir(here) as found:
            for e in found:
                if e.name.startswith((".", "$")):
                    continue
                try:
                    if e.is_dir():
                        folders.append({"name": e.name, "path": e.path})
                    elif kind := _kind(Path(e.name)):
                        files.append({"name": e.name, "path": e.path, "kind": kind,
                                      "size": e.stat().st_size})  # fmt: skip
                except OSError:
                    continue  # a link to nowhere
    except PermissionError:
        raise ValueError("Windows doesn't let FruityLang look into that folder") from None
    for some in (folders, files):
        some.sort(key=lambda x: [int(t) if t.isdigit() else t for t in
                                 re.split(r"(\d+)", str(x["name"]).lower())])  # fmt: skip
    up = str(here.parent) if here.parent != here else ""
    more = max(0, len(folders) - MOST) + max(0, len(files) - MOST)
    return {"path": str(here), "name": here.name or str(here), "up": up, "places": spots,
            "folders": folders[:MOST], "files": files[:MOST], "more": more}  # fmt: skip


def file(path: str) -> Path:
    """A sound or MIDI file of the user's, by its full path."""
    p = Path(path)
    if not p.is_absolute() or not _kind(p):
        raise ValueError("That isn't a sound or a MIDI file")
    if not p.is_file():
        raise ValueError(f"{p.name} isn't there any more")
    if p.stat().st_size > BIG:
        raise ValueError(f"{p.name} is too big")
    return p


_shapes: OrderedDict[tuple[str, float], dict[str, Any]] = OrderedDict()
_heard: OrderedDict[tuple[str, float], bytes] = OrderedDict()


def _kept(where: OrderedDict[tuple[str, float], Any], key: Any, most: int, make: Any) -> Any:
    if key not in where:
        where[key] = make()
        while len(where) > most:
            where.popitem(last=False)
    return where[key]


def _peaks(p: Path) -> dict[str, Any]:
    """A sound's outline, read in pieces so that a long recording doesn't fill the memory."""
    try:
        with soundfile.SoundFile(str(p)) as f:
            frames, rate = len(f), f.samplerate
            step = max(1, math.ceil(frames / POINTS))
            out = [
                float(np.abs(b).max()) if len(b) else 0.0
                for b in f.blocks(blocksize=step, dtype="float32")
            ]
    except Exception:
        raise ValueError(f"{p.name} can't be read") from None
    top = max([*out, 0.001])
    return {"kind": "sound", "seconds": round(frames / rate, 2),
            "peaks": [round(x / top, 3) for x in out[:POINTS]]}  # fmt: skip


def _notes(p: Path) -> dict[str, Any]:
    """A MIDI file as a small piano roll: [start, length, pitch, part], in bars."""
    song = midi.parse(p.read_bytes())
    bar = song.ppq * 4
    every = [(n.tick / bar, n.length / bar, n.pitch, i)
             for i, part in enumerate(song.parts) for n in part.notes]  # fmt: skip
    if not every:
        raise ValueError(f"there are no notes in {p.name}")
    first = math.floor(min(n[0] for n in every))
    bars = max(1, math.ceil(max(n[0] + n[1] for n in every) - first - 0.01))
    tempo = float(song.tempo or 120)
    some = sorted(every)[:: max(1, math.ceil(len(every) / 3000))]
    return {
        "kind": "midi", "seconds": round(bars * 240 / tempo, 2), "bars": bars,
        "tempo": round(tempo, 1), "first": first, "count": len(every),
        "parts": [x.name or "Part" for x in song.parts],
        "notes": [[round(a - first, 3), round(max(b, 0.01), 3), c, d] for a, b, c, d in some],
    }  # fmt: skip


def shape(path: str) -> dict[str, Any]:
    """What a file looks like before it is used: a sound's outline, or a MIDI file's notes."""
    p = file(path)
    key = (str(p), p.stat().st_mtime)
    return _kept(_shapes, key, 400, lambda: _notes(p) if _kind(p) == "midi" else _peaks(p))


def hear_midi(studio: Studio, p: Path) -> bytes:
    """A MIDI file played on the sounds it would get in an empty song: its first bars, a WAV."""
    if not studio.here.able:
        raise ValueError("FruityLang's plugins need Windows")

    def make() -> bytes:
        first = int(shape(str(p))["first"])
        q, said = midi.add_to(model.Project(), p.read_bytes(), [], grow=True)
        tempo = float(said["tempo"] or 120)
        q.clips = [
            c.model_copy(update={"start": c.start - first,
                                 "bars": min(c.bars, first + HEARD - c.start)})
            for c in q.clips if first <= c.start < first + HEARD
        ]  # fmt: skip
        studio.player.stop()
        x = np.asarray(studio.here.render(q, tempo, 44100), dtype=np.float32)
        top = float(np.abs(x).max()) if len(x) else 0.0
        out = io.BytesIO()
        soundfile.write(out, x * (0.7 / top if top > 0.01 else 1), 44100, format="WAV")  # pyright: ignore
        return out.getvalue()

    return _kept(_heard, (str(p), p.stat().st_mtime), 6, make)


def use(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"path", "lane"?, "start"?: bar}: a sound becomes a clip as long as it is, on its own
    channel and mixer track; a MIDI file becomes patterns and clips."""
    p = file(str(body.get("path") or ""))
    try:
        lane, start = int(body.get("lane") or 0), float(body.get("start") or 0)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("lane and start are numbers") from None
    if not (0 <= start < model.MAX_BARS and 0 <= lane < 500):
        raise ValueError("that is outside the playlist")
    data = p.read_bytes()
    if _kind(p) == "midi":
        return {**studio.import_midi(data, p.stem, int(start), min(lane, 63)), "kind": "midi"}
    kept = studio.keep_audio(data, p.name)
    try:
        seconds = float(soundfile.info(str(kept)).duration)  # pyright: ignore
    except Exception:
        seconds = 0.0
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        bars = seconds * float(song.tempo or 120) / 240 if seconds else 4.0
        bars = min(model.MAX_PATTERN, max(1 / 16, math.ceil(bars * 16 - 0.01) / 16))
        name = kept.stem[:40]
        color = COLORS[len(song.patterns) % len(COLORS)]
        insert = free_insert(song, studio.channels() if not song.rack else [])
        song.rack.append(
            model.Instrument(name=name, sound=str(kept), color=color, insert=insert, cut=True)
        )
        strip = song.mixer.setdefault(str(insert), model.Strip())
        strip.name, strip.color = strip.name or name, strip.color or color
        whole = math.ceil(bars)
        pat = model.Pattern(id=new_id("p"), name=name, color=color, bars=whole)
        pat.rows[str(len(song.rack) - 1)] = [100] + [0] * (whole * model.STEPS_PER_BAR - 1)
        out = studio.recorder.place(song, pat, lane, start, bars)
        studio.put(song.model_dump())
    return {**out, "clips": [out["clip"]], "kind": "sound", "seconds": round(seconds, 2)}
