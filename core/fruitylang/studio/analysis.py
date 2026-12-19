"""Reads the arrangement and FL's live levels, and says what a producer would notice.

Plain rules over real data: no model, no cost, instant. Each finding carries a prompt that
hands the job to Claude, and Claude gets the same facts with every request.
"""

from __future__ import annotations

import math
from typing import Any

from fruitylang.studio.model import Project
from fruitylang.studio.roles import DRUMS, role

PITCHES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Krumhansl-Kessler key profiles
PROFILES = {
    "major": [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    "minor": [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
}
SCALES = {"major": {0, 2, 4, 5, 7, 9, 11}, "minor": {0, 2, 3, 5, 7, 8, 10}}


def _fit(weights: list[float], profile: list[float], root: int) -> float:
    """Correlation of the notes used with a key's profile."""
    w = [weights[(root + i) % 12] for i in range(12)]
    mw, mp = sum(w) / 12, sum(profile) / 12
    top = sum((a - mw) * (b - mp) for a, b in zip(w, profile, strict=True))
    low = math.sqrt(sum((a - mw) ** 2 for a in w) * sum((b - mp) ** 2 for b in profile))
    return top / low if low else 0.0


def find_key(weights: list[float]) -> tuple[int, str] | None:
    """(root, scale) for 12 pitch-class weights, or None with too little to go on."""
    if sum(1 for w in weights if w) < 4:
        return None
    score, root, scale = max(
        (_fit(weights, p, r), r, s) for s, p in PROFILES.items() for r in range(12)
    )
    return (root, scale) if score >= 0.55 else None


def _finding(kind: str, text: str, prompt: str) -> dict[str, str]:
    return {"kind": kind, "text": text, "prompt": prompt}


def _db(v: float) -> float:
    return round(20 * math.log10(v), 1) if v > 0 else -120.0


def _longest_repeat(bars: list[str]) -> tuple[int, int]:
    """Longest run of identical, non-silent bars: (start, length)."""
    best, i = (0, 0), 0
    while i < len(bars):
        j = i
        while j < len(bars) and bars[j] == bars[i]:
            j += 1
        if bars[i] and j - i > best[1]:
            best = (i, j - i)
        i = j
    return best


def analyze(
    project: Project, channels: list[dict[str, Any]], peaks: dict[int, float] | None = None
) -> dict[str, Any]:
    peaks = peaks or {}
    length = project.length() if project.clips else 0
    info = {int(c["index"]): c for c in channels}
    roles = {i: role(str(c.get("name", ""))) for i, c in info.items()}
    pitched = {int(k) for p in project.patterns for k in p.notes if roles.get(int(k)) not in DRUMS}
    energy: list[float] = []
    bars: list[str] = []
    weights = [0.0] * 12
    played: set[int] = set()
    for b in range(length):
        bar = project.song_bar(b)
        energy.append(sum(v for cells in bar.values() for v, _ in cells) / 127)
        bars.append(repr(sorted(bar.items())) if bar else "")
        played |= set(bar)
        for ch in pitched & set(bar):
            for v, n in bar[ch]:
                weights[n % 12] += 1 if v else 0
    top = max(energy, default=0) or 1
    energy = [round(e / top, 3) for e in energy]
    key = find_key(weights)
    key_name = f"{PITCHES[key[0]]} {key[1]}" if key else None

    if played:
        heard = {roles.get(c, "other") for c in played}
        heard |= {
            role(p.name) for p in project.patterns if p.id in {c.pattern for c in project.clips}
        }
        found = _arrangement(bars, energy, heard, len(played))
        found += _groove(project, info, roles, played)
    else:
        ask = "Make an 8-bar beat with my channels"
        found = [_finding("start", "Nothing is arranged yet", ask)]
    if key is not None:
        scale = SCALES[key[1]]
        off = [PITCHES[p] for p in range(12) if weights[p] and (p - key[0]) % 12 not in scale]
        if off:
            names, verb = ", ".join(off), "is" if len(off) == 1 else "are"
            fix = f"{names} {verb} outside {key_name}: fix the notes that clash"
            found.append(_finding("harmony", f"{names} {verb} outside {key_name}", fix))
    found += _mix(info, played, peaks)
    return {
        "length": length,
        "key": key_name,
        "energy": energy,
        "roles": {str(i): r for i, r in roles.items()},
        "peaks_db": {str(i): _db(v) for i, v in peaks.items() if v > 0},
        "findings": found,
    }


def _arrangement(
    bars: list[str], energy: list[float], heard: set[str], sounds: int
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    length = len(bars)
    for label, want, ask in (
        ("kick", {"kick"}, "Add a kick that fits this groove"),
        ("snare or clap", {"snare", "clap"}, "Add a snare or clap backbeat"),
        ("hats", {"hat", "openhat"}, "Add hats that push the groove"),
        ("bassline", {"bass"}, "Add a bassline that follows the kick"),
    ):
        if not heard & want:
            out.append(_finding("gap", f"No {label} yet", ask))
            break
    at, run = _longest_repeat(bars)
    if run >= 8:
        span = f"{at + 1} to {at + run}"
        ask = f"Bars {span} are identical: add variation and fills"
        out.append(_finding("arrangement", f"Bars {span} never change", ask))
    if length >= 16 and min(energy) > 0.6:
        ask = "Shape this into an intro, build, drop and breakdown"
        out.append(_finding("arrangement", "Same intensity from start to end", ask))
    if length < 16 and sounds >= 3:
        ask = "Turn this loop into a full arrangement of about 64 bars"
        out.append(_finding("arrangement", f"A {length}-bar loop, not yet a song", ask))
    silent = [b + 1 for b, sig in enumerate(bars) if not sig]
    if silent and length > 4:
        ask = f"Bar {silent[0]} is silent: bridge the gap"
        out.append(_finding("arrangement", f"Bar {silent[0]} is silent", ask))
    return out


def _groove(
    project: Project, info: dict[int, dict[str, Any]], roles: dict[int, str], played: set[int]
) -> list[dict[str, str]]:
    for ch in sorted(played):
        if roles.get(ch) not in ("hat", "perc"):
            continue
        hits = [v for p in project.patterns for v in p.rows.get(str(ch), []) if v]
        if len(hits) >= 8 and len(set(hits)) == 1:
            name = info[ch]["name"]
            ask = f"Humanize {name}: vary its velocities in a musical way"
            return [_finding("groove", f"Every {name} hit is equally loud", ask)]
    return []


def _mix(
    info: dict[int, dict[str, Any]], played: set[int], peaks: dict[int, float]
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if peaks.get(0, 0) > 1.0:
        ask = "The master is clipping: turn the loudest channels down, keep the balance"
        out.append(_finding("mix", f"Master peaked at +{_db(peaks[0])} dB", ask))
    known = [info[c] for c in sorted(played) if c in info]
    on_master = [c for c in known if int(c.get("mixer", 0)) <= 0]
    if len(on_master) >= 3:
        ask = "Give every channel its own named mixer insert, with matching colours"
        out.append(_finding("mix", f"{len(on_master)} sounds share the Master insert", ask))
    for c in known:
        if c.get("muted"):
            text = f"{c['name']} has steps but is muted in FL"
            out.append(_finding("mix", text, f"Unmute {c['name']}"))
            break
    return out
