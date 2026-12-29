"""The chords in a recording, bar by bar, when it is known where its bars are.

The sound is taken apart into notes: each has its overtones, so what is there is the few notes whose
overtones together make the spectrum (non-negative least squares). What a bar's notes add up to is
then held against every kind of chord, the lowest of them saying which one it stands on.
"""

from __future__ import annotations

from typing import Any

import numpy as np

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
LOW, HIGH, FINE = 28, 96, 3  # E1 to C7 as notes, three spots to a half tone
KINDS: dict[str, tuple[tuple[int, ...], float]] = {  # its notes; how unusual it is
    "": ((0, 4, 7), 0.0), "m": ((0, 3, 7), 0.0), "maj7": ((0, 4, 7, 11), 0.03),
    "m7": ((0, 3, 7, 10), 0.03), "7": ((0, 4, 7, 10), 0.05), "sus2": ((0, 2, 7), 0.06),
    "sus4": ((0, 5, 7), 0.06), "dim": ((0, 3, 6), 0.06), "m7b5": ((0, 3, 6, 10), 0.07),
}  # fmt: skip
SIZE = 8192


def _notes() -> Any:
    """What each note looks like in the spectrum."""
    spots = np.arange((HIGH + 12 - LOW) * FINE) / FINE + LOW
    out = np.zeros((HIGH - LOW, len(spots)), np.float32)
    for n in range(LOW, HIGH):
        for k in range(1, 9):
            at = n + 12 * np.log2(k)
            out[n - LOW] += 0.72 ** (k - 1) * np.exp(-0.5 * ((spots - at) / 0.33) ** 2)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def notes(x: Any, rate: int, step: float, first: float, count: int) -> Any:
    """How strong each note is in each of `count` stretches of `step` seconds."""
    if rate > 30000:  # nothing above matters here
        x = x[: len(x) // 2 * 2].reshape(-1, 2).mean(axis=1)
        rate //= 2
    hop, win = SIZE // 4, np.hanning(SIZE).astype(np.float32)
    x = np.pad(x, (SIZE // 2, SIZE))
    frames = 1 + (len(x) - SIZE) // hop
    mag = np.stack([np.abs(np.fft.rfft(x[i * hop : i * hop + SIZE] * win)) for i in range(frames)])
    # what is only struck is no note: a spot must still be there a moment before and after
    held = np.minimum(np.maximum(np.roll(mag, 2, axis=0), np.roll(mag, -2, axis=0)), mag)
    hz = np.arange(SIZE // 2 + 1) * rate / SIZE
    spots = 440 * 2 ** ((np.arange((HIGH + 12 - LOW) * FINE) / FINE + LOW - 69) / 12)
    low, high = spots * 2 ** (-0.5 / 12 / FINE), spots * 2 ** (0.5 / 12 / FINE)
    seen = np.zeros((frames, len(spots)), np.float32)
    for i, (a, b) in enumerate(zip(low, high, strict=True)):
        lo, hi = int(np.searchsorted(hz, a)), int(np.searchsorted(hz, b))  # pyright: ignore
        if hi - lo >= 1:
            seen[:, i] = held[:, lo:hi].max(axis=1)
        else:
            j = min(len(hz) - 2, int(spots[i] / hz[1]))
            t = spots[i] / hz[1] - j
            seen[:, i] = held[:, j] * (1 - t) + held[:, j + 1] * t
    out = np.zeros((count, HIGH - LOW), np.float32)
    book = _notes()
    gram = book @ book.T
    per = np.zeros((count, len(spots)), np.float32)
    for c in range(count):
        a = int((first + c * step) * rate / hop + 0.5)
        b = max(a + 1, int((first + (c + 1) * step) * rate / hop - 0.5))
        if a < frames:
            per[c] = np.sqrt(seen[a:b]).mean(axis=0)
    wide = 9 * FINE  # against what is around it: a bright sound isn't more notes
    around = np.stack([np.convolve(p, np.ones(wide) / wide, "same") for p in per]) if count else per
    per = np.maximum(0, per - around * 0.9)
    want = per @ book.T
    out[:] = want + 1e-6
    for _ in range(120):
        out *= want / (out @ gram + 1e-6 + 0.02 * want.max(axis=1, keepdims=True))
    return out


def _weights(row: Any) -> tuple[Any, Any]:
    """How much of each of the twelve there is, and which are lowest."""
    twelve, floor = np.zeros(12), np.zeros(12)
    for i, v in enumerate(row):
        n = i + LOW
        twelve[n % 12] += float(v) * (1.0 if 45 <= n < 84 else 0.6)
        if n < 52:
            floor[n % 12] += float(v)
    return twelve / (twelve.max() or 1), floor / (floor.max() or 1)


def chords(x: Any, rate: int, bar: float, first: float = 0.0, scale: set[int] | None = None) -> list[tuple[str, int, tuple[int, ...]]]:  # fmt: skip # noqa: E501
    """One for every bar: (its name, what it stands on, its notes); ("", 0, ()) where there is none.
    `bar`: how long one is; `first`: where the first begins; `scale`: the notes of the song's key,
    when it is known."""
    count = max(1, int((len(x) / rate - first) / bar + 0.35))
    out: list[tuple[str, int, tuple[int, ...]]] = []
    every = notes(x, rate, bar, first, count)
    loud = float(every.sum(axis=1).max()) or 1.0
    for row in every:
        if float(row.sum()) < loud * 0.12:
            out.append(("", 0, ()))
            continue
        w, low = _weights(row)
        best: tuple[float, str, int, tuple[int, ...]] = (-9.0, "", 0, ())
        size = float(np.linalg.norm(w)) or 1.0
        for root in range(12):
            for kind, (shape, rare) in KINDS.items():
                want = np.zeros(12)
                for n in shape:
                    want[(root + n) % 12] = 1.0
                fit = float(w @ want) / size / len(shape) ** 0.5 - rare + 0.16 * float(low[root])
                if scale:
                    fit -= 0.05 * sum((root + n) % 12 not in scale for n in shape)
                if fit > best[0]:
                    best = (fit, NAMES[root] + kind, root, shape)
        out.append(best[1:] if best[0] > 0.6 else ("", 0, ()))
    return out
