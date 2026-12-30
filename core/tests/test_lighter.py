"""What makes FruityLang light: the page in three pieces, what it found before, and its limits."""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang import keeping, mac
from fruitylang.daemon.api_v1 import WEB
from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.daemon.pages import Pages
from fruitylang.daemon.server import create_app
from fruitylang.studio import assets
from fruitylang.studio.export import Stopped


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    engine = Engine(fake_client_factory(), fake=True)
    yield engine, TestClient(create_app(engine, "t"), raise_server_exceptions=False)
    engine.close()


def test_the_page_comes_in_three_pieces(app: Any) -> None:
    http = app[1]
    page = http.get("/studio").text
    names = re.findall(r'/studio/([\w-]+\.(?:js|css))"', page)
    assert [n.rsplit(".")[-1] for n in names] == ["css", "js"]
    written = (WEB / "index.html").read_text("utf-8")
    script = http.get(f"/studio/{names[1]}")
    assert "immutable" in script.headers["cache-control"]
    for name in re.findall(r'src="/studio/([\w-]+\.js)"', written):  # all of them, in order
        text = mac.served(WEB / name) or (WEB / name).read_text("utf-8")  # a Mac has its own words
        assert text.strip()[:200] in script.text.replace("\r\n", "\n")


def test_a_changed_file_gives_a_new_piece(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mac, "ON", False)  # these made-up pages have no Mac words
    (tmp_path / "index.html").write_text(
        '<link rel="stylesheet" href="/studio/a.css">\n<script src="/studio/a.js"></script>\n'
        '<script src="/studio/b.js"></script>\n'
    )
    for n in ("a.css", "a.js", "b.js"):
        (tmp_path / n).write_text(n)
    pages = Pages(tmp_path)
    first = pages.page()
    assert first == pages.page() and first.count("<script") == 1
    time.sleep(0.02)
    (tmp_path / "b.js").write_text("new")
    assert pages.page() != first


def test_no_two_scripts_share_a_function_name() -> None:
    seen: dict[str, str] = {}
    for f in sorted(WEB.glob("*.js")):
        for name in re.findall(r"^(?:async )?function\*? (\w+)", f.read_text("utf-8"), re.M):
            assert seen.setdefault(name, f.name) == f.name, f"{name} is in {seen[name]} too"


def test_the_library_is_there_at_once_and_looked_through_behind(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio = app[0].studio
    old = [assets.Sound("sample", "Old", "Mine", "C:/old.wav")]
    new = [*old, assets.Sound("sample", "New", "Mine", "C:/new.wav")]
    go, told = threading.Event(), threading.Event()

    def look(_user: Path | None) -> list[assets.Sound]:
        go.wait(10)
        return new

    assets.remember(old)
    assert assets.remembered() == old
    monkeypatch.setattr(assets, "library", look)
    monkeypatch.setattr(studio, "emit", lambda e: told.set() if e == {"event": "library"} else None)
    assert "New" not in [s["name"] for s in studio.library()]
    go.set()
    assert told.wait(10)
    assert "New" in [s["name"] for s in studio.library()]


def test_the_window_keeps_no_more_than_it_may(tmp_path: Path) -> None:
    keep = tmp_path / "EBWebView" / "Default"
    for name in ("Cache", "GPUCache", "Local Storage"):
        (keep / name).mkdir(parents=True)
        (keep / name / "f").write_bytes(b"x" * 1000)
    keeping.trim(tmp_path, 5000)
    assert (keep / "Cache").is_dir()
    keeping.trim(tmp_path, 1500)
    assert [p.name for p in keep.iterdir()] == ["Local Storage"]  # sign-ins and settings stay


@pytest.mark.parametrize("parts", [False, True])
def test_a_stopped_export_leaves_nothing(
    app: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: bool
) -> None:
    exporter = app[0].studio.exporter
    out = tmp_path / "Exports"
    out.mkdir()
    (out / "Song [1].wav").write_bytes(b"from before")
    begun: list[Path] = []

    def half(_song: Any, _formats: Any, _parts: Any, folder: Path, name: str, *_: Any) -> list[str]:
        begun.append(folder / f"{name}.wav")
        begun[0].write_bytes(b"half")
        raise Stopped

    monkeypatch.setattr(exporter, "_all", half)
    song = app[0].studio.project.model_copy(update={"name": "Song [1]"})
    with pytest.raises(Stopped):
        exporter.make(song, ["wav"], parts, print)
    assert begun and not begun[0].exists()
    assert [p.name for p in out.iterdir()] == ["Song [1].wav"]
    assert (out / "Song [1].wav").read_bytes() == b"from before"
    assert exporter.cancel() == {"stopped": False}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/dj/again", {"ids": None}),
        ("/dj/add", {"paths": 1}),
        ("/suite/try", {"plugin": 1, "preset": 1, "knobs": 1}),
        ("/studio/tryouts", {"form": [1]}),
    ],
)
def test_something_of_the_wrong_kind_is_refused(app: Any, path: str, body: Any) -> None:
    r = app[1].post(f"/api/v1{path}", json=body, headers={"X-Fruity-Token": "t"})
    assert r.status_code in (400, 409, 422), r.text
