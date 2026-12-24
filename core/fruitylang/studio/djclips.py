"""What lies on the playlist, for the decks: each MIDI and audio clip of the open song, played
round and round so there is time to mix it."""

# pyright: basic
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from fruitylang.studio import model
from fruitylang.studio.record import folder as takes

LONG = 64  # bars a clip goes round for, at least
TAIL = 3.0  # seconds that ring on after the last note, as Here.render leaves them


def _id(*what: Any) -> str:
    return "c" + hashlib.sha1("|".join(map(str, what)).encode()).hexdigest()[:14]


def _bars(n: float) -> str:
    return f"{n:g} bar{'' if n == 1 else 's'}"


def channels(pat: model.Pattern) -> list[int]:
    """The channels of the rack that play in it."""
    used = {int(k) for k, v in pat.rows.items() if any(v)}
    return sorted(used | {int(k) for k, v in pat.roll.items() if v})


def clips_of(p: model.Project) -> list[dict[str, Any]]:
    """Each of them once, in the order they come: {"id", "title", "what", "bars", "mark"}. The
    mark changes when it would sound different."""
    out: dict[str, dict[str, Any]] = {}
    tempo = float(p.tempo or 120)

    def put(i: str, title: str, what: str, bars: float, heard: Any, **more: Any) -> None:
        text = json.dumps([tempo, p.key, bars, heard], sort_keys=True)
        out[i] = {"id": i, "title": title, "what": what, "bars": bars, "says": _bars(bars),
                  "mark": hashlib.sha1(text.encode()).hexdigest(), **more}  # fmt: skip

    laid = [(c.start, c.lane, c) for c in p.clips] + [
        (o.start, o.lane, o) for o in p.outside if o.sound and not o.automation
    ]
    for _, _, c in sorted(laid, key=lambda x: x[:2]):
        if isinstance(c, model.Outside):
            i = _id(p.name, c.sound, c.offset, c.bars)
            if i not in out and Path(c.sound).is_file():
                strip = p.mixer.get(str(c.insert))
                heard = [c.sound, c.offset, c.volume, c.pan, strip and strip.model_dump()]
                put(i, c.name, "Audio clip", c.bars, heard, color=c.color)
            continue
        pat = p.pattern(c.pattern)
        i = _id(p.name, c.pattern)
        if pat is None or i in out or not (chans := channels(pat)):
            continue
        rack = [p.rack[n] for n in chans if n < len(p.rack)]
        if not rack:
            continue
        strips = [p.mixer.get(str(r.insert)) for r in rack]
        heard = [
            pat.model_dump(include={"rows", "notes", "roll"}),
            [r.model_dump(exclude={"name", "color", "mute"}) for r in rack],
            [s and s.model_dump() for s in strips],
        ]
        mine = all(r.sound and takes() in Path(r.sound).parents for r in rack)
        put(i, pat.name, "Recording" if mine else "MIDI clip", pat.bars, heard,
            pattern=pat.id, color=pat.color)  # fmt: skip
    return list(out.values())


def alone(p: model.Project, which: str) -> tuple[model.Project, list[int], float]:
    """The song with only that clip in it, from the first bar on: (it, its channels, its bars)."""
    one = p.model_copy(deep=True)
    c = next((c for c in clips_of(p) if c["id"] == which), None)
    if c is None:
        raise ValueError("That clip isn't on the playlist any more")
    one.automation, one.lanes, one.span = [], [model.Lane()], None
    chans: list[int] = []
    if "pattern" in c:
        one.outside = []
        one.clips = [model.Clip(id="only", pattern=c["pattern"], lane=0, start=0, bars=c["bars"])]
        pat = one.pattern(c["pattern"])
        chans = channels(pat) if pat else []
        for n in chans:
            if n < len(one.rack):
                one.rack[n].mute = False
    else:
        one.clips = []
        same = (o for o in one.outside if _id(p.name, o.sound, o.offset, o.bars) == which)
        o = next(same)
        o.start, o.lane, o.mute = 0.0, 0, False
        one.outside = [o]
    return one, chans, float(c["bars"])


def round_and_round(x: Any, tempo: float, bars: float, rate: int) -> Any:
    """Again and again until there are LONG bars of it. What rings on goes over the next one's
    start, so nothing gives away where it begins again."""
    import numpy as np

    step = bars * 4 * 60 / tempo * rate
    times = max(1, math.ceil(LONG / bars))
    long = round(step * times)
    out = np.zeros((long, 2), np.float32)
    for k in range(times):
        at = round(step * k)
        some = x[: long - at]
        out[at : at + len(some)] += some
    fade = min(256, long)
    out[long - fade :] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
    return out * (0.92 / max(1e-3, float(np.abs(out).max(initial=0.0))))


def marks(bars: float, tempo: float) -> tuple[list[dict[str, Any]], list[dict[str, Any] | None]]:
    """Its phrases, and a pad for each slice of the clip, to play it with the fingers."""
    whole = max(1, round(bars * max(1, math.ceil(LONG / bars))))
    phrases = [
        {"bar": at, "bars": min(16, whole - at), "kind": "outro" if at + 16 >= whole else "verse",
         "full": 0.8} for at in range(0, whole, 16)
    ]  # fmt: skip
    if len(phrases) == 1:
        phrases[0]["kind"] = "verse"
    beat = 60 / tempo
    slice_ = max(1.0, round(bars * 4 / 8))  # beats: they start on one
    colors = ("intro", "verse", "build", "drop", "chorus", "break", "verse", "outro")
    cues: list[dict[str, Any] | None] = [
        {"at": round(k * slice_ * beat, 4), "name": f"Slice {k + 1}", "kind": colors[k]}
        if k * slice_ < bars * 4 else None for k in range(8)
    ]  # fmt: skip
    return phrases, cues
