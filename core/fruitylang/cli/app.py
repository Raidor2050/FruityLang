"""The `fruity` command line (M1: status, transport, doctor, setup)."""

from __future__ import annotations

import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console

from fruitylang import __version__
from fruitylang.cli import render
from fruitylang.cli.theme import THEME, safe

app = typer.Typer(
    name="fruity",
    help="FruityLang: control FL Studio from your keyboard.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)

NOT_ANSWERING = "FL isn't answering. Is FruityLang enabled in Options > MIDI Settings?"


@dataclass
class Opts:
    json: bool = False
    fake: bool = False
    timeout: float = 2.0


def _console() -> Console:
    return Console(theme=THEME, highlight=False, soft_wrap=True)


def _opts(ctx: typer.Context) -> Opts:
    obj = ctx.find_root().obj
    return obj if isinstance(obj, Opts) else Opts()


def _emit_json(data: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")


def _fail(opts: Opts, code: str, message: str, fix: str | None, *, kind: str = "fail") -> None:
    if opts.json:
        _emit_json({"ok": False, "error": {"code": code, "message": message, "hint": fix}})
    else:
        out = _console()
        out.print(render.result(kind, message))
        if fix:
            out.print(render.hint(fix))
    raise typer.Exit(1)


def _with_bridge(opts: Opts, action: Callable[[Any], dict[str, Any]]) -> None:
    """Run `action(client)` and turn every bridge failure into one line + one fix."""
    from fruitylang.bridge.client import BridgeError, BridgeTimeout, Unsupported
    from fruitylang.bridge.rtmidi_transport import PortsMissing
    from fruitylang.cli.session import bridge

    try:
        with bridge(fake=opts.fake, timeout=opts.timeout) as client:
            data = action(client)
    except BridgeTimeout:
        _fail(opts, "timeout", NOT_ANSWERING, "Run `fruity doctor` to find out why.")
    except Unsupported as e:
        _fail(opts, "unsupported", e.message, None, kind="warn")
    except BridgeError as e:
        _fail(opts, e.code, f"FL said no: {e.message}", None)
    except PortsMissing as e:
        _fail(opts, "ports_missing", str(e), "Run `fruity doctor` for setup steps.")
    except ImportError as e:
        _fail(
            opts, "rtmidi_missing", f"MIDI support isn't installed ({e}).", "Run `fruity doctor`."
        )
    else:
        if opts.json:
            _emit_json({"ok": True, **data})
        else:
            out = _console()
            message = data.pop("_message", None)
            if message:
                out.print(render.result("ok", message))
            line = data.pop("_line", None)
            if line is not None:
                out.print(line)


def _state_line(client: Any, opts: Opts) -> Any:
    link = client.link
    return render.status_line(
        link=client.link_state.value,
        api=link.api if link else None,
        state=client.state,
        fake=opts.fake,
    )


@app.callback()
def main_options(
    ctx: typer.Context,
    json_out: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    fake: Annotated[
        bool, typer.Option("--fake", help="Use the built-in FakeFL simulator instead of FL.")
    ] = False,
    timeout: Annotated[float, typer.Option(help="Seconds to wait for FL.")] = 2.0,
) -> None:
    from fruitylang.cli.session import fake_from_env

    ctx.obj = Opts(json=json_out, fake=fake or fake_from_env(), timeout=timeout)


@app.command()
def version() -> None:
    """Print the FruityLang version."""
    print(__version__)


@app.command()
def status(ctx: typer.Context) -> None:
    """Link, API version, tempo and position."""
    opts = _opts(ctx)

    def action(client: Any) -> dict[str, Any]:
        state = client.get_state()
        link = client.link
        return {
            "link": client.link_state.value,
            "api": link.api,
            "script": link.script_version,
            "fl": link.fl_version,
            "state": state,
            "_line": _state_line(client, opts),
        }

    _with_bridge(opts, _strip_private(opts, action))


@app.command()
def play(ctx: typer.Context) -> None:
    """Start playback."""
    _transport(ctx, "transport.play", {}, "Playing.")


@app.command()
def stop(ctx: typer.Context) -> None:
    """Stop playback."""
    _transport(ctx, "transport.stop", {}, "Stopped.")


@app.command()
def rec(
    ctx: typer.Context,
    off: Annotated[bool, typer.Option("--off", help="Turn recording off.")] = False,
) -> None:
    """Arm (or with --off, disarm) recording."""
    _transport(
        ctx, "transport.record", {"on": not off}, "Recording off." if off else "Recording armed."
    )


@app.command()
def tempo(
    ctx: typer.Context,
    bpm: Annotated[float, typer.Argument(min=10, max=522, help="Beats per minute (10-522).")],
) -> None:
    """Set the project tempo."""
    _transport(ctx, "transport.set_tempo", {"bpm": bpm}, f"Tempo set to {render.fmt_bpm(bpm)} BPM.")


POSITION = re.compile(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?$")


@app.command()
def goto(
    ctx: typer.Context,
    position: Annotated[
        str, typer.Argument(help="Bar, bar.beat or bar.beat.tick, e.g. 17 or 17.2")
    ],
) -> None:
    """Move the song position (switches FL to song mode)."""
    opts = _opts(ctx)
    m = POSITION.match(position.strip())
    if not m or int(m.group(1)) < 1:
        _fail(
            opts, "bad_args", f"'{position}' isn't a position.", "Try `fruity goto 17` or `17.2`."
        )
        return
    bar, beat, tick = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 0)
    where = f"bar {bar}" + (f", beat {beat}" if m.group(2) else "")
    _transport(
        ctx,
        "transport.set_position",
        {"bar": bar, "beat": beat, "tick": tick},
        f"Jumped to {where}.",
    )


def _transport(ctx: typer.Context, op: str, args: dict[str, Any], message: str) -> None:
    opts = _opts(ctx)

    def action(client: Any) -> dict[str, Any]:
        result = client.call(op, args)
        state = client.get_state()
        return {
            "op": op,
            "result": result,
            "state": state,
            "_message": message,
            "_line": _state_line(client, opts),
        }

    _with_bridge(opts, _strip_private(opts, action))


def _strip_private(
    opts: Opts, action: Callable[[Any], dict[str, Any]]
) -> Callable[[Any], dict[str, Any]]:
    """In --json mode, drop the human-only `_message` / `_line` keys."""
    if not opts.json:
        return action

    def wrapped(client: Any) -> dict[str, Any]:
        return {k: v for k, v in action(client).items() if not k.startswith("_")}

    return wrapped


# ── doctor & setup ────────────────────────────────────────────────────────


def _print_checks(checks: list[Any]) -> None:
    out = _console()
    for c in checks:
        kind = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "skip"}[c.status.value]
        out.print(render.result(kind, f"{c.title}: {c.detail}"))
        if c.fix and c.status.value in ("fail", "warn"):
            out.print(render.hint(c.fix))


def _doctor(opts: Opts, fl_dir: Path | None) -> bool:
    from fruitylang.cli.session import make_client
    from fruitylang.setup.doctor import CheckStatus, run_checks

    checks = run_checks(
        make_client=lambda: make_client(fake=opts.fake, timeout=opts.timeout),
        fake=opts.fake,
        fl_dir=fl_dir,
    )
    healthy = all(c.status is not CheckStatus.FAIL for c in checks)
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
) -> None:
    """Install the FruityLang script into FL Studio, then check the link."""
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
    if not opts.json:
        out = _console()
        for r in results:
            line = f"{r.name} {r.action} in {r.path.parent}"
            if r.backup:
                line += f" (old copy saved to {r.backup})"
            out.print(render.result("ok", line))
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
            }
        )
    deadline = time.monotonic() + max(wait, 0)
    while True:
        healthy = _doctor(opts, found)
        if healthy or time.monotonic() >= deadline:
            break
        time.sleep(2)
    if not healthy:
        raise typer.Exit(1)


def main() -> None:
    from fruitylang.cli.theme import choose_glyphs

    choose_glyphs(getattr(sys.stdout, "encoding", None))
    app()


if __name__ == "__main__":
    main()
