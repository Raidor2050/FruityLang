"""FruityLang.exe: one executable for the console, the CLI and the daemon.

* ``FruityLang.exe`` (double-click): starts the daemon, waits until FL Studio is
  running (it may be minimised), shows the link, then a ``fruity>`` prompt.
* ``FruityLang.exe <command> ...``: exactly ``fruity <command> ...``.
* ``FruityLang.exe --daemon [--fake]``: the daemon itself (the CLI starts it).
"""

from __future__ import annotations

import os
import shlex
import sys
import time
from pathlib import Path

from fruitylang import __version__

BANNER = f"FruityLang {__version__}: say what your track should be; FL does the rest."
NOTICE = "Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software."
HELP = """Commands (the same as `fruity <command>`):
  ask "a dark trap beat" · new trance --key "A minor" · genres · open · export mp3 wav --close
  key relative · pitch 4 -2 · notes song.mp3 · find "a song" · sounds vinyl · plugins reverb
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


def needs_setup() -> bool:
    """Script missing or stale, FL not pointed at it, or ports missing (Windows)."""
    try:
        from fruitylang.setup import autoconfig, install

        fl_dir = install.find_fl_user_dir()
        if fl_dir is None:
            return True
        if any(
            s is not install.FileState.CURRENT for s in install.installed_state(fl_dir).values()
        ):
            return True
        if autoconfig.supported():
            from fruitylang.bridge.rtmidi_transport import IN_PORT, OUT_PORT, list_ports

            ins, outs = list_ports()
            ports = any(p.startswith(OUT_PORT) for p in outs) and any(
                p.startswith(IN_PORT) for p in ins
            )
            return not ports or not autoconfig.fl_configured()
    except Exception:
        return True
    return False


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
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetConsoleTitleW(f"FruityLang {__version__}")  # type: ignore[attr-defined]
    out = Out()
    out.plain(BANNER, "accent")
    out.plain(NOTICE, "faint")
    out.plain("Starting FruityLang…", "muted")
    if not fake and needs_setup():
        out.plain("First run: setting up FruityLang for FL Studio…", "muted")
        run_cli(["setup"])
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


def _hide_own_console() -> None:
    """Double-clicked: Windows gave us a console of our own. Hide it behind the Studio window.

    Started from a terminal, the console is shared (more than one process on it): leave it.
    """
    if sys.platform != "win32":
        return
    import ctypes

    k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    procs = (ctypes.c_uint * 16)()
    n = int(k32.GetConsoleProcessList(procs, 16))
    ours = {os.getpid(), os.getppid()}  # us and the one-file bootloader
    if 0 < n <= 16 and all(int(procs[i]) in ours for i in range(n)):
        ctypes.windll.user32.ShowWindow(k32.GetConsoleWindow(), 0)  # type: ignore[attr-defined]


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["version"]:  # what an update asks a new program first: answer before anything else
        print(__version__)
        return
    installing = frozen() and os.path.basename(sys.executable).lower().startswith("install")
    if args[:1] in (["--install"], ["--uninstall"]) or (installing and not args):
        from fruitylang.setup import installer

        _hide_own_console()
        sys.exit(installer.main(args))
    if frozen():
        from fruitylang import keeping, update

        update.hold()
        keeping.begin()
    if args[:1] == ["--after-update"]:  # the new version, just swapped in
        from fruitylang import update

        _hide_own_console()
        update.finish()
        update.tidy_later(Path(sys.executable))
        sys.exit(run_cli(["studio"]))
    if args[:1] == ["--start-daemon"]:  # login item: start the daemon detached, then exit
        _hide_own_console()
        from fruitylang.cli import remote

        os.environ["FRUITY_STAY"] = "1"  # wanted there without a window
        try:
            remote.ensure_daemon(fake=False)
        except remote.RpcError:
            sys.exit(1)
        sys.exit(0)
    if args[:1] in (["--render"], ["--stems"], ["--dj"], ["--mix"]):
        from fruitylang import ending

        ending.with_parent()
    if args[:1] == ["--render"]:  # a song becoming files, beside the one that plays
        from fruitylang.studio.export import work

        raise SystemExit(work(Path(args[1])))
    if args[:1] == ["--stems"]:  # a song taken apart, the same way
        from fruitylang.studio.stems import work as take_apart

        raise SystemExit(take_apart(Path(args[1])))
    if args[:1] == ["--dj"]:  # songs for the decks, listened to or made
        from fruitylang.studio.djbox import work as for_the_decks

        raise SystemExit(for_the_decks(Path(args[1])))
    if args[:1] == ["--mix"]:  # how loud each part of a song is
        from fruitylang.studio.mixing import work as listen_to_each

        raise SystemExit(listen_to_each(Path(args[1])))
    if args[:1] == ["--daemon"]:
        from fruitylang.daemon.__main__ import main as daemon_main

        _hide_own_console()  # the detached bootloader's child gets a fresh console: hide it

        daemon_main(args[1:])
        from fruitylang import ending

        ending.leave()
    if args and args[0] == "--console":  # the text console with a `fruity>` prompt
        sys.exit(console(fake="--fake" in args))
    if not args or args == ["--fake"]:  # double-click: the Studio, which sets everything up
        _hide_own_console()
        sys.exit(run_cli([*args, "studio"]))
    sys.exit(run_cli(args))


if __name__ == "__main__":
    main()
