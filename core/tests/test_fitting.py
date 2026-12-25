"""Clips in the playlist's tempo and key, in their own, or as the track above."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import soundfile

from fruitylang.studio import fitting, keys, model

RATE = 44100


class Studio:
    def __init__(self, song: model.Project) -> None:
        self.project, self.lock = song, contextlib.nullcontext()

    def key(self) -> str:
        return self.project.key

    def put(self, doc: dict[str, Any]) -> None:
        self.project = model.Project.model_validate(doc)


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keys, "fruity_home", lambda: tmp_path / "home")


def beat(path: Path, bpm: float, bars: int, first: float = 0.0, root: float = 220) -> str:
    """Four on the floor and a minor chord, at that tempo."""
    n = int((bars * 240 / bpm + first) * RATE)
    t = np.arange(n) / RATE
    x = sum(np.sin(2 * np.pi * root * r * t) for r in (1, 1.189, 1.498, 2)) * 0.05
    for k in range(bars * 4):
        s = t[t >= first + k * 60 / bpm] - first - k * 60 / bpm
        x[n - len(s) :] += (
            0.6 * np.sin(2 * np.pi * (50 * s + 4 * (1 - np.exp(-s * 40)))) * np.exp(-s * 14)
        )
    soundfile.write(path, np.stack([x, x], 1), RATE)
    return str(path)


def song(**more: Any) -> model.Project:
    lead = [(0.0, 4.0, 69, 100), (4.0, 4.0, 72, 100), (8.0, 4.0, 76, 100), (12.0, 4.0, 71, 100)]
    return model.Project.model_validate(
        {
            "name": "x", "tempo": 120, "key": "A minor",
            "rack": [{"name": "Lead", "sound": "a.fst"}, {"name": "Kick", "sound": "k.wav"}],
            "patterns": [
                {"id": "p1", "bars": 1, "roll": {"0": lead}, "rows": {"1": [100, 0, 0, 0] * 4}}
            ],
            "clips": [{"id": "a", "pattern": "p1", "lane": 0, "start": 0, "bars": 4},
                      {"id": "b", "pattern": "p1", "lane": 0, "start": 4, "bars": 4}],
        } | more
    )  # fmt: skip


def fit(s: Studio, **body: Any) -> list[dict[str, Any]]:
    return fitting.fit(cast("Any", s), body)["told"]


def lead(p: model.Pattern) -> list[tuple[float, float, int, int]]:
    return p.roll["0"]


def test_notes_keep_their_own_tempo_and_come_back() -> None:
    s = Studio(song())
    old = s.project.model_copy(deep=True)
    s.project.tempo = 90
    fitting.born(old, s.project)
    fit(s, clips=["a"], tempo="own")
    a, b = s.project.clips
    pa = s.project.pattern(a.pattern)
    assert b.pattern == "p1" and pa is not None and pa.id != "p1"  # the other one stays
    assert a.bars == 3 and lead(pa)[1][0] == 3  # 4 bars of 120 last as long as 3 of 90
    assert len(lead(pa)) == 16  # what repeated is written out
    fit(s, clips=["a"], tempo="song")
    back = s.project.pattern(s.project.clips[0].pattern)
    assert back is not None and [n[0] for n in lead(back)] == [i * 4.0 for i in range(16)]
    assert s.project.clips[0].bars == 4


def test_a_clip_that_grows_stops_at_the_next_and_remembers() -> None:
    s = Studio(song())
    old = s.project.model_copy(deep=True)
    s.project.tempo = 160
    fitting.born(old, s.project)
    fit(s, clips=["a"], tempo="own")
    assert s.project.clips[0].bars == 4
    fit(s, clips=["a"], tempo="song")
    assert s.project.clips[0].bars == 4


def test_the_songs_key_and_its_own() -> None:
    s = Studio(song())
    now = keys.change(s.project, "C minor", "A minor", {0: "Lead", 1: "Kick"})
    s.project = now
    up = [n[2] for n in lead(now.patterns[0])]
    assert up == [72, 75, 79, 74]
    fit(s, clips=["a"], key="own")
    one = s.project.pattern(s.project.clips[0].pattern)
    assert one is not None and [n[2] for n in lead(one)] == [69, 72, 76, 71]
    assert [n[2] for n in lead(s.project.patterns[0])] == up
    s.project = keys.change(s.project, "D minor", "C minor", {0: "Lead", 1: "Kick"})
    one = s.project.pattern(s.project.clips[0].pattern)
    assert one is not None and [n[2] for n in lead(one)] == [69, 72, 76, 71]  # it keeps it
    fit(s, clips=["a"], key="song")
    one = s.project.pattern(s.project.clips[0].pattern)
    assert one is not None and [n[2] for n in lead(one)] == [74, 77, 81, 76]


def test_notes_from_elsewhere_move_the_shortest_way() -> None:
    assert fitting.steps_between("C major", "A minor") == 0
    assert fitting.steps_between("A minor", "C minor") == 3
    assert fitting.steps_between("C major", "E minor") == -5
    assert fitting.steps_between("G major", "F major") == -2


def test_a_recording_in_the_songs_tempo_and_back(tmp_path: Path) -> None:
    path = beat(tmp_path / "loop.wav", 100, 4)
    s = Studio(song(
        rack=[{"name": "Loop", "sound": path, "cut": True}],
        patterns=[{"id": "p", "bars": 5, "rows": {"0": [100] + [0] * 79}}],
        clips=[{"id": "a", "pattern": "p", "lane": 0, "start": 0, "bars": 4.8}],
    ))  # fmt: skip
    told = fit(s, clips=["a"], tempo="song", key="song")[0]
    ins, clip = s.project.rack[0], s.project.clips[0]
    assert abs(told["own_tempo"] - 100) < 0.2 and told["own_key"]
    assert clip.bars == 4 and s.project.patterns[0].bars == 4
    assert abs(soundfile.info(ins.sound).duration - 8) < 0.02
    assert ins.source == path
    s.project.tempo = 110
    assert fitting.follow(s.project)
    assert abs(soundfile.info(s.project.rack[0].sound).duration - 4 * 240 / 110) < 0.02
    assert s.project.clips[0].bars == 4
    fit(s, clips=["a"], tempo="own", key="own")
    assert s.project.rack[0].sound == path
    assert abs(s.project.clips[0].bars - 9.6 * 110 / 240) < 0.05


def test_match_the_track_above(tmp_path: Path) -> None:
    under = beat(tmp_path / "under.wav", 100, 4, first=0.11, root=246.94)  # B minor
    s = Studio(song(
        rack=[*song().model_dump()["rack"], {"name": "Loop", "sound": under, "cut": True}],
        patterns=[*song().model_dump()["patterns"],
                  {"id": "p", "bars": 5, "rows": {"2": [100] + [0] * 79}}],
        clips=[{"id": "a", "pattern": "p1", "lane": 0, "start": 0, "bars": 8},
               {"id": "c", "pattern": "p", "lane": 2, "start": 1, "bars": 4.9}],
    ))  # fmt: skip
    told = fit(s, clips=["c"], above=True)[0]
    ins, clip = s.project.rack[2], next(c for c in s.project.clips if c.id == "c")
    assert told["above"] == "Pattern" and told["tempo"] == 120
    assert ins.pitch == fitting.steps_between(told["own_key"], "A minor")
    first = (clip.start - clip.offset) * 2 + 0.11 * ins.stretch  # seconds
    assert abs((first / 0.5 + 0.5) % 1 - 0.5) < 0.06  # its first beat is on a beat
    with pytest.raises(ValueError, match="track above"):
        fit(s, clips=["a"], above=True)


def test_drums_and_short_sounds_say_so(tmp_path: Path) -> None:
    path = tmp_path / "hit.wav"
    soundfile.write(path, np.zeros(9000) + 0.1, RATE)
    s = Studio(song(
        rack=[{"name": "Hit", "sound": str(path), "cut": True}],
        patterns=[{"id": "p", "bars": 1, "rows": {"0": [100] + [0] * 15}}],
        clips=[{"id": "a", "pattern": "p", "lane": 0, "start": 0, "bars": 1}],
    ))  # fmt: skip
    with pytest.raises(ValueError, match="too short"):
        fit(s, clips=["a"], tempo="song")
    with pytest.raises(ValueError, match="No clear key"):
        fit(s, clips=["a"], key="song")


def test_what_a_name_says() -> None:
    assert fitting._named("Dusty Keys 92bpm F#m") == (92, "F# minor")
    assert fitting._named("Pad_128 BPM_C maj") == (128, "C major")
    assert fitting._named("A long walk") == (0, "")


def test_next_to_silence_has_no_key_and_no_tempo(tmp_path: Path) -> None:
    path = tmp_path / "quiet.wav"
    soundfile.write(path, np.zeros(RATE * 8), RATE)
    assert fitting.hear(str(path), 120) == {"tempo": 0.0, "key": "", "first": 0.0}


def test_a_page_that_never_heard_of_it_doesnt_wipe_the_first_tempo() -> None:
    s = Studio(song())
    old = s.project.model_copy(deep=True)
    s.project.tempo = 90
    fitting.born(old, s.project)
    sent = s.project.model_copy(deep=True)
    for p in sent.patterns:
        p.own = model.Own()
    fitting.born(s.project, sent)
    assert [p.own.tempo for p in sent.patterns] == [p.own.tempo for p in s.project.patterns]
    assert sent.patterns[0].own.tempo == 120
