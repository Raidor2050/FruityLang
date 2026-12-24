"""FruityLang's own drums as samples: every piece of every genre's kit, made once by its own
plugins into ~/FruityLang/Kits. So beats, genres and the sound browser have drums on any PC."""

from __future__ import annotations

import ctypes
import logging
import threading
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import suite

log = logging.getLogger("fruitylang.kits")

RATE = 44100
# the keys of a kit from C5 on (plugins/src/kits.txt)
PIECES = ("Kick", "Rim", "Snare", "Clap", "Snap", "808", "Hat", "Tom", "Shaker", "Perc",
          "Open hat", "Crash")  # fmt: skip
# Beatmaker's pads, from C1 on (plugins/src/beats.txt), by the names above where they are the same
PADS = ("Kick", "Rim", "Snare", "Clap", "Snap", "Low tom", "Hat", "Perc", "Shaker", "Tom",
        "Open hat", "Crash")  # fmt: skip
# how scores.txt writes a piece -> its name
CALLED = {p.lower().removesuffix(" hat").replace(" ", ""): p for p in (*PIECES, *PADS)}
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
    "garage": ("House Keys", "Organ Bass", "Minor Nine Stab", "Diva Chop"),
    "jersey": ("House Keys", "Jackin Bass", "Vinyl Stab", "Diva Chop"),
    "phonk": ("Trapdoor", "Phonk 808", "Fog", "Icy Bell"),
    "afrohouse": ("Palmwine", "Round Bass", "Afro Rhodes", "Lagos Mallet"),
    "rnb": ("Rain Check", "Sofa Bass", "Rainy Rhodes", "Window Guitar"),
    "disco": ("House Keys", "Jackin Bass", "Piano House", "Funk Lead"),
    "dubstep": ("Breakneck", "Wobbler", "Rollers Pad", "Siren Dub"),
    "cinematic": ("Slidewinder", "Frozen Sub", "Cold Strings", "Sorrow Lead"),
}
# genres that share their plugin with another have drums of their own from elsewhere
KITS = {"garage": "Beatmaker: Two Step Nights", "jersey": "Beatmaker: Club Pads",
        "phonk": "Beatmaker: Cowbell Cruise", "afrohouse": "Beatmaker: Lagos Sunset",
        "rnb": "Beatmaker: Tape Nap", "disco": "Beatmaker: Deep Rooms",
        "dubstep": "Beatmaker: Clean Bounce", "cinematic": "Beatmaker: Analog Pads"}  # fmt: skip
PART = {"kick": "Kick", "snare": "Snare", "hat": "Hat", "open": "Open hat", "perc": "Perc",
        "clap": "Clap", "ride": "Crash", "tom": "Tom", "shaker": "Shaker", "rim": "Rim",
        "conga": "Tom", "clave": "Rim"}  # fmt: skip
CLAPS = {"trap", "house", "trance", "techno", "futurebass", "amapiano", "garage", "jersey",
         "afrohouse", "disco"}  # a clap on 2 and 4  # fmt: skip
_lock = threading.Lock()


def folder() -> Path:
    return fruity_home() / "Kits"


def _named(kit: str) -> tuple[int, int, str] | None:
    """(plugin, preset, folder) of a kit by its full name: "Sunset Grid: Gated Kit"."""
    plugin, _, preset = kit.partition(": ")
    for i, p in enumerate(suite.plugins()):
        if p["name"] != plugin:
            continue
        for n, s in enumerate(p["presets"]):
            drums = s["group"] == "Drums" or (p["name"] == "Beatmaker" and _plays(p, s))
            if s["name"] == preset and drums:
                return i, n, f"{plugin} - {preset}"
    return None


def _plays(plugin: dict[str, Any], preset: dict[str, Any]) -> bool:
    """Whether a Beatmaker sound has drums in it: it isn't only a bass."""
    k = next(k for k in plugin["params"] if k["id"] == "layout")
    return round(preset["v"].get("layout", k["def"]) * 2) != 2


def _kit(genre: str) -> tuple[int, int, str] | None:
    """(plugin, preset, name) of a genre's kit."""
    if genre in KITS:
        return _named(KITS[genre])
    name = GENRES[genre][0]
    for i, p in enumerate(suite.plugins()):
        if p["name"] == name:
            for n, s in enumerate(p["presets"]):
                if s["group"] == "Drums":
                    return i, n, str(s["name"])
    return None


def _file(kit: tuple[int, int, str], what: str) -> Path:
    return folder() / kit[2] / f"{kit[2].split(' - ')[-1].removesuffix(' Kit')} {what}.wav"


def piece(genre: str, part: str, kit: str = "", what: str = "") -> Path:
    """The sample of a genre's drum, made now if it isn't there yet. `kit` is another one than the
    genre's, "Plugin: Preset", and `what` another of its pieces than the part's usual one."""
    got, what, path = _find(genre, part, kit, what)
    if not path.is_file():
        _make(got, what, path)
    return path


def place(genre: str, part: str, kit: str = "", what: str = "") -> Path:
    """Where `piece` keeps that sample, whether it has been made yet or not."""
    return _find(genre, part, kit, what)[2]


def _find(genre: str, part: str, kit: str, what: str) -> tuple[tuple[int, int, str], str, Path]:
    got = _kit(genre)
    if kit and not (got and _full(got) == kit):
        got = _named(kit)
        if got is None and suite.plugins():
            log.warning("there's no kit '%s': the genre's own plays", kit)
        got = got or _kit(genre)
    if got is None:
        raise FileNotFoundError("FruityLang's sound engine is missing. Install FruityLang again")
    what = what or ("Clap" if part == "snare" and genre in CLAPS else PART[part])
    names = _pieces(got)
    if what not in names:  # the one Beatmaker has in place of an 808
        what = names[5]
    return got, what, _file(got, what)


def _full(kit: tuple[int, int, str]) -> str:
    p = suite.plugins()[kit[0]]
    return f"{p['name']}: {p['presets'][kit[1]]['name']}"


def _pieces(kit: tuple[int, int, str]) -> tuple[str, ...]:
    return PADS if suite.plugins()[kit[0]]["name"] == "Beatmaker" else PIECES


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
        for what in _pieces(kit):
            path = _file(kit, what)
            if not path.is_file():
                _make(kit, what, path)
                new += 1
    return new


def _make(kit: tuple[int, int, str], what: str, path: Path) -> None:
    import numpy as np
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    d, names = suite.dll(), _pieces(kit)
    key = (36 if names is PADS else 60) + names.index(what)
    with _lock:
        if path.is_file():
            return
        f, n = ctypes.POINTER(ctypes.c_float), RATE * 3
        left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
        unit = d.lang_new(kit[0], float(RATE))
        try:
            d.lang_preset(unit, kit[1])
            d.lang_note(unit, key, 0.9)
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
