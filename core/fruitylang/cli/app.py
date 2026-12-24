"""The `fruity` slow path: Typer + Rich for help, doctor, setup and rarer commands.

The everyday commands live in ``cli/fast.py`` (stdlib only, decision D8).
They're registered here too, as thin wrappers, so ``fruity --help`` lists
everything and ``fruity <cmd> --help`` explains each one.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console

from fruitylang import __version__
from fruitylang.cli import fast, render, studio_cmds
from fruitylang.cli.theme import THEME, safe

app = typer.Typer(
    name="fruity",
    help="FruityLang: set up and control FL Studio from your keyboard.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    rich_markup_mode=None,
)


def _console() -> Console:
    return Console(theme=THEME, highlight=False, soft_wrap=True)


def _opts(ctx: typer.Context) -> fast.Opts:
    obj = ctx.find_root().obj
    return obj if isinstance(obj, fast.Opts) else fast.Opts()


def _emit_json(data: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(data) + "\n")  # ASCII-escaped: safe on any console code page


def _fail(opts: fast.Opts, code: str, message: str, fix: str | None) -> None:
    if opts.json:
        _emit_json({"ok": False, "error": {"code": code, "message": message, "hint": fix}})
    else:
        out = _console()
        out.print(render.result("fail", message))
        if fix:
            out.print(render.hint(fix))
    raise typer.Exit(1)


def _hot(ctx: typer.Context, fn: Callable[..., None], *args: Any, **kwargs: Any) -> None:
    """Run a fast-path command from Typer and map its exits."""
    o = _opts(ctx)
    try:
        fn(o, *args, **kwargs)
    except fast.Usage as e:
        try:
            fast.fail(o, "usage", e.message, e.hint)
        except fast.Exit as x:
            raise typer.Exit(x.code) from None
    except fast.Exit as e:
        raise typer.Exit(e.code) from None


@app.callback()
def main_options(
    ctx: typer.Context,
    json_out: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    fake: Annotated[
        bool, typer.Option("--fake", help="Use the built-in FakeFL simulator instead of FL.")
    ] = False,
    timeout: Annotated[float, typer.Option(help="Seconds to wait for FL.")] = 2.0,
) -> None:
    ctx.obj = fast.Opts(json=json_out, fake=fake or fast.fake_from_env(), timeout=timeout)


@app.command()
def version() -> None:
    """Print the FruityLang version."""
    print(__version__)


# ── hot commands (implemented in fast.py) ─────────────────────────────────


@app.command()
def status(ctx: typer.Context) -> None:
    """Link, API version, tempo and position."""
    _hot(ctx, fast.cmd_status)


@app.command()
def play(ctx: typer.Context) -> None:
    """Start playback (no-op if already playing)."""
    _hot(ctx, fast.cmd_play)


@app.command()
def stop(ctx: typer.Context) -> None:
    """Stop playback."""
    _hot(ctx, fast.cmd_stop)


@app.command()
def rec(
    ctx: typer.Context,
    off: Annotated[bool, typer.Option("--off", help="Turn recording off.")] = False,
) -> None:
    """Arm (or with --off, disarm) recording."""
    _hot(ctx, fast.cmd_rec, off=off)


@app.command()
def tempo(
    ctx: typer.Context,
    bpm: Annotated[float, typer.Argument(min=10, max=522, help="Beats per minute (10-522).")],
) -> None:
    """Set the project tempo."""
    _hot(ctx, fast.cmd_tempo, bpm)


@app.command()
def goto(
    ctx: typer.Context,
    position: Annotated[str, typer.Argument(help="Bar, bar.beat or bar.beat.tick, e.g. 17.2")],
) -> None:
    """Move the song position (switches FL to song mode)."""
    _hot(ctx, fast.cmd_goto, position)


@app.command()
def run(
    ctx: typer.Context,
    path: Annotated[str, typer.Argument(help="A .fruity script.")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", "-n", help="Show the plan; send nothing to FL.")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="List every step.")] = False,
) -> None:
    """Compile a FruityLang script and run it in FL (one undo point)."""
    _hot(ctx, fast.cmd_run, path, dry_run=dry_run, verbose=verbose)


@app.command()
def check(
    ctx: typer.Context, path: Annotated[str, typer.Argument(help="A .fruity script.")]
) -> None:
    """Validate a script (against the live FL API when linked)."""
    _hot(ctx, fast.cmd_check, path)


@app.command("fmt")
def fmt_cmd(
    ctx: typer.Context,
    paths: Annotated[list[str], typer.Argument(help="Scripts to format in place.")],
    check_only: Annotated[
        bool, typer.Option("--check", help="Don't write; fail if a file would change.")
    ] = False,
) -> None:
    """Format scripts in the canonical layout."""
    _hot(ctx, fast.cmd_fmt, paths, check=check_only)


@app.command()
def undo(ctx: typer.Context) -> None:
    """Undo the last plan or command FruityLang ran."""
    _hot(ctx, fast.cmd_undo)


@app.command()
def history(
    ctx: typer.Context, limit: Annotated[int, typer.Argument(help="How many entries.")] = 15
) -> None:
    """What FruityLang has done, newest first."""
    _hot(ctx, fast.cmd_history, limit)


@app.command()
def ops(ctx: typer.Context) -> None:
    """List every op, its minimum FL API version and how it's undone."""
    _hot(ctx, fast.cmd_ops)


