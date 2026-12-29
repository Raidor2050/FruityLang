"""Closing FruityLang ends all of it, and Claude Code finds it."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from fruitylang import ending
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.setup import claude_link, locate

SLEEP = "import time; time.sleep(60)"
# a helper that starts another and says its number, like the packed app does
TWO = f"import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', {SLEEP!r}]);"
TWO += "print(p.pid, flush=True); p.wait()"


def _there(pid: int) -> bool:
    w = ending._Window(pid)  # pyright: ignore[reportPrivateUsage]
    try:
        return w.there()
    finally:
        w.close()


def _until(ok: Any, limit: float = 8.0) -> bool:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if ok():
            return True
        time.sleep(0.05)
    return bool(ok())


def _doors(**how: Any) -> tuple[ending.Doors, list[str]]:
    said: list[str] = []
    return ending.Doors(lambda: said.append("hush"), lambda: said.append("stop"), **how), said


def test_ending_a_helper_ends_what_it_started() -> None:
    p = ending.run([sys.executable, "-c", TWO], stdout=subprocess.PIPE, text=True)
    assert p.stdout
    inner = int(p.stdout.readline())
    assert ending.busy() and _there(inner)
    ending.end(p)
    p.wait(5)
    assert _until(lambda: not _there(inner))
    assert not ending.busy()


def test_helpers_go_when_the_engine_is_killed() -> None:
    engine = (
        "import os, subprocess, sys, time; from fruitylang import ending;"
        f"p = ending.run([sys.executable, '-c', {TWO!r}], stdout=subprocess.PIPE, text=True);"
        "print(os.getpid(), p.stdout.readline(), flush=True); time.sleep(60)"
    )
    p = subprocess.Popen([sys.executable, "-c", engine], stdout=subprocess.PIPE, text=True)
    assert p.stdout
    me, inner = map(int, p.stdout.readline().split())  # a venv's python.exe is only a launcher
    assert _there(inner)
    os.kill(me, 9)
    if sys.platform == "win32":  # on a Mac the packed helpers look for themselves: with_parent
        assert _until(lambda: not _there(inner))
    else:
        os.kill(inner, 9)
    p.wait(5)


def test_a_helper_notices_its_engine_is_gone() -> None:
    if sys.platform == "win32":
        return  # Windows does it, see above
    code = "from fruitylang import ending; import time; ending.with_parent(); time.sleep(60)"
    env = {**os.environ, "FRUITY_PARENT": "1"}  # not its parent any more
    assert subprocess.Popen([sys.executable, "-c", code], env=env).wait(10) == 0


def test_the_last_window_takes_the_engine_along() -> None:
    doors, said = _doors(every=0.05)
    a, b = (subprocess.Popen([sys.executable, "-c", SLEEP]) for _ in range(2))
    try:
        assert doors.opened(a.pid) and doors.opened(b.pid)
        doors.start()
        a.kill()
        time.sleep(0.6)
        assert said == []  # the other one is still open
        b.kill()
        assert _until(lambda: "stop" in said)
        assert said == ["hush", "stop"]
        assert not doors.opened(os.getpid())  # too late: this window gets a new engine
    finally:
        a.kill()
        b.kill()


def test_a_window_that_says_goodbye_and_one_that_comes_back() -> None:
    doors, said = _doors()
    doors.opened(os.getpid())
    doors.closed(os.getpid())
    assert said == ["hush"]  # quiet at once
    assert doors.opened(os.getpid())  # and opened again before it had ended
    time.sleep(0.7)
    assert said == ["hush"]


def test_a_browser_page_keeps_it() -> None:
    doors, said = _doors()
    doors.opened(os.getpid())
    doors.pages = 1
    doors.closed(os.getpid())
    time.sleep(3.6)
    assert said == ["hush"]


def test_an_engine_nobody_uses_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    doors, said = _doors(idle=0.0)
    monkeypatch.setattr(ending, "busy", lambda: True)
    doors.look()
    assert said == []  # an export is being made
    monkeypatch.setattr(ending, "busy", lambda: False)
    doors.look()
    assert said == ["stop"]
    stays, quiet = _doors(idle=0.0, stay=lambda: True)
    stays.look()
    assert quiet == []


# ── Claude ─────────────────────────────────────────────────────────────────


@pytest.fixture
def claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """A Claude Code that keeps its connections in a file of the test's."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(locate, "claude_cli", lambda: "claude")
    monkeypatch.delenv("FRUITY_HOME", raising=False)
    kept: dict[str, Any] = {}
    monkeypatch.setattr(locate, "load_config", lambda: dict(kept))
    monkeypatch.setattr(locate, "save_config", lambda **v: kept.update(v))
    asked: list[tuple[str, ...]] = []

    def cli(_exe: str, *args: str) -> tuple[int, str]:
        asked.append(args)
        its = {}
        if args[1] == "add":
            cmd = args[args.index("--") + 1 :]
            its = {"fruitylang": {"command": cmd[0], "args": list(cmd[1:])}}
        (tmp_path / ".claude.json").write_text(json.dumps({"mcpServers": its}), encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(claude_link, "_claude", cli)
    return asked


def test_claude_is_connected_once_and_stays_out_when_taken_out(
    claude: list[tuple[str, ...]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not claude_link.by_itself()  # from source: never
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert claude_link.by_itself() and claude_link.linked()
    assert claude == [("mcp", "add", "--scope", "user", "fruitylang", "--", sys.executable, "mcp")]
    (tmp_path / ".claude.json").write_text("{}", encoding="utf-8")  # taken out by hand
    assert not claude_link.by_itself() and not claude_link.linked()
    assert claude_link.connect()["linked"]
    assert not claude_link.disconnect()["linked"]


def test_claude_gets_the_new_place_when_flang_moves(
    claude: list[tuple[str, ...]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    claude_link.by_itself()
    monkeypatch.setattr(claude_link, "program", lambda: Path("elsewhere/FruityLang.exe"))
    assert not claude_link.linked()
    assert claude_link.by_itself() and claude_link.linked()
    assert [a[1] for a in claude] == ["add", "remove", "add"]


def test_what_to_say_when_it_cant_be_done(
    claude: list[tuple[str, ...]], monkeypatch: pytest.MonkeyPatch
) -> None:
    words = claude_link.words(Path("C:/My Apps/FruityLang.exe"))
    assert f'-- "{Path("C:/My Apps/FruityLang.exe")}" mcp' in words
    monkeypatch.setattr(claude_link, "_claude", lambda *_a: (1, "no"))
    with pytest.raises(ValueError, match="Give Claude the prompt"):
        claude_link.connect()
    monkeypatch.setattr(locate, "claude_cli", lambda: None)
    with pytest.raises(ValueError, match="isn't on this computer"):
        claude_link.connect()
    monkeypatch.setattr(claude_link.mac, "ON", True)
    assert not claude_link.settled(Path("/Volumes/FruityLang/FruityLang.app/x"))
    assert claude_link.settled(Path("/Applications/FruityLang.app/x"))


def test_a_page_that_goes_is_noticed_at_once(engine: Engine) -> None:
    """Also when nothing happens in the song: it used to seem there until the next event."""
    doors, said = _doors()
    app = doors.around(create_app(engine, "t", doors=doors))
    with TestClient(cast(Any, app)) as page:
        head = {"X-Fruity-Token": "t"}
        ask = {"method": "window.opened", "params": {"pid": os.getpid()}}
        assert page.post("/rpc", json=ask, headers=head).json()["result"]["stays"]
        with page.websocket_connect("/api/v1/live?token=t") as s:
            s.receive_json()
            assert doors.pages == 1
        assert _until(lambda: doors.pages == 0)
        page.post("/rpc", json={**ask, "method": "window.closed"}, headers=head)
        assert _until(lambda: "stop" in said)


def test_a_page_that_stays_after_its_window_was_killed(engine: Engine) -> None:
    """A Mac keeps the web half of a killed window for a while. It's let go of; a page that is
    really open comes back and keeps the engine."""
    doors, said = _doors()
    doors.back = 0.6
    app = doors.around(create_app(engine, "t", doors=doors))
    with TestClient(cast(Any, app)) as page, page.websocket_connect("/api/v1/live?token=t"):
        doors._gone()  # pyright: ignore[reportPrivateUsage]
        assert _until(lambda: "stop" in said, 9)
    doors, said = _doors()
    doors.back = 1.0
    app = doors.around(create_app(engine, "t", doors=doors))
    with TestClient(cast(Any, app)) as page:
        with page.websocket_connect("/api/v1/live?token=t"):
            doors._gone()  # pyright: ignore[reportPrivateUsage]
            assert _until(lambda: doors.pages == 0, 9)
            with page.websocket_connect("/api/v1/live?token=t"):
                time.sleep(1.6)
                assert "stop" not in said
        assert _until(lambda: "stop" in said, 9)
