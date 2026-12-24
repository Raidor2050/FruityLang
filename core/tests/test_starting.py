"""The first steps of a blank song."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import starting, suite
from fruitylang.studio.service import Studio


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Studio]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / "home"))
    e = Engine(fake_client_factory(), fake=True)
    yield e.studio
    e.close()


needs_sound = pytest.mark.skipif(not suite.plugins(), reason="needs FruityLang's plugins")


@needs_sound
def test_every_kit_and_every_sound_for_chords_is_there() -> None:
    for genre in starting.KITS:
        kit = starting.kit(genre)
        assert [p["part"] for p in kit["parts"]] == list(starting.PARTS)
        assert all(Path(p["sound"]).is_file() for p in kit["parts"])
        assert 40 <= kit["tempo"] <= 300
    assert [k["full"] for k in starting.kit("")["keys"]] == [f for _, f in starting.KEYS]


@needs_sound
def test_a_groove_and_chords_go_on_the_playlist(studio: Studio) -> None:
    studio.new()
    out = starting.begin(studio, {
        "genre": "trap", "tempo": 140, "bars": 2,
        "hits": {"kick": [[0, 110], [20, 90]], "hat": [[i, 80] for i in range(0, 32, 2)],
                 "clap": []},
        "chords": [[60, 63, 67], [58, 62, 65], [56, 60, 63]],
    })  # fmt: skip
    song = studio.project
    assert song.tempo == 140 and len(song.clips) == len(out["clips"]) == 2
    drums, chords = song.patterns[-2:]
    assert (drums.bars, chords.bars) == (2, 4)
    assert [r.name for r in song.rack] == ["Kick", "Hat", "Soul keys"]
    assert drums.rows["0"][20] == 90 and sum(map(bool, drums.rows["1"])) == 16
    notes = chords.roll["2"]
    assert len(notes) == 12 and [n[2] for n in notes[-3:]] == [56, 60, 63]  # the last one is held
    assert {c.lane for c in song.clips} == {0, 1} and all(c.bars == 8 for c in song.clips)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"hits": {"kick": [[16, 100]]}},
        {"hits": {"gong": [[0, 100]]}},
        {"hits": {"kick": [[0, 100]]}, "tempo": 9},
        {"hits": {"kick": [[0, 100]]}, "genre": "nope"},
        {"hits": [1]},
    ],
)
def test_what_makes_no_sense_changes_nothing(studio: Studio, body: dict[str, Any]) -> None:
    before = studio.project.model_dump_json()
    with pytest.raises(ValueError):
        starting.begin(studio, body)
    assert studio.project.model_dump_json() == before
