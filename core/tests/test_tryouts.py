"""Tryouts: several arrangements on one tape, the song untouched until one is picked."""

# pyright: basic

from __future__ import annotations

import itertools
import random
from collections.abc import Iterator
from pathlib import Path

import pytest

from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.studio import arrange, model
from fruitylang.studio.service import Studio
from fruitylang.studio.tryouts import GAP, Try, Tryouts

from .conftest import make_engine


def _song(autos: bool = False) -> model.Project:
    song = model.Project(name="Demo")
    for n in ("Kick", "Snare", "Hat", "Bass", "Lead"):
        song.rack.append(model.Instrument(name=n, sound="x"))
    song.patterns = [
        model.Pattern(
            id="p", name="Loop", bars=2,
            rows={"0": [100, 0, 0, 0] * 8, "1": ([0] * 4 + [100] + [0] * 3) * 4, "2": [80, 0] * 16},
            roll={"3": [(0, 4, 36, 100), (16, 4, 38, 100)],
                  "4": [(0, 2, 72, 90), (24, 2, 75, 90)]},
        )
    ]  # fmt: skip
    song.clips = [model.Clip(id="c", pattern="p", lane=0, start=0, bars=8)]
    if autos:
        song.automation = [
            model.Automation(
                id="a1",
                name="Cutoff",
                target=model.Target(on="mixer", index=1, param="volume"),
                points=[(0, 0.2, 0), (16, 0.8, 0)],
                bars=4,
            )
        ]
    return model.Project.model_validate(song.model_dump())


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    s = eng.studio
    yield s
    eng.close()
    fl.stop()


def _made(song: model.Project, studio: Studio, seed: int = 1) -> Tryouts:
    tr = studio.tryouts
    tr.make(song, studio.names(), random.Random(seed))
    return tr


def _tape_clips(tr: Tryouts, i: int) -> list[model.Clip]:
    t = tr.tries[i]
    return [c for c in tr.tape.clips if t.first <= c.start < t.first + t.bars]


def test_the_songs_own_arrangement_comes_first_then_five_new_ones(studio: Studio) -> None:
    song = _song()
    tr = _made(song, studio)
    assert [t.new for t in tr.tries] == [False] + [True] * 5
    assert tr.tries[0].arr.name == "Arrangement 1" and tr.song == "Demo" and tr.at is None
    assert len({t.arr.name for t in tr.tries}) == 6 and len({t.arr.id for t in tr.tries}) == 6
    assert tr.tape.name == "Demo tryouts"


def test_the_ones_on_the_tape_dont_overlap_and_leave_a_gap(studio: Studio) -> None:
    tr = _made(_song(autos=True), studio)
    spans = [(t.first, t.first + t.bars) for t in tr.tries]
    assert spans[0][0] == 0
    for (_, end), (nxt, _) in itertools.pairwise(spans):
        assert nxt >= end + GAP and nxt % 4 == 0
    assert spans[-1][1] <= model.MAX_BARS
    for i, t in enumerate(tr.tries):
        clips = _tape_clips(tr, i)
        assert len(clips) == len(t.arr.clips)
        assert all(c.start + c.bars <= t.first + t.bars for c in clips)
    marks = [(s.name, s.start, s.bars) for s in tr.tape.sections]
    assert marks == [(t.arr.name, t.first, t.bars) for t in tr.tries]


def test_every_one_has_tracks_of_its_own(studio: Studio) -> None:
    tr = _made(_song(), studio)
    lanes = [{c.lane for c in _tape_clips(tr, i)} for i in range(len(tr.tries))]
    for a, b in itertools.pairwise(lanes):
        assert not a & b
    assert all(c.lane < len(tr.tape.lanes) for c in tr.tape.clips)
    assert len(tr.tape.lanes) >= 8


def test_automation_ids_and_names_are_unique_on_the_tape(studio: Studio) -> None:
    song = _song(autos=True)
    arrange.add(song, "Copy", copy=True)
    tr = _made(song, studio)
    autos = tr.tape.automation
    assert len(autos) >= 2
    assert len({a.id for a in autos}) == len(autos)
    assert len({a.name for a in autos}) == len(autos)
    assert len({c.id for c in tr.tape.clips}) == len(tr.tape.clips)


def test_the_patterns_the_tape_needs_are_there(studio: Studio) -> None:
    tr = _made(_song(), studio)
    have = {p.id for p in tr.tape.patterns}
    assert {c.pattern for c in tr.tape.clips} <= have
    assert {c.pattern for t in tr.tries for c in t.arr.clips} <= have
    assert tr.tape.arrangement == "tape" and len(tr.tape.arrangements) == 1


def test_making_them_leaves_the_song_alone(studio: Studio) -> None:
    song = _song(autos=True)
    before = song.model_dump()
    studio.put(before)
    rev = studio.rev
    tr = _made(song, studio)
    assert song.model_dump() == before
    assert studio.project.model_dump() == before and studio.rev == rev
    tr.start(seed=3)
    assert studio.project.model_dump() == before and studio.rev == rev
    state = tr.state()
    assert state["song"] == "Demo" and state["open"] is False and len(state["tries"]) == 6
    assert {"id", "name", "new", "bars", "sections", "missing"} <= set(state["tries"][0])


