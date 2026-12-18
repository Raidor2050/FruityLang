"""The `fruity` CLI, both paths: fast (stdlib) and Typer, against an in-process engine."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from fruitylang import __version__
from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.bridge.rtmidi_transport import PortsMissing
from fruitylang.cli import fast, remote
from fruitylang.cli.ansi import Out
from fruitylang.cli.app import app
from fruitylang.cli.theme import ASCII_GLYPHS, GLYPH, choose_glyphs, safe
from fruitylang.daemon.engine import Engine, local_rpc
from fruitylang.flproc import FlProcess
from fruitylang.journal.store import Journal

runner = CliRunner()
EXAMPLE = Path(__file__).parents[2] / "examples" / "trap-starter.fruity"
pytestmark = pytest.mark.usefixtures("engine")


def _json(*args: str) -> dict[str, Any]:
    result = runner.invoke(app, ["--fake", "--json", *args])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout.strip().splitlines()[-1])


def _fast(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    code = fast.run(["--fake", *args])
    return code, capsys.readouterr().out


# ── transport (M1 behaviour, now through the engine) ──────────────────────


def test_status_text() -> None:
    result = runner.invoke(app, ["--fake", "status"])
    assert result.exit_code == 0, result.output
    assert "linked (FakeFL) · API 33 · 140 BPM · bar 1.1 · stopped" in result.stdout


def test_status_json() -> None:
    data = _json("status")
    assert data["ok"] is True and data["api"] == 33 and data["link"] == "linked"
    assert data["state"]["tempo"] == 140.0


def test_play_stop_rec() -> None:
    assert _json("play")["state"]["playing"] is True
    assert _json("stop")["state"]["playing"] is False
    assert _json("rec")["state"]["recording"] is True
    assert _json("rec", "--off")["state"]["recording"] is False


def test_tempo_fast_path(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _fast(capsys, "tempo", "142.5")
    assert code == 0
    assert "✓ Tempo set to 142.5 BPM." in out
    assert "142.5 BPM" in out.splitlines()[-1]
    code, out = _fast(capsys, "tempo", "600")
    assert code == 1 and "outside" in out


def test_fake_state_persists_between_commands(capsys: pytest.CaptureFixture[str]) -> None:
    _fast(capsys, "tempo", "97")
    _code, out = _fast(capsys, "status")
    assert "97 BPM" in out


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
    assert json.loads(result.stdout)["error"]["code"] == "usage"


def test_fake_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRUITY_FAKE", "1")
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0 and "FakeFL" in result.stdout


# ── real-mode failures, one line + one fix ────────────────────────────────


class _NoPorts:
    def open(self, on_frame: object) -> None:
        raise PortsMissing(["FruityLang Out"])

    def send(self, frame: bytes) -> None: ...
    def close(self) -> None: ...
    def reopen(self) -> None: ...


def _real(tmp_path: Path, factory: Any) -> Engine:
    eng = Engine(
        factory,
        fake=False,
        journal=Journal(tmp_path / "real.db"),
        detect_fl=lambda: [FlProcess(1, "FL64.exe")],  # as if FL runs, whatever this PC has open
        ensure_ports=lambda: "ok",  # never touch the real loopMIDI from tests
    )
    remote.set_rpc(local_rpc(eng), fake=False)
    return eng


def test_missing_ports_message(tmp_path: Path) -> None:
    eng = _real(tmp_path, lambda: BridgeClient(_NoPorts()))  # type: ignore[arg-type]
    try:
        result = runner.invoke(app, ["status"])
        assert result.exit_code == 1
        assert "not found" in result.stdout and "fruity doctor" in result.stdout
    finally:
        remote.set_rpc(None)
        eng.close()


def test_timeout_message(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fl = FakeFL()
    monkeypatch.setattr(fl, "start", lambda: fl)  # FL never runs the script
    eng = _real(tmp_path, lambda: BridgeClient(FakeTransport(fl), timeout=0.05))
    try:
        result = runner.invoke(app, ["play"])
        assert result.exit_code == 1
        assert "FL isn't answering" in result.stdout
        assert "fruity doctor" in result.stdout
    finally:
        remote.set_rpc(None)
        eng.close()


# ── doctor & setup ────────────────────────────────────────────────────────


def test_doctor_fake() -> None:
    result = runner.invoke(app, ["--fake", "doctor"])
    assert result.exit_code == 0, result.output
    assert "✓ FL answers" in result.stdout
    assert "Bridge latency" in result.stdout
    assert _json("doctor")["ok"] is True


def test_setup_installs_and_checks(tmp_path: Path) -> None:
    fl_dir = tmp_path / "FL Studio"
    (fl_dir / "Settings").mkdir(parents=True)
    result = runner.invoke(app, ["--fake", "setup", "--fl-dir", str(fl_dir)])
    assert result.exit_code == 0, result.output
    assert "device_FruityLang.py installed" in result.stdout
    assert "Options > MIDI Settings" not in result.stdout  # FakeFL needs no MIDI wiring
    assert (fl_dir / "Settings" / "Hardware" / "FruityLang" / "fruity_wire.py").is_file()


def test_setup_without_fl_dir(tmp_path: Path) -> None:
    result = runner.invoke(app, ["setup", "--fl-dir", str(tmp_path / "nope")])
    assert result.exit_code == 1
    assert "Couldn't find" in result.stdout


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0 and result.stdout.strip() == __version__
    assert fast.run(["version"]) == 0
    assert capsys.readouterr().out.strip() == __version__


# ── run, check, fmt, undo, history ────────────────────────────────────────


def test_run_dry_run_sends_nothing(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    code, out = _fast(capsys, "run", str(EXAMPLE), "--dry-run")
    assert code == 0, out
    assert "Night Drive" in out and "63 steps" in out
    assert "Rename 3 channels" in out and "Add 6 markers" in out
    assert "Pending: drums" in out
    assert "Dry run: nothing was sent to FL." in out
    assert demo_fl.project.tempo == 140.0 and demo_fl.project.markers == []
    assert demo_fl.undo_points == []


def test_run_then_undo(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    code, out = _fast(capsys, "run", str(EXAMPLE))
    assert code == 0, out
    assert "Ran 63 steps" in out and "fruity undo" in out
    assert demo_fl.project.channels[6].name == "808"
    assert demo_fl.undo_points == ["FruityLang: Night Drive"]
    code, out = _fast(capsys, "history")
    assert "Night Drive" in out and "done" in out
    code, out = _fast(capsys, "undo")
    assert code == 0 and "Undid “Night Drive” with FL's undo" in out
    assert demo_fl.project.channels[6].name == "Sampler"
    code, out = _fast(capsys, "undo")
    assert code == 1 and "Nothing to undo" in out


def test_run_verbose_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    _code, out = _fast(capsys, "run", str(EXAMPLE), "--dry-run", "-v")
    assert "Set tempo to 140 BPM" in out and "Marker “verse 2”" in out
    code, out = _fast(capsys, "--json", "run", str(EXAMPLE), "--dry-run")
    data = json.loads(out)
    assert code == 0 and data["dry_run"] is True and len(data["steps"]) == 63
    assert data["bindings"][0] == {
        "track": "drums",
        "channels": [0, 1, 2, 3, 4, 5],
        "inserts": [1, 2, 3, 4, 5, 6],
        "playlist": 1,
        "color": 0xFF9F43,
    }


def test_run_reports_dsl_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.fruity"
    bad.write_text("tempo 140\nchords prog i VI voiceing open\n", encoding="utf-8")
    code, out = _fast(capsys, "run", str(bad))
    assert code == 1
    assert "2:18" in out and "^^^^^^^^" in out and "Did you mean `voicing`?" in out


def test_run_too_few_channels(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    song = tmp_path / "big.fruity"
    song.write_text("track drums -> mixer 1..12\n", encoding="utf-8")
    code, out = _fast(capsys, "run", str(song))
    assert code == 1
    assert "not enough channels" in out and "Channel rack" in out


def test_run_missing_file(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _fast(capsys, "run", "nope.fruity")
    assert code == 1 and "Can't read nope.fruity" in out


def test_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _fast(capsys, "check", str(EXAMPLE))
    assert code == 0 and "no errors (2 warnings)" in out
    bad = tmp_path / "bad.fruity"
    bad.write_text("track drums color tangerin\nkeys prog i\n", encoding="utf-8")
    code, out = _fast(capsys, "check", str(bad))
    assert code == 1
    assert "Did you mean `tangerine`?" in out and "no track named `keys`" in out


def test_fmt(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    song = tmp_path / "s.fruity"
    song.write_text("TEMPO 90\ntrack   Drums  ->  MIXER 1..2\n", encoding="utf-8")
    code, out = _fast(capsys, "fmt", "--check", str(song))
    assert code == 1 and "would reformat" in out
    code, _ = _fast(capsys, "fmt", str(song))
    assert code == 0
    assert song.read_text(encoding="utf-8") == "tempo 90\n\ntrack Drums  -> mixer 1..2\n"
    code, out = _fast(capsys, "fmt", "--check", str(song))
    assert code == 0 and "already formatted" in out


def test_example_is_formatted(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _fast(capsys, "fmt", "--check", str(EXAMPLE))
    assert code == 0, out


# ── direct ops, mixer and channel shorthands ──────────────────────────────


def test_mixer_shorthand(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    code, out = _fast(capsys, "mixer", "3", "vol", "-6db")
    assert code == 0 and "Insert 3 at -6 dB." in out
    _fast(capsys, "mixer", "3", "pan", "-20")
    _fast(capsys, "mixer", "3", "name", "Big", "Room")
    _fast(capsys, "mixer", "3", "mute")
    track = demo_fl.project.mixer[3]
    assert round(track.pan, 3) == -0.2 and track.name == "Big Room" and track.muted
    code, out = _fast(capsys, "mixer", "3", "mute")
    assert "(already set)" in out
    code, out = _fast(capsys, "mixer", "3", "explode")
    assert code == 1 and "unknown mixer action" in out


def test_channel_shorthand(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    code, out = _fast(capsys, "ch", "kick", "color", "tangerine")
    assert code == 0, out
    assert demo_fl.project.channels[0].color == 0xFF9F43
    _fast(capsys, "ch", "2", "rename", "Clap", "1")
    assert demo_fl.project.channels[1].name == "Clap 1"
    code, out = _fast(capsys, "ch", "kik", "mute")
    assert code == 1 and "Did you mean `kick`?" in out
    code, out = _fast(capsys, "ch")
    assert "Clap 1" in out and "#FF9F43" in out


def test_generic_op_and_ops_list(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    code, out = _fast(capsys, "op", "playlist.set_name", "index=2", "name=Bass")
    assert code == 0, out
    assert demo_fl.project.playlist[1].name == "Bass"
    code, out = _fast(capsys, "op", "mixer.set_pan", "index=3", "pan=5")
    assert code == 1 and "less than or equal to 1" in out
    code, out = _fast(capsys, "op", "mixer.explode")
    assert code == 1 and "no op called" in out
    code, out = _fast(capsys, "ops")
    assert "arrangement.add_marker" in out and "FL undo only" in out


def test_single_commands_are_undoable(capsys: pytest.CaptureFixture[str], demo_fl: FakeFL) -> None:
    _fast(capsys, "tempo", "100")
    _fast(capsys, "mixer", "1", "name", "Drums")
    _fast(capsys, "undo")
    assert demo_fl.project.mixer[1].name == "Insert 1"
    _fast(capsys, "undo")
    assert demo_fl.project.tempo == 140.0


def test_usage_errors(capsys: pytest.CaptureFixture[str]) -> None:
    for args, text in (
        (["tempo"], "Which tempo?"),
        (["play", "now"], "takes no arguments"),
        (["mixer", "x", "vol"], "Which insert"),
        (["mixer", "1", "vol"], "needs a value"),
        (["op", "x", "novalue"], "isn't key=value"),
        (["daemon", "explode"], "unknown daemon action"),
    ):
        code, out = _fast(capsys, *args)
        assert code == 1 and text in out, (args, out)


def test_daemon_status_when_not_running(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _fast(capsys, "daemon", "status")
    assert code == 0 and "isn't running" in out


def test_help_goes_to_typer() -> None:
    assert fast.wants_slow_path([])
    assert fast.wants_slow_path(["doctor"])
    assert fast.wants_slow_path(["run", "--help"])
    assert not fast.wants_slow_path(["run", "x.fruity"])
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("run", "undo", "mixer", "doctor", "fmt"):
        assert cmd in result.stdout


# ── output helpers ────────────────────────────────────────────────────────


def test_ascii_fallback() -> None:
    choose_glyphs("cp1252")
    try:
        assert GLYPH == ASCII_GLYPHS
        buf = io.StringIO()
        fast.status_line(
            Out(buf, color=False),
            {"link": "linked", "api": 33, "state": {"tempo": 140, "ticks": 0}},
        )
        assert buf.getvalue().strip() == "* linked | API 33 | 140 BPM | bar 1.1 | stopped"
        assert safe("≤ 50 ms · ok → “fine” 🎹") == '<= 50 ms | ok -> "fine" ?'
    finally:
        choose_glyphs("utf-8")
    assert safe("≤") == "≤"


def test_render_helpers() -> None:
    assert fast.bar_beat(0, 96) == "1.1"
    assert fast.bar_beat(96 * 4 * 16 + 96, 96) == "17.2"
    assert fast.fmt_bpm(140.0) == "140"
    assert fast.fmt_bpm(142.5) == "142.5"
    buf = io.StringIO()
    fast.status_line(
        Out(buf, color=False), {"link": "linked", "state": {"recording": True, "tempo": 1}}
    )
    assert buf.getvalue().strip().endswith("recording")


def test_colour_output() -> None:
    buf = io.StringIO()
    out = Out(buf, color=True)
    out.truecolor = True
    out.result("ok", "done")
    assert "\x1b[38;2;182;243;106m" in buf.getvalue()
    out.truecolor = False
    assert out.paint("x", "fail") == "\x1b[91mx\x1b[0m"
