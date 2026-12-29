"""The program as a folder: its parts, the carrier that brings them, updates between the two."""

from __future__ import annotations

import io
import os
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest

from fruitylang import carrier, folder, update


def _payload(at: Path, exe: bytes = b"real", part: bytes = b"part") -> Path:
    with tarfile.open(at, "w:xz") as tar:
        for name, body in (("FruityLang.exe", exe), ("base/a.dll", part)):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return at


def test_parts_come_whole_beside_the_program(tmp_path: Path) -> None:
    app = tmp_path / "app"
    real = folder.unpack(_payload(tmp_path / "p.tar.xz"), app, "9.1.0")
    assert real.read_bytes() == b"real" and real.parent == app
    assert (app / "FruityLang-9.1.0" / "base" / "a.dll").read_bytes() == b"part"
    assert not (app / "FruityLang-9.1.0" / "FruityLang.exe").exists()
    assert folder.parts_of(app / "FruityLang.exe", "9.1.0") == app / "FruityLang-9.1.0"
    assert sorted(p.name for p in app.iterdir()) == ["FruityLang-9.1.0", real.name]


def test_a_carrier_that_broke_leaves_nothing(tmp_path: Path) -> None:
    app = tmp_path / "app"

    def fill(to: Path) -> None:
        to.mkdir()
        (to / "half").write_bytes(b"x")
        raise OSError(28, "No space left on device")

    with pytest.raises(folder.UpdateError, match="room"):
        folder.put_parts(app, "9.1.0", fill)
    assert list(app.iterdir()) == []


def test_tidy_takes_older_parts_only(tmp_path: Path) -> None:
    for name in ("FruityLang-0.41.0", "FruityLang-0.42.0", "FruityLang-0.43.0", "FruityLang-mine"):
        (tmp_path / name).mkdir()
    assert folder.tidy(tmp_path / "FruityLang.exe", "0.42.0")
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "FruityLang-0.42.0", "FruityLang-0.43.0", "FruityLang-mine",
    ]  # fmt: skip


def test_an_older_copy_gets_the_real_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0.40 puts the carrier where FruityLang.exe was, and starts it with --after-update."""
    me = tmp_path / "FruityLang.exe"
    me.write_bytes(b"carrier")
    _payload(tmp_path / carrier.PAYLOAD)
    started: list[Any] = []

    class Child:
        def poll(self) -> int:
            return 0

    def start(exe: Path, args: list[str]) -> Child:
        started.append((exe.read_bytes(), args))
        return Child()

    monkeypatch.setattr(carrier.sys, "executable", str(me))
    monkeypatch.setattr(carrier, "__file__", str(tmp_path / "carrier.py"))
    monkeypatch.setattr(carrier, "_start", start)
    monkeypatch.setattr(folder, "hide_own_console", lambda: None)
    assert carrier.main(["--after-update"]) == 0
    assert started == [(b"real", ["--after-update"])]
    assert (tmp_path / f"FruityLang-{carrier.__version__}" / "base" / "a.dll").is_file()


def test_a_newer_copy_asks_the_carrier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said, code = "", 0

    def run(cmd: list[str], **_: Any) -> Any:
        assert cmd[1:] == ["--unfold", str(tmp_path)]
        return subprocess.CompletedProcess(cmd, code, said, "")

    monkeypatch.setattr(update.subprocess, "run", run)
    c, real = tmp_path / "c.exe", tmp_path / "real.exe"
    real.write_bytes(b"1")
    assert update.unfold(c, tmp_path, "0.40.0") == c  # one of the older kind is the program itself
    said = f"{real}\n"
    assert update.unfold(c, tmp_path, "0.42.0") == real
    said, code = "There isn't enough room on this drive for FruityLang\n", 3
    with pytest.raises(update.UpdateError, match=r"enough room.*nothing was changed"):
        update.unfold(c, tmp_path, "0.42.0")


@pytest.mark.skipif(os.name != "nt", reason="Windows holds files that are open")
def test_parts_in_use_stay(tmp_path: Path) -> None:
    d = tmp_path / "FruityLang-0.1.0"
    d.mkdir()
    f = d / "a.dll"
    f.write_bytes(b"x")
    with f.open("rb"):
        assert not folder.tidy(tmp_path / "FruityLang.exe", "0.42.0")
        assert f.is_file()
    assert folder.tidy(tmp_path / "FruityLang.exe", "0.42.0") and not d.exists()
