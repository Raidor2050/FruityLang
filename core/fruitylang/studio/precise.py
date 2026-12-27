"""The studio ear: every note of a recording, as exactly as an open model can hear it today.

Two networks of dettato (KobiMusic, Apache-2.0, https://github.com/kobimusic/dettato), its
transcriber and its drum-kit model, turned into ONNX files for the engine that is already here
(ort.py). What goes in and what is made of what comes out is worked out here with numpy, after
dettato's own code. They are an update of their own, fetched once when they are asked for.

They look at eight seconds at a time, a little overlapping, and what two looks say of the same
moment is averaged. That is much more work than detect.py's quick ear, which keeps up with anything:
this one goes over what was heard afterwards, or a few seconds behind where the computer is fast
enough.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import logging
import math
import os
import shutil
import threading
import time
import zipfile
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from fruitylang.paths import fruity_home
from fruitylang.studio import detect, hearing, ort

log = logging.getLogger("fruitylang.precise")

MODEL = "notes-1"
SOURCE = f"https://github.com/Raidor2050/FruityLang/releases/download/v0.36.0/{MODEL}.zip"
SUM = "2aa17eeeb66d1792bae14eef7ef2b8a02fb171503a4cfc46d9ae02d0ceb53c85"  # sha256 of the zip
SIZE = 29_029_492  # its bytes
FILES = ("notes.onnx", "drums.onnx")

SR, HOP, KEYS, LOW = 16000, 160, 88, 21
WIN, STEP = 8 * SR, 7 * SR
FRAMES, FPS = 400, 50  # what comes out of a look, and how many a second
FLOOR = 1e-5
HARMONICS = (0.5, 1, 2, 3, 4, 5, 6, 7)
STRUCK, STRUCK2, ENDS, SOUNDS, QUIET, APART = 0.25, 0.3, 0.3, 0.4, 2, 3  # dettato's own settings
HIT = 0.5
KICKS, SNARES = {35, 36}, {37, 38, 39, 40}
TOMS, CYMBALS = {41, 43, 45, 47, 48, 50}, {49, 51, 52, 53, 55, 57, 59}
Row = list[Any]


def folder() -> Path:
    return fruity_home() / "hearing" / MODEL


def here() -> bool:
    return ort.dll() is not None and all((folder() / f).is_file() for f in FILES)


class Fetch(hearing.Fetch):
    """Its one download."""

    def _get(self, tell: Callable[[float], None]) -> None:
        into = folder()
        into.parent.mkdir(parents=True, exist_ok=True)
        part = into.with_suffix(".part")

        def far(done: float) -> None:
            self.part = done
            tell(done)

        try:
            hearing.grab(SOURCE, SIZE, SUM, part, far)
            fresh = into.with_suffix(".new")
            shutil.rmtree(fresh, ignore_errors=True)
            fresh.mkdir()
            with zipfile.ZipFile(part) as z:
                for name in (*FILES, "ABOUT.txt"):  # only what is known, by name
                    (fresh / name).write_bytes(z.read(name))
            shutil.rmtree(into, ignore_errors=True)
            fresh.rename(into)
        finally:
            with contextlib.suppress(OSError):
                part.unlink()


fetch = Fetch()


def state() -> dict[str, Any]:
    return {"here": here(), "able": ort.dll() is not None, "size": SIZE,
            "busy": fetch.busy, "part": fetch.part, "why": fetch.why}  # fmt: skip


def get() -> dict[str, Any]:
    if not here():
        fetch.start(lambda ok: None, lambda part: None)
    return state()


# ── the picture ──────────────────────────────────────────────────────────


def rate(x: Any, was: int, to: int) -> Any:
    """The same sound at another rate, exactly as far as the lower one goes."""
    if was == to:
        return np.asarray(x, np.float32)
    n = round(len(x) * to / was)
    spec = np.fft.rfft(x)
    out = np.zeros(n // 2 + 1, complex)
    k = min(len(spec), len(out))
    out[:k] = spec[:k]
    return (np.fft.irfft(out, n) * (n / len(x))).astype(np.float32)


def _bank(bins: int, size: int, low: float) -> Any:
    f = np.linspace(0, SR / 2, size // 2 + 1)
    out = np.zeros((bins, len(f)), np.float32)
    for i in range(bins):
        c = low * 2 ** (i / 36)
        wide = max(c * 2 ** (1 / 36) - c * 2 ** (-1 / 36), 2 * SR / size)
        lo = c - wide / 2
        v = np.maximum(0, np.minimum((f - lo) / (wide / 2), (c + wide / 2 - f) / (wide / 2)))
        if v.sum() > 0:
            out[i] = v / v.sum()
    return out


@cache
def _banks() -> tuple[Any, Any, list[int]]:
    shifts = [round(36 * math.log2(h)) for h in HARMONICS]
    low, high = min(shifts), max(shifts)
    long = _bank(288 + high - low, 2048, 27.5 * 2 ** (low / 36))
    return long, _bank(288, 512, 27.5), [s - low for s in shifts]


def _power(x: Any, size: int, hop: int, many: int) -> Any:
    """(columns, frequencies), each column centred on its moment."""
    pad = np.pad(x, (size // 2, size // 2 + hop))
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(size) / size)
    at = np.arange(many)[:, None] * hop + np.arange(size)
    out = np.empty((many, size // 2 + 1), np.float32)
    for i in range(0, many, 128):
        s = np.fft.rfft(pad[at[i : i + 128]] * w, axis=1)
        out[i : i + 128] = s.real**2 + s.imag**2
    return out


def picture(x: Any) -> Any:
    """Eight seconds at 16 kHz as the network wants them: (1, 9, 800, 288)."""
    long, short, shifts = _banks()
    many = len(x) // HOP
    lf = np.log(_power(x, 2048, HOP, many) @ long.T + FLOOR)
    some = [lf[:, s : s + 288] for s in shifts]
    some.append(np.log(_power(x, 512, HOP, many) @ short.T + FLOOR))
    return np.stack(some)[None].astype(np.float32)


@cache
def _mels(sr: int, size: int, n: int, lo: float, hi: float) -> Any:
    f = np.linspace(0, sr / 2, size // 2 + 1)
    a, b = (2595 * math.log10(1 + v / 700) for v in (lo, hi))
    p = 700 * (10 ** (np.linspace(a, b, n + 2) / 2595) - 1)
    up = (f - p[:-2, None]) / np.maximum(p[1:-1] - p[:-2], 1e-9)[:, None]
    down = (p[2:, None] - f) / np.maximum(p[2:] - p[1:-1], 1e-9)[:, None]
    bank = np.maximum(0, np.minimum(up, down)) * (2 / (p[2:] - p[:-2]))[:, None]
    return bank.astype(np.float32)


def drum_picture(x: Any) -> Any:
    """Sound at 44.1 kHz as the drum network wants it: (1, columns, 160), a hundred a second."""
    x = x * (10 ** (-18 / 20) / (float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) + 1e-9))
    y = rate(x, 44100, SR)
    many = min(len(y) // 160, len(x) // 441) // 8 * 8
    lo = np.log(_power(y, 512, 160, many) @ _mels(SR, 512, 128, 20, 7800).T + FLOOR)
    hi = np.log(_power(x, 1411, 441, many) @ _mels(44100, 1411, 32, 7800, 20000).T + FLOOR)
    return np.concatenate([lo, hi], 1)[None].astype(np.float32)


# ── the notes ────────────────────────────────────────────────────────────


def _peaks(p: Any, least: float) -> Any:
    edge = np.full((1, p.shape[1]), -1.0)
    return (p >= least) & (p > np.vstack([edge, p[:-1]])) & (p >= np.vstack([p[1:], edge]))


def _between(p: Any, t: Any, k: Any) -> float:
    """Where the top lies, up to half a frame before or after."""
    c = p[t, k]
    a = p[t - 1, k] if t else c
    b = p[t + 1, k] if t + 1 < len(p) else c
    den = 2 * (c - min(a, b))
    return float(np.clip((b - a) / den, -0.5, 0.5)) if den > 1e-6 else 0.0


def decode(on: Any, sound: Any, off: Any, least: float) -> list[tuple[float, float, int, float]]:
    """One voice's three pictures -> (start s, end s, pitch, how sure)."""
    n = len(on)
    starts, ends = _peaks(on, least), _peaks(off, ENDS)
    low = sound < SOUNDS
    gone = low.copy()
    for k in range(1, QUIET):
        gone[: n - k] &= low[k:]
    out = []
    for key in np.nonzero(starts.any(axis=0))[0]:
        at = np.nonzero(starts[:, key])[0]
        keep = np.ones(len(at), bool)
        for i in np.argsort(-on[at, key]):
            if keep[i]:
                near = np.abs(at - at[i]) <= APART
                near[i] = False
                keep &= ~near
        at = at[keep]
        stops, quiet = np.nonzero(ends[:, key])[0], np.nonzero(gone[:, key])[0]
        for i, t in enumerate(at):
            a = t + _between(on, t, key)
            then = at[i + 1] if i + 1 < len(at) else n
            j = np.searchsorted(quiet, t + 1)
            hush = quiet[j] if j < len(quiet) else n
            j = np.searchsorted(stops, t + 2)
            stop = stops[j] if j < len(stops) else n
            if stop < n and stop <= min(hush, then):
                b = stop + _between(off, stop, key)
            elif hush <= then:
                b = hush - 0.5
            else:
                b = then + (_between(on, then, key) if then < n else 0)
            out.append((a / FPS, max(b, a + 1) / FPS, LOW + int(key), float(on[t, key])))
    return out


