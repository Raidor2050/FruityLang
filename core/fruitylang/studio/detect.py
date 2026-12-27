"""Which notes sound: FruityLang's own ear, live or for a recording.

The sound becomes a picture with three steps to the semitone (long looks for low notes, short
ones for high). For every key, a very small network looks at the key itself, its overtones and
what lies around it, a moment back and a moment ahead, and says how sure it is that the key
sounds and that it has just been struck. A second one goes over that with the key's octaves,
overtones and neighbours in view, and a third knows drums. They learned from pieces made up of
FruityLang's own sounds, where the right notes are known, so nothing of anybody else is in them
(notes_net.npz).

`Ear` follows sound as it comes in: about half a second behind it, and what it said is
gone over again for the next seconds, when more has been heard. What it hears is a good sketch of
a full song, not its sheet music; how sure it is comes with every note.
"""

# pyright: basic
from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

RATE, HOP = 22050, 512
LOW, STEPS, KEYS = 21 - 12, 3, 88  # the picture starts an octave under the lowest key
BINS = 12 * 10 * STEPS
FFTS = ((8192, 0, 340), (4096, 340, 1400), (2048, 1400, 11025))
AHEAD = 4  # columns it needs after the one in question
HARM = [-12 * STEPS, 0, *(round(12 * STEPS * float(np.log2(h))) for h in range(2, 9))]
TIMES = (-8, -4, -2, -1, 0, 1, 2, 4)
CELLS = [(h + n, t) for t in TIMES for h in HARM for n in (-1, 0, 1)] + [
    (o * STEPS, t) for o in (-7, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 7) for t in (0, 2)
]
OFF_B, OFF_T = np.array([c[0] for c in CELLS]), np.array([c[1] for c in CELLS])
PAD_B, PAD_T = 40, 8
HOME = 12 * STEPS + np.arange(KEYS) * STEPS
PARTS = ("bass", "chords", "melody", "drums")
Row = list[Any]  # [start, end, pitch, velocity, part, how sure] in seconds


@cache
def _bank() -> list[tuple[Any, ...]]:
    out = []
    centre = 440 * 2 ** ((LOW + np.arange(BINS) / STEPS - 69) / 12)
    for n, lo, hi in FFTS:
        f = np.fft.rfftfreq(n, 1 / RATE)
        m = np.zeros((BINS, len(f)), np.float32)
        for b, c in enumerate(centre):
            if lo <= c < hi and c <= RATE / 2 * 0.98:
                wide = max(c * (2 ** (1 / 36) - 1), RATE / n * 0.75)
                w = np.clip(1 - np.abs(f - c) / (wide * 1.4), 0, 1)
                m[b] = w / (w.sum() or 1)
        use = np.nonzero(m.sum(axis=0))[0]
        a, z = use[0], use[-1] + 1
        rows = np.nonzero(m.sum(axis=1))[0]
        w = np.hanning(n + 1)[:n].astype(np.float32)
        out.append((n, w / w.sum() * 2, a, z, rows, m[np.ix_(rows, np.arange(a, z))].T.copy()))
    return out


