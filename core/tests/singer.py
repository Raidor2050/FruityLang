"""A made-up singer: tunes with vibrato, scoops, drift, breath and late entries, as a WAV."""

from __future__ import annotations

import io
from collections.abc import Sequence

import numpy as np
import soundfile  # pyright: ignore[reportMissingTypeStubs]

RATE = 48000


def sing(
    tune: Sequence[tuple[float, float, int]],
    tempo: float,
    *,
    seed: int = 1,
    late: float = 0.04,
    lead: float = 0.5,
    tuning: float = 0.0,
    breath: float = 0.02,
    da: bool = True,
    vibrato: float = 0.3,
) -> bytes:
    """`tune`: (step, length, note) in sixteenths. `lead`: seconds before its first step."""
    rng = np.random.default_rng(seed)
    step = 15 / tempo
    n = int((lead + (max(s + d for s, d, _ in tune) + 4) * step) * RATE)
    out = np.zeros(n)
    t = np.arange(n) / RATE
    before = tune[0][2] - 3.0
    for s, d, note in tune:
        on = lead + s * step + late + rng.normal(0, 0.012)
        off = lead + (s + d) * step + late - (0.045 if da else 0.0)
        i = (t >= on) & (t < off)
        x = t[i] - on
        pitch = note + tuning + rng.normal(0, 0.12)
        scoop = (np.clip(before - pitch, -2, 2)) * np.exp(-x / 0.025)
        wobble = vibrato * np.sin(2 * np.pi * 5.6 * x) * np.clip((x - 0.15) / 0.2, 0, 1)
        hz = 440 * 2 ** ((pitch + scoop + wobble - 69) / 12)
        phase = 2 * np.pi * np.cumsum(hz) / RATE
        voice = np.zeros(len(x))
        for h in range(1, 14):  # a voice: falling overtones, lifted near 500 and 1500 Hz
            f = hz * h
            gain = 1 / h**1.2 * (1 + 2 * np.exp(-(((f - 500) / 180) ** 2)))
            voice += gain * (1 + np.exp(-(((f - 1500) / 250) ** 2))) * np.sin(h * phase)
        edge = np.minimum(1, np.minimum(x / 0.03, (x[-1] - x) / 0.04))
        out[i] += voice * np.clip(edge, 0, 1) * (0.8 + 0.2 * rng.random())
        before = pitch
    out = out / np.abs(out).max() * 0.35 + rng.normal(0, breath * 0.12, n)
    buf = io.BytesIO()
    soundfile.write(buf, out.astype(np.float32), RATE, format="WAV", subtype="PCM_16")  # pyright: ignore
    return buf.getvalue()
