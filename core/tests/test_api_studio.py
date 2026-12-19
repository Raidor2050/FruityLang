"""The Studio's HTTP and WebSocket surface: loop sessions, tryouts, arranging, plugin windows."""

# pyright: basic

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import model

AUTH = {"X-Fruity-Token": "t"}


def _song() -> model.Project:
    song = model.Project(name="Demo")
    for n in ("Kick", "Snare", "Hat", "Bass"):
        song.rack.append(model.Instrument(name=n, sound="x"))
    song.patterns = [
        model.Pattern(id="p", bars=2, rows={"0": [100, 0, 0, 0] * 8, "1": [0, 0, 90, 0] * 8})
    ]
    song.clips = [model.Clip(id="c", pattern="p", lane=0, start=0, bars=8)]
    return song


@pytest.fixture
def app(tmp_path: Path) -> Iterator[tuple[TestClient, Engine, FakeFL]]:
    fl = FakeFL()
    engine = Engine(
        lambda: BridgeClient(FakeTransport(fl)), journal=Journal(tmp_path / "j.db"), fake=True
    )
    engine.studio.put(_song().model_dump())
    with TestClient(create_app(engine, "t")) as client:
        yield client, engine, fl
    engine.close()
    fl.stop()


def _post(client: TestClient, url: str, body: Any = None) -> Any:
    return client.post(f"/api/v1{url}", json=body, headers=AUTH)


def _tape(client: TestClient) -> dict[str, Any]:
    r = _post(client, "/studio/tryouts", {"seed": 1})
    assert r.status_code == 200, r.text
    return r.json()["result"]


# ── keys, notes, mouse ────────────────────────────────────────────────────


