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
    eng.studio.new("house", seed=5, key="A minor")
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
    out = studio.recorder.hum(sing(TUNE, 124), 4, 0, 124, 0.5)
    song = studio.project
    clip = next(c for c in song.clips if c.id == out["clip"])
    assert len(song.clips) == before + 1
    assert (clip.lane, clip.start, clip.bars) == (4, 0, 2)
    assert song.rack[int(out["channel"])].name == "Lead"
    pattern = song.pattern(clip.pattern)
    assert pattern is not None and pattern.name == "Hum 1"
    assert len(pattern.roll[str(out["channel"])]) == len(out["times"]) == 8
    assert out["key"] == "A minor" and not out["added"]


def test_it_never_covers_a_clip(studio: Studio, tmp_path: Path) -> None:
    out = studio.recorder.hum(sing(TUNE, 124), 0, 0, 124, 0.5)
    song = studio.project
    others = [c for c in song.clips if c.lane == out["lane"] and c.id != out["clip"]]
    assert all(c.start >= 2 or c.start + c.bars <= 0 for c in others)
    assert [f.name for f in tmp_path.rglob("Hum*.wav")] == ["Hum voice 1.wav"]


def test_a_hum_switches_to_its_recording_and_back_and_splits(studio: Studio) -> None:
    out = studio.recorder.hum(sing(TUNE, 124), 7, 0, 124, 0.5)
    was, sounds = len(studio.project.clips), len(studio.project.rack)
    on = studio.recorder.voice(out["clip"])
    song = studio.project
    voice = song.pattern(on["pattern"])
    assert on["voice"] and voice is not None and voice.hum["twin"] == out["pattern"]
    ch = next(iter(voice.rows))
    assert Path(song.rack[int(ch)].sound).name == "Hum voice 1.wav" and voice.rows[ch][0] == 100
    off = studio.recorder.voice(out["clip"])
    assert off["pattern"] == out["pattern"] and not off["voice"]
    split = studio.recorder.voice(out["clip"], split=True)
    song = studio.project
    assert len(song.clips) == was + 1 and len(song.rack) == sounds + 1  # one channel for it all
    a = next(c for c in song.clips if c.id == out["clip"])
    b = next(c for c in song.clips if c.id == split["split"])
    assert (a.start, a.bars) == (b.start, b.bars) and a.lane != b.lane
    assert a.pattern == out["pattern"] and b.pattern == voice.id
    with pytest.raises(ValueError, match="no recording"):
        studio.recorder.voice(next(c.id for c in song.clips if c.id not in (a.id, b.id)))


