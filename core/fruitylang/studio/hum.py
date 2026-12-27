"""A hummed or sung tune -> notes.

Signal processing only (numpy), on this computer, and the recording is not kept. The pitch comes
from YIN (de Cheveigne and Kawahara, 2002) with a smooth path through its candidates; the notes
from the cheapest way to explain that path. Singers drift, scoop into notes and come in a little
late, so the tune is tuned to itself first, then to the song's key, then to its grid. Every note
ends up in the key: one sung beside it becomes the nearest that is. That is there at once; where the
studio ear is installed (precise.py) it listens again behind the scenes and corrects the notes.
"""

# pyright: basic
from __future__ import annotations

import io
import itertools
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from fruitylang.studio import analysis

log = logging.getLogger("fruitylang.hum")

RATE, HOP, WIN = 16000, 160, 800  # a frame every 10 ms, 50 ms long
LOWEST, HIGHEST = 55.0, 1150.0  # Hz: a low man to a high whistle-ish hum
FRAME = HOP / RATE
MOST = 180  # seconds
PICKS = 5  # pitch candidates per frame
QUIET = "No tune was heard. Hum a little louder, or closer to the microphone"


@dataclass
class Sung:
    """One note as it was sung: seconds, MIDI number, loudness in dB."""

    on: float
    off: float
    note: int
    loud: float


@dataclass
class Tune:
    notes: list[list[float]] = field(default_factory=list)  # [step, length, note, velocity]
    times: list[list[float]] = field(default_factory=list)  # [on, off] in the recording
    first: int = 0  # the bar the tune starts in, counted from the recording's own
    bars: int = 1
    key: str = ""
    moved: int = 0  # semitones it was moved to fit the song's key
    zero: float = 0.0  # when that first bar begins, in seconds of the recording


