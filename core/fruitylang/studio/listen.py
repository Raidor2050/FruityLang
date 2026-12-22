"""Audio -> notes: what a song file is doing, as patterns the Studio can play and edit.

Signal processing only (numpy), no model and no network. From a mixed recording it estimates
tempo, where the bar starts, key, one chord per bar, the bassline, the lead line and a
kick/snare/hat pattern. Tempo, key, chords and bass are usually close; a lead line inside a busy
mix is a sketch to tidy up, and the report says so.
"""

# pyright: basic
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float32]
RATE = 22050
SIZE, HOP = 4096, 512
MAX_SECONDS = 420
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
LOW, HIGH = 28, 96  # MIDI notes looked at

Notes = list[tuple[float, float, int, int]]  # start, length (16ths), note, velocity


@dataclass
class Heard:
    tempo: float
    key: str
    bars: int
    chords: list[str]
    chord_notes: Notes = field(default_factory=list)
    bass: Notes = field(default_factory=list)
    lead: Notes = field(default_factory=list)
    drums: dict[str, list[int]] = field(default_factory=dict)
    first: float = 0.0  # the second the first bar starts at

    def lines(self) -> dict[str, Notes]:
        """The notes by stem, the drums on General MIDI's keys."""
        kit = {"kick": 36, "snare": 38, "hat": 42}
        hits = [(float(s), 1.0, kit[k], v) for k, row in self.drums.items()
                for s, v in enumerate(row) if v]  # fmt: skip
        return {"drums": sorted(hits), "bass": self.bass, "other": self.chord_notes,
                "vocals": self.lead}  # fmt: skip


def decode(data: bytes) -> Array:
    """Any common audio file as mono at 22 kHz."""
    import soundfile

    try:
        raw, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore[reportUnknownMemberType]
    except Exception:
        raise ValueError("that audio file can't be read: try WAV, MP3, FLAC or OGG") from None
    x = mono(np.asarray(raw, dtype=np.float32).T[:, : int(rate * MAX_SECONDS)], rate)
    if len(x) < RATE * 4 or float(np.abs(x).max()) < 1e-3:
        raise ValueError("that's too short or too quiet to work from: use at least 4 seconds")
    return x / float(np.abs(x).max())


def mono(sound: Array, rate: int) -> Array:
    """(channels, samples) as one at 22 kHz."""
    x: Array = sound.mean(axis=0)
    if rate != RATE and len(x):
        step = rate / RATE
        if step > 1:  # a short average keeps the top end from folding back
            n = max(1, round(step))
            x = np.convolve(x, np.ones(n, np.float32) / n, "same").astype(np.float32)
        at = np.arange(0, len(x) - 1, step)
        x = np.interp(at, np.arange(len(x)), x).astype(np.float32)
    return x


