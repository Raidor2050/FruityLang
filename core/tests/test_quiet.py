"""The microphone without the music: made-up music, a made-up room, a made-up voice."""

# pyright: basic

from __future__ import annotations

import numpy as np
import pytest

from fruitylang.studio import quiet

RATE = quiet.RATE


def _music(seconds: float) -> np.ndarray:
    g = np.random.default_rng(3)
    x = g.normal(0, 1, int(seconds * RATE))
    x = np.convolve(x, np.ones(4) / 4, "same")
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * 1.7 * np.arange(len(x)) / RATE)
    return (0.1 * x * swell).astype(np.float32)


def _room(x: np.ndarray, late: int) -> np.ndarray:
    g = np.random.default_rng(5)
    h = g.normal(0, 0.1, 2000) * np.exp(-np.arange(2000) / 400)
    h[0] = 1
    y = np.convolve(x, h)[: len(x)]
    return np.concatenate([np.zeros(late), y])[: len(x)].astype(np.float32)


def _voice(n: int, at: int, long: int) -> np.ndarray:
    v, t = np.zeros(n, np.float32), np.arange(long) / RATE
    v[at : at + long] = 0.06 * sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 9))
    return v


def _run(c: quiet.Canceller, mic: np.ndarray, played: np.ndarray, step: int = 1600) -> np.ndarray:
    return np.concatenate(
        [c.clean(mic[i : i + step], played[i : i + step]) for i in range(0, len(mic), step)]
    )


@pytest.mark.parametrize("late", [1500, 4100])
def test_the_music_goes_and_the_voice_stays(late: int) -> None:
    m = _music(5)
    e, v = _room(m, late), _voice(len(m), 3 * RATE, RATE)
    c = quiet.Canceller()
    y = _run(c, e + v, m)
    assert abs(c.late - late) < 40
    n, still, says = quiet.N, slice(2 * RATE, 3 * RATE - 500), slice(3 * RATE, 4 * RATE)
    assert np.mean(y[still] ** 2) < 0.001 * np.mean(e[still] ** 2)
    left = y[3 * RATE + n : 4 * RATE + n] - v[says]
    assert np.mean(left**2) < 0.1 * np.mean(e[says] ** 2)


def test_with_headphones_the_voice_comes_through() -> None:
    m = _music(5)
    v = _voice(len(m), RATE // 2, 4 * RATE)
    c = quiet.Canceller()
    y = _run(c, v + np.random.default_rng(1).normal(0, 1e-4, len(m)).astype(np.float32), m)
    assert c.late < 0 and np.mean(y**2) > 0.8 * np.mean(v**2)


def test_without_music_nothing_waits() -> None:
    v = _voice(RATE, 0, RATE)
    y = _run(quiet.Canceller(), v, np.zeros(RATE, np.float32))
    assert len(y) >= RATE - quiet.N


def test_sound_that_comes_early_or_late_stays_in_its_place() -> None:
    line, g = quiet.Line(), np.random.default_rng(2)
    x = np.arange(1, 5 * RATE + 1, dtype=np.float32)
    for i in range(0, len(x), 1600):
        line.add(x[i : i + 1600], i + 1600 + int(g.integers(0, 1500)))
    got = line.cut(line.end - RATE, line.end)
    assert np.all(np.diff(got) == 1) and abs(line.end - len(x)) < 1600


def test_resampling_keeps_the_tune() -> None:
    t = np.arange(44100) / 44100
    r = quiet.Resample(44100)
    y = np.concatenate([r.feed(p) for p in np.array_split(np.sin(2 * np.pi * 440 * t), 37)])
    want = np.sin(2 * np.pi * 440 * np.arange(len(y)) / RATE)
    assert abs(len(y) - RATE) < 40 and np.abs(y[200:] - want[200:]).max() < 0.01
