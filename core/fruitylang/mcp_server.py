"""FruityLang as an MCP server (stdio), so a Claude session can work on the open FL project.

Run: ``fruity mcp`` (or ``FruityLang.exe mcp``). Register with Claude Code:
``claude mcp add fruitylang -- fruity mcp``. Every tool goes through fruityd, so writes are
journaled and ``fl_undo`` reverts them, exactly like the CLI. Stdlib only: newline-delimited
JSON-RPC 2.0 on stdin/stdout, as MCP's stdio transport specifies.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Callable
from typing import Any

from fruitylang import __version__

PROTOCOL = "2025-06-18"
INSTRUCTIONS = """\
FruityLang makes music by itself: its own sound engine, plugins and playlist. Start with
studio_get (the song: patterns as 16-step grids per channel, clips on lanes in bars).
Beats, melodies, arrangements, instruments, levels and effects: studio_edit changes just what you
name. studio_analyze gives the key, energy per bar, peaks and gaps. studio_play plays it.
New sounds: sounds_search, then sound_load adds one to the channel rack.
song_new starts a song from a genre; song_genre adds a genre to the open one; song_arrange changes
its arrangement; project_export makes mp3, wav, flac, ogg, mid or flp files of it.
plugins_search, plugin_params and plugin_set reach every effect and synth.
FL Studio isn't needed. project_open hands the song over to it as an FL project. The fl_ tools
control an open FL Studio 21, and only work while the user has the live link switched on in
FruityLang's settings (fl_status says "apart": true when it's off).
Say what you changed in plain words."""

Handler = Callable[[dict[str, Any]], Any]


def _fake() -> bool:
    return os.environ.get("FRUITY_MCP_FAKE") == "1"  # the simulator, for tests and demos


def _rpc(method: str, params: dict[str, Any] | None = None) -> Any:
    from fruitylang.cli import remote

    return remote.call(method, params or {}, fake=_fake())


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
        "The channel rack: index, name, colour, mixer insert, muted, volume.",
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
        "Run one FL op, e.g. op='mixer.set_volume', args={'index':3,'value':0.6}.",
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
        "studio_edit",
        "Change the song: all edits apply, or none. Bars, lanes, channels count from 0; insert 0 "
        "is "
        "the master. Each edit is one of:\n"
        "{do:'pattern', id?, name, color:'#rrggbb', bars:1-64, rows:{'<channel>':'x...x...' or "
        "[velocity per 16th]}, roll:{'<channel>':[[start, length, note or [notes], velocity]]}} "
        "start and length in 16ths, notes 60 or 'C5'. rows for drums, roll for chords, bass and "
        "melody. x=100 X=120 o=60 .=rest; short rows repeat; null clears a channel.\n"
        "{do:'clip', id?, pattern, lane, start, bars}, {do:'delete_clip', id}, {do:'clear_clips'}, "
        "{do:'delete_pattern', id}, {do:'lane', index, name, mute}, {do:'loop', on, start, bars} "
        "(on:false turns the loop off; start is the bar, bars how long), "
        "{do:'song', name, tempo, key}\n"
        "{do:'instrument', index?, sound, name, color, insert, volume:0-1, pan:-1..1, cut, "
        "mute} adds a channel (or changes channel `index`); sound is a plugin "
        "('Sytrus: Sub bass', 'FL Keys') or a sample path\n"
        "{do:'strip', insert, name, color, volume:0-1 (0.8 = 0 dB), pan:-1..1, mute, solo}\n"
        "{do:'effect', insert, slot?:0-9, effect:'Fruity Reeverb 2: Large Hall' or 'reverb', "
        "mix:0-1, on}, {do:'remove_effect', insert, slot}\n"
        "{do:'automation', id?, name, lane, start, bars, target:{on:'mixer', index, param:'volume'"
        "|'pan'|'stereo'} or {on:'channel', index, param:'volume'|'pan'|'cutoff'|'resonance'|"
        "'pitch'} or {on:'effect', index:<insert>, slot, param:<number>}, points:[[beat, "
        "value 0-1, "
        "tension -1..1]]}, {do:'delete_automation', id}\n"
        "Give a new pattern your own id to place clips of it in the same call.",
        _schema({"edits": {"type": "array", "items": OBJ}}, ["edits"]),
        lambda a: _rpc("studio.edit", {"edits": a["edits"]}),
    ),
    (
        "song_arrange",
        "Make or change the song's arrangement (a song can hold several, like FL's own). "
        "{how:'shuffle', form?, genre?, length?:'short'|'medium'|'long'} builds a different one "
        "from the patterns; {how:'new'|'copy'|'keep'}; {how:'open'|'rename'|'delete', id, name?}; "
        "with `section` {how:'move'|'repeat'|'double'|'halve'|'remove'|'rename'|'shuffle', "
        "section (from 0), to?, name?}. Try another arrangement without rebuilding clips.",
        _schema(
            {
                "how": STR,
                "id": STR,
                "name": STR,
                "form": STR,
                "genre": STR,
                "length": STR,
                "section": INT,
                "to": INT,
            },
            ["how"],
        ),
        lambda a: _rpc("studio.arrange", a),
    ),
    (
        "song_genre",
        "Turn the open song into a genre by adding what it lacks (drums, bass, chords, lead) "
        "in its own key and over its own chords. Nothing the user made is replaced. Genres as "
        "in song_new.",
        _schema({"genre": STR}, ["genre"]),
        lambda a: _rpc("studio.genre", a),
    ),
    (
        "song_mix",
        "Finish the mix of the open song: measures every part, sets its volume, adds an EQ, "
        "holds the bass steady and masters it. Takes a few seconds per part; one undo.",
        _schema({}),
        lambda _: _rpc("studio.mix"),
    ),
    (
        "song_new",
        "Start a new song (the old one is kept). genre: trap, drill, house, trance, techno, dnb, "
        "lofi, boombap, futurebass, synthwave, reggaeton, afrobeats, amapiano, garage, "
        "jersey, phonk, afrohouse, rnb, disco, dubstep, cinematic: gives sounds, beats, "
        "chords, bass, lead, mix and an arrangement: one of the genre's written songs, or "
        "the one named in score. "
        "key 'A minor', tempo and chords (names, "
        "one per bar, up to 16, e.g. ['Am','F','C','G']) override the genre's. No genre = blank.",
        _schema(
            {
                "genre": STR,
                "key": STR,
                "tempo": {"type": "number"},
                "name": STR,
                "score": STR,
                "chords": {"type": "array", "items": STR},
            }
        ),
        lambda a: _rpc("project.new", a),
    ),
    (
        "plugins_search",
        "Search the effects and synths FL has, presets included: kind 'effect' or 'instrument'. "
        "Use a result's name as `effect` or `sound` in studio_edit.",
        _schema({"query": STR, "kind": STR, "limit": INT}, ["query"]),
        lambda a: {"plugins": [p["name"] for p in _rpc("plugins.search", a)["plugins"]]},
    ),
    (
        "plugin_params",
        "The controls of a loaded plugin with their values: index = mixer insert and slot 0-9, or "
        "index = channel and slot -1 for its synth. `find` filters by name. Works on VSTs.",
        _schema({"index": INT, "slot": INT, "find": STR, "start": INT}, ["index", "slot"]),
        lambda a: _rpc("plugins.params", a),
    ),
    (
        "plugin_set",
        "Turn one control of a loaded plugin live: param from plugin_params, value 0-1.",
        _schema(
            {"index": INT, "slot": INT, "param": INT, "value": {"type": "number"}},
            ["index", "slot", "param", "value"],
        ),
        lambda a: _rpc("plugins.set", a),
    ),
    (
        "mixer_get",
        "Mixer inserts: levels and the effects in each slot.",
        _schema({}),
        lambda a: _rpc("studio.mixer"),
    ),
    (
        "project_open",
        "Open this song in FL Studio as a real project (a new .flp file): instruments, effects, "
        "playlist and automation all in place.",
        _schema({}),
        lambda a: _rpc("project.open"),
    ),
    (
        "project_export",
        "Make files of the song: formats from mp3, wav, ogg, flac, mid, flp (FL Studio's). "
        "stems=true adds an audio file for every channel; pattern is the id of one pattern to "
        "export instead of the song. loud masters it: stream (-14 LUFS) or loud (-9 LUFS), peaks "
        "under -1 dBTP; quality is cd (44.1 kHz), video (48 kHz) or studio (96 kHz float). "
        "by='fl' has FL Studio render the audio: "
        "it closes for that, so set close=true only when the user asked for it.",
        _schema(
            {
                "formats": {"type": "array", "items": STR},
                "stems": BOOL,
                "pattern": STR,
                "loud": STR,
                "quality": STR,
                "by": STR,
                "close": BOOL,
            },
            ["formats"],
        ),
        lambda a: _rpc("project.export", a),
    ),
    (
        "song_find",
        "Look on the user's PC for a song they have, by title and artist: MIDI (exact notes) and "
        "audio files.",
        _schema({"query": STR}, ["query"]),
        lambda a: _rpc("song.find", a),
    ),
    (
        "song_import",
        "Turn a file from song_find into editable notes. MIDI adds its parts as patterns and clips "
        "from bar `start`. Audio becomes a new song: tempo, key, chords, bass, lead and drums as "
        "heard (the lead is a sketch).",
        _schema({"path": STR, "start": INT, "lane": INT}, ["path"]),
        lambda a: _rpc("song.import", a),
    ),
    (
        "song_key",
        "Move the whole song to another key, drums untouched: to = 'F# minor', '+2', '-3', "
        "'relative' or 'original'. Samples are re-pitched at the same length.",
        _schema({"to": STR}, ["to"]),
        lambda a: _rpc("song.key", a),
    ),
    (
        "sound_pitch",
        "Re-pitch one channel's sample by semitones (-24 to 24) from the recording, same length.",
        _schema({"index": INT, "semitones": INT}, ["index", "semitones"]),
        lambda a: _rpc("song.pitch", a),
    ),
    (
        "studio_analyze",
        "What a producer would notice: key, energy per bar, peak levels, gaps, repetition.",
        _schema({}),
        lambda a: _rpc("studio.analyze"),
    ),
    (
        "studio_set",
        "Replace the studio arrangement (send the whole project from studio_get, edited). "
        "Pattern rows: {'<channel index>': [velocity per step]}; clips: {id, pattern, lane, "
        "start (bar, 0-based), bars}. Prefer studio_edit. "
        "The open Studio window updates live.",
        _schema({"project": OBJ}, ["project"]),
        lambda a: _rpc("studio.put", {"project": a["project"]}),
    ),
    (
        "studio_play",
        "Play the song: mode 'song' (the arrangement) or 'pattern' (one pattern id).",
        _schema({"mode": STR, "start": INT, "pattern": STR}),
        lambda a: _rpc("studio.play", a),
    ),
    ("studio_stop", "Stop playback.", _schema({}), lambda a: _rpc("studio.stop")),
    (
        "sounds_search",
        "Search the sounds: kind 'instrument' (synths), 'preset' (channel presets), 'sample'.",
        _schema({"query": STR, "kind": STR, "limit": INT}),
        lambda a: _rpc("library.search", a),
    ),
    (
        "sound_load",
        "Add a sound (path from sounds_search) to the channel rack as a new channel.",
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
        remote.ensure_daemon(fake=_fake())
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
