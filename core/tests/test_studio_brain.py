"""The Studio's prompt side: edits, MIDI import, analysis, instant commands, the assistant."""

# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownLambdaType=false, reportPrivateUsage=false

from __future__ import annotations

import struct
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import analysis, assistant, edits, midi, model
from fruitylang.studio.roles import role

H = {"X-Fruity-Token": "tok"}
RACK = [
    {"index": i, "name": n, "mixer": 0, "muted": False}
    for i, n in enumerate(["808 Kick", "Snare", "Closed Hat", "Sub Bass", "3x Osc"])
]


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setattr("fruitylang.studio.service.fruity_home", lambda: tmp_path)
    monkeypatch.setattr("fruitylang.studio.assistant.fruity_home", lambda: tmp_path)
    eng = Engine(fake_client_factory(), fake=True, journal=Journal(tmp_path / "j.db"))
    yield eng
    eng.close()


@pytest.fixture
def api(engine: Engine) -> Iterator[TestClient]:
    with TestClient(create_app(engine, "tok")) as client:
        yield client


# ── edits ─────────────────────────────────────────────────────────────────


def test_edits_build_a_song_in_one_call() -> None:
    out = edits.apply(
        model.Project(),
        [
            {"do": "pattern", "id": "b", "name": "Beat", "bars": 2, "rows": {"0": "x...X...|o..."}},
            {"do": "pattern", "id": "m", "notes": {"4": ["C5", 0, "Eb5", 0]}},
            {"do": "clip", "pattern": "b", "lane": 9, "start": 4, "bars": 8},
        ],
    )
    beat, tune = out.patterns
    assert beat.rows["0"][:12] == [100, 0, 0, 0, 120, 0, 0, 0, 60, 0, 0, 0]
    assert len(beat.rows["0"]) == 32  # a short row repeats
    assert tune.notes["4"][:4] == [60, 0, 63, 0] and tune.rows["4"][2] == 100
    assert out.song_bar(4)[0][4] == (120, 60)
    assert len(out.lanes) == 10 and out.length() == 12


def test_a_bad_edit_changes_nothing_and_says_which() -> None:
    proj = model.starter()
    with pytest.raises(ValueError, match="edit 2: there's no pattern 'nope'"):
        edits.apply(proj, [{"do": "clear_clips"}, {"do": "clip", "pattern": "nope"}])
    assert proj == model.starter()
    with pytest.raises(ValueError, match="edit 1"):
        edits.apply(proj, [{"do": "pattern", "rows": {"Kick": "x"}}])


def test_growing_a_pattern_repeats_it() -> None:
    out = edits.apply(model.starter(), [{"do": "pattern", "id": "p1", "bars": 2}])
    row = out.patterns[0].rows["0"]
    assert len(row) == 32 and row[:16] == row[16:]


# ── MIDI ──────────────────────────────────────────────────────────────────


def _midi(*tracks: bytes, ppq: int = 96) -> bytes:
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ppq)
    for t in tracks:
        body = t + b"\x00\xff\x2f\x00"
        out += b"MTrk" + struct.pack(">I", len(body)) + body
    return out


def test_midi_lands_on_matching_channels() -> None:
    drums = b"\x00\xff\x51\x03\x07\xa1\x20" + b"".join(
        # kick, then snare a beat later; running status, then note offs
        b"\x00\x99\x24\x64\x00\x2a\x50\x60\x26\x64\x60\x89\x26\x00"
        for _ in range(2)
    )
    lead = b"\x00\xff\x03\x04Lead\x00\x90\x3c\x64\x00\x40\x5a\x18\x43\x64"  # C+E chord, then G
    song, report = midi.add_to(model.Project(), _midi(drums, lead), RACK, name="x", start=2)
    assert report["tempo"] == 120.0 and report["parts"] == ["Drums", "Lead"]
    beat, tune = song.patterns
    assert set(beat.rows) == {"0", "1", "2"}  # kick, snare, hat
    assert beat.rows["0"][0] == 100 and beat.rows["1"][4] == 100
    assert [n[:1] + n[2:] for n in tune.roll["4"]] == [(0, 60, 100), (0, 64, 90), (1, 67, 100)]
    assert tune.bar(0)[4][0] == (90, 64)  # live, one voice per step: the chord's top note
    assert [c.start for c in song.clips] == [2, 2] and song.lanes[1].name == "Lead"


