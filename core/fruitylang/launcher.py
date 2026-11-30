"""FruityLang.exe: one executable for the console, the CLI and the daemon.

* ``FruityLang.exe`` (double-click): starts the daemon, waits until FL Studio is
  running (it may be minimised), shows the link, then a ``fruity>`` prompt.
* ``FruityLang.exe <command> ...``: exactly ``fruity <command> ...``.
* ``FruityLang.exe --daemon [--fake]``: the daemon itself (the CLI starts it).
"""

from __future__ import annotations

import shlex
import sys
import time

from fruitylang import __version__

BANNER = f"FruityLang {__version__}: say what your track should be; FL does the rest."
NOTICE = "Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software."
HELP = """Commands (the same as `fruity <command>`):
  status · play · stop · tempo 128 · goto 17.2 · rec [--off]
  run song.fruity [--dry-run] · check song.fruity · fmt song.fruity
  mixer 3 vol -6db · ch kick color tangerine · ch · op <name> key=value · ops
  undo · history · doctor · setup · daemon status|stop
  help · quit"""


def strip_bom(line: str) -> str:
    """Piped input can start with a UTF-8 BOM, raw or already decoded as cp1252."""
    for bom in ("﻿", "ï»¿"):
        if line.startswith(bom):
            return line[len(bom) :]
    return line


def split_command(line: str) -> list[str]:
    """Split like a shell, but keep Windows paths' backslashes."""
    if sys.platform != "win32":
        return shlex.split(line, posix=True)
    parts = shlex.split(line, posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def run_cli(argv: list[str]) -> int:
    """Run one `fruity` command in-process and return its exit code."""
    from fruitylang.cli import fast

    try:
        fast.main(argv)
    except SystemExit as e:
        code = e.code
        return code if isinstance(code, int) else (0 if code is None else 1)
    return 0


def wait_for_fl(*, fake: bool, poll: float = 2.0, limit: float | None = None) -> bool:
    """Show the link; if FL isn't running, wait for it (Ctrl+C stops waiting)."""
    from fruitylang.cli import fast, remote
    from fruitylang.cli.ansi import Out

    out = Out()
    started = time.monotonic()
    announced = False
    try:
        while True:
            try:
                status = remote.call("status", fake=fake)
            except remote.RpcError as e:
                out.result("warn", e.message)
                if e.hint:
                    out.hint(e.hint)
                return False
            if status.get("fl_running", True):
                fast.status_line(out, status)
                return True
            if not announced:
                fast.status_line(out, status)
                out.hint("Waiting for FL Studio… (Ctrl+C to skip)")
                announced = True
            if limit is not None and time.monotonic() - started > limit:
                return False
            time.sleep(poll)
    except KeyboardInterrupt:
        out.plain("")
        return False


def console(fake: bool = False) -> int:
    from fruitylang.cli.ansi import Out
    from fruitylang.cli.tokens import choose_glyphs

    choose_glyphs(getattr(sys.stdout, "encoding", None))
    out = Out()
    out.plain(BANNER, "accent")
    out.plain(NOTICE, "faint")
    out.plain("Starting FruityLang…", "muted")
    wait_for_fl(fake=fake)
    out.plain("Type `help` for commands, `quit` to leave.", "muted")
    prefix = ["--fake"] if fake else []
    while True:
        try:
            line = strip_bom(input("fruity> ")).strip()
        except (EOFError, KeyboardInterrupt):
            out.plain("")
            return 0
        if not line:
            continue
        if line in ("quit", "exit", "q"):
            return 0
        if line in ("help", "?"):
            out.plain(HELP, "muted")
            continue
        try:
            argv = split_command(line)
        except ValueError as e:
            out.result("fail", f"Couldn't read that: {e}")
            continue
        if argv and argv[0] == "fruity":
            argv = argv[1:]
        run_cli(prefix + argv)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--daemon"]:
        from fruitylang.daemon.__main__ import main as daemon_main

        daemon_main(args[1:])
        return
    if not args or args == ["--fake"]:
        sys.exit(console(fake=bool(args)))
    sys.exit(run_cli(args))


if __name__ == "__main__":
    main()
