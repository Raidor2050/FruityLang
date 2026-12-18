"""FruityLang as an MCP server (stdio), so a Claude session can work on the open FL project.

Run: ``fruity mcp`` (or ``FruityLang.exe mcp``). Register with Claude Code:
``claude mcp add fruitylang -- fruity mcp``. Every tool goes through fruityd, so writes are
journaled and ``fl_undo`` reverts them, exactly like the CLI. Stdlib only: newline-delimited
JSON-RPC 2.0 on stdin/stdout, as MCP's stdio transport specifies.
"""

from __future__ import annotations

import contextlib
import json
import sys
from collections.abc import Callable
from typing import Any

from fruitylang import __version__

PROTOCOL = "2025-06-18"
INSTRUCTIONS = """\
FruityLang controls the FL Studio 21 project that is open right now, live.
Start with fl_status, then fl_snapshot (FL's channels, mixer, patterns) and studio_get
(FruityLang's arrangement: patterns as 16-step grids per FL channel, clips on lanes in bars).
Beats: edit studio patterns (rows keyed by FL channel index as text, velocity 0-127 per step,
16 steps per bar) and clips with studio_set, then studio_play. FL plays it live.
Project layout (tempo, names, colours, mixer routing, levels, markers): fl_run_script with
FruityLang DSL, or fl_op for one op (fl_ops lists them). Both are undoable with fl_undo.
New sounds: sounds_search, then sound_load adds the sound to FL's channel rack as a new channel.
FL can't place clips in its own playlist from scripts; the studio arrangement is the playlist.
Say what you changed in plain words."""

Handler = Callable[[dict[str, Any]], Any]


def _rpc(method: str, params: dict[str, Any] | None = None) -> Any:
    from fruitylang.cli import remote

    return remote.call(method, params or {}, fake=False)


def _schema(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or []}


STR, INT, BOOL, OBJ = (
    {"type": "string"},
    {"type": "integer"},
    {"type": "boolean"},
    {"type": "object"},
)

TOOLS: list[tuple[str, str, dict[str, Any], Handler]] = [
    ("fl_status", "Is FL linked? Tempo, position, playing.", _schema({}), lambda a: _rpc("status")),
    (
        "fl_snapshot",
        "FL's project now: channels, mixer inserts, patterns, playlist tracks.",
        _schema({}),
        lambda a: _rpc("snapshot"),
    ),
    (
        "fl_channels",
        "FL's channel rack: index, name, colour, mixer insert, muted, volume.",
        _schema({}),
        lambda a: _rpc("fl.channels"),
    ),
    (
        "fl_run_script",
        "Run a FruityLang DSL script in FL as one undo point (dry_run to only plan it). "
        "Example: 'tempo 140\\nchannel \"Kick\" color red insert 1'. Errors explain the syntax.",
        _schema({"text": STR, "dry_run": BOOL}, ["text"]),
        lambda a: _rpc("run", {"text": a["text"], "dry_run": bool(a.get("dry_run"))}),
    ),
    (
        "fl_op",
        "Run one FL op, e.g. op='mixer.set_volume', args={'index':3,'volume':0.6}.",
        _schema({"op": STR, "args": OBJ}, ["op"]),
        lambda a: _rpc("op", {"op": a["op"], "args": a.get("args") or {}}),
    ),
    (
        "fl_ops",
        "Every op FruityLang can run in FL, with its arguments.",
        _schema({}),
        lambda a: _rpc("ops"),
    ),
    ("fl_undo", "Undo the last change FruityLang made.", _schema({}), lambda a: _rpc("undo")),
    (
        "fl_history",
        "What FruityLang changed, newest first.",
        _schema({"limit": INT}),
        lambda a: _rpc("history", {"limit": int(a.get("limit", 10))}),
    ),
    (
        "studio_get",
        "FruityLang Studio's arrangement (patterns, lanes, clips, loop).",
        _schema({}),
        lambda a: _rpc("studio.get"),
    ),
    (
        "studio_set",
        "Replace the studio arrangement (send the whole project from studio_get, edited). "
        "Pattern rows: {'<FL channel index>': [velocity per step]}; clips: {id, pattern, lane, "
        "start (bar, 0-based), bars}. The open Studio window and FL (if playing) update live.",
        _schema({"project": OBJ}, ["project"]),
        lambda a: _rpc("studio.put", {"project": a["project"]}),
    ),
    (
        "studio_play",
        "Play in FL: mode 'song' (the arrangement) or 'pattern' (one pattern id).",
        _schema({"mode": STR, "start": INT, "pattern": STR}),
        lambda a: _rpc("studio.play", a),
    ),
    ("studio_stop", "Stop playback.", _schema({}), lambda a: _rpc("studio.stop")),
    (
        "sounds_search",
        "Search FL's sounds: kind 'instrument' (synths), 'preset' (channel presets), 'sample'.",
        _schema({"query": STR, "kind": STR, "limit": INT}),
        lambda a: _rpc("library.search", a),
    ),
    (
        "sound_load",
        "Add a sound (path from sounds_search) to FL's channel rack as a new channel.",
        _schema({"path": STR}, ["path"]),
        lambda a: _rpc("library.load", {"path": a["path"]}),
    ),
]
BY_NAME = {name: handler for name, _d, _s, handler in TOOLS}


def _params(msg: dict[str, Any]) -> dict[str, Any]:
    p = msg.get("params")
    return p if isinstance(p, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None  # a notification
    if method == "initialize":
        result: Any = {
            "protocolVersion": _params(msg).get("protocolVersion", PROTOCOL),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fruitylang", "version": __version__},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [{"name": n, "description": d, "inputSchema": s} for n, d, s, _h in TOOLS]
        }
    elif method == "tools/call":
        params = _params(msg)
        args = params.get("arguments")
        result = call_tool(str(params.get("name")), args if isinstance(args, dict) else {})  # pyright: ignore[reportUnknownArgumentType]
    else:
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "error": {"code": -32601, "message": f"unknown method {method}"},
        }
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    from fruitylang.cli.remote import RpcError

    handler = BY_NAME.get(name)
    if handler is None:
        return {"isError": True, "content": [{"type": "text", "text": f"no tool {name}"}]}
    try:
        out = handler(args)
    except RpcError as e:
        text = f"{e.code}: {e.message}" + (f" ({e.hint})" if e.hint else "")
        return {"isError": True, "content": [{"type": "text", "text": text}]}
    except (KeyError, TypeError, ValueError) as e:
        return {"isError": True, "content": [{"type": "text", "text": f"bad arguments: {e}"}]}
    return {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}


def serve(stdin: Any = None, stdout: Any = None) -> None:
    from fruitylang.cli import remote

    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    with contextlib.suppress(remote.RpcError):  # tools report it when called
        remote.ensure_daemon(fake=False)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        reply = handle(msg) if isinstance(msg, dict) else None  # pyright: ignore[reportUnknownArgumentType]
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()
