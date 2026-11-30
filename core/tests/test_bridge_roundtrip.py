"""M1 acceptance: round trips between BridgeClient and the real device script (in FakeFL)."""

from __future__ import annotations

import time
from typing import Any

import pytest

from fruitylang.bridge import wire
from fruitylang.bridge.client import (
    BridgeClient,
    BridgeError,
    BridgeTimeout,
    FakeTransport,
    LinkState,
    Unsupported,
)
from fruitylang.bridge.fakefl import FakeFL, Project, wait_until
from fruitylang.fl_files import script_version


def test_handshake(client: BridgeClient, fake: FakeFL) -> None:
    link = client.link
    assert link is not None
    assert link.script_version == script_version()
    assert link.proto == wire.PROTOCOL_VERSION
    assert link.api == 33
    assert "21.2" in link.fl_version
    assert {"hello", "transport.play", "transport.set_tempo"} <= link.ops
    assert client.link_state is LinkState.LINKED
    assert fake.project.hint == "FruityLang connected"


def test_play_stop(client: BridgeClient, fake: FakeFL) -> None:
    client.call("transport.play")
    assert fake.project.playing
    client.call("transport.play")  # already playing: must not toggle to pause
    assert fake.project.playing
    client.call("transport.stop")
    assert not fake.project.playing


def test_record_explicit_state(client: BridgeClient, fake: FakeFL) -> None:
    client.call("transport.record", {"on": True})
    client.call("transport.record", {"on": True})
    assert fake.project.recording
    client.call("transport.record", {"on": False})
    assert not fake.project.recording


def test_tempo_goes_through_rec_event(client: BridgeClient, fake: FakeFL) -> None:
    result = client.call("transport.set_tempo", {"bpm": 142.5})
    assert result == {"before": {"bpm": 140.0}, "tempo": 142.5}
    assert fake.project.tempo == 142.5
    event_id, value, flags = fake.rec_events[-1]
    assert (event_id, value) == (1073741829, 142500)
    assert flags & 16  # REC_UpdateControl


@pytest.mark.parametrize("bpm", [9, 523, "fast", True, None])
def test_tempo_validation(client: BridgeClient, fake: FakeFL, bpm: Any) -> None:
    with pytest.raises(BridgeError) as e:
        client.call("transport.set_tempo", {"bpm": bpm} if bpm is not None else {})
    assert e.value.code == "bad_args"
    assert fake.project.tempo == 140.0


def test_set_position_switches_to_song_mode(client: BridgeClient, fake: FakeFL) -> None:
    assert fake.project.loop_mode == 0
    result = client.call("transport.set_position", {"bar": 17, "beat": 2, "tick": 0})
    assert result == {"before": {"ticks": 0, "mode": "pattern"}, "ticks": (16 * 4 + 1) * 96}
    assert fake.project.ticks == 6240
    assert fake.project.loop_mode == 1
    client.call("transport.set_position", {"bar": 1})
    assert fake.project.loop_mode == 1  # stays in song mode


def test_set_position_validation(client: BridgeClient) -> None:
    for bad in ({"bar": 0}, {"bar": 2, "beat": 5}, {"bar": 2, "tick": 96}, {"bar": 1.5}):
        with pytest.raises(BridgeError):
            client.call("transport.set_position", bad)


def test_loop_mode(client: BridgeClient, fake: FakeFL) -> None:
    client.call("transport.set_loop_mode", {"mode": "song"})
    client.call("transport.set_loop_mode", {"mode": "song"})
    assert fake.project.loop_mode == 1
    client.call("transport.set_loop_mode", {"mode": "pattern"})
    assert fake.project.loop_mode == 0
    with pytest.raises(BridgeError):
        client.call("transport.set_loop_mode", {"mode": "arrangement"})


def test_get_state(client: BridgeClient, fake: FakeFL) -> None:
    fake.project.tempo = 128.0
    fake.project.ticks = 384
    state = client.get_state()
    assert state["tempo"] == 128.0
    assert state["ticks"] == 384
    assert state["ppq"] == 96
    assert state["counts"] == {"channels": 4, "mixer": 127, "patterns": 1, "playlist": 500}
    assert client.state == state


