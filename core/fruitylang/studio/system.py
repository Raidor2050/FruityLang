"""Everything FruityLang needs running, brought up from the Studio: no command line.

While a Studio window is open a small loop keeps the chain healthy: FL script installed,
loopMIDI ports live, FL's MIDI settings wired, FL linked. It fixes what it can by itself and
says in one sentence what only the user can do (open FL, close FL once, install loopMIDI).
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang import keeping
from fruitylang.setup import claude_link, locate
from fruitylang.studio import assets, assistant, suite

if TYPE_CHECKING:
    from fruitylang.daemon.engine import Engine

log = logging.getLogger("fruitylang.studio")


def _check(cid: str, ok: bool, text: str, action: str | None = None, label: str = "") -> Any:
    return {"id": cid, "ok": ok, "text": text, "action": action, "label": label}


def _script_version() -> str | None:
    from fruitylang.fl_files import hardware_files

    for f in hardware_files():
        if f.name.startswith("device_"):
            m = re.search(r'SCRIPT_VERSION = "([^"]+)"', f.read_text(encoding="utf-8"))
            return m[1] if m else None
    return None


class System:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last: list[Any] | None = None
        self._script = _script_version()
        self._dead: tuple[float, bool] = (0.0, False)
        self._silent = 0  # probes in a row that got nothing back
        self.fresh = False  # Claude Code was connected just now
        self._cli: tuple[float, bool] = (-99.0, False)  # is Claude Code here, and when we looked

    # ── what's up ─────────────────────────────────────────────────────────

    def status(self) -> dict[str, Any]:
        checks = self._fake() if self.engine.fake else self._real()
        if self.engine.apart:
            checks = [self._sound(), self._claude()]
        # only the prompt needs Claude, so its absence never counts as something left to set up
        todo = next((c for c in checks if not c["ok"] and c["id"] != "claude"), None)
        return {"ready": todo is None, "checks": checks, "next": todo}

    def _sound(self) -> Any:
        """Everything FruityLang needs to make music is in FruityLang."""
        ok = self.engine.studio.here.able
        text = "Ready" if ok else "FruityLang's sound engine is missing. Install FruityLang again"
        return _check("sound", ok, text)

    def _fake(self) -> list[Any]:
        return [_check("fl", True, "Simulated FL (no FL Studio needed)"), self._claude()]

    def _claude(self) -> Any:
        if time.monotonic() - self._cli[0] > 20:  # looked for in a dozen places
            self._cli = (time.monotonic(), assistant.claude_cli() is not None)
        if self._cli[1]:
            on = claude_link.linked()
            return _check("claude", True, f"Claude Code {'connected' if on else 'found'}")
        text = "Claude Code isn't installed. Only the prompt needs it"
        return _check("claude", False, text, "get_claude", "Get Claude Code")

    def claude(self, connect: bool | None = None) -> dict[str, Any]:
        if connect is not None:
            return (claude_link.connect if connect else claude_link.disconnect)()
        fresh, self.fresh = self.fresh, False
        return {**claude_link.state(), "fresh": fresh}

    def meet_claude(self) -> None:
        """At the start, beside everything else."""

        def go() -> None:
            self.fresh = claude_link.by_itself()

        threading.Thread(target=go, name="fruity-claude", daemon=True).start()

    def _real(self) -> list[Any]:
        from fruitylang.bridge.rtmidi_transport import IN_PORT, OUT_PORT, list_ports
        from fruitylang.setup import autoconfig, install

        out: list[Any] = []
        running = bool(self.engine.detect_fl())
        fl_dir = install.find_fl_user_dir()
        if fl_dir is None:
            text = "Can't find FL Studio 21 on this PC. Open FL once, then come back"
            out.append(_check("script", False, text, "open_fl", "Open FL Studio"))
        else:
            current = all(
                s is install.FileState.CURRENT for s in install.installed_state(fl_dir).values()
            )
            out.append(_check("script", current, "FruityLang's script in FL"))
        ins, outs = list_ports()
        live = any(p.startswith(OUT_PORT) for p in outs) and any(p.startswith(IN_PORT) for p in ins)
        if live and running and self._ports_dead():
            text = "loopMIDI stopped passing messages to FL. Repair it, then restart FL"
            out.append(_check("ports", False, text, "repair_ports", "Repair"))
        elif live or autoconfig.loopmidi_exe() is not None:
            out.append(_check("ports", live, "MIDI link to FL" if live else "Starting loopMIDI"))
        else:
            text = "FL needs the free loopMIDI driver to talk to FruityLang"
            out.append(_check("ports", False, text, "get_loopmidi", "Get loopMIDI"))
        if autoconfig.supported() and not autoconfig.fl_configured():
            text = "Close FL Studio once: I'll connect it, then you can open it again"
            out.append(_check("wiring", False, text if running else "Connecting FL's settings"))
        else:
            out.append(_check("wiring", True, "FL's MIDI settings"))
        out.append(self._fl(running))
        out.append(self._claude())
        return out

    def _ports_dead(self) -> bool:
        """Only worth asking while FL is open and silent; looked up at most every 10 s.

        A busy FL stops reading, which holds the port up and looks just like a dead one, so it
        takes two silent probes in a row with FL responding.
        """
        if self.engine.link() is not None:
            self._dead, self._silent = (0.0, False), 0
        elif time.monotonic() - self._dead[0] > 10:
            from fruitylang.bridge.rtmidi_transport import dead_ports
            from fruitylang.studio.files import fl_busy

            silent = not fl_busy(self.engine) and bool(dead_ports())
            self._silent = self._silent + 1 if silent else 0
            self._dead = (time.monotonic(), self._silent >= 2)
        return self._dead[1]

    def _fl(self, running: bool) -> Any:
        if not running:
            return _check("fl", False, "FL Studio is closed", "open_fl", "Open FL Studio")
        link = self.engine.link()
        if link is None:
            return _check("fl", False, "FL Studio is starting")
        if self._script and link != self._script:
            text = "Save your project and restart FL to finish updating FruityLang"
            return _check("fl", False, text)
        return _check("fl", True, "FL Studio is linked")

    # ── keep it healthy ───────────────────────────────────────────────────

    def start(self) -> dict[str, Any]:
        """Called when a Studio window opens. Idempotent."""
        if self._thread is None and not self.engine.fake:
            self._thread = threading.Thread(target=self._run, name="fruity-system", daemon=True)
            self._thread.start()
        self.engine.studio.keyboard.start()
        return self.status()

    def close(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        ports_tried = 0.0
        while not self._stop.is_set():
            try:
                status = self.status()
                bad = {c["id"] for c in status["checks"] if not c["ok"]}
                if self.engine.apart:
                    bad.clear()
                if "ports" in bad and not self._dead[1] and time.monotonic() - ports_tried > 30:
                    ports_tried = time.monotonic()
                    self._fix({"ports"})
                self._fix(bad & {"script", "wiring"})
                if status["checks"] != self._last:
                    self._last = status["checks"]
                    self.engine.emit("studio", {"event": "system", **status})
                if self.engine.studio.updates.due():  # GitHub, every few hours
                    self.engine.studio.updates.check()
            except Exception as e:
                log.warning("system check: %s", e)
            self._stop.wait(2)

    def _fix(self, bad: set[str]) -> None:
        from fruitylang.setup import autoconfig, install

        if "script" in bad:
            fl_dir = install.find_fl_user_dir()
            if fl_dir is not None:
                install.install(fl_dir)  # keeps a backup of a changed copy
        if "ports" in bad and autoconfig.loopmidi_exe() is not None:
            autoconfig.ensure_ports_live(restart_if_missing=True)
        if "wiring" in bad and not self.engine.detect_fl():
            with contextlib.suppress(autoconfig.FlIsRunning):
                autoconfig.configure_fl(fl_running=False)  # backs up the old settings

    # ── settings ──────────────────────────────────────────────────────────

    def settings(self) -> dict[str, Any]:
        from fruitylang.setup import autostart

        exe = assets.fl_exe()
        return {
            "autostart": autostart.enabled() is not None,
            "fl_exe": str(exe) if exe else None,
            "fl_version": locate.fl_version(exe) if exe else None,
            "claude": assistant.claude_cli(),
            "song_keys": {
                k: bool(locate.load_config().get(k)) for k in ("getsongbpm_key", "youtube_key")
            },
            "sound": "fl" if locate.load_config().get("sound") == "fl" else "here",
            "live": self.engine.live,
            "speaker": str(locate.load_config().get("speaker") or ""),
            "speakers": self.engine.studio.here.speakers() if self.engine.studio.here.able else [],
            "engine": self.engine.studio.sound_state(),
            "files": keeping.places(),
            "update": self.engine.studio.updates.state(),
            "checks": self.status()["checks"],
        }

    def change(self, want: dict[str, Any]) -> dict[str, Any]:
        from fruitylang.setup import autostart

        if "autostart" in want:
            if want["autostart"]:
                autostart.enable()
            else:
                autostart.disable()
        for k in ("getsongbpm_key", "youtube_key"):  # the user's own keys for song lookups
            if k in want:
                locate.save_config(**{k: str(want[k] or "").strip()[:120]})
        if want.get("sound") in ("here", "fl"):  # who plays a song that both have
            locate.save_config(sound=want["sound"])
            self.engine.studio.player.stop()
        if "live" in want and not self.engine.fake:  # FL kept in step while you work
            self.engine.studio.player.stop()
            self.engine.set_live(bool(want["live"]))
            if want["live"]:
                threading.Thread(target=suite.install_quietly, daemon=True).start()
            self._last = None  # said again
        if "speaker" in want:
            locate.save_config(speaker=str(want["speaker"] or "")[:200])
            self.engine.studio.use_speaker()
        if want.get("fl_exe"):
            locate.choose_fl(str(want["fl_exe"]))
        return self.settings()

    def move_files(self, to: str) -> dict[str, Any]:
        """Everything FruityLang keeps, to another drive. It closes and opens again for it."""
        import json

        from fruitylang import update

        pids = [os.getpid()]
        with contextlib.suppress(OSError, ValueError, KeyError):
            pid = int(json.loads(update.window_file().read_text(encoding="utf-8"))["pid"])
            if update.is_ours(pid, Path(sys.executable).parent):
                pids.insert(0, pid)
        self.engine.studio.player.stop()
        return keeping.move(to, pids)

    # ── the buttons ───────────────────────────────────────────────────────

    def act(self, action: str) -> dict[str, Any]:
        import webbrowser

        if action == "open_fl":
            exe = assets.fl_exe()
            if exe is None:
                raise FileNotFoundError("Can't find FL Studio's program. Open it yourself once")
            if not self.engine.fake and not self.engine.look_for_fl():
                subprocess.Popen([str(exe)], close_fds=True, cwd=str(exe.parent))
        elif action == "scan_plugins":
            folder = assets.fl_install_dir()
            tool = folder and folder / "System/Tools/Plugin Manager/PluginManager.exe"
            if not tool or not tool.is_file():
                raise FileNotFoundError("In FL, open Options > Manage plugins and scan there")
            subprocess.Popen([str(tool)], close_fds=True, cwd=str(tool.parent))
        elif action in ("mic_settings", "camera_settings"):
            if sys.platform == "win32":
                page = "microphone" if action == "mic_settings" else "webcam"
                os.startfile(f"ms-settings:privacy-{page}")
            elif sys.platform == "darwin":
                from fruitylang import mac

                mac.privacy("Microphone" if action == "mic_settings" else "Camera")
        elif action == "get_loopmidi":
            from fruitylang.setup import autoconfig

            autoconfig.open_download_page()
        elif action == "repair_ports":
            from fruitylang.setup import autoconfig

            autoconfig.restart_loopmidi()
            self._dead, self._silent = (0.0, False), 0
        elif action == "get_claude":
            webbrowser.open("https://claude.com/claude-code")
        else:
            raise ValueError(f"unknown action '{action}'")
        return {"done": action}
