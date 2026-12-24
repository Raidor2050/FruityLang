"""The first steps of a blank song: a small drum machine, and a groove that is tapped in.

The page (web/start.js) plays the drums itself, from `kit`. When you're happy with them, `begin`
puts them on the playlist as one pattern, with the chords you played under them.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import genres, kits, model, suite
from fruitylang.studio.edits import new_id
from fruitylang.studio.record import free_insert

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

# part: name, colour, level, pan
PARTS: dict[str, tuple[str, str, float, float]] = {
    "kick": ("Kick", "#ff8a3d", 0.82, 0.0),
    "clap": ("Clap", "#4fd8ff", 0.68, 0.0),
    "hat": ("Hat", "#ffd84d", 0.46, 0.12),
    "perc": ("Perc", "#ff6370", 0.44, -0.28),
}
KITS = ("house", "trap", "boombap", "lofi", "techno", "afrobeats", "disco", "dnb")
# what chords are played on; none of these builds a chord out of one note by itself
KEYS = (
    ("Soul keys", "The LangLibrary: Neo Soul Keys"),
    ("Piano", "Cratedigger: Jazz Upright Piano"),
    ("Rhodes", "Rain Check: Rainy Rhodes"),
    ("Strings", "Cratedigger: Soul Strings"),
    ("Glass pad", "The LangLibrary: Breath of Glass"),
)
BARS = 8  # how long the first clips are
CHORD = "#a98bff"


def _keys() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for label, full in KEYS:
        plugin, _, preset = full.partition(": ")
        p = suite.by_name(plugin)
        n = next((i for i, s in enumerate(p["presets"]) if s["name"] == preset), -1) if p else -1
        if p and n >= 0:
            out.append({"name": label, "plugin": p["id"], "preset": n, "full": full})
    return out


def kit(genre: str = "") -> dict[str, Any]:
    """The drums of a genre's own kit, to play in the page, and the sounds for chords."""
    genre = genre if genre in KITS else KITS[0]
    parts = [
        {"part": part, "name": name, "color": color, "volume": level, "pan": pan,
         "sound": str(kits.piece(genre, part))}
        for part, (name, color, level, pan) in PARTS.items()
    ]  # fmt: skip
    return {
        "genre": genre, "tempo": genres.BY_ID[genre].tempo, "parts": parts, "keys": _keys(),
        "kits": [{"id": g, "name": genres.BY_ID[g].name} for g in KITS],
    }  # fmt: skip


def _whole(value: Any, low: int, high: int, what: str) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{what} is a whole number") from None
    if not low <= n <= high:
        raise ValueError(f"{what} is {low} to {high}")
    return n


def _rows(hits: Any, steps: int) -> dict[str, list[int]]:
    if not isinstance(hits, dict):
        raise ValueError('hits is {"kick": [[step, velocity], ...], ...}')
    out: dict[str, list[int]] = {}
    for part, when in cast("dict[str, list[list[Any]]]", hits).items():
        if part not in PARTS:
            raise ValueError(f"the drums are {', '.join(PARTS)}")
        row = [0] * steps
        for step, vel in when:
            row[_whole(step, 0, steps - 1, "a step")] = _whole(vel, 1, 127, "a velocity")
        if any(row):
            out[part] = row
    return out


def _lane(song: model.Project, name: str) -> int:
    """The first track nothing is on, with this name."""
    used = {x.lane for x in [*song.clips, *song.automation, *song.outside]}
    lane = next(i for i in range(len(used) + 1) if i not in used)
    while len(song.lanes) <= lane:
        song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
    song.lanes[lane] = model.Lane(name=name)
    return lane


def _channel(song: model.Project, name: str, path: str, look: tuple[str, float, float]) -> int:
    """The channel that has this sound already, or a new one with a mixer track."""
    have = next((i for i, r in enumerate(song.rack) if r.sound.lower() == path.lower()), None)
    if have is not None:
        return have
    color, level, pan = look
    insert = free_insert(song, [])
    song.rack.append(
        model.Instrument(name=name, sound=path, color=color, insert=insert, volume=level, pan=pan)
    )
    strip = song.mixer.setdefault(str(insert), model.Strip())
    strip.name, strip.color = strip.name or name, strip.color or color
    return len(song.rack) - 1


def begin(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"genre", "tempo", "bars"?: 1 or 2, "hits": {"kick": [[step, velocity]]}, "chords"?:
    [[note, ...], ...] (one to four, a bar each; one alone is held), "keys"?: "Plugin: Preset"}:
    all of it on the playlist, eight bars long."""
    genre = str(body.get("genre") or KITS[0])
    if genre not in KITS:
        raise ValueError(f"genre is {', '.join(KITS)}")
    try:
        tempo = float(body.get("tempo") or genres.BY_ID[genre].tempo)
    except (TypeError, ValueError):
        raise ValueError("tempo is a number") from None
    if not (math.isfinite(tempo) and 40 <= tempo <= 300):
        raise ValueError("tempo is 40 to 300")
    size = _whole(body.get("bars") or 1, 1, 2, "bars")
    rows = _rows(body.get("hits") or {}, size * model.STEPS_PER_BAR)
    given = cast("list[list[Any]]", body.get("chords") or [])
    chords = [sorted({_whole(n, 0, 127, "a note") for n in c}) for c in given]
    chords = [c for c in chords if c][:4]
    if not rows and not chords:
        raise ValueError("There is nothing to put in the song yet")
    clips: list[str] = []
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        song.tempo = tempo

        def lay(pat: model.Pattern, lane: str) -> None:
            song.patterns.append(pat)
            clip = model.Clip(
                id=new_id("c"), pattern=pat.id, lane=_lane(song, lane), start=0, bars=BARS
            )
            song.clips.append(clip)
            clips.append(clip.id)

        if rows:
            pat = model.Pattern(id=new_id("p"), name="My groove", color="#ff8a3d", bars=size)
            for part, row in rows.items():
                name, color, level, pan = PARTS[part]
                path = str(kits.piece(genre, part))
                ch = _channel(song, name, path, (color, level, pan))
                pat.rows[str(ch)] = row
            lay(pat, "Drums")
        if chords:
            all_keys = _keys()
            if not all_keys:
                raise ValueError("FruityLang's sound engine is missing. Install FruityLang again")
            want = body.get("keys")
            key = next((k for k in all_keys if k["full"] == want), all_keys[0])
            plugin = suite.by_name(key["full"].partition(": ")[0])
            assert plugin is not None  # it was in the list a moment ago
            path = str(suite.preset_file(plugin, key["preset"]))
            ch = _channel(song, key["name"], path, (CHORD, 0.62, 0.0))
            loop = 4 if len(chords) > 2 else 2 if len(chords) == 2 else 1
            pat = model.Pattern(id=new_id("p"), name="My chords", color=CHORD, bars=loop)
            pat.roll[str(ch)] = [
                (float(bar * model.STEPS_PER_BAR), float(model.STEPS_PER_BAR), n, 96)
                for bar in range(loop)
                for n in chords[min(bar, len(chords) - 1)]
            ]
            lay(pat, "Chords")
        out = studio.put(song.model_dump())
    return {**out, "clips": clips, "bars": BARS}
