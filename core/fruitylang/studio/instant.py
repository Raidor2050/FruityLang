"""Plain commands the prompt answers itself, without Claude: "tempo 128", "mute kick",
"make a trance song in A minor at 138".

Anything that doesn't match exactly goes to Claude, so this never guesses. Without Claude Code
installed, `offline` still makes a song from any request that names a genre.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio


def _channel(studio: Studio, name: str) -> dict[str, Any] | None:
    """The one channel this names, or None when it's unknown or ambiguous."""
    channels = studio.channels()
    name = re.sub(r"^the\s+", "", name.strip().lower())
    exact = [c for c in channels if str(c["name"]).lower() == name]
    near = [c for c in channels if name in str(c["name"]).lower()]
    for hits in (exact, near):
        if len(hits) == 1:
            return hits[0]
    return None


def _moved(studio: Studio, to: str) -> str:
    out = studio.change_key(to)
    return f"Now in {out['key']}. The original is {out['original']}"


_KEY = r"[a-g][#b]? ?(?:major|minor|maj|min|m)"
_ALIAS = {"dnb": "drum and bass", "d&b": "drum and bass", "lofi": "lo-fi", "lo fi": "lo-fi",
          "garage": "uk garage", "jersey": "jersey club", "rnb": "r&b", "r and b": "r&b",
          "afrohouse": "afro house", "film music": "cinematic"}  # fmt: skip


def _genre_names() -> dict[str, str]:
    from fruitylang.studio import genres

    names = {str(g["name"]).lower(): str(g["id"]) for g in genres.listing()}
    return names | {alias: names[name] for alias, name in _ALIAS.items() if name in names}


def _song(studio: Studio, genre: str, key: str | None, tempo: str | None) -> str:
    how: dict[str, Any] = {}
    if key:
        how["key"] = key[0].upper() + key[1:]
    if tempo:
        how["tempo"] = max(10.0, min(522.0, float(tempo)))
    out = studio.new(genre, **how)
    return f"{out['name']}: {out['length']} bars, ready to open in FL"


def offline(studio: Studio, text: str) -> str | None:
    """What can be done with a free-form request when there's no Claude: a song in its genre."""
    s = text.lower()
    names = _genre_names()
    named = [
        n for n in sorted(names, key=len, reverse=True) if re.search(rf"\b{re.escape(n)}\b", s)
    ]
    if not named or not re.search(r"\b(make|create|start|write|build|cook|give|new)\b", s):
        return None
    key = re.search(rf"\b(?:in|key of) ({_KEY})\b", s)
    tempo = re.search(r"\b(?:at )?(\d{2,3}) ?bpm\b|\bat (\d{2,3})\b", s)
    said = _song(
        studio, names[named[0]], key[1] if key else None, (tempo[1] or tempo[2]) if tempo else None
    )
    return f"{said}. Made from the built-in {named[0]} template: anything finer needs Claude Code"


def run(studio: Studio, text: str) -> str | None:
    """Do it and say so, or None when this isn't an instant command."""
    s = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!")
    if re.fullmatch(r"(play|start|play (it|the song|song))", s):
        studio.player.play("song")
        return "Playing"
    if re.fullmatch(r"(stop|pause)( it| the song| playing)?", s):
        studio.player.stop()
        return "Stopped"
    m = re.fullmatch(
        r"(?:(?:set )?(?:the )?(?:tempo|bpm)(?: to)? (\d+(?:\.\d+)?)(?: ?bpm)?"
        r"|(\d+(?:\.\d+)?) ?bpm)",
        s,
    )
    if m:
        bpm = float(m[1] or m[2])
        if not 10 <= bpm <= 522:
            return "The tempo goes from 10 to 522 BPM"
        studio.tempo(bpm)
        return f"Tempo {bpm:g}"
    names = _genre_names()
    m = re.fullmatch(
        rf"(?:make|create|start|write|build|cook up)(?: me)?(?: an?)?(?: new)? "
        rf"({'|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))})"
        rf"(?: (?:song|track|beat|tune))?(?: in ({_KEY}))?(?: at (\d+(?:\.\d+)?)(?: ?bpm)?)?",
        s,
    )
    if m:
        return _song(studio, names[m[1]], m[2], m[3])
    m = re.fullmatch(r"loop(?: (on|off))?", s)
    if m:
        on = m[1] != "off" if m[1] else not studio.project.loop
        studio.edit([{"do": "loop", "on": on}])
        return f"Loop {'on' if on else 'off'}"
    m = re.fullmatch(
        r"(?:(?:change|move|put|switch|set)(?: (?:it|this|the song|everything))?"
        r"(?: (?:in|in?to))?"
        r"(?: the)?(?: key)?(?: to| of)?|key(?: of)?"
        r"|transpose(?: (?:it|the song))?(?: to)?) "
        r"(?:the )?([a-g][#b]? ?(?:major|minor|maj|min|m)|relative|original)"
        r"(?: key| major| minor)?",
        s,
    )
    if m:
        key = m[1][0].upper() + m[1][1:] if m[1] not in ("relative", "original") else m[1]
        return _moved(studio, key)
    m = re.fullmatch(
        r"transpose(?: (?:it|the song|everything))? (up|down) (?:by )?(\d+|one|two|three|four|five)"
        r"(?: (?:semitones?|steps?|notes?))?",
        s,
    )
    if m:
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
        n = words.get(m[2]) or int(m[2])
        return _moved(studio, ("+" if m[1] == "up" else "-") + str(n))
    m = re.fullmatch(r"(mute|unmute|solo|unsolo|open) (.+)", s)
    if m:
        ch = _channel(studio, m[2])
        if ch is None:
            return None  # "mute the drums in the intro" is a job for Claude
        verb, index = m[1], int(ch["index"])
        done = {"mute": "Muted", "unmute": "Unmuted", "solo": "Soloed", "unsolo": "Unsoloed"}
        want = {"mute" if "mute" in verb else "solo": not verb.startswith("un")}
        if verb != "open" and studio.channel(index, want):
            return f"{done[verb]} {ch['name']}"
        if verb == "open" and studio.engine.apart:
            return None
        if verb == "open":
            studio.engine.raw("channels.show_editor", {"index": index})
            return f"Opened {ch['name']} in FL"
        op = "channels.mute" if "mute" in verb else "channels.solo"
        studio.engine.op(op, {"index": index, "on": not verb.startswith("un")})
        return f"{done[verb]} {ch['name']}"
    return None
