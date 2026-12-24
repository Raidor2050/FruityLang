"""Studio commands: whole songs, keys, sounds, plugins, export and plain language."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Annotated, Any

import typer

from fruitylang.cli import fast

Args = Annotated[list[str] | None, typer.Argument()]


def _run(ctx: typer.Context, method: str, params: dict[str, Any], *, wait: float = 60) -> Any:
    from fruitylang.cli import app, remote

    o = app._opts(ctx)  # pyright: ignore[reportPrivateUsage]
    try:
        out = remote.call(method, params, fake=o.fake, timeout=wait)
    except remote.RpcError as e:
        app._fail(o, e.code, e.message, e.hint)  # pyright: ignore[reportPrivateUsage]
        raise typer.Exit(1) from None
    if o.json:
        typer.echo(json.dumps({"ok": True, **out}))
        raise typer.Exit(0)
    return out


def _out(ctx: typer.Context, text: str) -> None:
    fast.Out().result("ok", text)


def ask(
    ctx: typer.Context,
    words: Annotated[list[str], typer.Argument(help="What you want, in your own words.")],
    deep: Annotated[bool, typer.Option("--deep", help="Think longer.")] = False,
) -> None:
    """Say it in plain language: `fruity ask make the drums punchier`."""
    args = {"prompt": " ".join(words), "model": "deep" if deep else "fast"}
    turn = _run(ctx, "assistant.ask", args)
    while "text" not in turn:
        time.sleep(0.4)
        turn = _run(ctx, "assistant.result", {"turn": turn["turn"]})
    _out(ctx, str(turn["text"]))


def new(
    ctx: typer.Context,
    genre: Annotated[str | None, typer.Argument(help="See `fruity genres`.")] = None,
    key: Annotated[str | None, typer.Option(help="e.g. 'F# minor'")] = None,
    tempo: Annotated[float | None, typer.Option()] = None,
    chords: Annotated[str | None, typer.Option(help="e.g. 'Am F C G', one per bar")] = None,
    name: Annotated[str | None, typer.Option()] = None,
    song: Annotated[str | None, typer.Option(help="One of the genre's songs, by name.")] = None,
) -> None:
    """Start a song, blank or in a genre: `fruity new trance --key "A minor"`."""
    params = {"genre": genre, "key": key, "tempo": tempo, "name": name, "score": song,
              "chords": chords.split() if chords else None}  # fmt: skip
    r = _run(ctx, "project.new", {k: v for k, v in params.items() if v})
    _out(ctx, f"{r['name']}, {r['length']} bars. `fruity open` puts it in FL")


def genres(ctx: typer.Context) -> None:
    """The genres `fruity new` can build."""
    for g in _run(ctx, "templates", {})["genres"]:
        typer.echo(f"  {g['id']:<12} {g['tempo']:>5} BPM  {g['about']}")
        for s in g.get("songs", []):
            typer.echo(f"  {'':<12} {s['tempo']:>5} BPM  {s['name']}: {s['about']}")


def open_(
    ctx: typer.Context,
    path: Annotated[str | None, typer.Argument(help="A kept song or .flp to read first.")] = None,
) -> None:
    """Open the song in FL Studio as a real project."""
    if path:
        full = str(Path(path).resolve()) if Path(path).exists() else path
        _run(ctx, "project.load", {"path": full})
    r = _run(ctx, "project.open", {}, wait=90)
    _out(ctx, f"{r['text']}: {r['path']}")


def sync(
    ctx: typer.Context,
    check: Annotated[bool, typer.Option("--check", help="Only say if they are in step.")] = False,
) -> None:
    """Bring FL Studio in step with FruityLang: `fruity sync`, or just ask with --check."""
    now = _run(ctx, "project.state", {})["sync"]
    if not check and now["is"] != "synced":
        r = _run(ctx, "project.open", {}, wait=90)
        if not r["opened"]:
            fast.Out().result("warn", str(r["text"]))
            raise typer.Exit(1)
        now = _run(ctx, "project.state", {})["sync"]
    fast.Out().result("ok" if now["is"] == "synced" else "warn", str(now["text"]))
    if now["is"] != "synced":
        raise typer.Exit(1)


def export(
    ctx: typer.Context,
    formats: Annotated[
        list[str] | None, typer.Argument(help="mp3, wav, ogg, flac, mid, flp")
    ] = None,
    close: Annotated[bool, typer.Option("--close", help="Let FL close while it renders.")] = False,
    loud: Annotated[str, typer.Option(help="mix, stream (-14 LUFS) or loud (-9 LUFS)")] = "mix",
    quality: Annotated[str, typer.Option(help="cd, video (48 kHz) or studio (96 kHz)")] = "cd",
) -> None:
    """Render the song: `fruity export mp3 wav --loud stream --quality studio`."""
    job = {"formats": formats or ["mp3"], "close": close, "loud": loud, "quality": quality}
    r = _run(ctx, "project.export", job)
    if r.get("confirm"):
        fast.Out().result("warn", f"{r['text']} Add --close")
        raise typer.Exit(1)
    while (state := _run(ctx, "project.state", {}))["busy"]:
        time.sleep(0.5)
    last: dict[str, Any] = state.get("last") or {}
    if last.get("phase") == "error":
        fast.Out().result("fail", str(last.get("text")))
        raise typer.Exit(1)
    for f in last.get("files", []):
        _out(ctx, f)


def songs(ctx: typer.Context) -> None:
    """Songs you can open: saved ones, ones put aside unsaved and FL's recent projects."""
    r = _run(ctx, "project.list", {})
    for s in (*r["songs"], *r["kept"], *r["projects"]):
        typer.echo(f"  {s['name']:<36} {s['path']}")


