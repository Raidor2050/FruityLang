"""The engine once froze for good: a MIDI port closed while FL was talking (found 2026-12-20)."""

# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownLambdaType=false, reportPrivateUsage=false

from __future__ import annotations

import ctypes
import ctypes.wintypes
import socket
import sys
import threading
import time
from typing import Any

import pytest

from fruitylang.cli import remote
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.studio import keepalive


@pytest.mark.skipif(sys.platform != "win32", reason="WinMM is part of Windows")
def test_messages_split_over_buffers_come_out_whole() -> None:
    from fruitylang.bridge import winmm as mm

    got: list[bytes] = []
    port: Any = mm.MidiIn()
    port.ignore_types(sysex=False)
    port.set_callback(lambda e, _d: got.append(e[0]))
    heads: dict[int, Any] = {}
    keep: list[Any] = []
    user, me = mm._user, mm._kernel.GetCurrentThreadId()
    msg = ctypes.wintypes.MSG()
    user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

    def arrives(raw: bytes, kind: int = mm.MM_MIM_LONGDATA) -> None:
        data = ctypes.create_string_buffer(raw, len(raw) or 1)
        head = mm._Header(data=ctypes.addressof(data), size=len(raw), used=len(raw))
        keep.extend((data, head))
        heads[ctypes.addressof(head)] = head
        user.PostThreadMessageW(me, kind, 0, ctypes.addressof(head))

    arrives(b"\xf0one\xf7")
    arrives(b"\xf0tw")
    arrives(b"o\xf7")
    arrives(b"")  # a buffer handed back empty
    arrives(b"\xf0lost")  # never ends
    arrives(b"\xf0three\xf7")
    arrives(b"\xf0bad", mm.MM_MIM_LONGERROR)
    arrives(b"rest\xf7")
    user.PostThreadMessageW(me, mm.MM_MIM_DATA, 0, 0x643C90)
    user.PostThreadMessageW(me, mm.MM_MIM_DATA, 0, 0xF8)  # a clock tick: ignored
    user.PostThreadMessageW(me, mm.QUIT, 0, 0)
    port._pump(None, msg, heads)
    assert got == [b"\xf0one\xf7", b"\xf0two\xf7", b"\xf0three\xf7", b"\x90\x3c\x64"]


@pytest.mark.skipif(sys.platform != "win32", reason="WinMM is part of Windows")
def test_a_port_that_is_not_there_is_an_error_not_a_wait() -> None:
    from fruitylang.bridge import winmm as mm

    port, started = mm.MidiIn(), time.monotonic()
    with pytest.raises(mm.MidiError):
        port.open_port(999)
    port.close_port()
    with pytest.raises(mm.MidiError):
        mm.MidiOut().open_port(999)
    assert time.monotonic() - started < 2


class Mute:
    """A server that takes calls and never says a word, as the frozen engine did."""

    def __init__(self) -> None:
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.held: list[socket.socket] = []
        threading.Thread(target=self._run, daemon=True).start()
        self.card = {"port": self.sock.getsockname()[1], "token": "t", "pid": 0, "started": 1.0}

    def _run(self) -> None:
        while True:
            try:
                self.held.append(self.sock.accept()[0])
            except OSError:
                return

    def close(self) -> None:
        self.sock.close()
        for s in self.held:
            s.close()


def test_closing_saves_the_edit_of_the_last_moment(monkeypatch: pytest.MonkeyPatch) -> None:
    put: list[Any] = []
    monkeypatch.setattr(remote, "read_card", lambda fake: {"port": 1, "token": "t"})
    monkeypatch.setattr(remote, "put", lambda card, path, body: put.append((path, body)))
    page = ["", None, '["b/7", {"name": "Late"}]']
    for said in page:
        keepalive.KeepAlive(lambda: "", print, lambda js, said=said: said).last_word()
    assert put == [("/api/v1/studio?base=b/7", b'{"name": "Late"}')]


