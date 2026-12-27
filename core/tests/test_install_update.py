"""Finding programs on any PC, installing FruityLang, and updating it from GitHub releases."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

from fruitylang import update
from fruitylang.setup import installer, locate

# ── finding ────────────────────────────────────────────────────────────────

pytestmark = pytest.mark.skipif(
    sys.platform == "darwin", reason="a Mac swaps an .app: tools/mac_check.py tries that"
)


@pytest.fixture
def bare(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A PC where the registry knows nothing about FL."""
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(locate, "_registry", lambda: iter(()))
    monkeypatch.setattr(locate, "_seen", None)
    return tmp_path


def fl(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "FL64.exe").write_bytes(b"")
    return folder / "FL64.exe"


def test_fl_is_found_on_any_drive_and_21_comes_first(bare: Path) -> None:
    old = fl(bare / "C" / "Program Files" / "Image-Line" / "FL Studio 20")
    new = fl(bare / "D" / "Program Files" / "Image-Line" / "FL Studio 21")
    loose = fl(bare / "G" / "FL Studio 21 custom")
    found = locate.fl_candidates([bare / "C", bare / "D", bare / "G"])
    assert found == [new, loose, old]


def test_pointing_at_fl_is_remembered(bare: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    no_drives: list[Path] = []
    monkeypatch.setattr(locate, "drives", lambda: no_drives)
    assert locate.fl_exe() is None
    exe = fl(bare / "odd place")
    assert locate.choose_fl(exe.parent) == exe and locate.fl_exe() == exe
    with pytest.raises(ValueError, match=r"FL64\.exe"):
        locate.choose_fl(bare)
    assert locate.fl_exe() == exe


# ── installing ─────────────────────────────────────────────────────────────


def test_path_keeps_everything_else() -> None:
    old = r"C:\One;%USERPROFILE%\x;;C:\Two"
    added = installer.edit_path(old, r"C:\F\bin", add=True)
    assert added == old + r";C:\F\bin"
    assert installer.edit_path(added, r"c:\f\BIN", add=True) == added
    assert installer.edit_path(added, r"C:\F\bin", add=False) == old
    assert installer.edit_path("", r"C:\F\bin", add=True) == r"C:\F\bin"
    assert installer.edit_path(old, r"C:\F\bin", add=False) == old


def test_installing_over_an_old_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def leave(_folder: Path) -> None:
        pass

    monkeypatch.setattr(installer, "stop_running", leave)
    source = tmp_path / "Install FruityLang.exe"
    source.write_bytes(b"new")
    folder = tmp_path / "Programs" / "FruityLang"
    folder.mkdir(parents=True)
    (folder / "FruityLang.exe").write_bytes(b"old")
    exe = installer.copy_program(source, folder)
    assert exe.read_bytes() == b"new"
    assert sorted(p.name for p in folder.iterdir()) == ["FruityLang.exe", "bin"]
    assert "FruityLang.exe" in (folder / "bin" / "fruity.cmd").read_text()


# ── updating ───────────────────────────────────────────────────────────────


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """A stand-in for GitHub. Call it to publish."""
    site = tmp_path / "site"
    site.mkdir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv(update.ENV_URL, f"{base}/latest.json")

    def publish(version: str, body: bytes = b"exe", digest: str | None = "") -> None:
        (site / "FruityLang.exe").write_bytes(body)
        sha = "sha256:" + hashlib.sha256(body).hexdigest() if digest == "" else digest
        asset = {
            "name": "FruityLang.exe",
            "size": len(body),
            "digest": sha,
            "browser_download_url": f"{base}/FruityLang.exe",
        }
        doc = {"tag_name": f"v{version}", "body": "- Better", "assets": [asset]}
        (site / "latest.json").write_text(json.dumps(doc))

    yield publish
    server.shutdown()


def test_a_newer_release_is_offered(hub: Any) -> None:
    told: list[dict[str, Any]] = []
    u = update.Updater(lambda _t, e: told.append(e))
    state = u.check()
    assert state["error"] is None and state["latest"] is None and state["checked"]
    hub("0.0.1")
    assert not u.check()["newer"]
    hub("99.1.0")
    state = u.check()
    assert state["newer"] and state["ready"] and state["notes"] == "- Better"
    assert told[-1]["event"] == "update" and not u.due()


def test_only_a_verified_download_is_used(hub: Any, tmp_path: Path) -> None:
    dest = tmp_path / "new.exe"
    hub("9.0.0", b"good")
    seen: list[float] = []
    assert update.download(update.fetch_latest(), dest, seen.append).read_bytes() == b"good"
    assert seen[-1] == 1.0
    hub("9.0.0", b"tampered", "sha256:" + "0" * 64)
    with pytest.raises(update.UpdateError, match="fingerprint"):
        update.download(update.fetch_latest(), dest, seen.append)
    assert not dest.exists()
    hub("9.0.0", b"good", None)
    with pytest.raises(update.UpdateError, match="verified"):
        update.download(update.fetch_latest(), dest, seen.append)


def test_plain_http_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(update.ENV_URL, raising=False)
    with pytest.raises(update.UpdateError, match="unsafe"):
        update._open("http://example.com/x")  # pyright: ignore[reportPrivateUsage]


def test_a_broken_build_changes_nothing(tmp_path: Path) -> None:
    target, bad = tmp_path / "FruityLang.exe", tmp_path / "bad.exe"
    target.write_bytes(b"working")
    bad.write_bytes(b"not a program")
    with pytest.raises(update.UpdateError, match="nothing was changed"):
        update.apply_file(bad, target)
    assert target.read_bytes() == b"working"
    assert sorted(p.name for p in tmp_path.glob("*.exe")) == ["FruityLang.exe", "bad.exe"]


def test_swap_and_tidy(tmp_path: Path) -> None:
    target, new = tmp_path / "FruityLang.exe", tmp_path / "FruityLang.new.exe"
    target.write_bytes(b"1")
    with pytest.raises(update.UpdateError):
        update.swap(target, new)  # nothing to put in place: the old one comes back
    assert target.read_bytes() == b"1"
    new.write_bytes(b"2")
    assert update.swap(target, new).read_bytes() == b"1" and target.read_bytes() == b"2"
    update.tidy(target)
    assert [p.name for p in tmp_path.glob("*.exe")] == ["FruityLang.exe"]


def test_a_download_that_breaks_goes_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A laptop's Wi-Fi drops now and then: nothing starts over, and nothing is lost."""
    import io

    body = bytes(range(256)) * 40
    asked: list[int] = []

    class Part(io.BytesIO):
        status = 206

    def shaky(url: str, timeout: float = 20.0, start: int = 0) -> Part:
        asked.append(start)
        if len(asked) == 2:
            raise ConnectionResetError
        return Part(body[start : start + 3000])

    monkeypatch.setattr(update, "_open", shaky)
    monkeypatch.setattr(update.time, "sleep", mock.Mock())
    release = {"url": "x", "sha256": hashlib.sha256(body).hexdigest(), "size": len(body)}
    dest = tmp_path / "new.exe"
    assert update.download(release, dest, lambda _p: None).read_bytes() == body
    assert asked == [0, 3000, 3000, 6000, 9000]
    monkeypatch.setattr(update, "_open", mock.Mock(side_effect=ConnectionResetError))
    with pytest.raises(update.UpdateError, match="stopped early"):
        update.download(release, dest, lambda _p: None)
    assert not dest.exists()


def test_a_file_an_antivirus_holds_is_waited_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, new = tmp_path / "FruityLang.exe", tmp_path / "FruityLang.new.exe"
    target.write_bytes(b"1")
    new.write_bytes(b"2")
    real, tries = update.os.replace, 0

    def held(a: Path, b: Path) -> None:
        nonlocal tries
        tries += 1
        if tries < 4:
            raise PermissionError(13, "in use")
        real(a, b)

    monkeypatch.setattr(update.os, "replace", held)
    monkeypatch.setattr(update.time, "sleep", mock.Mock())
    update.swap(target, new)
    assert target.read_bytes() == b"2" and tries == 5


def test_what_the_new_program_says_decides(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[Any] = []

    def start(*_a: Any, **_k: Any) -> Any:
        if isinstance(said[0], OSError):
            raise said[0]
        text, code = said[0]
        p = mock.Mock(returncode=code)
        p.communicate.return_value = (text, None)
        return p

    monkeypatch.setattr(update.subprocess, "Popen", start)
    said[:] = [("9.9.9\n", 0)]
    assert update.probe(Path("x.exe")) == "9.9.9"
    blocked = OSError("no")
    blocked.winerror = 4551
    for answer, why in ((("9.9.9", 1), "start here"), (("", 0), "start here"), (blocked, "Smart")):
        said[:] = [answer]
        with pytest.raises(update.UpdateError, match=why):
            update.probe(Path("x.exe"))


def test_why_an_update_failed_stays_readable(hub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    hub("99.0.0", b"good", "sha256:" + "0" * 64)
    monkeypatch.setattr(update, "frozen", lambda: True)
    u = update.Updater(lambda _t, _e: None)
    u.check()
    u._lock.acquire()  # pyright: ignore[reportPrivateUsage]
    u._install()  # pyright: ignore[reportPrivateUsage]
    state = u.check()  # looking again doesn't wipe it
    assert state["failed"] and "fingerprint" in state["error"] and state["ready"]
    assert state["installer"].endswith("/Install.FruityLang.exe")
    assert "fingerprint" in (Path(update.home_dir()) / "run" / "update.log").read_text("utf-8")


def test_a_new_program_answers_before_anything_else(capsys: pytest.CaptureFixture[str]) -> None:
    from fruitylang import __version__, launcher

    with mock.patch.object(launcher, "frozen", side_effect=AssertionError):
        launcher.main(["version"])
    assert capsys.readouterr().out.strip() == __version__


def test_versions() -> None:
    assert update.parse("v1.10.0") > update.parse("1.9.9") and update.parse("0.7.0+dev") == (
        0,
        7,
        0,
    )


def test_vsts_are_told_apart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.studio import catalog

    def user_dir(_override: str | None = None) -> Path:
        return tmp_path

    db = tmp_path / "Presets" / "Plugin database"
    for rel in (
        "Installed/Generators/Fruity/3x Osc.fst",
        "Installed/Generators/VST3/Serum.fst",
        "Installed/Effects/Fruity/Fruity Reeverb 2.fst",
        "Generators/Synth/3x Osc.fst",
    ):
        (db / rel).parent.mkdir(parents=True, exist_ok=True)
        (db / rel).write_bytes(b"")
    monkeypatch.setattr("fruitylang.setup.install.find_fl_user_dir", user_dir)
    monkeypatch.setattr("fruitylang.studio.assets.fl_install_dir", lambda: None)
    monkeypatch.setattr(catalog, "_items", None)
    monkeypatch.setattr(catalog, "_vst_files", lambda: {"Serum", "Vital"})
    got = catalog.overview(refresh=True)
    monkeypatch.setattr(catalog, "_items", None)
    others = [p for p in got["plugins"] if not p["ours"]]
    assert [(p["name"], p["vst"], p["group"]) for p in others] == [
        ("Serum", True, "VST3"),
        ("3x Osc", False, "Synth"),
        ("Fruity Reeverb 2", False, ""),
    ]
    assert [p["name"] for p in got["unscanned"]] == ["Vital"]


PNG = (
    b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
    + (640).to_bytes(4, "big")
    + (200).to_bytes(4, "big")
    + b"0" * 9
)


def test_plugin_pictures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.studio import art

    monkeypatch.setattr(art, "folder", lambda: tmp_path / "pics")
    fst = tmp_path / "Serum.fst"
    plugin: dict[str, Any] = {"art": [], "name": "Serum", "path": str(fst)}
    art.describe([plugin])
    assert not plugin.get("art")
    fst.with_suffix(".png").write_bytes(PNG)
    art.describe([plugin])
    assert plugin["art"][:2] == [640, 200] and not plugin["mine"]
    art.choose("Serum", PNG.replace((640).to_bytes(4, "big"), (300).to_bytes(4, "big")))
    art.describe([plugin])
    assert plugin["art"][0] == 300 and plugin["mine"]
    art.forget("Serum")
    assert art.picture("Serum", str(fst))[0] == fst.with_suffix(".png")
    with pytest.raises(ValueError, match="picture"):
        art.choose("Serum", b"<svg onload=alert(1)>")
    assert all(u.startswith(art.HOSTS) for u in art.addresses().values())


def test_adding_plugins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import zipfile

    from fruitylang.studio import art

    def zipped(name: str) -> bytes:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr(name, b"MZ")
        return b.getvalue()

    vst, user = tmp_path / "vst", tmp_path / "fl"
    monkeypatch.setattr(art, "plugin_folder", lambda: vst)
    assert art.add("Cool.vst3", b"MZ123", "effect", user)["scan"]
    with pytest.raises(ValueError, match="already"):
        art.add("Cool.vst3", b"MZ456", "effect", user)
    assert (vst / "Cool.vst3").read_bytes() == b"MZ123"
    got = art.add("Big.zip", zipped("Big.vst3/Contents/x86_64-win/Big.vst3"), "effect", user)
    assert got["name"] == "Big" and (vst / "Big" / "Big.vst3" / "Contents").is_dir()
    with pytest.raises(ValueError, match="unsafe"):
        art.add("Evil.zip", zipped("../evil.dll"), "effect", user)
    with pytest.raises(ValueError, match="installer"):
        art.add("Setup.exe", b"MZ", "effect", user)
    art.add("Pad.fst", b"FLhd", "instrument", user)
    added = user / "Presets" / "Plugin database" / "Generators" / "Added"
    assert (added / "Pad.fst").is_file()


def test_the_releases_own_card_is_read_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """GitHub's API answers only 60 times an hour per address; a release's file always does."""
    import io
    import json

    monkeypatch.delenv(update.ENV_URL, raising=False)
    home = f"https://github.com/{update.REPO}/releases"
    good = {
        "version": "9.9.9",
        "notes": "New",
        "url": f"{home}/download/v9.9.9/FruityLang.exe",
        "size": 5,
        "sha256": "AB" * 32,
    }
    asked: list[str] = []
    card: dict[str, object] = dict(good)

    def answer(url: str, timeout: float = 20.0, start: int = 0) -> io.BytesIO:
        asked.append(url)
        if url.startswith("https://api.github.com"):
            return io.BytesIO(json.dumps({"tag_name": "v1.2.3", "assets": []}).encode())
        return io.BytesIO(json.dumps(card).encode())

    monkeypatch.setattr(update, "_open", answer)
    assert update.fetch_latest() == {**good, "sha256": "ab" * 32}
    assert asked == [f"{home}/latest/download/latest.json"]
    for field, bad in (
        ("url", "https://example.com/FruityLang.exe"),
        ("sha256", "nope"),
        ("version", ""),
        ("size", None),
    ):
        card = {**good, field: bad}  # a card that can't be trusted: ask GitHub itself
        assert update.fetch_latest()["version"] == "1.2.3"


def test_an_update_refreshes_an_older_fl_script(tmp_path: Path) -> None:
    from fruitylang.setup import install

    fl = tmp_path / "FL"
    target = install.hardware_target(fl)
    install.install(fl)
    old = target / "device_FruityLang.py"
    old.write_text('SCRIPT_VERSION = "0.8.1"\n', encoding="utf-8")
    with mock.patch.object(install, "find_fl_user_dir", return_value=fl):
        done = install.refresh_quietly()
    assert [d.action for d in done if d.name == old.name] == ["updated"]
    assert set(install.installed_state(fl).values()) == {install.FileState.CURRENT}


def test_no_script_in_fl_is_left_to_the_installer(tmp_path: Path) -> None:
    from fruitylang.setup import install

    with mock.patch.object(install, "find_fl_user_dir", return_value=tmp_path):
        assert install.refresh_quietly() == []
    assert not install.hardware_target(tmp_path).exists()
