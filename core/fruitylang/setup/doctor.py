"""`fruity doctor`: every check between FruityLang and a working FL link.

Each check returns a status plus, on failure, one exact fix. Later checks are
skipped when an earlier one makes them meaningless (no ports means no handshake).
"""

from __future__ import annotations

import statistics
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import ModuleType
from typing import Any

from fruitylang.bridge.client import BridgeClient, BridgeError
from fruitylang.fl_files import script_version
from fruitylang.ops.capabilities import CAPABILITIES, Status
from fruitylang.setup import install

LATENCY_TARGET_MS = 50.0

FL_MIDI_STEPS = (
    "In FL Studio: Options > MIDI Settings, then click 'Refresh device list' (FL only "
    "lists new scripts after a refresh or a restart).",
    "Input: select 'FruityLang Out', enable it, set Controller type to 'FruityLang', "
    "and give it a port number (e.g. 42).",
    "Output: select 'FruityLang In' and set the same port number.",
    "Output: select 'FruityLang Out' and give it its own unused port (e.g. 199); "
    "with no port FL pairs it with the script and loops its replies.",
)


class CheckStatus(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    status: CheckStatus
    detail: str
    fix: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status.value,
            "detail": self.detail,
            "fix": self.fix,
        }


ClientFactory = Callable[[], BridgeClient]


def run_checks(
    *,
    make_client: ClientFactory,
    fake: bool = False,
    fl_dir: Path | None = None,
    rtmidi: Any | None = None,
) -> list[Check]:
    checks: list[Check] = []
    ports_ok = True
    if fake:
        reason = "not needed with --fake"
        checks += [
            Check("rtmidi", "MIDI library", CheckStatus.SKIP, reason),
            Check("ports", "Virtual MIDI ports", CheckStatus.SKIP, reason),
            Check("fl_dir", "FL user data folder", CheckStatus.SKIP, reason),
            Check("script", "Device script installed", CheckStatus.SKIP, reason),
        ]
    else:
        rt_check, rt = _check_rtmidi(rtmidi)
        checks.append(rt_check)
        port_check = _check_ports(rt)
        checks.append(port_check)
        ports_ok = port_check.status in (CheckStatus.OK, CheckStatus.WARN)
        checks += _check_install(fl_dir)
        checks += _check_fl_settings()

    if not ports_ok:
        checks.append(
            Check("handshake", "FL answers", CheckStatus.SKIP, "needs the MIDI ports first")
        )
        return checks
    checks += _check_link(make_client)
    return checks


def _check_rtmidi(rtmidi: Any | None) -> tuple[Check, Any | None]:
    try:
        if rtmidi is None:
            from fruitylang.bridge.rtmidi_transport import load_rtmidi

            rtmidi = load_rtmidi()
    except ImportError as e:
        return Check(
            "rtmidi",
            "MIDI library",
            CheckStatus.FAIL,
            f"python-rtmidi won't import ({e})",
            "Reinstall FruityLang (`uv sync` in core/).",
        ), None
    said = getattr(rtmidi, "TITLE", None) or (
        f"python-rtmidi {getattr(rtmidi, '__version__', None) or 'installed'}"
    )
    return Check("rtmidi", "MIDI library", CheckStatus.OK, said), rtmidi


def _dead_ports() -> list[str]:
    from fruitylang.bridge.rtmidi_transport import dead_ports

    try:
        return dead_ports()
    except Exception:
        return []  # another program holds the port: the handshake below will tell


def _check_ports(rtmidi: Any | None) -> Check:
    from fruitylang.bridge.rtmidi_transport import IN_PORT, OUT_PORT, find_port, list_ports

    if rtmidi is None:
        return Check("ports", "Virtual MIDI ports", CheckStatus.SKIP, "no MIDI library")
    ins, outs = list_ports(rtmidi)
    missing = [
        name for name, ports in ((OUT_PORT, outs), (IN_PORT, ins)) if find_port(ports, name) is None
    ]
    if not missing:
        dead = _dead_ports() if isinstance(rtmidi, ModuleType) else []
        if dead:
            return Check(
                "ports",
                "Virtual MIDI ports",
                CheckStatus.FAIL,
                f"{' and '.join(dead)} exists but passes nothing on",
                "If FL is still loading, wait and check again. Otherwise press Repair in the "
                "Studio, or run `fruity setup --repair`, then restart FL.",
            )
        return Check("ports", "Virtual MIDI ports", CheckStatus.OK, f"'{OUT_PORT}' and '{IN_PORT}'")
    names = " and ".join(f"'{m}'" for m in missing)
    if sys.platform == "win32":
        return Check(
            "ports",
            "Virtual MIDI ports",
            CheckStatus.FAIL,
            f"{names} not found",
            "Run `fruity setup`: it adds the ports and starts loopMIDI (install loopMIDI from "
            "tobias-erichsen.de/software/loopmidi.html first if you haven't).",
        )
    return Check(
        "ports",
        "Virtual MIDI ports",
        CheckStatus.WARN,
        f"{names} not found; FruityLang creates them as virtual ports when it connects",
    )