def test_the_window_starts_another_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    mute, cards, ended, shown, put = Mute(), list[Any](), list[Any](), list[str](), list[Any]()
    cards.append(mute.card)
    monkeypatch.setattr(keepalive, "WAIT", 0.05)
    monkeypatch.setattr(remote, "read_card", lambda fake: cards[-1])

    def end(card: dict[str, Any]) -> bool:
        ended.append(card)
        mute.close()
        return True

    monkeypatch.setattr(remote, "end_stuck", end)
    monkeypatch.setattr(remote, "put", lambda card, path, body: put.append((path, body)))

    def url() -> str:
        cards.append({**mute.card, "started": 2.0})
        return "http://new"

    k = keepalive.KeepAlive(url, shown.append, lambda js: '["b7", {"name": "Half done"}]')
    k.card = mute.card
    for _ in range(keepalive.MISSES - 1):
        k.look()
    assert not ended  # slow is not stuck
    k.look()
    assert ended == [mute.card] and shown == ["http://new"]
    said = ("/api/v1/studio?base=", b'{"name": "Half done"}')
    assert put == [said]  # what the page still had goes to the new one
    cards.append(None)  # asked to stop: leave it
    for _ in range(9):
        k.look()
    assert k.revived == 1


def test_pulse(engine: Engine) -> None:
    from fastapi.testclient import TestClient

    assert TestClient(create_app(engine, "t")).get("/pulse").json() == {"ok": True}
    mute = Mute()
    assert remote.pulse(mute.card, 0.1) == "stuck"
    mute.close()
    assert remote.pulse(mute.card, 0.1) in ("gone", "stuck")


def test_only_our_own_kind_of_program_is_ended() -> None:
    if sys.platform != "win32":
        pytest.skip("Windows only")
    import os

    assert not remote.end_stuck({"pid": os.getpid(), "python": "C:/x/SomethingElse.exe"})
    assert not remote.end_stuck({"pid": 4, "python": sys.executable})
    assert not remote.end_stuck({})


def test_an_updated_program_is_still_recognised() -> None:
    assert remote.same_program("FruityLang.old.exe", "FruityLang.exe")
    assert remote.same_program("python.exe", "python.exe")
    assert not remote.same_program("", "FruityLang.exe")
    assert not remote.same_program("FL64.exe", "FruityLang.exe")
    assert not remote.same_program("FL64.exe", "")


# ── which file FL has open ────────────────────────────────────────────────


@pytest.fixture
def linked(tmp_path: Any, monkeypatch: pytest.MonkeyPatch, engine: Engine) -> Any:
    """A song written to "Night 1.flp" and then "Night 2.flp", which FL has open."""
    from fruitylang.flp import build as B
    from fruitylang.studio import edits, files, genres, model

    for where in ("service", "files", "mirror"):
        monkeypatch.setattr(
            f"fruitylang.studio.{where}.fruity_home", lambda: tmp_path, raising=False
        )
    studio = engine.studio
    song = edits.apply(model.Project(), genres.compose("house", seed=3))
    base = files.blank()
    data = B.build(files.to_song(song, base, 124.0, None), base, files.blank())
    folder = tmp_path / "Projects" / "Night"
    folder.mkdir(parents=True)
    paths = [folder / "Night 1.flp", folder / "Night 2.flp"]
    for p in paths:
        p.write_bytes(data)
        song = song.model_copy(update={"linked": str(p)})
        studio.mirror.wrote(song, p, data)
        studio.adopt(song)
    return studio, paths


def test_an_edit_from_before_the_new_file_keeps_the_new_file(linked: Any) -> None:
    studio, (one, two) = linked
    page = studio.get()
    page["linked"], page["lanes"][0]["name"] = str(one), "Mine"  # it hasn't heard of file 2 yet
    studio.put(page)
    assert studio.project.linked == str(two) and studio.project.lanes[0].name == "Mine"
    page["linked"] = ""  # undone to before FL ever had it
    studio.put(page)
    assert studio.project.linked == str(two)
    from fruitylang.studio import model

    studio.put(model.Project(name="Another").model_dump())
    assert not studio.project.linked  # a different song has no file yet