class Studio:
    """Both networks, loaded. Not for more than one thread at a time."""

    def __init__(self, at: Path | None = None) -> None:
        at = at or folder()
        n = max(1, min(8, (os.cpu_count() or 4) - 1))
        self.notes = ort.Model(at / "notes.onnx", n, 99)
        self.drums = ort.Model(at / "drums.onnx", max(1, n // 2), 99)
        self.took = 0.0  # seconds that the last look took

    def look(self, x: Any) -> Any:
        """Eight seconds at 16 kHz -> (six pictures, 400 frames, 88 keys)."""
        began = time.monotonic()
        got = self.notes.run(picture(x), b"x", b"p", (6, FRAMES, KEYS))
        self.took = time.monotonic() - began
        return got

    def hits(self, x: Any) -> list[Row]:
        """The drums in a sound at 44.1 kHz, in seconds of it."""
        p = drum_picture(x)
        hit = self.drums.run(p, b"x", b"hit", (p.shape[1] // 2, 61))
        out: list[Row] = []
        last = np.full(61, -10)
        before, after = np.vstack([hit[:1], hit[:-1]]), np.vstack([hit[1:], hit[-1:]])
        for t, k in np.argwhere((hit >= HIT) & (hit >= before) & (hit >= after)):
            if t - last[k] < 3:
                continue
            last[k] = t
            key = int(k) + 27
            vel = int(np.clip(52 + 62 * float(hit[t, k]), 40, 120))
            at = round(float(t) / FPS, 3)
            out.append([at, round(at + 0.08, 3), key, vel, "drums", round(float(hit[t, k]), 2)])
        return out


class Over:
    """Goes over sound as it comes in, look by look: `more` says what is settled by now."""

    def __init__(self, studio: Studio | None) -> None:
        self.studio: Any = studio
        self.sum = np.zeros((6, 0, KEYS), np.float32)
        self.weight = np.zeros(0, np.float32)
        self.first = 0  # the frame both begin with
        self.next = -SR  # the sample the next look begins at
        self.w = np.hanning(FRAMES + 2)[1:-1].astype(np.float32)

    def ready(self, many: int) -> bool:
        return self.next <= many - WIN

    def look(self, cut: Any, say: bool = True) -> list[Row]:
        """The next look, at the eight seconds from sample `next` on. The notes around it."""
        a = self.next
        quiet = float(np.abs(cut).max(initial=0)) < 0.002  # nothing to hear, no work
        got = np.zeros((6, FRAMES, KEYS), np.float32) if quiet else self.studio.look(cut)
        at = a * FPS // SR - self.first
        need = at + FRAMES - len(self.weight)
        if need > 0:
            self.sum = np.concatenate([self.sum, np.zeros((6, need, KEYS), np.float32)], 1)
            self.weight = np.concatenate([self.weight, np.zeros(need, np.float32)])
        i = max(0, -at)
        self.sum[:, at + i : at + FRAMES] += got[:, i:] * self.w[i:, None]
        self.weight[at + i : at + FRAMES] += self.w[i:]
        self.next += STEP
        until = (a + WIN) / SR
        if not say:
            return []
        return detect.parts(self.rows(until, max(0.0, until - 14)))

    def rows(self, seconds: float, since: float = 0) -> list[Row]:
        """The notes from `since` on, with how sure it is of each, in seconds."""
        n = min(len(self.weight), int(seconds * FPS) + 1)
        m = max(0, int(since * FPS))
        p = self.sum[:, m:n] / np.maximum(self.weight[m:n, None], 1e-6)
        some = decode(p[0], p[1], p[2], STRUCK) + decode(p[3], p[4], p[5], STRUCK2)
        some.sort()
        out: list[Row] = []
        for a, b, pitch, sure in some:
            if a + m / FPS < seconds - 0.03:
                vel = int(np.clip(58 + 52 * sure, 40, 115))
                b = min(b + m / FPS, seconds)
                out.append([round(a + m / FPS, 3), round(b, 3), pitch, vel, "", round(sure, 2)])
        return out


_lock = threading.Lock()
_loaded: list[Studio] = []


@contextlib.contextmanager
def studio() -> Any:
    """The networks, one user at a time; they stay for the next one."""
    with _lock:
        if not _loaded:
            _loaded.append(Studio())
        yield _loaded[0]


def let_go() -> None:
    """Gives their memory back."""
    with _lock:
        _loaded.clear()


def loudness(x: Any, rows: list[Row]) -> None:
    """How hard each note was played, by how loud its tone is where it begins (`x` at 16 kHz)."""
    if not rows:
        return
    pad = np.pad(x, (512, 4096))
    w = np.hanning(2048)
    got = []
    for r in rows:
        cut = pad[int(r[0] * SR) + 512 :][:2048] * w
        f = 440 * 2 ** ((r[2] - 69) / 12) * 2048 / SR
        s = np.abs(np.fft.rfft(cut))
        got.append(max(float(s[max(1, round(f * h) - 1) : round(f * h) + 2].max(initial=0))
                       for h in (1, 2) if f * h < 1000))  # fmt: skip
    db = 20 * np.log10(np.maximum(got, 1e-6))
    top = float(np.percentile(db, 95))
    for r, d in zip(rows, db, strict=True):
        r[3] = int(np.clip(108 + 1.6 * (d - top), 38, 120))


def notes_of(
    x: Any, was: int, tell: Callable[[float], None] = lambda _: None,
    stop: threading.Event | None = None, drums: bool = True,
) -> list[Row]:  # fmt: skip
    """The notes of a recording, one or two channels at any rate, sorted, with their parts."""
    one = np.asarray(x, np.float32)
    one = one.mean(axis=1) if one.ndim == 2 else one
    low = rate(one, was, SR)
    long = len(low) / SR
    with studio() as s:
        over = Over(s)
        # evenly over it, with a quarter to a second of silence around: no more than it needs
        looks = math.ceil(max(0, len(low) + SR // 2 - WIN) / STEP) + 1
        edge = min(SR, ((looks - 1) * STEP + WIN - len(low)) // 2)
        span = max(0, len(low) + 2 * edge - WIN)
        for i in range(looks):
            if stop is not None and stop.is_set():
                return []
            over.next = a = (round(span * i / max(1, looks - 1)) - edge) // 320 * 320  # on a frame
            cut = low[max(0, a) : a + WIN]
            over.look(np.pad(cut, (max(0, -a), WIN - len(cut) - max(0, -a))), False)
            tell(min(0.95, (i + 1) / looks))
        rows = over.rows(long)
        hits = s.hits(rate(one, was, 44100)) if drums and was >= 40000 and long > 0.5 else []
    loudness(low, rows)
    tell(1.0)
    return sorted(detect.parts(rows) + hits, key=lambda r: (r[0], r[2]))
