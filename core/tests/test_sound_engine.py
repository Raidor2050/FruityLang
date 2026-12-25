"""FruityLang's own sound engine (plugins/src/host.cpp), without speakers and without FL."""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.studio import model, suite
from fruitylang.studio.here import Here

RATE = 48000
pytestmark = pytest.mark.skipif(suite.dll() is None, reason="the sound engine isn't built")


def song(sound: str, clips: list[tuple[float, float]], **rack: Any) -> model.Project:
    row = [127] + [0] * 63
    return model.Project(
        tempo=120,
        rack=[model.Instrument(name="A", sound=sound, volume=0.78, **rack)],
        patterns=[model.Pattern(id="p", name="P", bars=4, rows={"0": row})],
        clips=[
            model.Clip(id=f"c{i}", pattern="p", lane=0, start=int(a), bars=int(n))
            for i, (a, n) in enumerate(clips)
        ],
    )


Hear = Callable[[model.Project, float, int], Any]


@pytest.fixture
def hear() -> Any:
    here, d = Here(), suite.dll()

    def run(p: model.Project, beat: float, n: int) -> Any:
        d.lang_rate(float(RATE))
        here.load(p)
        here.song(p, None, None, False, 120)
        here.play(beat)
        left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
        f = ctypes.POINTER(ctypes.c_float)
        d.lang_render(left.ctypes.data_as(f), right.ctypes.data_as(f), n)
        here.cut()
        return left

    yield run
    here.stop()
    here.rest()
    d.lang_rate(0.0)


def wav(path: Path, data: Any) -> str:
    soundfile.write(path, data, RATE, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    return str(path)


def test_a_recording_is_heard_from_the_middle(tmp_path: Path, hear: Hear) -> None:
    """It started two bars ago: playing from bar 3 takes it up there, not at its next note."""
    ramp = np.linspace(0, 0.5, RATE * 8, dtype=np.float32)
    p = song(wav(tmp_path / "take.wav", ramp), [(0, 4)], cut=True)
    start, middle = hear(p, 0.0, RATE * 5), hear(p, 8.0, RATE)
    assert np.allclose(middle[2000:RATE], start[RATE * 4 + 2000 : RATE * 5], atol=1e-4)
    assert abs(middle[0]) < 0.01  # it comes in softly, not with a click


def test_a_held_note_is_there_from_the_middle(hear: Hear) -> None:
    i = next(n for n, x in enumerate(suite.plugins()) if x["kind"] == "instrument")
    p = song(str(suite.preset_file(suite.plugins()[i], 0)), [(0, 4)])
    p.patterns[0].rows = {}
    p.patterns[0].roll = {"0": [(0, 64, 60, 100)]}
    assert np.abs(hear(p, 8.0, RATE)).max() > 0.001


def test_a_hit_lands_on_its_sample(tmp_path: Path, hear: Hear) -> None:
    click = np.zeros(4800, np.float32)
    click[0] = 1.0
    p = song(wav(tmp_path / "click.wav", click), [(1, 1)])
    p.patterns[0].rows, p.patterns[0].roll = {}, {"0": [(1.37, 1, 60, 127)]}
    got = np.abs(hear(p, 0.0, RATE * 3))
    at = (4 + 1.37 / 4) * 0.5 * RATE
    assert got.max() > 0.1 and abs(int(got.argmax()) - at) <= 1


def test_a_pitched_sample_stays_clean(tmp_path: Path, hear: Hear) -> None:
    """A 6 kHz tone a semitone up: almost nothing beside the tone itself."""
    t = np.arange(RATE * 2) / RATE
    p = song(wav(tmp_path / "tone.wav", (0.4 * np.sin(2 * np.pi * 6000 * t)).astype(np.float32)),
             [(0, 4)])  # fmt: skip
    p.patterns[0].rows, p.patterns[0].roll = {}, {"0": [(0, 64, 61, 127)]}
    got = hear(p, 0.0, RATE)[4096 : 4096 + 32768] * np.hanning(32768)
    power = np.abs(np.fft.rfft(got)) ** 2
    top = int(power.argmax())
    assert abs(top * RATE / 32768 - 6000 * 2 ** (1 / 12)) < 3
    rest = power.sum() - power[top - 8 : top + 9].sum()
    assert 10 * np.log10(rest / power.sum()) < -55


def test_speakers_and_keyboards_can_be_asked(hear: Hear) -> None:
    assert all(s["id"] and s["name"] for s in Here.speakers())
    assert Here.played() == []


def test_very_high_notes_never_break_the_engine() -> None:
    """The glass pen stood further than fully right up there: no number came out, and everything
    after it was silent until the next start."""
    import numpy as np

    from fruitylang.studio import catalog, model
    from fruitylang.studio.here import Here

    here = Here()
    if not here.able:
        pytest.skip("needs the built plugins")
    for name in ("Glass Pen", "The Stationery Shop"):
        try:
            path = catalog.sound(f"StationWagon: {name}")
        except (ValueError, FileNotFoundError):
            continue
        song = model.Project(tempo=120)
        song.rack.append(model.Instrument(name="S", sound=str(path), insert=1))
        roll = {"0": [(i * 2.0, 1.5, n, 100) for i, n in enumerate((96, 100, 108, 60))]}
        song.patterns.append(model.Pattern(id="p", bars=1, roll=roll))
        song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=1))
        x = here.render(song, 120.0, 44100)
        assert np.isfinite(x).all() and np.abs(x[44100:88200]).max() > 1e-3
