"""FruityLang's own drums as samples: every piece of every genre's kit, made once by its own
plugins into ~/FruityLang/Kits. So beats, genres and the sound browser have drums on any PC."""

from __future__ import annotations

import ctypes
import logging
import threading
from pathlib import Path

from fruitylang.paths import fruity_home
from fruitylang.studio import suite

log = logging.getLogger("fruitylang.kits")

RATE = 44100
# the keys of a kit from C5 on (plugins/src/kits.txt)
PIECES = ("Kick", "Rim", "Snare", "Clap", "Snap", "808", "Hat", "Tom", "Shaker", "Perc",
          "Open hat", "Crash")  # fmt: skip
# genre -> (plugin, bass, chords, lead), and the pieces its beat is made of
GENRES: dict[str, tuple[str, str, str, str]] = {
    "trap": ("Trapdoor", "Trapdoor 808", "Fog", "Haunted Bell"),
    "drill": ("Slidewinder", "Slidewinder", "Staccato Strings", "Empty Hall Piano"),
    "house": ("House Keys", "Jackin Bass", "Piano House", "Funk Lead"),
    "trance": ("Skyhook", "Rolling Bass", "Classic Pluck", "Anthem"),
    "techno": ("Steelworks", "Rumble", "Dub Chord", "Ping"),
    "dnb": ("Breakneck", "Classic Reese", "Liquid Skies", "Dew Pluck"),
    "lofi": ("Rain Check", "Sofa Bass", "Rainy Rhodes", "Tea Kalimba"),
    "boombap": ("Cratedigger", "Upright Walk", "Soul Rhodes", "Flute Sample"),
    "futurebass": ("Kaleido", "Soft Sub", "Candy Wall", "Bubble Pluck"),
    "synthwave": ("Sunset Grid", "Octave Bass", "Outrun Pad", "Neon Lead"),
    "reggaeton": ("Calor", "Bajo Redondo", "Marimba Caliente", "Perreo Lead"),
    "afrobeats": ("Palmwine", "Round Bass", "Afro Rhodes", "Kora"),
    "amapiano": ("Timber", "Classic Log", "Lounge Rhodes", "Flute Solo"),
}
PART = {"kick": "Kick", "snare": "Snare", "hat": "Hat", "open": "Open hat", "perc": "Perc",
        "clap": "Clap", "ride": "Crash", "tom": "Tom", "shaker": "Shaker", "rim": "Rim",
        "conga": "Tom", "clave": "Rim"}  # fmt: skip
CLAPS = {"trap", "house", "trance", "techno", "futurebass", "amapiano"}  # a clap on 2 and 4
_lock = threading.Lock()


def folder() -> Path:
    return fruity_home() / "Kits"


def _kit(genre: str) -> tuple[int, int, str] | None:
    """(plugin, preset, name) of a genre's kit."""
    name = GENRES[genre][0]
    for i, p in enumerate(suite.plugins()):
        if p["name"] == name:
            for n, s in enumerate(p["presets"]):
                if s["group"] == "Drums":
                    return i, n, str(s["name"])
    return None


def piece(genre: str, part: str) -> Path:
    """The sample of a genre's drum, made now if it isn't there yet."""
    kit = _kit(genre)
    if kit is None:
        raise FileNotFoundError("FruityLang's sound engine is missing. Install FruityLang again")
    what = "Clap" if part == "snare" and genre in CLAPS else PART[part]
    path = folder() / kit[2] / f"{kit[2].removesuffix(' Kit')} {what}.wav"
    if not path.is_file():
        _make(genre, what, path)
    return path


def tune(genre: str, part: str) -> str:
    """The plugin and preset that plays a genre's bass, chords or lead."""
    plugin, *presets = GENRES[genre]
    return f"{plugin}: {presets[('bass', 'chords', 'lead').index(part)]}"


def make() -> int:
    """All of them, for the sound browser. How many were new."""
    new = 0
    for genre in GENRES:
        kit = _kit(genre)
        if kit is None:
            continue
        for what in PIECES:
            path = folder() / kit[2] / f"{kit[2].removesuffix(' Kit')} {what}.wav"
            if not path.is_file():
                _make(genre, what, path)
                new += 1
    return new


def _make(genre: str, what: str, path: Path) -> None:
    import numpy as np
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    kit, d = _kit(genre), suite.dll()
    if kit is None:
        return
    with _lock:
        if path.is_file():
            return
        f, n = ctypes.POINTER(ctypes.c_float), RATE * 3
        left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
        unit = d.lang_new(kit[0], float(RATE))
        try:
            d.lang_preset(unit, kit[1])
            d.lang_note(unit, 60 + PIECES.index(what), 0.9)
            for at in range(0, n - 511, 512):
                l, r = (x[at:].ctypes.data_as(f) for x in (left, right))  # noqa: E741
                d.lang_run(unit, l, r, 512, 120.0, 0.0, 0)
        finally:
            d.lang_free(unit)
        sound = (left + right) / 2
        top = float(abs(sound).max(initial=0.0))
        if top < 1e-4:
            raise RuntimeError(f"{path.stem} came out silent")
        sound *= 0.89 / top
        loud = np.nonzero(abs(sound) > 5e-4)[0]
        sound = sound[: min(n, int(loud[-1]) + 512)]
        sound[-256:] *= np.linspace(1, 0, 256, dtype=np.float32)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        soundfile.write(tmp, sound, RATE, format="WAV", subtype="PCM_16")  # pyright: ignore[reportUnknownMemberType]
        tmp.replace(path)
