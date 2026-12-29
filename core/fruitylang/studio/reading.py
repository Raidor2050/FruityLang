# ruff: noqa: E501 -- sentences
"""What is in a clip: its notes, or its sound.

Create reads the clips of the main playlist (and its own loop) the way a musician would who is asked
"what is this?". Notes are read as they are written: the key, the chord of every bar, how high and how
low, how busy, how tight, what is out of key. A recording is listened to: what kind of sound it is, how
loud, where it sits, its tempo, its key and its chords. What was heard is a good guess and is told as
one. `ask` finds out from the words which clip and what about it; `read` answers.

All of it is on this computer. Nothing is changed by reading; what could be done about it comes along
as a button.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import (
    analysis,
    bounce,
    create,
    keys,
    mainlist,
    mainsay,
    making,
    model,
    nextsong,
    singing,
)
from fruitylang.studio import patterns as re
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fruitylang.studio.service import Studio

Note = tuple[float, float, int, int]
Item = model.Clip | model.Outside
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SHAPES = {"": (0, 4, 7), "m": (0, 3, 7), "dim": (0, 3, 6), "sus2": (0, 2, 7), "sus4": (0, 5, 7), "7": (0, 4, 7, 10),
          "m7": (0, 3, 7, 10), "maj7": (0, 4, 7, 11), "add9": (0, 2, 4, 7), "m9": (0, 2, 3, 7, 10),
          "maj9": (0, 2, 4, 7, 11), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "aug": (0, 4, 8), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10),
          "madd9": (0, 2, 3, 7), "9": (0, 2, 4, 7, 10), "mmaj7": (0, 3, 7, 11), "7sus4": (0, 5, 7, 10), "5": (0, 7)}  # fmt: skip
LISTEN = 45.0  # seconds of a recording that are listened to: a clip rarely changes its key later
BANDS = (("sub", 25, 60), ("bass", 60, 200), ("low mids", 200, 500), ("mids", 500, 2000),
         ("upper mids", 2000, 6000), ("highs", 6000, 16000))  # fmt: skip

# ── what is asked ─────────────────────────────────────────────────────────

_LOOK = (r"(?:analy[sz]e|analy[sz]ing|check(?: out)?|read|examine|inspect|study|describe|explain|break down|look (?:at|into|over)|"
         r"listen to|tell me (?:about|more about|something about|everything about)|what do you (?:think|hear|see|make) (?:of|in|on|about)|"
         r"what can you (?:tell me about|hear in|see in)|whats (?:in|on|inside|up with|going on in|happening in|playing (?:in|on|at))|"
         r"what is (?:in|on|inside|up with|going on in|happening in|playing (?:in|on|at))|what plays (?:in|on|at)|info (?:on|about)|details (?:of|on|about))")  # fmt: skip
_CLIP = r"\b(?:midi|audio|recordings?|clips?|samples?|takes?|patterns?|notes|loop on (?:the )?track|tracks? (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten))\b"
_MIX = (r"\b(?:mixer|mix ?down|mix|master(?: (?:track|bus|channel|fader|chain))?|mixer (?:tracks?|inserts?|channels?)|inserts?|faders?|levels?|volumes|"
        r"loudness|balance|headroom|(?:low|top|high) end|stereo (?:image|field|width)|effects? chain)\b")  # fmt: skip
FACETS = (
    ("chords", r"\b(?:chords?|progression|harmony|harmonies)\b"),
    ("key", r"\b(?:key|scale|out of key|in tune|off key|wrong notes?)\b"),
    ("tempo", r"\b(?:tempo|bpm|how fast)\b"),
    ("notes", r"\b(?:notes?|melody|range|how (?:high|low))\b"),
    ("timing", r"\b(?:timing|on time|in time|tight|off beat|off the beat|sloppy|late|early|groove)\b"),
    ("loud", r"\b(?:loud|loudness|volume|level|clip(?:ping|ped)|distorted|too hot|lufs|db)\b"),
)  # fmt: skip
_PLAYS = re.compile(
    r"^(?:what|which) (?:chords?|notes|key|scale) (?:is|are|does|do|did) (?:the |my |that |this )?(.+?)(?: play(?:ing)?| in| using| on)?$"
)

STRUCK = 0.965  # a stab still rings for a moment; drums alone are above it


def ask(t: str, main: bool = False) -> dict[str, Any] | None:
    """Words (as `create.words` cuts them) that want something read: {"about": "clip" or "mix", "ask":
    what about it, and whose, as `mainsay` says it}. None: they want something else."""
    from fruitylang.studio import mixread

    s = re.sub(
        r"^(?:(?:hey|ok|okay|so|now|and|please|can you|could you|would you|will you|i want you to|let me know|do) )+",
        "",
        t,
    )
    s = re.sub(r"(?: please| for me| now)+$", "", s)
    looks = re.match(rf"^{_LOOK}\b", s) is not None
    asks = (
        looks
        or re.match(
            r"^(?:what|whats|which|how|hows|is|are|does|do|why|where|whos|who|any|anything)\b", s
        )
        is not None
    )
    if not asks:
        return None
    got = mixread.ask(s, looks)
    if got:
        return got
    if re.fullmatch(rf"{_LOOK} (?:it|this|that|these|those|them)", s):
        return {"about": "clip", "ask": "", "this": True, "loop": not main}
    plays = _PLAYS.match(s)
    clip = re.search(_CLIP, s) is not None or mainsay.named(s)
    part = create.part_said(plays[1] if plays else s)[0]
    if not (clip or (part and (looks or plays))):
        return None
    if (
        not looks
        and not plays
        and not re.search(r"\b(?:clips?|audio|midi|recordings?|samples?|takes?|tracks? \w+)\b", s)
    ):
        return None  # "how do I write a pattern" is a question about music
    if re.search(
        r"\b(?:how (?:do|can|should|would) (?:i|you|we)|what is (?:a|an)|what are|should i|can i)\b",
        s,
    ):
        return None
    facet = next(
        (k for k, p in FACETS if re.search(p, re.sub(r"\baudio clips?|clips?\b", "", s))), ""
    )
    w = mainsay._Say(mainsay._in_bars(mainsay.without(s)))  # pyright: ignore[reportPrivateUsage]
    window = mainsay._window(w)  # pyright: ignore[reportPrivateUsage]
    if facet in ("chords", "notes", "key"):
        w.take(r"\b(?:chords?|notes?|melody|harmony|progression|key|scale)\b")
    which = mainsay._which(w)  # pyright: ignore[reportPrivateUsage]
    kind = (
        "audio"
        if re.search(r"\b(?:audio|recordings?|samples?|takes?)\b", s)
        else "midi"
        if re.search(r"\bmidi\b", s)
        else ""
    )
    out: dict[str, Any] = {"about": "clip", "ask": facet, **which, **({"window": window} if window else {}), **({"kind": kind} if kind else {})}  # fmt: skip
    if not main and not clip and not mainsay.named(s):
        out["loop"] = True  # "what chords is the piano playing", said to the loop
    return out


# ── notes ─────────────────────────────────────────────────────────────────


def note_name(n: int) -> str:
    """As FruityLang counts them: C5 is 60."""
    return f"{NAMES[n % 12]}{n // 12}"


def chord_of(weights: list[float], low: int | None = None) -> str:
    """The chord these notes make, "" when it is none. `low`: the lowest of them."""
    top = max(weights, default=0.0)
    some = {i for i, w in enumerate(weights) if w > top * 0.17}
    if len(some) < 2:
        return ""
    best, name = -9.0, ""
    for root in some:
        for kind, shape in SHAPES.items():
            want = {(root + n) % 12 for n in shape}
            hit = sum(weights[n] for n in want & some)
            miss = sum(weights[n] for n in some - want)
            fit = hit - 1.1 * miss - 0.55 * top * len(want - some) - 0.04 * top * len(shape)
            fit += 0.4 * top * (low is not None and low % 12 == root)
            if fit > best:
                best, name = fit, NAMES[root] + kind
    return name if best > 0.35 * sum(weights) else ""


def runs(chords: list[str]) -> str:
    """ "Am, F, C, G", without what only repeats."""
    some = [c or "?" for c in chords]
    for n in (1, 2, 4, 8, 16):
        if (
            len(some) > n
            and len(some) % n == 0
            and all(some[i] == some[i % n] for i in range(len(some)))
        ):
            some = some[:n]
            break
    out = [c for i, c in enumerate(some) if i == 0 or c != some[i - 1]]
    return ", ".join(out[:8]) + (" and on" if len(out) > 8 else "")


@dataclass
class Told:
    """What reading found: a headline, one small line, rows of facts, and what could be done."""

    big: str
    small: str = ""
    rows: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    notes: list[str] = field(default_factory=list[str])  # what is worth a word
    do: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    key: str = ""
    chords: list[str] = field(default_factory=list[str])

    def as_dict(self) -> dict[str, Any]:
        return {"big": self.big, "small": self.small, "rows": self.rows, "notes": self.notes, "do": self.do[:3],
                "key": self.key, "chords": self.chords}  # fmt: skip


def inside(pat: model.Pattern, ch: int, offset: float, bars: float) -> list[Note]:
    """The notes a clip plays of a channel, from its own first bar on."""
    out: list[Note] = []
    for at, size, n, v in making.notes_of(pat, ch):
        if v <= 0:
            continue
        x = at - offset * 16
        x += math.ceil(-x / (pat.bars * 16) - 1e-6) * pat.bars * 16 if x < 0 else 0
        while x < bars * 16 - 1e-6:
            out.append((round(x, 3), min(size, bars * 16 - x), n, v))
            x += pat.bars * 16
    return sorted(out)


def of_notes(song: model.Project, pat: model.Pattern, chans: list[int], offset: float, bars: float, what: str, facet: str) -> Told:  # fmt: skip
    drums = (
        create.drum_channels(song, pat)
        if not all(role(_name(song, c)) in DRUMS for c in chans)
        else set(chans)
    )
    parts = {c: inside(pat, c, offset, bars) for c in chans}
    parts = {c: n for c, n in parts.items() if n}
    if not parts:
        return Told(f"{what} is empty", "There are no notes in it")
    tune = [n for c, some in parts.items() if c not in drums for n in some]
    every = [n for some in parts.values() for n in some]
    names = [_name(song, c) for c in parts]
    out = Told("", f"{what}  ·  {_bars(bars)}")
    weights = [0.0] * 12
    for _, size, n, _ in tune:
        weights[n % 12] += min(4.0, size)
    if tune:
        found = analysis.find_key(weights)
        home = song.key
        fits = (
            bool(home) and _share(weights, home) >= 0.75
        )  # a borrowed chord now and then is still the key
        out.key = keys.spell(*keys.tidy(home)) if fits else keys.spell(*found) if found else ""
        out.chords = _chords(tune, bars) if _stacked(tune) else []
        low, high = min(n[2] for n in tune), max(n[2] for n in tune)
        if out.key:
            out.rows.append(
                ("Key", out.key + ("" if fits or not home else f" (the song is in {home})"))
            )
        if any(out.chords):
            out.rows.append(("Chords", runs(out.chords)))
        out.rows.append(
            (
                "Notes",
                f"{len(tune)}, from {note_name(low)} to {note_name(high)}"
                if low != high
                else f"{len(tune)}, all {note_name(low)}",
            )
        )
        if home:
            off = _outside(tune, home)
            if off and not fits:
                out.notes.append(
                    f"It isn't in the song's key, {home}: {_list(off)} {'does' if len(off) == 1 else 'do'} not belong to it"
                )
            elif off:
                out.notes.append(
                    f"{_list(off)} {'is' if len(off) == 1 else 'are'} outside {home}. That can be on purpose"
                )
    if drums & parts.keys():
        out.rows.append(
            (
                "Beat",
                ", ".join(
                    f"{_name(song, c)} {_per_bar(len(parts[c]) / bars)}"
                    for c in parts
                    if c in drums
                )[:140],
            )
        )
    out.rows.append(("Timing", _timing(every)))
    out.rows.append(("Touch", _touch(every)))
    if len({n[3] for n in every}) == 1 and len(every) >= 8:
        out.notes.append("Every note is hit equally hard")
        out.do.append(
            {"label": "Make it human", "say": _on(what, "make {} more human", names, drums, parts)}
        )
    if _late(every)[1] > 0.12:
        out.do.append(
            {"label": "Quantize it", "say": _on(what, "quantize {}", names, drums, parts)}
        )
    heads = {
        "chords": f"It plays {runs(out.chords)}" if any(out.chords) else "There are no chords in it, one note at a time" if tune else "It's drums: no chords in it",
        "key": f"It's in {out.key}" if out.key else "Too few notes to tell the key" if tune else "It's drums: no key",
        "notes": next((v for k, v in out.rows if k == "Notes"), f"{len(every)} hits"),
        "timing": f"Its timing: {_timing(every)}",
        "tempo": f"Notes follow the song: {song.tempo or 130:g} BPM",
        "loud": f"Hits: {_touch(every)}",
    }  # fmt: skip
    kind = (
        "Drums"
        if not tune
        else "Chords"
        if any(out.chords)
        else "Bassline"
        if sorted(n[2] for n in tune)[len(tune) // 2] < 46
        else "A tune"
    )
    if tune and nextsong.EFFECTS.search(" ".join(names).lower()):
        kind, out.key = "An effect", ""
        out.rows = [r for r in out.rows if r[0] not in ("Key", "Chords")]
        out.notes = []
    who = _list(names)
    out.big = heads.get(facet) or (
        who if who.lower().startswith(kind.lower()) else f"{kind}: {who}"
    ) + (f" in {out.key}" if out.key else "")
    return out


def _on(
    what: str, order: str, names: list[str], drums: set[int], parts: dict[int, list[Note]]
) -> str:
    kind = "drums" if parts.keys() <= drums else create.find_part(names[0].lower()) or ""
    return order.format(f"the {kind}" if kind else "it")


def _name(song: model.Project, ch: int) -> str:
    return song.rack[ch].name if ch < len(song.rack) else f"Channel {ch + 1}"


def _list(some: list[str]) -> str:
    return nextsong.names(some)


def _bars(n: float) -> str:
    return "1 bar" if n == 1 else f"{n:g} bars"


def _share(weights: list[float], key: str) -> float:
    """How much of it belongs to that key."""
    from fruitylang.studio import fitting

    try:
        return sum(weights[n] for n in fitting.scale(key)) / (sum(weights) or 1)
    except (ValueError, KeyError):
        return 1.0


def _outside(tune: list[Note], key: str) -> list[str]:
    from fruitylang.studio import fitting

    try:
        some = fitting.scale(key)
    except (ValueError, KeyError):
        return []
    return [NAMES[p] for p in range(12) if p not in some and any(n[2] % 12 == p for n in tune)]


def _stacked(tune: list[Note]) -> bool:
    """Three notes at once, more than now and then."""
    at: dict[float, set[int]] = {}
    for n in tune:
        at.setdefault(round(n[0] * 2) / 2, set()).add(n[2] % 12)
    return sum(len(x) >= 3 for x in at.values()) * 3 >= len(at) or (
        len({n[2] % 12 for n in tune}) >= 3 and _overlap(tune)
    )


def _overlap(tune: list[Note]) -> bool:
    ends = 0.0
    many = 0
    for a, size, _, _ in sorted(tune):
        many += a < ends - 0.6
        ends = max(ends, a + size)
    return many * 2 > len(tune)


def _chords(tune: list[Note], bars: float) -> list[str]:
    out: list[str] = []
    for b in range(max(1, math.ceil(bars - 1e-6))):
        halves: list[str] = []
        for lo, hi in ((b * 16, b * 16 + 8), (b * 16 + 8, b * 16 + 16)):
            w, low = [0.0] * 12, None
            for a, size, n, _ in tune:
                much = min(a + size, hi) - max(a, lo)
                if much > 0.2:
                    w[n % 12] += much
                    low = n if low is None or n < low else low
            halves.append(chord_of(w, low))
        out += (
            [halves[0]]
            if halves[0] == halves[1] or not halves[1]
            else halves
            if halves[0]
            else [halves[1]]
        )
    return out


def _per_bar(n: float) -> str:
    return f"{n:.0f} a bar" if n >= 1 else "now and then"


def _late(some: list[Note]) -> tuple[float, float, float]:
    """How far off the nearest sixteenth (or triplet) notes begin: (on the whole, how much it varies,
    how late every second sixteenth is: the swing)."""
    at = [n[0] for n in some]
    odd = sorted(x - (2 * math.floor(x / 2) + 1) for x in at if 0.7 < x % 2 < 1.75)
    swing = odd[len(odd) // 2] if len(odd) >= 4 else 0.0
    swing = swing if swing > 0.06 else 0.0
    off: list[float] = []
    for x in at:
        beat = 2 * math.floor(x / 2 + 0.12)
        spots = (beat, beat + 1 + swing, *(beat + k for k in (2 / 3, 4 / 3) if not swing))
        off.append(min((x - s for s in spots), key=abs))
    mid = sum(off) / len(off)
    return mid, math.sqrt(sum((x - mid) ** 2 for x in off) / len(off)), swing


def _timing(some: list[Note]) -> str:
    mid, loose, swing = _late(some)
    swung = f", with {'a little' if swing < 0.15 else 'a lot of'} swing" if swing else ""
    if max(abs(mid), loose) < 0.01:
        return "exactly on the grid" + swung
    feel = (
        "tight"
        if loose < 0.05
        else "loose, like played by hand"
        if loose < 0.12
        else "far off the beat in places"
    )
    return (
        feel + swung + (f", a little {'late' if mid > 0 else 'early'}" if abs(mid) > 0.04 else "")
    )


def _touch(some: list[Note]) -> str:
    v = [n[3] for n in some]
    lo, hi = min(v), max(v)
    return (
        f"all equally hard ({hi} of 127)"
        if lo == hi
        else f"from {lo} to {hi} of 127"
        + (", quite even" if hi - lo < 14 else ", lively" if hi - lo > 40 else "")
    )


# ── recordings ────────────────────────────────────────────────────────────


@functools.lru_cache(maxsize=48)
def _heard(
    path: str,
    _changed: float,
    start: float,
    seconds: float,
    tempo: float,
    first: float,
    song_key: str,
) -> dict[str, Any]:
    """Listen to a stretch of a file. `first`: how many seconds in the song's first bar line comes."""
    import numpy as np
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    from fruitylang.studio import fitting, harmony, suite

    try:
        with soundfile.SoundFile(path) as f:
            rate, whole = f.samplerate, f.frames / f.samplerate
            f.seek(min(f.frames, int(start * rate)))
            x: Any = f.read(int(min(seconds, LISTEN) * rate), "float32", always_2d=True)
    except Exception:
        raise ValueError(f"{Path(path).name} can't be read") from None
    if len(x) < rate // 20 or float(np.abs(x).max()) < 1e-4:
        return {"silent": True, "seconds": whole}
    x = x[:, :2] if x.shape[1] > 1 else np.repeat(x, 2, axis=1)
    lufs, peak, _ = suite.measure(x[:, 0], x[:, 1], rate)
    one = x.mean(axis=1)
    out: dict[str, Any] = {"seconds": whole, "lufs": lufs, "peak": peak}
    flat = np.abs(x) >= 0.999
    out["clipped"] = int((flat[1:] & flat[:-1]).sum())
    size, hop = 4096, 2048
    n = 1 + max(0, len(one) - size) // hop
    pad = np.pad(one, (0, max(0, size - len(one))))
    rows = np.stack([pad[i * hop : i * hop + size] for i in range(n)]) * np.hanning(size)
    mag = np.abs(np.fft.rfft(rows, axis=1)).astype(np.float32)
    power, hz = (mag**2).sum(axis=0), np.arange(size // 2 + 1) * rate / size
    total = float(power[hz > 25].sum()) or 1.0
    out["bands"] = {k: float(power[(hz >= a) & (hz < b)].sum()) / total for k, a, b in BANDS}
    # what lasts lies along the time, what is struck lies across it
    small = mag[:, 4 : size // 8]
    long = (
        np.stack([np.roll(small, k, axis=0) for k in (-3, -1, 0, 1, 3)]).min(axis=0)
        if n > 7
        else small * 0
    )
    out["struck"] = 1 - float((long**2).sum()) / (float((small**2).sum()) or 1)
    mid, side = x.mean(axis=1), (x[:, 0] - x[:, 1]) / 2
    out["wide"] = float((side**2).sum()) / (float((mid**2).sum()) + 1e-9)
    out["together"] = float(np.corrcoef(x[:, 0], x[:, 1])[0, 1]) if out["wide"] > 1e-6 else 1.0
    env = np.sqrt(np.convolve(one**2, np.ones(441) / 441, "same"))[::441] + 1e-7
    on = np.flatnonzero(env > env.max() * 0.03)
    out["lead_in"] = float(on[0]) * 441 / rate if len(on) else 0.0
    out["floor"] = 20 * math.log10(float(np.percentile(env, 5)))
    out["moves"] = 20 * math.log10(float(np.percentile(env, 95)) / float(np.percentile(env, 25)))
    try:
        out |= {k: v for k, v in fitting.hear(path, tempo).items() if k in ("tempo", "key")}
    except ValueError:
        out |= {"tempo": 0.0, "key": ""}
    tonal = (
        out["struck"] < STRUCK and sum(out["bands"][k] for k in ("bass", "low mids", "mids")) > 0.25
    )
    if tonal and len(one) > rate * 1.5:
        own = float(out["tempo"] or 0)
        bar = 240 / (tempo if not own or _same_beat(own, tempo) else own)
        home = (
            song_key
            if song_key and (not out["key"] or _related(out["key"], song_key))
            else out["key"]
        )
        got = harmony.chords(
            one,
            rate,
            bar,
            first if bar == 240 / tempo else 0.0,
            set(fitting.scale(home)) if home else None,
        )
        out["chords"] = [name for name, _, _ in got]
        out["notes"] = [(b * 16.0, 15.8, n, 84) for b, (_, root, shape) in enumerate(got)
                        for n in sorted((root - 50) % 12 + 50 + t for t in shape)]  # fmt: skip
    return out


def file_of(song: model.Project, item: Item) -> tuple[str, float, float] | None:
    """A recording's (file, from which second, how many of them), None when the clip holds notes."""
    tempo = float(song.tempo or 130)
    if isinstance(item, model.Outside):
        return (
            (item.sound, item.offset * 240 / tempo, item.bars * 240 / tempo) if item.sound else None
        )
    pat = song.pattern(item.pattern)
    if pat is None or not bounce.is_audio(song, pat):
        return None
    ch = next(int(k) for k, r in pat.rows.items() if any(r))
    return song.rack[ch].sound, item.offset * 240 / tempo, item.bars * 240 / tempo


def _listen(song: model.Project, item: Item) -> dict[str, Any]:
    path, start, seconds = cast("tuple[str, float, float]", file_of(song, item))
    tempo = float(song.tempo or 130)
    first = (math.ceil(item.start - 1e-6) - item.start) * 240 / tempo
    return _heard(
        path,
        Path(path).stat().st_mtime,
        round(start, 2),
        round(seconds, 2),
        tempo,
        round(max(0.0, first), 3),
        song.key or "",
    )


def of_sound(song: model.Project, item: Item, what: str, facet: str) -> Told:
    got = file_of(song, item)
    assert got is not None
    path, _, seconds = got
    tempo = float(song.tempo or 130)
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"The file of {what} is gone: {p.name}")
    h = _listen(song, item)
    out = Told("", f"{what}  ·  a recording, {_clock(min(seconds, h['seconds']))}")
    if h.get("silent"):
        out.big = "There's only silence in it"
        return out
    kind = _kind(song, item, h)
    key = "" if kind in ("Drums", "A hit") else str(h.get("key") or "")
    out.key, out.chords = key, list(h.get("chords") or []) if key else []
    fits = bool(key and song.key) and _related(key, song.key)
    if key:
        out.rows.append(
            (
                "Key",
                f"{key}, as far as I can hear"
                + ("" if not song.key or fits else f" (the song is in {song.key})"),
            )
        )
    if any(out.chords):
        out.rows.append(("Chords", f"about {runs(out.chords)}"))
    if h.get("tempo"):
        out.rows.append(
            (
                "Tempo",
                f"about {h['tempo']:.0f} BPM"
                + ("" if _same_beat(h["tempo"], tempo) else f" (the song is at {tempo:g})"),
            )
        )
    out.rows += [("Loudness", f"{h['lufs']:.0f} LUFS, peaks at {h['peak']:.1f} dB"), ("Sits in", _sits(h["bands"])),
                 ("Width", "one point in the middle" if h["wide"] < 0.002 else "narrow" if h["wide"] < 0.03 else "wide" if h["wide"] < 0.35 else "very wide")]  # fmt: skip
    clip = isinstance(item, model.Clip)
    if h["clipped"] > 12:
        out.notes.append("It's clipped: the loudest moments were cut off when it was recorded")
    if kind == "A voice" and h["floor"] > -48 and h["moves"] > 14:
        out.notes.append(f"There's noise in the pauses, at about {h['floor']:.0f} dB")
    if h["lead_in"] > 0.15:
        out.notes.append(f"It starts with {h['lead_in']:.1f} seconds of silence")
    if h["together"] < -0.1:
        out.notes.append(
            "Left and right work against each other: on a phone's one speaker it nearly goes away"
        )
    if key and song.key and not fits:
        out.notes.append(f"It's in another key than the song: {key} against {song.key}")
        if clip:
            out.do.append({"label": f"Move it to {song.key}", "fit": {"key": "song"}})
    if h.get("tempo") and not _same_beat(h["tempo"], tempo):
        out.notes.append(f"It has a tempo of its own, about {h['tempo']:.0f} BPM")
        if clip:
            out.do.append({"label": "Fit it to the tempo", "fit": {"tempo": "song"}})
    if any(out.chords) and kind != "Bass":
        out.do.append(
            {
                "label": "Add a bass to it",
                "say": f"add a bass on the main playlist from bar {int(item.start) + 1} to {math.ceil(item.start + item.bars)}",
            }
        )
    heads = {
        "chords": f"I hear about {runs(out.chords)}" if any(out.chords) else "I can't hear chords in it",
        "key": f"I hear {key}" if key else "I can't hear a key in it",
        "tempo": f"About {h['tempo']:.0f} BPM" if h.get("tempo") else "It has no beat I could count",
        "loud": f"{h['lufs']:.0f} LUFS, peaks at {h['peak']:.1f} dB" + (", and it's clipped" if h["clipped"] > 12 else ""),
    }  # fmt: skip
    out.big = heads.get(facet) or f"{kind}" + (f" in {key}" if key else "") + (
        f", about {h['tempo']:.0f} BPM" if h.get("tempo") else ""
    )
    return out


def _kind(song: model.Project, item: Item, h: dict[str, Any]) -> str:
    b = h["bands"]
    if isinstance(item, model.Clip):
        pat = song.pattern(item.pattern)
        if pat and any(singing.is_voice(song, c) for c in pat.channels()):
            return "A voice"
        name = " ".join(_name(song, c) for c in pat.channels()) if pat else ""
    else:
        name = item.name
    named = role(name)
    if h["seconds"] < 1.2:
        return "A hit"
    if (
        named in DRUMS
        or re.search(r"(?i)\b(?:drums?|beat|break|percussion)\b", name)
        or h["struck"] >= STRUCK
    ):
        return "Drums"
    if re.search(r"(?i)\b(?:vocals?|voice|vox|sing|rap|acapella|choir)\b", name):
        return "A voice"
    if b["sub"] + b["bass"] > 0.8 and b["mids"] < 0.08:
        return "Bass"
    if b["sub"] + b["bass"] > 0.3 and b["upper mids"] + b["highs"] > 0.02 and h["struck"] > 0.4:
        return "A whole mix"
    return "Music"


def _related(a: str, b: str) -> bool:
    """The same key, or its relative: they share their notes."""
    from fruitylang.studio import fitting

    try:
        return len(fitting.scale(a) & fitting.scale(b)) >= 7
    except (ValueError, KeyError):
        return True


def _same_beat(a: float, b: float) -> bool:
    return any(abs(a * k / b - 1) < 0.025 for k in (0.5, 1, 2))


def _sits(bands: dict[str, float]) -> str:
    some = sorted(bands, key=lambda k: -bands[k])
    return some[0] if bands[some[0]] > 0.75 else f"{some[0]} and {some[1]}"


def _clock(s: float) -> str:
    return f"{s:.1f} seconds" if s < 60 else f"{int(s) // 60}:{int(s) % 60:02d} minutes"


def under(song: model.Project, a: float, bars: int) -> list[Note]:
    """The chords of the recordings that play in these bars, in 16ths from `a`: what a new part is
    written over where nobody plays notes."""
    off, out = model.silent_lanes(song.lanes), list[Note]()
    items: list[Item] = [*song.clips, *(o for o in song.outside if o.sound)]
    for c in items:
        if c.mute or c.lane in off or c.start >= a + bars or c.start + c.bars <= a:
            continue
        got = file_of(song, c)
        if got is None or not Path(got[0]).is_file():
            continue
        try:
            h = _listen(song, c)
        except ValueError:
            continue
        if (
            not h.get("notes")
            or not (_same_beat(h["tempo"] or float(song.tempo or 130), float(song.tempo or 130)))
            or _kind(song, c, h) in ("Drums", "A hit", "A voice")
        ):
            continue
        for at, size, n, v in cast("list[Note]", h["notes"]):
            x = at + (math.ceil(c.start - 1e-6) - a) * 16
            if 0 <= x < bars * 16 and at < c.bars * 16:
                out.append((round(x, 3), min(size, bars * 16 - x), n, v))
    return sorted(out)


# ── the answer ────────────────────────────────────────────────────────────


def _title(song: model.Project, item: Item) -> str:
    if isinstance(item, model.Outside):
        return item.name
    pat = song.pattern(item.pattern)
    return pat.name if pat else "Clip"


def read(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"plan": what `ask` made of the words, "selected"?: [clip], "clip"?: one clip, "pattern"?: Create's
    loop}: {"big", "small", "rows": [[what, how]], "notes", "do": [{"label", "say" or "fit" or "fix"}], "clips"}."""
    from fruitylang.studio import mixread

    plan: dict[str, Any] = dict(body.get("plan") or {})
    if plan.get("about") == "mix":
        return mixread.read(studio, body)
    with studio.lock:
        song = studio.project.model_copy(deep=True)
    facet = str(plan.get("ask") or "")
    if plan.get("loop") and (pat := song.pattern(str(body.get("pattern") or ""))):
        chans = sorted(mainlist.heard_in(pat))
        parts = [str(p) for p in cast("list[Any]", plan.get("parts") or [])]
        mine = [c for c in chans if c in mainlist.channels_of(song, pat, parts)] if parts else chans
        if not mine:
            raise ValueError(f"{mainlist.called(parts)}: not in this loop")
        return {**of_notes(song, pat, mine, 0, pat.bars, pat.name, facet).as_dict(), "clips": []}
    items: list[Item] = [*song.clips, *(o for o in song.outside if o.sound)]
    if not items:
        raise ValueError("The main playlist is empty, so there's no clip to read yet")
    if body.get("clip"):
        some = [x for x in song.clips if x.id == str(body["clip"])]
    elif (
        plan.get("tracks")
        or plan.get("parts")
        or plan.get("name")
        or plan.get("window")
        or (plan.get("this") and body.get("selected"))
    ):
        work = mainlist._Work(song, plan, body)  # pyright: ignore[reportPrivateUsage]
        some = [x for x in work.choose(cut=False) if not isinstance(x, model.Automation)]
    else:
        ids = {str(i) for i in cast("list[Any]", body.get("selected") or [])}
        some = [x for x in song.clips if x.id in ids] or items
    kind = plan.get("kind")
    if kind:
        some = [x for x in some if (file_of(song, x) is not None) == (kind == "audio")]
        if not some:
            raise ValueError(
                f"There's no {'recording' if kind == 'audio' else 'clip of notes'} there"
            )
    if not some:
        raise ValueError("That clip isn't there any more")
    seen: dict[Any, Item] = {}
    for x in some:  # the same pattern again is the same answer
        seen.setdefault(
            (x.pattern, x.offset, x.bars) if isinstance(x, model.Clip) else (x.sound, x.offset), x
        )
    each = list(seen.values())
    if len(each) == 1:
        one = each[0]
        told = _one(song, one, facet, cast("list[str]", plan.get("parts") or []))
        ids = [x.id for x in some if isinstance(x, model.Clip)]
        return {**told.as_dict(), "clips": ids}
    return _many(song, each, some, facet)


def _one(song: model.Project, item: Item, facet: str, parts: list[str]) -> Told:
    where = f"{_title(song, item)}, bar {int(item.start) + 1}"
    if file_of(song, item) is not None:
        return of_sound(song, item, where, facet)
    assert isinstance(item, model.Clip)
    pat = song.pattern(item.pattern)
    assert pat is not None
    chans = sorted(mainlist.heard_in(pat))
    mine = sorted(mainlist.channels_of(song, pat, parts) & set(chans)) if parts else chans
    return of_notes(song, pat, mine or chans, item.offset, item.bars, where, facet)


def _many(
    song: model.Project, each: list[Item], every: Sequence[Item], facet: str
) -> dict[str, Any]:
    """Several clips at once: a line for each, and what they are together."""
    lines: dict[tuple[str, str], int] = {}  # what reads the same is one line
    said: dict[str, list[str]] = {}
    notes: list[str] = []
    sounds = 0
    for x in each[:24]:
        audio = file_of(song, x) is not None
        sounds += audio
        try:
            t = _one(song, x, facet, [])
        except ValueError as e:
            notes.append(str(e))
            continue
        line = (_title(song, x), t.big)
        lines[line] = lines.get(line, 0) + 1
        if lines[line] > 1:
            continue
        if t.key:
            said.setdefault(t.key, []).append(_title(song, x))
        notes += [f"{_title(song, x)}: {n}" for n in t.notes if "on purpose" not in n][:1]
    rows = [(a + (f" ({n} ways)" if n > 1 else ""), b) for (a, b), n in lines.items()]
    notes = list(dict.fromkeys(notes))
    if len(rows) == 1:
        return {
            "big": rows[0][1],
            "small": f"{rows[0][0]}  ·  {len(every)} clips on the main playlist",
            "rows": [],
            "notes": notes[:3],
            "do": [],
            "clips": [x.id for x in every if isinstance(x, model.Clip)],
        }
    big = (
        f"{len(each)} different clips: {len(each) - sounds} of notes, {sounds} recording{'s' if sounds > 1 else ''}"
        if sounds
        else f"{len(each)} different clips of notes"
    )
    if facet == "key" and said:
        big = f"In {max(said, key=lambda k: len(said[k]))}" + (
            ", most of them" if len(said) > 1 else ", all of them"
        )
    ids = [x.id for x in every if isinstance(x, model.Clip)]
    more = f"  ·  the first 24 of {len(each)}" if len(each) > 24 else ""
    return {
        "big": big,
        "small": f"{len(every)} on the main playlist{more}",
        "rows": rows,
        "notes": notes[:4],
        "do": [],
        "clips": ids,
    }
