"""The rules between FruityLang and FL (docs/fl-rules.md), kept by the code."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge import rules
from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.bridge.road import Newest, Turns
from fruitylang.daemon.engine import Engine, EngineError
from fruitylang.fl_files import DEVICE_SCRIPT, hardware_dir
from fruitylang.flproc import Finder, FlProcess
from fruitylang.studio.service import Studio

from .conftest import make_engine

SOURCE = Path(rules.__file__).parents[1]


@pytest.fixture
def fl() -> Iterator[FakeFL]:
    f = FakeFL(project=demo_project())
    yield f
    f.stop()


@pytest.fixture
def engine(fl: FakeFL, tmp_path: Path) -> Iterator[Engine]:
    e = make_engine(fl, fake=True, tmp=tmp_path)
    e.client()
    yield e
    e.close()


def asked(engine: Engine, seconds: float) -> int:
    before = engine.meter.report()["messages"]
    time.sleep(seconds)
    return engine.meter.report()["messages"] - before


def until(what: Any, seconds: float = 2.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.005)
    return False


# ── rule 1: one road, and a place on it for everything ────────────────────


def test_every_op_has_its_place() -> None:
    script = (hardware_dir() / DEVICE_SCRIPT).read_text(encoding="utf-8")
    known = set(re.findall(r'^@op\("([^"]+)"\)', script, re.MULTILINE))
    assert set(rules.LANE) == known
    lanes = [rules.SOUND, rules.HANDS, rules.PAGE, rules.WATCH]
    assert sum(map(len, lanes)) == len(known)  # each in one lane only
    assert rules.SOUND >= rules.AT_ONCE


def test_nobody_goes_around_the_engine() -> None:
    """Only the bridge, the engine and the plan runner may talk to the client."""
    may = {"client.py", "engine.py", "executor.py", "doctor.py", "app.py"}
    for f in SOURCE.rglob("*.py"):
        if f.name not in may:
            text = f.read_text(encoding="utf-8")
            assert "BridgeClient(" not in text and "client().call(" not in text, f


# ── rule 2: who is waited for goes first ──────────────────────────────────


def test_a_key_goes_before_what_was_already_waiting() -> None:
    turns = Turns()
    order: list[str] = []

    def ask(lane: rules.Lane, name: str) -> None:
        with turns.lane(lane), turns:
            order.append(name)

    turns.acquire()
    threads: list[threading.Thread] = []
    for lane, name in ((rules.Lane.WATCH, "watch"), (rules.Lane.PAGE, "page"),
                       (rules.Lane.HANDS, "fader"), (rules.Lane.SOUND, "key")):  # fmt: skip
        threads.append(threading.Thread(target=ask, args=(lane, name)))
        threads[-1].start()
        time.sleep(0.03)
    turns.release()
    for t in threads:
        t.join(2)
    assert order == ["key", "fader", "page", "watch"]


def test_a_turn_can_be_taken_again_and_given_up() -> None:
    turns = Turns()
    with turns, turns:
        other: list[bool] = []
        t = threading.Thread(target=lambda: other.append(turns.acquire(timeout=0.05)))
        t.start()
        t.join(1)
        assert other == [False]
        t = threading.Thread(target=lambda: other.append(turns.acquire(blocking=False)))
        t.start()
        t.join(1)
        assert other == [False, False]
    assert turns.acquire(blocking=False)
    turns.release()
    with pytest.raises(RuntimeError):
        turns.release()


def test_the_last_lane_gets_its_turn_in_the_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fruitylang.bridge.road.PATIENCE", 0.15)
    turns, done, stop = Turns(), threading.Event(), threading.Event()

    def busy() -> None:
        while not stop.is_set():
            with turns.lane(rules.Lane.HANDS), turns:
                time.sleep(0.01)

    def watch() -> None:
        with turns.lane(rules.Lane.WATCH), turns:
            done.set()

    hands = [threading.Thread(target=busy) for _ in range(3)]
    for t in hands:
        t.start()
    time.sleep(0.05)
    w = threading.Thread(target=watch)
    w.start()
    ok = done.wait(2)
    stop.set()
    for t in (*hands, w):
        t.join(2)
    assert ok


def test_a_key_is_heard_while_a_long_job_has_the_road(engine: Engine, fl: FakeFL) -> None:
    engine.raw("transport.get_state")
    with engine._lock:  # pyright: ignore[reportPrivateUsage]
        done = threading.Event()
        args = {"index": 0, "note": 60, "velocity": 100}

        def key() -> None:
            engine.raw("channels.trigger_note", args)
            done.set()

        threading.Thread(target=key).start()
        assert done.wait(1)


# ── rule 3: together what belongs together ────────────────────────────────


def test_many_calls_are_one_message(engine: Engine, fl: FakeFL) -> None:
    engine.raw("transport.get_state")
    before = engine.meter.report()["messages"]
    calls = [("mixer.set_volume", {"index": i, "value": 0.5}) for i in range(1, 21)]
    got = engine.many([(op, dict(args)) for op, args in calls])
    assert engine.meter.report()["messages"] - before == 1
    assert len(got) == 20 and not any(isinstance(g, Exception) for g in got)
    assert all(abs(fl.project.mixer[i].volume - 0.5) < 1e-6 for i in range(1, 21))


def test_one_that_fails_does_not_stop_the_others(engine: Engine, fl: FakeFL) -> None:
    got = engine.many(
        [
            ("mixer.set_volume", {"index": 1, "value": 0.3}),
            ("mixer.set_volume", {"index": 500, "value": 0.3}),
            ("mixer.set_volume", {"index": 2, "value": 0.3}),
        ]
    )
    assert [isinstance(g, EngineError) for g in got] == [False, True, False]
    assert abs(fl.project.mixer[2].volume - 0.3) < 1e-6


# ── rule 4: of a value that moves, only the newest ────────────────────────


def test_a_turning_knob_never_queues_up() -> None:
    sent: list[list[Any]] = []

    def slow(calls: list[Any]) -> None:
        sent.append(calls)
        time.sleep(0.05)

    n = Newest(slow)
    for v in range(200):
        n.put(("cutoff",), "plugin.set", {"value": v})
        time.sleep(0.001)
    n.put(("res",), "plugin.set", {"value": 7})
    n.flush()
    n.close()
    values = [a["value"] for calls in sent for _, a in calls if a["value"] != 7]
    assert values == sorted(values) and values[-1] == 199  # in order, and the last one arrives
    assert len(sent) < 20 and n.replaced > 100


# ── rule 5: FL says when something changed, so don't keep asking ──────────


def test_an_idle_fl_is_left_alone(engine: Engine, fl: FakeFL) -> None:
    studio: Studio = engine.studio
    studio.new("house", seed=5)
    studio.mirror.start()
    time.sleep(4)
    assert asked(engine, 3) <= 8  # it was about 18 before 0.10.0


def test_a_change_in_fl_shows_at_once(engine: Engine, fl: FakeFL) -> None:
    studio: Studio = engine.studio
    studio.new("house", seed=5)
    studio.mirror.start()
    assert until(lambda: studio.mirror._live is not None)  # pyright: ignore[reportPrivateUsage]
    studio.mirror.touched = -99.0
    time.sleep(1.2)
    began = time.monotonic()
    fl.project.channels[0].name = "Changed in FL"
    fl._changed()  # pyright: ignore[reportPrivateUsage]
    assert until(lambda: studio.project.rack[0].name == "Changed in FL")
    assert time.monotonic() - began < 0.7


def test_the_look_is_short_when_nothing_changed(engine: Engine, fl: FakeFL) -> None:
    all_of_it = engine.raw("project.look", {"seen": 0, "count": 8, "playlist": 4})
    assert {"channels", "strips", "patterns", "playlist"} <= set(all_of_it)
    again = engine.raw("project.look", {"seen": all_of_it["rev"]})
    assert "channels" not in again and again["rev"] == all_of_it["rev"]
    refresh: Any = fl.script.OnRefresh
    refresh(256 | 1 | 32)  # lights, the selected insert, the window in front: no news
    assert engine.raw("project.look", {"seen": all_of_it["rev"]})["rev"] == all_of_it["rev"]
    refresh(16384)  # a name
    assert "channels" in engine.raw("project.look", {"seen": all_of_it["rev"]})


def test_an_older_script_is_still_watched(engine: Engine, fl: FakeFL) -> None:
    engine.raw("transport.get_state")
    handlers: Any = fl.script._HANDLERS
    look = handlers.pop("project.look")
    try:
        engine.studio.new("house", seed=5)
        engine._drop_client()  # pyright: ignore[reportPrivateUsage]
        engine.client()
        studio: Studio = engine.studio
        studio.mirror.step()
        fl.project.channels[0].name = "Old"
        studio.mirror.touched = -99.0
        studio.mirror.step()
        assert studio.project.rack[0].name == "Old"
    finally:
        handlers["project.look"] = look


# ── rule 6: what's known isn't asked again ────────────────────────────────


def test_levels_come_with_the_place(engine: Engine) -> None:
    got = engine.raw("transport.get_state", {"tracks": [0, 1]})
    assert len(got["peaks"]) == 2 and "ticks" in got
    assert "peaks" not in engine.raw("transport.get_state")


def test_fl_is_looked_for_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    asked_for: list[int] = []

    def find() -> list[FlProcess]:
        asked_for.append(1)
        return [FlProcess(os.getpid(), "FL64.exe")]

    monkeypatch.setattr("fruitylang.flproc.find_fl", find)
    f = Finder()
    assert all(f()[0].pid == os.getpid() for _ in range(50)) and len(asked_for) == 1


# ── and it can be seen ────────────────────────────────────────────────────


def test_the_traffic_is_counted(engine: Engine) -> None:
    for _ in range(5):
        engine.raw("channels.list")
    got = engine.meter.report()
    assert got["ops"]["channels.list"]["count"] == 5 and got["ops"]["channels.list"]["failed"] == 0
    assert got["messages"] >= 5 and 0 <= got["busy"] <= 1
