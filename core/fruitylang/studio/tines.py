"""A real kalimba, heard through the microphone and written down as notes (the Listen button of
Kimbala, web/kimbala.js).

A tine is easy to find in time and easy to mistake in pitch: the thumb makes a short bright knock,
then the fundamental rings for seconds under everything plucked after it, and a tine's first
overtones sit about 5.4 and 6.3 times above it instead of on whole numbers. So every pluck is found
by its knock, and its notes by what is *new* in the sound after it: what rang on from before is
taken away first, then whatever a stronger lower note explains as its own overtone.
"""

# pyright: basic
from __future__ import annotations

from itertools import pairwise
from typing import Any

import numpy as np

RATE = 11025
SIZE = 4096  # a spectrum: zero-padded, read between its bins
LOW, HIGH = 50, 96  # D3 (a bass kalimba) to C7
MOST = 5 * 60  # seconds in one go
THUMBS = 3  # notes in one pluck
OVERTONES = ((2.0, 0.55), (3.0, 0.5), (4.0, 0.45), (5.4, 0.6), (6.27, 0.6), (5.0, 0.4), (6.0, 0.4))


def _down(x: Any, rate: float) -> Any:
    """To RATE, with what is above its half taken out first."""
    n = round(len(x) * RATE / rate)
    if n < 2 or rate == RATE:
        return x
    spec = np.fft.rfft(x)
    keep = np.arange(len(spec)) * rate / len(x) < RATE * 0.47
    y = np.fft.irfft(spec * keep, len(x))
    return np.interp(np.arange(n) * rate / RATE, np.arange(len(y)), y)


def plucks(x: Any, rate: float) -> list[float]:
    """When something was plucked, in seconds: each jump in how bright and how loud it is."""
    size, hop = 512, max(1, int(rate * 0.005))
    size = max(256, int(2 ** round(np.log2(rate * 0.023))))
    n = (len(x) - size) // hop
    if n < 8:
        return []
    win = np.hanning(size)
    hz = np.fft.rfftfreq(size, 1 / rate)
    band = (hz > 180) & (hz < 9000)
    flux = np.zeros(n)
    last: Any = None
    for a in range(0, n, 1024):
        at = np.arange(a, min(n, a + 1024))[:, None] * hop + np.arange(size)[None, :]
        mag = np.log1p(300 * np.abs(np.fft.rfft(x[at] * win, axis=1))[:, band])
        before = np.vstack([mag[:1] if last is None else last, mag[:-1]])
        flux[a : a + len(mag)] = np.maximum(0, mag - before).mean(axis=1)
        last = mag[-1:]
    level = np.convolve(flux, np.ones(61) / 61, "same")
    floor = float(np.median(flux))
    need = np.maximum(level * 1.7, floor + 0.12 * (float(np.percentile(flux, 99.5)) - floor))
    near = 9  # 45 ms: two thumbs together are one pluck
    out: list[float] = []
    for i in range(1, n - 1):
        if flux[i] < need[i] or flux[i] < flux[max(0, i - near) : i + near + 1].max():
            continue
        if not out or i * hop / rate - out[-1] > 0.045:
            out.append((i * hop + size * 0.5) / rate)
    return out


