"""The sound of Pitch: made-up singers go in, every note known, and the result is measured."""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from typing import Any

import pytest

from fruitylang.studio import suite

np = pytest.importorskip("numpy")
pytestmark = pytest.mark.skipif(suite.dll() is None, reason="the plugins aren't built here")

RATE = 48000
HARD = {"tune": 1, "speed": 1, "vib": 0, "human": 0}  # straight onto the note, and held there
OFF = {"tune": 0}


def hz(note: Any) -> Any:
    return 440 * 2 ** ((np.asarray(note, float) - 69) / 12)


class Pitch:
    def __init__(self, rate: float = RATE, /, **knobs: float | str) -> None:
        self.d = suite.dll()
        at = next(i for i, p in enumerate(suite.plugins()) if p["id"] == "pitch")
        self.knobs = {k["id"]: (i, k) for i, k in enumerate(suite.plugins()[at]["params"])}
        self.u = self.d.lang_new(at, rate)
        for name, v in knobs.items():
            self.turn(name, v)
        self.d.lang_hush(self.u)

    def __del__(self) -> None:
        self.d.lang_free(self.u)

    def turn(self, name: str, v: float | str) -> None:
        i, k = self.knobs[name]
        if k["kind"] == "list":
            names = k["list"].split(",")
            v = (names.index(v) if isinstance(v, str) else v) / (len(names) - 1)
        else:
            assert isinstance(v, int | float) and k["kind"] in ("lin", "int", "cube")
            part = float((v - k["lo"]) / (k["hi"] - k["lo"]))
            v = part ** (1 / 3) if k["kind"] == "cube" else part
        self.d.lang_turn(self.u, i, v)

    def run(self, x: Any, block: int = 512, moves: Callable[[int], None] | None = None) -> Any:
        y = np.stack([x, x] if np.ndim(x) == 1 else x).astype(np.float32)
        left, right = y[0].copy(), y[1].copy()
        for a in range(0, len(left), block):
            if moves:
                moves(a // block)
            n = min(block, len(left) - a)
            parts = [
                side[a:].ctypes.data_as(ctypes.POINTER(ctypes.c_float)) for side in (left, right)
            ]
            self.d.lang_run(self.u, *parts, n, 120.0, a / RATE * 2, 1)
        return np.stack([left, right])


def sung(note: Any, secs: float = 0, rate: int = RATE, seed: int = 1) -> Any:
    """An "ah" on these notes (a number, or one for each sample), with a little breath."""
    notes = np.full(int(secs * rate), float(note)) if np.ndim(note) == 0 else np.asarray(note)
    f = hz(notes)
    turn, out = 2 * np.pi * np.cumsum(f) / rate, np.zeros(len(f))
    for h in range(1, int(9000 / f.min())):
        x = f * h
        mouth = sum(
            g / (1 + ((x - m) / w) ** 2)
            for m, w, g in ((750, 130, 1), (1200, 150, 0.6), (2800, 250, 0.25))
        )
        out += np.sin(h * turn) * (mouth + 0.02) / h**0.5
    out += np.random.default_rng(seed).normal(size=len(f)) * 0.002
    fade = np.minimum(1, np.minimum(np.arange(len(f)), np.arange(len(f))[::-1]) / (0.01 * rate))
    return out / np.abs(out).max() * 0.35 * fade


def heard(y: Any, near: float, rate: int = RATE, span: float = 7) -> Any:
    """Its notes, one every 10 ms: the shortest good repeat within `span` semitones of `near`."""
    size = int(0.05 * rate)
    out: list[float] = []
    low, high = int(rate / hz(near + span)), int(rate / hz(near - span)) + 2
    for a in range(0, len(y) - 2 * size - high, rate // 100):
        seg, n = y[a : a + size], 2 * size + high
        c = np.fft.irfft(np.fft.rfft(y[a : a + size + high], n) * np.conj(np.fft.rfft(seg, n)), n)[
            :high
        ]
        power = np.cumsum(np.concatenate([[0], y[a : a + size + high] ** 2]))
        c = c / np.sqrt((power[size : size + high] - power[:high]) * power[size] + 1e-12)
        part = c[low - 1 : high]
        tops = low + np.flatnonzero((part[1:-1] >= part[:-2]) & (part[1:-1] > part[2:]))
        good = (
            tops[c[tops] > 0.9 * c[tops].max()] if len(tops) else tops
        )  # two periods fit as well as one
        i = int(good[0]) if len(good) else low
        bend = c[i - 1] - 2 * c[i] + c[i + 1]
        lag = i + (0.5 * (c[i - 1] - c[i + 1]) / bend if bend else 0)
        out.append(69 + 12 * np.log2(rate / lag / 440))
    return np.array(out)


def off_by(y: Any, note: float, rate: int = RATE) -> tuple[float, float]:
    """Cents away from the note: usually, and in the worst of twenty readings."""
    far = np.abs(heard(y[rate // 3 :], note, rate) - note) * 100
    return float(np.median(far)), float(np.percentile(far, 95))


def level(y: Any) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(np.square(y))) + 1e-9))


def wait(**knobs: str) -> int:
    """How many samples later a sound comes out, found with noise: a tone fits again a period on."""
    x = np.random.default_rng(3).normal(size=RATE) * 0.1
    y, n = Pitch(**{**OFF, **knobs}).run(x)[0], 2 * RATE
    c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n)), n)[: RATE // 3]
    return int(np.argmax(c))


@pytest.mark.parametrize(
    ("note", "source"),
    [(40, "Low voice"), (48, "Voice"), (60, "Voice"), (76, "Voice"), (55, "Instrument")],
)
def test_a_wrong_note_lands_on_the_right_one(note: int, source: str) -> None:
    x = sung(note + 0.35, 1.2)
    y = Pitch(source=source, **HARD).run(x)[0]
    usual, worst = off_by(y, note)
    assert usual < 3 and worst < 10
    assert abs(level(y[RATE // 2 : RATE]) - level(x[RATE // 2 : RATE])) < 1


def test_only_notes_of_the_key() -> None:
    x = sung(61.1, 1.2)  # C sharp, which C major hasn't got
    assert abs(np.median(heard(Pitch(**HARD).run(x)[0][RATE // 3 :], 61)) - 61) < 0.05
    got = np.median(heard(Pitch(scale="Major", **HARD).run(x)[0][RATE // 3 :], 61))
    assert abs(got - 62) < 0.05
    mine = {f"n{i}": "On" if i == 4 else "Off" for i in range(12)}
    got = np.median(heard(Pitch(scale="My notes", **mine, **HARD).run(x)[0][RATE // 3 :], 64))
    assert abs(got - 64) < 0.05


def test_another_tuning_moves_every_note() -> None:
    y = Pitch(ref=432, **HARD).run(sung(60, 1.2))[0]
    assert abs(np.median(heard(y[RATE // 3 :], 60)) - (60 + 12 * np.log2(432 / 440))) < 0.05


def test_no_note_jumps_an_octave() -> None:
    rng = np.random.default_rng(4)
    line = [float(n) for n in rng.integers(48, 72, 12)]
    notes = np.concatenate([np.full(RATE // 3, n + rng.uniform(-0.2, 0.2)) for n in line])
    y = Pitch(**HARD).run(sung(notes))[0]
    late = wait()
    for i, n in enumerate(line):
        a = i * RATE // 3 + late + RATE // 15
        assert np.abs(heard(y[a : a + RATE // 4], n, span=14) - n).max() < 0.3


def test_a_slow_hand_keeps_the_vibrato() -> None:
    t = np.arange(RATE * 2) / RATE
    x = sung(57.1 + 0.4 * np.sin(2 * np.pi * 5.5 * t))

    def swing(**knobs: float) -> float:
        got = heard(Pitch(**{"tune": 1, "human": 0, **knobs}).run(x)[0][RATE // 2 :], 57)
        return float(np.percentile(got, 95) - np.percentile(got, 5))

    assert swing(speed=0.3, vib=1) > 0.6
    assert swing(speed=1, vib=1) > 0.6
    assert swing(speed=1, vib=0) < 0.12


@pytest.mark.parametrize("by", [-12, -5, 7, 12])
@pytest.mark.parametrize("source", ["Voice", "Anything"])
def test_it_moves_as_far_as_it_says(by: int, source: str) -> None:
    x = sung(57, 1.2)
    y = Pitch(source=source, shift=by, **OFF).run(x)[0]
    usual, worst = off_by(y, 57 + by)
    assert usual < 3 and worst < 10
    assert abs(level(y[RATE // 2 : RATE]) - level(x[RATE // 2 : RATE])) < 2


def test_a_chord_stays_a_chord() -> None:
    x = sum(sung(n, 1.5, seed=n) for n in (48, 55, 64)) / 3
    y = Pitch(source="Anything", shift=5, **OFF).run(x)[0][RATE // 2 : RATE // 2 + 32768]
    see = np.abs(np.fft.rfft(y * np.hanning(32768)))
    lines = np.fft.rfftfreq(32768, 1 / RATE)

    def near(n: float) -> float:
        return float(see[np.abs(lines / hz(n) - 1) < 0.008].max())

    assert min(near(53), near(60), near(69)) > 8 * max(near(51), near(56.5), near(63))


def drums(secs: float, seed: int = 0) -> Any:
    """Hi-hats, kicks and claps, one every quarter of a second."""
    rng, n = np.random.default_rng(seed), int(0.24 * RATE)
    t, out = np.arange(n) / RATE, np.zeros(int(secs * RATE))
    for i, a in enumerate(range(RATE // 4 + seed * 37, len(out) - n, RATE // 4)):
        kick = np.sin(2 * np.pi * (50 * t + 6 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)
        clap = np.diff(rng.normal(size=n + 1)) * np.exp(-t * 30) * 0.4
        out[a : a + n] += [0.3 * rng.normal(size=n) * np.exp(-t * 60), 0.5 * kick, clap][i % 3]
    return out


@pytest.mark.parametrize(
    ("by", "live"), [(-12, "Off"), (2, "Off"), (7, "Off"), (12, "Off"), (7, "On"), (24, "On")]
)
def test_a_drum_over_a_chord_never_bursts(by: int, live: str) -> None:
    """Right before a hit there is little to read: what is there must not be blown up."""
    chord = sum(sung(n, 2, seed=n) for n in (45, 57, 60, 64)) / 4
    x = np.concatenate([chord + drums(2), np.zeros(RATE // 5)])
    y = Pitch(source="Anything", live=live, shift=by, **OFF).run(x)
    assert np.abs(y).max() < np.abs(x).max() * 10 ** (3 / 20)


@pytest.mark.parametrize("by", [-12, 12, 24])
def test_a_drum_behind_a_singer_is_not_made_louder(by: int) -> None:
    x = sung(60, 2.5) + drums(2.5)
    y = Pitch(shift=by, **OFF).run(x)
    assert np.abs(y).max() < np.abs(x).max() * 10 ** (3.5 / 20)


@pytest.mark.parametrize("by", [-5, 7, 12])
def test_a_hit_stays_sharp_and_in_its_place(by: int) -> None:
    n, late = RATE // 5, wait(source="Anything")
    t, x = np.arange(n) / RATE, np.zeros(RATE * 2)
    for a in range(RATE // 4, len(x) - n, RATE // 4):
        rng = np.random.default_rng(a)
        x[a : a + n] = 0.3 * rng.normal(size=n) * np.exp(-t * 90) + 0.3 * np.sin(1130 * t)
        x[a : a + n] *= np.exp(-t * 20)
    y = Pitch(source="Anything", shift=by, **OFF).run(np.concatenate([x, np.zeros(late)]))[0][late:]
    for a in range(RATE // 2, len(x) - n, RATE // 4):
        top = np.abs(y[a - 1000 : a + 2400]).max()
        assert top > 0.45 * np.abs(x[a : a + n]).max()
        assert np.abs(y[a - 1000 : a - 100]).max() < 0.1 * top
        assert np.abs(y[a - 100 : a + 200]).max() > 0.4 * top


@pytest.mark.parametrize("live", ["Off", "On"])
@pytest.mark.parametrize("source", ["Voice", "Low voice", "Instrument", "Anything"])
def test_dry_and_wet_arrive_together(source: str, live: str) -> None:
    """Nothing to correct, or only the dry sound: the same, later. Half of each: no comb."""
    x = np.random.default_rng(7).normal(size=RATE) * 0.1 + sung(57.3, 1)
    late = wait(source=source, live=live)
    assert late < (0.16 if source == "Anything" else 0.06) * RATE
    if live == "On":
        assert late < (0.05 if source == "Anything" else 0.01) * RATE
    for knobs in (OFF, {"tune": 0, "mix": 0.5}, {**HARD, "shift": 5, "mix": 0}):
        y = Pitch(source=source, live=live, **knobs).run(x)[0]
        assert level(y[late:] - x[: len(x) - late]) < level(x) - 60


def test_consonants_stay_as_they_were() -> None:
    hiss = np.diff(np.random.default_rng(2).normal(size=RATE // 8 + 1)) * 0.05
    x = np.concatenate([sung(57.4, 0.6), hiss, sung(60.4, 0.6)])
    late, a = wait(), int(0.6 * RATE)
    y = Pitch(**HARD).run(np.concatenate([x, np.zeros(RATE // 8)]))[0][late:]
    part = slice(a + RATE // 40, a + RATE // 10)
    assert level(y[part] - x[part]) < level(x[part]) - 40


def test_harmonies_sing_notes_of_the_key() -> None:
    x = sung(62, 1.2)  # D in C major: its third is F, three above
    alone = Pitch(scale="Major", **HARD).run(x)[0]
    both = Pitch(scale="Major", harm="Third up", h_level=1, h_wide=0, **HARD).run(x)[0]
    assert abs(np.median(heard((both - alone)[RATE // 3 :], 65, span=4)) - 65) < 0.1


def test_steps_are_on_the_beat() -> None:
    x = sung(57, 2.2)
    late = wait()
    y = Pitch(steps="Octaves", s_rate="1/4", **HARD).run(x)[0][late:]
    for beat in range(4):
        a = int((beat * 0.5 + 0.06) * RATE)
        want = 57 + 12 * (beat % 2)
        assert np.abs(heard(y[a : a + int(0.4 * RATE)], want, span=14) - want).max() < 0.2


def test_the_robot_has_one_note() -> None:
    notes = 55 + 7 * np.linspace(0, 1, RATE * 3 // 2)
    y = Pitch(robot="One note", r_note=50).run(sung(notes))[0]
    assert off_by(y, 50)[1] < 5


def test_the_tape_stops_and_comes_back() -> None:
    x = sung(57, 3)
    late = wait()
    fx = Pitch(**OFF)

    def hand(block: int) -> None:
        t = block * 512 / RATE
        fx.turn("tape", min(1, max(0, (t - 0.5) / 0.5)) if t < 1.5 else max(0, 1 - (t - 1.5) / 0.2))

    y = fx.run(x, moves=hand)[0]
    assert level(y[int(1.3 * RATE) : int(1.45 * RATE)]) < -80
    a = slice(int(2.2 * RATE), int(2.8 * RATE))
    assert level(y[late:][a] - x[a]) < level(x) - 60


@pytest.mark.parametrize(
    ("knob", "a", "b"),
    [
        ("shift", -5, 7),
        ("formant", 0, 7),
        ("tune", 0, 1),
        ("harm", "Off", "Third up"),
        ("whisper", 0, 0.5),
        ("robot", "Off", "One note"),
        ("mix", 0, 1),
        ("source", "Voice", "Anything"),
        ("live", "Off", "On"),
    ],
)
def test_no_knob_clicks(knob: str, a: float | str, b: float | str) -> None:
    x = sung(57.2, 2.5)

    def rough(y: Any) -> float:  # its sharpest corner
        return float(np.abs(np.diff(y[RATE // 4 : -RATE // 50], 3)).max())

    fx = Pitch(**{knob: a})
    y = fx.run(x, moves=lambda i: fx.turn(knob, b if i // 40 % 2 else a))[0]
    still = max(rough(Pitch(**{knob: v}).run(x)[0]) for v in (a, b))
    assert rough(y) < 2.5 * still


@pytest.mark.parametrize("source", ["Voice", "Anything"])
def test_blocks_of_any_size_sound_the_same(source: str) -> None:
    x = sung(57.3, 0.7)
    knobs = {"source": source, "shift": 4, "harm": "Fifth up", "twin": 0.5}
    assert np.array_equal(Pitch(**knobs).run(x, 512), Pitch(**knobs).run(x, 64))


@pytest.mark.parametrize("source", ["Voice", "Instrument", "Anything"])
def test_nothing_breaks_it_and_silence_is_silent(source: str) -> None:
    x = sung(57, 0.5)
    x[5000], x[9000], x[12000] = np.nan, np.inf, 1e9
    fx = Pitch(
        source=source, shift=7, harm="Third up", harm2="Octave down", twin=1, whisper=0.3, grit=0.5
    )
    y = fx.run(np.concatenate([x, np.zeros(RATE)]))
    assert np.isfinite(y).all()
    fx.run(np.zeros(RATE * 6))
    assert np.abs(fx.run(np.zeros(4800))).max() < 1e-7


@pytest.mark.parametrize("rate", [44100, 96000, 192000])
def test_at_every_rate(rate: int) -> None:
    y = Pitch(rate, **HARD).run(sung(57.3, 1, rate))[0]
    assert off_by(y, 57, rate)[0] < 3