def test_a_song_of_fls_own_sounds_plays_the_recording_on_a_new_fl_channel(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fruitylang.studio import assets

    out = studio.recorder.hum(sing(TUNE, 124), 7, 0, 124, 0.5)
    song = studio.project.model_copy(deep=True)
    song.rack = []  # its sounds are FL's: the patterns name FL's channels
    studio.put(song.model_dump())
    fl = [{"index": i, "name": f"FL {i}"} for i in range(9)]
    loaded: list[Path] = []

    def load(path: Path) -> None:
        loaded.append(path)
        fl.append({"index": len(fl), "name": path.stem})

    monkeypatch.setattr(studio, "channels", lambda: list(fl))
    monkeypatch.setattr(assets, "load_into_fl", load)
    on = studio.recorder.voice(out["clip"])
    voice = studio.project.pattern(on["pattern"])
    assert on["voice"] and voice is not None and list(voice.rows) == ["9"]
    assert [p.name for p in loaded] == ["Hum voice 1.wav"] and not studio.project.rack
    studio.recorder.voice(out["clip"])  # and back to its notes, with nothing loaded again
    assert len(loaded) == 1


def test_the_recording_lines_up_with_the_notes() -> None:
    import io

    import numpy as np
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    data = sing([(4, 4, 60), (8, 8, 64)], 120, late=0.0)
    tune = heard_at(data, 120)
    raw, rate = soundfile.read(io.BytesIO(hum.cut(data, tune.zero, 2.0)))  # pyright: ignore
    loud = np.abs(np.asarray(raw)).reshape(len(raw), -1).max(axis=1)
    assert len(raw) == 2 * rate
    first = float(np.argmax(loud > 0.1)) / rate
    assert abs(first - tune.notes[0][0] * 0.125) < 0.09


def heard_at(data: bytes, tempo: float) -> hum.Tune:
    return hum.transcribe(hum.load(data), tempo, 0.5)


def test_without_an_instrument_it_brings_keys(studio: Studio) -> None:
    song = studio.project.model_dump()
    song["rack"] = song["rack"][:5]  # the drums
    song["patterns"] = [p for p in song["patterns"] if not {*p["roll"], *p["notes"]} - set("01234")]
    left = {p["id"] for p in song["patterns"]}
    song["clips"] = [c for c in song["clips"] if c["pattern"] in left]
    studio.put(song)
    out = studio.recorder.hum(sing(TUNE, 124), 6, 0, 124, 0.5)
    assert out["added"] and studio.project.rack[int(out["channel"])].name == "Keys"


def test_a_track_with_notes_lends_its_sound(studio: Studio) -> None:
    song = studio.project
    lane = next(i for i, x in enumerate(song.lanes) if x.name == "Chords")
    out = studio.recorder.hum(sing(TUNE, 124), lane, 0, 124, 0.5)
    assert studio.project.rack[int(out["channel"])].name == "Chords" and out["from"] == lane


def test_an_empty_track_hums_in_the_nearest_tracks_sound(studio: Studio) -> None:
    song = studio.project.model_dump()
    lead = next(i for i, x in enumerate(song["lanes"]) if x["name"] == "Lead")
    song["clips"] = [c for c in song["clips"] if c["lane"] != lead]
    studio.put(song)
    out = studio.recorder.hum(sing(TUNE, 124), lead, 0, 124, 0.5)
    chords = next(i for i, x in enumerate(studio.project.lanes) if x.name == "Chords")
    assert studio.project.rack[int(out["channel"])].name == "Chords" and out["from"] == chords


@pytest.mark.parametrize("free", [True, False])
@pytest.mark.parametrize("key", [A_MINOR, (4, "minor"), (2, "dorian"), (0, "major")])
def test_every_note_is_the_nearest_one_of_the_key(key: tuple[int, str], free: bool) -> None:
    from fruitylang.studio import genres

    root, scale = key
    own = [root + d for d in genres.SCALES[scale]]
    beside = [n for n in range(root, root + 12) if n not in own]
    tune = [48 + own[0], 48 + beside[1], 48 + own[2], 48 + own[4], 48 + beside[3], 48 + own[3]]
    tune += [48 + own[4], 48 + own[0]]
    data = sing([(i * 4, 3, n) for i, n in enumerate(tune)], 124)
    got = [int(n) for *_, n, _ in heard(data, 0.5, free=free, key=key).notes]
    assert len(got) == len(tune)
    assert all((n - root) % 12 in genres.SCALES[scale] for n in got)
    octave = got[0] - tune[0]
    assert all(abs(g - octave - t) <= 1 for g, t in zip(got, tune, strict=True))


@pytest.mark.parametrize("free", [True, False])
def test_a_singer_who_is_off_half_the_time_isnt_moved(free: bool) -> None:
    tune = [57, 58, 60, 61, 64, 66, 68, 69]
    data = sing([(i * 4, 3, n) for i, n in enumerate(tune)], 124, tuning=0.15)
    got = heard(data, 0.5, free=free, key=A_MINOR)
    assert got.moved % 12 == 0
    notes = [int(n) % 12 for *_, n, _ in got.notes]
    assert [notes[i] for i in (0, 2, 4, 7)] == [9, 0, 4, 9]  # what was right stays
    assert notes[1] in (9, 11) and notes[3] in (0, 2) and notes[5] in (5, 7) and notes[6] in (7, 9)


def test_nearest_is_by_what_was_sung() -> None:
    a_minor = {9, 11, 0, 2, 4, 5, 7}
    assert [hum.nearest(p, a_minor) for p in (60.7, 61.3, 61.0, 63.4, 66.6)] == [60, 62, 60, 64, 67]


def test_a_songs_key_in_any_scale() -> None:
    assert [hum.key_of(k) for k in ("D dorian", "Am", "Bb minor", "C", "")] == [
        (2, "dorian"), A_MINOR, (10, "minor"), (0, "major"), None]  # fmt: skip