def _spectrum(y: Any, a: float, b: float) -> Any:
    i, j = max(0, int(a * RATE)), min(len(y), int(b * RATE))
    if j - i < 64:
        return np.zeros(SIZE // 2 + 1)
    w = np.hanning(j - i)
    return np.abs(np.fft.rfft(y[i:j] * w, SIZE)) / w.sum() * 2


def _peak(spec: Any, hz: float, cents: float = 60) -> tuple[float, float]:
    """The strongest point near a pitch: how strong, and its exact pitch."""
    step = RATE / SIZE
    a, b = int(hz * 2 ** (-cents / 1200) / step), int(hz * 2 ** (cents / 1200) / step) + 2
    i = a + int(np.argmax(spec[a:b]))
    if not 0 < i < len(spec) - 1 or spec[i] < spec[i - 1] or spec[i] < spec[i + 1]:
        return 0.0, hz
    left, m, r = (float(np.log(spec[k] + 1e-9)) for k in (i - 1, i, i + 1))
    off = 0.5 * (left - r) / (left - 2 * m + r) if abs(left - 2 * m + r) > 1e-9 else 0.0
    return float(np.exp(m - 0.25 * (left - r) * off)), (i + off) * step


def beat(times: list[float], step: float) -> float:
    """How long a sixteenth of the player's own beat is, looked for near the song's `step`."""
    at = np.array(times) - (times[0] if times else 0)
    if len(at) < 4:
        return step
    best, least = step, 9.0
    for by in np.geomspace(0.71, 1.41, 281):
        off = at / (step * by)
        # eighths count for more than sixteenths: any fast enough grid fits everything
        miss = (
            np.abs(off - np.round(off)).mean() + 0.35 * np.abs(off / 2 - np.round(off / 2)).mean()
        )
        miss += 0.05 * abs(np.log2(by))
        if miss < least:
            best, least = step * float(by), float(miss)
    return best


def listen(sound: Any, rate: float) -> dict[str, Any]:
    """{"notes": [[start, length, note, velocity]] in seconds, "cents": how it is tuned}."""
    # nothing louder than a quiet room: not a kalimba
    x = np.nan_to_num(np.asarray(sound, np.float64))[: int(MOST * rate)]
    if len(x) < rate * 0.15 or np.abs(x).max() < 0.004:
        return {"notes": [], "cents": 0}
    x = x - x.mean()
    y = _down(x, rate)
    times, end = plucks(x, rate), len(y) / RATE
    found: list[list[float]] = []  # start, Hz, how strong
    for t, then in pairwise([*times, end]):
        stop = min(end, max(t + 0.09, min(then - 0.008, t + 0.26)))
        new, old = _spectrum(y, t + 0.012, stop), _spectrum(y, t - 0.13, t - 0.012)
        rows = []
        for note in range(LOW, HIGH + 1):
            strong, hz = _peak(new, 440 * 2 ** ((note - 69) / 12))
            was = _peak(old, hz, 40)[0]
            if strong > 0.0012 and strong > was * 1.5:
                rows.append((strong - was * 0.8, hz, strong))
        rows.sort(reverse=True)
        some: list[tuple[float, float]] = []
        for gain, hz, _ in rows:
            if len(some) == THUMBS or gain < rows[0][0] * 0.16:
                break
            if any(abs(1200 * np.log2(hz / q)) < 130 for _, q in some):
                continue  # the skirt of a note that is already there
            if any(
                gain < g * most and abs(1200 * np.log2(hz / (q * by))) < 75
                for g, q in some
                for by, most in OVERTONES
            ):
                continue
            some.append((gain, hz))
        # an overtone louder than its tine: a small kalimba heard from far away
        for gain, hz in list(some):
            if any(q < hz and abs(1200 * np.log2(hz / (q * by))) < 60 and g > gain * 0.5
                   for g, q in some for by in (5.4, 6.27)):  # fmt: skip
                some.remove((gain, hz))
        found += [[t, hz, gain] for gain, hz in some]
    if not found:
        return {"notes": [], "cents": 0}
    # the whole instrument can be tuned a little high or low: its notes are read around that
    pitch = np.array([69 + 12 * np.log2(f[1] / 440) for f in found])
    turn = np.exp(2j * np.pi * pitch) @ np.sqrt(np.array([f[2] for f in found]))
    tuned = float(np.angle(turn) / (2 * np.pi))
    top = max(f[2] for f in found)
    notes: list[list[float]] = []
    lately: dict[int, float] = {}
    for i, (t, hz, gain) in enumerate(found):
        note = round(pitch[i] - tuned)
        if gain < top * 0.025 or t - lately.get(note, -9.0) < 0.095:
            continue  # a rattle, or a buzzer shaking the same tine
        again = [f[0] for f in found[i + 1 :] if f[0] > t + 0.03 and abs(np.log2(f[1] / hz)) < 0.04]
        last = min([end, t + 4.0, *again[:1]])
        first, at = max(gain, 1e-6), t + 0.15
        while at < last:  # till it has faded to a tenth
            if _peak(_spectrum(y, at, at + 0.12), hz, 40)[0] < first * 0.1:
                break
            at += 0.06
        if at - t < 0.32 and any(abs(o[0] - t) < 0.12 and 4.7 < hz / o[1] < 6.7 for o in found):
            continue  # gone at once, five or six times above another: that one's first overtone
        lately[note] = t
        vel = int(np.clip(round(112 + 14 * np.log2(max(gain / top, 1e-3))), 38, 120))
        notes.append([round(t, 4), round(max(0.08, min(at, last) - t), 4), note, vel])
    return {"notes": notes, "cents": round(100 * tuned)}
