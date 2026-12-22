"""Requests through shared memory, with one short MIDI message each (see wire.Box)."""

from __future__ import annotations

import sys
import uuid
from collections.abc import Iterator
from typing import Any

import pytest

from fruitylang.bridge import wire
from fruitylang.bridge.client import BridgeClient, BridgeTimeout, FakeTransport
from fruitylang.bridge.fakefl import FakeFL

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="named shared memory")


@pytest.fixture
def both() -> Iterator[tuple[FakeFL, BridgeClient]]:
    name = f"Local\\fruity-test-{uuid.uuid4().hex}"
    fl = FakeFL()
    client = BridgeClient(FakeTransport(fl, wire.Box(name)), timeout=1.0)
    fl.start()
    fl.script.wire.BOX_NAME = name
    yield fl, client
    client.close()
    fl.stop()


def test_fl_never_gets_a_sysex(both: tuple[FakeFL, BridgeClient]) -> None:
    fl, client = both
    seen: list[bytes] = []
    receive = fl.receive
    fl.receive = lambda sysex: (seen.append(sysex), receive(sysex))[1]  # type: ignore[method-assign]
    client.connect()
    client.ping()
    assert client.call("channels.list")
    client.call("project.snapshot", {"mixer": 16, "playlist": 20})
    assert seen and all(len(m) == 3 and m[0] == wire.TO_FL for m in seen)


def test_a_withdrawn_request_is_not_run_later(both: tuple[FakeFL, BridgeClient]) -> None:
    fl, client = both
    client.connect()
    box = client.transport.box
    assert box is not None
    box.put(wire.TO_FL, 3, wire.T_REQUEST, 500, {"op": "hello", "args": {}})
    box.withdraw(3, 500)
    assert box.take(wire.TO_FL, 3, 500 & 127) is None
    fl.freeze()
    with pytest.raises(BridgeTimeout):
        client.call("channels.list")
    fl.thaw()
    assert client.call("channels.list")  # and it links again by itself, still without SysEx


def test_an_old_script_is_spoken_to_by_sysex(both: tuple[FakeFL, BridgeClient]) -> None:
    fl, client = both

    def deaf(_event: Any) -> None: ...

    fl.script.OnMidiIn = deaf  # it doesn't know short messages
    run: Any = fl.script._HANDLERS["hello"]

    def old(args: Any) -> Any:
        return {k: v for k, v in run(args).items() if k != "box"}

    fl.script._HANDLERS["hello"] = old
    client.connect()
    assert client.call("channels.list")


def test_too_much_for_the_box() -> None:
    box = wire.Box(f"Local\\fruity-test-{uuid.uuid4().hex}")
    assert not box.put(wire.TO_FL, 0, 1, 1, {"x": "y" * wire.ROOM})
    assert box.put(wire.TO_FL, 0, 1, 1, {"x": "é" * 1000})
    assert box.take(wire.TO_FL, 0, 1) == (1, 1, {"x": "é" * 1000})
    assert box.take(wire.TO_FL, 0, 1) is None  # once


def test_the_c_json_of_fls_python() -> None:
    codec: Any = wire._c_codec()  # pyright: ignore[reportPrivateUsage]
    assert codec is not None
    text = '{"a":[1,-2.5,1e300,"\u00e9\\n\\"",null,true,{}],"b":{"c":[]}}'
    value = wire.loads(text)
    text = "".join(codec[0](value, 0))
    assert wire.loads(text) == value and codec[1](text, 0)[0] == value


def test_several_new_sounds_open_the_song_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    from types import SimpleNamespace

    from fruitylang.studio import files

    monkeypatch.setattr(files, "SYNC_AFTER", 0.15)
    learner = SimpleNamespace(state={"running": True})  # FL is busy with the plugins' faces
    f = files.Files(SimpleNamespace(skins=learner))  # type: ignore[arg-type]
    opened: list[float] = []

    def opening(path: Any = None) -> dict[str, Any]:
        opened.append(time.monotonic())
        if len(opened) == 1:
            f.sync()  # changed while FL is opening it
        return {}

    monkeypatch.setattr(f, "open", opening)
    for _ in range(5):
        f.sync()
        time.sleep(0.02)
    assert not opened  # still being changed
    time.sleep(0.4)
    assert not opened  # it waits for them
    learner.state["running"] = False
    end = time.monotonic() + 3
    while f._syncing and time.monotonic() < end:  # pyright: ignore[reportPrivateUsage]
        time.sleep(0.02)
    assert len(opened) == 2


def test_a_port_fl_holds_is_not_a_dead_one(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from fruitylang.bridge import rtmidi_transport as rt

    class Port:
        def get_ports(self) -> list[str]:
            return [rt.OUT_PORT, rt.IN_PORT]

        def open_port(self, index: int) -> None:
            raise OSError("in use")

        def ignore_types(self, *_: bool) -> None: ...
        def set_callback(self, *_: Any) -> None: ...
        def close_port(self) -> None: ...
        def delete(self) -> None: ...

    monkeypatch.setattr(rt, "load_rtmidi", lambda: SimpleNamespace(MidiIn=Port, MidiOut=Port))
    assert rt.dead_ports(wait=0.01) == []