def cut(data: bytes, zero: float, length: float) -> bytes:
    """The recording from `zero` on, `length` seconds of it: laid on the notes it lines up."""
    import soundfile

    raw, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore
    from fruitylang.studio import cleaning

    r = int(rate)
    x = cleaning.clean(np.asarray(raw, np.float32).mean(axis=1), r)[0][:, None]
    out = np.zeros((max(1, round(length * r)), x.shape[1]), np.float32)
    a, to = round(zero * r), max(0, -round(zero * r))
    part = x[max(0, a) : max(0, a) + len(out) - to]
    out[to : to + len(part)] = part
    n = min(len(out) // 2, max(1, r // 100))
    ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    out *= min(8.0, 0.8 / max(1e-4, float(np.abs(out).max())))
    to_file = io.BytesIO()
    soundfile.write(to_file, out, r, format="WAV", subtype="PCM_16")  # pyright: ignore
    return to_file.getvalue()


def load(data: bytes) -> Any:
    """A recording as mono at 16 kHz."""
    import soundfile

    try:
        raw, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore
    except Exception:
        raise ValueError("that isn't a recording (send a WAV)") from None
    x = np.asarray(raw, np.float32).mean(axis=1)[: int(rate) * MOST]
    if len(x) < rate * 0.2:
        raise ValueError(QUIET)
    n = max(1, round(rate / RATE))
    if n > 1:
        x = np.convolve(x, np.ones(n, np.float32) / n, "same")
    at = np.arange(0, len(x) - 1, rate / RATE)
    return np.interp(at, np.arange(len(x)), x).astype(np.float32)


def _loudness(x: Any, n: int) -> Any:
    power = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    mid = np.arange(n) * HOP
    a, b = np.clip(mid - 160, 0, len(x)), np.clip(mid + 160, 0, len(x))
    return 10 * np.log10((power[b] - power[a]) / np.maximum(1, b - a) + 1e-10)


def pitches(x: Any) -> tuple[Any, Any]:
    """The pitch of each frame as a MIDI number (nan: nothing sung), and its loudness in dB."""
    lags = int(RATE / LOWEST) + 2
    least = int(RATE / HIGHEST)
    n = 1 + len(x) // HOP
    loud = _loudness(x, n)
    top, floor = float(np.percentile(loud, 96)), float(np.percentile(loud, 8))
    if top < -62:
        raise ValueError(QUIET)
    gate = min(max(floor + 7, top - 34), top - 16)
    span = WIN + lags
    pad = np.pad(x, (span // 2, span))
    size = 2048
    lag = np.full((n, PICKS), 1.0)
    cost = np.full((n, PICKS), 9.0)
    tau = np.arange(lags)
    for a in range(0, n, 512):
        rows = np.arange(a, min(n, a + 512))
        f = pad[rows[:, None] * HOP + np.arange(span)[None, :]].astype(np.float64)
        f = f - f.mean(axis=1, keepdims=True)
        spec = np.fft.rfft(f, size, axis=1)
        same = np.fft.irfft(np.conj(np.fft.rfft(f[:, :WIN], size, axis=1)) * spec, size, axis=1)
        energy = np.concatenate([np.zeros((len(rows), 1)), np.cumsum(f**2, axis=1)], axis=1)
        d = energy[:, WIN : WIN + lags] - energy[:, :lags] + energy[:, WIN : WIN + 1]
        d = np.maximum(0, d - 2 * same[:, :lags])
        d = d * tau / (np.cumsum(d, axis=1) + 1e-12)
        d[:, 0] = 1
        dip = np.full(d.shape, 9.0)
        inner = d[:, 1:-1]
        low = (inner <= d[:, :-2]) & (inner < d[:, 2:]) & (inner < 0.6)
        # a period twice as long fits just as well: the shorter one is the note
        dip[:, 1:-1][low] = inner[low]
        dip += 0.05 * np.log2(np.maximum(tau, least) / least)
        dip[:, :least] = 9
        best = np.argpartition(dip, PICKS, axis=1)[:, :PICKS]
        r = np.arange(len(rows))[:, None]
        left, mid, right = d[r, best - 1], d[r, best], d[r, np.minimum(best + 1, lags - 1)]
        bend = left - 2 * mid + right
        shift = np.where(np.abs(bend) > 1e-9, 0.5 * (left - right) / np.where(bend, bend, 1), 0)
        lag[rows] = best + np.clip(shift, -0.5, 0.5)
        cost[rows] = dip[r, best]
    note = 69 + 12 * np.log2(RATE / np.maximum(lag, 1) / 440)
    return _path(note, cost, loud > gate), loud


def _path(note: Any, cost: Any, sounds: Any) -> Any:
    """The smoothest cheap way through the candidates. The last state is "nothing sung"."""
    n, k = note.shape
    none = np.where(sounds, 0.42, 0.0)
    cost = np.where(sounds[:, None], cost, cost + 1.0)
    score = np.append(cost[0], none[0])
    back = np.zeros((n, k + 1), np.int16)
    for i in range(1, n):
        move = np.minimum(1.2, 0.11 * np.abs(note[i][None, :] - note[i - 1][:, None]))
        into = score[:k, None] + move
        rest = score[k] + 0.1
        best = into.argmin(axis=0)
        value = into[best, np.arange(k)]
        fresh = rest < value
        back[i, :k] = np.where(fresh, k, best)
        out = score[:k].min() + 0.1
        back[i, k] = k if score[k] <= out else int(score[:k].argmin())
        score = np.append(np.where(fresh, rest, value) + cost[i], min(score[k], out) + none[i])
    at = int(score.argmin())
    line = np.full(n, np.nan)
    for i in range(n - 1, -1, -1):
        if at < k:
            line[i] = note[i, at]
        at = int(back[i, at])
    return line


def _runs(line: Any) -> list[tuple[int, int]]:
    """Stretches of singing without a break of 30 ms or more."""
    on = ~np.isnan(line)
    out: list[tuple[int, int]] = []
    for i in np.flatnonzero(on):
        if out and i - out[-1][1] < 3:
            out[-1] = (out[-1][0], int(i) + 1)
        else:
            out.append((int(i), int(i) + 1))
    return [(a, b) for a, b in out if b - a >= 6]


def _smooth(v: Any, width: int) -> Any:
    pad = width // 2
    p = np.pad(v, pad, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(p, width), axis=1)


def _settle(p: Any, scale: set[int] | None) -> list[tuple[int, int, int]]:
    """One stretch of pitch as (from, to, note): few notes, each close to what was sung."""
    lo, hi = int(np.floor(p.min())) - 1, int(np.ceil(p.max())) + 1
    notes = np.arange(lo, hi + 1)
    off = np.minimum(np.abs(p[:, None] - notes[None, :]), 1.6)
    if scale is not None:
        off = off + np.array([0.0 if m % 12 in scale else 0.22 for m in notes])[None, :]
    score, back = off[0].copy(), np.zeros(off.shape, np.int32)
    for i in range(1, len(p)):
        jump = int(score.argmin())
        change = score[jump] + 3.2 < score
        back[i] = np.where(change, jump, np.arange(len(notes)))
        score = np.where(change, score[jump] + 3.2, score) + off[i]
    at = int(score.argmin())
    path = np.zeros(len(p), int)
    for i in range(len(p) - 1, -1, -1):
        path[i] = notes[at]
        at = int(back[i, at])
    edges = [0, *(np.flatnonzero(np.diff(path)) + 1).tolist(), len(p)]
    return [(a, b, int(path[a])) for a, b in itertools.pairwise(edges)]


def _again(loud: Any) -> list[int]:
    """Where the same note is sung again: the voice dips and comes back ("da da")."""
    cuts, last = [], 0
    for i in range(7, len(loud) - 6):
        near = loud[max(0, i - 3) : i + 4]
        if loud[i] > near.min() or i - last < 8:
            continue
        before, after = loud[max(last, i - 22) : i].max(), loud[i + 1 : i + 23].max()
        if min(before, after) - loud[i] > 5.5:
            cuts.append(i)
            last = i
    return cuts


def nearest(pitch: float, scale: set[int]) -> int:
    """The note of a key that is nearest to what was sung; the lower of two as near."""
    here = round(pitch)
    return min(
        (n for n in range(here - 6, here + 7) if n % 12 in scale),
        key=lambda n: (round(abs(n - pitch), 2), n),
    )


def sung(line: Any, loud: Any, scale: set[int] | None = None, only: bool = False) -> list[Sung]:
    """The notes in a pitch line, rather those of `scale`. `only`: nothing but those."""
    voiced = ~np.isnan(line)
    if voiced.sum() < 8:
        return []
    turn = np.exp(2j * np.pi * line[voiced])  # how far the singer is from concert pitch
    tuning = float(np.angle(turn.mean()) / (2 * np.pi)) if abs(turn.mean()) > 0.15 else 0.0
    even = np.convolve(np.pad(loud, 1, mode="edge"), np.ones(3) / 3, "valid")
    out: list[Sung] = []
    for a, b in _runs(line):
        at = np.arange(a, b)
        ok = voiced[a:b]
        p = _smooth(np.interp(at, at[ok], line[a:b][ok]) - tuning, 7)
        parts = _settle(p, scale)
        if only and scale:
            parts = [(s, e, nearest(float(np.median(p[s:e])), scale)) for s, e, _ in parts]
        tidy: list[tuple[int, int, int]] = []
        for s, e, note in parts:  # a scoop up into a note belongs to that note
            if tidy and tidy[-1][1] - tidy[-1][0] < 8:
                s = tidy.pop()[0]
            if tidy and tidy[-1][2] == note:
                s = tidy.pop()[0]
            tidy.append((s, e, note))
        if len(tidy) > 1 and tidy[-1][1] - tidy[-1][0] < 8:  # and a fall at the end to the last
            s, e, _ = tidy.pop()
            tidy[-1] = (tidy[-1][0], e, tidy[-1][2])
        for s, e, note in tidy:
            cuts = [0, *_again(even[a + s : a + e]), e - s]
            for x, y in itertools.pairwise(cuts):
                on, off = a + s + x, a + s + y
                out.append(Sung(on * FRAME, off * FRAME, note, float(even[on:off].max())))
    top = max((n.loud for n in out), default=0.0)
    return [n for n in out if n.off - n.on >= 0.055 and n.loud > top - 26]


def key_of(text: str) -> tuple[int, str] | None:
    """A song's key ("A minor", "Am", "D dorian") as (root, scale); None when it has none."""
    from fruitylang.studio import genres

    try:
        root, scale = genres.parse_key(text)
    except ValueError:
        return None
    return root, scale or "major"


def _weights(notes: list[Sung], shift: int = 0) -> list[float]:
    out = [0.0] * 12
    for n in notes:
        out[(n.note + shift) % 12] += n.off - n.on
    return out


def _scale(root: int, name: str) -> set[int]:
    from fruitylang.studio import genres

    return {(root + d) % 12 for d in genres.SCALES[name]}


def _fit(notes: list[Sung], key: tuple[int, str], free: bool) -> int:
    """How far to move a tune so it is in the song's key. One sung over the song is at most a
    semitone out."""

    scale = _scale(*key)
    third = 4 if (key[0] + 4) % 12 in scale else 3
    home = {key[0], (key[0] + third) % 12, (key[0] + 7) % 12}

    def share(shift: int, of: set[int] = scale) -> float:
        w = _weights(notes, shift)
        return sum(v for pc, v in enumerate(w) if pc in of) / (sum(w) or 1)

    if share(0) >= (0.8 if free else 0.7):  # a few notes beside it: those go to the nearest
        return 0
    best = max(
        range(-6, 6) if free else (0, -1, 1),
        key=lambda t: share(t) + 0.3 * share(t, home) - 0.02 * abs(t),
    )
    # only a tune that is clearly in another key moves as a whole. One that is a bit off
    # everywhere stays where it was sung, and each note goes to the nearest of the key
    return best if share(best) >= 0.88 and share(best) > share(0) + 0.15 else 0


def _beat(start: Any, long: Any) -> int:
    """Steps to move a tune by so its first note and its long ones are on the beats: none if it
    was sung to the click, or near enough."""

    def on_beat(by: int) -> float:
        at = (start + by) % 4
        held = float((long * ((at == 0) + 0.5 * (at == 2))).sum() / long.sum())
        return held + 0.35 * float(at[0] == 0)

    return max((0, -1, 1, 2), key=lambda by: on_beat(by) + (0.3 if by == 0 else 0))


def _by_ear(ear: list[Any], line: Any, loud: Any) -> tuple[list[Sung], list[float]]:
    """The notes the studio ear heard, one at a time, and how high each was really sung."""
    rows = [[*r[:4], r[5]] for r in sorted(ear, key=lambda r: (r[0], -r[5])) if r[5] >= 0.3]
    one: list[Any] = []
    for r in rows:
        if one and r[0] - one[-1][0] < 0.06:  # two at once: a voice has one, the surer one
            if r[4] > one[-1][4]:
                one[-1] = r
            continue
        if one:
            one[-1][1] = min(one[-1][1], r[0])
        one.append(r)
    voiced = ~np.isnan(line)
    turn = np.exp(2j * np.pi * line[voiced])
    tuning = (
        float(np.angle(turn.mean()) / (2 * np.pi)) if len(turn) and abs(turn.mean()) > 0.15 else 0.0
    )
    out, high = [], []
    for r in one:
        a, b = int(r[0] / FRAME), max(int(r[0] / FRAME) + 2, int(r[1] / FRAME))
        here = line[a:b][~np.isnan(line[a:b])]
        if r[1] - r[0] < 0.055 or (len(here) < 0.3 * (b - a) and r[4] < 0.6):
            continue
        p = float(np.median(here)) - tuning if len(here) else float(r[2])
        high.append(p if abs(p - r[2]) < 0.8 else float(r[2]))
        level = loud[a:b]
        out.append(Sung(r[0], r[1], int(r[2]), float(level.max()) if len(level) else -40.0))
    return out, high


def again(
    studio: Any, data: bytes, was: Tune, pattern: str, channel: int,
    redo: Callable[[list[Any]], tuple[Tune, list[Any]]], step: float,
) -> None:  # fmt: skip
    """Where the studio ear is here it goes over a hum that was placed already, and puts right what
    the quick look got wrong; unless its notes were changed since."""
    from fruitylang.studio import precise

    pat = studio.project.pattern(pattern)
    if pat is None or not precise.here():
        return
    placed = [list(n) for n in pat.roll.get(str(channel), [])]

    def go() -> None:
        try:
            ear = precise.notes_of(load(data), RATE, drums=False)
            tune, notes = redo(ear)
            by = round((tune.zero - was.zero) / step)
            with studio.lock:
                song = studio.project.model_copy(deep=True)
                now = song.pattern(pattern)
                if now is None or [list(n) for n in now.roll.get(str(channel), [])] != placed:
                    return
                whole = now.bars * 16
                fresh = [(n[0] + by, min(n[1], whole - n[0] - by), int(n[2]), int(n[3]))
                         for n in notes if 0 <= n[0] + by < whole]  # fmt: skip
                had, new = ({(n[0], n[2]) for n in some} for some in (placed, fresh))
                fixed = max(len(had - new), len(new - had))
                if not fresh or len(fresh) < 0.5 * len(placed):
                    return
                if fixed:
                    now.roll[str(channel)] = fresh
                    studio.put(song.model_dump())
            studio.emit({"event": "hum", "pattern": pattern, "fixed": fixed})
        except Exception:
            log.exception("listening to a hum again")

    threading.Thread(target=go, name="fruity-hum", daemon=True).start()


def transcribe(
    x: Any,
    tempo: float,
    zero: float,
    *,
    free: bool = True,
    key: tuple[int, str] | None = None,
    middle: int = 67,
    ear: list[Any] | None = None,
) -> Tune:
    """`zero`: when a bar starts, in seconds of the recording. `free`: there was only a click, so
    `zero` is any beat, the tune starts where it was started and may move into the song's `key`.
    With a `key` every note is one of it; without, of the key the tune itself is in.
    `middle`: about where the instrument that will play it sounds best.
    `ear`: the notes as the studio ear heard them (precise.py), to go by instead."""
    line, loud = pitches(x)
    scale = _scale(*key) if key and not free else None
    found, high = (sung(line, loud, scale), []) if ear is None else _by_ear(ear, line, loud)
    if not found:
        raise ValueError(QUIET)
    own = key or analysis.find_key(_weights(found))
    moved = 0
    if own is not None:
        scale = _scale(*own)
        if key is not None:
            moved = _fit(found, key, free)
        near = {(pc - moved) % 12 for pc in scale}  # the same scale, where it was sung
        if ear is None:
            found = sung(line, loud, near, only=True) or found
        else:
            for n, p in zip(found, high, strict=True):
                n.note = nearest(p, near)
    centre = float(np.median([n.note + moved for n in found]))
    moved += 12 * round((middle - centre) / 12)

    step = 15 / tempo
    if free:  # the first note is the first beat, wherever the click was
        zero += round((found[0].on - zero) / (4 * step)) * 4 * step
    on = np.array([(n.on - zero) / step for n in found])
    long = np.array([min(4.0, (n.off - n.on) / step) for n in found])
    # singers come in late, all by about the same. One who didn't listen to the click is anywhere
    late = np.arange(-0.05, 0.111, 0.01) / step if not free else np.arange(-0.5, 0.5, 0.04)
    usual = 0.03 / step
    miss = [
        float((long * np.abs(on - d - np.round(on - d))).sum() / long.sum())
        + (0.05 * abs(d - usual) if free else 0.5 * abs(d - usual) * step)
        for d in late
    ]
    d = late[int(np.argmin(miss))]
    on = on - d
    end = np.array([(n.off - zero) / step for n in found]) - d

    start = np.round(on)
    if free:
        start += _beat(start, long)
        start -= 4 * np.floor(start[0] / 4)
    first = int(np.floor(start.min() / 16))
    begins = zero + (d + float(np.round(on[0]) - start[0]) + first * 16) * step
    top = max(n.loud for n in found)
    rows: list[list[float]] = []
    times: list[list[float]] = []
    for i, n in enumerate(found):
        at = float(start[i] - first * 16)
        if rows and at <= rows[-1][0]:
            if long[i] >= 0.7:  # quick notes: the next step is free
                at = rows[-1][0] + 1
            else:
                continue
        after = float(start[i + 1] - first * 16) if i + 1 < len(found) else 1e9
        size = max(1.0, float(np.round(end[i] - on[i])))
        if after > at and (at + size > after or after - (at + size) <= 1):
            size = after - at  # sung in one breath: no gaps between the notes
        note = n.note + moved
        rows.append([at, size, float(max(12, min(115, note))), _velocity(n.loud - top)])
        times.append([round(n.on, 3), round(n.off, 3)])
    for a, b in itertools.pairwise(rows):
        a[1] = max(1.0, min(a[1], b[0] - a[0]))
    whole = max(1, int(np.ceil(max(r[0] + r[1] for r in rows) / 16 - 0.13)))
    for r in rows:
        r[1] = min(r[1], max(1.0, whole * 16 - r[0]))
    rows, times = map(list, zip(*[(r, t) for r, t in zip(rows, times, strict=True)
                                  if r[0] < whole * 16], strict=True))  # fmt: skip
    name = f"{analysis.PITCHES[own[0]]} {own[1]}" if own else ""
    return Tune(rows, times, 0 if free else first, whole, name, moved, float(begins))


def _velocity(db: float) -> float:
    return float(max(62, min(118, round(114 + db * 2.4))))