def columns(x: Any, at: Any) -> Any:
    """The picture around the samples `at`, which have 4096 samples on both sides in `x`."""
    out = np.zeros((len(at), BINS), np.float32)
    for n, w, a, z, rows, m in _bank():
        for s in range(0, len(at), 256):
            some = at[s : s + 256]
            cut = x[(some - n // 2)[:, None] + np.arange(n)] * w
            out[s : s + 256, rows] = np.abs(np.fft.rfft(cut, axis=1))[:, a:z].astype(np.float32) @ m
    return out


def level(p: Any, hold: float = 1e-3) -> tuple[Any, float]:
    """As loud as the ear has it, against the loudest a moment ago: 0 to 1."""
    top = np.empty(len(p), np.float32)
    for t, peak in enumerate(p.max(axis=1)):
        hold = max(float(peak), hold * 0.997, 1e-3)
        top[t] = hold
    heard = np.log10(np.maximum(p / top[:, None], 1e-4)) / 4 + 1
    return np.clip(heard, 0, 1).astype(np.float32), hold


@cache
def _net() -> dict[str, Any]:
    with np.load(Path(__file__).with_name("notes_net.npz")) as z:
        return {k: z[k].astype(np.float32) for k in z.files}


def _through(x: Any, name: str) -> Any:
    """Through one of the networks: "w" the notes, "d" the drums."""
    w, i = _net(), 0
    while f"{name}{i + 2}" in w:
        x = x @ w[f"{name}{i}"] + w[f"{name}{i + 1}"]
        x = np.where(x > 0, x, 0.05 * x)
        i += 2
    return 1 / (1 + np.exp(-(x @ w[f"{name}{i}"] + w[f"{name}{i + 1}"])))


def chances(q: Any, first: int, last: int) -> Any:
    """For the columns first to last of a padded picture: (columns, keys, sounds and struck)."""
    out = np.zeros((max(0, last - first), KEYS, 2), np.float32)
    keys = np.arange(KEYS)
    for s in range(first, last, 64):
        t = np.arange(s, min(last, s + 64))
        k = np.tile(keys, len(t))
        x = q[(np.repeat(t, KEYS) + PAD_T)[:, None] + OFF_T, (HOME[k] + PAD_B)[:, None] + OFF_B]
        more = np.stack([(k / 88).astype(np.float32), x.mean(axis=1)], 1)
        out[t - first] = _through(np.concatenate([x, more], 1), "w").reshape(len(t), KEYS, 2)
    return out


def drums(pic: Any) -> Any:
    """How sure it is of a kick, a snare or clap, and a hat, in every column of a picture."""
    n = len(pic)
    few = np.pad(pic[:, :360].reshape(n, 24, 15).mean(axis=2), ((3, 3), (0, 0)))
    return _through(np.concatenate([few[i : i + n] for i in range(7)], 1), "d")


class Trace:
    """Follows every key through the chances: where a note starts, and where it ends."""

    NEW, AGAIN, RISE, KEEP, ALONE, WAIT, SLACK, LEAST = 0.5, 0.5, 0.03, 0.6, 0.8, 12, 3, 6

    def __init__(self) -> None:
        self.start = np.full(KEYS, -1)
        self.low = np.zeros(KEYS, int)
        self.run = np.zeros(KEYS, int)

    def copy(self) -> Trace:
        t = Trace()
        t.start, t.low, t.run = self.start.copy(), self.low.copy(), self.run.copy()
        return t

    def go(self, p: Any, rise: Any, at: int, first: int, last: int) -> list[tuple[int, int, int]]:
        """Notes that end within the columns first to last; `at` is the column `p` starts with."""
        sound, struck = p[..., 0], p[..., 1]
        out = []
        start, low, run = self.start, self.low, self.run
        for t in range(max(first - at, 1), min(last - at, len(p) - 1)):
            peak = (struck[t] >= struck[t - 1]) & (struck[t] > struck[t + 1])
            fresh = peak & (struck[t] >= self.NEW)
            on = sound[t] >= self.KEEP
            run[(sound[t] < self.ALONE) | (start >= 0)] = 0
            for k in np.nonzero(fresh | on | (start >= 0))[0]:
                if start[k] >= 0:
                    if (
                        peak[k] and struck[t, k] >= self.AGAIN and t + at - start[k] >= 4
                        and rise[t - 1 : t + 2, k].max() >= self.RISE
                        and sound[t : t + 3, k].max() >= self.KEEP
                    ):  # fmt: skip
                        out.append((start[k], t + at, k))
                        start[k], low[k] = t + at, 0
                        continue
                    low[k] = 0 if on[k] else low[k] + 1
                    if low[k] > self.SLACK:
                        out.append((start[k], t + at - low[k] + 1, k))
                        start[k] = -1
                elif fresh[k] and sound[t : t + 3, k].max() >= self.KEEP:
                    start[k], low[k], run[k] = t + at, 0, 0
                elif sound[t, k] >= self.ALONE:  # never struck, and yet it is there
                    run[k] += 1
                    if run[k] >= self.WAIT:
                        start[k], low[k] = t + at - run[k] + 1, 0
        return [(int(a), int(b), int(k)) for a, b, k in out if b - a >= self.LEAST]

    def open(self, now: int) -> list[tuple[int, int, int]]:
        keys = np.nonzero(self.start >= 0)[0]
        return [(int(self.start[k]), now, int(k)) for k in keys if now - self.start[k] >= 2]


def tidy(rows: list[Row]) -> list[Row]:
    """Overtones that were taken for notes go, and every note gets its part."""
    rows = sorted(rows, key=lambda r: (r[0], r[2]))
    out: list[Row] = []
    for r in rows:
        ghost = False
        for o in rows:
            if o[0] > r[0] + 0.05:
                break
            if o is r or r[2] - o[2] not in (12, 19, 24, 28, 31, 36) or o[1] < r[0] + 0.03:
                continue
            near = abs(o[0] - r[0]) < 0.05
            softer = r[3] < o[3] * 0.85
            far = r[2] - o[2] > 24  # chords seldom have those; overtones do
            if (near and softer and (far or r[5] < o[5] * 0.8)) or r[5] < 0.45 * o[5]:
                ghost = True
                break
        if not ghost:
            out.append(r)
    return parts(out)


def parts(out: list[Row]) -> list[Row]:
    """Every note gets its part: the bass, the melody, or the chords between them."""
    for r in out:
        mid = min((r[0] + r[1]) / 2, r[0] + 0.25)
        now = [o[2] for o in out if o[0] <= mid < o[1]]
        if r[2] <= min(now, default=0) and r[2] < 52:
            r[4] = "bass"
        elif r[2] >= max(now, default=0) and (len(now) < 3 or r[2] > sorted(now)[-2] + 2):
            r[4] = "melody"
        else:
            r[4] = "chords"
    return out


class Ear:
    """Sound in as it comes (one channel at 22,050 Hz), notes out."""

    WINDOW = 7.0  # s that are gone over again
    DONE = 3.5

    def __init__(self) -> None:
        self.x = np.zeros(4096, np.float32)  # its first sample is the one before `gone`
        self.gone = -4096  # samples that are no longer kept, or silence before the first
        self.many = 0
        self.col = 0  # columns that are in the picture
        self.hold = 1e-3
        self.pic = np.zeros((0, BINS), np.float32)
        self.pic_at = 0
        self.p = np.zeros((0, KEYS, 2), np.float32)
        self.p_at = 0
        self.base = 0  # everything before this column is settled
        self.at_base = Trace()
        self.rise = np.zeros((0, KEYS), np.float32)
        self.hits = np.zeros((0, 3), np.float32)

    @property
    def now(self) -> float:
        """How far it has listened, in seconds."""
        return (self.p_at + len(self.p)) * HOP / RATE

    def feed(self, x: Any) -> bool:
        """More sound. True: there is something new to say."""
        self.x = np.concatenate([self.x, np.asarray(x, np.float32)])
        self.many += len(x)
        new = (self.many - 4096) // HOP + 1 - self.col
        if new < 2:
            return False
        at = (self.col + np.arange(new)) * HOP - self.gone
        got, self.hold = level(columns(self.x, at), self.hold)
        self.pic = np.concatenate([self.pic, got])
        self.col += new
        upto = self.col - AHEAD
        have = self.p_at + len(self.p)
        if upto <= have:
            return False
        q = np.pad(self.pic, ((PAD_T, PAD_T), (PAD_B, 110)))
        self.p = np.concatenate([self.p, chances(q, have - self.pic_at, upto - self.pic_at)])
        a, b = have - self.pic_at, upto - self.pic_at
        h = np.stack([self.pic[:, np.minimum(HOME + o, BINS - 1)] for o in (0, 36, 57)], 2)
        h = np.concatenate(
            [np.zeros((max(0, 2 - a), KEYS, 3), np.float32), h[max(0, a - 2) : b + 1]]
        )
        up = np.maximum(0, h[3:] - np.minimum(h[1:-2], h[:-3])).mean(axis=2)
        self.rise = np.concatenate([self.rise, up])
        hits = drums(self.pic[max(0, a - 3) : b + 3])[min(3, a) :][: b - a]
        self.hits = np.concatenate([self.hits, hits])
        self._forget()
        return True

    def _forget(self) -> None:
        keep = self.col * HOP - 4096 - self.gone
        if keep > 60000:
            self.x, self.gone = self.x[keep:], self.gone + keep
        if len(self.pic) > 900:
            cut = len(self.pic) - 40
            self.pic, self.pic_at = self.pic[cut:], self.pic_at + cut

    def notes(self) -> tuple[float, list[Row]]:
        """(from, rows): what was said from that second on is replaced by the rows."""
        end = self.p_at + len(self.p)
        since = self.base * HOP / RATE
        t = self.at_base.copy()
        done = t.go(self.p, self.rise, self.p_at, self.base, end - 1)
        rows = tidy([self._row(n) for n in done + t.open(end)])
        if (end - self.base) * HOP / RATE > self.WINDOW + self.DONE:  # the first part is settled
            to = self.base + int(self.DONE * RATE / HOP)
            self.at_base.go(self.p, self.rise, self.p_at, self.base, to)
            self.base = to
            cut = to - self.p_at - 200
            if cut > 0:
                self.p, self.p_at = self.p[cut:], self.p_at + cut
                self.rise, self.hits = self.rise[cut:], self.hits[cut:]
        # a note that began earlier and still sounds belongs to it too
        begin = min([since, *(r[0] for r in rows)])
        return round(begin, 3), rows + self._drums(since, end)

    def _row(self, n: tuple[int, int, int]) -> Row:
        a, b, k = n
        i, j = max(0, a - self.p_at), max(1, b - self.p_at)
        sure = float(self.p[i:j, k, 0].mean()) if j > i else 0.0
        hit = float(self.p[max(0, i - 1) : i + 2, k, 1].max()) if j > i else 0.0
        c = a - self.pic_at
        loud = self.pic[max(0, c) : c + 4, HOME[k]] if c + 4 > 0 else np.zeros(0)
        vel = 90 if not loud.size else int(np.clip(24 + 108 * float(loud.max()), 30, 124))
        s = HOP / RATE
        return [round(a * s, 3), round(b * s, 3), k + 21, vel, "", round(0.6 * sure + 0.4 * hit, 2)]

    def _drums(self, since: float, end: int) -> list[Row]:
        out = []
        for i, (pitch, sure) in enumerate(((36, 0.5), (38, 0.45), (42, 0.45))):
            up = self.hits[:, i]
            for c in range(2, len(up) - 2):
                t = (c + self.p_at) * HOP / RATE
                if t < since or up[c] < sure or up[c] < up[c - 2 : c + 3].max():
                    continue
                if up[c] == up[c - 1]:
                    continue
                vel = int(np.clip(40 + 80 * float(up[c]), 50, 120))
                out.append([round(t, 3), round(t + 0.08, 3), pitch, vel, "drums",
                            round(float(up[c]), 2)])  # fmt: skip
        return out


def notes_of(x: Any, rate: int) -> list[Row]:
    """The notes of a recording: one or two channels of samples between -1 and 1."""
    one = np.asarray(x, np.float32)
    if one.ndim == 2:
        one = one.mean(axis=1)
    one = halve(one, rate)
    ear = Ear()
    rows: list[Row] = []
    for i in range(0, len(one) + 8192, RATE):
        chunk = one[i : i + RATE]
        if ear.feed(np.pad(chunk, (0, RATE - len(chunk)))):
            since, new = ear.notes()
            rows = [r for r in rows if r[0] < since] + new
    end = len(one) / RATE
    return [[r[0], min(r[1], end), *r[2:]] for r in rows if r[0] < end - 0.03]


def halve(x: Any, rate: int) -> Any:
    """One channel at any rate -> at 22,050 Hz."""
    if rate == RATE:
        return x
    if rate == 2 * RATE:
        return np.convolve(x, np.array([0.25, 0.5, 0.25], np.float32), "same")[::2]
    n = int(len(x) * RATE / rate)
    wide = np.convolve(x, np.ones(2, np.float32) / 2, "same") if rate > 1.5 * RATE else x
    at = np.arange(n) * rate / RATE
    return np.interp(at, np.arange(len(x)), wide).astype(np.float32)