@app.command()
def op(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Op name, e.g. mixer.set_pan")],
    args: Annotated[list[str] | None, typer.Argument(help="key=value pairs")] = None,
) -> None:
    """Run any single op: `fruity op mixer.set_pan index=3 pan=-0.2`."""

    def run_op(o: fast.Opts) -> None:
        fast.cmd_op(o, name, fast.parse_kv(args or []))

    _hot(ctx, run_op)


@app.command()
def mixer(
    ctx: typer.Context,
    index: Annotated[int, typer.Argument(help="Insert number (0 = Master).")],
    action: Annotated[
        str,
        typer.Argument(help="vol, pan, mute, unmute, solo, name, color, route, mono, width, arm"),
    ],
    value: Annotated[str | None, typer.Argument(help='e.g. -6db, -20, "Drums", 10')] = None,
) -> None:
    """Change one mixer insert: `fruity mixer 3 vol -6db`."""
    _hot(ctx, fast.cmd_mixer, index, action, value)


@app.command()
def ch(
    ctx: typer.Context,
    channel: Annotated[str | None, typer.Argument(help="Name or number (1-based).")] = None,
    action: Annotated[
        str | None,
        typer.Argument(help="color, rename, mute, unmute, solo, vol, pan, route, select, note"),
    ] = None,
    value: Annotated[str | None, typer.Argument(help='e.g. tangerine, "Kick 1", 80')] = None,
) -> None:
    """List channels, or change one: `fruity ch kick color tangerine`."""
    _hot(ctx, fast.cmd_ch, channel, action, value)


@app.command()
def daemon(
    ctx: typer.Context,
    action: Annotated[str, typer.Argument(help="status, start or stop")] = "status",
) -> None:
    """Manage fruityd, the background process that owns the FL link."""
    _hot(ctx, fast.cmd_daemon, action)


@app.command()
def autostart(
    ctx: typer.Context,
    action: Annotated[str, typer.Argument(help="on, off or status")] = "status",
) -> None:
    """Start FruityLang at login (Windows), so FL links up as soon as it opens."""
    from fruitylang.setup import autostart as auto

    opts = _opts(ctx)
    if sys.platform != "win32":
        _fail(opts, "unsupported", "Start-at-login is Windows-only for now.", None)
    if action == "on":
        cmd = auto.enable()
        message = "FruityLang starts when you log in."
    elif action == "off":
        auto.disable()
        cmd = None
        message = "FruityLang no longer starts at login."
    elif action == "status":
        cmd = auto.enabled()
        message = "FruityLang starts at login." if cmd else "FruityLang doesn't start at login."
    else:
        _fail(opts, "usage", f"unknown action '{action}'", "Use `fruity autostart on|off|status`.")
        return
    if opts.json:
        _emit_json({"ok": True, "enabled": cmd is not None, "command": cmd})
    else:
        _console().print(render.result("ok", message))


