"""`fruity`: the fast path (decision D8). Stdlib only, so it starts in ~170 ms.

Hot commands are handled here and sent to the daemon. Anything else (help,
doctor, setup, version...) loads the Typer app in ``cli/app.py``. Both share
the ``cmd_*`` functions below, so each command has one implementation.
"""

from __future__ import annotations

import json
import os
import sys
from typing import TYPE_CHECKING, Any

from fruitylang.cli import remote
from fruitylang.cli.ansi import Out
from fruitylang.cli.tokens import GLYPH, choose_glyphs

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

# Start-up time matters here (<200 ms target): no dataclasses, pathlib or typing
# at runtime. Each stdlib import costs a few ms on Windows.

ENV_FAKE = "FRUITY_FAKE"


class Opts:
    def __init__(self, json: bool = False, fake: bool = False, timeout: float = 2.0) -> None:
        self.json = json
        self.fake = fake
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"Opts(json={self.json}, fake={self.fake}, timeout={self.timeout})"


class Exit(Exception):
    def __init__(self, code: int = 0) -> None:
        super().__init__(code)
        self.code = code


class Usage(Exception):
    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


def fake_from_env() -> bool:
    return os.environ.get(ENV_FAKE, "").lower() in {"1", "true", "yes"}


# ── output helpers ────────────────────────────────────────────────────────


def emit_json(data: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(data) + "\n")  # ASCII-escaped: safe on any console code page
    sys.stdout.flush()


def fmt_bpm(bpm: float) -> str:
    return f"{bpm:.0f}" if abs(bpm - round(bpm)) < 0.0005 else f"{bpm:.3f}".rstrip("0")


def bar_beat(ticks: int, ppq: int, beats_per_bar: int = 4) -> str:
    """Absolute ticks -> "17.2" (bar.beat, both 1-based)."""
    beats = ticks // max(ppq, 1)
    return f"{beats // beats_per_bar + 1}.{beats % beats_per_bar + 1}"


def status_line(out: Out, status: dict[str, Any]) -> None:
    """`● linked · API 33 · 140 BPM · bar 17.2 · playing`."""
    if status.get("fl_running") is False:
        out.line(
            ("○ ", "faint"),
            ("FL Studio isn't running", "text"),
            (f" {GLYPH['sep']} FruityLang links up when it starts", "faint"),
        )
        return
    state: dict[str, Any] = status.get("state") or {}
    recording = bool(state.get("recording"))
    link = str(status.get("link", "down"))
    dot = "rec" if recording else ("live" if link == "linked" else "faint")
    parts: list[tuple[str, str] | str] = [
        (GLYPH["dot"] + " ", dot),
        (link + (" (FakeFL)" if status.get("fake") else ""), "text"),
    ]
    bits: list[str] = []
    if status.get("api") is not None:
        bits.append(f"API {status['api']}")
    if state:
        bits.append(f"{fmt_bpm(float(state.get('tempo', 0)))} BPM")
        bits.append(f"bar {bar_beat(int(state.get('ticks', 0)), int(state.get('ppq', 96)))}")
        bits.append(
            "recording" if recording else ("playing" if state.get("playing") else "stopped")
        )
    for b in bits:
        parts += [(f" {GLYPH['sep']} ", "faint"), (b, "text")]
    out.line(*parts)


def fail(
    o: Opts,
    code: str,
    message: str,
    hint: str | None,
    *,
    kind: str = "fail",
    extra: dict[str, Any] | None = None,
) -> None:
    if o.json:
        emit_json(
            {
                "ok": False,
                "error": {"code": code, "message": message, "hint": hint, **(extra or {})},
            }
        )
    else:
        out = Out()
        errors = (extra or {}).get("errors")
        if code == "dsl_error" and errors:
            for e in errors:
                out.result("fail", e.get("rendered") or e.get("message", ""))
        else:
            out.result(kind, message)
            if hint:
                out.hint(hint)
    raise Exit(1)


