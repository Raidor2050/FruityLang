"""What a DJ needs to know about a song, worked out from its sound: every beat, where the bars and
the phrases are, its key, how loud and how full it is, and the waveform in three colours.

Signal processing only, on this computer: numpy, and plugins/ears for what takes the longest. The
beat is found as a turning phase that is followed through the song, so a drummer who drifts gets a
grid that drifts with them, and a produced track gets a perfectly even one.
"""

# pyright: basic
from __future__ import annotations

import cmath
import ctypes
import math
import struct
import sys
from collections.abc import Iterator
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

RATE = 44100
LOW = 22050  # what is listened to
FPS = 210  # looks per second for strikes
HOP = LOW // FPS
WAVE = 150  # points of the waveform per second
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
# the same, for club music: what a tonic, a third and a fifth weigh there
CLUB_MAJOR = [1.0, 0.13, 0.5, 0.14, 0.72, 0.55, 0.17, 0.92, 0.13, 0.55, 0.2, 0.42]
CLUB_MINOR = [1.0, 0.18, 0.45, 0.86, 0.17, 0.55, 0.13, 0.88, 0.5, 0.15, 0.6, 0.2]
LONGEST = 20 * 60  # seconds: a mix or a podcast isn't a track
VERSION = 2  # of what is written down about a song