@app.command("update")
def update_command(
    ctx: typer.Context,
    file: Annotated[
        Path | None, typer.Argument(help="A FruityLang.exe to install instead of GitHub's newest.")
    ] = None,
    check: Annotated[bool, typer.Option("--check", help="Only look, don't install.")] = False,
) -> None:
    """Update FruityLang from GitHub, or straight from a build on this PC."""
    from fruitylang import update

    opts = _opts(ctx)

    def told(message: str, **extra: Any) -> None:
        if opts.json:
            _emit_json({"ok": True, "message": message, **extra})
        else:
            _console().print(render.result("ok", message))

    try:
        if file is not None:
            version = update.apply_file(file)
            told(f"FruityLang {version} is in. Restart it to use it.", version=version)
            return
        newest = update.fetch_latest()
        if update.parse(newest["version"]) <= update.parse(__version__):
            told(f"FruityLang {__version__} is the newest.", version=__version__, newer=False)
            return
        if check or not update.frozen():
            how = "" if update.frozen() else " This copy runs from source: use git pull."
            told(f"{newest['version']} is out.{how}", version=newest["version"], newer=True)
            return
        target = Path(sys.executable)
        new = update.download(newest, update.place_for(target), lambda _p: None)
        update.apply_file(new, target)
        told(f"Updated to {newest['version']}. Restart FruityLang to use it.", newer=True)
    except update.UpdateError as e:
        _fail(opts, "update", str(e), None)


# ── doctor & setup ────────────────────────────────────────────────────────


def _print_checks(checks: list[Any]) -> None:
    out = _console()
    for c in checks:
        kind = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "skip"}[c.status.value]
        out.print(render.result(kind, f"{c.title}: {c.detail}"))
        if c.fix and c.status.value in ("fail", "warn"):
            out.print(render.hint(c.fix))


def _doctor(opts: fast.Opts, fl_dir: Path | None, *, fl_closed_ok: bool = False) -> bool:
    from fruitylang.cli.session import RemoteBridge
    from fruitylang.setup.doctor import CheckStatus, run_checks

    checks = run_checks(
        make_client=lambda: RemoteBridge(fake=opts.fake),  # type: ignore[arg-type,return-value]
        fake=opts.fake,
        fl_dir=fl_dir,
    )
    healthy = all(c.status is not CheckStatus.FAIL for c in checks)
    if fl_closed_ok and not healthy and not opts.fake:
        from fruitylang.flproc import fl_running

        # setup wants FL closed: the handshake failing for that reason alone is fine
        failed = [c for c in checks if c.status is CheckStatus.FAIL]
        healthy = all(c.id == "handshake" for c in failed) and not fl_running()
    if opts.json:
        _emit_json({"ok": healthy, "checks": [c.as_dict() for c in checks]})
    else:
        _print_checks(checks)
    return healthy


FlDirOption = Annotated[
    Path | None, typer.Option("--fl-dir", help="FL Studio user data folder (contains Settings/).")
]


@app.command()
def doctor(ctx: typer.Context, fl_dir: FlDirOption = None) -> None:
    """Check ports, script install, the FL link and latency, and print exact fixes."""
    if not _doctor(_opts(ctx), fl_dir):
        raise typer.Exit(1)


