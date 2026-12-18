"""Zero-touch wiring (loopMIDI ports, FL's MIDI settings, start-at-login).

Runs against throwaway keys under HKCU\\Software\\FruityLangTest, never the real
loopMIDI / FL / Run keys. Windows only.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="registry: Windows only")

ROOT = r"Software\FruityLangTest"


def _delete_tree(path: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree(f"{path}\\{child}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except OSError:
        pass


@pytest.fixture
def reg(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from fruitylang.setup import autoconfig, autostart

    _delete_tree(ROOT)
    monkeypatch.setattr(autoconfig, "LOOPMIDI_KEY", ROOT + r"\loopMIDI")
    monkeypatch.setattr(autoconfig, "FL_DEVICES_KEY", ROOT + r"\FL\Devices")
    monkeypatch.setattr(autostart, "RUN_KEY", ROOT + r"\Run")
    yield
    _delete_tree(ROOT)


def _fl(name: str, side: str, **values: str) -> None:
    from fruitylang.setup import autoconfig

    sub = "MIDI input" if side == "input" else "MIDI output"
    autoconfig._write(f"{autoconfig.FL_DEVICES_KEY}\\{sub}\\{name}", values)  # pyright: ignore[reportPrivateUsage]


@pytest.mark.usefixtures("reg")
def test_configure_fl_from_scratch_avoids_used_ports(tmp_path: Path) -> None:
    from fruitylang.setup import autoconfig

    _fl("Keyboard", "input", Port="1", Enabled="1", Type="0")
    _fl("Synth", "output", Port="2")
    _fl("FruityLang Out", "output", Port="3")  # the loop FL created in real testing
    assert not autoconfig.fl_configured()
    result = autoconfig.configure_fl(fl_running=False)
    assert result.backup is not None and result.backup.is_file()
    s = autoconfig.fl_midi_settings()
    assert s["input"]["FruityLang Out"] == {
        "Type": "-3",
        "ScriptFolder": "FruityLang",
        "Port": "3",
        "Enabled": "1",
    }
    assert s["output"]["FruityLang In"]["Port"] == "3"
    assert s["output"]["FruityLang Out"]["Port"] == "199"  # parked, not "none": FL re-pairs that
    assert autoconfig.fl_configured()
    again = autoconfig.configure_fl(fl_running=True)  # already right: no need to close FL
    assert not again.changed and again.notes


@pytest.mark.usefixtures("reg")
def test_configure_fl_refuses_while_fl_runs() -> None:
    from fruitylang.setup import autoconfig

    with pytest.raises(autoconfig.FlIsRunning):
        autoconfig.configure_fl(fl_running=True)


@pytest.mark.usefixtures("reg")
def test_existing_port_is_kept_and_second_input_disabled() -> None:
    from fruitylang.setup import autoconfig

    _fl("FruityLang Out", "input", Port="7", Enabled="0", Type="0", ScriptFolder="")
    _fl("FruityLang In", "input", Port="7", Enabled="1", Type="0")
    autoconfig.configure_fl(fl_running=False)
    s = autoconfig.fl_midi_settings()
    assert s["input"]["FruityLang Out"]["Port"] == "7"
    assert s["input"]["FruityLang In"]["Enabled"] == "0"


@pytest.mark.usefixtures("reg")
def test_output_with_no_port_is_not_configured() -> None:
    """FL 21 gives an unported same-named output the script's port: a loop that hangs FL."""
    from fruitylang.setup import autoconfig

    _fl("FruityLang Out", "input", Port="5", Enabled="1", Type="-3", ScriptFolder="FruityLang")
    _fl("FruityLang In", "output", Port="5")
    _fl("FruityLang Out", "output", Port="-1")
    _fl("Synth", "output", Port="199")
    assert not autoconfig.fl_configured()
    autoconfig.configure_fl(fl_running=False)
    assert autoconfig.fl_midi_settings()["output"]["FruityLang Out"]["Port"] == "198"
    assert autoconfig.fl_configured()


@pytest.mark.usefixtures("reg")
def test_loopmidi_ports_are_added_once() -> None:
    from fruitylang.setup import autoconfig

    autoconfig._write(autoconfig.LOOPMIDI_KEY + r"\Ports", {"Other": 1})  # pyright: ignore[reportPrivateUsage]
    assert autoconfig.ensure_loopmidi_ports() == ["FruityLang Out", "FruityLang In"]
    assert autoconfig.ensure_loopmidi_ports() == []
    assert autoconfig.loopmidi_ports() == ["FruityLang In", "FruityLang Out", "Other"]


@pytest.mark.usefixtures("reg")
def test_autostart_on_off() -> None:
    from fruitylang.setup import autostart

    assert autostart.enabled() is None
    cmd = autostart.enable()
    assert "--start-daemon" in cmd and autostart.enabled() == cmd
    assert autostart.disable() and autostart.enabled() is None
    assert not autostart.disable()


def test_engine_starts_loopmidi_when_ports_vanish(tmp_path: Path) -> None:
    from fruitylang.bridge.client import BridgeClient
    from fruitylang.bridge.rtmidi_transport import PortsMissing
    from fruitylang.daemon.engine import Engine
    from fruitylang.flproc import FlProcess
    from fruitylang.journal.store import Journal

    class NoPorts:
        def open(self, on_frame: object) -> None:
            raise PortsMissing(["FruityLang Out"])

        def send(self, frame: bytes) -> None: ...
        def close(self) -> None: ...
        def reopen(self) -> None: ...

    calls: list[str] = []

    def ensure() -> str:
        calls.append("x")
        return "started"

    eng = Engine(
        lambda: BridgeClient(NoPorts()),  # type: ignore[arg-type]
        journal=Journal(tmp_path / "j.db"),
        detect_fl=lambda: [FlProcess(1, "FL64.exe")],
        ensure_ports=ensure,
    )
    events: list[str] = []
    eng.on_event(lambda n, _e: events.append(n))
    try:
        eng.watch_once()
        eng.watch_once()  # throttled: loopMIDI isn't started twice within 30 s
        assert calls == ["x"] and "ports" in events
    finally:
        eng.close()
