"""Hearing yourself (plugins/src/mic.h, host.cpp): a made-up microphone, no device, no speakers."""

from __future__ import annotations

import ctypes
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import model, suite
from fruitylang.studio.here import Here

RATE = 48000
pytestmark = pytest.mark.skipif(suite.dll() is None, reason="the sound engine isn't built")


def floats(x: Any) -> Any:
    return x.ctypes.data_as(ctypes.POINTER(ctypes.c_float))


class Bench:
    """The engine without speakers: what it would play is pulled, the microphone in it."""

    def __init__(self) -> None:
        self.d = suite.dll()
        self.units: list[Any] = []
        self.keep: list[Any] = []
        self.block = 480

    def unit(self, name: str) -> Any:
        i = next(n for n, p in enumerate(suite.plugins()) if p["id"] == name)
        self.units.append(self.d.lang_new(i, float(RATE)))
        return self.units[-1]

    def rack(self, *buses: dict[str, Any], tracks: list[tuple[Any, int]] | None = None) -> None:
        """Mixer tracks: {"fx": units, "vol", "pan", "mute"}. tracks: (wave, where it goes)"""
        rows, tracks = (suite.BusIn * max(1, len(buses)))(), tracks or []
        for row, b in zip(rows, buses, strict=False):
            units = b.get("fx", [])
            fx = (ctypes.c_void_p * max(1, len(units)))(*units)
            mix = (ctypes.c_float * max(1, len(units)))(*[1.0] * len(units))
            row.fx = ctypes.cast(fx, ctypes.POINTER(ctypes.c_void_p))
            row.mix = ctypes.cast(mix, ctypes.POINTER(ctypes.c_float))
            row.many, row.vol, row.pan = len(units), b.get("vol", 1.0), b.get("pan", 0.0)
            row.mute = int(b.get("mute", False))
            self.keep += [fx, mix]
        ins = (suite.TrackIn * max(1, len(tracks)))()
        for r, (wave, bus) in zip(ins, tracks, strict=False):
            r.wave, r.vol, r.bus = wave, 0.78, bus
        self.d.lang_rack(ins, len(tracks), rows, len(buses))

    def mic(
        self, x: Any, bus: int = 0, rate: float = RATE, out: float = RATE, packet: float = 10,
        jitter: float = 0, room: float = 0, away: float = 6, how: int = 0,
    ) -> None:  # fmt: skip
        x = np.asarray(x, np.float32)
        self.d.lang_mic(-1, None)
        self.d.lang_mic_trial(out, packet, jitter, room, away, how)
        self.d.lang_mic_gain(1.0)
        self.d.lang_mic_fake(floats(x), len(x), rate)
        self.d.lang_mic(bus, None)

    def pull(self, n: int) -> Any:
        x = np.zeros((2, n), np.float32)
        for at in range(0, n, self.block):
            m = min(self.block, n - at)
            self.d.lang_render(floats(x[0, at:]), floats(x[1, at:]), m)
        assert np.isfinite(x).all()
        return x

    def state(self) -> tuple[int, float, float, int]:
        """(how it goes, the peak, ms to the speakers, times it ran dry)"""
        to = (ctypes.c_float * 4)()
        self.d.lang_mic_state(to)
        return int(to[0]), to[1], to[2], int(to[3])

    def close(self) -> None:
        self.d.lang_mic(-1, None)
        self.d.lang_rack((suite.TrackIn * 1)(), 0, (suite.BusIn * 1)(), 0)
        for u in self.units:
            self.d.lang_free(u)
        self.d.lang_mic_fake(None, 0, 0.0)
        self.d.lang_mic_trial(0.0, 10.0, 0.0, 0.0, 5.0, 0)


@pytest.fixture
def b() -> Any:
    bench = Bench()
    bench.rack({}, {}, {})
    yield bench
    bench.close()


def tone(hz: float, seconds: float, loud: float = 0.3, rate: float = RATE) -> Any:
    return loud * np.sin(2 * np.pi * hz * np.arange(round(rate * seconds)) / rate)


