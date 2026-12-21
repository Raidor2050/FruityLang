"""The song screen's data: reading YouTube's lists, checking Claude's answer, keeping songs. No
network, no Claude: both are stood in for."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import facts, reference, songbook
from fruitylang.studio.levels import Meter


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))

    def nobody(*_: Any, **__: Any) -> Any:
        raise AssertionError("a test reached outside")

    monkeypatch.setattr(reference, "_get", nobody)
    monkeypatch.setattr(reference, "text", nobody)
    monkeypatch.setattr(facts, "ask", nobody)
    return tmp_path


def page(data: Any) -> str:
    return f"<script>var ytInitialData = {json.dumps(data)};</script>"


def video(vid: str, title: str, channel: str, length: str = "3:20", **more: Any) -> dict[str, Any]:
    return {
        "videoId": vid,
        "title": {"runs": [{"text": title}]},
        "ownerText": {"runs": [{"text": channel}]},
        "shortBylineText": {"runs": [{"text": channel}]},
        "lengthText": {"simpleText": length},
        **more,
    }


@pytest.mark.parametrize(
    ("full", "channel", "want"),
    [
        ("Some Band - Night Drive (Official Video)", "SomeBandVEVO", ("Night Drive", "Some Band")),
        ("Night Drive", "Some Band - Topic", ("Night Drive", "Some Band")),
        ("Night Drive - Some Band", "Some Band", ("Night Drive", "Some Band")),
        ("Some Band \u2013 Night Drive [4K Remaster]", "x", ("Night Drive", "Some Band")),
        ("Some Band ft. Other - Night Drive ft. Other", "x", ("Night Drive", "Some Band")),
    ],
)
def test_a_video_title_is_split_into_song_and_artist(
    full: str, channel: str, want: tuple[str, str]
) -> None:
    assert reference.split_title(full, channel) == want


def test_chords_are_read_and_moved() -> None:
    chords = reference.chord_names(["Bm7", "D", "F♯m7", "E/G#"])
    assert chords == ["Bm7", "D", "F#m7", "E"]
    assert reference.move_chords(chords, "F# minor", "A minor") == ["Dm7", "F", "Am7", "G"]
    assert reference.move_chords(["Am"], "A minor", "C major") == ["Am"]  # they share them
    assert reference.chord_names(["verse", "nothing", "C"]) == []


def test_results_keep_youtubes_order_without_adverts_and_lives() -> None:
    got = facts.read_results(
        page(
            {
                "a": [
                    {"videoRenderer": video("aaaaaaaaaa1", "Band - One", "Band")},
                    {"videoRenderer": {"videoId": "aaaaaaaaaa2", "title": {"simpleText": "Live"}}},
                    {"adSlotRenderer": {"x": 1}},
                    {"videoRenderer": video("aaaaaaaaaa3", "Band - Two", "Band", "1:02:03")},
                ]
            }
        )
    )
    assert [(r["title"], r["artist"], r["length"]) for r in got] == [
        ("One", "Band", "3:20"),
        ("Two", "Band", "1:02:03"),
    ]
    with pytest.raises(ValueError, match="changed"):
        facts.read_results("<html></html>")
    mix = {"playlistPanelVideoRenderer": video("aaaaaaaaaa4", "Band - Three", "Band")}
    assert facts.read_mix(page({"a": [mix]}))[0]["title"] == "Three"


def lockup(kind: str, cid: str, title: str, badge: str, lines: list[str]) -> dict[str, Any]:
    parts = [{"text": {"content": x}} for x in lines]
    meta = {"contentMetadataViewModel": {"metadataRows": [{"metadataParts": parts}]}}
    image = {"thumbnailViewModel": {"image": {"sources": [{"url": "https://i.ytimg.com/vi/x/a.jpg"}]},
             "overlays": [{"thumbnailBadgeViewModel": {"text": badge}}]}}  # fmt: skip
    return {
        "lockupViewModel": {
            "contentId": cid,
            "contentType": f"LOCKUP_CONTENT_TYPE_{kind}",
            "metadata": {
                "lockupMetadataViewModel": {"title": {"content": title}, "metadata": meta}
            },
            "contentImage": image,
        }
    }


def test_the_users_own_lists_are_read_with_what_is_known() -> None:
    facts.learn("One", "Band", key="Em", tempo=99.96)
    rows = facts.read_rows(
        [
            lockup("VIDEO", "aaaaaaaaaa1", "Band - One", "3:20", ["Band", "1M views"]),
            lockup("VIDEO", "aaaaaaaaaa1", "Band - One", "3:20", ["Band"]),  # watched twice
            lockup("VIDEO", "aaaaaaaaaa2", "A Short", "SHORTS", ["Band"]),
            {"playlistVideoRenderer": video("aaaaaaaaaa3", "Two", "Band - Topic")},
        ]
    )
    assert [(r["title"], r["key"], r["tempo"]) for r in rows] == [
        ("One", "E minor", 100.0),
        ("Two", "", None),
    ]
    lists = facts.read_playlists(
        [lockup("PLAYLIST", "PLabc", "Beats", "12 videos", []), rows and {"videoRenderer": {}}]
    )
    assert lists == [
        {"list": "PLabc", "title": "Beats", "count": "12 videos",
         "art": "https://i.ytimg.com/vi/x/a.jpg"}
    ]  # fmt: skip


def test_claudes_answer_is_checked() -> None:
    said = {"key": "F#m", "tempo": "116", "time": "4/4", "year": "in 2013", "chords": ["Bm7", "D"]}
    got = facts.clean(f"Sure: {json.dumps({**said, 'genres': 'disco', 'sources': 900})} done")
    assert (got["key"], got["tempo"], got["year"]) == ("F# minor", 116.0, "2013")
    assert got["genres"] == [] and got["seen"] == 0
    assert facts.clean('{"tempo": 9000}')["tempo"] is None
    with pytest.raises(ValueError):
        facts.clean("I don't know")


def test_only_the_button_asks_claude_and_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def listed(title: str, artist: str, _: Any) -> dict[str, Any]:
        asked.append("databases")
        return {**reference.blank(title, artist), "tempo": 116.0, "genres": ["disco"]}

    def ask(*_: Any) -> dict[str, Any]:
        asked.append("claude")
        return {"key": "F# minor", "tempo": 58.0, "chords": ["Bm7", "D"], "year": ""}

    monkeypatch.setattr(reference, "listed", listed)
    monkeypatch.setattr(facts, "ask", ask)
    assert facts.find("One", "Band", {})["tempo"] == 116.0
    assert facts.find("One", "Band", {}) and asked == ["databases"]
    got = facts.look("One", "Band", {})
    assert (got["key"], got["tempo"], got["chords"]) == ("F# minor", 116.0, ["Bm7", "D"])
    assert facts.find("One", "Band", {})["key"] == "F# minor"
    assert asked == ["databases", "claude"]


def test_the_users_ear_is_right() -> None:
    facts.keep("One", "Band", {"key": "A minor", "chords": ["Am", "F"], "tempo": 90})
    got = facts.learn("One", "Band", key="C major", tempo="junk")
    assert (got["key"], got["chords"], got["tempo"]) == ("C major", [], 90)


SONG: dict[str, Any] = {
    "title": "One: Two?", "artist": "Band", "key": "F# minor", "tempo": 116,
    "chords": ["Bm7", "D", "F#m7", "E"], "genre": "house", "video": "aaaaaaaaaa1", "bars": 8,
}  # fmt: skip


def test_the_library_keeps_a_song_as_midi(home: Path) -> None:
    from fruitylang.studio import midi

    row = songbook.save(SONG)
    at = home / "MIDI" / row["saved"]
    assert at.name == "Band - One Two"
    names = {f.name for f in at.iterdir()}
    assert {"song.json", "All parts.mid", "Drums.mid", "Bass.mid", "Chords.mid"} <= names
    assert (at / "Bass.mid").read_bytes()[:4] == b"MThd"
    assert midi.parse((at / "All parts.mid").read_bytes()).parts
    kept = songbook.rows()
    assert len(kept) == 1 and kept[0]["key"] == "F# minor" and kept[0]["chords"] == SONG["chords"]


def test_taking_a_song_out_leaves_the_users_files(home: Path) -> None:
    name = songbook.save(SONG)["saved"]
    mine = home / "MIDI" / name / "my idea.mid"
    mine.write_bytes(b"x")
    songbook.remove(name)
    assert mine.exists() and songbook.rows() == []
    assert [f.name for f in mine.parent.iterdir()] == ["my idea.mid"]
    for bad in ("..", "", "../x", "nothing"):
        with pytest.raises(ValueError):
            songbook.remove(bad)


def test_a_preview_has_every_part_in_the_new_key() -> None:
    got = reference.preview({**SONG, "to": "A minor"})
    assert [p["part"] for p in got["parts"]] == ["drums", "bass", "chords", "melody"]
    assert all(p["notes"] for p in got["parts"])
    bass = next(p for p in got["parts"] if p["part"] == "bass")
    assert {int(n[2]) % 12 for n in bass["notes"]} <= {9, 11, 0, 2, 4, 5, 7, 8}


def test_the_level_meter_follows_the_sound() -> None:
    meter = Meter(48000)
    t = np.arange(4800) / 48000
    assert sum(meter.levels()[:17]) == 0
    meter.feed(0.5 * np.sin(2 * np.pi * 60 * t))
    low = meter.levels()
    assert len(low) == 18 and max(low[:3]) == 255 and low[12] < 90 and low[17] == 255
    meter.feed(np.zeros(4800))
    assert sum(meter.levels()[:17]) == 0
