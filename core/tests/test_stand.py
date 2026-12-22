"""What plays in the place of FL's effects (plugins/src/stand.cpp), measured."""

# pyright: basic

from __future__ import annotations

import ctypes
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import stock, suite

RATE = 48000
pytestmark = pytest.mark.skipif(suite.dll() is None, reason="the sound library isn't built")


def run(x: Any, tempo: float = 120.0, **knobs: float) -> Any:
    """`x` (one side, or two) through the stand-in with these knobs in real units."""
    d, f = suite.dll(), ctypes.POINTER(ctypes.c_float)
    unit = d.lang_stand(float(RATE))
    try:
        ids = [r[0] for r in suite.stands()]
        for k, v in stock._turned("stand", **knobs)[1].items():
            d.lang_turn(ctypes.c_void_p(unit), ids.index(k), ctypes.c_float(v))
        both = np.array(x if np.ndim(x) == 2 else [x, x], np.float32)
        ends = both[0].ctypes.data_as(f), both[1].ctypes.data_as(f)
        n = ctypes.c_int(both.shape[1])
        d.lang_run(ctypes.c_void_p(unit), *ends, n, ctypes.c_double(tempo), ctypes.c_double(0), 1)
        return both
    finally:
        d.lang_free(ctypes.c_void_p(unit))


def tone(hz: float, seconds: float = 1.0) -> Any:
    return 0.4 * np.sin(2 * np.pi * hz * np.arange(int(RATE * seconds)) / RATE)


def loudest(x: Any) -> float:
    part = x[len(x) // 2 :] * np.hanning(len(x) - len(x) // 2)
    return float(np.fft.rfft(part).argmax() * RATE / len(part))


def level(x: Any) -> float:
    return float(np.sqrt(np.mean(np.square(x[len(x) // 2 :]))))


def test_it_leaves_the_sound_alone_by_itself() -> None:
    x = tone(440)
    assert level(run(x)[0]) == pytest.approx(level(x), rel=0.06)


@pytest.mark.parametrize(("steps", "hz"), [(12, 880), (-12, 220), (7, 659.3)])
def test_pitch(steps: float, hz: float) -> None:
    assert loudest(run(tone(440), pitch=steps)[0]) == pytest.approx(hz, rel=0.03)


@pytest.mark.parametrize("by", [100.0, -100.0])
def test_a_frequency_shift_goes_the_right_way(by: float) -> None:
    assert loudest(run(tone(1000), shift=by)[0]) == pytest.approx(1000 + by, abs=6)


def test_channels_cross() -> None:
    x = np.array([tone(300), np.zeros(RATE)])
    out = run(x, ll=0, rr=0, lr=1, rl=1)
    assert level(out[1]) == pytest.approx(level(x[0]), rel=0.1)
    assert level(out[0]) < 0.01


def test_a_gate_follows_the_tempo() -> None:
    out = np.abs(run(tone(500, 2.0), gate=1, step=0.5, duty=0.5)[0])
    loud = out.reshape(-1, RATE // 100).max(1) > 0.15
    assert 0.3 < loud.mean() < 0.7
    assert 5 <= np.abs(np.diff(loud.astype(int))).sum() <= 20


def test_every_effect_of_fls_gives_a_sane_sound() -> None:
    noise = np.random.default_rng(1).normal(0, 0.1, RATE // 2)
    for key, make in stock.STANDS.items():
        if stock.about(key) is None:
            continue
        unit, knobs = make(stock._At(key, "", {}))
        if unit != "stand":
            continue
        scales = stock._scales("stand")
        assert set(knobs) <= set(scales), key
        d = suite.dll()
        u = d.lang_stand(float(RATE))
        ids = [r[0] for r in suite.stands()]
        both = np.array([noise, noise], np.float32)
        f = ctypes.POINTER(ctypes.c_float)
        for k, v in knobs.items():
            d.lang_turn(ctypes.c_void_p(u), ids.index(k), ctypes.c_float(v))
        ends = both[0].ctypes.data_as(f), both[1].ctypes.data_as(f)
        n = ctypes.c_int(both.shape[1])
        d.lang_run(ctypes.c_void_p(u), *ends, n, ctypes.c_double(120), ctypes.c_double(0), 1)
        d.lang_free(ctypes.c_void_p(u))
        assert np.isfinite(both).all(), key
        assert np.abs(both).max() < 4, key
