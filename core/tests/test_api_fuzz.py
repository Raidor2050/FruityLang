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


def test_song_and_humming_routes_refuse_junk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The routes the test above skips, without the ones that ask the network or Claude."""
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / "home"))
    outside = tmp_path / "keep.txt"
    outside.write_text("mine")
    engine = Engine(fake_client_factory(), fake=True)
    http: Any = TestClient(create_app(engine, "t"), raise_server_exceptions=False)
    crashed: list[str] = []

    def ask(method: str, path: str, **k: Any) -> None:
        r = http.request(method, f"/api/v1{path}", headers={"X-Fruity-Token": "t"}, **k)
        if r.status_code >= 500:
            crashed.append(f"{method} {path} {str(k)[:90]}: {r.text[:120]}")

    song = {"title": "T", "key": "A minor", "to": "C major", "tempo": 120, "genres": ["house"],
            "parts": ["drums"], "chords": ["Am", "F"], "start": 0, "bars": 8}  # fmt: skip
    notes = {"channel": 0, "notes": [[0, 1, 60, 100]], "lane": 0, "start": 0, "bars": 1}
    try:
        odds: tuple[Any, ...] = (None, "", 0, -1, 1e308, True, [], {}, "\x00", "../..", {"a": 1})
        for odd in odds:
            for k in song:
                ask("POST", "/songs/preview", json={**song, k: odd})
                ask("POST", "/songs/sketch", json={**song, k: odd})
            for k in notes:
                ask("POST", "/record/notes", json={**notes, k: odd})
            ask("POST", "/songs/library", json={**song, "title": odd})
        for name in ("..", "", "../..", "../../keep.txt", str(tmp_path), "\x00"):
            ask("DELETE", "/songs/library", params={"name": name})
        for body in (b"", b"RIFF", b"x" * 1000):
            for tempo in (120, 0, -5, "inf", "nan"):
                at = {"lane": 0, "start": 0, "tempo": tempo}
                ask("POST", "/record/hum", params=at, content=body)
    finally:
        engine.close()
    assert crashed == []
    assert outside.read_text() == "mine"