@app.command()
def setup(
    ctx: typer.Context,
    fl_dir: FlDirOption = None,
    wait: Annotated[
        int, typer.Option(help="Seconds to keep trying the handshake after install.")
    ] = 0,
    repair: Annotated[
        bool, typer.Option("--repair", help="Restart loopMIDI first: revives a dead port.")
    ] = False,
) -> None:
    """Install the FruityLang script into FL Studio, then check the link."""
    if repair and sys.platform == "win32":
        from fruitylang.setup import autoconfig

        autoconfig.restart_loopmidi()
    from fruitylang.setup import install
    from fruitylang.setup.doctor import FL_MIDI_STEPS

    opts = _opts(ctx)
    found = install.find_fl_user_dir(fl_dir)
    if found is None:
        _fail(
            opts,
            "fl_dir",
            "Couldn't find FL Studio's user data folder.",
            f"Pass --fl-dir, or set {install.ENV_FL_DIR}.",
        )
        return
    results = install.install(found)
    wiring = _auto_wire(opts.fake)
    if not opts.json:
        out = _console()
        for r in results:
            line = f"{r.name} {r.action} in {r.path.parent}"
            if r.backup:
                line += f" (old copy saved to {r.backup})"
            out.print(render.result("ok", line))
        for kind, message in wiring["lines"]:
            out.print(render.result(kind, message))
        if wiring["manual"]:
            out.print()
            out.print("Now in FL Studio:", style="text")
            for n, step in enumerate(FL_MIDI_STEPS, 1):
                out.print(safe(f"  {n}. {step}"), style="muted")
        out.print()
    else:
        _emit_json(
            {
                "ok": True,
                "installed": [
                    {
                        "name": r.name,
                        "path": str(r.path),
                        "action": r.action,
                        "backup": str(r.backup) if r.backup else None,
                    }
                    for r in results
                ],
                "wiring": [m for _k, m in wiring["lines"]],
                "manual_steps_needed": wiring["manual"],
            }
        )
    deadline = time.monotonic() + max(wait, 0)
    while True:
        healthy = _doctor(opts, found, fl_closed_ok=True)
        if healthy or time.monotonic() >= deadline:
            break
        time.sleep(2)
    if not healthy:
        raise typer.Exit(1)


@app.command()
def connect(
    ctx: typer.Context,
    timeout: Annotated[int, typer.Option(help="Seconds to wait for FL Studio (0 = forever).")] = 0,
    watch: Annotated[
        bool, typer.Option("--watch", "-w", help="Stay on and show link changes live.")
    ] = False,
) -> None:
    """Connect to FL Studio: ports, daemon, wait for FL, link (one command)."""
    from fruitylang.cli import remote
    from fruitylang.cli.ansi import Out
    from fruitylang.launcher import wait_for_fl

    opts = _opts(ctx)
    out = Out()
    wiring = _auto_wire(opts.fake)
    for kind, text in wiring["lines"]:
        if kind != "ok" or "loopMIDI" in text:
            out.result(kind, text)
    try:
        remote.ensure_daemon(fake=opts.fake)
    except remote.RpcError as e:
        out.result("fail", e.message)
        raise typer.Exit(1) from None
    if not wait_for_fl(fake=opts.fake, limit=timeout or None):
        raise typer.Exit(1)
    if watch:
        _watch_link(out, opts.fake)


@app.command()
def studio(
    ctx: typer.Context,
    browser: Annotated[
        bool, typer.Option("--browser", help="Open in the default browser, not an app window.")
    ] = False,
) -> None:
    """Open FruityLang Studio: drag-and-drop arranging and beats, live in FL."""
    from fruitylang.cli import remote

    opts = _opts(ctx)

    def url() -> str:
        card = remote.ensure_daemon(fake=opts.fake, same_version=True)
        return f"http://127.0.0.1:{card['port']}/studio#t={card['token']}"

    try:
        open_studio(url, browser=browser, fake=opts.fake)
    except remote.RpcError as e:
        _fail(opts, e.code, e.message, e.hint)


@app.command()
def mcp() -> None:
    """Serve FruityLang to Claude over MCP (stdio): `claude mcp add fruitylang -- fruity mcp`."""
    from fruitylang.mcp_server import serve

    serve()


