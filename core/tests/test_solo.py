"""Solo on a playlist track: what plays, what FL is told, and what FL's own answer changes."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.studio import files, mirror, model
from fruitylang.studio.service import Studio

from .conftest import make_engine


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    eng.studio.new("house", seed=5)
    yield eng.studio
    eng.close()
    fl.stop()


def lanes(text: str) -> list[model.Lane]:
    return [model.Lane(mute="m" in x, solo="s" in x) for x in text.split(",")]


@pytest.mark.parametrize(
    ("text", "off"),
    [
        ("-,-,-", set[int]()),
        ("m,-,-", {0}),
        ("-,s,-", {0, 2}),
        ("s,s,m", {2}),
        ("sm,-,-", {0, 1, 2}),
    ],
)
def test_what_is_silent(text: str, off: set[int]) -> None:
    assert model.silent_lanes(lanes(text)) == off


def test_only_the_soloed_track_plays(studio: Studio) -> None:
    song = studio.project
    bar = next(c.start for c in song.clips if c.lane == 2)
    everything = song.song_bar(bar)
    song.lanes[2].solo = True
    alone = song.song_bar(bar)
    assert alone and set(alone) < set(everything)
    mine = {int(k) for c in song.clips if c.lane == 2 for k in _keys(song, c.pattern)}
    assert set(alone) <= mine


def _keys(song: model.Project, pid: str) -> list[str]:
    p = song.pattern(pid)
    return [*p.rows, *p.roll, *p.notes] if p else []


def test_an_older_song_does_not_look_changed(studio: Studio) -> None:
    song = studio.project
    before = files.fingerprint(song)
    song.lanes[0].solo = True
    assert files.fingerprint(song) != before
    song.lanes[0].solo = False
    assert files.fingerprint(song) == before


def test_it_can_be_asked_for_in_words(studio: Studio) -> None:
    studio.edit([{"do": "lane", "index": 2, "solo": True}])
    assert [i for i, x in enumerate(studio.project.lanes) if x.solo] == [2]


def _facts(on: list[bool]) -> Any:
    return {"clips": [], "tracks": [{"name": "", "on": x} for x in on]}


def _seen(song: model.Project, was: list[bool], now: list[bool]) -> list[str]:
    what: list[str] = []
    tracks: Any = mirror._tracks  # pyright: ignore[reportPrivateUsage]
    tracks(song, _facts(was), _facts(now), what)
    return what


def test_fl_answering_our_own_solo_changes_nothing() -> None:
    song = model.Project(lanes=lanes("-,s,-"))
    assert _seen(song, [True] * 3, [False, True, False]) == []
    assert [x.mute for x in song.lanes] == [False] * 3 and song.lanes[1].solo


def test_a_track_switched_on_in_fl_ends_the_solo_but_not_the_silence() -> None:
    song = model.Project(lanes=lanes("-,s,-"))
    assert _seen(song, [False, True, False], [True, True, False])
    assert [(x.mute, x.solo) for x in song.lanes] == [(False, False), (False, False), (True, False)]


@pytest.fixture
def sent(studio: Studio, monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, bool]]:
    """What FL is told, with FL having this song open."""
    out: list[tuple[int, bool]] = []

    def raw(op: str, args: dict[str, Any]) -> None:
        if op == "transport.set_tempo":
            return
        assert op == "playlist.mute"
        out.append((args["index"], args["on"]))

    def many(calls: list[tuple[str, dict[str, Any]]]) -> list[None]:
        return [raw(*c) for c in calls]

    monkeypatch.setattr(studio.engine, "raw", raw)
    monkeypatch.setattr(studio.engine, "many", many)
    monkeypatch.setattr(studio.engine, "fake", False)
    monkeypatch.setattr(studio.files, "ours", lambda: True)
    song = studio.project
    song.linked, song.built = "x.flp", studio.files.fingerprint(song)
    return out


def _solo(studio: Studio, on: bool = True, **more: Any) -> model.Project:
    old = studio.project
    new = old.model_copy(deep=True, update=more)
    new.lanes[1].solo = on
    studio.project = new
    studio.hand.follow(old, new, [])
    assert studio.hand.settle()
    return new


def test_fl_hears_of_a_solo_without_opening_the_song_again(
    studio: Studio, sent: list[tuple[int, bool]]
) -> None:
    others = [i + 1 for i in range(len(studio.project.lanes)) if i != 1]  # FL counts from 1
    _solo(studio)
    assert sent == [(i, True) for i in others]
    assert not studio.files.stale()
    sent.clear()
    _solo(studio, on=False)
    assert sent == [(i, False) for i in others] and not studio.files.stale()


def test_a_solo_next_to_other_changes_still_needs_the_song_written(
    studio: Studio, sent: list[tuple[int, bool]]
) -> None:
    _solo(studio, name="Another")
    assert studio.files.stale()
    studio.player.playing, studio.player.in_fl = True, True
    _solo(studio, on=False)
    _solo(studio)
    studio.player.playing = False
    assert sent and studio.files.stale()
