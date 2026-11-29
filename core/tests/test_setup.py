from __future__ import annotations

from pathlib import Path

import pytest

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.fl_files import DEVICE_SCRIPT, WIRE_MODULE, hardware_dir
from fruitylang.setup import install
from fruitylang.setup.doctor import CheckStatus, run_checks


@pytest.fixture
def fl_user(tmp_path: Path) -> Path:
    d = tmp_path / "Image-Line" / "FL Studio"
    (d / "Settings" / "Hardware").mkdir(parents=True)
    return d


def test_find_fl_user_dir(fl_user: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert install.find_fl_user_dir(fl_user) == fl_user
    assert install.find_fl_user_dir(tmp_path) is None
    monkeypatch.setenv(install.ENV_FL_DIR, str(fl_user))
    assert install.candidate_fl_dirs() == [fl_user]
    assert install.find_fl_user_dir() == fl_user


def test_install_then_update_with_backup(fl_user: Path, tmp_path: Path) -> None:
    backups = tmp_path / "backups"
    first = install.install(fl_user, backup_root=backups)
    assert [r.action for r in first] == ["installed", "installed"]
    target = install.hardware_target(fl_user)
    assert (target / DEVICE_SCRIPT).read_bytes() == (hardware_dir() / DEVICE_SCRIPT).read_bytes()
    assert set(install.installed_state(fl_user).values()) == {install.FileState.CURRENT}

    again = install.install(fl_user, backup_root=backups)
    assert [r.action for r in again] == ["unchanged", "unchanged"]

    (target / WIRE_MODULE).write_text("# user edited this\n")
    assert install.installed_state(fl_user)[WIRE_MODULE] is install.FileState.OUTDATED
    third = install.install(fl_user, backup_root=backups)
    updated = next(r for r in third if r.name == WIRE_MODULE)
    assert updated.action == "updated" and updated.backup is not None
    assert updated.backup.read_text() == "# user edited this\n"


def _fake_client() -> BridgeClient:
    return BridgeClient(FakeTransport(FakeFL()), timeout=0.5)


def test_doctor_fake_mode_is_healthy() -> None:
    checks = run_checks(make_client=_fake_client, fake=True)
    by_id = {c.id: c for c in checks}
    assert by_id["handshake"].status is CheckStatus.OK
    assert by_id["latency"].status is CheckStatus.OK
    assert "API 33" in by_id["caps"].detail
    assert all(c.status is not CheckStatus.FAIL for c in checks)


class _NoPortsRtmidi:
    __version__ = "fake"

    class Port:
        def get_ports(self) -> list[str]:
            return ["Microsoft GS Wavetable Synth 0"]

        def delete(self) -> None:
            pass

    def MidiIn(self) -> Port:
        return self.Port()

    def MidiOut(self) -> Port:
        return self.Port()


def test_doctor_without_ports_or_install(fl_user: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "win32")
    checks = run_checks(make_client=_fake_client, fl_dir=fl_user, rtmidi=_NoPortsRtmidi())
    by_id = {c.id: c for c in checks}
    assert by_id["rtmidi"].status is CheckStatus.OK
    assert by_id["ports"].status is CheckStatus.FAIL
    assert "loopMIDI" in (by_id["ports"].fix or "")
    assert by_id["script"].status is CheckStatus.FAIL
    assert by_id["script"].fix == "Run `fruity setup`."
    assert by_id["handshake"].status is CheckStatus.SKIP


def test_doctor_reports_timeout_with_midi_settings_fix(fl_user: Path) -> None:
    class Portorts(_NoPortsRtmidi):
        class Port(_NoPortsRtmidi.Port):
            def get_ports(self) -> list[str]:
                return ["FruityLang Out 1", "FruityLang In 2"]

    def frozen_client() -> BridgeClient:
        fl = FakeFL()
        fl.freeze()
        return BridgeClient(FakeTransport(fl), timeout=0.05)

    install.install(fl_user, backup_root=fl_user / "bk")
    checks = run_checks(make_client=frozen_client, fl_dir=fl_user, rtmidi=Portorts())
    by_id = {c.id: c for c in checks}
    assert by_id["script"].status is CheckStatus.OK
    assert by_id["handshake"].status is CheckStatus.FAIL
    assert "MIDI Settings" in (by_id["handshake"].fix or "")


def test_doctor_flags_old_script(fl_user: Path) -> None:
    def old_script_client() -> BridgeClient:
        fl = FakeFL()
        fl.start()
        fl.script.SCRIPT_VERSION = "0.0.9"
        return BridgeClient(FakeTransport(fl), timeout=0.5)

    checks = run_checks(make_client=old_script_client, fake=True)
    version = next(c for c in checks if c.id == "version")
    assert version.status is CheckStatus.WARN