def test_when_the_tape_is_full_the_rest_are_left_out(studio: Studio) -> None:
    song = _song()
    tries = []
    for i in range(4):
        arr = model.Arrangement(id=f"x{i}", name=f"X{i}", lanes=[model.Lane()])
        arr.clips = [model.Clip(id=f"c{i}", pattern="p", lane=0, start=0, bars=150)]
        tries.append(Try(arr, arr.name, True))
    tr = studio.tryouts
    tr._lay_out(song, song.patterns, tries)
    assert [t.arr.id for t in tr.tries] == ["x0", "x1", "x2"]
    assert tr.tries[-1].first + tr.tries[-1].bars <= model.MAX_BARS - GAP
    assert len(tr.tape.sections) == 3


def test_using_a_new_one_adds_exactly_one_arrangement(studio: Studio) -> None:
    song = _song(autos=True)
    studio.put(song.model_dump())
    tr = _made(song, studio)
    t = tr.tries[2]
    out = tr.use(2)
    now = studio.project
    assert out["saved"] and len(now.arrangements) == 2 and now.arrangement == t.arr.id
    assert now.arrangements[0].name == "Arrangement 1" and not t.new
    assert len(now.clips) == len(t.arr.clips)
    assert sorted((c.pattern, c.lane, c.start, c.bars) for c in now.clips) == sorted(
        (c.pattern, c.lane, c.start, c.bars) for c in t.arr.clips
    )
    assert {c.pattern for c in now.clips} <= {p.id for p in now.patterns}
    names = [a.name for a in now.all_automation()]
    assert len(names) == len(set(names))
    assert len({a.id for a in now.all_automation()}) == len(names)
    kept = next(a for a in now.every() if a.name == "Arrangement 1")
    assert kept.clips == song.clips, "the song's own arrangement is untouched"
    assert tr.state()["tries"][2]["new"] is False


def test_using_one_the_song_has_only_opens_it(studio: Studio) -> None:
    song = _song()
    arrange.add(song, "Second", copy=True)
    song = model.Project.model_validate(song.model_dump())
    studio.put(song.model_dump())
    tr = _made(song, studio)
    assert [t.new for t in tr.tries[:2]] == [False, False]
    other = next(i for i, t in enumerate(tr.tries) if not t.new and t.arr.id != song.arrangement)
    tr.use(other)
    assert len(studio.project.arrangements) == len(song.arrangements)
    assert studio.project.arrangement == tr.tries[other].arr.id


@pytest.mark.parametrize("i", [-1, 6, 99])
def test_a_wrong_index_is_a_clean_error(studio: Studio, i: int) -> None:
    studio.put(_song().model_dump())
    tr = _made(_song(), studio)
    with pytest.raises(ValueError, match="no tryout"):
        tr.use(i)
    with pytest.raises(ValueError, match="no tryout"):
        tr.play(i)


def test_one_made_for_another_song_is_refused(studio: Studio) -> None:
    studio.put(_song().model_dump())
    tr = _made(_song(), studio)
    other = _song()
    other.name = "Another"
    studio.put(other.model_dump())
    with pytest.raises(ValueError, match="another song"):
        tr.use(1)
    assert len(studio.project.arrangements) == 1


def test_a_pattern_deleted_since_is_a_clean_error(studio: Studio) -> None:
    song = _song()
    studio.put(song.model_dump())
    tr = _made(song, studio)
    used = {c.pattern for c in tr.tries[1].arr.clips}
    tr.patterns = [p for p in tr.patterns if p.id not in used]
    with pytest.raises(ValueError, match="deleted"):
        tr.use(1)
    assert len(studio.project.arrangements) == 1


def test_playing_needs_the_tryouts_open_in_fl(studio: Studio) -> None:
    studio.put(_song().model_dump())
    tr = _made(_song(), studio)
    with pytest.raises(ValueError, match="aren't open"):
        tr.play(0)


def test_play_loops_that_one_and_jumping_keeps_the_bar(studio: Studio) -> None:
    studio.put(_song().model_dump())
    tr = _made(_song(), studio)
    tr.opened = True
    studio.files.title = lambda: tr.tape.name  # type: ignore[method-assign]
    try:
        assert tr.play(1, 2) == {"at": 1, "bar": 2}
        assert tr.tape.span == (tr.tries[1].first, tr.tries[1].bars) and tr.player.playing
        assert tr.state()["playing"] and tr.state()["at"] == 1
        tr.player.bar = tr.tries[1].first + 3
        assert tr.play(3) == {"at": 3, "bar": 3}
        assert tr.tape.span == (tr.tries[3].first, tr.tries[3].bars)
        tr.stop()
        assert not tr.player.playing
    finally:
        tr.stop()
