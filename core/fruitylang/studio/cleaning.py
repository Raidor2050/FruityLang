"""Quieter rooms in recordings, and what a microphone sounds like when nothing is wrong with it.

`clean` learns the room (hiss, a fan, hum from the mains) from the quietest moments of a take and
turns that down between and under the sound, never more than about 15 dB, so a voice keeps its air
and nothing starts to warble. Rumble below what a voice or an instrument holds goes too. A take that
never falls quiet has no room to learn from: then only the rumble goes. `look` says in plain words
what is wrong with a few seconds of a microphone.
"""
# pyright: basic
# ruff: noqa: E501 -- sentences for people

from __future__ import annotations

import math
from typing import Any

import numpy as np

SIZE, HOP = 2048, 512
MOST = 15.0  # dB the room is turned down
RUMBLE = 45.0  # Hz: everything below it goes


def _frames(x: Any) -> Any:
    pad = np.pad(x, (SIZE, SIZE + (-len(x)) % HOP))
    many = 1 + (len(pad) - SIZE) // HOP
    at = np.arange(SIZE)[None, :] + HOP * np.arange(many)[:, None]
    return np.fft.rfft(pad[at] * _window(), axis=1)


def _window() -> Any:
    return np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(SIZE) / SIZE)).astype(np.float32)


def _joined(spec: Any, long: int) -> Any:
    y = np.zeros(HOP * (len(spec) - 1) + SIZE)
    parts = np.fft.irfft(spec, SIZE, axis=1) * _window()
    for i, p in enumerate(parts):
        y[i * HOP : i * HOP + SIZE] += p
    return y[SIZE : SIZE + long] / (SIZE / HOP / 2)


