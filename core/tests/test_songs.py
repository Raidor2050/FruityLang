"""Saving songs, and what happens to the open one when another takes its place."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import songs

from .test_record import AUTH
from .test_record import app as app


def _put(engine: Any, name: str, note: int = 60) -> None:
    engine.studio.put(
        {
            **engine.studio.project.model_dump(),
            "name": name,
            "patterns": [{"id": "p", "name": "P", "bars": 1, "roll": {"0": [[0, 4, note, 90]]}}],
            "clips": [{"id": "c", "pattern": "p", "lane": 0, "start": 0, "bars": 1}],
        }
    )


def test_a_song_is_saved_opened_and_knows_when_it_changed(app: Any) -> None:
    client, engine = app

    def save(**body: Any) -> dict[str, Any]:
        return client.post("/api/v1/project/save", json=body, headers=AUTH).json()["result"]

    def state() -> dict[str, Any]:
        return client.get("/api/v1/project", headers=AUTH).json()["result"]["song"]

    _put(engine, "One")
    assert state() == {"path": "", "changed": True}
    one = Path(save()["path"])
    assert one == songs.folder() / "One.flang" and state() == {"path": str(one), "changed": False}
    _put(engine, "One", 62)
    assert state()["changed"]
    save()
    assert songs.read(one).patterns[0].roll["0"][0][2] == 62
    assert songs.read(songs.folder() / "Backup" / "One.flang").patterns[0].roll["0"][0][2] == 60

    two = Path(save(name="Two")["path"])  # another name: both stay
    assert one.is_file() and two.is_file() and engine.studio.project.name == "Two"
    _put(engine, "One", 70)  # named like a song that isn't this one
    assert save()["exists"] == "One" and songs.read(one).patterns[0].roll["0"][0][2] == 62
    assert save(replace=True)["saved"] and songs.read(one).patterns[0].roll["0"][0][2] == 70

    client.post("/api/v1/project/new", json={}, headers=AUTH)
    assert state() == {"path": "", "changed": False}  # blank: nothing to ask about
    kept = client.get("/api/v1/project/list", headers=AUTH).json()["result"]
    assert [s["name"] for s in kept["songs"]] == ["One", "Two"] and kept["kept"] == []
    got = client.post("/api/v1/project/load", json={"path": str(two)}, headers=AUTH)
    assert got.status_code == 200 and engine.studio.project.name == "Two"
    assert state() == {"path": str(two), "changed": False}


def test_a_song_you_did_not_save_is_put_aside(app: Any) -> None:
    client, engine = app
    _put(engine, "Loose")
    client.post("/api/v1/project/new", json={"genre": "house"}, headers=AUTH)
    listed = client.get("/api/v1/project/list", headers=AUTH).json()["result"]
    assert [s["name"] for s in listed["kept"]] == ["Loose"]
    assert client.get("/api/v1/project", headers=AUTH).json()["result"]["song"]["changed"]


def test_the_saved_song_is_remembered_after_a_restart(app: Any) -> None:
    _, engine = app
    _put(engine, "Stay")
    engine.studio.songbox.save()
    again = songs.Songs(engine.studio)
    assert again.path == engine.studio.songbox.path and not again.changed()
    Path(again.path).unlink()  # removed in Explorer: then it isn't saved
    assert again.changed()


def test_damaged_and_foreign_files_are_left_alone(app: Any, tmp_path: Path) -> None:
    client, engine = app
    _put(engine, "Here")
    bad = songs.folder() / "Bad.flang"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{", encoding="utf-8")
    other = tmp_path / "else" / "Other.flang"
    other.parent.mkdir()
    other.write_text("{}", encoding="utf-8")
    for path in (bad, other, songs.folder() / "Gone.flang"):
        r = client.post("/api/v1/project/load", json={"path": str(path)}, headers=AUTH)
        assert r.status_code == 400
    assert engine.studio.project.name == "Here" and bad.read_text(encoding="utf-8") == "{"


@pytest.mark.parametrize("name", ["con", "NUL.x", "a/b:c", "  . "])
def test_any_name_makes_a_file(name: str) -> None:
    path = songs.file_for(name)
    assert path.parent == songs.folder() and not songs.WINDOWS.fullmatch(path.stem)


def test_a_file_that_is_no_song_is_not_opened_as_an_empty_one(tmp_path: Path) -> None:
    for body in ("{}", "[]", "7", '{"name": "x"}'):
        (tmp_path / "x.flang").write_text(body)
        with pytest.raises(ValueError, match="isn't a FruityLang song"):
            songs.read(tmp_path / "x.flang")