def test_when_fl_saves_the_other_file_we_follow(
    linked: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    studio, (one, two) = linked
    data = two.read_bytes()
    stale = studio.project.model_copy(update={"linked": str(one)})  # out of step, as 0.9.0 could be
    studio.mirror.wrote(stale, one, data)
    studio.adopt(stale)
    monkeypatch.setattr(studio.files, "info", lambda: {"title": stale.name, "changed": 1})
    monkeypatch.setattr("fruitylang.studio.files.time.sleep", lambda s: None)
    monkeypatch.setattr(
        studio.engine, "raw", lambda op, args: os.utime(two, ns=(1, time.time_ns() + 10**9))
    )
    assert studio.files.save_in_fl(one)
    assert studio.project.linked == str(two) and studio.mirror.path() == two
    assert studio.mirror.take() == []  # nothing was changed in FL, and nothing is made up
    assert studio.mirror._last(two) is not None


def test_a_newer_file_of_the_song_is_the_one_fl_has(linked: Any) -> None:
    import os

    studio, (_, two) = linked
    assert studio.files.newest(two) == two and studio.project.linked == str(two)
    three = two.with_name("Night 3.flp")  # "Save new version" in FL
    three.write_bytes(two.read_bytes())
    os.utime(three, ns=(1, time.time_ns() + 10**9))
    assert studio.files.newest(two) == three and studio.project.linked == str(three)
    assert studio.mirror.take() == []
    assert studio.files.newest(three) == three


def _without_automation(studio: Any) -> bytes:
    from fruitylang.flp import build as B
    from fruitylang.studio import files

    less = studio.project.model_copy(deep=True)
    less.automation = []
    base = files.blank()
    return B.build(files.to_song(less, base, 124.0, None), base, files.blank())


@pytest.mark.parametrize("watching", [False, True])
def test_the_repair_deletes_nothing_it_is_not_sure_of(linked: Any, watching: bool) -> None:
    """0.9.0 could leave FL with a file from a moment when something was gone here."""
    import os

    studio, (_, two) = linked
    assert studio.project.automation
    had = [a.name for a in studio.project.automation]
    three = two.with_name("Night 3.flp")
    three.write_bytes(_without_automation(studio))
    os.utime(three, ns=(1, time.time_ns() + 10**9))
    studio.mirror._mtime = two.stat().st_mtime_ns if watching else 0
    studio.files.newest(two)
    studio.mirror.take()
    # deleted in FL while we were watching: gone. Found like that at the start: kept.
    assert [a.name for a in studio.project.automation] == ([] if watching else had)
    assert studio.files.stale()  # so that FL gets it back, or the fixture never matched


def test_a_song_from_before_the_update_is_not_seen_as_changed() -> None:
    from fruitylang.studio import files, model

    song = model.Project(mixer={"1": model.Strip(volume=0.5)})
    was = files.fingerprint(song)
    assert files.fingerprint(model.Project.model_validate(song.model_dump())) == was
    song.mixer["1"].solo = True
    assert files.fingerprint(song) != was


def test_a_daemon_that_wont_stop_is_ended(monkeypatch: pytest.MonkeyPatch) -> None:
    """After an update the old engine must not stay behind and answer for the new one."""
    card = {"port": 1, "token": "t", "pid": 5, "python": "FruityLang.exe"}
    ended: list[Any] = []
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr(remote, "read_card", lambda _fake: card)  # pyright: ignore
    monkeypatch.setattr(remote, "_alive", lambda *_a: False)  # pyright: ignore
    monkeypatch.setattr(remote, "pulse", lambda *_a: "stuck")  # pyright: ignore
    monkeypatch.setattr(remote, "_post", lambda *_a: {})  # pyright: ignore
    monkeypatch.setattr(remote, "_listening", lambda _p: True)  # pyright: ignore
    monkeypatch.setattr(remote.time, "monotonic", lambda: float(next(clock)))
    monkeypatch.setattr(remote.time, "sleep", lambda _s: None)  # pyright: ignore
    monkeypatch.setattr(remote, "end_stuck", lambda c: ended.append(c) or True)  # pyright: ignore
    assert remote.stop_daemon(fake=False) and ended == [card]
