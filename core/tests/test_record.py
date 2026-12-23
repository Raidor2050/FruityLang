"""Recording: takes become a channel, a mixer track, a pattern and a clip, and never cover one."""

# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile  # pyright: ignore[reportMissingTypeStubs]
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import model, record
from fruitylang.studio.player import Player

AUTH = {"X-Fruity-Token": "t"}


def _wav(seconds: float = 2.0) -> bytes:
    out = io.BytesIO()
    tone = np.sin(np.arange(int(48000 * seconds)) * 0.05) * 0.5
    soundfile.write(out, tone, 48000, format="WAV", subtype="PCM_24")
    return out.getvalue()


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    for where in ("service", "record"):
        monkeypatch.setattr(f"fruitylang.studio.{where}.fruity_home", lambda: tmp_path)
    engine = Engine(
        lambda: BridgeClient(FakeTransport(FakeFL())), journal=Journal(tmp_path / "j.db"), fake=True
    )
    engine.studio.put(
        model.Project(
            patterns=[model.Pattern(id="a", bars=1, rows={"0": [100] + [0] * 15})],
            clips=[model.Clip(id="c", pattern="a", lane=0, start=0, bars=4)],
            rack=[model.Instrument(name="Keys 2", sound="x.fst", insert=1, color="#123456")],
        ).model_dump()
    )
    with TestClient(create_app(engine, "t")) as client:
        yield client, engine


def test_a_voice_becomes_a_channel_a_mixer_track_and_a_clip(app: Any) -> None:
    client, engine = app
    r = client.post("/api/v1/record/audio?lane=0&start=2&bars=2", content=_wav(), headers=AUTH)
    got = r.json()["result"]
    song = engine.studio.project
    assert got["lane"] == 1  # track 1 has a clip there, which stays
    assert (got["channel"], got["insert"]) == (1, 2)
    assert song.rack[1].insert == 2 and song.mixer["2"].name == "Recording 1" == song.rack[1].name
    assert record.is_take(song.rack[1].sound) and Path(song.rack[1].sound).is_file()
    clip = next(c for c in song.clips if c.id == got["clip"])
    assert (clip.start, clip.bars) == (2, 2)
    assert song.pattern(clip.pattern).rows == {"1": [100] + [0] * 31}
    again = client.post(
        "/api/v1/record/audio?lane=1&start=8&bars=1&insert=2", content=_wav(1), headers=AUTH
    ).json()["result"]
    assert (again["name"], again["insert"], again["lane"]) == ("Recording 2", 2, 1)
    heard = client.get("/api/v1/library/audio", params={"path": again["path"]}, headers=AUTH)
    assert heard.status_code == 200
    bad = client.post("/api/v1/record/audio?lane=0&start=0&bars=1", content=b"no", headers=AUTH)
    assert bad.status_code == 400


def test_played_notes_become_a_pattern_for_that_channel(app: Any) -> None:
    client, engine = app
    notes = [[0, 2, 60, 90], [4.5, 1, 64, 70]]
    body = {"channel": 0, "notes": notes, "lane": 9, "start": 1, "bars": 1.5}
    got = client.post("/api/v1/record/notes", json=body, headers=AUTH).json()["result"]
    song = engine.studio.project
    p = song.pattern(got["pattern"])
    assert (p.name, p.color, p.bars) == ("Keys take 1", "#123456", 2)
    assert p.roll == {"0": [(0, 2, 60, 90), (4.5, 1, 64, 70)]}
    assert len(song.lanes) == 10 and got["insert"] == 1
    for wrong in ({**body, "notes": []}, {**body, "channel": 7}):
        assert client.post("/api/v1/record/notes", json=wrong, headers=AUTH).status_code == 400


def test_ready_says_what_plays_behind(app: Any) -> None:
    client, engine = app

    def ask(bar: int) -> dict[str, Any]:
        r = client.post("/api/v1/record/ready", json={"start": bar}, headers=AUTH)
        return r.json()

    engine.studio.project.tempo = 97.0
    assert ask(0)["result"] == {"backing": "fl", "fl": True, "tempo": 97.0}
    assert engine.raw("transport.get_state", {})["tempo"] == pytest.approx(97)  # FL follows
    assert ask(4)["result"]["backing"] == "none"  # past the end


