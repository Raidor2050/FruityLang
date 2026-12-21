"""What a channel is for, judged by its name ("909 Kick 016" is a kick)."""

from __future__ import annotations

import re

ROLES: list[tuple[str, str]] = [
    ("kick", r"kick|\bbd\b|bass ?drum"),  # before bass: "808 Kick" is a kick
    ("bass", r"bass|808|\bsub\b|reese"),
    ("snare", r"snare|\bsd\b|\brim"),
    ("clap", r"clap|\bsnap"),
    ("openhat", r"open ?hat|\boh\b|hat open"),
    ("hat", r"(\b|hi)hats?\b|\bhh\b|\bch\b|shaker"),
    ("tom", r"\btoms?\b|conga|bongo"),
    ("cymbal", r"crash|\bride\b|cymbal"),
    ("perc", r"perc|cowbell|block|tamb|\bclaves?\b|\bclav\b"),
    ("melody", r"lead|melod|pluck|bell|key|piano|arp|osc|synth|guitar|flute|string|pad|chord"),
]
DRUMS = {"kick", "snare", "clap", "hat", "openhat", "tom", "cymbal", "perc"}


def role(name: str) -> str:
    text = re.sub(r"[_\-]+", " ", name.lower())
    return next((r for r, pattern in ROLES if re.search(pattern, text)), "other")
