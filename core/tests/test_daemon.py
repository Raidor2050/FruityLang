"""fruityd over HTTP: token auth, RPC, the event WebSocket, and a real subprocess."""

# starlette's TestClient wraps httpx without full annotations
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fruitylang.cli import fast, remote
from fruitylang.daemon.__main__ import free_port, write_run_file
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app

TOKEN = "t0ken"


@pytest.fixture
def http(engine: Engine) -> Iterator[TestClient]:
    stopped: list[bool] = []
    app = create_app(engine, TOKEN, on_shutdown=lambda: stopped.append(True))
    with TestClient(app) as c:
        c.stopped = stopped  # type: ignore[attr-defined]
        yield c


def rpc(
    c: TestClient, method: str, params: dict[str, object] | None = None, token: str = TOKEN
) -> dict[str, object]:
    r = c.post(
        "/rpc", json={"method": method, "params": params or {}}, headers={"X-Fruity-Token": token}
    )
    return {"status": r.status_code, **r.json()}


def test_token_required(http: TestClient) -> None:
    assert rpc(http, "ping", token="wrong")["status"] == 401
    r = http.post("/rpc", json={"method": "ping"})
    assert r.status_code == 401


def test_rpc_ok_and_error(http: TestClient) -> None:
    ok = rpc(http, "status")
    assert ok["ok"] is True and ok["result"]["link"] == "linked"  # type: ignore[index]
    bad = rpc(http, "op", {"op": "mixer.set_pan", "args": {"index": 1, "pan": 7}})
    assert bad["ok"] is False and bad["error"]["code"] == "bad_args"  # type: ignore[index]


def test_shutdown_calls_back(http: TestClient) -> None:
    assert rpc(http, "shutdown")["result"] == {"stopping": True}
    assert http.stopped == [True]  # type: ignore[attr-defined]


def test_websocket_streams_state(http: TestClient, engine: Engine) -> None:
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect), http.websocket_connect("/ws?token=nope") as ws:
        ws.receive_json()  # wrong token: closed before accept
    with http.websocket_connect(f"/ws?token={TOKEN}") as ws:
        rpc(http, "op", {"op": "transport.set_tempo", "args": {"bpm": 123}})
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            event = ws.receive_json()
            if event.get("event") == "state" and event["data"]["tempo"] == 123:
                break
        else:
            pytest.fail("no state event with the new tempo")


def test_run_file_is_atomic(tmp_path: Path) -> None:
    card = tmp_path / "run" / "daemon.json"
    write_run_file(card, {"port": 1})
    assert json.loads(card.read_text(encoding="utf-8")) == {"port": 1}
    assert not card.with_suffix(".tmp").exists()
    assert 1024 < free_port() < 65536


def test_real_daemon_subprocess(capsys: pytest.CaptureFixture[str]) -> None:
    """The whole path: fast CLI -> HTTP -> fruityd (subprocess) -> FakeFL."""
    try:
        assert fast.run(["--fake", "status"]) == 0  # auto-starts fruityd --fake
        assert "linked (FakeFL)" in capsys.readouterr().out
        assert fast.run(["--fake", "tempo", "121"]) == 0
        capsys.readouterr()
        assert fast.run(["--fake", "--json", "status"]) == 0
        assert json.loads(capsys.readouterr().out)["state"]["tempo"] == 121
        info = remote.daemon_info(fake=True)
        assert info is not None and "token" not in info
    finally:
        assert remote.stop_daemon(fake=True)
    assert remote.daemon_info(fake=True) is None
    assert not remote.stop_daemon(fake=True)
