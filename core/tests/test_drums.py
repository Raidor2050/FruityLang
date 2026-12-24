"""Drum patterns on new tracks, the pattern/song switch, and what plays a pattern in full."""

# pyright: basic
from __future__ import annotations

import io
import itertools
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.daemon.server import create_app
from fruitylang.flp.facts import reach
from fruitylang.studio import assets, drums, edits, genres, model
from fruitylang.studio.roles import DRUMS, role


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    yield e
    e.close()


@pytest.fixture(autouse=True)
def kits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Every sample there could be, so the tests don't need FL Studio."""
    names = {n for g in genres.GENRES for n in g.kit.values()} | {m[1] for m in drums.MORE.values()}
    there: dict[str, Path] = {}
    for n in names:
        there[n.lower()] = tmp_path / f"{n}.wav"
        there[n.lower()].write_bytes(b"RIFF")
    monkeypatch.setattr(genres, "samples", lambda: there)
    drums._samples.cache_clear()
    yield
    drums._samples.cache_clear()


ALL = [(g, name, rows) for g, some in drums.PATTERNS.items() for name, rows in some]


def test_every_genre_has_its_own_patterns() -> None:
    assert set(drums.PATTERNS) == set(genres.BY_ID)
    ids = [p["id"] for g in drums.PATTERNS for p in drums.listing(g)["patterns"]]
    assert len(set(ids)) == len(ids) == len(ALL) >= 70
    beats = [tuple(sorted(rows.items())) for _, _, rows in ALL]
    assert len(set(beats)) == len(beats)  # none is a copy of another


@pytest.mark.parametrize(("genre", "name", "rows"), ALL, ids=[f"{g}-{n}" for g, n, _ in ALL])
def test_the_rows_are_whole_and_every_drum_is_known_as_one(
    genre: str, name: str, rows: dict[str, str]
) -> None:
    called = [drums.label(p, genre) for p in rows]
    assert len(rows) >= 2 and len(set(called)) == len(called)
    n = drums.bars_of(rows)
    for part, row in rows.items():
        assert len(row) in (16, 32) and set(row) <= set(".oxXrt"), (name, part)
        there = drums.hits(row, n, genres.BY_ID[genre].swing)
        assert there and all(0 <= at < n * 16 and 1 <= v <= 127 for at, v in there)
        assert role(f"{drums._kit(genre)} {drums.label(part, genre).lower()}") in DRUMS


def test_quick_rolls_and_swing_fall_between_the_steps() -> None:
    assert drums.hits("x.r.............", 1)[1:] == [(2, 92), (2.5, 74)]
    assert [at for at, _ in drums.hits("xx..............", 1, 0.25)] == [0, 1.25]
    late = [at for at, _ in drums.hits(".r..............", 1, 0.5)]
    assert late == [1.5, 1.75]  # still inside its own step


def test_a_pattern_goes_on_new_tracks_one_for_each_drum(engine: Engine) -> None:
    studio = engine.studio
    studio.adopt(edits.apply(model.Project(), genres.compose("house", seed=2)))
    was = studio.project.model_copy(deep=True)
    out = drums.add(studio, {"id": "trap-rolling-hats"})
    song = studio.project
    assert song.clips[: len(was.clips)] == was.clips and song.patterns[: len(was.patterns)] == (
        was.patterns
    )
    assert len(out["lanes"]) == 4 and not {c.lane for c in was.clips} & set(out["lanes"])
    assert [song.lanes[i].name for i in out["lanes"]] == [
        "Trap kick", "Trap clap", "Trap hats", "Trap open hat",
    ]  # fmt: skip
    new = [song.rack[i] for i in range(len(was.rack), len(song.rack))]
    assert [r.name for r in new] == [song.lanes[i].name for i in out["lanes"]]
    inserts = [r.insert for r in song.rack]
    assert len(set(inserts)) == len(inserts)  # each on a mixer track of its own
    # to the end of the song, without a gap, and cut where its sections begin
    for lane in out["lanes"]:
        here = sorted((c.start, c.bars) for c in song.clips if c.lane == lane)
        assert here[0][0] == 0 and sum(b for _, b in here) == was.length() == out["bars"]
        assert all(a + b == c for (a, b), (c, _) in itertools.pairwise(here))
        assert {s.start for s in song.sections} <= {s for s, _ in here}
        assert all(b <= drums.PIECE for _, b in here)
    hats = next(p for p in song.patterns if p.name == "Hats: Rolling hats")
    assert any(not float(n[0]).is_integer() for r in hats.roll.values() for n in r)
    kick = next(p for p in song.patterns if p.name == "Kick: Rolling hats")
    assert kick.rows and not kick.roll  # steps stay steps, for the channel rack
    for p in song.patterns[len(was.patterns) :]:  # none rings over its own end
        assert reach((n[0] + n[1]) / 16 for r in p.roll.values() for n in r) <= p.bars