def voice(
    hz: float, seconds: float, loud: float, parts: tuple[float, ...], sway: float = 0.0,
    seed: int = 1,
) -> Any:  # fmt: skip
    """A sung note: its own wobble, some breath, and vibrato that comes in late."""
    rng, n = np.random.default_rng(seed), round(RATE * seconds)
    t = np.arange(n) / RATE
    wob = np.convolve(rng.normal(size=n), np.ones(4800) / 4800, "same")
    f = hz * (1 + wob / wob.std() * 0.004 + sway * np.sin(34.6 * t) * np.minimum(1, t / 0.5))
    ph = 2 * np.pi * np.cumsum(f) / RATE
    y = sum(a * np.sin((i + 1) * ph + i) for i, a in enumerate(parts))
    env = np.minimum(1, t / 0.05) * np.minimum(1, (seconds - t) / 0.1)
    return loud * (y / np.abs(y).max() + 0.01 * rng.normal(size=n)) * env


def test_it_goes_into_its_track_and_nowhere_else(b: Bench) -> None:
    b.mic(tone(440, 20), 1)
    b.pull(RATE // 2)
    tracks, buses = (ctypes.c_float * 1)(), (ctypes.c_float * 3)()
    b.d.lang_now(tracks, 0, buses, 3)
    b.pull(4800)
    b.d.lang_now(tracks, 0, buses, 3)
    assert buses[1] == pytest.approx(0.3, abs=0.01) and buses[2] == 0
    assert buses[0] == pytest.approx(0.3, abs=0.01)  # the master, through which everything goes
    state, peak, _, dry = b.state()
    assert (state, dry) == (2, 0) and peak == pytest.approx(0.3, abs=0.01)


def test_the_strip_has_it(b: Bench) -> None:
    b.mic(tone(440, 60), 1)
    b.pull(RATE // 2)
    plain = np.abs(b.pull(4800)).max(1)
    assert plain == pytest.approx([0.3, 0.3], abs=0.01)
    b.rack({}, {"vol": 0.5}, {})
    assert np.abs(b.pull(4800)).max(1) == pytest.approx([0.15, 0.15], abs=0.01)
    b.rack({}, {"pan": -1.0}, {})
    left, right = np.abs(b.pull(4800)).max(1)
    assert left > 0.25 and right < 1e-3
    b.rack({}, {"mute": True}, {})
    assert np.abs(b.pull(4800)).max() == 0
    b.d.lang_mic(2, None)  # another track: softly out, softly in, the same microphone
    x = b.pull(4800)
    assert np.abs(x[:, 2400:]).max() == pytest.approx(0.3, abs=0.01)


def test_it_goes_through_the_effects(b: Bench) -> None:
    fx = b.unit("voicenox")
    b.rack({}, {"fx": [fx]}, {})
    b.mic(tone(440, 20), 1)
    b.pull(RATE // 2)
    dry = b.state()[2]
    got = b.pull(RATE)
    assert np.abs(got).max() > 0.01
    b.rack({}, {}, {})
    b.pull(4800)
    plain = b.pull(RATE)
    assert np.abs(got[0] - plain[0]).max() > 0.05  # it isn't as it went in
    assert dry - b.state()[2] > 1  # and the wait that is told has the effect's own in it


def test_an_effect_on_it_hurries_and_no_other_does(b: Bench) -> None:
    """VoiceNox waits under half as long while someone hears themselves through it."""
    one, two = b.unit("voicenox"), b.unit("voicenox")
    b.rack({}, {"fx": [one]}, {"fx": [two]})
    b.mic(tone(440, 20), 1)
    b.pull(RATE)
    quick = b.state()[2]
    b.d.lang_mic(-1, None)
    b.pull(4800)
    b.mic(tone(440, 20), 0)
    b.pull(RATE)
    bare = b.state()[2]
    assert 5 < quick - bare < 14  # 22 ms and more with the knob alone


def test_no_waiting_for_slower_tracks(b: Bench) -> None:
    """Another track has a plugin that looks ahead. Who sings on a track of their own isn't held
    back for it."""
    none = np.zeros(100, np.float32)
    wave = b.d.lang_wave(floats(none), floats(none), 100, 48000.0)
    slow = b.unit("voicenox")
    b.rack({}, {}, {"fx": [slow]}, tracks=[(wave, 2)])
    b.mic(tone(440, 20), 1)
    b.pull(RATE)
    alone = b.state()[2]
    b.rack({}, {}, {"fx": [slow]}, tracks=[(wave, 2), (wave, 1)])  # now someone plays along
    b.pull(RATE)
    assert alone < 13 and b.state()[2] > alone + 15
    b.d.lang_wave_free(wave)


@pytest.mark.parametrize(
    ("rate", "out", "packet", "block", "how", "most"),
    [
        (48000.0, 48000, 10.0, 480, 0, 12.0),  # a PC: one packet and a little
        (48000.0, 48000, 3.0, 144, 0, 6.5),
        (44100.0, 48000, 10.0, 480, 0, 13.0),
        (48000.0, 48000, 2.667, 256, 2, 10.0),  # a Mac
    ],
)
def test_the_wait_is_short_and_as_told(
    b: Bench, rate: float, out: int, packet: float, block: int, how: int, most: float
) -> None:
    x = np.zeros(round(rate * 12))
    hits = [round(rate * (s + 0.123)) for s in range(1, 11)]
    for h in hits:
        x[h - 12 : h + 13] = 0.5 * np.hanning(25)
    b.block = block
    b.mic(x, 0, rate, out, packet, how=how)
    got = np.abs(b.pull(out * 11)[0])
    for h in hits[3:-1]:
        t = h / rate
        part = got[round(t * out) : round((t + 0.2) * out)]
        ms = part.argmax() / out * 1000
        assert ms < most
        assert ms == pytest.approx(b.state()[2], abs=0.7)
    assert b.state()[3] == 0


@pytest.mark.parametrize(
    ("said", "off", "out", "packet", "how"),
    [
        (44100, 1.0003, 48000, 10.0, 0),
        (48000, 0.9997, 48000, 10.0, 0),
        (96000, 1.0003, 44100, 10.0, 0),
        (48000, 0.9997, 96000, 5.0, 2),
    ],
)
def test_two_clocks_never_click(
    b: Bench, said: int, off: float, out: int, packet: float, how: int
) -> None:
    """Three minutes of clocks that are three to six times further apart than most real ones: they
    slip past each other by several packets. A plain tone stays one, without a gap or an edge."""
    b.block = out // 100
    b.mic(tone(1000, 1, 0.2, said), 0, said * off, out, packet, jitter=0.5, how=1 | how)
    b.pull(out * 2)
    turn = 2 * np.cos(2 * np.pi * 1000 * off / out)
    for at in range(18):
        x = b.pull(out * 10)[0]
        assert np.abs(x[2:] + x[:-2] - turn * x[1:-1]).max() < 1.5e-3, at
        level = np.abs(x[: len(x) // b.block * b.block].reshape(-1, b.block)).max(1)
        # it asks a few times whether that tone is a howl, and is told no
        assert np.median(level) == pytest.approx(0.2, abs=0.01)
    state, _, ms, dry = b.state()
    assert state == 2 and dry == 0 and ms < 2 * packet + 12


def test_a_packet_that_never_comes_in_time(b: Bench) -> None:
    """Up to 25 ms late, far more than was ever seen: it runs dry, waits longer, and that is all.
    No edge in the sound, no number that isn't one."""
    b.mic(tone(300, 1, 0.3), 0, jitter=25.0, how=1)
    b.pull(RATE // 2)
    x = b.pull(RATE * 20)[0]
    first = b.state()[3]
    assert np.abs(np.diff(x)).max() < 0.3 * 2 * np.pi * 300 / RATE * 1.6
    b.pull(RATE * 20)
    last = b.state()[3]
    assert first > 0 and last - first <= first


def test_on_and_off_are_soft(b: Bench) -> None:
    b.mic(tone(200, 30, 0.4), 1)
    edge = 0.4 * 2 * np.pi * 200 / RATE
    x = [b.pull(RATE)]
    b.d.lang_mic(-1, None)
    x.append(b.pull(4800))
    assert b.state()[0] == 0 and np.abs(x[1][:, 1200:]).max() < 1e-4
    b.d.lang_mic(1, None)
    x.append(b.pull(4800))
    assert np.abs(np.diff(np.concatenate(x, axis=1))).max() < edge * 1.5
    assert np.abs(x[2]).max() > 0.3


def test_a_bump_does_not_hurt(b: Bench) -> None:
    x = np.random.default_rng(1).normal(size=RATE * 3) * 0.001
    x[RATE * 2 : RATE * 2 + 2000] = tone(70, 2000 / RATE, 1.0)
    b.mic(x, 0)
    b.d.lang_mic_gain(8.0)
    assert np.abs(b.pull(RATE * 3)).max() <= 0.81
    assert b.state()[0] == 2


def test_loud_singing_is_no_howl(b: Bench) -> None:
    dark, bright, soft = (1, 0.25, 0.08), (0.6, 1, 0.8, 0.9, 0.3, 0.2), (1, 0.05, 0.01)
    for parts in (dark, bright, soft):
        for hz in (110, 220, 440, 880):
            for sway in (0.0, 0.02):
                b.mic(np.concatenate([np.zeros(RATE // 2), voice(hz, 2.5, 0.95, parts, sway)]), 1)
                b.pull(RATE * 3)
                assert b.state()[0] == 2, (parts, hz, sway)


def test_a_tone_that_grows_is_a_howl(b: Bench) -> None:
    t = np.arange(RATE * 4) / RATE
    x = np.clip(1e-4 * 10 ** (3 * t) * np.sin(2 * np.pi * 2310 * t), -1, 1)
    b.mic(x, 1)
    gone = None
    for i in range(400):
        y = b.pull(480)
        if gone is None and b.state()[0] == 3:
            gone = i
        if gone is not None and i > gone + 3:
            assert np.abs(y).max() == 0
    assert gone is not None and gone < 200
    assert b.state()[0] == 3
    b.d.lang_mic(1, None)  # switched on again
    assert b.state()[0] == 2


@pytest.mark.parametrize(
    ("room", "how"), [(0.5, 4), (0.5, 0), (1.5, 4), (4.0, 4), (1.2, 0), (2, 0)]
)
def test_a_room_that_howls(b: Bench, room: float, how: int) -> None:
    """What comes out of the speakers goes into the microphone again. Below 1 it is only a room."""
    b.mic(np.random.default_rng(3).normal(size=RATE * 6) * 0.003, 1, jitter=0.3, room=room, how=how)
    loud = 0
    for _ in range(600):
        loud += bool(np.abs(b.pull(480)).max() > 0.3)
    assert b.state()[0] == (3 if room > 1 else 2)
    assert loud < 150  # a second and a half at the very most


def test_a_track_that_goes_and_comes(b: Bench) -> None:
    b.mic(tone(440, 30), 2)
    b.pull(RATE // 2)
    b.rack({}, {})
    assert np.abs(b.pull(4800)).max() == 0  # and not on some other track instead
    b.rack({}, {}, {})
    assert np.abs(b.pull(4800)).max() > 0.25
    fx = b.unit("voicenox")
    b.rack({}, {}, {"fx": [fx]})
    b.pull(4800)
    b.d.lang_free(b.units.pop())  # an effect that is thrown away while it sounds
    b.pull(4800)
    b.d.lang_mic(0, None)
    b.pull(4800)
    assert b.state()[0] == 2


def test_states(b: Bench) -> None:
    b.d.lang_mic_trial(float(RATE), 10.0, 0.0, 0.0, 5.0, 0)
    assert b.state()[0] == 0
    b.d.lang_mic(1, None)  # nothing made up, and no device is touched while a test pulls
    b.pull(4800)
    assert b.state() == (1, 0, 0, 0)
    b.d.lang_mic(-1, None)
    assert b.state()[0] == 0


def test_microphones_can_be_listed() -> None:
    buf = ctypes.create_string_buffer(16384)
    suite.dll().lang_mics(buf, len(buf))
    rows = buf.value.decode("utf-8", "replace").splitlines()
    assert all(len(r.split("\t")) == 2 and r.split("\t")[0] for r in rows)


def test_a_song_file_never_has_it(b: Bench) -> None:
    """The same song, with someone singing and without: the same file, byte for byte. And after it
    they hear themselves again."""
    synth = next(n for n, p in enumerate(suite.plugins()) if p["kind"] == "instrument")
    nox = next(p for p in suite.plugins() if p["id"] == "voicenox")
    sound = str(suite.preset_file(suite.plugins()[synth], 0))
    song = model.Project(tempo=120, rack=[model.Instrument(name="A", sound=sound, insert=1)])
    song.patterns.append(model.Pattern(id="p", bars=1, roll={"0": [(0, 8, 60, 100)]}))
    song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=1))
    effect = model.Effect(name="VoiceNox", preset=str(suite.preset_file(nox, 0)))
    song.mixer["1"] = model.Strip(effects={"0": effect})
    song.mixer["2"] = model.Strip(effects={"0": effect.model_copy()})
    b.d.lang_mic_trial(0.0, 10.0, 0.0, 0.0, 5.0, 0)
    here = (
        Here()
    )  # one each: its plugins begin from nothing, and then what they do by chance is the same
    try:
        want = here.render(song, 120, 44100)
        b.mic(tone(440, 30), 1)
        here = Here()
        here.load(song)  # VoiceNox hurries now, and mustn't in the file
        got = here.render(song, 120, 44100)
        assert want.shape == got.shape and (want == got).all() and np.abs(got).max() > 0.01
        here.load(song)
        b.pull(4800)
        assert np.abs(b.pull(RATE // 2)).max() > 0.01 and b.state()[0] == 2
    finally:
        here.stop()
        here.rest()


# ── a device's channels as one (mic.h `Sides`) ────────────────────────────


def _one(x: Any, packet: int = 480) -> Any:
    """(samples, channels) as the microphone's thread makes one sound of them."""
    x = np.ascontiguousarray(x, np.float32)
    to = np.zeros(len(x), np.float32)
    made = suite.dll().lang_mic_sides
    made.restype = None
    made.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_double, ctypes.c_int,
                     ctypes.c_void_p]  # fmt: skip
    made(x.ctypes.data, len(x), x.shape[1], float(RATE), packet, to.ctypes.data)
    return to


def _loud(x: Any) -> float:
    return float(np.sqrt(np.mean(x[RATE // 2 :] ** 2)))


def test_channels_become_one() -> None:
    a, c, none = tone(220, 2), tone(523, 2), np.zeros(RATE * 2)
    hiss = np.random.default_rng(1).normal(size=(RATE * 2, 8)) * 1e-4
    level = _loud(a)
    alone = _one(np.stack([a], 1))
    assert np.array_equal(alone, a.astype(np.float32))
    for some in (
        [a, a],  # the same one on both sides: once, not twice as loud
        [a, none],  # on one side of a sound card: as loud as it is there
        [none, a],
        [a, -a],  # turned round on one side: they don't cancel
        [a, a * 0.9, a * 0.8, a * 0.7],  # four of them in a laptop's lid
        [none, none, none, none, none, none, a, none],
        [a, *[none] * 11],  # more than are looked at: the rest is stepped over
    ):
        x = np.stack(some, 1)
        x[:, :8] += hiss[:, : x.shape[1]]
        assert _loud(_one(x)) == pytest.approx(level, rel=0.02), len(some)
    both = _one(np.stack([a, c], 1))  # two people, one on each side
    assert _loud(both) == pytest.approx(float(np.hypot(level, _loud(c))), rel=0.02)
    assert np.abs(_one(np.stack([none, none], 1))).max() == 0


def test_channels_change_without_a_click() -> None:
    a = tone(220, 4)
    first = np.arange(len(a)) < RATE * 2
    got = _one(np.stack([a * first, a * ~first], 1))
    edge = 0.3 * 2 * np.pi * 220 / RATE
    # where the sound itself jumps from one side to the other there is an edge in what came in
    there = np.abs(np.arange(len(a) - 1) - RATE * 2) < 3
    assert np.abs(np.diff(got))[~there].max() < edge * 1.5
    assert np.sqrt(np.mean(got[RATE * 3 :] ** 2)) == pytest.approx(_loud(a), rel=0.02)


def test_numbers_that_are_none_stay_outside() -> None:
    """A broken driver's: one of them in a reverb, and it would never sound again."""
    a = tone(220, 2)
    x = np.stack([a, a], 1).astype(np.float32)
    bad = x.copy()
    bad[1000], bad[2000], bad[3000], bad[4000] = np.nan, np.inf, -np.inf, 1e30
    got = _one(bad)
    assert np.isfinite(got).all()
    assert np.abs(got).max() < 0.31
    assert np.array_equal(got[RATE:], _one(x)[RATE:])