def key(
    ctx: typer.Context,
    to: Annotated[str, typer.Argument(help="'F# minor', +2, -3, relative or original")],
) -> None:
    """Move the song to another key, drums untouched: `fruity key relative`."""
    r = _run(ctx, "song.key", {"to": to})
    _out(ctx, f"Now in {r['key']}. The original is {r['original']}")


def pitch(ctx: typer.Context, channel: int, semitones: int) -> None:
    """Re-pitch channel N's sample, same length: `fruity pitch 4 -- -2`."""
    _run(ctx, "song.pitch", {"index": channel - 1, "semitones": semitones})
    _out(ctx, f"Channel {channel} is {semitones:+d} semitones from the recording")


def find(ctx: typer.Context, words: list[str]) -> None:
    """Look for a song's MIDI or audio on this PC: `fruity find hey jude`."""
    files = _run(ctx, "song.find", {"query": " ".join(words)})["files"]
    for f in files:
        typer.echo(f"  {f['kind']:<6} {f['path']}")
    if not files:
        typer.echo("  Nothing here by that name")


def notes(ctx: typer.Context, path: Path) -> None:
    """Turn a MIDI file or a recording into an editable song: `fruity notes song.mp3`."""
    r = _run(ctx, "song.import", {"path": str(path.resolve())}, wait=180)
    if "chords" in r:
        _out(ctx, f"{r['name']}: {r['tempo']:g} BPM, {r['key']}, {r['bars']} bars")
        typer.echo("  " + " ".join(r["chords"][:16]))
    else:
        _out(ctx, f"Placed {', '.join(r['parts'])}")


def plugins(
    ctx: typer.Context,
    words: Args = None,
    kind: Annotated[str | None, typer.Option(help="effect or instrument")] = None,
) -> None:
    """Search every effect and synth FL has: `fruity plugins reverb hall`."""
    params = {"query": " ".join(words or []), "kind": kind, "limit": 40}
    for p in _run(ctx, "plugins.search", params)["plugins"]:
        typer.echo(f"  {p['kind']:<11} {p['name']}")


def params(
    ctx: typer.Context,
    index: Annotated[int, typer.Argument(help="Mixer insert, or channel with --synth")],
    slot: Annotated[int, typer.Argument(help="Effect slot 1-10")] = 1,
    find: Annotated[str, typer.Option(help="Only controls with this in their name")] = "",
    synth: Annotated[bool, typer.Option("--synth", help="A channel's synth")] = False,
    set_: Annotated[str | None, typer.Option("--set", help="param=value, value 0-1")] = None,
) -> None:
    """Read or turn a plugin's knobs: `fruity params 3 1 --find mix --set 12=0.4`."""
    at = {"index": index - 1 if synth else index, "slot": -1 if synth else slot - 1}
    if set_:
        n, _, v = set_.partition("=")
        _run(ctx, "plugins.set", {**at, "param": int(n), "value": float(v)})
    r = _run(ctx, "plugins.params", {**at, "find": find})
    typer.echo(f"  {r['plugin']}")
    for p in r["params"]:
        typer.echo(f"  {p['param']:>5}  {p['value']:.3f}  {p['name']}  {p['text']}")


def edit(
    ctx: typer.Context,
    edits: Annotated[str, typer.Argument(help="JSON list of edits, or @file.json")],
) -> None:
    """Any Studio edit: `fruity edit '[{"do":"effect","insert":1,"effect":"reverb"}]'`."""
    text = Path(edits[1:]).read_text(encoding="utf-8") if edits.startswith("@") else edits
    try:
        todo = json.loads(text)
    except ValueError as e:
        raise typer.BadParameter(f"that isn't JSON: {e}") from None
    r = _run(ctx, "studio.edit", {"edits": todo if isinstance(todo, list) else [todo]})
    _out(ctx, json.dumps(r["changed"]))


def sounds(ctx: typer.Context, words: list[str]) -> None:
    """Search samples, the free pools included: `fruity sounds vinyl kick`."""
    q = {"query": " ".join(words), "limit": 40}
    for s in _run(ctx, "library.search", q)["sounds"]:
        typer.echo(f"  {s['name']:<32} {s['path']}")


def load(
    ctx: typer.Context,
    path: str,
    channel: Annotated[
        int | None, typer.Option("--channel", "-c", help="Swap this channel's sound instead.")
    ] = None,
) -> None:
    """Add a sound (a path from `fruity sounds`) to the channel rack, or swap a channel's."""
    _run(ctx, "library.load", {"path": path, "replace": channel})
    _out(ctx, "Added" if channel is None else f"Channel {channel} has a new sound")


def register(app: typer.Typer) -> None:
    for fn in (ask, new, genres, export, songs, key, pitch, find, notes, plugins, params, edit,
               sounds, load, sync):  # fmt: skip
        app.command()(fn)
    app.command("open")(open_)
