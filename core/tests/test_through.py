"""Hearing yourself: the microphone through the mixer. No device is opened here: the wire to the
sound engine is a made-up one."""

# pyright: basic

from __future__ import annotations

import ctypes
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon import api_v1
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.setup import locate
from fruitylang.studio import ears, here, model, quiet, suite, through

AUTH = {"X-Fruity-Token": "t"}
MICS = [
    {"id": "{a}", "name": "Microphone (Realtek(R) Audio)"},
    {"id": "{b}", "name": "Headset (USB Audio)"},
    {"id": "{c}", "name": "Microphone (Studio 2)"},
]


class Wire:
    able, real = True, True

    def __init__(self) -> None:
        self.code, self.peak, self.ms = 2, 0.0, 9.0
        self.there, self.listed = [dict(m) for m in MICS], 0
        self.bus, self.which, self.much = -1, "", 1.0
        self.calls: list[tuple[int, str]] = []

    def mics(self) -> list[dict[str, str]]:
        self.listed += 1
        return self.there

    def mic(self, bus: int, which: str = "") -> None:
        self.bus, self.which = bus, which
        self.calls.append((bus, which))

    def gain(self, much: float) -> None:
        self.much = much

    def state(self) -> tuple[int, float, float]:
        peak, self.peak = self.peak, 0.0
        return (self.code, peak, self.ms) if self.bus >= 0 else (0, 0.0, 0.0)


