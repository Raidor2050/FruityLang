"""Every route answers wrong input with a sentence, never a crash: junk bodies, wrong types."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.daemon.server import create_app

# What reaches outside the test: the network, Claude, Explorer, the microphone, the daemon itself.
AWAY = re.compile(r"update|/system/|show|listen|folder|reveal|export|assistant|songs/|record/|quit")
JUNK: list[Any] = [
    {},
    {"bar": "x", "on": "maybe", "path": 7, "edits": "no", "bpm": -5, "index": -1, "slot": 99,
     "insert": "x", "name": None, "genre": 7, "start": -3, "bars": 1e9, "note": "x", "by": "x"},
]  # fmt: skip


def _routes(routes: list[Any]) -> Iterator[APIRoute]:
    for r in routes:
        if isinstance(r, APIRoute):
            yield r
        elif hasattr(r, "original_router"):  # FastAPI keeps an included router as it is
            yield from _routes(r.original_router.routes)
        elif hasattr(r, "routes"):
            yield from _routes(r.routes)


def test_no_route_crashes_on_junk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    engine = Engine(fake_client_factory(), fake=True)
    app = create_app(engine, "t")
    http: Any = TestClient(app, raise_server_exceptions=False)
    crashed: list[str] = []
    asked = 0
    try:
        for route in _routes(app.routes):
            path = re.sub(r"\{[^}]+\}", "0", route.path)
            if AWAY.search(path):
                continue
            for method in sorted((route.methods or set[str]()) - {"HEAD", "OPTIONS"}):
                for body in JUNK if method in ("POST", "PUT", "PATCH") else [None]:
                    r = http.request(method, path, json=body, headers={"X-Fruity-Token": "t"})
                    asked += 1
                    if r.status_code >= 500:
                        crashed.append(f"{method} {path} {body!r:.40}: {r.text[:120]}")
    finally:
        engine.close()
    assert asked > 60
    assert crashed == []