def _loud(x: Any, rate: int) -> Any:
    """How loud each fiftieth of a second is, in dB."""
    hop = max(1, rate // 50)
    n = len(x) // hop
    return 10 * np.log10((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-14)


def _smooth(a: Any, across: int, along: int) -> Any:
    for axis, w in ((1, across), (0, along)):
        if w > 1:
            c = np.cumsum(np.pad(a, [(w // 2 + 1, w // 2) if i == axis else (0, 0) for i in (0, 1)], "edge"), axis)  # fmt: skip
            a = (np.take(c, range(w, c.shape[axis]), axis) - np.take(c, range(c.shape[axis] - w), axis)) / w  # fmt: skip
    return a


def room(power: Any) -> Any | None:
    """The room's own spectrum, from the frames where nothing else sounds; None: it never is quiet."""
    loud = 10 * np.log10(power.sum(axis=1) + 1e-14)
    real = loud > -120  # a switched-off microphone gives no room
    if real.sum() < 12:
        return None
    low, top = np.percentile(loud[real], 8), np.percentile(loud[real], 95)
    quiet = real & (loud <= low + 3)
    if top - low < 12 or quiet.sum() < 8:
        return None
    return power[quiet].mean(axis=0)


def clean(x: Any, rate: int, most: float = MOST, low: float = RUMBLE) -> tuple[Any, float]:
    """The take without its room, and how many dB quieter the room is now. `most`: how far
    the room goes down, 0 leaves it; `low`: what is below that many Hz goes. Long ones go in pieces
    that fade into each other, so an hour takes no more memory than a minute."""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < rate // 4 or not np.abs(x).max(initial=0):
        return x.astype(np.float32), 0.0
    size, over = rate * 40, rate // 2
    if len(x) <= size * 3 // 2:
        return _clean(x, rate, most, low)
    out, at, less = np.zeros(len(x), dtype=np.float32), 0, []
    while at < len(x):
        end = len(x) if len(x) - at < size * 3 // 2 else at + size + over
        y, d = _clean(x[at:end], rate, most, low)
        if at:
            y[:over] *= np.linspace(0, 1, over, dtype=np.float32)
        if end < len(x):
            y[-over:] *= np.linspace(1, 0, over, dtype=np.float32)
        out[at:end] += y
        less.append(d)
        at = end if end == len(x) else end - over
    return out, float(np.median(less))


def _clean(x: Any, rate: int, most: float, low: float) -> tuple[Any, float]:
    spec = _frames(x)
    hz = np.fft.rfftfreq(SIZE, 1 / rate)
    keep = 1 / np.sqrt(1 + (max(low, 1e-6) / np.maximum(hz, 1e-3)) ** 8)
    power = np.abs(spec) ** 2
    inner = power[4:-4] if len(power) > 24 else power
    noise = room(inner[:, hz > RUMBLE]) if most > 0 else None
    if noise is not None:
        whole = np.zeros(len(hz))
        whole[hz > RUMBLE] = noise
        whole = _smooth(whole[None, :], 3, 1)[0] + 1e-16
        over = _smooth(power, 3, 3) / whole  # 1: as loud as the room is
        want = np.clip((over - 2.2) / np.maximum(over, 1e-9) * 1.35, 0, 1) ** 0.75
        want = _smooth(want, 5, 1)
        for i in range(1, len(want)):  # opens at once, and closes over about a tenth of a second
            want[i] = np.maximum(want[i], want[i - 1] * 0.86)
        want[:-1] = np.maximum(want[:-1], want[1:] * 0.8)  # a little before each beginning
        floor = 10 ** (-most / 20)
        spec = spec * (floor + (1 - floor) * want)
    y = _joined(spec * keep, len(x))
    was, now = (np.percentile(_loud(v, rate), 8) for v in (x, y))
    return y.astype(np.float32), float(max(0.0, was - now)) if noise is not None else 0.0


def holes(x: Any, rate: int) -> int:
    """Places where the sound is missing altogether, in the middle of it."""
    off = np.concatenate([[0], (np.asarray(x) == 0).astype(int), [0]])
    edge = np.flatnonzero(np.diff(off))
    runs = [(a, b) for a, b in zip(edge[::2], edge[1::2], strict=True) if b - a >= 32]
    return sum(
        1 for a, b in runs
        if a > 64 and b < len(x) - 64 and b - a < rate // 4 and max(np.abs(x[a - 32 : a]).max(), np.abs(x[b : b + 32]).max()) > 1e-4
    )  # fmt: skip


def look(x: Any, rate: int) -> dict[str, Any]:
    """{"ok", "say", "tips", "floor", "peak", "hum"}: a few seconds of a microphone, with a pause and
    some talking in them."""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < rate:
        raise ValueError("That was too short to check")
    top = float(np.abs(x).max(initial=0))
    if top < 3e-4:
        return {"ok": False, "say": "Nothing comes in", "floor": -120.0, "peak": -120.0, "hum": 0,
                "tips": ["Is it the right microphone, plugged in and not muted? Some have a switch of their own"]}  # fmt: skip
    loud = _loud(x - x.mean(), rate)
    floor, voice = float(np.percentile(loud, 8)), float(np.percentile(loud, 95))
    tips: list[str] = []
    many = holes(x, rate)
    if many > 2:
        tips.append(f"{many} short gaps in the sound: the computer is too busy, or the USB port is. Close other programs, or try another port")  # fmt: skip
    if (np.abs(x) > 0.985).sum() > 8:
        tips.append("It's too loud and distorts: turn the microphone down in Windows, or on itself")
    hum = _hum(x, rate, loud)
    if hum:
        tips.append(f"A {hum} Hz hum from the mains: try another USB port or cable, away from chargers and power supplies")  # fmt: skip
    if voice - floor < 12:
        tips.append(
            "Hardly any difference between talking and the pause. Talk louder, or come closer"
        )
    elif floor > -48:
        tips.append("The room is loud: a fan, the computer or an open window. Come closer to the microphone and turn it down a little")  # fmt: skip
    elif voice < -42:
        tips.append("It's very quiet: come closer, or turn the microphone up in Windows")
    say = "It sounds good" if not tips else "It works, but it could be cleaner"
    return {"ok": not tips, "say": say, "tips": tips[:3], "floor": round(floor, 1),
            "peak": round(20 * math.log10(top), 1), "hum": hum}  # fmt: skip


def _hum(x: Any, rate: int, loud: Any) -> int:
    """50 or 60 when the mains can be heard in the quiet parts, else 0."""
    hop = max(1, rate // 50)
    size = min(len(x), rate)
    cum = np.convolve(10 ** (loud / 10), np.ones(max(1, size // hop)), "valid")
    at = int(np.argmin(cum)) * hop
    s = x[at : at + size]
    p = np.abs(np.fft.rfft(s * np.hanning(len(s)), rate * 2)) ** 2  # half a Hz a step
    best, found = 0.0, 0
    for mains in (50, 60):
        got = 0.0
        for k in (1, 2, 3, 4, 5):
            c = mains * k * 2
            near = p[c - 3 : c + 4].max()
            beside = np.median(np.concatenate([p[c - 24 : c - 8], p[c + 8 : c + 24]])) + 1e-20
            got += max(0.0, 10 * math.log10(near / beside) - 14)
        if got > best:
            best, found = got, mains
    strong = 10 * math.log10(sum(p[found * k * 2 - 3 : found * k * 2 + 4].sum() for k in (1, 2, 3, 4, 5)) / (p[40:].sum() + 1e-20) + 1e-20) if found else -99  # fmt: skip
    return found if best > 24 and strong > -8 and loud.min() > -80 else 0