def test_keys_reach_fl_in_order_and_are_let_go(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine = app
    sent: list[tuple[int, int]] = []
    gone = threading.Event()
    real = engine.raw

    def raw(op: str, args: dict[str, Any] | None = None) -> Any:
        if op != "channels.trigger_note":
            return real(op, args)
        assert args is not None
        sent.append((args["note"], args["velocity"]))
        if len(sent) == 4:
            gone.set()
        return None

    monkeypatch.setattr(engine, "raw", raw)
    with client.websocket_connect("/api/v1/live?token=t") as ws:
        for note, v in ((60, 100), (60, 0), (64, 80)):
            ws.send_json({"do": "note", "index": 0, "note": note, "velocity": v})
        end = time.monotonic() + 5
        while len(sent) < 3 and time.monotonic() < end:
            time.sleep(0.01)
    assert gone.wait(5)
    assert sent == [(60, 100), (60, 0), (64, 80), (64, 0)]


def test_recording_plays_the_song_once_even_when_it_loops() -> None:
    song = model.Project(
        patterns=[model.Pattern(id="a", bars=1)],
        clips=[model.Clip(id="c", pattern="a", lane=0, start=0, bars=1)],
    )
    player = Player(lambda _op, _args: {}, lambda: song, lambda _e: None)
    assert song.loop and player._next(0) == 0  # pyright: ignore[reportPrivateUsage]
    player.once = True
    assert player._next(0) is None  # pyright: ignore[reportPrivateUsage]


def test_held_playback_starts_with_one_message() -> None:
    song = model.Project(
        patterns=[model.Pattern(id="a", bars=1, rows={"0": [100]})],
        clips=[model.Clip(id="c", pattern="a", lane=0, start=0, bars=1)],
    )
    sent: list[str] = []

    def raw(op: str, _args: dict[str, Any] | None = None) -> Any:
        sent.append(op)
        return {"playing": True, "ticks": 0, "ppq": 96}

    player = Player(raw, lambda: song, lambda _e: None)
    player.play(hold=True)
    assert "transport.play" not in sent and not player.playing
    sent.clear()
    player.go()
    assert sent[0] == "transport.play" and player.playing
    player.stop()
    player.play(hold=True)
    player.stop()  # changed your mind during the count-in
    with pytest.raises(ValueError, match="nothing is ready"):
        player.go()


def test_a_take_goes_to_the_mixer_track_you_pick(app: Any) -> None:
    client, engine = app

    def take(**more: Any) -> dict[str, Any]:
        body = {"channel": 0, "notes": [[0, 2, 60, 90]], "lane": 3, "start": 0, "bars": 1, **more}
        return client.post("/api/v1/record/notes", json=body, headers=AUTH).json()["result"]

    def route(clip: str, insert: int) -> Any:
        r = client.post("/api/v1/record/mixer", json={"clip": clip, "insert": insert}, headers=AUTH)
        return r.json()["result"] if r.status_code == 200 else r.status_code

    engine.studio.put({**engine.studio.project.model_dump(), "patterns": [], "clips": []})
    was = len(engine.studio.project.rack)
    first = take()
    got = route(first["clip"], 9)  # nothing else plays the sound: it moves itself
    assert (got["insert"], got["copied"]) == (9, "")
    assert engine.studio.project.rack[0].insert == 9 and len(engine.studio.project.rack) == was
    second = take()
    got = route(second["clip"], 0)  # the first take plays it too: a copy, on a new mixer track
    song = engine.studio.project
    assert got["copied"] and got["insert"] not in (0, 9) and len(song.rack) == was + 1
    assert song.rack[0].insert == 9 and song.rack[-1].insert == got["insert"]
    assert song.rack[-1].sound == song.rack[0].sound
    assert list(song.pattern(second["pattern"]).roll) == [str(was)]
    assert list(song.pattern(first["pattern"]).roll) == ["0"]
    assert song.mixer[str(got["insert"])].name == song.rack[-1].name
    assert route("gone", 1) == 400 and route(first["clip"], 200) == 400
    assert client.post("/api/v1/record/mixer", json={}, headers=AUTH).status_code == 400


def test_a_take_can_hold_several_drum_pads(app: Any) -> None:
    client, engine = app
    song = engine.studio.project.model_dump()
    song["rack"].append({**song["rack"][0], "name": "Clap"})
    engine.studio.put(song)
    body: dict[str, Any] = {
        "channel": 0,
        "notes": [[0, 1, 60, 90]],
        "lane": 5,
        "start": 0,
        "bars": 1,
    }
    body["more"] = {"1": [[4, 1, 60, 80]]}
    got = client.post("/api/v1/record/notes", json=body, headers=AUTH).json()["result"]
    assert set(engine.studio.project.pattern(got["pattern"]).roll) == {"0", "1"}
    body["more"] = {"77": [[4, 1, 60, 80]]}
    assert client.post("/api/v1/record/notes", json=body, headers=AUTH).status_code == 400
