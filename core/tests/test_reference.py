"""The song screen: keys, Camelot codes, links, and Send to Playlist."""

# pyright: basic

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import pytest

from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.studio import midi, reference
from fruitylang.studio.service import Studio

from .conftest import make_engine


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    yield eng.studio
    eng.close()
    fl.stop()


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("Em", "E minor"),
        ("C-sharp minor", "C# minor"),
        ("Db major", "C# major"),
        ("Bbm", "A# minor"),
        ("A", "A major"),
        ("", ""),
        ("purple", ""),
    ],
)
def test_keys_are_read_however_they_are_written(text: str, key: str) -> None:
    assert reference.key_name(text) == key


def test_camelot_codes() -> None:
    assert reference.camelot("A minor") == "8A"
    assert reference.camelot("C major") == "8B"
    assert reference.camelot("E minor") == "9A"
    assert reference.camelot("C# minor") == "12A"
    assert reference.camelot("") == ""


@pytest.mark.parametrize(
    "text",
    [
        "https://www.youtube.com/watch?v=JGwWNGJdvx8",
        "https://youtu.be/JGwWNGJdvx8?t=10",
        "https://www.youtube.com/embed/JGwWNGJdvx8",
        "https://www.youtube.com/shorts/JGwWNGJdvx8",
        "look at https://m.youtube.com/watch?feature=share&v=JGwWNGJdvx8 please",
    ],
)
def test_a_video_is_found_in_any_youtube_link(text: str) -> None:
    assert reference.video_id(text) == "JGwWNGJdvx8"


def test_plain_words_are_not_a_video() -> None:
    assert reference.video_id("shape of you") == ""


def test_genres_are_guessed_from_names_and_tempo() -> None:
    assert reference.guess_genre(["UK drill"], 142) == "drill"
    assert reference.guess_genre(["deep house"], 124) == "house"
    assert reference.guess_genre([], 174) == "dnb"


def test_the_midi_file_reads_back_the_same() -> None:
    data = reference.midi_file(
        96.0,
        [
            ("Drums", True, [(0.0, 0.25, 36, 110), (1.0, 0.25, 38, 100)]),
            ("Bass", False, [(0.0, 1.0, 37, 90), (2.0, 0.5, 40, 90)]),
        ],
    )
    song = midi.parse(data)
    assert song.tempo == pytest.approx(96.0, abs=0.01)
    names = [p.name for p in song.parts]
    assert names == ["Drums", "Bass"]
    drums, bass = song.parts
    assert drums.channel == 9  # MIDI channel 10
    assert [n.pitch for n in drums.notes] == [36, 38]
    assert [n.pitch for n in bass.notes] == [37, 40]
    assert bass.notes[1].tick == 2 * song.ppq // 4  # times are in sixteenths


def test_send_to_playlist_lands_new_tracks_with_the_song_noted(studio: Studio) -> None:
    lanes = {c.lane for c in studio.project.clips}
    patterns = {p.id for p in studio.project.patterns}
    out = reference.sketch(
        studio,
        {
            "title": "Some Song",
            "artist": "Someone",
            "key": "C# minor",
            "to": "D# minor",
            "tempo": 96,
            "genre": "trap",
            "parts": ["drums", "bass", "chords", "melody"],
            "bars": 8,
            "video": "JGwWNGJdvx8",
        },
    )
    song = studio.project
    new = [p for p in song.patterns if p.id not in patterns]
    assert new, "no patterns were added"
    assert all(p.source["title"] == "Some Song" for p in new)
    assert all(p.source["key"] == "C# minor" and p.source["to"] == "D# minor" for p in new)
    assert {p.source["part"] for p in new} >= {"Drums", "Bass"}
    clips = [c for c in song.clips if c.pattern in {p.id for p in new}]
    assert clips and all(c.lane >= out["lane"] for c in clips)
    assert out["lane"] > max(lanes, default=-1)


def test_send_to_playlist_needs_a_part(studio: Studio) -> None:
    with pytest.raises(ValueError, match="part"):
        reference.sketch(
            studio, {"title": "X", "key": "A minor", "genre": "house", "parts": ["kazoo"]}
        )


def test_an_answer_with_a_stray_line_after_it_still_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    says = [b'{"a": 1}\n<!-- 12 ms -->\n', b"<html>busy</html>"]
    monkeypatch.setattr(
        reference.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(says.pop(0))
    )
    assert reference._get("https://notes.test/one") == {"a": 1}
    with pytest.raises(ValueError, match=r"notes\.test gave no clear answer"):
        reference._get("https://notes.test/two")