def _watch(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    sent: list[tuple[str, dict[str, Any]]] = []
    real = engine.raw

    def raw(op: str, args: dict[str, Any] | None = None) -> Any:
        if op in ("channels.play_notes", "channels.trigger_note"):
            sent.append((op, args or {}))
            return None
        return real(op, args)

    monkeypatch.setattr(engine, "raw", raw)
    return sent


def _wait(test: Any) -> bool:
    end = time.monotonic() + 5
    while not test() and time.monotonic() < end:
        time.sleep(0.01)
    return bool(test())


def test_notes_go_to_fl_together_and_are_let_go_with_the_page(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, engine, _fl = app
    sent = _watch(engine, monkeypatch)
    with client.websocket_connect("/api/v1/live?token=t") as ws:
        ws.send_json({"do": "notes", "notes": [[0, 60, 100], [1, 64, 90], [2, 67, 80]]})
        ws.send_json({"do": "notes", "notes": [[1, 64, 0]]})
        assert _wait(lambda: len(sent) == 2)
    assert sent[0] == ("channels.play_notes", {"notes": [[0, 60, 100], [1, 64, 90], [2, 67, 80]]})
    assert sent[1] == ("channels.play_notes", {"notes": [[1, 64, 0]]})
    assert _wait(lambda: len(sent) == 4)
    let_go = {(a["index"], a["note"], a["velocity"]) for _op, a in sent[2:]}
    assert let_go == {(0, 60, 0), (2, 67, 0)}, "only what was still held"


def test_a_long_chord_is_cut_to_64_notes(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _fl = app
    sent = _watch(engine, monkeypatch)
    with client.websocket_connect("/api/v1/live?token=t") as ws:
        ws.send_json({"do": "notes", "notes": [[0, n % 128, 0] for n in range(100)]})
        assert _wait(lambda: len(sent) == 1)
    assert len(sent[0][1]["notes"]) == 64


def test_bad_messages_end_the_keys_but_a_mouse_without_fl_does_not(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, engine, _fl = app
    sent = _watch(engine, monkeypatch)
    with client.websocket_connect("/api/v1/live?token=t") as ws:
        ws.send_json({"do": "mouse", "id": 5, "what": "down", "x": 1, "y": 2})
        ws.send_json({"do": "mouse", "id": "no"})
        ws.send_json({"do": "note", "index": 0, "note": 61, "velocity": 70})
        assert _wait(lambda: len(sent) >= 1)
    assert sent[0] == ("channels.trigger_note", {"index": 0, "note": 61, "velocity": 70})


# ── transport ─────────────────────────────────────────────────────────────


def test_play_with_loop_goes_round_those_bars(app: Any) -> None:
    client, engine, _fl = app
    player = engine.studio.player
    try:
        r = _post(client, "/transport/play", {"mode": "song", "start": 3, "loop": 2})
        assert r.json()["ok"] and player.only == (3, 2) and player.bar == 3
        assert _post(client, "/transport/play", {"mode": "song"}).json()["ok"]
        assert player.only is None
    finally:
        assert _post(client, "/transport/stop").json()["result"] == {"playing": False}
    assert not player.playing


def test_play_and_stop_put_the_tryouts_away(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _fl = app
    stopped: list[int] = []
    monkeypatch.setattr(engine.studio.tryouts, "stop", lambda: stopped.append(1))
    try:
        _post(client, "/transport/play", {"mode": "song"})
        _post(client, "/transport/stop")
    finally:
        engine.studio.player.stop()
    assert len(stopped) == 2


# ── tryouts ───────────────────────────────────────────────────────────────


def test_tryouts_are_made_listed_and_kept_out_of_the_song(app: Any) -> None:
    client, engine, _fl = app
    before = engine.studio.get()
    state = _tape(client)
    assert len(state["tries"]) == 6 and state["song"] == "Demo" and state["at"] is None
    assert client.get("/api/v1/studio/tryouts", headers=AUTH).json()["result"] == state
    assert engine.studio.get() == before


def test_a_tryout_is_picked_and_the_rest_are_put_away(app: Any) -> None:
    client, engine, _fl = app
    _tape(client)
    r = _post(client, "/studio/tryouts/2/use")
    assert r.status_code == 200
    out = r.json()["result"]
    assert out["saved"] and {"name", "sections", "forms"} <= set(out)
    assert len(engine.studio.project.arrangements) == 2
    assert client.delete("/api/v1/studio/tryouts", headers=AUTH).json() == {
        "ok": True,
        "result": {},
    }


@pytest.mark.parametrize("path", ["/studio/tryouts/99/use", "/studio/tryouts/99/play"])
def test_a_wrong_tryout_is_a_400_not_a_crash(app: Any, path: str) -> None:
    client, _engine, _fl = app
    _tape(client)
    r = _post(client, path, {})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_a_tryout_made_for_another_song_is_refused(app: Any) -> None:
    client, engine, _fl = app
    _tape(client)
    other = _song()
    other.name = "Another"
    engine.studio.put(other.model_dump())
    r = _post(client, "/studio/tryouts/1/use")
    assert r.status_code == 400 and "another song" in r.json()["error"]["message"]


def test_the_simulator_never_opens_the_tryouts_in_fl(app: Any) -> None:
    client, engine, _fl = app
    assert _tape(client)["open"] is False
    r = _post(client, "/studio/tryouts/1/play")
    assert r.status_code == 400 and "aren't open" in r.json()["error"]["message"]
    assert not engine.studio.tryouts.player.playing


# ── arrange ───────────────────────────────────────────────────────────────


def test_arrange_lists_forms_and_changes_the_song(app: Any) -> None:
    client, engine, _fl = app
    got = client.get("/api/v1/studio/arrange", headers=AUTH).json()["result"]
    assert got["name"] == "Arrangement 1" and got["forms"] and got["shuffled"] is False
    out = _post(client, "/studio/arrange", {"how": "new", "name": "Fresh"}).json()["result"]
    assert out["name"] == "Fresh" and len(engine.studio.project.arrangements) == 2
    out = _post(client, "/studio/arrange", {"how": "shuffle", "seed": 4}).json()["result"]
    assert out["shuffled"] is True and out["sections"]


def test_arrange_says_what_is_wrong(app: Any) -> None:
    client, _engine, _fl = app
    for body in ({"how": "dance"}, {"how": "open", "id": "nope"}, {"how": "delete"}):
        r = _post(client, "/studio/arrange", body)
        assert r.status_code == 400 and r.json()["error"]["message"], body


# ── plugin windows and presets ────────────────────────────────────────────


def test_plugin_windows_need_the_real_fl(app: Any) -> None:
    client, _engine, _fl = app
    assert _post(client, "/faces", {"channel": 0}).status_code == 400
    assert _post(client, "/faces", {"insert": 1, "slot": 0}).status_code == 400
    assert client.get("/api/v1/faces/5", headers=AUTH).status_code == 410
    assert client.delete("/api/v1/faces/5", headers=AUTH).status_code == 400
    assert _post(client, "/faces/5/front").status_code == 400


def test_preset_buttons_step_the_plugin(app: Any) -> None:
    client, _engine, fl = app
    fl.project.mixer[2].plugins[0] = [["Mix", 0.5]]
    r = _post(client, "/plugins/preset", {"index": 2, "slot": 0, "by": -1})
    assert r.json()["ok"] and fl.project.presets == {(2, 0): -1}
    assert _post(client, "/plugins/preset", {"index": 9, "slot": 0, "by": 1}).status_code == 409
