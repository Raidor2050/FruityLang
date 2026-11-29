from __future__ import annotations

from collections.abc import Iterator

import pytest

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.cli.theme import choose_glyphs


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