class Loads:
    """Stands in for what `Here` does with the engine."""

    def __init__(self, s: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tracks: list[int] = []
        monkeypatch.setattr(s, "ready_here", lambda: self.tracks.append(s.here.mic))


def _until(yes: Callable[[], Any]) -> bool:
    end = time.monotonic() + 3
    while time.monotonic() < end:
        if yes():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def studio(alone: Engine, monkeypatch: pytest.MonkeyPatch) -> Any:
    s = alone.studio
    s.through.wire = Wire()
    s.loads = Loads(s, monkeypatch)
    s.told = []
    alone.on_event(lambda _n, e: s.told.append(e) if e.get("type") == "mic" else None)
    s.put(model.Project(name="Empty").model_dump())
    return s


# ── on and off ────────────────────────────────────────────────────────────


def test_it_is_off_at_first_and_opens_nothing(studio: Any) -> None:
    got = studio.through.get()
    assert (got["on"], got["state"], got["track"], got["gain"]) == (False, "off", 0, 0.0)
    assert "mics" not in got
    assert studio.through.wire.calls == []
    assert studio.through.wire.listed == 0


def test_on_in_an_empty_song(studio: Any) -> None:
    t = studio.through
    t.wire.code = 1
    got = t.set({"on": True, "track": 3})
    assert (got["on"], got["track"], got["state"]) == (True, 3, "opening")
    assert [m["id"] for m in got["mics"]] == ["{a}", "{b}", "{c}"]
    assert t.wire.calls == [(3, "")]
    assert studio.loads.tracks == [3]  # its track stood ready before the microphone came
    t.wire.code = 2
    assert _until(lambda: studio.told[-1]["state"] == "on")  # without anyone asking
    got = t.set({"on": False})
    assert (got["on"], got["state"], got["why"]) == (False, "off", "")
    assert t.wire.calls[-1][0] == -1
    assert studio.here.mic == -1
    assert [e["state"] for e in studio.told] == ["opening", "on", "off"]
    assert all(e["event"] == "mic" and "mics" not in e for e in studio.told)


def test_another_track_takes_it_over(studio: Any) -> None:
    t = studio.through
    t.set({"on": True, "track": 1})
    t.set({"track": 40})
    assert t.wire.calls == [(1, ""), (40, "")]  # never closed in between
    assert studio.loads.tracks == [1, 40]
    t.set({"on": True, "track": 40})
    assert len(t.wire.calls) == 2


@pytest.mark.parametrize(
    ("code", "state", "says"),
    [(-1, "none", "Plug one in"), (-2, "denied", "Microphone"), (3, "howl", "headphones"),
     (4, "moved", "other speakers"),
     (-3, "lost", "plugged in")],
)  # fmt: skip
def test_what_goes_wrong_is_said_and_closes_it(
    studio: Any, code: int, state: str, says: str
) -> None:
    t = studio.through
    t.set({"on": True})
    t.wire.code = code
    assert _until(lambda: not t.on)
    got = t.get()
    assert (got["on"], got["state"]) == (False, state)
    assert says in got["why"]
    assert t.wire.calls[-1][0] == -1
    t.wire.code = 2
    got = t.set({"on": True})
    assert (got["state"], got["why"]) == ("on", "")


def test_no_microphone_at_all(studio: Any) -> None:
    studio.through.wire.there = []
    got = studio.through.set({"on": True})
    assert (got["on"], got["state"], got["mics"]) == (False, "none", [])
    assert studio.through.wire.calls == []


def test_without_the_sound_engine(studio: Any) -> None:
    studio.through.wire.able = False
    got = studio.through.set({"on": True})
    assert not got["on"]
    assert got["why"] == through.NO_ENGINE


def test_the_level_and_the_gain(studio: Any) -> None:
    t = studio.through
    t.set({"on": True, "gain": 6})
    assert t.wire.much == pytest.approx(1.9953, abs=1e-3)
    t.set({"gain": -20})
    assert t.wire.much == pytest.approx(0.1)
    assert t.set({"gain": 99})["gain"] == through.LOUDEST
    t.wire.peak = 0.5
    assert _until(lambda: t._peak)  # the watcher looked: what it saw isn't lost to the page
    got = t.get()
    assert (got["level"], got["ms"]) == (0.5, 9.0)
    assert t.get()["level"] == 0
    listed = t.wire.listed
    for _ in range(50):
        t.get()
    assert t.wire.listed == listed


@pytest.mark.parametrize(
    "bad", [{"on": "yes"}, {"track": -1}, {"track": 127}, {"gain": float("nan")}]
)
def test_what_makes_no_sense_changes_nothing(studio: Any, bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        studio.through.set({"track": 2, **bad})
    assert studio.through.track == 0
    assert studio.through.wire.calls == []


# ── when it is over ───────────────────────────────────────────────────────


def test_another_song_switches_it_off(studio: Any) -> None:
    studio.through.set({"on": True})
    studio.adopt(model.Project(name="Other"), other=True)
    assert not studio.through.on
    assert studio.through.wire.bus == -1


def test_another_song_while_it_opens(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        studio, "ready_here", lambda: studio.adopt(model.Project(name="Other"), other=True)
    )
    assert not studio.through.set({"on": True})["on"]
    assert studio.through.wire.calls == []
    assert studio.here.mic == -1


def test_an_edit_keeps_it_and_gives_the_engine_the_song(studio: Any) -> None:
    studio.through.set({"on": True, "track": 2})
    song = studio.project.model_copy(deep=True)
    song.mixer["2"] = model.Strip(name="Voice")
    studio.put(song.model_dump())
    assert _until(lambda: len(studio.loads.tracks) == 2)
    assert studio.through.on
    studio.here.emptied()  # something was worked out on the same rack
    assert _until(lambda: len(studio.loads.tracks) == 3)


def test_the_track_goes_away(studio: Any) -> None:
    song = studio.project.model_copy(deep=True)
    song.rack.append(model.Instrument(name="Far", sound="x", insert=20))
    studio.put(song.model_dump())
    studio.through.set({"on": True, "track": 20})
    song.name = "Renamed"
    studio.put(song.model_dump())
    assert studio.through.on
    song.rack.pop()  # nothing goes there any more, so the mixer doesn't show it
    studio.put(song.model_dump())
    got = studio.through.get()
    assert (got["on"], got["state"], got["why"]) == (False, "off", through.GONE)


def test_the_window_and_the_end(studio: Any) -> None:
    studio.through.set({"on": True})
    studio.hush()
    assert not studio.through.on
    studio.through.set({"on": True})
    studio.close()
    assert studio.through.wire.bus == -1
    assert not studio.through.set({"on": True})["on"]


def test_fl_has_the_song(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    t = studio.through
    monkeypatch.setattr(studio.engine, "live", True)
    monkeypatch.setattr(studio.turns, "who", lambda: ("fl", "that's what you chose in Settings"))
    assert t.set({"on": True})["on"]  # a song with nothing in it is nobody's
    t.off()
    song = studio.project.model_copy(deep=True)
    song.rack.append(model.Instrument(name="Kick", sound="x"))
    studio.project = song
    got = t.set({"on": True})
    assert (got["on"], got["state"]) == (False, "off")
    assert "FL Studio" in got["why"]
    assert "you chose" in got["why"]
    monkeypatch.setattr(studio.turns, "who", lambda: ("here", ""))
    assert t.set({"on": True})["on"]
    monkeypatch.setattr(studio.player, "playing", True)  # play was pressed in FL
    studio.player.alone = False
    assert _until(lambda: not t.on)
    assert "FL Studio" in t.get()["why"]


# ── which microphone ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("want", "which"),
    [
        ("{b}", "{b}"),
        ("Headset (USB Audio)", "{b}"),
        ("Microphone (Realtek(R) Audio) (1234:5678)", "{a}"),
        ("Default - Headset (USB Audio) (0d8c:0014)", "{b}"),
        ("Communications - Microphone (Studio 2)", "{c}"),
        ("Standard - Headset (USB Audio)", "{b}"),
        ("headset", "{b}"),
        ("Microphone", None),  # two are called that
        ("Webcam", None),
        ("()", None),
    ],
)
def test_names_as_a_browser_writes_them(want: str, which: str | None) -> None:
    got = through.pick(want, MICS)
    assert (got["id"] if got else None) == which


def test_the_choice_is_remembered_but_never_that_it_was_on(studio: Any) -> None:
    t = studio.through
    got = t.set({"on": True, "mic": "Headset (USB Audio) (0d8c:0014)", "gain": 4})
    assert (got["mic"], got["name"]) == ("{b}", "Headset (USB Audio)")
    assert t.wire.which == "{b}"
    kept = locate.load_config()
    assert kept["hear_mic"] == MICS[1]
    assert kept["hear_gain"] == 4
    assert {k for k in kept if k.startswith("hear")} == {"hear_mic", "hear_gain"}
    t.off()
    again = through.Through(studio)
    assert (again.on, again.gain, again.get()["mic"]) == (False, 4, "{b}")
    again.wire = Wire()
    again.wire.there[1]["id"] = "{new}"  # in another socket: its name finds it
    assert again.set({"on": True})["mic"] == "{new}"
    again.off()
    again.wire.there.pop(1)
    got = again.set({"on": True})
    assert (got["on"], got["mic"], got["why"]) == (True, "", through.OTHER)
    again.off()
    assert again.set({"mic": ""})["name"] == ""
    assert locate.load_config()["hear_mic"] == {"id": "", "name": ""}


def test_settings_that_make_no_sense(studio: Any) -> None:
    locate.save_config(hear_mic=7, hear_gain="loud")
    t = through.Through(studio)
    assert (t.gain, t.get()["mic"]) == (0.0, "")


# ── the engine ────────────────────────────────────────────────────────────


class Dll:
    """What of the sound engine `Here.load` and `Wire` call."""

    def __init__(self) -> None:
        self.buses = 0
        self.mics = "{a}\tMic ü\n{b}\tHeadset"

    def lang_rack(self, _t: Any, _n: int, _b: Any, buses: int) -> None:
        self.buses = buses

    def lang_curves(self, *_: Any) -> None:
        pass

    def lang_mics(self, to: Any, _room: int) -> int:
        to.value = self.mics.encode()
        return len(self.mics)

    def lang_mic(self, bus: int, which: str) -> None:
        self.last = (bus, which)

    def lang_mic_gain(self, much: ctypes.c_float) -> None:
        self.much = much.value

    def lang_mic_state(self, to: Any) -> None:
        to[:] = [-2.0, 0.25, 11.5, 0.0]


def test_the_rack_has_the_microphones_track(monkeypatch: pytest.MonkeyPatch) -> None:
    d, h = Dll(), here.Here()
    monkeypatch.setattr(suite, "dll", lambda: d)
    h.load(model.Project(name="Empty"))
    assert d.buses == 1
    h.mic = 12
    h.load(model.Project(name="Empty"))
    assert d.buses == 13


def test_the_wire(monkeypatch: pytest.MonkeyPatch) -> None:
    d, w = Dll(), through.Wire()
    monkeypatch.setattr(suite, "dll", lambda: d)
    assert w.able
    assert w.mics() == [{"id": "{a}", "name": "Mic ü"}, {"id": "{b}", "name": "Headset"}]
    w.mic(4, "{a}")
    w.gain(0.5)
    assert (d.last, d.much, w.state()) == ((4, "{a}"), 0.5, (-2, 0.25, 11.5))
    monkeypatch.setattr(suite, "dll", lambda: None)
    assert not w.able


# ── what Create hears ─────────────────────────────────────────────────────


def test_the_music_is_not_taken_out_meanwhile(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    rooms: list[Any] = []

    class Room:
        def __init__(self) -> None:
            self.open = True
            rooms.append(self)

        def keep(self, _when: float) -> None:
            pass

        def hear(self, sound: Any, _when: float) -> Any:
            return sound * 0

        def close(self) -> None:
            self.open = False

    monkeypatch.setattr(quiet, "Quiet", Room)
    e: ears.Ears = studio.ears
    got: list[float] = []
    monkeypatch.setattr(e, "_pass", lambda sound: got.append(float(sound[0])))
    thread = threading.Thread(target=lambda: e._clean(threading.current_thread()), daemon=True)
    e._thread = thread
    thread.start()

    def hear() -> float:
        n = len(got)
        e._raw.put((0.0, np.ones(4, np.float32)))
        assert _until(lambda: len(got) > n)
        return got[-1]

    try:
        assert hear() == 0
        studio.through.set({"on": True})
        assert e.aside
        hear()
        assert hear() == 1
        assert not rooms[0].open
        studio.through.off()
        hear()
        assert hear() == 0
        assert len(rooms) == 2
    finally:
        e._thread = None
        thread.join(2)
    assert not rooms[1].open


# ── over HTTP, with the simulator ─────────────────────────────────────────


@pytest.fixture
def app(tmp_path: Path) -> Iterator[tuple[TestClient, Engine]]:
    fl = FakeFL()
    engine = Engine(
        lambda: BridgeClient(FakeTransport(fl)), journal=Journal(tmp_path / "j.db"), fake=True
    )
    with TestClient(create_app(engine, "t")) as client:
        yield client, engine
    engine.close()
    fl.stop()


KEYS = {"on", "track", "mic", "name", "gain", "state", "level", "ms", "why"}


def test_over_http(app: tuple[TestClient, Engine], monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine = app
    monkeypatch.setattr(api_v1, "BACK", 0.05)
    url = "/api/v1/mixer/mic"
    assert client.get(url).status_code == 401
    assert set(client.get(url, headers=AUTH).json()["result"]) == KEYS
    listed = client.get(f"{url}?list=1", headers=AUTH).json()["result"]
    assert listed["mics"] == [{"id": "sim", "name": "Simulated microphone"}]
    with client.websocket_connect("/api/v1/live?token=t") as ws:
        assert ws.receive_json()["event"] == "hello"
        r = client.post(url, json={"on": True, "track": 2, "gain": 3}, headers=AUTH)
        got = r.json()["result"]
        assert set(got) == KEYS | {"mics"}
        assert (got["on"], got["track"], got["gain"], got["state"]) == (True, 2, 3, "on")
        while (e := ws.receive_json()).get("type") != "mic":
            pass
        assert set(e) == KEYS | {"type", "event"}
        r = client.post(url, json={"track": 500}, headers=AUTH)
        assert r.status_code == 400
        assert "master" in r.json()["error"]["message"]
        assert client.get(url, headers=AUTH).json()["result"]["on"]
    assert _until(lambda: not engine.studio.through.on)  # the last page went


def test_a_song_never_has_it(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    before = engine.studio.get()
    client.post("/api/v1/mixer/mic", json={"on": True, "track": 5}, headers=AUTH)
    assert engine.studio.get() == before


def test_nobody_watches_over_it_any_more(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The engine can't say how it goes: then it is closed, not left open unseen."""
    t = studio.through
    t.set({"on": True})

    def broken() -> Any:
        raise OSError("gone")

    monkeypatch.setattr(t.wire, "state", broken)
    assert _until(lambda: not t.on)
    assert t.wire.bus == -1


def test_settings_that_cannot_be_kept(studio: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def held(**_: Any) -> None:
        raise PermissionError("another program has the file")

    monkeypatch.setattr(locate, "save_config", held)
    got = studio.through.set({"on": True, "mic": "{b}", "gain": 3})
    assert (got["on"], got["mic"], got["gain"]) == (True, "{b}", 3)
