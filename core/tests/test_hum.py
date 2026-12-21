"""The H button: a hummed tune becomes the right notes, on the beat and in the song's key."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.studio import hum
from fruitylang.studio.service import Studio

from .conftest import make_engine
from .singer import sing

A_MINOR = (9, "minor")
TUNE = [
    (0, 4, 57), (4, 4, 60), (8, 2, 64), (10, 2, 62), (12, 4, 60), (16, 6, 57), (22, 2, 55),
    (24, 8, 57),
]  # fmt: skip


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    eng.studio.new("house", seed=5)
    yield eng.studio
    eng.close()
    fl.stop()


def heard(data: bytes, zero: float, **kw: Any) -> hum.Tune:
    return hum.transcribe(hum.load(data), 124, zero, **kw)


def steps(tune: hum.Tune) -> list[tuple[int, int, int]]:
    return [(int(a), int(b), int(n) % 12) for a, b, n, _ in tune.notes]


@pytest.mark.parametrize("tuning", [0.0, 0.3, -0.35])
def test_a_hummed_tune_comes_out_note_for_note(tuning: float) -> None:
    got = heard(sing(TUNE, 124, tuning=tuning), 0.5, key=A_MINOR)
    assert steps(got) == [(s, d, n % 12) for s, d, n in TUNE]
    assert (got.first, got.bars, got.key) == (0, 2, "A minor")


def test_a_tune_sung_in_another_key_moves_into_the_songs() -> None:
    got = heard(sing([(s, d, n + 3) for s, d, n in TUNE], 124), 0.5, key=A_MINOR)
    assert [n for *_, n in steps(got)] == [n % 12 for *_, n in TUNE]


def test_a_tune_sung_over_the_song_lands_where_it_was_sung() -> None:
    bar = 240 / 124
    got = heard(sing(TUNE, 124, lead=0.5 + 1.5 * bar), 0.5 - 2 * bar, free=False, key=A_MINOR)
    assert got.first == 3 and got.notes[0][0] == 8


def test_the_same_note_sung_twice_is_two_notes() -> None:
    got = heard(sing([(i * 4, 3, 60) for i in range(4)], 124), 0.5, key=(0, "major"))
    assert [s for s, *_ in steps(got)] == [0, 4, 8, 12]


def test_a_quiet_room_is_no_tune() -> None:
    noise = sing([(0, 4, 60)], 124, breath=0.0)
    quiet = hum.load(noise) * 1e-5
    with pytest.raises(ValueError, match="No tune"):
        hum.transcribe(quiet, 124, 0.5)
    with pytest.raises(ValueError, match="recording"):
        hum.load(b"not a wav")


def test_it_lands_on_the_track_with_the_lead_playing_it(studio: Studio) -> None:
    before = len(studio.project.clips)
    out = studio.recorder.hum(sing(TUNE, 124), 7, 0, 124, 0.5)
    song = studio.project
    clip = next(c for c in song.clips if c.id == out["clip"])
    assert len(song.clips) == before + 1
    assert (clip.lane, clip.start, clip.bars) == (7, 0, 2)
    assert song.rack[int(out["channel"])].name == "Lead"
    pattern = song.pattern(clip.pattern)
    assert pattern is not None and pattern.name == "Hum 1"
    assert len(pattern.roll[str(out["channel"])]) == len(out["times"]) == 8
    assert out["key"] == "A minor" and not out["added"]


def test_it_never_covers_a_clip_and_leaves_no_recording(studio: Studio, tmp_path: Path) -> None:
    out = studio.recorder.hum(sing(TUNE, 124), 0, 0, 124, 0.5)
    song = studio.project
    others = [c for c in song.clips if c.lane == out["lane"] and c.id != out["clip"]]
    assert all(c.start >= 2 or c.start + c.bars <= 0 for c in others)
    assert not list(tmp_path.rglob("*.wav"))


def test_without_an_instrument_it_brings_keys(studio: Studio) -> None:
    song = studio.project.model_dump()
    song["rack"] = song["rack"][:5]  # the drums
    song["patterns"] = [p for p in song["patterns"] if not {*p["roll"], *p["notes"]} - set("01234")]
    left = {p["id"] for p in song["patterns"]}
    song["clips"] = [c for c in song["clips"] if c["pattern"] in left]
    studio.put(song)
    out = studio.recorder.hum(sing(TUNE, 124), 6, 0, 124, 0.5)
    assert out["added"] and studio.project.rack[int(out["channel"])].name == "Keys"
