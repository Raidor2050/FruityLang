"""Pulp role colours (PROMPT §7.2). They name tracks in the DSL and colour FL.

Stdlib only: the CLI's fast path and the theme both import this.
"""

from __future__ import annotations

ROLE_COLORS: dict[str, int] = {
    "tangerine": 0xFF9F43,  # drums
    "berry": 0xC86BFA,  # bass
    "blueberry": 0x6B8CFF,  # chords
    "lime": 0x9BE15D,  # lead
    "mint": 0x4FD1C5,  # fx
    "peach": 0xFFB4A2,  # vocal
    "juice": 0xFF8A3D,  # the accent
}

# Guess a role colour from a track name when the script doesn't give one.
ROLE_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tangerine", ("drum", "kick", "snare", "hat", "perc", "clap", "beat", "kit")),
    ("berry", ("808", "bass", "sub")),
    ("blueberry", ("chord", "key", "pad", "piano", "organ", "harmony")),
    ("lime", ("lead", "melody", "synth", "arp", "pluck", "bell")),
    ("mint", ("fx", "riser", "sweep", "noise", "atmo", "texture")),
    ("peach", ("vox", "vocal", "voice", "choir", "chop")),
)


def role_color(track: str) -> str | None:
    low = track.lower()
    for color, words in ROLE_WORDS:
        if any(w in low for w in words):
            return color
    return None


def hex_color(value: int) -> str:
    return f"#{value:06X}"


def parse_color(text: str) -> int | None:
    """'tangerine' or '#FF9F43' -> 0xRRGGBB; None if unknown."""
    low = text.lower()
    if low in ROLE_COLORS:
        return ROLE_COLORS[low]
    if low.startswith("#") and len(low) == 7:
        try:
            return int(low[1:], 16)
        except ValueError:
            return None
    return None