def test_the_same_drum_is_loaded_once(engine: Engine) -> None:
    studio = engine.studio
    studio.adopt(edits.apply(model.Project(), genres.compose("house", seed=2)))
    before = len(studio.project.rack)
    first = drums.add(studio, {"id": "house-four-on-the-floor", "bars": 4})
    assert len(studio.project.rack) == before  # the song has those four already
    again = drums.add(studio, {"id": "house-ride-lift", "bars": 4, "start": 4})
    assert len(studio.project.rack) == before  # nor another ride: its crash channel has it
    assert not set(first["lanes"]) & set(again["lanes"])


def test_the_songs_own_drums_can_play_it(engine: Engine) -> None:
    studio = engine.studio
    studio.adopt(edits.apply(model.Project(), genres.compose("trap", seed=2)))
    have = len(studio.project.rack)
    out = drums.add(studio, {"id": "techno-warehouse", "sounds": "song", "bars": 8})
    assert len(studio.project.rack) == have
    made = [studio.project.pattern(i) for i in out["patterns"]]
    assert [next(iter(p.channels())) for p in made if p] == [0, 2, 3, 4]
    shown = drums.listing("techno", studio, "song")["patterns"][0]["parts"]
    assert shown[0]["sound"] == studio.project.rack[0].sound


def test_where_it_starts_and_how_far_it_goes(engine: Engine) -> None:
    studio = engine.studio
    studio.adopt(edits.apply(model.Project(), genres.compose("house", seed=2)))
    studio.project.span, studio.project.loop = (8, 4), True
    looped = drums.add(studio, {"id": "house-tops-only", "start": 8})
    assert (looped["start"], looped["bars"]) == (8, 4)
    some = drums.add(studio, {"id": "house-two-step", "start": 5, "bars": 3})
    clips = [c for c in studio.project.clips if c.id in some["clips"]]
    assert all(c.start + c.bars <= 8 and c.start >= 5 for c in clips)
    empty = model.Project(rack=[model.Instrument(name="Keys", sound="x.fst", insert=1)])
    studio.adopt(empty)
    assert drums.add(studio, {"id": "house-two-step"})["bars"] == 8
    assert studio.project.length() == 8
    # a clip that begins in the middle of a two-bar pattern goes on from there
    studio.project.sections = [model.Section(name="A", start=0, bars=3)]
    odd = drums.add(studio, {"id": "house-two-step", "bars": 8})
    cut = [c for c in studio.project.clips if c.id in odd["clips"] and c.lane == odd["lanes"][0]]
    assert [(c.start, c.bars, c.offset) for c in cut] == [(0, 8, 0)]


