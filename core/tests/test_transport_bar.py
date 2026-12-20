"""Stop, metronome, the start arrow and looping a part: what the page asks of the engine."""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.bridge.client import Unsupported
from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import edits, genres, model

WEB = Path(__file__).parents[1] / "fruitylang" / "studio" / "web"


def test_the_pages_scripts_share_no_names() -> None:
    """They run in one scope: a name declared twice stops a whole file from loading."""
    names: Counter[str] = Counter()
    for f in WEB.glob("*.js"):
        text = f.read_text(encoding="utf-8")
        names.update(re.findall(r"^(?:async )?function\*? (\w+)", text, re.MULTILINE))
        for line in re.findall(r"^(?:let|const) (.+)$", text, re.MULTILINE):
            names.update(re.findall(r"^(\w+)", line))
    assert [n for n, times in names.items() if times > 1] == []


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    yield e
    e.close()


def test_the_metronome_is_set_not_flipped(engine: Engine) -> None:
    for on, before in ((True, False), (True, True), (False, True)):
        assert engine.raw("transport.metronome", {"on": on}) == {
            "before": {"on": before}, "on": on,
        }  # fmt: skip
        assert engine.raw("transport.get_state", {})["metronome"] is on


def test_starting_inside_a_bar_and_moving_while_it_plays(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio = engine.studio
    song = edits.apply(model.Project(), genres.compose("house", seed=3))
    song.span, song.loop = (8, 4), True
    studio.adopt(song)
    player = studio.player
    asked: list[tuple[str, dict[str, Any]]] = []
    raw = player.raw

    def spy(op: str, args: dict[str, Any]) -> Any:
        asked.append((op, args))
        return {} if op == "arrangement.loop" else raw(op, args)

    monkeypatch.setattr(player, "raw", spy)
    monkeypatch.setattr(player, "native", lambda: True)
    assert not player.seek(9)  # nothing plays yet
    ppq = int(raw("transport.get_state", {})["ppq"])
    player.play("song", 9, into=0.5)
    places = [a["ticks"] for op, a in asked if op == "transport.set_position"]
    assert places == [round(9.5 * 4 * ppq)]
    time.sleep(0.05)
    assert player.seek(10) and player.bar == 10
    assert player.seek(40) and player.bar == 8  # outside the part that loops: its start
    player.stop()


def test_an_older_script_says_what_to_do(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from fruitylang.daemon.server import create_app

    def old(op: str, args: Any = None) -> Any:
        raise Unsupported(op, "the installed script doesn't know it")

    monkeypatch.setattr(engine, "raw", old)
    http: Any = TestClient(create_app(engine, "t"))
    with http as client:
        r = client.post(
            "/api/v1/transport/metronome", json={"on": True}, headers={"X-Fruity-Token": "t"}
        )
    assert r.status_code < 500 and "Restart FL Studio once" in r.json()["error"]["message"]
