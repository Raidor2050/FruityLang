"""What five producers found when they battle-tested 0.9.0."""

# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportPrivateUsage=false

from __future__ import annotations

import io
import random
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile  # pyright: ignore[reportMissingTypeStubs]
from fastapi.testclient import TestClient

from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.flp import build as B
from fruitylang.flp import events as E
from fruitylang.flp import facts as F
from fruitylang.studio import arrange, edits, files, genres, midi, mirror, model

AUTH = {"X-Fruity-Token": "t"}


@pytest.fixture
def client(engine: Engine) -> TestClient:
    return TestClient(create_app(engine, "t"), raise_server_exceptions=False)


def _song(genre: str = "house") -> model.Project:
    return edits.apply(model.Project(), genres.compose(genre, seed=3))


# ── mute and solo in the mixer ────────────────────────────────────────────


def test_mute_and_solo_decide_what_is_silent() -> None:
    song = _song()
    used = sorted({str(r.insert) for r in song.rack if r.insert})
    one, two = used[:2]
    assert song.silent(one) is None  # nobody said anything: as FL has it
    song = edits.apply(song, [{"do": "strip", "insert": int(one), "solo": True}])
    assert song.silent(one) is False and song.silent(two) is True and not song.silent("0")
    song = edits.apply(song, [{"do": "strip", "insert": int(two), "mute": True}])
    song = edits.apply(song, [{"do": "strip", "insert": int(one), "solo": False}])
    assert song.silent(one) is False and song.silent(two) is True  # its own mute stays
    with pytest.raises(ValueError, match="master"):
        edits.apply(song, [{"do": "strip", "insert": 0, "solo": True}])


def test_mutes_reach_the_project_fl_opens_and_come_back() -> None:
    song = _song()
    used = sorted({r.insert for r in song.rack if r.insert})
    song = edits.apply(song, [{"do": "strip", "insert": used[0], "mute": True}])
    base = files.blank()
    data = B.build(files.to_song(song, base, 124.0, None), base, files.blank())
    read = F.facts(B.take_apart(E.parse(data)))["inserts"]
    assert [int(i) for i, s in read.items() if s["muted"]] == [used[0]]
    # unmuted in FL: the Studio follows
    now = {**read, str(used[0]): {**read[str(used[0])], "muted": False}}
    mirror._mixer(song, {"inserts": read}, {"inserts": now}, [])  # pyright: ignore
    assert song.mixer[str(used[0])].mute is False


def test_facts_kept_by_an_older_version_are_not_a_change() -> None:
    song, what = _song(), list[str]()
    new = {"0": {"name": "", "color": "", "volume": 0.8, "pan": 0.0, "muted": False, "effects": {}}}
    old = {"0": {k: v for k, v in new["0"].items() if k != "muted"}}
    mirror._mixer(song, {"inserts": old}, {"inserts": new}, what)  # pyright: ignore
    assert what == []


def test_the_mixer_list_says_what_is_muted(client: TestClient) -> None:
    client.post("/api/v1/project/new", json={"genre": "house"}, headers=AUTH)
    body = {"edits": [{"do": "strip", "insert": 2, "mute": True}]}
    assert client.post("/api/v1/studio/edit", json=body, headers=AUTH).json()["ok"]
    rows = client.get("/api/v1/mixer", headers=AUTH).json()["result"]
    rows = rows if isinstance(rows, list) else rows["inserts"]
    assert [r["index"] for r in rows if r["muted"]] == [2]


# ── arrangements a DJ can mix ─────────────────────────────────────────────


@pytest.mark.parametrize("length", ["short", "medium", "long"])
def test_every_length_is_in_range_and_in_whole_phrases(length: str) -> None:
    low, high = arrange.LENGTHS[length]
    for genre in ("house", "techno", "trance", "dnb", "trap", "lofi"):
        for n, form in enumerate(arrange.forms(genre).values()):
            for seed in range(6):
                parts = arrange.vary(arrange.parse(form), random.Random(seed * 31 + n), length)
                total = sum(p.bars for p in parts)
                assert low <= total <= high, (genre, form, total)
                step = 4 if genre in ("trap", "lofi") else 8  # rap verses do come in twelves
                assert all(p.bars in (2, 4) or p.bars % step == 0 for p in parts), (genre, parts)


def test_a_shortened_club_track_still_lands_its_drops() -> None:
    for genre in ("house", "techno", "trance", "dnb"):
        for form in arrange.known(genre).values():
            parts = arrange.shorter(arrange.parse(form), 104)
            if sum(p.bars for p in arrange.parse(form)) > 104:
                drops = [p.bars for p in parts if "B" in p.layers]
                assert min(drops) >= 16, (genre, form, parts)
                assert sum(p.bars for p in parts) <= 112


