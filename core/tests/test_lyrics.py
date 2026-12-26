"""The words of a song and the chords of a MIDI file, for the song screen."""

from __future__ import annotations

from typing import Any

import pytest

from fruitylang.studio import facts, lyrics, reference, tunes


def _row(
    name: str, artist: str, seconds: float, timed: str = "", plain: str = ""
) -> dict[str, Any]:
    return {"trackName": name, "artistName": artist, "duration": seconds, "albumName": "One",
            "syncedLyrics": timed, "plainLyrics": plain, "instrumental": False}  # fmt: skip


def test_times_are_read_from_the_words() -> None:
    text = "[ar:Somebody]\n[00:12.50]first line\n[01:02.25][00:30.00]comes twice\n[00:20.10]"
    assert lyrics.timed(text) == [
        [12.5, "first line"], [20.1, ""], [30.0, "comes twice"], [62.25, "comes twice"],
    ]  # fmt: skip


def test_the_row_that_is_this_song_is_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        _row("Another Tune", "Other People", 200, "[00:01.00]wrong"),
        _row("My Tune (Live)", "The Band", 420, "[00:01.00]long"),
        _row("My Tune", "The Band", 201, "[00:01.00]right"),
        _row("My Tune", "The Band", 200, plain="no times"),
    ]
    asked: list[Any] = []

    def answer(url: str, params: Any = None, timeout: float = 0) -> Any:
        asked.append(params)
        return rows

    monkeypatch.setattr(reference, "_get", answer)
    got = lyrics.find("My Tune", "The Band", 200)
    assert (got["kind"], got["lines"], got["album"]) == ("timed", [[1.0, "right"]], "One")
    assert asked == [{"track_name": "My Tune", "artist_name": "The Band"}]
    rows[:] = rows[3:]
    assert lyrics.find("My Tune", "The Band")["lines"] == [[None, "no times"]]
    rows[:] = []
    assert lyrics.find("My Tune", "The Band")["kind"] == ""


def test_no_connection_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*a: Any, **k: Any) -> Any:
        raise OSError("no route")

    monkeypatch.setattr(reference, "_get", broken)
    with pytest.raises(ValueError, match="can't be reached"):
        lyrics.find("My Tune")


def test_a_files_chords_are_read_bar_by_bar() -> None:
    def held(step: float, long: float, *pitches: int) -> list[list[float]]:
        return [[step, long, p, 90, 0, 0] for p in pitches]

    chords = [*held(0, 16, 60, 64, 67), *held(16, 8, 57, 60, 64), *held(24, 8, 53, 57, 60),
              *held(48, 16, 55, 59, 62, 65)]  # fmt: skip
    bass = [*held(0, 16, 36), *held(16, 8, 33), *held(24, 8, 41), *held(48, 16, 43)]
    drums = held(0, 1, 36, 38, 42, 46)
    tune = [[s, 1.0, p, 90, 0, 0] for s, p in ((2, 65), (6, 62), (18, 71))]  # passing notes
    parts = [{"part": "chords", "notes": chords}, {"part": "bass", "notes": bass},
             {"part": "drums", "notes": drums}, {"part": "melody", "notes": tune}]  # fmt: skip
    assert tunes.chart(parts) == [[0, "C"], [16, "Am"], [24, "F"], [32, ""], [48, "G7"]]
    assert tunes.chart([{"part": "drums", "notes": drums}]) == []


def test_sections_that_make_no_sense_are_left_out() -> None:
    got = facts.clean(
        '{"key": "A minor", "chords": ["Am", "F"], "writers": ["A. Writer"], "album": "One",'
        ' "sections": [{"name": "Verse", "chords": ["Am", "F", "C", "G"]},'
        ' {"name": "Chorus", "chords": ["what", "is", "this"]}, "no"]}'
    )
    assert got["sections"] == [{"name": "Verse", "chords": ["Am", "F", "C", "G"]}]
    assert got["writers"] == ["A. Writer"] and got["album"] == "One"
    assert facts.clean('{"key": "A minor"}')["sections"] == []