# black with one breathing line: the page's own welcome (web/welcome.js) starts from that line
SPLASH = """<body style="margin:0;height:100vh;overflow:hidden;background:#000;color:#8d877c;
font:300 17px Bahnschrift,'Segoe UI',sans-serif;user-select:none"><style>@keyframes b{50%{
opacity:.9;width:34vw}}</style><div style="position:fixed;left:50%;top:50%;width:9vw;height:2px;
translate:-50% -50%;border-radius:2px;background:#ffbe82;opacity:.35;
animation:b 2.2s ease-in-out infinite"></div>
<p id="m" style="position:fixed;left:50%;top:calc(50% + 34px);translate:-50% 0;
width:min(34em,90vw);margin:0;text-align:center">Warming up</p></body>"""


def open_studio(url: Callable[[], str], *, browser: bool = False, fake: bool = False) -> None:
    """The Studio's own window. It shows at once; `url` starts the daemon behind it."""
    if browser:  # for developing the interface
        import webbrowser

        webbrowser.open(url())
        return
    from fruitylang.studio import window

    window.run(url, SPLASH, fake=fake)


def _watch_link(out: Any, fake: bool) -> None:
    """Print the link line whenever it changes, until Ctrl+C."""
    from fruitylang.cli import fast, remote

    out.hint("Watching the link (Ctrl+C to stop)…")
    last = None
    try:
        while True:
            try:
                status = remote.call("status", fake=fake)
                key = (
                    status.get("linked"),
                    status.get("fl_running"),
                    status.get("playing"),
                    status.get("tempo"),
                )
                if key != last:
                    fast.status_line(out, status)
                    last = key
            except remote.RpcError as e:
                if last != "err":
                    out.result("warn", e.message)
                    last = "err"
            time.sleep(1)
    except KeyboardInterrupt:
        out.plain("")


def _auto_wire(fake: bool) -> dict[str, Any]:
    """loopMIDI ports and FL's MIDI settings, done for the user where possible."""
    from fruitylang.flproc import fl_running
    from fruitylang.setup import autoconfig

    lines: list[tuple[str, str]] = []
    if fake or not autoconfig.supported():
        return {"lines": lines, "manual": not fake}
    ports = autoconfig.ensure_ports_live(restart_if_missing=True)
    port_text = {
        "ok": ("ok", "loopMIDI ports 'FruityLang Out' and 'FruityLang In' are live"),
        "started": ("ok", "Started loopMIDI with the FruityLang ports"),
        "restarted": ("ok", "Added the FruityLang ports to loopMIDI and restarted it"),
        "not_installed": (
            "fail",
            f"loopMIDI isn't installed. Get it from {autoconfig.LOOPMIDI_URL}, "
            "then run `fruity setup` again",
        ),
        "missing": ("warn", "loopMIDI is running but the FruityLang ports didn't appear"),
    }
    lines.append(port_text[ports])
    manual = False
    try:
        result = autoconfig.configure_fl(fl_running=fl_running())
        lines += [("ok", c) for c in result.changed] + [("ok", n) for n in result.notes]
        if result.backup:
            lines.append(("ok", f"Previous FL MIDI settings saved to {result.backup}"))
        if result.changed:
            lines.append(("ok", "Start FL Studio: FruityLang connects by itself"))
    except autoconfig.FlIsRunning:
        manual = True
        lines.append(
            (
                "warn",
                "FL Studio is open, so its MIDI settings can't be written now (FL rewrites them "
                "on exit). Close FL and run `fruity setup` again, or set them by hand:",
            )
        )
    except OSError as e:
        manual = True
        lines.append(("warn", f"Couldn't write FL's MIDI settings ({e}); set them by hand:"))
    return {"lines": lines, "manual": manual}


studio_cmds.register(app)


def main(argv: list[str] | None = None) -> None:
    from fruitylang.cli.theme import choose_glyphs

    choose_glyphs(getattr(sys.stdout, "encoding", None))
    app(args=argv, prog_name="fruity")


if __name__ == "__main__":
    main()
