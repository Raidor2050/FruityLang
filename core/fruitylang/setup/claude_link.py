"""Claude Code and FruityLang find each other by themselves, on Windows and on a Mac.

Claude Code keeps what it is connected to in ``~/.claude.json``. That file is only read here;
Claude's own `mcp add` writes it. FruityLang connects once by itself, for each place it is installed
in. Take it out of Claude again and it stays out, until you press Connect. Where it can't be done
from here there is `words`: a text to give to Claude, which then does it.
"""

from __future__ import annotations

import contextlib
import functools
import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from fruitylang import mac
from fruitylang.paths import ENV_HOME
from fruitylang.setup import locate

NAME = "fruitylang"
log = logging.getLogger("fruitylang.claude")
_one = threading.Lock()


def program() -> Path:
    return Path(sys.executable)


def command(exe: Path | None = None) -> list[str]:
    """What Claude Code starts to reach FruityLang."""
    if exe is not None:
        return [str(exe), "mcp"]
    if getattr(sys, "frozen", False):
        return [str(program()), "mcp"]
    return [str(program()), "-m", "fruitylang.launcher", "mcp"]


def settled(exe: Path | None = None) -> bool:
    """Is this where FruityLang lives? Not in a disk image, or where macOS puts a program it only
    lets run for now: Claude would look for it there in vain tomorrow."""
    at = (exe or program()).as_posix()
    return not (mac.ON and (at.startswith("/Volumes/") or "/AppTranslocation/" in at))


def noted() -> list[str]:
    """The program Claude Code has for FruityLang now, or []."""
    file = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
    with contextlib.suppress(OSError):
        now = file.stat()
        return list(_read(str(file), now.st_mtime_ns, now.st_size))
    return []


@functools.lru_cache(maxsize=1)
def _read(file: str, _when: int, _size: int) -> tuple[str, ...]:
    """Asked for every other second, and it can be megabytes: read once for each time it changes."""
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
        doc: Any = json.loads(Path(file).read_text(encoding="utf-8"))
        it: Any = doc["mcpServers"][NAME]
        more: list[Any] = it.get("args") or []
        return (str(it["command"]), *map(str, more))
    return ()


def linked(exe: Path | None = None) -> bool:
    have = noted()
    return [*map(os.path.normcase, have)] == [*map(os.path.normcase, command(exe))]


def _claude(cli: str, *args: str) -> tuple[int, str]:
    # an npm copy of Claude Code finds its node beside it, which an app's own PATH doesn't have
    path = os.pathsep.join([str(Path(cli).parent), os.environ.get("PATH", "")])
    try:
        r = subprocess.run(
            [cli, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=60, stdin=subprocess.DEVNULL, env={**os.environ, "PATH": path},
            creationflags=0x08000000 if sys.platform == "win32" else 0,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def state(exe: Path | None = None) -> dict[str, Any]:
    return {"found": locate.claude_cli() is not None, "linked": linked(exe), "words": words(exe)}


def connect(exe: Path | None = None) -> dict[str, Any]:
    """Raises ValueError, in plain words, when it can't."""
    with _one:
        cli = locate.claude_cli()
        if cli is None:
            raise ValueError("Claude Code isn't on this computer yet")
        if not settled(exe):
            raise ValueError("Drag FruityLang to Applications first, then open it there")
        if not linked(exe):
            if noted():
                _claude(cli, "mcp", "remove", "--scope", "user", NAME)
            code, said = _claude(
                cli, "mcp", "add", "--scope", "user", NAME, "--", *command(exe)
            )  # fmt: skip
            if not linked(exe):
                log.warning("claude mcp add ended with %s: %s", code, said[-300:])
                raise ValueError("Claude Code didn't take it. Give Claude the prompt instead")
        locate.save_config(claude_linked=str(exe or program()))
    return state(exe)


def disconnect(exe: Path | None = None) -> dict[str, Any]:
    cli = locate.claude_cli()
    if cli is not None and noted():
        _claude(cli, "mcp", "remove", "--scope", "user", NAME)
    locate.save_config(claude_linked=str(exe or program()))  # asked for: not by itself again
    return state(exe)


def by_itself() -> bool:
    """At the start of the app. True when it has just connected them."""
    if not getattr(sys, "frozen", False) or not settled() or locate.claude_cli() is None:
        return False
    if os.environ.get(ENV_HOME):
        return False  # a copy with a home of its own is being tried out, not installed
    if locate.load_config().get("claude_linked") == str(program()):
        return False  # done before. If it isn't there now, somebody took it out
    was = linked()
    try:
        connect()
    except ValueError as e:
        log.warning("claude: %s", e)
        return False
    return not was


def words(exe: Path | None = None) -> str:
    """For Claude, from the person: how to connect them."""
    line = " ".join(f'"{x}"' if " " in x or "\\" in x else x for x in command(exe))
    return (
        "Please connect FruityLang, the music studio on this computer, to Claude Code. Run:\n\n"
        f"claude mcp add --scope user {NAME} -- {line}\n\n"
        "If the claude command isn't found, look for where Claude Code is installed and use its "
        f"full path. Then run `claude mcp list` and tell me if {NAME} is connected. If it is, say "
        "that I can open a new Claude Code session and ask for a beat in FruityLang."
    )