def test_a_project_only_fl_knows_uses_fls_channels(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio = engine.studio
    studio.adopt(model.Project())
    rows = [{"index": i, "name": n} for i, n in enumerate(["Kick", "Clap", "Hat", "Snare"])]
    monkeypatch.setattr(studio, "channels", lambda: list(rows))
    asked: list[str] = []

    def load(path: str, replace: int | None = None) -> dict[str, Any]:
        asked.append(Path(path).stem)
        rows.append({"index": len(rows), "name": Path(path).stem})
        return {}

    monkeypatch.setattr(studio, "load", load)
    drums.add(studio, {"id": "house-four-on-the-floor"})
    assert asked == ["909 OH"] and not studio.project.rack
    assert studio.project.channels() == {0, 1, 2, 4} or studio.project.channels() == {0, 2, 3, 4}


@pytest.mark.parametrize(
    "body",
    [
        {}, {"id": "nothing"}, {"id": 7}, {"id": "house-two-step", "start": -1},
        {"id": "house-two-step", "start": "x"}, {"id": "house-two-step", "bars": 1e400},
        {"id": "house-two-step", "sounds": "other"}, {"id": "house-two-step", "start": 512},
    ],
)  # fmt: skip
def test_what_cant_be_added_is_refused_in_words(engine: Engine, body: dict[str, Any]) -> None:
    was = engine.studio.project.model_copy(deep=True)
    with pytest.raises(ValueError, match=r"\w+ \w+"):
        drums.add(engine.studio, body)
    assert engine.studio.project == was


def test_no_more_tracks_than_fl_has(engine: Engine) -> None:
    song = edits.apply(model.Project(), genres.compose("house", seed=2))
    song.lanes += [model.Lane(name="Mine") for _ in range(498 - len(song.lanes))]
    engine.studio.adopt(song)
    with pytest.raises(ValueError, match="no free tracks"):
        drums.add(engine.studio, {"id": "house-four-on-the-floor"})


# ── what plays a pattern in full ───────────────────────────────────────────


def _pat(roll: list[Any], bars: int = 1) -> model.Pattern:
    return model.Pattern(id="p", name="Keys", bars=bars, roll={"0": roll})


def test_what_steps_can_play_and_what_they_cant() -> None:
    assert _pat([(0, 1, 60, 100), (4, 1, 62, 100)]).plain(set())
    assert not _pat([(0, 1, 60, 100), (0, 1, 64, 100)]).plain(set())  # a chord
    assert not _pat([(0.5, 1, 60, 100)]).plain(set())  # off the grid
    held = _pat([(0, 8, 60, 100)])
    assert not held.plain(set()) and held.plain({0})  # a sample rings out by itself
    assert model.Pattern(id="q", bars=1, rows={"0": [100] * 16}).plain(set())


def test_fl_plays_a_chord_pattern_itself_and_steps_follow_a_change(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio, player = engine.studio, engine.studio.player
    chord = _pat([(0, 16, n, 100) for n in (60, 64, 67)])
    studio.adopt(model.Project(patterns=[chord]))
    asked: list[tuple[str, dict[str, Any]]] = []
    raw = player.raw

    def spy(op: str, args: dict[str, Any]) -> Any:
        asked.append((op, args))
        return {} if op == "patterns.select" else raw(op, args)

    monkeypatch.setattr(player, "raw", spy)
    monkeypatch.setattr(player, "number", lambda pid: (3, 1) if pid == "p" else None)
    assert player.play("pattern", 0, "p") and player.in_fl
    assert ("patterns.select", {"index": 3}) in asked
    assert "live.prepare" not in [op for op, _ in asked]
    studio.put(studio.project.model_dump())  # nothing changed: it plays on
    assert player.playing and player.in_fl
    other = studio.project.model_copy(deep=True)
    other.patterns[0].roll["0"][0] = (4, 12, 60, 100)
    studio.put(other.model_dump())
    assert player.playing and not player.in_fl  # heard at once, as steps
    assert "live.prepare" in [op for op, _ in asked]
    player.stop()


def test_fl_only_plays_a_pattern_it_measures_the_same(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio = engine.studio
    chord = _pat([(0, 16, n, 100) for n in (60, 64, 67)])
    drum = model.Pattern(id="d", name="Drum", bars=1, rows={"0": [100] * 16})
    studio.adopt(model.Project(patterns=[chord, drum]))
    monkeypatch.setattr(studio, "_in_fl", lambda: True)
    monkeypatch.setattr(studio.files, "stale", lambda: False)
    monkeypatch.setattr(studio.mirror, "number", lambda pid: {"p": 1, "d": 2}.get(pid))
    row = {"index": 1, "name": "Keys", "length": 16}
    monkeypatch.setattr(engine, "raw", lambda op, args=None: [row])
    assert studio._fl_pattern("p") == (1, 1)
    assert studio._fl_pattern("d") is None  # steps: they follow every change
    row["length"] = 32
    assert studio._fl_pattern("p") is None
    row.update(length=16, name="Something else")
    assert studio._fl_pattern("p") is None


def test_fl_goes_round_the_bars_it_counts(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty bars at the end aren't there for FL: the playhead goes with what is heard."""
    studio, player = engine.studio, engine.studio.player
    studio.adopt(model.Project(patterns=[_pat([(0, 8, 60, 100), (0, 8, 64, 100)], bars=4)]))
    monkeypatch.setattr(player, "number", lambda pid: (1, 2))
    raw = player.raw
    monkeypatch.setattr(player, "raw", lambda op, a: {} if op == "patterns.select" else raw(op, a))
    assert player.play("pattern", 0, "p") and player._length() == 2
    player.stop()
    assert player.play("pattern", 0, "p", steps=True) and player._length() == 4
    player.stop()


def test_no_note_rings_past_its_pattern_in_the_file(tmp_path: Path) -> None:
    from fruitylang.flp import build, events
    from fruitylang.studio.files import to_song

    base = build.Base(events.File(0, 1, 96, []), [], {}, [], [], [], [], [])
    song = model.Project(patterns=[_pat([(12, 8, 60, 100), (0, 4, 62, 90), (20, 2, 64, 90)])])
    part = to_song(song, base, 120).parts[0]
    assert [(n.start, n.length) for n in part.notes] == [(288, 96), (0, 96), (480, 48)]


def test_a_song_isnt_played_on_another_projects_channels(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio = engine.studio
    studio.adopt(model.Project(rack=[model.Instrument(name="Keys", sound="x.fst")]))
    engine.fake = False
    opened: list[bool] = []
    monkeypatch.setattr(engine, "link", lambda: "box")
    monkeypatch.setattr(studio.files, "ours", lambda: False)

    def open_() -> dict[str, Any]:
        opened.append(True)
        return {"opened": len(opened) < 2, "text": "FL is asking you something"}

    monkeypatch.setattr(studio.files, "open", open_)
    assert studio._in_fl() and opened == [True]
    with pytest.raises(ValueError, match="asking you something"):
        studio._in_fl()
    studio.adopt(model.Project())  # no sounds of its own: it plays FL's channels
    assert not studio._in_fl() and len(opened) == 2
    engine.fake = True


def test_fls_own_audio_clips_need_fls_playlist() -> None:
    from fruitylang.studio.service import Studio

    song = model.Project()
    assert not Studio._needs_fl(song)
    song.outside = [model.Outside(name="Vocal", lane=0, start=0, bars=4)]
    assert Studio._needs_fl(song)


# ── FL's switch ────────────────────────────────────────────────────────────


def test_the_switch_in_fl_is_heard_but_not_our_own_player(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    mirror, player = engine.studio.mirror, engine.studio.player
    told: list[str] = []
    monkeypatch.setattr(engine, "emit", lambda name, e: told.append(e["mode"]))
    a, b = {"loop": "song"}, {"loop": "pattern"}
    player.moved = 5.0
    mirror._mode(a, b, 10.0)
    assert told == ["pattern"]
    mirror._mode(b, b, 10.0)
    mirror._mode(b, a, 4.0)  # it stopped since the last look: that was us
    player.playing = True
    mirror._mode(b, a, 10.0)
    player.playing = False
    assert told == ["pattern"]


# ── FL's samples ───────────────────────────────────────────────────────────


def _wav(tag: int, body: bytes) -> bytes:
    fmt = struct.pack("<HHIIHH", tag, 1, 44100, 88200, 2, 16) + b"\0\0"
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"odd " + struct.pack("<I", 3) + b"abc\0"
    chunks += b"data" + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(chunks) + 4) + b"WAVE" + chunks


def test_an_ogg_inside_a_wav_is_unpacked(tmp_path: Path) -> None:
    import numpy as np
    import soundfile

    out = io.BytesIO()
    soundfile.write(out, np.zeros(4410, "float32"), 44100, format="OGG", subtype="VORBIS")
    ogg, f = out.getvalue(), tmp_path / "Kick.wav"
    for tag in (0x674F, 0x6750):
        f.write_bytes(_wav(tag, ogg))
        assert assets.audio(f) == ogg
        heard = assets.for_browser(f)  # not every browser reads every Ogg: plain audio does
        assert heard is not None
        raw, rate = soundfile.read(io.BytesIO(heard))
        assert (len(raw), rate, soundfile.info(io.BytesIO(heard)).subtype) == (4410, 44100, "FLOAT")
    f.write_bytes(_wav(1, b"\0\0" * 50))
    assert assets.audio(f) == f.read_bytes()  # an ordinary WAV stays as it is
    assert assets.for_browser(f) is None
    for junk in (b"", b"RIFF", b"RIFF\0\0\0\0WAVE", _wav(0x674F, ogg)[:40], _wav(0x674F, b"no")):
        f.write_bytes(junk)
        assert assets.audio(f) == junk


# ── over the API ───────────────────────────────────────────────────────────


def test_the_routes(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    http = TestClient(create_app(engine, "t"), headers={"X-Fruity-Token": "t"})
    http.post("/api/v1/project/new", json={"genre": "techno", "seed": 3})
    shown = http.get("/api/v1/studio/drums").json()["result"]
    assert shown["genre"] == "techno" and len(shown["genres"]) == len(genres.GENRES)
    first = shown["patterns"][0]
    assert all(p["sound"] and p["hits"] and p["color"] for p in first["parts"])
    made = http.post("/api/v1/studio/drums", json={"id": first["id"], "bars": 4}).json()["result"]
    assert (made["name"], made["bars"]) == (first["name"], 4)
    assert len(made["lanes"]) == len(first["parts"])
    again = http.post("/api/v1/studio/drums", json={"id": "no"})
    assert again.status_code == 400 and not again.json()["ok"]
    for mode in ("pattern", "song"):
        assert http.post("/api/v1/transport/mode", json={"mode": mode}).json()["ok"]
        assert engine.raw("transport.get_state", {})["loop"] == mode
    assert http.post("/api/v1/transport/mode", json={"mode": "x"}).status_code == 400
    f = tmp_path / "Loop.wav"  # a browser may not keep a sound: the file can change
    f.write_bytes(_wav(1, b"\0\0" * 50))
    monkeypatch.setattr(engine.studio, "sound_file", lambda path: f)
    heard = http.get("/api/v1/library/audio", params={"path": str(f)})
    assert heard.content == f.read_bytes() and heard.headers["cache-control"] == "no-store"


def test_the_switch_sits_left_of_play() -> None:
    page = Path(drums.__file__).with_name("web").joinpath("index.html").read_text(encoding="utf-8")
    bar = page[page.index('id="transport"') :]
    assert 0 < bar.index('id="patsong"') < bar.index('id="play"')
    assert page.index('id="drums"') < page.index('id="arr-list"')


def test_fls_switch_is_given_back_after_a_beat_as_steps(engine: Engine) -> None:
    studio, player = engine.studio, engine.studio.player
    drum = model.Pattern(id="d", name="Drum", bars=1, rows={"0": [100] * 16})
    clip = model.Clip(id="c", pattern="d", lane=0, start=0, bars=2)
    studio.adopt(model.Project(patterns=[drum], clips=[clip]))
    loop = lambda: engine.raw("transport.get_state", {})["loop"]  # noqa: E731
    player.play("song", 0)
    assert not player.in_fl and loop() == "pattern"
    player.stop()
    assert loop() == "song"
    player.play("pattern", 0, "d")
    player.stop()
    assert loop() == "pattern"