def rpc(o: Opts, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        return remote.call(method, params, fake=o.fake)
    except remote.RpcError as e:
        kind = "warn" if e.code in ("unsupported", "nothing_to_undo") else "fail"
        fail(o, e.code, e.message, e.hint, kind=kind, extra=e.data)
        raise AssertionError("unreachable") from None


# ── commands (shared with the Typer app) ──────────────────────────────────


def cmd_status(o: Opts) -> None:
    status = rpc(o, "status")
    if o.json:
        emit_json({"ok": True, **status})
    else:
        status_line(Out(), status)


def cmd_op(o: Opts, op: str, args: dict[str, Any], message: str | None = None) -> None:
    reply = rpc(o, "op", {"op": op, "args": args})
    if o.json:
        emit_json({"ok": True, **reply})
        return
    out = Out()
    if message is None:
        message = _default_message(op, reply)
    elif reply.get("changed") == 0 and "entry" in reply and _has_target(op, args):
        message += " (already set)"
    out.result("ok", message)
    if reply.get("state") and op.startswith("transport."):
        status_line(out, {"link": "linked", "state": reply["state"], "fake": o.fake})


def _has_target(op: str, args: dict[str, Any]) -> bool:
    """Only ops that set a value can say "already set" (play/stop/goto can't tell)."""
    return op not in ("transport.play", "transport.stop", "transport.set_position") and bool(
        set(args) - {"index", "src", "dst"}
    )


def _default_message(op: str, reply: dict[str, Any]) -> str:
    result = reply.get("result")
    if op.endswith(".list") and isinstance(result, list):
        return f"{len(result)} items"  # pyright: ignore[reportUnknownArgumentType]
    if result is None or (isinstance(result, dict) and set(result) <= {"before"}):  # pyright: ignore[reportUnknownArgumentType]
        return f"{op} done" + (" (already set)" if reply.get("changed") == 0 else "")
    return f"{op}: {json.dumps(result, ensure_ascii=False)}"


def cmd_play(o: Opts) -> None:
    cmd_op(o, "transport.play", {}, "Playing.")


def cmd_stop(o: Opts) -> None:
    cmd_op(o, "transport.stop", {}, "Stopped.")


def cmd_rec(o: Opts, off: bool = False) -> None:
    cmd_op(o, "transport.record", {"on": not off}, "Recording off." if off else "Recording armed.")
    if not off and not o.json:
        Out().hint(
            'If FL asks what to record, pick one and tick "Don\'t ask this in the future": '
            "FL can't answer FruityLang while that dialog is open."
        )


def cmd_tempo(o: Opts, bpm: float) -> None:
    if not 10 <= bpm <= 522:
        raise Usage(f"{fmt_bpm(bpm)} BPM is outside FL's 10-522.")
    cmd_op(o, "transport.set_tempo", {"bpm": bpm}, f"Tempo set to {fmt_bpm(bpm)} BPM.")


def cmd_goto(o: Opts, position: str) -> None:
    parts = position.strip().split(".")
    if not 1 <= len(parts) <= 3 or not all(p.isdigit() for p in parts) or int(parts[0]) < 1:
        raise Usage(f"'{position}' isn't a position.", "Try `fruity goto 17` or `17.2`.")
    bar, beat, tick = (int(parts[i]) if i < len(parts) else d for i, d in enumerate((1, 1, 0)))
    where = f"bar {bar}" + (f", beat {beat}" if len(parts) > 1 else "")
    cmd_op(
        o, "transport.set_position", {"bar": bar, "beat": beat, "tick": tick}, f"Jumped to {where}."
    )


def _read_script(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        raise Usage(f"Can't read {path}: {e.strerror or e}.") from None


def cmd_run(o: Opts, path: str, dry_run: bool = False, verbose: bool = False) -> None:
    text = _read_script(path)
    reply = rpc(o, "run", {"text": text, "path": path, "dry_run": dry_run})
    if o.json:
        emit_json({"ok": True, **reply})
        return
    out = Out()
    where = {"fake": "FakeFL", "live": "FL", "offline": "FakeFL's demo project (FL not linked)"}
    out.line(
        (reply.get("plan", "Plan"), "accent"),
        (f"  {GLYPH['sep']} {len(reply.get('steps', []))} steps", "muted"),
        (f"  {GLYPH['sep']} bound to {where.get(reply.get('bound_to', ''), '?')}", "faint"),
    )
    lines: list[str] = reply.get("summary", [])
    for i, text_line in enumerate(lines):
        branch = "└ " if i == len(lines) - 1 else "├ "
        style = "faint" if text_line.startswith("Pending") else "text"
        out.line(("  " + (branch if GLYPH["ok"] == "✓" else "- "), "faint"), (text_line, style))
    if verbose:
        for n, s in enumerate(reply.get("steps", []), 1):
            out.line((f"    {n:>3}. ", "faint"), (s["text"], "muted"))
    for w in reply.get("warnings", []):
        out.result("warn", w)
    if dry_run:
        out.result("skip", "Dry run: nothing was sent to FL.")
        out.hint(f"Run `fruity run {path}` to apply it.")
        return
    changed = reply.get("changed", 0)
    out.result(
        "ok", f"Ran {reply.get('ran', 0)} steps ({changed} changed) in {reply.get('ms', 0)} ms."
    )
    for note in reply.get("undo_notes", []):
        out.hint(f"Undo note: {note}.")
    out.hint("`fruity undo` reverts it.")


def cmd_check(o: Opts, path: str) -> None:
    reply = rpc(o, "check", {"text": _read_script(path), "path": path})
    if o.json:
        emit_json({"ok": reply.get("ok", False), **reply})
        if not reply.get("ok"):
            raise Exit(1)
        return
    out = Out()
    for e in reply.get("errors", []):
        out.result("fail", e["rendered"])
    for w in reply.get("warnings", []):
        out.result("warn", w["rendered"])
    if reply.get("ok"):
        against = f"FL API {reply['api']}" if reply.get("api") else "the capability table"
        out.result(
            "ok",
            f"{path}: no errors ({len(reply.get('warnings', []))} warnings), "
            f"checked against {against}.",
        )
    else:
        raise Exit(1)


def cmd_fmt(o: Opts, paths: Sequence[str], check: bool = False) -> None:
    from fruitylang.dsl.fmt import fmt
    from fruitylang.dsl.parser import DslError

    out = Out()
    changed: list[str] = []
    for path in paths:
        text = _read_script(path)
        try:
            formatted = fmt(text, path)
        except DslError as e:
            fail(o, "dsl_error", e.message, e.hint, extra={"errors": [e.as_dict()]})
            return
        if formatted != text:
            changed.append(path)
            if not check:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(formatted)
    if o.json:
        emit_json({"ok": not (check and changed), "changed": changed, "check": check})
    elif changed:
        verb = "would reformat" if check else "reformatted"
        for path in changed:
            out.result("warn" if check else "ok", f"{verb} {path}")
    else:
        out.result("ok", f"{len(paths)} file(s) already formatted.")
    if check and changed:
        raise Exit(1)


def cmd_undo(o: Opts) -> None:
    reply = rpc(o, "undo")
    if o.json:
        emit_json({"ok": True, **reply})
        return
    out = Out()
    how = {
        "used": "FL's undo",
        "skipped": "FruityLang's undo steps",
        "moved": "FruityLang's undo steps",
    }[reply.get("fl_undo", "skipped")]
    fixed = reply.get("compensated", 0)
    extra = (
        f", then fixed {fixed} value(s) FL's undo missed"
        if fixed and reply.get("fl_undo") == "used"
        else ""
    )
    out.result("ok", f"Undid “{reply['undone']['name']}” with {how}{extra}.")
    for note in reply.get("notes", []):
        out.hint(note[0].upper() + note[1:] + ".")


def cmd_history(o: Opts, limit: int = 15) -> None:
    import time

    reply = rpc(o, "history", {"limit": limit})
    if o.json:
        emit_json({"ok": True, **reply})
        return
    out = Out()
    entries = reply.get("entries", [])
    if not entries:
        out.result("skip", "No history yet.")
        return
    marks = {"done": ("ok", "live"), "undone": ("skip", "faint"), "failed": ("fail", "fail")}
    for e in entries:
        glyph, style = marks.get(e["status"], ("skip", "faint"))
        when = time.strftime("%H:%M", time.localtime(e["created"]))
        out.line(
            (f"{e['id']:>4} ", "faint"),
            (GLYPH[glyph] + " ", style),
            (f"{when}  ", "muted"),
            (e["name"], "text" if e["status"] == "done" else "faint"),
            (f"  {GLYPH['sep']} {e['steps']} steps {GLYPH['sep']} {e['status']}", "faint"),
        )


def cmd_ops(o: Opts) -> None:
    reply = rpc(o, "ops")
    if o.json:
        emit_json({"ok": True, **reply})
        return
    out = Out()
    for op in reply["ops"]:
        out.line(
            (f"{op['op']:<32}", "text" if op["write"] else "muted"),
            (f"API {op['min_api']:<3} ", "faint"),
            (f"undo: {op['undo']:<14}", "faint"),
            (" ".join(op["args"]), "muted"),
        )


def cmd_daemon(o: Opts, action: str) -> None:
    out = Out()
    if action == "status":
        info = remote.daemon_info(fake=o.fake)
        if o.json:
            emit_json({"ok": True, "running": info is not None, "daemon": info})
        elif info:
            out.result(
                "ok",
                f"fruityd {info.get('version')} running "
                f"(pid {info.get('pid')}, port {info.get('port')}).",
            )
        else:
            out.result("skip", "fruityd isn't running. Any command starts it.")
    elif action == "stop":
        stopped = remote.stop_daemon(fake=o.fake)
        if o.json:
            emit_json({"ok": True, "stopped": stopped})
        else:
            out.result(
                "ok" if stopped else "skip",
                "Stopped fruityd." if stopped else "fruityd wasn't running.",
            )
    elif action == "start":
        card = remote.ensure_daemon(fake=o.fake)
        if o.json:
            emit_json({"ok": True, "daemon": {k: v for k, v in card.items() if k != "token"}})
        else:
            out.result("ok", f"fruityd running (pid {card.get('pid')}, port {card.get('port')}).")
    else:
        raise Usage(f"unknown daemon action '{action}'", "Use `fruity daemon status|start|stop`.")


# ── mixer & channel shorthands ────────────────────────────────────────────


def _db(text: str) -> float:
    t = text.lower().removesuffix("db")
    try:
        return float(t)
    except ValueError:
        raise Usage(f"'{text}' isn't a level.", "Try `-6db`.") from None


def _number(text: str, what: str) -> float:
    try:
        return float(text.rstrip("%"))
    except ValueError:
        raise Usage(f"'{text}' isn't a {what}.") from None


def _color(text: str) -> int:
    from fruitylang.palette import ROLE_COLORS, parse_color

    c = parse_color(text)
    if c is None:
        raise Usage(f"unknown colour '{text}'", "Use " + ", ".join(ROLE_COLORS) + " or #RRGGBB.")
    return c


def mixer_action(index: int, action: str, value: str | None) -> tuple[str, dict[str, Any], str]:
    a = action.lower()
    need = {
        "vol",
        "volume",
        "pan",
        "name",
        "rename",
        "color",
        "colour",
        "route",
        "unroute",
        "width",
    }
    if a in need and value is None:
        raise Usage(f"`{action}` needs a value.", f"e.g. `fruity mixer {index} {action} ...`")
    v = value or ""
    where = "Master" if index == 0 else f"Insert {index}"
    table: dict[str, Callable[[], tuple[str, dict[str, Any], str]]] = {
        "vol": lambda: (
            "mixer.set_volume",
            {"index": index, "db": _db(v)},
            f"{where} at {_db(v):+g} dB.",
        ),
        "pan": lambda: (
            "mixer.set_pan",
            {"index": index, "pan": _number(v, "pan") / 100},
            f"{where} panned {_number(v, 'pan'):+g}.",
        ),
        "mute": lambda: ("mixer.mute", {"index": index, "on": True}, f"{where} muted."),
        "unmute": lambda: ("mixer.mute", {"index": index, "on": False}, f"{where} unmuted."),
        "solo": lambda: ("mixer.solo", {"index": index, "on": True}, f"{where} soloed."),
        "unsolo": lambda: ("mixer.solo", {"index": index, "on": False}, f"{where} unsoloed."),
        "arm": lambda: ("mixer.arm", {"index": index, "on": True}, f"{where} armed."),
        "disarm": lambda: ("mixer.arm", {"index": index, "on": False}, f"{where} disarmed."),
        "name": lambda: ("mixer.set_name", {"index": index, "name": v}, f"{where} named “{v}”."),
        "color": lambda: (
            "mixer.set_color",
            {"index": index, "color": _color(v)},
            f"{where} coloured {v}.",
        ),
        "route": lambda: (
            "mixer.route",
            {"src": index, "dst": int(_number(v, "insert"))},
            f"{where} routed to {int(_number(v, 'insert'))}.",
        ),
        "unroute": lambda: (
            "mixer.route",
            {"src": index, "dst": int(_number(v, "insert")), "on": False},
            f"{where} unrouted from {v}.",
        ),
        "mono": lambda: (
            "mixer.set_stereo_sep",
            {"index": index, "sep": -1.0},
            f"{where} is mono.",
        ),
        "width": lambda: (
            "mixer.set_stereo_sep",
            {"index": index, "sep": _number(v, "width") / 100},
            f"{where} stereo separation {_number(v, 'width'):+g}%.",
        ),
    }
    table["volume"], table["rename"], table["colour"] = table["vol"], table["name"], table["color"]
    if a not in table:
        raise Usage(
            f"unknown mixer action '{action}'",
            "Try vol, pan, mute, solo, name, color, route, mono, width, arm.",
        )
    return table[a]()


def channel_action(sel: str, action: str, value: str | None) -> tuple[str, dict[str, Any], str]:
    a = action.lower()
    v = value or ""
    if (
        a in {"color", "colour", "rename", "name", "vol", "volume", "pan", "route", "note"}
        and value is None
    ):
        raise Usage(f"`{action}` needs a value.")
    table: dict[str, Callable[[], tuple[str, dict[str, Any], str]]] = {
        "color": lambda: (
            "channels.set_color",
            {"index": sel, "color": _color(v)},
            f"{sel} coloured {v}.",
        ),
        "rename": lambda: ("channels.set_name", {"index": sel, "name": v}, f"{sel} renamed “{v}”."),
        "mute": lambda: ("channels.mute", {"index": sel, "on": True}, f"{sel} muted."),
        "unmute": lambda: ("channels.mute", {"index": sel, "on": False}, f"{sel} unmuted."),
        "solo": lambda: ("channels.solo", {"index": sel, "on": True}, f"{sel} soloed."),
        "unsolo": lambda: ("channels.solo", {"index": sel, "on": False}, f"{sel} unsoloed."),
        "vol": lambda: (
            "channels.set_volume",
            {"index": sel, "value": _number(v, "volume") / 100},
            f"{sel} at {_number(v, 'volume'):g}%.",
        ),
        "pan": lambda: (
            "channels.set_pan",
            {"index": sel, "pan": _number(v, "pan") / 100},
            f"{sel} panned {_number(v, 'pan'):+g}.",
        ),
        "route": lambda: (
            "channels.route_to_mixer",
            {"index": sel, "mixer": int(_number(v, "insert"))},
            f"{sel} routed to insert {v}.",
        ),
        "select": lambda: ("channels.select", {"index": sel}, f"{sel} selected."),
        "note": lambda: (
            "channels.trigger_note",
            {"index": sel, "note": int(_number(v, "note"))},
            f"Played note {v} on {sel}.",
        ),
    }
    table["colour"], table["name"], table["volume"] = table["color"], table["rename"], table["vol"]
    if a not in table:
        raise Usage(
            f"unknown channel action '{action}'",
            "Try color, rename, mute, solo, vol, pan, route, select, note.",
        )
    return table[a]()


def cmd_mixer(o: Opts, index: int, action: str, value: str | None) -> None:
    op, args, message = mixer_action(index, action, value)
    cmd_op(o, op, args, message)


def cmd_ch(o: Opts, sel: str | None, action: str | None, value: str | None) -> None:
    if sel is None:
        reply = rpc(o, "op", {"op": "channels.list", "args": {}})
        if o.json:
            emit_json({"ok": True, **reply})
            return
        out = Out()
        for c in reply.get("result", []):
            target = "Master" if c["mixer"] == 0 else f"insert {c['mixer']}"
            out.line(
                (f"{c['index'] + 1:>3}  ", "faint"),
                (f"{c['name']:<20}", "text"),
                (f"#{c['color']:06X}  {target}", "muted"),
            )
        return
    if action is None:
        raise Usage("What should happen to that channel?", "e.g. `fruity ch kick color tangerine`.")
    op, args, message = channel_action(sel, action, value)
    cmd_op(o, op, args, message)


def parse_kv(pairs: Sequence[str]) -> dict[str, Any]:
    args: dict[str, Any] = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        if not sep:
            raise Usage(
                f"'{pair}' isn't key=value.", "e.g. `fruity op mixer.set_pan index=3 pan=-0.2`"
            )
        try:
            args[key] = json.loads(raw)
        except ValueError:
            args[key] = raw
    return args


# ── argv parsing for the hot path ─────────────────────────────────────────

HOT = frozenset(
    {"version", "status", "play", "stop", "rec", "tempo", "goto", "run", "check", "fmt", "undo",
     "history", "op", "ops", "mixer", "ch", "daemon"}
)  # fmt: skip


def split_globals(argv: list[str]) -> tuple[Opts, list[str]]:
    o = Opts(fake=fake_from_env())
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            o.json = True
        elif a == "--fake":
            o.fake = True
        elif a == "--timeout" and i + 1 < len(argv):
            o.timeout = float(argv[i + 1])
            i += 1
        elif a.startswith("--timeout="):
            o.timeout = float(a.split("=", 1)[1])
        else:
            rest.append(a)
        i += 1
    return o, rest


def _flag(args: list[str], *names: str) -> bool:
    found = any(n in args for n in names)
    for n in names:
        while n in args:
            args.remove(n)
    return found


def dispatch(o: Opts, args: list[str]) -> None:
    cmd, rest = args[0], args[1:]
    if cmd in ("version", "play", "stop", "status", "undo", "ops") and rest:
        raise Usage(f"`{cmd}` takes no arguments.")
    match cmd:
        case "version":
            from fruitylang import __version__

            print(__version__)
        case "status":
            cmd_status(o)
        case "play":
            cmd_play(o)
        case "stop":
            cmd_stop(o)
        case "rec":
            cmd_rec(o, off=_flag(rest, "--off", "off"))
        case "tempo":
            if len(rest) != 1:
                raise Usage("Which tempo?", "e.g. `fruity tempo 128`.")
            cmd_tempo(o, _number(rest[0], "tempo"))
        case "goto":
            if len(rest) != 1:
                raise Usage("Where to?", "e.g. `fruity goto 17` or `17.2`.")
            cmd_goto(o, rest[0])
        case "run":
            dry, verbose = _flag(rest, "--dry-run", "-n"), _flag(rest, "--verbose", "-v")
            if len(rest) != 1:
                raise Usage(
                    "Which script?", "e.g. `fruity run examples/trap-starter.fruity --dry-run`."
                )
            cmd_run(o, rest[0], dry_run=dry, verbose=verbose)
        case "check":
            if len(rest) != 1:
                raise Usage("Which script?", "e.g. `fruity check song.fruity`.")
            cmd_check(o, rest[0])
        case "fmt":
            check = _flag(rest, "--check")
            if not rest:
                raise Usage("Which files?", "e.g. `fruity fmt song.fruity`.")
            cmd_fmt(o, rest, check=check)
        case "undo":
            cmd_undo(o)
        case "history":
            cmd_history(o, int(rest[0]) if rest and rest[0].isdigit() else 15)
        case "ops":
            cmd_ops(o)
        case "op":
            if not rest:
                raise Usage("Which op?", "`fruity ops` lists them.")
            cmd_op(o, rest[0], parse_kv(rest[1:]))
        case "mixer":
            if len(rest) < 2 or not rest[0].isdigit():
                raise Usage("Which insert, and what?", "e.g. `fruity mixer 3 vol -6db`.")
            cmd_mixer(o, int(rest[0]), rest[1], " ".join(rest[2:]) or None)
        case "ch":
            cmd_ch(
                o,
                rest[0] if rest else None,
                rest[1] if len(rest) > 1 else None,
                " ".join(rest[2:]) or None,
            )
        case "daemon":
            cmd_daemon(o, rest[0] if rest else "status")
        case _:
            raise AssertionError(cmd)


def wants_slow_path(args: list[str]) -> bool:
    return not args or args[0] not in HOT or any(a in ("--help", "-h") for a in args)


def run(argv: list[str]) -> int:
    o, args = split_globals(argv)
    try:
        dispatch(o, args)
    except Usage as e:
        try:
            fail(o, "usage", e.message, e.hint)
        except Exit as x:
            return x.code
    except Exit as e:
        return e.code
    except KeyboardInterrupt:
        return 130
    return 0


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    choose_glyphs(getattr(sys.stdout, "encoding", None))
    if wants_slow_path(split_globals(args)[1]):
        from fruitylang.cli.app import main as slow_main

        slow_main(args)
        return
    sys.exit(run(args))


if __name__ == "__main__":
    main()
