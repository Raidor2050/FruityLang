"""The Temps tab: every template builds, is routed, and fills up as it is played."""

# pyright: basic

import io
import json
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
import soundfile
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import genres, model, racks, record, temps

ALL = temps.every()
DOES = {"rec", "play", "hum", "open", "chords", "drop", "box", "video", "tempo", "key", "arrange",
        "mix", "mixer", "wave", "export", "create", "micset"}  # fmt: skip


def test_there_are_templates_of_every_kind() -> None:
    assert len({t.id for t in ALL}) == len(ALL) >= 30
    for kind in temps.KINDS:
        assert sum(t.kind == kind for t in ALL) >= 2, kind


@pytest.mark.parametrize("t", ALL, ids=lambda t: t.id)
def test_a_template_is_routed_from_end_to_end(t: temps.Temp) -> None:
    letters = {x.letter for x in t.tracks}
    assert len(letters) == len(t.tracks) and t.steps and t.form
    assert all(c.upper() in letters for _, _, who in t.form for c in who)
    names = [x.name for x in t.tracks]
    assert len(set(names)) == len(names)
    for _, does in t.steps:  # every step leads somewhere that is there
        what, _, name = does.partition(":")
        assert what in DOES and (not name or name in names), does
    p = temps.build(t.id, seed=2)
    assert p.temp and p.temp.id == t.id and len(p.temp.steps) == len(t.steps)
    assert [x.name for x in p.lanes[: len(names)]] == names
    inserts = [r.insert for r in p.rack] + [x.insert for x in p.lanes if x.insert]
    assert len(set(inserts)) == len(inserts) and 0 not in inserts
    for track, lane in zip(t.tracks, p.lanes, strict=False):
        if track.plays:
            assert lane.plays is not None and not lane.insert
        else:
            assert lane.insert and p.mixer[str(lane.insert)].name == track.name[:24]
            chain = p.mixer[str(lane.insert)].effects
            assert all(chain.values()) and len(chain) == len(temps.CHAINS[track.what][2])
    assert all(any(p.mixer[str(r.insert)].effects.values()) for r in p.rack)
    assert any(p.mixer["0"].effects.values())
    assert not any(any(v) for q in p.patterns for v in q.rows.values())
    assert not any(n for q in p.patterns for n in q.roll.values())
    assert sum(s.bars for s in p.sections) == t.bars


def test_with_music_in_it_and_another_genres_sounds() -> None:
    p = temps.build("rap", "drill", full=True, seed=4)
    assert p.genre == "drill" and p.name == "Rap song"
    assert all(q.roll or any(map(any, q.rows.values())) for q in p.patterns)
    assert p.key == temps.build("rap", "drill", full=True, seed=4).key
    with pytest.raises(ValueError, match="no template"):
        temps.build("nope")
    with pytest.raises(ValueError, match="no genre"):
        temps.build("rap", "polka")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(record, "folder", lambda: tmp_path / "Samples")
    monkeypatch.setattr(temps, "folder", lambda: tmp_path / "Templates")
    fl = FakeFL()
    engine = Engine(
        lambda: BridgeClient(FakeTransport(fl)), journal=Journal(tmp_path / "j.db"), fake=True
    )
    with TestClient(create_app(engine, "t"), headers={"X-Fruity-Token": "t"}) as c:
        yield c
    engine.close()
    fl.stop()


def _wav(seconds: float = 1.0) -> bytes:
    out = io.BytesIO()
    x = 0.3 * np.sin(np.arange(int(44100 * seconds)) * 0.05)
    soundfile.write(out, x, 44100, format="WAV")
    return out.getvalue()


def test_a_take_goes_to_its_own_track_and_a_tune_into_the_empty_pattern(
    client: TestClient,
) -> None:
    def ok(r):  # type: ignore[no-untyped-def]
        body = r.json()
        assert body["ok"], body
        return body["result"]

    r = ok(client.post("/api/v1/temps/start", json={"id": "rap", "seed": 1}))
    assert r["name"] == "Rap song" and r["steps"] == 5
    song = model.Project.model_validate(ok(client.get("/api/v1/studio")))
    lane = {x.name: i for i, x in enumerate(song.lanes)}
    vocal = song.lanes[lane["Lead vocal"]].insert
    took = ok(client.post(f"/api/v1/record/audio?lane={lane['Lead vocal']}&start=4&bars=1",
                          content=_wav()))  # fmt: skip
    assert took["insert"] == vocal and took["lane"] == lane["Lead vocal"]
    keys = song.lanes[lane["Keys"]].plays
    body = {"channel": keys, "notes": [[0, 4, 60, 100]], "lane": lane["Keys"], "start": 9,
            "bars": 1}  # fmt: skip
    tune = ok(client.post("/api/v1/record/notes", json=body))
    song = model.Project.model_validate(ok(client.get("/api/v1/studio")))
    pattern = song.pattern(tune["pattern"])
    assert pattern and pattern.name == "Keys" and tune["start"] == 0
    assert sum(c.pattern == pattern.id for c in song.clips) == 7  # wherever the keys play
    again = ok(client.post("/api/v1/record/notes", json=body))
    assert again["pattern"] != tune["pattern"]  # what is written is never written over

    kept = ok(client.post("/api/v1/temps/mine", json={"name": "Mine"}))
    mine = ok(client.get("/api/v1/temps"))["mine"]
    assert [x["name"] for x in mine] == ["Mine"]
    ok(client.post("/api/v1/temps/start", json={"id": kept["id"]}))
    p = model.Project.model_validate(ok(client.get("/api/v1/studio")))
    assert p.name == "Mine" and not any(record.is_take(x.sound) for x in p.rack)
    assert len(p.rack) == 11 and p.lanes[lane["Lead vocal"]].insert == vocal
    assert not any(n for q in p.patterns for n in q.roll.values())
    ok(client.delete(f"/api/v1/temps/mine/{kept['id']}"))
    assert ok(client.get("/api/v1/temps"))["mine"] == []
    assert not client.delete("/api/v1/temps/mine/..%2Fstudio").json().get("ok")


def test_a_tracks_sound_follows_when_channels_move() -> None:
    p = temps.build("loop8", seed=1)
    bass = next(i for i, x in enumerate(p.lanes) if x.name == "Bass")
    was = p.lanes[bass].plays
    assert was == 5
    racks.remove(p, 0)
    assert p.lanes[bass].plays == 4 and p.lanes[0].plays is None
    assert json.loads(p.model_dump_json())["lanes"][bass]["plays"] == 4


def test_the_genres_named_are_there() -> None:
    assert {t.genre for t in ALL} <= set(genres.BY_ID)
