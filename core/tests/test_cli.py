from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fruitylang.cli import render
from fruitylang.cli.app import app
from fruitylang.cli.theme import ASCII_GLYPHS, GLYPH, choose_glyphs, safe

runner = CliRunner()


def _json(*args: str) -> dict[str, object]:
    result = runner.invoke(app, ["--fake", "--json", *args])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_status_text() -> None:
    result = runner.invoke(app, ["--fake", "status"])
    assert result.exit_code == 0
    assert "linked (FakeFL) · API 33 · 140 BPM · bar 1.1 · stopped" in result.stdout


def test_status_json() -> None:
    data = _json("status")
    assert data["ok"] is True and data["api"] == 33 and data["link"] == "linked"
    assert data["state"]["tempo"] == 140.0  # type: ignore[index]


def test_play_stop_rec() -> None:
    assert _json("play")["state"]["playing"] is True  # type: ignore[index]
    assert _json("stop")["state"]["playing"] is False  # type: ignore[index]
    assert _json("rec")["state"]["recording"] is True  # type: ignore[index]
    assert _json("rec", "--off")["state"]["recording"] is False  # type: ignore[index]


def test_tempo() -> None:
    result = runner.invoke(app, ["--fake", "tempo", "142.5"])
    assert result.exit_code == 0
    assert "✓ Tempo set to 142.5 BPM." in result.stdout
    assert "142.5 BPM" in result.stdout.splitlines()[-1]
    assert runner.invoke(app, ["--fake", "tempo", "600"]).exit_code != 0


@pytest.mark.parametrize(
    ("pos", "bar_beat"), [("17", "bar 17.1"), ("17.2", "bar 17.2"), ("3.4.95", "bar 3.4")]
)
def test_goto(pos: str, bar_beat: str) -> None:
    result = runner.invoke(app, ["--fake", "goto", pos])
    assert result.exit_code == 0, result.output
    assert bar_beat in result.stdout


@pytest.mark.parametrize("pos", ["0", "x", "17.", "17.5", "1.1.96"])
def test_goto_rejects_bad_positions(pos: str) -> None:
    result = runner.invoke(app, ["--fake", "goto", pos])
    assert result.exit_code == 1
    assert "✗" in result.stdout


def test_goto_bad_position_json() -> None:
    result = runner.invoke(app, ["--fake", "--json", "goto", "nope"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "bad_args"


def test_fake_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRUITY_FAKE", "1")
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0 and "FakeFL" in result.stdout


def test_missing_ports_message(monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.bridge import rtmidi_transport

    def no_ports(self: rtmidi_transport.RtMidiTransport, on_frame: object) -> None:
        raise rtmidi_transport.PortsMissing(["FruityLang Out"])

    monkeypatch.setattr(rtmidi_transport.RtMidiTransport, "open", no_ports)
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 1
    assert "not found" in result.stdout and "fruity doctor" in result.stdout


def test_timeout_message(monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.bridge.fakefl import FakeFL

    def never_starts(self: FakeFL) -> FakeFL:
        return self

    monkeypatch.setattr(FakeFL, "start", never_starts)  # FL never runs the script
    result = runner.invoke(app, ["--fake", "--timeout", "0.05", "play"])
    assert result.exit_code == 1
    assert "FL isn't answering" in result.stdout


def test_doctor_fake() -> None:
    result = runner.invoke(app, ["--fake", "doctor"])
    assert result.exit_code == 0, result.output
    assert "✓ FL answers" in result.stdout
    data = _json("doctor")
    assert data["ok"] is True


def test_setup_installs_and_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / "home"))
    fl_dir = tmp_path / "FL Studio"
    (fl_dir / "Settings").mkdir(parents=True)
    result = runner.invoke(app, ["--fake", "setup", "--fl-dir", str(fl_dir)])
    assert result.exit_code == 0, result.output
    assert "device_FruityLang.py installed" in result.stdout
    assert "Options > MIDI Settings" in result.stdout
    assert (fl_dir / "Settings" / "Hardware" / "FruityLang" / "fruity_wire.py").is_file()


def test_setup_without_fl_dir(tmp_path: Path) -> None:
    result = runner.invoke(app, ["setup", "--fl-dir", str(tmp_path / "nope")])
    assert result.exit_code == 1
    assert "Couldn't find" in result.stdout


def test_version() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0 and result.stdout.strip() == "0.0.1"


def test_ascii_fallback() -> None:
    choose_glyphs("cp1252")
    try:
        assert GLYPH == ASCII_GLYPHS
        line = render.status_line(link="linked", api=33, state={"tempo": 140, "ticks": 0})
        assert line.plain == "* linked | API 33 | 140 BPM | bar 1.1 | stopped"
        assert safe("≤ 50 ms · ok → fine 🎹") == "<= 50 ms | ok -> fine ?"
    finally:
        choose_glyphs("utf-8")
    assert safe("≤") == "≤"


def test_render_helpers() -> None:
    assert render.bar_beat(0, 96) == "1.1"
    assert render.bar_beat(96 * 4 * 16 + 96, 96) == "17.2"
    assert render.fmt_bpm(140.0) == "140"
    assert render.fmt_bpm(142.5) == "142.5"
    rec = render.status_line(link="linked", api=1, state={"recording": True, "tempo": 1})
    assert rec.plain.endswith("recording")