def test_hint(client: BridgeClient, fake: FakeFL) -> None:
    client.call("ui.set_hint", {"text": "Laid down 2 bars"})
    assert fake.project.hint == "Laid down 2 bars"
    with pytest.raises(BridgeError):
        client.call("ui.set_hint", {"text": "x" * 201})


def test_state_is_pushed_after_changes(client: BridgeClient, fake: FakeFL) -> None:
    seen: list[dict[str, Any]] = []
    client.on_event(lambda name, ev: seen.append(ev) if name == "state" else None)
    client.call("transport.set_tempo", {"bpm": 99})
    assert wait_until(lambda: any(e["data"]["tempo"] == 99 for e in seen))
    assert client.state is not None and client.state["tempo"] == 99


def test_state_push_is_throttled(client: BridgeClient, fake: FakeFL) -> None:
    stamps: list[float] = []
    client.on_event(lambda name, _ev: stamps.append(time.monotonic()) if name == "state" else None)
    end = time.monotonic() + 0.4
    while time.monotonic() < end:
        fake.project.ticks += 1
        fake._changed()  # pyright: ignore[reportPrivateUsage]
        time.sleep(0.002)
    assert len(stamps) >= 3
    assert len(stamps) <= 0.4 * 20 + 2  # ≤ 20 Hz (plus edge slack)


def test_unknown_op_is_refused_locally(client: BridgeClient, fake: FakeFL) -> None:
    sent_before = len(fake.sent)
    with pytest.raises(Unsupported) as e:
        client.call("transport.teleport")
    assert "doesn't know" in e.value.message
    assert len(fake.sent) == sent_before  # nothing went over the wire


def test_script_rejects_unknown_op_too(client: BridgeClient) -> None:
    with pytest.raises(BridgeError) as e:
        client._request("mixer.explode", {})  # pyright: ignore[reportPrivateUsage]
    assert e.value.code == "unknown_op"


def test_capability_gating_by_api_version() -> None:
    fake = FakeFL(api_version=7)  # below getRecPPQ (v8)
    c = BridgeClient(FakeTransport(fake), timeout=0.5)
    try:
        c.connect()
        with pytest.raises(Unsupported) as e:
            c.call("transport.set_position", {"bar": 2})
        assert "needs FL scripting API 8" in e.value.message
        c.call("transport.set_tempo", {"bpm": 120})  # v7 is enough
    finally:
        c.close()
        fake.stop()


def test_proto_mismatch() -> None:
    fake = FakeFL()
    c = BridgeClient(FakeTransport(fake), timeout=0.5)
    try:
        c.transport.open(c._on_frame)  # pyright: ignore[reportPrivateUsage]
        with pytest.raises(BridgeError) as e:
            c._request("hello", {"proto": 99})  # pyright: ignore[reportPrivateUsage]
        assert e.value.code == "proto_mismatch"
    finally:
        fake.stop()


def test_large_request_is_chunked(client: BridgeClient, fake: FakeFL) -> None:
    text = "é" * 150  # 300 UTF-8 bytes -> 2 frames
    assert len(wire.encode(wire.T_REQUEST, 1, {"op": "ui.set_hint", "args": {"text": text}})) == 2
    client.call("ui.set_hint", {"text": text})
    assert fake.project.hint == text