def _spectrum(x: Array, size: int = SIZE, top: int = SIZE // 2 + 1) -> Array:
    window = np.hanning(size).astype(np.float32)
    n = 1 + len(x) // HOP
    x = np.pad(x, (size // 2, size))
    out = np.empty((n, top), np.float32)
    for a in range(0, n, 512):  # in blocks, so a long song doesn't need gigabytes
        rows = np.arange(a, min(n, a + 512))
        frames = x[rows[:, None] * HOP + np.arange(size)[None, :]] * window
        out[rows] = np.abs(np.fft.rfft(frames, axis=1))[:, :top]
    return out


def _flux(mag: Array, lo: float, hi: float) -> Array:
    """How much louder a band got at each frame."""
    a, b = int(lo * SIZE / RATE), max(int(lo * SIZE / RATE) + 1, int(hi * SIZE / RATE))
    band = np.log1p(20 * mag[:, a:b])
    up = np.maximum(0, np.diff(band, axis=0, prepend=band[:1])).mean(axis=1)
    kernel = np.ones(17, np.float32) / 17
    return np.maximum(0, up - np.convolve(up, kernel, "same")).astype(np.float32)


def _tempo(onset: Array) -> float:
    fps = RATE / HOP
    x = onset - onset.mean()
    n = 1 << int(np.ceil(np.log2(2 * len(x))))
    spectrum = np.fft.rfft(x, n)
    auto = np.fft.irfft(spectrum * np.conj(spectrum), n)[: len(x)]
    auto = auto / np.arange(len(x), 0, -1)

    def at(lag: Any) -> Any:
        return np.interp(lag, np.arange(len(auto)), auto)

    bpm = np.arange(65, 185, 0.1)
    beat = 60 * fps / bpm
    # real tempos line up over several beats; people tap near 120
    score = sum(at(beat * k) * w for k, w in ((1, 1.0), (2, 0.9), (4, 1.0), (8, 0.8)))
    score = score * np.exp(-0.5 * (np.log2(bpm / 122) / 0.75) ** 2)
    return float(bpm[int(np.argmax(score))])


def _refine(onset: Array, bpm: float) -> tuple[float, float]:
    """Fit a steady grid to the onsets: the exact tempo, and the first beat in seconds."""
    fps = RATE / HOP
    t = np.arange(len(onset)) / fps
    best, out = -1.0, (bpm, 0.0)
    for b in np.arange(bpm * 0.985, bpm * 1.015, 0.02):
        # beats, half beats and 16ths together: an offbeat as loud as the kick cancels the beat
        turn = -2j * np.pi * t * b / 60
        z, half, quarter = (complex(np.sum(onset * np.exp(turn * k))) for k in (1, 2, 4))
        fit = abs(z) + abs(half) + abs(quarter)
        if fit > best:
            best, out = fit, (float(b), float(-np.angle(z) / (2 * np.pi) % 1 * 60 / b))
    whole = round(out[0])
    if abs(out[0] - whole) < max(
        0.12, 9 * fps / len(onset)
    ):  # nearly every produced song has a whole-number tempo
        return float(whole), out[1]
    return out


def _salience(mag: Array, size: int = SIZE, harmonics: int = 5) -> Array:
    """Strength of each MIDI note per frame, from its first few harmonics.

    A note needs its own fundamental: otherwise every note would also light up the ones above it.
    """
    freq = 440 * 2 ** ((np.arange(LOW, HIGH + 1) - 69) / 12)
    log = np.log1p(30 * mag)
    log = np.maximum(0, log - np.median(log, axis=1, keepdims=True))
    out = np.zeros((len(mag), len(freq)), np.float32)
    own = out
    for h in range(1, harmonics + 1):
        bins = freq * h * size / RATE
        ok = bins < mag.shape[1] - 2
        near = np.round(bins[ok]).astype(int)
        strongest = np.maximum(np.maximum(log[:, near - 1], log[:, near]), log[:, near + 1])
        out[:, ok] += strongest * 0.6 ** (h - 1)
        if h == 1:
            own = out.copy()
    out = np.minimum(out, 2.2 * own)
    for over, share in ((12, 0.45), (19, 0.4), (24, 0.25), (28, 0.2)):  # leftover overtones
        out[:, over:] -= share * out[:, :-over]
    return np.maximum(0, out)


def _per_step(a: Array, step: float, first: float, steps: int) -> Array:
    """Average frames into 16th-note steps."""
    fps = RATE / HOP
    edges = np.clip(((first + np.arange(steps + 1) * step) * fps).round().astype(int), 0, len(a))
    total = np.concatenate([np.zeros((1, *a.shape[1:]), np.float64), np.cumsum(a, axis=0)])
    width = np.maximum(1, np.diff(edges)).reshape(-1, *([1] * (a.ndim - 1)))
    return ((total[edges[1:]] - total[edges[:-1]]) / width).astype(np.float32)


def _hits(flux: Array, step: float, first: float, steps: int, share: float) -> list[int]:
    """Velocity per step where this band clearly jumps."""
    fps = RATE / HOP
    out = np.zeros(steps, np.float32)
    for s in range(steps):
        mid = (first + s * step) * fps
        a, b = int(max(0, mid - 2)), int(mid + 3)
        if a < len(flux):
            out[s] = flux[a:b].max(initial=0)
    top = float(np.percentile(out, 97)) or 1.0
    return [int(min(120, 55 + 60 * v / top)) if v > top * share else 0 for v in out]


def _track(sal: Array, lo: int, hi: int, jump: float, floor: float) -> list[int]:
    """The smoothest strong line through a note range (Viterbi); 0 where nothing sings."""
    band = sal[:, lo - LOW : hi - LOW + 1]
    n, k = band.shape
    move = jump * np.abs(np.arange(k)[:, None] - np.arange(k)[None, :]).clip(0, 12)
    score, back = band[0].astype(np.float64), np.zeros((n, k), int)
    for i in range(1, n):
        choice = score[None, :] - move
        back[i] = choice.argmax(axis=1)
        score = choice.max(axis=1) + band[i]
    path = [int(score.argmax())]
    for i in range(n - 1, 0, -1):
        path.append(int(back[i][path[-1]]))
    path.reverse()
    level = np.array([band[i, p] for i, p in enumerate(path)])
    gate = floor * float(np.percentile(level, 90))
    return [p + lo if level[i] > gate else 0 for i, p in enumerate(path)]


def _join(line: list[int], attacks: list[int], vel: int) -> Notes:
    """Steps to notes: same pitch holds until a new attack."""
    out: Notes = []
    for i, n in enumerate(line):
        if not n:
            continue
        if out and out[-1][2] == n and out[-1][0] + out[-1][1] == i and attacks[i] < 80:
            s, length, *_ = out[-1]
            out[-1] = (s, length + 1, n, vel)
        else:
            out.append((float(i), 1.0, n, vel))
    return out


SHAPES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10),
          "maj7": (0, 4, 7, 11)}  # fmt: skip


def _chord(chroma: Array, bass: Array, scale: set[int]) -> tuple[str, int, tuple[int, ...]]:
    best, pick = -9.0, ("C", 0, SHAPES[""])
    c = chroma / (float(np.linalg.norm(chroma)) or 1)
    low = bass / (float(bass.max()) or 1)
    for root in range(12):
        for name, shape in SHAPES.items():
            tones = [(root + t) % 12 for t in shape]
            fit = float(sum(c[t] for t in tones)) / len(tones) ** 0.5
            fit += 0.45 * float(low[root]) + 0.05 * sum(t in scale for t in tones) / len(tones)
            fit -= 0.1 if len(shape) > 3 else 0  # a seventh has to earn it
            if fit > best:
                best, pick = fit, (NAMES[root] + name, root, shape)
    return pick


def listen(data: bytes, tempo: float | None = None) -> Heard:
    return hear(decode(data), tempo)


def hear(x: Array, tempo: float | None = None, apart: dict[str, Array] | None = None) -> Heard:
    """`apart`: the same sound as its drums, bass, other and vocals (stems.py), so that each part
    is read from its own stem."""
    beats = mag = _spectrum(x)
    if apart:
        mag, beats = _spectrum(apart["bass"] + apart["other"]), _spectrum(apart["drums"])
        if float(np.sqrt(np.mean(apart["drums"] ** 2))) < 0.05 * float(np.sqrt(np.mean(x**2))):
            beats = _spectrum(x)  # nothing is drumming
    low, mid, high = _flux(beats, 35, 130), _flux(beats, 1500, 5000), _flux(beats, 7000, 10500)
    onset: Any = low / (low.max() or 1) + mid / (mid.max() or 1) + 0.6 * high / (high.max() or 1)
    bpm, beat0 = _refine(onset, tempo or _tempo(onset))
    beat = 60 / bpm
    seconds = len(x) / RATE
    # the bar starts on the beat where the low end and the harmony move most
    sal = _salience(mag)
    long = 16384  # bass notes are a few Hz apart: they need a longer look
    deep = _salience(_spectrum(apart["bass"] if apart else x, long, long // 4), long)
    # a kick drum hums one pitch from start to end; a bassline moves, so take the constant part off
    hum = np.percentile(deep[:, : 50 - LOW], 40, axis=0)
    deep[:, : 50 - LOW] = np.maximum(0, deep[:, : 50 - LOW] - hum)
    sal[:, : 60 - LOW] = deep[:, : 60 - LOW]
    weights: list[float] = []
    for shift in range(4):
        kicks = _per_step(low, beat * 4, beat0 + (shift - 0.12) * beat, int(seconds / beat / 4))
        at = _per_step(low, beat / 4, beat0 + (shift - 0.12) * beat, int(seconds / beat * 4) - 16)
        tone = _per_step(sal, beat, beat0 + shift * beat, int(seconds / beat) - 4)
        change = np.abs(np.diff(tone, axis=0)).sum(axis=1)[3::4]
        weights.append(float(at[::16].mean() / (kicks.mean() + 1e-6)) + float(change.mean()) / 20)
    first = beat0 + int(np.argmax(weights)) * beat
    while first - 4 * beat > -beat / 4:
        first -= 4 * beat
    first = max(0.0, first)
    step = beat / 4
    bars = max(1, min(256, round((seconds - first) / (beat * 4))))
    steps = bars * 16

    per = _per_step(sal, step, first, steps)
    chroma = np.zeros((steps, 12), np.float32)
    bassy = np.zeros((steps, 12), np.float32)
    for n in range(LOW, HIGH + 1):
        chroma[:, n % 12] += per[:, n - LOW] if n >= 48 else per[:, n - LOW] * 0.5
        if n < 50:
            bassy[:, n % 12] += per[:, n - LOW]
    total = chroma.sum(axis=0)
    root = bassy.sum(axis=0)
    root = root / (float(root.max()) or 1)
    scores = [  # relative keys share their notes: the bass says which one is home
        (float(np.corrcoef(np.roll(shape, k), total)[0, 1]) + 0.25 * float(root[k]), k, mode)
        for mode, shape in (("major", MAJOR), ("minor", MINOR))
        for k in range(12)
    ]
    _, tonic, mode = max(scores)
    scale = {(tonic + i) % 12 for i in
             ([0, 2, 4, 5, 7, 9, 11] if mode == "major" else [0, 2, 3, 5, 7, 8, 10])}  # fmt: skip

    heard = Heard(round(bpm, 2), f"{NAMES[tonic]} {mode}", bars, [], first=float(first))
    for b in range(bars):
        at = slice(b * 16, b * 16 + 16)
        name, root, shape = _chord(chroma[at].sum(axis=0), bassy[at].sum(axis=0), scale)
        heard.chords.append(name)
        for n in sorted((root + t - 55) % 12 + 55 for t in shape):
            heard.chord_notes.append((b * 16.0, 15.8, n, 84))
    heard.drums = {
        "kick": _hits(low, step, first, steps, 0.42),
        "snare": _hits(mid, step, first, steps, 0.6),
        "hat": _hits(high, step, first, steps, 0.35),
    }
    struck = heard.drums["kick"]
    if apart:
        struck = _hits(_flux(_spectrum(apart["bass"]), 35, 1200), step, first, steps, 0.35)
        sung = apart["vocals"] if float(np.abs(apart["vocals"]).max()) > 0.03 else apart["other"]
        mag = _spectrum(sung)
    attacks = _hits(_flux(mag, 200, 4000), step, first, steps, 0.3)
    heard.bass = _join(_track(per, 28, 50, 0.12, 0.45), struck, 104)
    if apart:
        per = _per_step(_salience(mag), step, first, steps)
    # the bass and the chord underneath would win: look above them
    top = per.copy()
    top[:, 1:] -= 0.25 * per[:, :-1]
    lowest = 50 if apart else 62
    line = _track(np.maximum(0, top).astype(np.float32), lowest, 88, 0.16, 0.6)
    heard.lead = [n for n in _join(line, attacks, 96) if n[1] >= 1]
    return heard
