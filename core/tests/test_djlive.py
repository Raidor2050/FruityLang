"""Live sound on a deck: its beat, the volumes that come back, and what the page is sent."""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.studio import djlive

RATE = 44100
APP = {"id": "app:7", "pid": 7, "name": "Player", "path": r"C:\player.exe", "playing": True,
       "open": True, "volume": 0.8}  # fmt: skip


def row(**kw: Any) -> dict[str, Any]:
    return {**APP, **kw}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(djlive, "fruity_home", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def client(home, monkeypatch):
    monkeypatch.setattr("fruitylang.studio.service.fruity_home", lambda: home)
    monkeypatch.setattr("fruitylang.studio.djbox.fruity_home", lambda: home)
    fl = FakeFL()
    eng = Engine(lambda: BridgeClient(FakeTransport(fl)), fake=True)
    with TestClient(create_app(eng, "tok")) as c:
        yield c
    eng.close()


def beat(tempo: float, bars: int) -> np.ndarray:
    """Kick, snare and hats over held A minor chords."""
    step, rng = 60 / tempo * RATE, np.random.default_rng(3)
    x = np.zeros(int(bars * 4 * step) + RATE)
    t = np.arange(RATE // 5) / RATE
    kick = np.sin(2 * np.pi * (50 * t + 2 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)
    snare = rng.standard_normal(len(t)) * np.exp(-t * 22) * 0.5
    hat = np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t * 90) * 0.2
    for b in range(bars * 4):
        for s, at in ((kick if b % 2 == 0 else snare, b), (hat, b + 0.5)):
            i = int(at * step)
            x[i : i + len(t)] += s
    n = np.arange(len(x)) / RATE
    x += sum(np.sin(2 * np.pi * f * n) for f in (220, 261.63, 329.63)) * 0.08
    return np.stack([x, x], 1) / np.abs(x).max()


def test_beat_of_live_sound_is_told_once_two_looks_agree():
    told: list[dict[str, Any]] = []
    b = djlive.Beat(told.append)
    x = (beat(126, 12) * 12000).astype(np.int16)
    b.feed(x[: 10 * RATE])
    b.look()
    assert not told  # too little to say anything
    for i in range(10 * RATE, 19 * RATE, 3 * RATE):
        b.feed(x[i : i + 3 * RATE])
        b.look()
    assert told and all(abs(t["tempo"] - 126) < 0.3 for t in told)
    off = told[-1]["bar"] / (60 / 126) % 1
    assert min(off, 1 - off) < 0.08  # on a beat
    assert told[-1]["camelot"][-1] in "AB"


def test_silence_has_no_beat():
    told: list[dict[str, Any]] = []
    b = djlive.Beat(told.append)
    b.feed(np.zeros((20 * RATE, 2), np.int16))
    b.look()
    b.look()
    assert not told


def test_volumes_come_back_after_a_crash(home, monkeypatch):
    first = djlive._Down()
    first.add(APP["path"], 0.8)
    first.add(APP["path"], 0.001)  # a second deck finds it turned down: that isn't its volume
    f = home / "DJ" / "turned-down.json"
    assert json.loads(f.read_text(encoding="utf-8")) == {APP["path"]: 0.8}
    after, sent = djlive._Down(), []  # FruityLang started again

    def volume(pid: int, v: Any) -> int:
        sent.append((pid, round(v.value, 3)))
        return 0

    monkeypatch.setattr(djlive, "_dll", lambda: SimpleNamespace(lang_tap_volume=volume))
    monkeypatch.setattr(djlive, "programs", list)
    after.back()
    assert not sent and f.is_file()  # it isn't open: remembered until it is
    monkeypatch.setattr(djlive, "programs", lambda: [row(volume=0.001)])
    after.back()
    assert sent == [(7, 0.8)] and not f.exists()


def test_a_volume_moved_by_the_user_is_left_alone(home, monkeypatch):
    djlive._Down().add(APP["path"], 0.8)
    monkeypatch.setattr(djlive, "programs", lambda: [row(volume=0.5)])
    monkeypatch.setattr(djlive, "_dll", lambda: pytest.fail("it isn't turned down"))
    djlive._Down().back()
    assert not (home / "DJ" / "turned-down.json").exists()


class Tap:
    """A program that plays a steady level."""

    made: ClassVar[list[Tap]] = []

    def __init__(self, r: dict[str, Any], dim: bool) -> None:
        self.name, self.dim, self.state, self.closed = r["name"], dim, 1, False
        self.level = r.get("level", 0.25)
        self.left = np.zeros((0, 2), np.float32)
        Tap.made.append(self)

    def pull(self) -> None:
        self.left = np.concatenate([self.left, np.full((2000, 2), self.level, np.float32)])

    def close(self) -> None:
        self.closed = True


def hear(monkeypatch, source: str, rows: list[dict[str, Any]], many: int = 6) -> tuple[list, list]:
    Tap.made = []
    monkeypatch.setattr(djlive, "_Tap", Tap)
    monkeypatch.setattr(djlive, "programs", lambda: rows)
    got, told, stop = [], [], threading.Event()

    def send(x: bytes) -> None:
        got.append(np.frombuffer(x, np.int16))
        if len(got) >= many:
            stop.set()

    djlive.listen(source, True, send, told.append, stop)
    return got, told


def test_one_program_is_only_that_program(home, monkeypatch):
    got, told = hear(monkeypatch, "app:7", [row(), row(id="app:8", pid=8, level=0.5)])
    assert len(Tap.made) == 1 and Tap.made[0].closed and Tap.made[0].dim and not told
    assert set(np.concatenate(got)) == {int(0.25 * 32767)}
    assert djlive._own == []


def test_everything_is_all_of_them_but_the_other_decks(home, monkeypatch):
    rows = [row(), row(id="app:8", pid=8, level=0.5), row(id="app:9", pid=9, level=0.1)]
    monkeypatch.setattr(djlive, "_own", ["app:9"])
    got, _ = hear(monkeypatch, "pc", rows)
    assert len(Tap.made) == 2 and all(t.closed for t in Tap.made)
    assert np.concatenate(got).max() == int(0.75 * 32767)


def test_a_program_that_is_gone_says_so(home, monkeypatch):
    got, told = hear(monkeypatch, "app:99", [row()])
    assert not got and told == [{"over": "It isn't open any more"}]


def test_the_page_gets_sound_and_words(client, monkeypatch):
    def listen(source, dim, send, tell, stop):
        assert (source, dim) == ("app:7", False)
        send(b"\1\0\2\0")
        tell({"tempo": 124.0})
        stop.wait(5)

    monkeypatch.setattr(djlive, "listen", listen)
    with client.websocket_connect("/api/v1/dj/live?token=tok&source=app:7&dim=0") as ws:
        assert ws.receive_bytes() == b"\1\0\2\0"
        assert ws.receive_json() == {"tempo": 124.0}


def test_nobody_else_can_listen(client, monkeypatch):
    monkeypatch.setattr(djlive, "listen", lambda *a: pytest.fail("no token, no sound"))
    for q in ("", "?token=wrong"):
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(f"/api/v1/dj/live{q}"):
            pass


def test_sources_keep_paths_to_themselves(client, monkeypatch):
    monkeypatch.setattr(djlive, "programs", lambda: [row()])
    r = client.get("/api/v1/dj/sources", headers={"X-Fruity-Token": "tok"})
    assert r.status_code == 200, r.text
    assert "player.exe" not in r.text and "Player" in r.text
