from __future__ import annotations

import contextlib
import json
import os
import signal
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.cli import remote
from fruitylang.cli.theme import choose_glyphs
from fruitylang.daemon.engine import Engine, local_rpc
from fruitylang.flproc import FlProcess
from fruitylang.journal.store import Journal

LEFT: list[str] = []
# what a computer without FL Studio says; GitHub's have none
NEEDS_FL = ("from FL's own empty one", "FL has no instrument called")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Iterator[None]:
    """A test that needs FL Studio's own files is skipped where there is no FL Studio."""
    done: Any = yield
    if call.excinfo is not None and any(w in str(call.excinfo.value) for w in NEEDS_FL):
        report = done.get_result()
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1], "needs FL Studio on this computer")


@pytest.fixture
def fake() -> Iterator[FakeFL]:
    fl = FakeFL()
    yield fl
    fl.stop()


@pytest.fixture
def client(fake: FakeFL) -> Iterator[BridgeClient]:
    c = BridgeClient(FakeTransport(fake), timeout=0.5)
    c.connect()
    yield c
    c.close()


@pytest.fixture(autouse=True, scope="session")
def _silent() -> None:
    """Whatever a test plays, nobody hears it."""
    from fruitylang.studio import suite

    if suite.dll_path() is not None:
        suite.dll().lang_loud(0.0)


@pytest.fixture(autouse=True)
def _unicode_glyphs() -> None:
    choose_glyphs("utf-8")


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Every test gets its own ~/FruityLang (journal, run files, backups).

    A daemon the test started, on purpose or not, is stopped with it.
    """
    home = tmp_path / "fruity-home"
    monkeypatch.setenv("FRUITY_HOME", str(home))
    monkeypatch.delenv("FRUITY_FAKE", raising=False)
    yield home
    monkeypatch.setenv("FRUITY_HOME", str(home))
    for card in (home / "run").glob("*.json"):
        with contextlib.suppress(OSError, ValueError, KeyError):
            pid = int(json.loads(card.read_text(encoding="utf-8"))["pid"])
            if pid != os.getpid() and card.name.startswith("daemon"):
                LEFT.append(os.environ.get("PYTEST_CURRENT_TEST", "?"))
                os.kill(pid, signal.SIGTERM)


def make_engine(fl: FakeFL, *, fake: bool, tmp: Path, timeout: float = 0.5) -> Engine:
    def factory() -> BridgeClient:
        return BridgeClient(FakeTransport(fl), timeout=timeout)

    factory.fake = fl  # type: ignore[attr-defined]
    return Engine(factory, fake=fake, journal=Journal(tmp / "journal.db"))


@pytest.fixture
def demo_fl() -> Iterator[FakeFL]:
    fl = FakeFL(project=demo_project())
    yield fl
    fl.stop()


@pytest.fixture
def engine(demo_fl: FakeFL, tmp_path: Path) -> Iterator[Engine]:
    """An in-process fake-mode daemon; the CLI's --fake commands are routed to it."""
    eng = make_engine(demo_fl, fake=True, tmp=tmp_path)
    remote.set_rpc(local_rpc(eng), fake=True)
    yield eng
    remote.set_rpc(None, fake=True)
    eng.close()


@pytest.fixture
def alone() -> Any:
    def never() -> Any:
        raise AssertionError("nothing may talk to FL")

    engine = Engine(never)
    engine.look_for_fl = lambda: [
        FlProcess(4321, "FL64.exe", "C:/FL64.exe")
    ]  # FL runs beside it, with something else open
    yield engine
    engine.studio.close()
    engine.close()


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    """Say which tests left a daemon behind (it has been stopped)."""
    for name in LEFT:
        terminalreporter.write_line(f"left a daemon running: {name}")
