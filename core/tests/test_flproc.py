"""FL process detection, the engine's FL watcher, and the FruityLang.exe launcher."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from fruitylang import flproc, launcher
from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.cli import fast, remote
from fruitylang.daemon.engine import Engine, EngineError, local_rpc
from fruitylang.flproc import FlProcess
from fruitylang.journal.store import Journal


def test_find_fl_returns_a_list() -> None:
    procs = flproc.find_fl()  # FL may or may not be running on the test machine
    assert isinstance(procs, list)
    assert all(p.name.lower() in flproc.WINDOWS_NAMES or "FL Studio" in p.path for p in procs)


def test_posix_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    out = "  12 /Applications/FL Studio 2024.app/Contents/MacOS/OsxFL\n  13 /usr/bin/zsh\n"

    def fake_run(*a: Any, **k: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(a, 0, stdout=out)

    monkeypatch.setattr(flproc.subprocess, "run", fake_run)
    assert flproc._find_posix() == [  # pyright: ignore[reportPrivateUsage]
        FlProcess(12, "OsxFL", "/Applications/FL Studio 2024.app/Contents/MacOS/OsxFL")
    ]


def test_detection_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> list[FlProcess]:
        raise OSError("no access")

    monkeypatch.setattr(flproc, "_find_windows" if sys.platform == "win32" else "_find_posix", boom)
    assert flproc.find_fl() == [] and not flproc.fl_running()


class Toggle:
    def __init__(self) -> None:
        self.running = False

    def __call__(self) -> list[FlProcess]:
        return [FlProcess(7, "FL64.exe", "C:/FL64.exe")] if self.running else []


@pytest.fixture
def real(tmp_path: Path) -> Any:
    fl = FakeFL()
    toggle = Toggle()
    eng = Engine(
        lambda: BridgeClient(FakeTransport(fl), timeout=0.3),
        fake=False,
        journal=Journal(tmp_path / "j.db"),
        detect_fl=toggle,
    )
    events: list[str] = []
    eng.on_event(lambda name, _e: events.append(name))
    yield eng, toggle, fl, events
    eng.close()
    fl.stop()


def test_status_when_fl_isnt_running(real: Any) -> None:
    eng, _toggle, _fl, _ = real
    st = eng.status()
    assert st == {
        "link": "down",
        "fl_running": False,
        "fake": False,
        "process": {"running": False, "pids": [], "path": ""},
        "apart": False,
    }


def test_watcher_links_when_fl_starts_and_drops_when_it_quits(real: Any) -> None:
    eng, toggle, _fl, events = real
    eng.watch_once()
    assert eng._client is None  # pyright: ignore[reportPrivateUsage]
    toggle.running = True
    eng.watch_once()
    assert events[0] == "fl_started" and "linked" in events
    assert eng._client is not None and eng._client.link is not None  # pyright: ignore[reportPrivateUsage]
    st = eng.status()
    assert st["fl_running"] and st["process"]["pids"] == [7] and st["api"] == 33
    toggle.running = False
    eng.watch_once()
    assert events[-1] == "fl_stopped" and eng._client is None  # pyright: ignore[reportPrivateUsage]


def test_watcher_thread_starts_and_stops(real: Any) -> None:
    eng, toggle, _fl, events = real
    toggle.running = True
    eng.start_watcher(interval=0.05)
    eng.start_watcher()  # idempotent
    from fruitylang.bridge.fakefl import wait_until

    assert wait_until(lambda: "linked" in events, 3)
    eng.stop_watcher()


def test_timeout_is_explained_when_fl_isnt_running(tmp_path: Path) -> None:
    fl = FakeFL()
    fl.start = lambda: fl  # type: ignore[method-assign]  # FL never answers
    toggle = Toggle()
    eng = Engine(
        lambda: BridgeClient(FakeTransport(fl), timeout=0.05),
        fake=False,
        journal=Journal(tmp_path / "j.db"),
        detect_fl=toggle,
    )
    try:
        with pytest.raises(EngineError) as info:
            eng.op("transport.play")
        assert info.value.code == "fl_not_running"
        toggle.running = True
        with pytest.raises(EngineError) as info:
            eng.op("transport.play")
        assert info.value.code == "timeout"  # FL runs, but the script doesn't answer
    finally:
        eng.close()


def test_cli_status_line_when_fl_isnt_running(
    real: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    eng, *_ = real
    remote.set_rpc(local_rpc(eng))
    try:
        assert fast.run(["status"]) == 0
        assert "FL Studio isn't running" in capsys.readouterr().out
    finally:
        remote.set_rpc(None)


# ── launcher ──────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("engine")
def test_launcher_routes_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        launcher.main(["--fake", "tempo", "99"])
    assert info.value.code == 0
    assert "Tempo set to 99 BPM" in capsys.readouterr().out
    assert launcher.run_cli(["--fake", "tempo", "9999"]) == 1


@pytest.mark.usefixtures("engine")
def test_launcher_console(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = iter(
        ["help", "", "fruity tempo 101", 'ch kick rename "Big Kick"', "bad 'quote", "quit"]
    )

    def fake_input(_prompt: str) -> str:
        return next(lines)

    monkeypatch.setattr("builtins.input", fake_input)
    assert launcher.console(fake=True) == 0
    out = capsys.readouterr().out
    assert "Not affiliated with Image-Line" in out
    assert "linked (FakeFL)" in out and "Commands" in out
    assert "Tempo set to 101 BPM" in out and "renamed “Big Kick”" in out
    assert "Couldn't read that" in out


def test_launcher_waits_for_fl(real: Any, capsys: pytest.CaptureFixture[str]) -> None:
    eng, toggle, *_ = real
    remote.set_rpc(local_rpc(eng))
    try:
        assert not launcher.wait_for_fl(fake=False, poll=0.01, limit=0.05)
        assert "Waiting for FL Studio" in capsys.readouterr().out
        toggle.running = True
        assert launcher.wait_for_fl(fake=False, poll=0.01, limit=1)
        assert "linked" in capsys.readouterr().out
    finally:
        remote.set_rpc(None)


def test_frozen_daemon_command(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    class P:
        pid = 1

        def poll(self) -> int:
            return 1

    def fake_popen(cmd: list[str], **_k: Any) -> P:
        seen.append(cmd)
        return P()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with pytest.raises(remote.RpcError):
        remote.start_daemon(fake=True)
    assert seen[0][1:] == ["--daemon", "--fake"]


def test_split_command_keeps_windows_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert launcher.split_command(r"run C:\songs\a.fruity --dry-run") == [
        "run",
        r"C:\songs\a.fruity",
        "--dry-run",
    ]
    assert launcher.split_command('ch kick rename "Big Kick"') == [
        "ch",
        "kick",
        "rename",
        "Big Kick",
    ]
    monkeypatch.setattr(sys, "platform", "linux")
    assert launcher.split_command("ch 'a b' x") == ["ch", "a b", "x"]


def test_strip_bom() -> None:
    assert launcher.strip_bom("﻿status") == "status"
    assert launcher.strip_bom("ï»¿status") == "status"
    assert launcher.strip_bom("status") == "status"