def test_repeated_midi_bars_share_a_pattern() -> None:
    hit = b"\x00\x99\x24\x64" + b"\x83\x00\x24\x00"  # one kick a bar (384 ticks)
    song, _ = midi.add_to(model.Project(), _midi(hit * 16), RACK)
    assert len(song.patterns) == 1 and len(song.clips) == 4


@pytest.mark.parametrize("junk", [b"", b"RIFFnope", _midi(b"\x00\x99\x24")[:-6]])
def test_junk_midi_is_refused(junk: bytes) -> None:
    with pytest.raises(ValueError):
        midi.add_to(model.Project(), junk, RACK)


# ── analysis ──────────────────────────────────────────────────────────────


def test_roles_from_names() -> None:
    names = ["808 Kick", "808", "Closed Hat", "Open Hat", "Clap_01", "3x Osc", "What"]
    assert [role(n) for n in names] == ["kick", "bass", "hat", "openhat", "clap", "melody", "other"]


def test_analysis_finds_what_matters() -> None:
    c_major = [60, 62, 64, 65, 67, 69, 71, 72]
    song = edits.apply(
        model.Project(),
        [
            {"do": "pattern", "id": "b", "rows": {"0": "x...", "2": "x.x."}},
            {"do": "pattern", "id": "m", "notes": {"4": c_major}},
            {"do": "clip", "pattern": "b", "bars": 16},
            {"do": "clip", "pattern": "m", "lane": 1, "bars": 16},
        ],
    )
    out = analysis.analyze(song, RACK, {0: 1.4})
    texts = " / ".join(f["text"] for f in out["findings"])
    assert out["key"] == "C major" and out["energy"] == [1.0] * 16
    for want in ("No snare", "Bars 1 to 16", "equally loud", "Master peaked at +2.9 dB", "Master"):
        assert want in texts, texts
    assert analysis.analyze(model.Project(), [])["findings"][0]["kind"] == "start"


# ── the API ───────────────────────────────────────────────────────────────


def test_channel_controls_reach_fl(api: TestClient) -> None:
    for body in ({"mute": True}, {"volume": 0.5}, {"insert": 3}, {"solo": True}, {"pan": -0.5}):
        r = api.patch("/api/v1/channels/1", headers=H, json=body)
        assert r.json()["ok"], (body, r.json())
    ch = api.get("/api/v1/fl", headers=H).json()["result"]["channels"][1]
    assert ch["mixer"] == 3 and abs(ch["volume"] - 0.5) < 0.01


