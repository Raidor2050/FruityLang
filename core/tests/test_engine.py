"""Executor, journal and undo (decisions D10, D13, D14), through the engine."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL, UndoCoverage, demo_project
from fruitylang.daemon.engine import Engine, EngineError
from fruitylang.journal.store import Journal
from fruitylang.ops.executor import BATCH, PlanFailed, execute
from fruitylang.ops.plan import Plan
from fruitylang.ops.registry import step

from .conftest import make_engine

EXAMPLE = (Path(__file__).parents[2] / "examples" / "trap-starter.fruity").read_text(
    encoding="utf-8"
)


def names(fl: FakeFL) -> list[str]:
    return [c.name for c in fl.project.channels]


# ── executor ──────────────────────────────────────────────────────────────


def test_big_plans_are_batched_under_one_undo_point(client: BridgeClient, fake: FakeFL) -> None:
    steps = [step("mixer.set_name", index=1 + i % 100, name=f"T{i}") for i in range(BATCH * 2 + 5)]
    sent_before = fake.received
    ex = execute(client, Plan(name="big", steps=steps))
    assert len(ex.results) == len(steps)
    assert fake.undo_points == ["FruityLang: big"]
    assert ex.fl_undo_steps == 1
    assert fake.received - sent_before >= 3  # three plan.run requests (several frames each)


def test_failure_compensates_what_ran(client: BridgeClient, fake: FakeFL) -> None:
    plan = Plan(
        name="bad",
        steps=[
            step("mixer.set_name", index=1, name="A"),
            step("channels.set_name", index=0, name="B"),
            step("channels.set_name", index=9, name="nope"),  # only 4 channels
            step("mixer.set_name", index=2, name="never"),
        ],
    )
    with pytest.raises(PlanFailed) as info:
        execute(client, plan)
    e = info.value
    assert e.index == 2 and e.code == "bad_args" and e.compensated
    assert fake.project.mixer[1].name == "Insert 1" and fake.project.channels[0].name == "Kick"
    assert fake.project.mixer[2].name == "Insert 2"


# ── engine: run, journal, undo ────────────────────────────────────────────


@pytest.fixture
def eng(demo_fl: FakeFL, tmp_path: Path) -> Iterator[Engine]:
    e = make_engine(demo_fl, fake=True, tmp=tmp_path)
    yield e
    e.close()


def test_run_is_journaled(eng: Engine, demo_fl: FakeFL) -> None:
    out = eng.run(EXAMPLE, path="trap-starter.fruity")
    assert out["ran"] == 63 and out["entry"] == 1 and out["bound_to"] == "fake"
    entry = eng.journal.get(1)
    assert entry is not None and entry.status == "done" and entry.dsl == EXAMPLE
    assert len(entry.results) == 63
    assert entry.undo["after"]["count"] == entry.undo["before"]["count"] + 1
    history = eng.history()["entries"]
    assert history[0]["name"] == "Night Drive" and history[0]["steps"] == 63


@pytest.mark.parametrize("coverage", list(UndoCoverage))
def test_undo_restores_everything_whatever_fl_undo_covers(
    tmp_path: Path, coverage: UndoCoverage
) -> None:
    fl = FakeFL(project=demo_project(), undo_coverage=coverage)
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    try:
        before = (names(fl), [m.name for m in fl.project.mixer[:10]], fl.project.tempo)
        eng.run(EXAMPLE.replace("tempo 140", "tempo 150"))
        assert fl.project.tempo == 150
        out = eng.undo()
        assert out["fl_undo"] == "used"
        after = (names(fl), [m.name for m in fl.project.mixer[:10]], fl.project.tempo)
        assert after == before
        if coverage is UndoCoverage.ALL:
            assert out["compensated"] == 0 and fl.project.markers == []
        else:
            assert out["compensated"] > 0  # FruityLang fixed what FL's undo missed
            assert any("markers" in n for n in out["notes"])
        assert eng.journal.get(1).status == "undone"  # type: ignore[union-attr]
    finally:
        eng.close()


def test_undo_after_user_edit_skips_fl_undo(eng: Engine, demo_fl: FakeFL) -> None:
    eng.op("mixer.set_name", {"index": 1, "name": "Mine"})
    demo_fl.user_edit("User renamed something")
    out = eng.undo()
    assert out["fl_undo"] == "moved"
    assert demo_fl.project.mixer[1].name == "Insert 1"
    assert "moved" in out["notes"][0]
    assert len(demo_fl.undo_history) >= 1  # the user's own undo entry is still there


def test_undo_walks_back_in_order(eng: Engine, demo_fl: FakeFL) -> None:
    eng.op("transport.set_tempo", {"bpm": 100})
    eng.op("transport.set_tempo", {"bpm": 110})
    eng.undo()
    assert demo_fl.project.tempo == 100
    eng.undo()
    assert demo_fl.project.tempo == 140
    with pytest.raises(EngineError) as info:
        eng.undo()
    assert info.value.code == "nothing_to_undo"


def test_undo_is_scoped_to_session_and_project(tmp_path: Path, demo_fl: FakeFL) -> None:
    journal_path = tmp_path / "shared.db"
    first = Engine(
        lambda: BridgeClient(FakeTransport(demo_fl), timeout=0.5),
        fake=True,
        journal=Journal(journal_path),
    )
    first.op("transport.set_tempo", {"bpm": 99})
    first.journal.close()
    second = Engine(
        lambda: BridgeClient(FakeTransport(demo_fl), timeout=0.5),
        fake=True,
        journal=Journal(journal_path),
    )
    try:
        with pytest.raises(EngineError, match="Nothing to undo in this session"):
            second.undo()
        second.op("transport.set_tempo", {"bpm": 101})
        demo_fl.title = "Other project - FL Studio 21"
        with pytest.raises(EngineError):
            second.undo()  # a different project is open now
        demo_fl.title = "Untitled - FL Studio 21"
        second.undo()
        assert demo_fl.project.tempo == 99
    finally:
        second.close()


def test_failed_plan_is_journaled_and_not_undoable(eng: Engine, demo_fl: FakeFL) -> None:
    demo_fl.project.patterns.clear()  # make a step fail inside FL
    with pytest.raises(EngineError) as info:
        eng.op("patterns.set_name", {"index": 1, "name": "x"})
    assert "failed" in info.value.message
    assert eng.journal.recent(1)[0].status == "failed"
    with pytest.raises(EngineError, match="Nothing to undo"):
        eng.undo()


def test_dry_run_and_check(eng: Engine, demo_fl: FakeFL) -> None:
    out = eng.run(EXAMPLE, dry_run=True)
    assert out["dry_run"] and demo_fl.undo_points == []
    assert eng.history()["entries"] == []
    assert eng.check(EXAMPLE)["ok"]
    bad = eng.check("tempo 9\n")
    assert not bad["ok"] and bad["errors"][0]["line"] == 1


def test_offline_dry_run_binds_to_the_demo_project(tmp_path: Path) -> None:
    class Dead:
        def open(self, on_frame: Any) -> None:
            raise OSError("no ports")

        def send(self, frame: bytes) -> None: ...
        def close(self) -> None: ...
        def reopen(self) -> None: ...

    eng = Engine(lambda: BridgeClient(Dead()), fake=False, journal=Journal(tmp_path / "j.db"))  # type: ignore[arg-type]
    try:
        out = eng.run(EXAMPLE, dry_run=True)
        assert out["bound_to"] == "offline" and len(out["steps"]) == 63
    finally:
        eng.close()


def test_dispatch(eng: Engine) -> None:
    assert eng.dispatch("ping")["pong"]
    assert eng.dispatch("status")["link"] == "linked"
    assert eng.dispatch("probe")["api"] == 33
    assert len(eng.dispatch("snapshot")["channels"]) == 10
    assert any(o["op"] == "plan.run" for o in eng.dispatch("ops")["ops"]) is False
    assert (
        eng.dispatch("op", {"op": "channels.set_name", "args": {"index": "kick", "name": "K"}})[
            "changed"
        ]
        == 1
    )
    with pytest.raises(EngineError):
        eng.dispatch("explode")
    with pytest.raises(EngineError, match="no channel named"):
        eng.dispatch("op", {"op": "channels.mute", "args": {"index": "nobody"}})
    with pytest.raises(EngineError) as info:
        eng.dispatch("run", {"text": "tempo 9\n"})
    assert info.value.code == "dsl_error" and info.value.data["errors"]


def test_read_ops_are_not_journaled(eng: Engine) -> None:
    out = eng.op("channels.list")
    assert len(out["result"]) == 10
    assert eng.history()["entries"] == []


def test_journal_migrates_old_schema(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL,"
        " source TEXT NOT NULL, name TEXT NOT NULL, input TEXT, dsl TEXT, plan TEXT NOT NULL,"
        " results TEXT NOT NULL, undo TEXT NOT NULL, status TEXT NOT NULL, detail TEXT,"
        " fake INTEGER NOT NULL DEFAULT 0, updated REAL);"
        "INSERT INTO entries (created, source, name, plan, results, undo, status)"
        " VALUES (1, 'run', 'old', '{}', '[]', '{}', 'done');"
    )
    db.commit()
    db.close()
    j = Journal(path)
    try:
        assert j.recent()[0].session == ""
        assert j.last_undoable(fake=False, session="x") is None
    finally:
        j.close()
