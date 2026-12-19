"""FruityLang Studio: project model, sampler presets, live player, API v1 and MCP."""

# starlette's TestClient wraps httpx without full annotations
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownLambdaType=false

from __future__ import annotations

import io
import json
import struct
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import assets, model
from fruitylang.studio.player import Player


def _project() -> model.Project:
    return model.Project(
        patterns=[
            model.Pattern(id="a", bars=1, rows={"0": [100, 0, 0, 0] * 4}),
            model.Pattern(id="b", bars=2, rows={"1": [0] * 16 + [90] + [0] * 15}),
        ],
        clips=[
            model.Clip(id="c1", pattern="a", lane=0, start=0, bars=4),
            model.Clip(id="c2", pattern="b", lane=1, start=2, bars=2),
        ],
    )


def test_song_bar_merges_clips_and_honours_mute() -> None:
    p = _project()
    assert p.length() == 4
    assert set(p.song_bar(0)) == {0}
    assert p.song_bar(3)[1][0] == (90, 60)  # second bar of pattern b
    assert set(p.song_bar(2)) == {0}  # b's first bar is empty
    p.lanes[0].mute = True
    assert set(p.song_bar(3)) == {1}
    assert p.song_bar(9) == {}


def _events(data: bytes) -> list[tuple[int, bytes]]:
    out: list[tuple[int, bytes]] = []
    p = 22
    while p < len(data):
        eid = data[p]
        p += 1
        if eid < 64:
            raw, p = data[p : p + 1], p + 1
        elif eid < 128:
            raw, p = data[p : p + 2], p + 2
        elif eid < 192:
            raw, p = data[p : p + 4], p + 4
        else:
            n = s = 0
            while True:
                b = data[p]
                p += 1
                n |= (b & 0x7F) << s
                s += 7
                if not b & 0x80:
                    break
            raw, p = data[p : p + n], p + n
        out.append((eid, raw))
    return out


def test_sampler_preset_inserts_sample_path_after_channel_type() -> None:
    body = bytes([21, 0]) + bytes([192, 3]) + b"ab\x00" + bytes([64, 1, 0])
    tpl = (
        b"FLhd"
        + struct.pack("<IhHH", 6, 0x20, 1, 96)
        + b"FLdt"
        + struct.pack("<I", len(body))
        + body
    )
    out = assets.sampler_preset(tpl, Path("C:/s/kick.wav"), "kick")
    ev = _events(out)
    ids = [e for e, _ in ev]
    assert ids == [21, 196, 64, 192]
    assert ev[1][1].rstrip(b"\x00").endswith(b"kick.wav")
    assert struct.unpack("<I", out[18:22])[0] == len(out) - 22


class FakeRaw:
    """Records steps.write calls and plays back a scripted transport position."""

    def __init__(self) -> None:
        self.writes: list[dict[str, Any]] = []
        self.ticks = 0
        self.playing = True

    def __call__(self, op: str, args: dict[str, Any] | None) -> Any:
        if op == "steps.write":
            self.writes.append(args or {})
        if op == "transport.get_state":
            return {"ticks": self.ticks, "ppq": 96, "playing": self.playing}
        return None


def test_player_double_buffers_bars() -> None:
    raw, proj = FakeRaw(), _project()
    seen: list[dict[str, Any]] = []
    player = Player(raw, lambda: proj, seen.append)
    player.play("song", 2)
    first = {(w["start"], r["index"]) for w in raw.writes for r in w["rows"] if any(r["bits"])}
    assert first == {(0, 0), (16, 0), (16, 1)}  # bar 2 in half 0, bar 3 in half 1
    raw.writes.clear()
    raw.ticks = 400  # FL moved into the second half: bar 3 sounds, bar 0 (loop) gets written
    deadline = time.time() + 2
    while player.bar != 3 and time.time() < deadline:
        time.sleep(0.02)
    player.stop()
    assert player.bar == 3
    assert raw.writes and raw.writes[0]["start"] == 0
    assert any(e.get("event") == "player" for e in seen)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr("fruitylang.studio.service.fruity_home", lambda: tmp_path)
    fl = FakeFL()
    eng = Engine(
        lambda: BridgeClient(FakeTransport(fl)), fake=True, journal=Journal(tmp_path / "j.db")
    )
    with TestClient(create_app(eng, "tok")) as client:
        yield client
    eng.close()


def test_api_v1_needs_the_token(api: TestClient) -> None:
    assert api.get("/api/v1/status").status_code == 401
    r = api.get("/api/v1/status", headers={"X-Fruity-Token": "tok"})
    assert r.json()["result"]["api"] == "v1"


def test_api_v1_studio_roundtrip_and_live_writes(api: TestClient) -> None:
    h = {"X-Fruity-Token": "tok"}
    proj = api.get("/api/v1/studio", headers=h).json()["result"]
    proj["patterns"][0]["rows"]["1"] = [0, 0, 100, 0] * 4
    assert api.put("/api/v1/studio", headers=h, json=proj).json()["result"]["rev"] == 1
    assert api.post(
        "/api/v1/transport/play", headers=h, json={"mode": "pattern", "pattern": "p1"}
    ).json()["ok"]
    grid = api.post(
        "/api/v1/op",
        headers=h,
        json={"op": "channels.step_grid", "args": {"index": 1, "length": 16}},
    ).json()
    assert grid["result"]["result"]["bits"][2] == 1  # the live player wrote it into FL
    assert api.post("/api/v1/transport/stop", headers=h).json()["ok"]
    assert api.get("/studio").status_code == 200  # the page itself is public, static
    assert api.get("/studio/..%2Fservice.py").status_code == 404


def test_mcp_lists_tools_and_reports_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang import mcp_server
    from fruitylang.cli.remote import RpcError

    def boom(method: str, params: Any = None) -> Any:
        raise RpcError("fl_not_running", "FL Studio isn't running.", None)

    monkeypatch.setattr(mcp_server, "_rpc", boom)
    monkeypatch.setattr("fruitylang.cli.remote.ensure_daemon", lambda fake: {})
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fl_status"}},
    ]
    out = io.StringIO()
    mcp_server.serve(io.StringIO("\n".join(json.dumps(x) for x in lines)), out)
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    assert "fl_run_script" in {t["name"] for t in replies[1]["result"]["tools"]}
    assert (
        replies[2]["result"]["isError"]
        and "isn't running" in replies[2]["result"]["content"][0]["text"]
    )