# ── plain errors, silence, odd MIDI ───────────────────────────────────────


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/studio/edit", '{"edits": "x"}'),
        ("/studio/edit", '{"edits": [1]}'),
        ("/studio/edit", "[]"),
        ("/studio/edit", "{"),
        ("/transport/tempo", '{"bpm": "fast"}'),
        ("/transport/tempo", "{}"),
        ("/studio/key", "{}"),
        ("/record/notes", '{"channel": "x"}'),
        ("/nowhere", "{}"),
    ],
)
def test_a_wrong_request_gets_a_sentence(client: TestClient, path: str, body: str) -> None:
    head = {**AUTH, "Content-Type": "application/json"}
    r = client.post("/api/v1" + path, content=body, headers=head)
    assert 400 <= r.status_code < 500, r.text
    said: dict[str, Any] = r.json()
    assert said["ok"] is False
    message = said["error"]["message"]
    assert message and "\n" not in message and "Traceback" not in message and "{'" not in message


def test_a_silent_take_is_not_kept(client: TestClient) -> None:
    def wav(level: float) -> bytes:
        out = io.BytesIO()
        tone = level * np.sin(np.arange(44100) / 20).astype("float32")
        soundfile.write(out, tone, 44100, format="WAV")  # pyright: ignore
        return out.getvalue()

    client.post("/api/v1/project/new", json={"genre": "house"}, headers=AUTH)
    url = "/api/v1/record/audio?lane=0&start=0&bars=1"
    r = client.post(url, content=wav(0.0), headers=AUTH)
    assert r.status_code == 400 and "Nothing was heard" in r.json()["error"]["message"]
    assert client.post(url, content=wav(0.01), headers=AUTH).status_code == 200  # quiet, but there


def _mid(*metas: bytes) -> bytes:
    body = b"".join(b"\x00" + m for m in metas)
    body += b"\x00\x90\x3c\x64\x83\x60\x80\x3c\x00\x00\xff\x2f\x00"
    head = b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480)
    return head + b"MTrk" + struct.pack(">I", len(body)) + body


def test_midi_says_what_it_cannot_keep() -> None:
    def tempo(bpm: int) -> bytes:
        return b"\xff\x51\x03" + (60_000_000 // bpm).to_bytes(3, "big")

    assert midi.parse(_mid(tempo(90))).remarks == []
    assert "tempo" in midi.parse(_mid(tempo(90), tempo(150))).remarks[0]
    waltz = midi.parse(_mid(b"\xff\x58\x04\x03\x02\x18\x08"))
    assert waltz.remarks == ["It's in 3/4; bars here are 4/4"]
    assert midi.parse(_mid(b"\xff\x58\x04\x04\x02\x18\x08")).remarks == []


def test_midi_past_the_longest_song_is_refused(client: TestClient, tmp_path: Path) -> None:
    r = client.post("/api/v1/studio/midi?start=99999999999", content=_mid(), headers=AUTH)
    assert r.status_code == 400 and "start is a bar" in r.json()["error"]["message"]


def test_only_sounds_are_added_to_the_rack(client: TestClient, tmp_path: Path) -> None:
    client.post("/api/v1/project/new", json={"genre": "house"}, headers=AUTH)
    for junk in (b"", b"hello", b"RIFF"):
        r = client.post("/api/v1/library/import?name=a.wav", content=junk, headers=AUTH)
        assert r.status_code == 400 and "isn't a sound" in r.json()["error"]["message"]


def test_a_new_song_keeps_the_name_it_was_given(client: TestClient) -> None:
    client.post("/api/v1/project/new", json={"name": " Night bus "}, headers=AUTH)
    song = client.get("/api/v1/studio", headers=AUTH).json()["result"]
    assert song["name"] == "Night bus"


def test_a_clip_can_name_its_pattern() -> None:
    song = edits.apply(
        model.Project(),
        [
            {"do": "pattern", "name": "Verse beat", "rows": {"0": [100, 0, 0, 0]}},
            {"do": "clip", "pattern": "verse beat", "lane": 0, "start": 0, "bars": 1},
        ],
    )
    assert song.clips[0].pattern == song.patterns[0].id
    song = edits.apply(song, [{"do": "pattern", "name": "Verse beat"}])
    with pytest.raises(ValueError, match="no pattern"):  # two of them: which one?
        edits.apply(
            song, [{"do": "clip", "pattern": "Verse beat", "lane": 1, "start": 0, "bars": 1}]
        )


def test_every_genre_has_its_own_balance() -> None:
    assert set(genres.MIX) == {g.id for g in genres.GENRES}
    said = [(m[0], m[1], m[2], tuple(sorted(m[3].items()))) for m in genres.MIX.values()]
    assert len(set(said)) == len(said)
    trap, techno = (
        edits.apply(model.Project(), genres.compose(g, seed=1)) for g in ("trap", "techno")
    )
    assert [r.volume for r in trap.rack] != [r.volume for r in techno.rack]
