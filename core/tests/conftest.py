from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.cli import remote
from fruitylang.cli.theme import choose_glyphs
from fruitylang.daemon.engine import Engine, local_rpc
from fruitylang.journal.store import Journal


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


@pytest.fixture(autouse=True)
def _unicode_glyphs() -> None:
    choose_glyphs("utf-8")


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every test gets its own ~/FruityLang (journal, run files, backups)."""
    home = tmp_path / "fruity-home"
    monkeypatch.setenv("FRUITY_HOME", str(home))
    monkeypatch.delenv("FRUITY_FAKE", raising=False)
    return home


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