def test_uploads(api: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kick = _midi(b"\x00\x90\x3c\x64")
    r = api.post("/api/v1/studio/midi?name=Tune&start=8", headers=H, content=kick).json()
    assert r["ok"] and r["result"]["parts"] == ["Tune"]
    monkeypatch.setattr("fruitylang.studio.assets.load_into_fl", lambda p: None)
    r = api.post(
        "/api/v1/library/import?name=..%5Cmy%3Akick.wav", headers=H, content=b"RIFF" + bytes(99)
    ).json()
    assert Path(r["result"]["path"]).parent == tmp_path / "Samples"
    r = api.post("/api/v1/library/import?name=run.exe", headers=H, content=b"x").json()
    assert not r["ok"]
    assert api.post("/api/v1/studio/midi", content=kick).status_code == 401


def test_system_says_the_simulator_is_ready(api: TestClient) -> None:
    checks = api.post("/api/v1/system/start", headers=H).json()["result"]["checks"]
    assert checks[0]["id"] == "fl" and checks[0]["ok"]
    assert not api.post("/api/v1/system/nonsense", headers=H).json()["ok"]


# ── the prompt ────────────────────────────────────────────────────────────


def test_instant_commands_skip_claude_and_can_be_taken_back(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(assistant, "claude_cli", lambda: None)
    brain = engine.studio.assistant
    out = brain.ask("set tempo to 87")
    assert out["instant"] and out["text"] == "Tempo 87" and out["can_revert"]
    assert engine.raw("transport.get_state")["tempo"] == 87
    assert brain.revert()["fl_undone"] == 1
    assert engine.raw("transport.get_state")["tempo"] != 87
    brain.ask("loop off")
    assert engine.studio.project.loop is False
    brain.revert()
    assert engine.studio.project.loop is True
    brain.ask("tempo 99")
    engine.op("channels.mute", {"index": 1, "on": True})  # the user, afterwards
    out = brain.revert()
    assert out["fl_undone"] == 0 and "left as it is" in out["notes"][0]
    assert engine.raw("channels.list")[1]["muted"]
    with pytest.raises(FileNotFoundError, match="Claude Code"):
        brain.ask("make it darker")
    assert not brain.busy


FAKE_CLAUDE = """
import json, sys
text = sys.stdin.read()
def say(**m): print(json.dumps(m), flush=True)
say(type="assistant", message={"content": [
    {"type": "tool_use", "name": "mcp__fruitylang__studio_edit", "input": {}}]})
say(type="result", is_error="BOOM" in text, result="ok: " + text.splitlines()[-1],
    session_id="s1")
"""


def test_assistant_streams_steps_and_keeps_the_conversation(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "claude.py"
    script.write_text(FAKE_CLAUDE)
    sessions: list[str | None] = []

    def command(_exe: str, *, model: str, session: str | None, fake: bool) -> list[str]:
        sessions.append(session)
        return [sys.executable, str(script)]

    monkeypatch.setattr(assistant, "claude_cli", lambda: "claude")
    monkeypatch.setattr(assistant, "command", command)
    seen: list[dict[str, Any]] = []
    engine.on_event(lambda _n, e: seen.append(e) if e.get("event") == "assistant" else None)
    brain = engine.studio.assistant

    def ask(text: str) -> dict[str, Any]:
        seen.clear()
        brain.ask(text, focus="Beat")
        deadline = time.time() + 10
        while brain.busy and time.time() < deadline:
            time.sleep(0.01)
        return seen[-1]

    done = ask('add "swing" & <hats> --now')  # reaches Claude on stdin, whole
    assert done["phase"] == "done" and done["text"] == 'ok: add "swing" & <hats> --now'
    assert [e["phase"] for e in seen] == ["start", "step", "done"]
    assert seen[1]["text"] == "writing the song"
    assert ask("more")["phase"] == "done"
    assert sessions == [None, "s1"]
    assert ask("BOOM")["phase"] == "error"


def test_claude_gets_only_our_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assistant, "fruity_home", lambda: tmp_path)
    cmd = assistant.command("claude", model="fast", session=None)
    assert cmd[cmd.index("--tools") + 1] == "WebSearch" and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--allowedTools") + 1] == "mcp__fruitylang,WebSearch"


def test_songs_from_a_genre_need_no_claude(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assistant, "claude_cli", lambda: None)
    brain = engine.studio.assistant
    assert brain.ask("make a trance song in F minor at 140")["instant"]
    assert engine.studio.project.tempo == 140 and engine.studio.project.clips
    out = brain.ask("Cook me something dark in lofi, in C minor, 78 bpm please")
    assert out["instant"] and "Claude Code" in out["text"]
    assert engine.studio.project.tempo == 78
    with pytest.raises(FileNotFoundError, match="works without it"):
        brain.ask("make the second verse sadder")


def test_a_missing_claude_is_not_a_setup_problem(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(assistant, "claude_cli", lambda: None)
    status = engine.studio.system.status()
    assert status["ready"] and status["next"] is None
    assert any(c["id"] == "claude" and not c["ok"] for c in status["checks"])


def test_tempo_is_kept_while_fl_is_closed(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "fake", False)
    monkeypatch.setattr(engine, "detect_fl", lambda: [])
    engine.studio.tempo(93)
    assert engine.studio.project.tempo == 93


def test_a_busy_fl_is_not_a_dead_port(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    clock, busy = [100.0], [True]
    monkeypatch.setattr("fruitylang.studio.system.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("fruitylang.bridge.rtmidi_transport.dead_ports", lambda: ["FruityLang Out"])
    monkeypatch.setattr("fruitylang.studio.files.fl_busy", lambda _e: busy[0])
    monkeypatch.setattr(engine, "link", lambda: None)
    system = engine.studio.system

    def probe() -> bool:
        clock[0] += 11
        return system._ports_dead()  # pyright: ignore[reportPrivateUsage]

    assert [probe(), probe(), probe()] == [False, False, False]
    busy[0] = False
    assert [probe(), probe()] == [False, True]
