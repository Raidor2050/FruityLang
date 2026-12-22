"""FruityLang's files in its own folder, on any drive (keeping.py)."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

from fruitylang import keeping


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("FRUITY_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "me"))
    monkeypatch.setenv("HOME", str(tmp_path / "me"))
    monkeypatch.setenv("TMP", "x")
    monkeypatch.setenv("TEMP", "x")
    monkeypatch.setattr(tempfile, "tempdir", None)
    songs = tmp_path / "me" / "FruityLang" / "Projects" / "a song"
    songs.mkdir(parents=True)
    (songs / "a song 1.flp").write_bytes(b"FLhd" * 999)
    return tmp_path / "me" / "FruityLang"


def test_temporary_files_go_into_our_folder(home: Path) -> None:
    keeping.begin()
    assert Path(tempfile.gettempdir()) == home / "cache" / "tmp"
    old = home / "cache" / "tmp" / "left.wav"
    old.write_bytes(b"x")
    os.utime(old, (time.time() - 3 * keeping.DAY,) * 2)
    keeping.begin()
    assert not old.exists()


def test_sweep_takes_only_what_we_unpacked(tmp_path: Path) -> None:
    for name in ("_MEI1", "_MEI2", "_MEI3"):
        (tmp_path / name / ("fruitylang" if name != "_MEI2" else "other")).mkdir(parents=True)
        os.utime(tmp_path / name, (1e9, 1e9))
    assert keeping.sweep(tmp_path, tmp_path / "_MEI3") == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["_MEI2", "_MEI3"]


def test_places_it_cant_go(home: Path, tmp_path: Path) -> None:
    full = tmp_path / "there" / "FruityLang"
    full.mkdir(parents=True)
    (full / "mine.txt").write_text("x")
    for bad in ("songs", str(full), str(home), str(home / "in it")):
        with pytest.raises(ValueError, match=r"."):
            keeping.check(bad)


@pytest.mark.skipif(sys.platform != "win32", reason="a junction is Windows' own")
def test_moving_keeps_every_path_working(home: Path, tmp_path: Path) -> None:
    to = tmp_path / "other drive"
    to.mkdir()
    assert keeping.move(str(to), [])["moving"] == str(to / "FruityLang")
    end = time.monotonic() + 40
    log = to / "FruityLang-move" / "log.txt"
    while time.monotonic() < end and not log.exists():
        time.sleep(0.2)
    assert "moved" in log.read_text(encoding="utf-8-sig")
    song = home / "Projects" / "a song" / "a song 1.flp"
    assert song.read_bytes() == b"FLhd" * 999
    assert Path(os.path.realpath(home)) == to / "FruityLang"
    with pytest.raises(ValueError, match="moved"):
        keeping.check(str(tmp_path / "third"))