def _check_fl_settings() -> list[Check]:
    from fruitylang.setup import autoconfig

    if not autoconfig.supported():
        return []
    try:
        settings = autoconfig.fl_midi_settings()
    except OSError:
        return []
    if autoconfig.fl_configured(settings):
        port = settings["input"]["FruityLang Out"].get("Port")
        return [Check("fl_midi", "FL MIDI settings", CheckStatus.OK, f"FruityLang on port {port}")]
    return [
        Check(
            "fl_midi",
            "FL MIDI settings",
            CheckStatus.WARN,
            "FL's saved settings don't run the FruityLang script yet (or loop its output)",
            "Close FL Studio, then run `fruity setup`: it writes them for you.",
        )
    ]


def _check_install(fl_dir: Path | None) -> list[Check]:
    found = install.find_fl_user_dir(fl_dir)
    if found is None:
        tried = ", ".join(str(p) for p in ([fl_dir] if fl_dir else install.candidate_fl_dirs()))
        return [
            Check(
                "fl_dir",
                "FL user data folder",
                CheckStatus.FAIL,
                f"not found (looked in {tried})",
                f"Pass --fl-dir, or set {install.ENV_FL_DIR} to the folder holding Settings/.",
            ),
            Check("script", "Device script installed", CheckStatus.SKIP, "no FL user folder"),
        ]
    checks = [Check("fl_dir", "FL user data folder", CheckStatus.OK, str(found))]
    states = install.installed_state(found)
    where = install.hardware_target(found)
    if all(s is install.FileState.CURRENT for s in states.values()):
        checks.append(Check("script", "Device script installed", CheckStatus.OK, str(where)))
    elif any(s is install.FileState.MISSING for s in states.values()):
        missing = ", ".join(n for n, s in states.items() if s is install.FileState.MISSING)
        checks.append(
            Check(
                "script",
                "Device script installed",
                CheckStatus.FAIL,
                f"missing: {missing}",
                "Run `fruity setup`.",
            )
        )
    else:
        checks.append(
            Check(
                "script",
                "Device script installed",
                CheckStatus.WARN,
                "an older version is installed",
                "Run `fruity setup`, then reload the script in FL.",
            )
        )
    return checks


def _check_link(make_client: ClientFactory) -> list[Check]:
    checks: list[Check] = []
    try:
        client = make_client()
    except Exception as e:  # ports vanished between checks, etc.
        return [
            Check("handshake", "FL answers", CheckStatus.FAIL, str(e), "Run `fruity doctor` again.")
        ]
    try:
        try:
            link = client.connect()
        except BridgeError as e:
            fix = " ".join(FL_MIDI_STEPS) if e.code == "timeout" else None
            if e.code == "proto_mismatch":
                fix = "Run `fruity setup` so the FL script and the app match."
            return [Check("handshake", "FL answers", CheckStatus.FAIL, e.message, fix)]
        checks.append(
            Check(
                "handshake",
                "FL answers",
                CheckStatus.OK,
                f"script {link.script_version} · API {link.api} · {link.fl_version}",
            )
        )
        expected = script_version()
        if link.script_version != expected:
            checks.append(
                Check(
                    "version",
                    "Script version",
                    CheckStatus.WARN,
                    f"FL is running script {link.script_version}, this app ships {expected}",
                    "Run `fruity setup`, then reload the script in FL.",
                )
            )
        rtts = [client.ping() * 1000 for _ in range(5)]
        median = statistics.median(rtts)
        status = CheckStatus.OK if median <= LATENCY_TARGET_MS else CheckStatus.WARN
        checks.append(
            Check(
                "latency",
                "Bridge latency",
                status,
                f"{median:.1f} ms round trip (target ≤ {LATENCY_TARGET_MS:.0f} ms)",
                None
                if status is CheckStatus.OK
                else "Close heavy plugins or check CPU load in FL.",
            )
        )
        usable = [c for c in CAPABILITIES if c.status is not Status.UNSUPPORTED]
        gated = [c.op for c in usable if not c.available(link.api)]
        detail = (
            f"script handles {len(link.ops)} ops; {len(usable) - len(gated)}/{len(usable)} "
            f"planned v1 ops can run at API {link.api}"
        )
        if gated:
            detail += " (needs a newer FL: " + ", ".join(gated) + ")"
        checks.append(Check("caps", "Capabilities", CheckStatus.OK, detail))
    finally:
        client.close()
    return checks
