"""Kimbala's Listen button: a made-up kalimba, its notes known, written down again."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from fruitylang.studio import tines

RATE = 44100


def kalimba(
    notes: list[tuple[float, int]], secs: float, cents: float = 0, noise: float = 0.001
) -> Any:
    t = np.arange(int(secs * RATE)) / RATE
    rnd = np.random.default_rng(5)
    x = rnd.normal(0, noise, len(t))
    for at, n in notes:
        s = t[t >= at] - at
        f = 440 * 2 ** ((n - 69 + cents / 100) / 12)
        y = np.sin(2 * np.pi * f * s) * np.exp(-s * 2.2)
        y += 0.5 * np.sin(2 * np.pi * f * 5.4 * s) * np.exp(-s * 18)
        y += 0.3 * np.sin(2 * np.pi * f * 6.27 * s) * np.exp(-s * 25)
        y += rnd.normal(0, 0.4, len(s)) * np.exp(-s * 260)
        x[len(t) - len(s) :] += 0.2 * y
    return x.astype(np.float32)


@pytest.mark.parametrize("cents", [0, -25, 30])
def test_a_tune_and_its_tuning(cents: int) -> None:
    tune = [(0.3 + i * 0.35, n) for i, n in enumerate([60, 64, 67, 72, 71, 67, 65, 62, 60, 84])]
    got = tines.listen(kalimba(tune, 4.6, cents), RATE)
    assert [n[2] for n in got["notes"]] == [n for _, n in tune]
    assert all(abs(g[0] - a) < 0.03 for g, (a, _) in zip(got["notes"], tune, strict=True))
    assert abs(got["cents"] - cents) < 6


def test_two_thumbs_together() -> None:
    pairs = [(60, 64), (62, 69), (67, 76), (65, 72)]
    got = tines.listen(
        kalimba([(0.3 + i * 0.6, n) for i, p in enumerate(pairs) for n in p], 3.2), RATE
    )
    assert sorted(n[2] for n in got["notes"]) == sorted(n for p in pairs for n in p)


def test_silence_and_a_room_are_not_music() -> None:
    assert tines.listen(np.zeros(RATE, np.float32), RATE)["notes"] == []
    assert tines.listen(np.zeros(0, np.float32), RATE)["notes"] == []
    room = np.random.default_rng(1).normal(0, 0.002, RATE * 3)
    assert len(tines.listen(room, RATE)["notes"]) == 0


def test_the_players_own_beat() -> None:
    step = 0.125
    own = 0.112
    times = [0.4 + own * k for k in (0, 2, 4, 6, 7, 8, 10, 12, 14, 16, 20, 22)]
    assert abs(tines.beat(times, step) / own - 1) < 0.03
    assert tines.beat([0.1, 0.5], step) == step