@cache
def _ears() -> Any:
    """The quick way to do the long sums, or None: then numpy does them."""
    name = "FruityLangEars" + {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
    here = Path(__file__).parent / "sound" / name
    made = Path(__file__).resolve().parents[3] / "build" / "plugins" / name
    at = next((p for p in (here, made) if p.is_file()), None)
    if at is None:
        return None
    try:
        lib = ctypes.CDLL(str(at))
        if lib.ears_version() != 1:
            return None
    except (OSError, AttributeError):
        return None
    at_, big, n, real = ctypes.c_void_p, ctypes.c_int64, ctypes.c_int, ctypes.c_float
    for f, takes in (
        ("half", (at_, big, at_)),
        ("looks", (at_, big, n, n, n, at_)),
        ("strikes", (at_, big, n, n, at_, real, at_)),
        ("power", (at_, n, n, big, at_, at_)),
        ("picture", (at_, big, n, n, n, at_, at_, big, at_)),
    ):
        fn = getattr(lib, f"ears_{f}")
        fn.argtypes, fn.restype = takes, None
    return lib


def _at(x: Any) -> Any:
    assert x.flags.c_contiguous
    return x.ctypes.data


def sound(path: Path) -> Any:
    """Any common audio file as (samples, 2) 16-bit at 44.1 kHz."""
    import soundfile

    from fruitylang.studio import stems

    try:
        with soundfile.SoundFile(str(path)) as f:
            rate = f.samplerate
            x = f.read(int(rate * LONGEST), dtype="int16", always_2d=True)
    except Exception:
        raise ValueError(f"{path.name} can't be read. Try WAV, MP3, FLAC or OGG") from None
    if len(x) < rate * 4 or max(int(x.max()), -int(x.min())) < 33:
        raise ValueError(f"{path.name} is too short or too quiet to mix")
    x = np.repeat(x, 2, axis=1) if x.shape[1] == 1 else x[:, :2]
    if rate != RATE:
        y = stems.resample(x.T, rate, RATE).T
        x = np.rint(np.clip(y, -32767, 32767, out=y), out=y).astype(np.int16)
    return np.ascontiguousarray(x, dtype="<i2")


def pieces(path: Path) -> Iterator[bytes]:
    """The same as `sound`, a few seconds at a time: a deck can start before all of it is here."""
    import soundfile

    try:
        with soundfile.SoundFile(str(path)) as f:
            if f.samplerate == RATE and f.channels <= 2:
                left = int(RATE * LONGEST)
                while left > 0 and len(x := f.read(min(left, 1 << 17), "int16", always_2d=True)):
                    left -= len(x)
                    yield (np.repeat(x, 2, axis=1) if f.channels == 1 else x).tobytes()
                return
    except Exception:
        raise ValueError(f"{path.name} can't be read. Try WAV, MP3, FLAC or OGG") from None
    yield sound(path).tobytes()


def half(x: Any) -> Any:
    """(samples, 2) 16-bit at 44.1 kHz -> one channel at 22 kHz, -1 to 1."""
    n = len(x) // 2 * 2
    if lib := _ears():
        x = np.ascontiguousarray(x, np.int16)
        out = np.empty(n // 2, np.float32)
        lib.ears_half(_at(x), n, _at(out))
        return out
    one = x[:n, 0].astype(np.float32)
    one += x[:n, 1]
    out = one[::2] * np.float32(0.5 / 65534)
    side = one[1::2] * np.float32(0.25 / 65534)
    out += side
    out[1:] += side[:-1]
    return out


def _looks(x: Any, size: int, hop: int) -> Any:
    """Loudness of each frequency at each look, some thousand looks at a time: (from, them)."""
    window = np.hanning(size).astype(np.float32)
    n = 1 + len(x) // hop
    x = np.pad(x, (size // 2, size))
    every = np.lib.stride_tricks.sliding_window_view(x, size)[::hop]
    many = max(16, (1 << 19) // size)  # what fits the processor's own memory
    for a in range(0, n, many):
        z = np.fft.rfft(every[a : min(n, a + many)] * window, axis=1)
        yield a, np.sqrt(z.real**2 + z.imag**2)  # np.abs takes care nobody needs, and time


def _frames(x: Any, size: int, hop: int, top: int) -> Any:
    out = np.empty((1 + len(x) // hop, top), np.float32)
    if lib := _ears():
        x = np.ascontiguousarray(x, np.float32)
        lib.ears_looks(_at(x), len(x), size, hop, top, _at(out))
        return out
    for a, mag in _looks(x, size, hop):
        out[a : a + len(mag)] = mag[:, :top]
    return out


def _smooth(x: Any, win: Any) -> Any:
    """np.convolve(x, win, "same"), quick for a long window."""
    n = 1 << math.ceil(math.log2(len(x) + len(win)))
    if np.iscomplexobj(x):
        full = np.fft.ifft(np.fft.fft(x, n) * np.fft.fft(win, n))
    else:
        full = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(win, n), n)
    a = (len(win) - 1) // 2
    return full[a : a + len(x)]


# ── the beat ──────────────────────────────────────────────────────────────


def strikes(x: Any) -> tuple[Any, Any, Any]:
    """How hard something is struck at each look: low, middle and high."""
    zones = ((0, 4), (18, 90), (120, 256))  # under 170 Hz, 0.8 to 4 kHz, over 5 kHz
    n = 1 + len(x) // HOP
    # how loud it gets, from a look in every sixteen
    some = _frames(x, 512, HOP * 16, 257).ravel()
    k = int(len(some) * 0.995)
    much = np.float32(60 / (float(np.partition(some, k)[k]) or 1))
    raw = np.zeros((3, n), np.float32)
    lib = _ears()
    if lib:
        x, them = np.ascontiguousarray(x, np.float32), np.array(zones, np.int32)
        lib.ears_strikes(_at(x), len(x), 512, HOP, _at(them), much, _at(raw))
    was = [np.zeros((2, hi - lo), np.float32) for lo, hi in zones]
    for a, mag in () if lib else _looks(x, 512, HOP):
        mag *= much
        for i, (lo, hi) in enumerate(zones):
            now = np.concatenate([was[i], np.log(1 + mag[:, lo:hi])])
            was[i] = now[-2:]
            up = now[2:] - now[:-2]
            raw[i, a : a + len(mag)] = np.maximum(up, 0, out=up).mean(axis=1)
    raw[:, :2] = 0
    out = []
    for band in raw:
        k = FPS // 3
        band = np.maximum(0, band - np.convolve(band, np.ones(k) / k, "same"))
        out.append((band / (float(np.percentile(band, 99)) or 1)).clip(0, 1.5).astype(np.float32))
    return out[0], out[1], out[2]


def _tempo(on: Any, low: Any, mid: Any) -> float:
    """The tempo people would tap, near enough to start from."""
    x = on - on.mean()
    n = 1 << math.ceil(math.log2(2 * len(x)))
    f = np.fft.rfft(x, n)
    auto = np.fft.irfft(f * np.conj(f), n)[: FPS * 12] / np.arange(len(x), len(x) - FPS * 12, -1)
    auto = np.convolve(auto, np.hanning(5) / 2, "same") / (auto[0] or 1)
    bpm = np.arange(62, 200, 0.1)
    beat = 60 * FPS / bpm
    at = np.arange(len(auto))
    back = ((1, 1.0), (2, 0.9), (4, 1.2), (8, 1.0), (16, 0.6))
    again = np.sum([np.interp(beat * k, at, auto) * w for k, w in back], axis=0)
    # and how much of the song turns at that speed, in stretches of ten seconds
    size = FPS * 10
    rows = np.stack([x[a : a + size] for a in range(0, max(1, len(x) - size), size // 2)])
    many = 1 << 15
    spin = np.abs(np.fft.rfft(rows * np.hanning(size), many)).mean(axis=0)
    spin /= float(np.percentile(spin, 99.8)) or 1
    fr = np.arange(len(spin)) * FPS / many * 60
    near = [np.interp(bpm * k, fr, spin) * w for k, w in ((1, 1.0), (2, 0.7), (4, 0.7))]
    turns = np.sum(near, axis=0)
    score = again / (float(again.max()) or 1) + 0.9 * turns / (float(turns.max()) or 1)
    score = score * np.exp(-0.5 * (np.log2(bpm / 125) / 0.7) ** 2)
    got = float(bpm[int(np.argmax(score))])
    if got > 150:  # a slow beat counted double: its eighths strike as beats do, its kick does not
        t = np.arange(len(mid)) / FPS
        size = float(mid.sum()) or 1
        fast, one, two = (abs(_turn(mid, got * k, t)) / size for k in (2, 1, 0.5))
        if one > 0.7 * fast and two > 0.25 and abs(_turn(low, got, t)) < 0.45 * float(low.sum()):
            got /= 2
    return got


def _turn(on: Any, bpm: float, t: Any) -> complex:
    return complex(np.sum(on * np.exp(-2j * np.pi * t * bpm / 60)))


def _steady(on: Any, bpm: float) -> float:
    """The one tempo that fits all of the song best: beats, halves and quarters together. The
    song is turned back at `bpm` first and summed up in short pieces, so that trying a tempo near
    it takes a few thousand steps and not all of them."""
    size = FPS // 10
    n = len(on) // size * size
    t = np.arange(n) / FPS
    mid = (np.arange(n // size) * size + (size - 1) / 2) / FPS
    ways = [((on[:n] * np.exp(-2j * np.pi * t * bpm * k / 60)).reshape(-1, size).sum(axis=1), k, w)
            for k, w in ((1, 1), (2, 0.8), (4, 0.6))]  # fmt: skip
    base = bpm
    for width, step in ((0.012, 0.0003), (0.0003, 0.00002)):
        some = bpm * (1 + np.arange(-width, width + step, step))
        away = np.outer(some - base, mid) * (-2j * np.pi / 60)
        fit = sum(np.abs(np.exp(away * k) @ z) * w for z, k, w in ways)
        bpm = float(some[int(np.argmax(fit))])
    return bpm


def _drift(on: Any, bpm: float) -> Any:
    """How far (in beats) the playing runs from an even `bpm` over the song, a value a second."""
    t = np.arange(len(on)) / FPS
    spin = on * np.exp(-2j * np.pi * t * bpm / 60)
    twice = on * np.exp(-4j * np.pi * t * bpm / 60)
    beats = 16
    k = max(3, round(beats * 60 / bpm * FPS))
    win = np.hanning(k)
    z = _smooth(spin, win)[::FPS]
    z2 = _smooth(twice, win)[::FPS]
    weight = np.abs(z) + 0.5 * np.abs(z2)
    phase = np.unwrap(-np.angle(z)) / (2 * np.pi)
    return phase, weight


def grid(x: Any, tempo: float | None = None) -> dict[str, Any]:
    """{"tempo", "beats": seconds of every beat, "even": one tempo all through}."""
    low, mid, high = strikes(x)
    on = low + 0.8 * mid + 0.5 * high
    seconds = len(x) / LOW
    bpm = _steady(on, tempo or _tempo(on, low, mid))
    drift, weight = _drift(on, bpm)
    solid = weight > 0.3 * float(np.percentile(weight, 90))
    at = np.arange(len(drift), dtype=float)
    if solid.sum() > 8:
        slope, base = np.polyfit(at[solid], drift[solid], 1, w=weight[solid])
        off = drift - (slope * at + base)
        wander = float(np.percentile(np.abs(off[solid]), 80))
    else:
        wander = 0.0
    t = np.arange(len(on)) / FPS
    # how much of what turns with the beat turns with one that never changes
    k = max(3, round(16 * 60 / bpm * FPS))
    spin = _smooth(on * np.exp(-2j * np.pi * t * bpm / 60), np.hanning(k))[:: k // 4]
    one = abs(spin.sum()) / (float(np.abs(spin).sum()) or 1)
    whole = round(bpm * 2) / 2  # made with a computer: a round number, and it stays there
    even = tempo is not None or wander < 0.07 or (
        one > 0.6 and (abs(bpm - whole) < max(0.02, 3.5 / seconds) or wander < 0.15))  # fmt: skip
    if even:
        if abs(bpm - whole) < max(0.02, 3.5 / seconds):
            bpm = whole
        phase = _phase(low, mid, high, bpm, t)
        first = phase * 60 / bpm
        if phase > 0.93:  # the song starts right on it, or a hair after
            first -= 60 / bpm
        beats = np.arange(first, seconds, 60 / bpm)
    else:
        # follow it: the phase is smoothed over what is solid, and a beat is each whole turn of it
        path = np.interp(at, at[solid], drift[solid])
        k = 9
        path = np.convolve(np.pad(path, k // 2, "edge"), np.hanning(k + 2)[1:-1] / 5, "same")[
            k // 2 : -(k // 2)
        ]
        count = t * bpm / 60 - np.interp(t, at, path)
        lift = _where(low, mid, high, count)
        count = np.maximum.accumulate(count - lift)
        whole = np.arange(math.ceil(count[0]), math.floor(count[-1]) + 1)
        beats = np.interp(whole, count, t)
        bpm = float(60 / np.median(np.diff(beats)))
    return {"tempo": round(bpm, 3), "beats": beats, "even": bool(even), "low": low, "mid": mid}


def _where(low: Any, mid: Any, high: Any, count: Any) -> float:
    """Where in a count of beats the beat really is, 0 to 1. Half beats are easy to find; which
    of the two is the beat, each band says by how much more it strikes there: a kick on every
    beat, or a snare on two and four."""
    z = complex(np.sum((low + mid + 0.5 * high) * np.exp(-4j * np.pi * count)))
    lift = -cmath.phase(z) / (4 * math.pi)
    frac = (count - lift) % 1
    on = (frac < 0.07) | (frac > 0.93)
    off = np.abs(frac - 0.5) < 0.07
    vote = 0.0
    for band, much in ((low, 1.0), (mid, 1.0), (high, 0.3)):
        here, there = float(band[on].sum()), float(band[off].sum())
        vote += much * (here - there) / ((here + there) or 1)
    return (lift + (0.5 if vote < 0 else 0)) % 1


def _phase(low: Any, mid: Any, high: Any, bpm: float, t: Any) -> float:
    count = t * bpm / 60
    rough = _where(low, mid, high, count) % 1
    # then to the millisecond: fold the song into one beat, and take where the strikes are
    fold = np.zeros(240)
    for band, w in ((low, 1.0), (mid, 0.8)):
        fold += w * np.bincount(((count - rough + 0.5) % 1 * 240).astype(int) % 240, band, 240)
    fold = np.convolve(np.concatenate([fold[-4:], fold, fold[:4]]), np.hanning(7) / 3, "same")[4:-4]
    some = fold[78:163]  # within 0.18 of a beat
    return float((rough + (int(np.argmax(some)) + 78.5 - 120) / 240) % 1)


# ── bars, phrases ─────────────────────────────────────────────────────────


def _per(a: Any, edges: Any, fps: float) -> Any:
    """The mean of each stretch between two moments."""
    total = np.concatenate([np.zeros((1, *a.shape[1:])), np.cumsum(a, axis=0, dtype=np.float64)])
    i = np.clip(np.round(np.asarray(edges) * fps).astype(int), 0, len(a))
    n = np.maximum(1, np.diff(i))
    return (total[i[1:]] - total[i[:-1]]) / n.reshape(-1, *([1] * (a.ndim - 1)))


def _bands(x: Any) -> tuple[Any, Any, float]:
    """(looks, 5) loudness in five bands and (looks, 12) of each note, ten times a second or so."""
    size, hop = 4096, 2048
    mag = _frames(x, size, hop, size // 2)
    f = np.arange(size // 2) * LOW / size
    cuts = [30, 130, 400, 1600, 5000, 10500]
    pairs = pairwise(cuts)
    bands = np.stack([np.sqrt((mag[:, (f >= a) & (f < b)] ** 2).sum(axis=1)) for a, b in pairs], 1)
    pitch = np.zeros((len(mag), 12), np.float32)
    some = np.nonzero((f > 60) & (f < 2000))[0]
    note = 69 + 12 * np.log2(f[some] / 440)
    near = np.exp(-(((note - np.round(note)) / 0.22) ** 2))
    flat = np.log1p(mag[:, some] / (float(np.median(mag[:, some])) * 4 + 1e-9))
    for k in range(12):
        mine = np.round(note).astype(int) % 12 == k
        pitch[:, k] = (flat[:, mine] * near[mine]).sum(axis=1)
    return bands, pitch, LOW / hop


def _first_beat(g: dict[str, Any], bands: Any, pitch: Any, fps: float) -> int:
    """Which of the first four beats starts a bar."""
    beats = g["beats"]
    if len(beats) < 24:
        return 0
    b = _per(np.log1p(bands / (np.percentile(bands, 80, axis=0) + 1e-9) * 4), beats, fps)
    p = _per(pitch, beats, fps)
    p = p / (np.linalg.norm(p, axis=1, keepdims=True) + 1e-9)
    n = len(b)
    votes = np.zeros(4)
    kick = np.interp(beats, np.arange(len(g["low"])) / FPS, _wide(g["low"]))
    snare = np.interp(beats, np.arange(len(g["mid"])) / FPS, _wide(g["mid"]))
    move, jump = np.zeros(n), np.zeros(n)
    for i in range(4, n - 4):
        move[i] = 1 - float(p[i - 2 : i].mean(axis=0) @ p[i : i + 2].mean(axis=0))
        jump[i] = float(np.abs(b[i : i + 4].mean(axis=0) - b[i - 4 : i].mean(axis=0)).sum())
    big = jump * (jump > np.percentile(jump, 92))  # where parts come in and drop out
    for k in range(4):
        votes[k] += 1.2 * kick[k:n:4].mean() / (kick.mean() + 1e-6)
        votes[k] -= 0.8 * snare[k:n:4].mean() / (snare.mean() + 1e-6)  # it falls on 2 and 4
        votes[k] += 1.0 * move[k:n:4].mean() / (move.mean() + 1e-6)
        votes[k] += 1.6 * big[k:n:4].mean() / (big.mean() + 1e-6)
    return int(np.argmax(votes))


def _wide(a: Any) -> Any:
    k = 9
    return np.max(np.stack([np.roll(a, i) for i in range(-(k // 2), k // 2 + 1)]), axis=0)


def phrases(bars: Any, bands: Any, pitch: Any, fps: float) -> list[dict[str, Any]]:
    """[{"bar", "bars", "kind", "full"}]: the song's parts, on bar lines."""
    n = len(bars) - 1
    if n < 8:
        return [{"bar": 0, "bars": max(1, n), "kind": "verse", "full": 1.0}]
    raw = _per(bands**2, bars, fps) ** 0.5
    ref = np.percentile(raw, 90, axis=0) + 1e-9
    level = (raw**2).sum(axis=1) ** 0.5
    while n > 8 and level[n - 1] < 0.1 * float(np.percentile(level, 90)):  # a tail that rings out
        n -= 1
    raw = raw[:n]
    b = np.log1p(raw / ref * 6) / math.log(7)
    p = _per(pitch, bars, fps)[:n]
    p = p / (np.linalg.norm(p, axis=1, keepdims=True) + 1e-9)
    look = np.concatenate([b * 1.6, p * 0.8], axis=1)
    news = np.zeros(n + 1)
    for i in range(1, n):
        near = min(4, i, n - i)
        far = np.abs(look[i : i + near].mean(axis=0) - look[i - near : i].mean(axis=0)).sum()
        step = np.abs(look[i] - look[i - 1]).sum()
        news[i] = 0.7 * far + 0.3 * step
    news /= float(np.percentile(news, 95)) or 1
    # parts are 4, 8, 16 or 32 bars: the cheapest way through the song
    cost = {4: 0.95, 8: 0.62, 12: 1.15, 16: 0.7, 24: 1.4, 32: 1.35}
    odd = {k: 1.7 for k in range(1, 40) if k not in cost}
    best = np.full(n + 1, np.inf)
    back = np.zeros(n + 1, int)
    best[0] = 0
    for i in range(1, n + 1):
        for size in range(1, min(i, 32) + 1):
            a = i - size
            inside = news[a + 1 : i]
            missed = float(np.maximum(0, inside - 0.55).sum()) * 1.3
            edge = size if a > 0 and i < n else (size if size in cost else 0)
            price = cost.get(edge, 0.9 if (a == 0 or i == n) else odd.get(size, 2.0))
            total = best[a] + price + missed - (0.75 * min(1.6, news[i]) if i < n else 0)
            if total < best[i]:
                best[i], back[i] = total, a
    cuts = [n]
    while cuts[-1]:
        cuts.append(int(back[cuts[-1]]))
    cuts = cuts[::-1]
    rows = []
    loud = (raw**2).sum(axis=1) ** 0.5
    loud /= float(np.percentile(loud, 92)) or 1
    bass = raw[:, 0] / (float(np.percentile(raw[:, 0], 85)) or 1)
    top = b[:, 3:].mean(axis=1)
    for a, z in pairwise(cuts):
        third = max(1, (z - a) // 3)
        rows.append({"bar": a, "bars": z - a, "loud": float(np.median(loud[a:z])),
                     "bass": float(np.median(bass[a:z])), "top": float(top[a:z].mean()),
                     "rise": float(loud[z - third : z].mean() - loud[a : a + third].mean()
                                   + 0.5 * (top[z - third : z].mean() - top[a : a + third].mean())),
                     })  # fmt: skip
    return _named(rows)


def _named(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What each part is: intro, verse, build, drop, chorus, break, outro."""
    many = len(rows)
    full = [min(1.0, 0.55 * r["loud"] + 0.3 * min(1.2, r["bass"]) + 0.25 * r["top"]) for r in rows]
    most = max(full) or 1
    full = [f / most for f in full]
    for i, r in enumerate(rows):
        thin = r["bass"] < 0.45
        after = full[i + 1] if i + 1 < many else 0
        before = full[i - 1] if i else 0
        if full[i] > 0.86 and not thin:
            kind = "drop" if i and (rows[i - 1]["bass"] < 0.5 or before < 0.72) else "chorus"
        elif i + 1 < many and after - full[i] > 0.12 and (r["rise"] > 0.06 or r["bars"] <= 8) and i:
            kind = "build"
        elif thin or full[i] < 0.55:
            kind = "break"
        else:
            kind = "verse"
        if i == 0 and many > 2:
            kind = "intro"
        elif i == many - 1 and many > 2:
            kind = "outro"
        r["kind"] = kind
    for i, r in enumerate(rows[1:], 1):  # a full part straight after a full part is the same peak
        if r["kind"] == "chorus" and rows[i - 1]["kind"] == "drop":
            r["kind"] = rows[i - 1]["kind"]
    out: list[dict[str, Any]] = []
    for r, f in zip(rows, full, strict=True):
        out.append({"bar": r["bar"], "bars": r["bars"], "kind": r["kind"], "full": round(f, 3)})
    return out


# ── key, loudness, the picture ────────────────────────────────────────────


def key_of(x: Any) -> tuple[str, float]:
    """("A minor", how sure 0 to 1), from which notes sound the most. A peak counts for the note
    it is, and less for each note it could be an overtone of."""
    size = 8192
    y = np.pad(x, (2, 2))[: (len(x) + 4) // 4 * 4].reshape(-1, 4).mean(axis=1)  # 5.5 kHz is plenty
    rate = LOW / 4
    mag = _frames(y, size, 2048, size // 2)
    f = np.arange(1, size // 2 - 1) * rate / size
    peak = (mag[:, 1:-1] > mag[:, :-2]) & (mag[:, 1:-1] >= mag[:, 2:])
    level = np.where(peak, mag[:, 1:-1], 0) / (np.percentile(mag, 99, axis=1, keepdims=True) + 1e-6)
    level = np.sqrt(level).mean(axis=0)
    total = np.zeros(12)
    for over, much in ((1, 1.0), (2, 0.6), (3, 0.36), (4, 0.2), (5, 0.13)):
        base = f / over
        some = (base > 60) & (base < 1000)
        note = 69 + 12 * np.log2(base[some] / 440)
        near = np.exp(-(((note - np.round(note)) / 0.2) ** 2))
        np.add.at(total, np.round(note).astype(int) % 12, level[some] * near * much)
    rows = []
    for mode, shapes in (("major", (MAJOR, CLUB_MAJOR)), ("minor", (MINOR, CLUB_MINOR))):
        for k in range(12):
            fit = sum(float(np.corrcoef(np.roll(s, k), total)[0, 1]) for s in shapes)
            rows.append((fit + (0.1 if mode == "minor" else 0), k, mode))
    rows.sort(reverse=True)
    twin = (rows[0][1] + (9 if rows[0][2] == "major" else 3)) % 12  # they mix just as well
    rest = next(r[0] for r in rows[1:] if r[1] != twin or r[2] == rows[0][2])
    return f"{NAMES[rows[0][1]]} {rows[0][2]}", round(
        max(0.0, min(1.0, (rows[0][0] - rest) * 4)), 2
    )


def _ear(f: Any) -> Any:
    """How much of each frequency counts for loudness (ITU-R BS.1770), as power."""
    z = np.exp(-2j * np.pi * f / 48000)
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z**2) / (
        1 - 1.69065929318241 * z + 0.73248077421585 * z**2
    )
    low = (1 - 2 * z + z**2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z**2)
    return np.abs(shelf * low) ** 2


def loudness(x: Any) -> tuple[float, float]:
    """(LUFS, peak dB) of the 16-bit sound. Read from its spectrum, both sides in one go."""
    top = max(int(x.max()), -int(x.min()), 1) / 32768
    size, hop = 4096, 6144  # a look, and how far to the next: two of three moments will do
    if len(x) < size:
        x = np.pad(x, ((0, size - len(x)), (0, 0)))
    n = 1 + (len(x) - size) // hop
    at = np.arange(size)
    win = np.hanning(size).astype(np.float32)
    f = np.abs(np.fft.fftfreq(size, 1 / RATE))
    ear = (_ear(np.minimum(f, 21000)) / (size * float((win**2).sum()) * 32768**2)).astype(
        np.float32
    )
    power = np.empty(n)
    lib = _ears()
    if lib:
        x = np.ascontiguousarray(x, np.int16)
        lib.ears_power(_at(x), size, hop, n, _at(ear), _at(power))
    for a in () if lib else range(0, n, 64):
        y = x[np.arange(a, min(n, a + 64))[:, None] * hop + at].astype(np.float32)
        z = np.fft.fft(y.view(np.complex64)[..., 0] * win, axis=1)
        power[a : a + 64] = (z.real**2 + z.imag**2) @ ear
    if n >= 3:  # stretches of 0.4 seconds
        power = np.convolve(power, np.ones(3) / 3, "valid")
    kept = power[power > 10 ** ((-70 + 0.691) / 10)]
    kept = kept[kept > kept.mean() / 10] if len(kept) else np.array([1e-7])
    loud = -0.691 + 10 * math.log10(float(kept.mean()))
    return round(loud, 2), round(20 * math.log10(top), 2)


def picture(x: Any) -> bytes:
    """The waveform: low, middle and high at each point, one byte each, 150 points a second."""
    step = LOW // WAVE
    n = len(x) // step
    lib = _ears()
    size, pad = (1 << 13, 1024) if lib else (1 << 16, 2048)
    f = np.fft.rfftfreq(size, 1 / LOW)

    def slope(a: float, b: float) -> Any:  # a filter that opens from a to b Hz
        up = np.clip(np.log2(np.maximum(f, 1) / a) / math.log2(b / a), 0, 1)
        return (up**2 * (3 - 2 * up)).astype(np.float32)

    lo, hi = slope(120, 260), slope(1800, 3600)
    shapes = np.stack([1 - lo, hi])  # the middle is what they leave
    body = (size - 2 * pad) // step * step
    long = np.pad(x, (pad, size))
    level = np.zeros((3, n), np.float32)
    if lib:
        x = np.ascontiguousarray(x, np.float32)
        low, high = np.ascontiguousarray(shapes[0]), np.ascontiguousarray(shapes[1])
        lib.ears_picture(_at(x), len(x), size, pad, step, _at(low), _at(high), n, _at(level))
    for a in () if lib else range(0, n * step, body):
        spec = np.fft.rfft(long[a : a + size])
        k = min(body, n * step - a) // step
        low, high = np.fft.irfft(spec * shapes, size, axis=1)[:, pad : pad + k * step]
        rows = np.stack([low, long[a + pad : a + pad + k * step] - low - high, high])
        rows = np.abs(rows, out=rows).reshape(3, k, step)
        power = np.einsum("ijk,ijk->ij", rows, rows) / step
        level[:, a // step : a // step + k] = 0.6 * rows.max(axis=2) + 0.64 * np.sqrt(power)
    out = np.zeros((n, 3), np.uint8)
    for k, gain in enumerate((1.0, 0.86, 0.72)):
        ref = float(np.percentile(level[k], 99.6)) or 1
        out[:, k] = np.clip((level[k] / ref) ** 0.8 * gain * 255, 0, 255).astype(np.uint8)
    return out.tobytes()


def look(x: Any, tempo: float | None = None, first: float | None = None) -> dict[str, Any]:
    """Everything, from the 16-bit sound. `tempo` and `first` (a bar line, in seconds) when they
    are known, as for a song FruityLang made itself."""
    return _all(x, half(x), tempo, first)


def whole(x: Any, tempo: float | None = None, first: float | None = None) -> tuple[Any, bytes]:
    """`look` and `picture` together."""
    one = half(x)
    return _all(x, one, tempo, first), picture(one)


def _all(x: Any, one: Any, tempo: float | None, first: float | None) -> dict[str, Any]:
    g = grid(one, tempo)
    beats = g["beats"]
    bands, pitch, fps = _bands(one)
    if tempo and first is not None:
        beats = np.arange(first % (60 / tempo), len(one) / LOW, 60 / tempo)
        down = round((first - float(beats[0])) * tempo / 60) % 4
        g["tempo"], g["even"] = tempo, True
    else:
        down = _first_beat(g, bands, pitch, fps)
    bars = beats[down::4]
    if len(bars) > 1:
        bars = np.append(bars, min(len(one) / LOW, bars[-1] + (bars[-1] - bars[-2])))
    parts = phrases(bars, bands, pitch, fps)
    name, sure = key_of(one)
    loud, peak = loudness(x)
    out: dict[str, Any] = {
        "seconds": round(len(x) / RATE, 3), "frames": len(x),
        "tempo": round(float(g["tempo"]), 2), "even": g["even"],
        "down": down, "key": name, "sure": sure, "loud": loud, "peak": peak, "phrases": parts,
    }  # fmt: skip
    if g["even"]:
        out["first"] = round(float(beats[0]), 5) if len(beats) else 0.0
    else:
        out["beats"] = [round(float(b), 4) for b in beats]
    out["energy"] = energy(out, g, bands)
    return out


def energy(row: dict[str, Any], g: dict[str, Any], bands: Any) -> int:
    """1 (calm) to 10 (peak time): how often and how hard it strikes, how bright and loud it is."""
    hits = float(np.mean((g["low"] > 0.35) | (g["mid"] > 0.35))) * 6
    full = np.mean([p["full"] for p in row["phrases"] for _ in range(p["bars"])] or [0.5])
    bright = float(np.median(bands[:, 3:].sum(axis=1) / (bands.sum(axis=1) + 1e-9)))
    raw = (0.32 * min(1, hits) + 0.22 * min(1, max(0, (row["tempo"] - 70) / 75))
           + 0.24 * min(1, max(0, (row["loud"] + 20) / 13)) + 0.12 * full
           + 0.1 * min(1, bright * 4))  # fmt: skip
    return int(max(1, min(10, round(raw * 11 - 0.3))))


# ── names and cover, from the file itself ─────────────────────────────────


def tags(path: Path) -> tuple[dict[str, str], bytes]:
    """({"title", "artist", "genre"}, the cover) that an MP3 or FLAC carries."""
    out: dict[str, str] = {}
    cover = b""
    try:
        with path.open("rb") as f:
            head = f.read(10)
            if head[:3] == b"ID3":
                out, cover = _id3(head, f.read(min(_soft(head[6:10]), 8_000_000)))
            elif head[:4] == b"fLaC":
                f.seek(4)
                out, cover = _flac(f)
    except (OSError, ValueError, IndexError, struct.error, UnicodeError):
        pass
    if not out.get("title"):
        name = path.stem.replace("_", " ").strip()
        artist, dash, title = name.partition(" - ")
        out["title"] = title.strip() if dash else name
        if dash and not out.get("artist"):
            out["artist"] = artist.strip()
    return {k: v[:160] for k, v in out.items() if v}, cover


def _soft(b: bytes) -> int:
    return b[0] << 21 | b[1] << 14 | b[2] << 7 | b[3]


def _id3(head: bytes, body: bytes) -> tuple[dict[str, str], bytes]:
    old = head[3] == 2
    want = {"TIT2": "title", "TPE1": "artist", "TCON": "genre",
            "TT2": "title", "TP1": "artist", "TCO": "genre"}  # fmt: skip
    codes = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}
    out: dict[str, str] = {}
    cover, i = b"", 0
    while i + 10 < len(body) and body[i]:
        if old:
            name, size = body[i : i + 3].decode("latin-1"), int.from_bytes(body[i + 3 : i + 6])
            i += 6
        else:
            name = body[i : i + 4].decode("latin-1")
            size = (
                _soft(body[i + 4 : i + 8]) if head[3] == 4 else int.from_bytes(body[i + 4 : i + 8])
            )
            i += 10
        data = body[i : i + size]
        i += size
        if name in want and data:
            text = data[1:].decode(codes.get(data[0], "latin-1"), "ignore")
            out[want[name]] = text.replace("\0", " ").strip().strip("﻿")
        elif name in ("APIC", "PIC") and not cover:
            for mark in (b"\xff\xd8\xff", b"\x89PNG"):
                if (k := data.find(mark)) >= 0:
                    cover = data[k:]
                    break
    return out, cover


def _flac(f: Any) -> tuple[dict[str, str], bytes]:
    out: dict[str, str] = {}
    cover, last = b"", False
    while not last:
        head = f.read(4)
        if len(head) < 4:
            break
        last, kind, size = bool(head[0] & 128), head[0] & 127, int.from_bytes(head[1:4])
        data = f.read(size)
        if kind == 4:
            i = 4 + int.from_bytes(data[:4], "little")
            many = int.from_bytes(data[i : i + 4], "little")
            i += 4
            for _ in range(min(many, 200)):
                n = int.from_bytes(data[i : i + 4], "little")
                k, _, v = data[i + 4 : i + 4 + n].decode("utf-8", "ignore").partition("=")
                i += 4 + n
                if k.lower() in ("title", "artist", "genre"):
                    out[k.lower()] = v
        elif kind == 6 and not cover:
            for mark in (b"\xff\xd8\xff", b"\x89PNG"):
                if (k := data.find(mark)) >= 0:
                    cover = data[k:]
                    break
    return out, cover