def test_ping_latency(client: BridgeClient) -> None:
    rtts = sorted(client.ping() for _ in range(20))
    assert rtts[len(rtts) // 2] < 0.05  # ≤ 50 ms round trip (spec target)


def test_timeout_when_fl_stops_answering(client: BridgeClient, fake: FakeFL) -> None:
    fake.freeze()
    client.timeout = 0.1
    started = time.monotonic()
    with pytest.raises(BridgeTimeout):
        client.call("transport.play")
    assert time.monotonic() - started < 1.0
    assert not fake.project.playing


def test_writes_are_not_retried_but_reads_are(client: BridgeClient, fake: FakeFL) -> None:
    client.timeout = 0.1
    fake.freeze()
    before = fake.received
    with pytest.raises(BridgeTimeout):
        client.call("transport.play")
    assert fake.received - before == 1  # the write went out once
    with pytest.raises(BridgeTimeout):
        client._request("transport.get_state", {})  # pyright: ignore[reportPrivateUsage]
    assert fake.received - before == 3  # the read was tried twice


def test_recovers_after_fl_comes_back(client: BridgeClient, fake: FakeFL) -> None:
    client.timeout = 0.1
    fake.freeze()
    with pytest.raises(BridgeTimeout):
        client.call("transport.play")
    fake.thaw()
    client.timeout = 0.5
    client.call("transport.stop")  # re-handshakes, then works
    assert client.link_state is LinkState.LINKED
    transport = client.transport
    assert isinstance(transport, FakeTransport) and transport.reopens == 1


def test_recovers_after_script_reload(client: BridgeClient, fake: FakeFL) -> None:
    fake.reload_script()  # FL restart / "Reload script": new script knows nothing about us
    assert wait_until(lambda: client._needs_handshake)  # pyright: ignore[reportPrivateUsage]
    fake.project.hint = ""
    client.call("transport.play")
    assert fake.project.playing
    assert fake.project.hint == "FruityLang connected"  # handshake ran again


def test_heartbeat_marks_link_stale_and_recovers(client: BridgeClient, fake: FakeFL) -> None:
    client.start_heartbeat(interval=0.03)
    try:
        assert wait_until(lambda: client.last_pong is not None)
        fake.freeze()
        assert wait_until(lambda: client.link_state is LinkState.STALE, timeout=2)
        fake.thaw()
        assert wait_until(lambda: client.link_state is LinkState.LINKED, timeout=2)
    finally:
        client.stop_heartbeat()


def test_close_fails_pending_and_goes_down(fake: FakeFL) -> None:
    c = BridgeClient(FakeTransport(fake), timeout=0.5)
    c.connect()
    c.close()
    assert c.link_state is LinkState.DOWN


def test_works_when_fl_has_no_json_module() -> None:
    fake = FakeFL(has_json=False, project=Project(tempo=90))
    c = BridgeClient(FakeTransport(fake), timeout=0.5)
    try:
        c.connect()
        assert c.get_state()["tempo"] == 90
        c.call("ui.set_hint", {"text": 'quote " and ünïcode ✓'})
        assert fake.project.hint == 'quote " and ünïcode ✓'
    finally:
        c.close()
        fake.stop()


def test_garbage_frames_are_survivable(client: BridgeClient, fake: FakeFL) -> None:
    fake.receive(bytes([0xF0, 0x7D, 0x46, 0x4C, 1, 1, 0, 5, 3, 1, 0xF7]))  # bad chunk header
    client._on_frame(bytes([0xF0, 0x7D, 0x46, 0x4C, 1, 2, 0, 5, 0, 1, 0x7F, 0xF7]))  # pyright: ignore[reportPrivateUsage]
    client._on_frame(bytes([0xF0, 0x01, 0xF7]))  # pyright: ignore[reportPrivateUsage]
    client.call("transport.play")
    assert fake.project.playing


def test_routing_loop_cannot_storm() -> None:
    """FL's output fed back into its input (seen in FL 21.2) must not make the script
    answer its own pong forever. That froze FL in real testing."""
    import time

    from fruitylang.bridge.fakefl import wait_until

    fl = FakeFL(loopback=True)
    c = BridgeClient(FakeTransport(fl), timeout=0.5)
    c.connect()
    try:
        for _ in range(3):
            c.ping()
        c.call("transport.play")
        settled = len(fl.sent)
        time.sleep(0.3)
        assert len(fl.sent) - settled < 10  # no storm, only a few state pushes
        assert wait_until(
            lambda: fl.project.hint.startswith("FruityLang: FL sends to its own input")
        )
    finally:
        c.close()
        fl.stop()
