"""FruityLang API v1: REST + a realtime WebSocket over the FL bridge.

Every route needs the daemon token (``X-Fruity-Token`` header, or ``?token=`` for the
WebSocket). See docs/api.md. The studio UI (``/studio``) is static and gets the token in the
URL fragment, which browsers never send to a server.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import secrets
import threading
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Annotated, Any, cast

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError

from fruitylang import __version__
from fruitylang.bridge.client import Unsupported
from fruitylang.daemon.engine import Engine, EngineError
from fruitylang.daemon.pages import KEEP, Pages
from fruitylang.studio import (
    assets,
    controllers,
    create,
    djbox,
    face,
    guided,
    habits,
    jam,
    knowledge,
    mainlist,
    making,
    meaning,
    mixread,
    mysounds,
    nextstep,
    orders,
    reading,
    singing,
    skins,
    speaking,
    tines,
    voices,
    wishes,
)
from fruitylang.studio.model import MAX_BARS

JsonBody = Annotated[dict[str, Any], Body()]
OptBody = Annotated[dict[str, Any] | None, Body()]

MAX_UPLOAD = 200_000_000
BACK = 5.0  # s a page has to come back before the microphone it opened is closed
WEB = Path(__file__).resolve().parent.parent / "studio" / "web"
CHANNEL_FIELDS = {
    "name": ("channels.set_name", "name"),
    "color": ("channels.set_color", "color"),
    "volume": ("channels.set_volume", "value"),
    "pan": ("channels.set_pan", "pan"),
    "mute": ("channels.mute", "on"),
    "solo": ("channels.solo", "on"),
    "insert": ("channels.route_to_mixer", "mixer"),
}


async def _upload(request: Request) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "that file is too big")
    return bytes(data)


Upload = Annotated[bytes, Depends(_upload)]


async def pass_on(
    socket: WebSocket,
    q: asyncio.Queue[dict[str, Any]],
    hear: Coroutine[Any, Any, None] | None = None,
) -> None:
    """Events to a page, for as long as it's there, and `hear` for what the page says. That it
    went is only heard by listening: with sending alone it would seem to be there until something
    happens. Only one may listen at a time, or each gets half."""

    async def pump() -> None:
        while True:
            await socket.send_json(await q.get())

    going = asyncio.create_task(pump())
    try:
        if hear is not None:
            await hear
        while (await socket.receive())["type"] != "websocket.disconnect":
            pass
    finally:
        going.cancel()


async def _play_notes(socket: WebSocket, engine: Engine) -> None:
    """{"do": "note", "index", "note", "velocity"}: keys played in the Studio, in order.
    {"do": "mouse", "id", "what", "x", "y"}: the mouse on a plugin window shown there.
    {"do": "hear", "pcm"}: what the microphone hears on the Create tab, for studio/ears.py.

    Velocity 0 lets go. What is still held when the page goes away is let go too, or a synth
    would drone on.
    """
    held: set[tuple[int, int]] = set()

    async def send(index: int, note: int, velocity: int, here: bool = False) -> None:
        with contextlib.suppress(Exception):  # FL away: the key is still shown and recorded
            await asyncio.to_thread(engine.studio.key_on, index, note, velocity, here)

    try:
        while True:
            raw: Any = await socket.receive_json()
            m = cast("dict[str, Any]", raw if isinstance(raw, dict) else {})
            if m.get("do") == "mouse":
                with contextlib.suppress(Exception):  # off the event loop: a window may be opening
                    await asyncio.to_thread(
                        engine.studio.faces.mouse,
                        int(m["id"]),
                        str(m["what"]),
                        int(m["x"]),
                        int(m["y"]),
                        int(m.get("by", 0)),
                    )
                continue
            if m.get("do") == "hear":  # the Create tab's microphone, a tenth of a second at a time
                with contextlib.suppress(Exception):
                    engine.studio.ears.sound(str(m["pcm"]))
                continue
            if m.get("do") == "midi":  # which channel a keyboard plays, and is the window in front
                with contextlib.suppress(Exception):
                    engine.studio.keyboard.away = bool(m.get("away"))
                    await asyncio.to_thread(engine.studio.keyboard.play, int(m["to"]))
                continue
            if m.get("do") == "dock":
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(engine.studio.dock.move, str(m["at"]), m["box"])
                continue
            if m.get("do") == "notes":  # a loop session: what falls on the same moment
                some = [[int(i), int(n), int(v)] for i, n, v in m["notes"]][:64]
                for i, n, v in some:
                    held.add((i, n)) if v else held.discard((i, n))
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(engine.studio.keys_on, some, bool(m.get("here")))
                continue
            if m.get("do") == "knob":  # one of our own plugins: {"at": "ch:3", "id", "v"}
                with contextlib.suppress(Exception):
                    at, knob, v = str(m["at"]), str(m["id"]), float(m["v"])
                    await asyncio.to_thread(engine.studio.turn, at, knob, v)
                continue
            if m.get("do") == "level":  # {"to": "mix:3:volume", "v"}: a fader on its way
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(engine.studio.level, str(m["to"]), float(m["v"]))
                continue
            if m.get("do") == "midi-own":  # what is linked on each keyboard, so it plays no notes
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(engine.studio.keyboard.owned, m["ports"])
                continue
            if m.get("do") == "light":  # a controller's lights: {"port", "rows": [[s, n, v]]}
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(engine.studio.keyboard.light, int(m["port"]), m["rows"])
                continue
            if m.get("do") == "try":  # a key on the plugin that is being tried
                with contextlib.suppress(Exception):
                    engine.studio.here.key(int(m["note"]) & 127, min(127, int(m["velocity"])) / 127)
                continue
            if m.get("do") != "note":
                continue
            key = (int(m["index"]), max(0, min(127, int(m["note"]))))
            velocity = max(0, min(127, int(m.get("velocity", 100))))
            held.add(key) if velocity else held.discard(key)
            await send(*key, velocity, bool(m.get("here")))
    except Exception:  # closed, or not JSON: no more keys from this page
        pass
    finally:
        left = [{"index": i, "note": n, "velocity": 0} for i, n in held]
        if left:
            threading.Thread(target=_let_go, args=(engine, left), daemon=True).start()


def _let_go(engine: Engine, notes: list[dict[str, int]]) -> None:
    for args in notes:
        with contextlib.suppress(Exception):
            engine.studio.key_on(**args)


log = logging.getLogger("fruityd")


NOT_A_NUMBER = re.compile(r"(int|float)\(\) argument must be|cannot convert float")
OF_ANOTHER_KIND = re.compile(  # a number where a list goes, a list where a name goes
    r"'\w+' object is not (iterable|a mapping|subscriptable)|unhashable type: '(list|dict)'"
)


def refuse(status: int, code: str, message: str) -> JSONResponse:
    body = {"ok": False, "error": {"code": code, "message": message}}
    return JSONResponse(body, status_code=status)


def in_words(e: Exception) -> str:
    """What was wrong with a request, as a sentence."""
    if isinstance(e, ValidationError | RequestValidationError):
        first = e.errors()[0]
        where = ".".join(str(x) for x in first["loc"] if x != "body")
        what = str(first["msg"]).removeprefix("Value error, ")
        return f"{where}: {what}" if where else f"That request doesn't fit: {what}"
    return str(e)


def build(
    engine: Engine,
    token: str,
    subscribe: Callable[[], asyncio.Queue[dict[str, Any]]],
    unsubscribe: Callable[[asyncio.Queue[dict[str, Any]]], None],
) -> APIRouter:
    def auth(x_fruity_token: str | None = Header(default=None)) -> None:
        if x_fruity_token is None or not secrets.compare_digest(x_fruity_token, token):
            raise HTTPException(401, "unauthorised")

    api = APIRouter(prefix="/api/v1", dependencies=[Depends(auth)])

    def wrap(fn: Callable[[], Any]) -> Any:
        try:
            return {"ok": True, "result": fn()}
        except EngineError as e:
            return JSONResponse({"ok": False, "error": e.as_dict()}, status_code=409)
        except (ValueError, FileNotFoundError) as e:
            return refuse(400, "bad_request", in_words(e))
        except KeyError as e:
            log.warning("api: %r was missing", e.args[:1], exc_info=True)
            return refuse(400, "bad_request", f"'{e.args[0] if e.args else '?'}' is missing")
        except (TypeError, OverflowError) as e:
            if OF_ANOTHER_KIND.match(str(e)):
                log.warning("api", exc_info=True)
                return refuse(400, "bad_request", "Something in that request is of the wrong kind")
            if not NOT_A_NUMBER.match(str(e)):
                log.exception("api")
                return refuse(500, "internal", f"FruityLang hit a bug: {type(e).__name__}: {e}")
            return refuse(400, "bad_request", "That request has something else where a number goes")
        except Exception as e:  # a bug: still answer in JSON, and keep it in the log
            log.exception("api")
            return refuse(500, "internal", f"FruityLang hit a bug: {type(e).__name__}: {e}")

    # ── link ──────────────────────────────────────────────────────────────

    @api.get("/status")
    def status() -> Any:
        return wrap(lambda: {**engine.status(), "api": "v1", "version": __version__})

    @api.get("/fl")
    def fl() -> Any:
        """FL's project as FL sees it: channels, patterns, mixer and playlist counts."""

        def read() -> dict[str, Any]:
            if engine.apart:  # FruityLang's own, then
                s = engine.studio
                return {"channels": s.channels(), "state": {"tempo": s.project.tempo or 130.0}}
            return {
                "channels": engine.raw("channels.list", {}),
                "state": engine.raw("transport.get_state", {}),
            }

        return wrap(read)

    @api.post("/op")
    def op(body: JsonBody) -> Any:
        """Any FL op through the journal (undoable): {"op": "...", "args": {...}}."""
        return wrap(lambda: engine.op(str(body.get("op", "")), body.get("args") or {}))

    @api.post("/undo")
    def undo() -> Any:
        return wrap(engine.undo)

    # ── transport ─────────────────────────────────────────────────────────

    transport = threading.Lock()  # one play or stop at a time: two at once raced each other

    @api.post("/transport/play")
    def play(body: OptBody = None) -> Any:
        """{"mode": "song"|"pattern", "start": bar, "pattern": id, "loop"?: bars}: the live
        player. With `loop` those bars go round, whatever the song's own loop is; "staged": true
        plays Create's own playlist instead of the song's."""
        body = body or {}

        def go() -> dict[str, Any]:
            with transport:
                return start()

        def start() -> dict[str, Any]:
            engine.studio.tryouts.stop()
            started = engine.studio.player.play(
                str(body.get("mode", "song")),
                int(body.get("start", 0)),
                body.get("pattern"),
                once=bool(body.get("once")),
                hold=bool(body.get("hold")),
                loop=int(body.get("loop") or 0),
                into=float(body.get("into") or 0),
                staged=bool(body.get("staged")),
            )
            return {"playing": started and not body.get("hold")}

        return wrap(go)

    @api.post("/transport/go")
    def go_now() -> Any:
        """Start what was played with {"hold": true}: at once, and on time."""
        return wrap(lambda: engine.studio.player.go() or {"playing": True})

    @api.post("/transport/seek")
    def seek(body: JsonBody) -> Any:
        """{"bar": 4.5}: carry on from there while it plays. "moved" is false when nothing plays or
        FL doesn't play its own playlist: then play from there instead."""
        return wrap(lambda: {"moved": engine.studio.player.seek(float(body["bar"]))})

    @api.post("/transport/cue")
    def cue(body: JsonBody) -> Any:
        """{"bar": 4.5}: where the song starts next. FL's playhead goes there too, when it has
        this song and nothing plays."""
        return wrap(lambda: {"moved": engine.studio.turns.cue(float(body["bar"]))})

    @api.post("/transport/hush")
    def hush_fl() -> Any:
        """The page is about to make sound by itself: FL stops, whatever it plays."""
        return wrap(lambda: engine.studio.turns.hush() or {})

    @api.post("/transport/mode")
    def loop_mode(body: JsonBody) -> Any:
        """{"mode": "song"|"pattern"}: FL's own pattern/song switch, for when nothing plays."""

        def flip() -> Any:
            if body.get("mode") not in ("song", "pattern"):
                raise ValueError('mode is "song" or "pattern"')
            if engine.apart:
                return {"mode": body["mode"]}
            return engine.raw("transport.set_loop_mode", {"mode": body["mode"]})

        return wrap(flip)

    @api.post("/transport/metronome")
    def metronome(body: JsonBody) -> Any:
        """{"on": true|false, "loud"?: 0 to 1}: a click on every beat."""

        def click() -> Any:
            try:
                loud = body.get("loud")
                return engine.studio.metronome(
                    bool(body["on"]), None if loud is None else float(loud)
                )
            except Unsupported:
                raise ValueError("Restart FL Studio once, then the metronome works") from None

        return wrap(click)

    @api.get("/keyboards")
    def keyboards() -> Any:
        """{"native", "names"}: the MIDI keyboards FruityLang listens to by itself. When it
        doesn't, the page may."""
        return wrap(engine.studio.keyboard.state)

    @api.get("/controllers")
    def controllers_kept() -> Any:
        """{"links", "devices"}: what MIDI controllers do in every song. Links for one song are
        in the song (`links`)."""
        return wrap(controllers.read)

    @api.put("/controllers")
    def controllers_keep(body: dict[str, Any]) -> Any:
        return wrap(lambda: controllers.write(body))

    @api.post("/transport/stop")
    def stop() -> Any:
        def halt() -> dict[str, Any]:
            engine.studio.player.cancel()  # a play still opening the song in FL won't start
            with transport:
                engine.studio.tryouts.stop()
                engine.studio.player.stop()
            return {"playing": False}

        return wrap(halt)

    @api.post("/transport/tempo")
    def tempo(body: JsonBody) -> Any:
        return wrap(lambda: engine.studio.tempo(float(body["bpm"])))

    # ── channels ──────────────────────────────────────────────────────────

    @api.patch("/channels/{index}")
    def channel(index: int, body: JsonBody) -> Any:
        """Change name/color/volume/pan/mute/solo/insert of a channel (undoable). With "solo",
        "also": true leaves the ones already soloed on."""

        def apply() -> list[Any]:
            out: list[Any] = []
            for key in body:
                if key not in CHANNEL_FIELDS and key != "also":
                    raise ValueError(f"unknown channel field '{key}'")
            if engine.studio.channel(index, body):
                return out
            for key, value in body.items():
                if key == "also":
                    continue
                op_name, arg = CHANNEL_FIELDS[key]
                out.append(engine.op(op_name, {"index": index, arg: value}))
            return out

        return wrap(apply)

    @api.post("/channels/{index}/editor")
    def editor(index: int) -> Any:
        """Open the channel's plugin window in FL."""
        return wrap(lambda: engine.raw("channels.show_editor", {"index": index}))

    # ── plugin windows, inside the Studio ─────────────────────────────────

    @api.post("/faces")
    def face_open(body: JsonBody) -> Any:
        """{"channel"} or {"insert", "slot"}: open that window in FL, to be shown here."""
        return wrap(
            lambda: engine.studio.faces.open(
                int(body["channel"]) if body.get("channel") is not None else None,
                int(body.get("insert", 0)),
                int(body.get("slot", 0)),
                str(body.get("name") or ""),
            )
        )

    @api.get("/faces/{window}")
    def face_picture(
        window: int, seen: str = "", front: bool = True, band: bool = False
    ) -> Response:
        """Its picture: width, height (4 bytes each, little end first), then BGRX pixels.

        204 when it still looks as `seen` says (the X-Mark of the last one), 410 once closed.
        With `front` false it isn't raised when another of FL's windows lies over it. With
        `band`, a third number, the first row sent, and only the rows that changed since `seen`.
        """
        try:
            got = engine.studio.faces.frame(window, seen, front=front)
        except ValueError:
            return Response(status_code=410)
        if got is None:
            return Response(status_code=204)
        pic, top, end = got
        if not band:
            top, end = 0, pic.height
        row, sizes = pic.width * 4, (pic.width, pic.height, *([top] if band else []))
        return Response(
            b"".join(n.to_bytes(4, "little") for n in sizes) + pic.pixels[top * row : end * row],
            media_type="application/octet-stream",
            headers={"X-Mark": pic.mark},
        )

    @api.delete("/faces/{window}")
    def face_close(window: int) -> Any:
        return wrap(lambda: engine.studio.faces.close(window))

    @api.post("/faces/{window}/front")
    def face_front(window: int) -> Any:
        """Show that window in FL itself."""
        return wrap(lambda: engine.studio.faces.front(window))

    # ── what those windows look like, learned from the FL on this computer ──

    @api.get("/skins")
    def skin_state() -> Any:
        """Whose faces are known, and how the learning goes."""
        return wrap(lambda: {"known": skins.known(), **engine.studio.skins.state})

    @api.get("/skins/one")
    def skin_one(key: str) -> Any:
        """A plugin's own face: its pages, each with its picture's size and its knobs. None when
        it hasn't been learned."""
        return wrap(lambda: skins.get(key))

    @api.get("/skins/picture")
    def skin_picture(key: str, name: str) -> Response:
        try:
            data = skins.file(key, name)
        except ValueError:
            return Response(status_code=404)
        return Response(data, media_type="image/png", headers={"Cache-Control": "no-cache"})

    @api.post("/skins/learn")
    def skin_learn(body: OptBody = None) -> Any:
        """{"keys"?: [plugins]}: learn those faces, or all that are missing. FL opens projects of
        ours for it and gets the song back after."""
        return wrap(lambda: engine.studio.skins.start((body or {}).get("keys")))

    @api.post("/skins/stop")
    def skin_stop() -> Any:
        return wrap(engine.studio.skins.stop)

    @api.post("/plugins/preset")
    def plugin_preset(body: JsonBody) -> Any:
        """{"index", "slot": -1 for a channel, "by": 1 | -1}: the next or previous preset."""
        return wrap(
            lambda: engine.studio.natives.preset(
                int(body["index"]), int(body.get("slot", -1)), 1 if int(body["by"]) > 0 else -1
            )
        )

    @api.post("/channels/{index}/preview")
    def preview(index: int, body: OptBody = None) -> Any:
        body = body or {}
        try:
            args = {"index": index, "note": int(body.get("note", 60)), "velocity": 100}
        except (TypeError, ValueError):
            return refuse(400, "bad_request", "note: a MIDI note number, 0 to 127")

        def release() -> None:  # velocity 0 = note off, or a synth would drone forever
            with contextlib.suppress(Exception):
                engine.studio.key_on(**{**args, "velocity": 0})

        def go() -> Any:
            engine.studio.key_on(**args, here=bool(body.get("here")))
            threading.Timer(0.4, release).start()
            return {"note": args["note"]}

        return wrap(go)

    # ── studio project ────────────────────────────────────────────────────

    @api.get("/studio")
    def studio_get() -> Any:
        return wrap(engine.studio.get)

    @api.get("/studio/look")
    def studio_look() -> Any:
        """{"song", "base", "opened"}: the song, and what to call this copy when saving."""
        return wrap(engine.studio.look)

    @api.put("/studio")
    def studio_put(body: JsonBody, base: str = "") -> Any:
        """The whole song. `base`: the copy it was made from (see /studio/look), so what changed
        meanwhile isn't lost."""
        s = engine.studio
        return wrap(lambda: s.save(body, base) if base else s.put(body))

    @api.post("/studio/edit")
    def studio_edit(body: JsonBody) -> Any:
        """Small edits, all or nothing: {"edits": [{"do": "pattern", ...}, ...]}."""
        todo: Any = body.get("edits") or []

        def edit() -> Any:
            if not isinstance(todo, list) or not all(
                isinstance(x, dict) for x in cast(list[Any], todo)
            ):
                raise ValueError('edits is a list, like [{"do": "lane", "index": 0, "mute": true}]')
            return engine.studio.edit(todo)

        return wrap(edit)

    @api.get("/studio/arrange")
    def studio_forms(genre: str = "") -> Any:
        """The open arrangement's sections, and the forms that suit the song (or `genre`):
        `real` has the ones measured on released tracks, with how many are built that way."""
        return wrap(lambda: engine.studio.forms(genre))

    @api.post("/studio/arrange")
    def studio_arrange(body: JsonBody) -> Any:
        """{"how": "shuffle", "form"?, "length"?: "short" | "medium" | "long"}, {"how": "new" |
        "copy" | "keep"}, {"how": "open" | "rename" | "delete", "id", "name"?} or {"how": "move" |
        "repeat" | "double" | "halve" | "remove" | "rename" | "shuffle", "section": 0, "to"?}."""
        return wrap(lambda: engine.studio.arrange(body))

    @api.get("/studio/drums")
    def studio_drums(genre: str = "", sounds: str = "kit") -> Any:
        """The ready drum patterns of a genre (or of the song's own): their parts, the samples
        they use and when each one hits. With `sounds=song`, the song's own drums play them."""
        from fruitylang.studio import drums

        return wrap(lambda: drums.listing(genre, engine.studio, sounds))

    @api.post("/studio/drums")
    def studio_drums_add(body: JsonBody) -> Any:
        """{"id", "start"?: bar, "bars"?: 0 = to the end of the loop or the song, "sounds"?:
        "kit" | "song"}: a pattern on new tracks, one for each drum."""
        from fruitylang.studio import drums

        return wrap(lambda: drums.add(engine.studio, body))

    @api.get("/studio/start")
    def studio_start(genre: str = "") -> Any:
        """For the start of a blank song: a small kit (samples, names, colours), its tempo, the kits
        there are, and the sounds to play chords on."""
        from fruitylang.studio import starting

        return wrap(lambda: starting.kit(genre))

    @api.post("/studio/start")
    def studio_start_with(body: JsonBody) -> Any:
        """{"genre", "tempo", "bars"?: 1 | 2, "hits": {"kick": [[step, velocity]], "clap", "hat",
        "perc"}, "chords"?: [[note, ...], ...], "keys"?: "Plugin: Preset"}: a groove and its chords
        onto the playlist, eight bars of each."""
        from fruitylang.studio import starting

        return wrap(lambda: starting.begin(engine.studio, body))

    @api.post("/studio/genre")
    def studio_genre(body: JsonBody) -> Any:
        """{"genre", "seed"?}: turn the open song into a genre by adding what it lacks, in its own
        key and over its own chords. Nothing is replaced; see /project/new for a new song."""
        from fruitylang.studio import blend

        return wrap(lambda: blend.blend(engine.studio, str(body["genre"]), body.get("seed")))

    @api.post("/studio/mix")
    def studio_mix() -> Any:
        """Finish the mix: every part is measured and set where it sits on a record, gets an EQ,
        and the master is finished. One undo takes it back. Progress comes as ``job`` events."""
        return wrap(engine.studio.mixing.start)

    @api.get("/studio/tryouts")
    def tryouts() -> Any:
        return wrap(engine.studio.tryouts.state)

    @api.post("/studio/tryouts")
    def tryouts_start(body: OptBody = None) -> Any:
        """{"form"?, "length"?}: the song's arrangements and five new ones, opened in FL one
        after another so that going from one to the next is instant."""
        body = body or {}
        form, length = body.get("form") or None, body.get("length") or None
        return wrap(lambda: engine.studio.tryouts.start(form, length, body.get("seed")))

    @api.post("/studio/tryouts/{i}/play")
    def tryouts_play(i: int, body: OptBody = None) -> Any:
        """{"bar"?}: hear it; without a bar it carries on from where the last one was."""
        bar = (body or {}).get("bar")
        return wrap(lambda: engine.studio.tryouts.play(i, None if bar is None else int(bar)))

    @api.post("/studio/tryouts/{i}/use")
    def tryouts_use(i: int) -> Any:
        """Keep it as the song's open arrangement."""
        return wrap(lambda: engine.studio.tryouts.use(i))

    @api.delete("/studio/tryouts")
    def tryouts_done() -> Any:
        """Done with them: FL gets the song back."""
        return wrap(lambda: engine.studio.tryouts.back() or {})

    @api.get("/studio/analysis")
    def studio_analysis() -> Any:
        """Key, energy per bar, live peaks, and what's worth doing next."""
        return wrap(engine.studio.analyze)

    @api.post("/studio/midi")
    def studio_midi(data: Upload, name: str = "MIDI", start: int = 0, lane: int = 0) -> Any:
        """The body is a .mid file: it becomes patterns and clips from bar `start`."""
        at, row = max(0, start), max(0, min(lane, 63))

        def bring() -> Any:
            if at >= MAX_BARS:
                raise ValueError(f"start is a bar from 0 to {MAX_BARS - 1}")
            return engine.studio.import_midi(data, name, at, row)

        return wrap(bring)

    @api.post("/studio/key")
    def studio_key(body: JsonBody) -> Any:
        """{"to": "F# minor" | "+2" | "-3" | "relative" | "original"}: every part but the drums."""
        return wrap(lambda: engine.studio.change_key(str(body["to"])))

    @api.post("/rack/{index}/pitch")
    def rack_pitch(index: int, body: JsonBody) -> Any:
        """{"semitones"}: re-pitch a channel's sample without changing its length."""
        return wrap(lambda: engine.studio.pitch(index, int(body["semitones"])))

    @api.get("/songs/find")
    def songs_find(query: str) -> Any:
        """The user's own MIDI and audio files for a song."""
        return wrap(lambda: engine.studio.find_song(query))

    @api.get("/songs/lookup")
    def songs_lookup(q: str) -> Any:
        """YouTube's results for a search or a link, each with the key and tempo the song databases
        have for it. Nothing is taken from the videos."""
        from fruitylang.setup import locate
        from fruitylang.studio import reference

        return wrap(lambda: reference.lookup(q, locate.load_config()))

    @api.get("/songs/facts")
    def songs_facts(title: str, artist: str = "") -> Any:
        """What is known about one song: key, tempo, time, genres, chord loop. Kept once found."""
        from fruitylang.setup import locate
        from fruitylang.studio import facts

        return wrap(lambda: facts.find(title, artist, locate.load_config()))

    @api.post("/songs/facts")
    def songs_learn(body: JsonBody) -> Any:
        """{"title", "artist"?, "key"?, "tempo"?}: the user's own key or tempo for a song."""
        from fruitylang.studio import facts

        def learn() -> Any:
            who = (str(body.get("title") or ""), str(body.get("artist") or ""))
            return facts.learn(*who, str(body.get("key") or ""), body.get("tempo"))

        return wrap(learn)

    @api.post("/songs/look")
    def songs_look(body: JsonBody) -> Any:
        """{"title", "artist"?}: the user's own Claude looks up what is missing on the web (about
        half a minute). The answer is kept."""
        from fruitylang.setup import locate
        from fruitylang.studio import facts

        who = (str(body.get("title") or ""), str(body.get("artist") or ""))
        return wrap(lambda: facts.look(*who, locate.load_config()))

    @api.get("/songs/library")
    def songs_library() -> Any:
        """The MIDI library: songs that were looked up or sent, with their key, tempo and chords."""
        from fruitylang.studio import songbook

        return wrap(lambda: {"songs": songbook.rows(), "folder": str(songbook.folder())})

    @api.post("/songs/library")
    def songs_save(body: JsonBody) -> Any:
        """The body of /songs/preview: keeps the song's facts and one MIDI file per part."""
        from fruitylang.studio import songbook

        return wrap(lambda: songbook.save(body))

    @api.delete("/songs/library")
    def songs_forget(name: str) -> Any:
        """Takes a song (its "saved" name) out of the library."""
        from fruitylang.studio import songbook

        return wrap(lambda: songbook.remove(name))

    @api.post("/songs/library/open")
    def songs_folder(body: OptBody = None) -> Any:
        """{"name"?}: opens the library's folder, or one song's, in Explorer."""
        from fruitylang.studio import songbook

        return wrap(lambda: songbook.show(str((body or {}).get("name") or "")))

    @api.get("/songs/next")
    def songs_next(video: str) -> Any:
        """The songs YouTube plays after a video."""
        from fruitylang.studio import facts

        return wrap(lambda: {"results": facts.upnext(video)})

    @api.get("/songs/lyrics")
    def songs_lyrics(title: str, artist: str = "", seconds: float = 0) -> Any:
        """The song's words from LRCLIB, for reading along: {"kind": "timed", "plain",
        "instrumental" or "", "lines": [[second or null, words], ...], "album"}. `seconds`: how
        long the video is. Shown, never kept."""
        from fruitylang.studio import lyrics

        return wrap(lambda: lyrics.find(title, artist, seconds))

    @api.get("/songs/midi")
    def songs_midi(title: str, artist: str = "", video: str = "") -> Any:
        """MIDI files that say they are this song: the user's own, then BitMidi's. Only a list:
        nothing is fetched. `checked`: the one already found to be right for this YouTube video."""
        from fruitylang.studio import tunes

        return wrap(lambda: tunes.search(engine.studio, title, artist, video))

    @api.post("/songs/midi/check")
    def songs_midi_check(body: JsonBody) -> Any:
        """{"title", "artist"?, "video"?, "tempo"?, "spots": [{"heard", "t"}]}: compares the
        likeliest files with what was heard and keeps the best one that is right. {"found": false}
        when none is."""
        from fruitylang.studio import tunes

        return wrap(lambda: tunes.check(engine.studio, body))

    @api.post("/songs/midi/read")
    def songs_midi_read(body: JsonBody) -> Any:
        """A row of GET /songs/midi with the song's "title" and "artist": fetches that one file (it
        is kept in the MIDI library) and gives its tempo, key, length and notes."""
        from fruitylang.studio import tunes

        return wrap(lambda: tunes.read(body))

    @api.post("/songs/midi/hear")
    def songs_midi_hear(body: OptBody = None) -> Any:
        """{"seconds"?: 10}: listens to what this computer is playing and keeps only which notes
        and strikes it had, to match with. Answers when it's done."""
        from fruitylang.studio import match

        return wrap(lambda: match.hear(float((body or {}).get("seconds") or 10)))

    @api.post("/songs/midi/match")
    def songs_midi_match(body: JsonBody) -> Any:
        """{"id", "spots": [{"heard", "t"}], "tempo"?}: where a MIDI file lies on what was heard;
        "t" is the video's second a spot began at."""
        from fruitylang.studio import match

        return wrap(lambda: match.match(body))

    @api.post("/songs/midi/send")
    def songs_midi_send(body: JsonBody) -> Any:
        """{"id", "title", "artist"?, "video"?, "at"?: [[video s, MIDI s], ...], "use_tempo"?}:
        every part of the file on free tracks of the open song."""
        from fruitylang.studio import tunes

        return wrap(lambda: tunes.send(engine.studio, body))

    @api.get("/analyzer/ear")
    def analyzer_ear() -> Any:
        """The studio ear: is it "here", is this build "able" to use it, its "size" in bytes, and
        whether its one download is "busy", which "part" of it is done (0 to 1) and "why" not."""
        from fruitylang.studio import precise

        return wrap(precise.state)

    @api.post("/analyzer/ear")
    def analyzer_ear_get() -> Any:
        """Fetches the studio ear, once. The answer is as above."""
        from fruitylang.studio import precise

        return wrap(precise.get)

    @api.post("/analyzer/keep")
    def analyzer_keep(body: JsonBody) -> Any:
        """{"notes": [[start s, end s, pitch, velocity, part, how sure], ...], "tempo"?, "bar"?: a
        second that a bar starts on, "key"?, "shift"?: semitones, "snap"?, "parts"?, "name"?}:
        what the analyzer heard, tidied up, on free tracks of the open song."""
        from fruitylang.studio import analyzer

        return wrap(lambda: analyzer.keep(engine.studio, body))

    @api.get("/songs/stems")
    def songs_stems_state() -> Any:
        """The splitter: "phase" ("", "model", "working", "done", "error"), "done" 0 to 1, whether
        its "model" is here and how big it is ("size", bytes)."""
        return wrap(engine.studio.splitter.state)

    @api.post("/songs/stems")
    def songs_stems(body: JsonBody) -> Any:
        """{"path", "title", "artist"?, "fetch"?}: takes the user's own recording of a song apart
        into drums, bass, vocals and the rest. "fetch": true lets it download its model first."""
        return wrap(lambda: engine.studio.splitter.start(body))

    @api.delete("/songs/stems")
    def songs_stems_stop() -> Any:
        """Stops taking the song apart."""
        return wrap(engine.studio.splitter.stop)

    @api.post("/songs/stems/file")
    def songs_stems_file(data: Upload, name: str) -> Any:
        """The body is a recording from the user's PC: kept beside the stems, gives its "path"."""
        from fruitylang.studio import stems

        return wrap(lambda: stems.bring(data, name))

    djbox.routes(api, lambda: engine.studio, wrap, Depends(_upload))

    @api.post("/songs/sketch")
    def songs_sketch(body: JsonBody) -> Any:
        """{"title", "artist"?, "key"?, "to"?, "tempo"?, "genre"?, "genres"?, "parts"?: ["drums",
        "bass", "chords", "melody"], "chords"?: ["Am", "F"], "start"?, "bars"?, "use_tempo"?,
        "video"?}: parts of our own in that key and tempo, on free tracks of the open song."""
        from fruitylang.studio import reference

        return wrap(lambda: reference.sketch(engine.studio, body))

    @api.post("/songs/preview")
    def songs_preview(body: JsonBody) -> Any:
        """The body of /songs/sketch: what it would write, part by part, without adding it."""
        from fruitylang.studio import reference

        return wrap(lambda: reference.preview(body))

    @api.post("/songs/import")
    def songs_import(body: JsonBody) -> Any:
        """{"path"}: a MIDI file or a recording on this PC, as editable notes."""
        return wrap(lambda: engine.studio.import_song(str(body["path"])))

    @api.post("/studio/listen")
    def studio_listen(data: Upload, name: str = "Song", tempo: float | None = None) -> Any:
        """The body is a recording: its drums, chords, bass and lead become a new song."""
        return wrap(lambda: engine.studio.listen(data, name, tempo))

    @api.post("/library/import")
    def library_import(data: Upload, name: str, replace: int | None = None) -> Any:
        """The body is an audio file: kept in ~/FruityLang/Samples and added to FL's rack."""
        return wrap(lambda: engine.studio.import_audio(data, name, replace))

    # ── recording ─────────────────────────────────────────────────────────

    @api.post("/record/ready")
    def record_ready(body: OptBody = None) -> Any:
        """{"start": bar}: bring FL up to date and say what can play behind the take."""
        return wrap(lambda: engine.studio.recorder.ready(int((body or {}).get("start", 0))))

    @api.post("/record/audio")
    def record_audio(
        data: Upload, lane: int, start: float, bars: float, insert: int | None = None,
        clean: bool = False, noise: float = 15, low: float = 45, sound: str = "",
    ) -> Any:  # fmt: skip
        """The body is a WAV: a channel, a mixer track and a clip are made for it. `clean`: without
        the room's noise; the take as it was is kept beside it.
        `noise`: how many dB of it; `low`: nothing below that many Hz; `sound`: a VoiceNox preset
        for the take's own mixer track."""
        go = engine.studio.recorder.audio
        return wrap(lambda: go(data, lane, start, bars, insert, clean, noise, low, sound))

    @api.post("/record/raw")
    def record_raw(body: JsonBody) -> Any:
        """{"clip", "raw"}: a cleaned take as it was recorded, or cleaned again."""
        return wrap(lambda: engine.studio.recorder.raw(str(body["clip"]), bool(body.get("raw"))))

    @api.post("/record/check")
    def record_check(data: Upload) -> Any:
        """The body is a WAV of a few seconds of the microphone, with a pause and some talking:
        {"ok", "say", "tips": [what to do], "floor", "peak", "hum"}. Nothing of it is kept."""

        def go() -> dict[str, Any]:
            import io

            import soundfile  # pyright: ignore[reportMissingTypeStubs]

            from fruitylang.studio import cleaning

            x, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore
            return cleaning.look(x.mean(axis=1), int(rate))  # pyright: ignore

        return wrap(go)

    @api.post("/record/notes")
    def record_notes(body: JsonBody) -> Any:
        """{"channel", "notes": [[step, length, note, velocity]], "lane", "start", "bars",
        "more"?: {channel: notes}}."""
        return wrap(
            lambda: engine.studio.recorder.notes(
                int(body["channel"]),
                body["notes"],
                int(body["lane"]),
                float(body["start"]),
                float(body["bars"]),
                body.get("insert"),
                more={int(k): v for k, v in cast("dict[str, Any]", body.get("more") or {}).items()},
            )
        )

    @api.post("/record/mixer")
    def record_mixer(body: JsonBody) -> Any:
        """{"clip", "insert"}: the mixer track a take goes to, 0 for a new one. A sound that plays
        elsewhere too stays as it is: the take gets its own copy (``copied`` names it)."""
        return wrap(lambda: engine.studio.recorder.route(str(body["clip"]), int(body["insert"])))

    @api.post("/record/hum")
    def record_hum(
        data: Upload, lane: int, start: int, tempo: float, zero: float = 0.0, free: bool = True
    ) -> Any:
        """The body is a WAV of a hummed or sung tune: its notes, in the song's key and on its
        grid, become a clip on that track. `zero`: when bar `start` begins, in seconds of the
        recording; with `free`, any beat. The recording is kept beside the notes."""
        return wrap(lambda: engine.studio.recorder.hum(data, lane, start, tempo, zero, free))

    @api.post("/record/hum/voice")
    def record_hum_voice(body: JsonBody) -> Any:
        """{"clip", "split"?}: switch a hummed clip between its notes and its recording. With
        `split` it keeps the notes and the recording gets a track of its own."""
        return wrap(
            lambda: engine.studio.recorder.voice(str(body["clip"]), bool(body.get("split")))
        )

    # ── create: one loop, made by saying what to add and humming it ───────

    @api.post("/create/say")
    def create_say(body: JsonBody) -> Any:
        """{"text", "screen"?: "main" when Create shows the main playlist, "about"?: the parts "it"
        is, "bass lead"}: what was said or typed on the Create tab, as a command (studio/create.py):
        {"do", "part"?, "parts"?, "hints"?, "value"?, "groove"?, "hum"?, "lead_in"?}. When it asks
        for several things, "then" has the rest, in order. "took": said in other words, the order
        FruityLang's own small language model took it as (studio/meaning.py). When that isn't sure,
        "do" is "maybe" and "plan" has what it "could" be."""

        def go() -> dict[str, Any]:
            text = str(body.get("text", ""))[:400]
            on_song, about = body.get("screen") == "main", str(body.get("about") or "")[:80]
            asked = [c.as_dict() for c in meaning.understand(text, on_song, about)]
            if not asked:
                return create.Command("none", text=text).as_dict()
            return {**asked[0], **({"then": asked[1:]} if asked[1:] else {})}

        return wrap(go)

    @api.post("/create/know")
    def create_know(body: JsonBody) -> Any:
        """{"text", "screen"?: "main", "pattern"?, "kinds"?: {channel: part}}: the answer to a
        question about music (studio/knowledge.py): {"sure", "text", "topic"?, "id"?, "do":
        [{"label", "say"}], "here"?: a tip seen in this song, "ask"?: what to ask instead}. "say" is
        an order for /create/say that has something to do on that screen."""
        return wrap(lambda: knowledge.answer(engine.studio, body))

    @api.post("/create/read")
    def create_read(body: JsonBody) -> Any:
        """{"plan": what /create/say made of "analyze the mixer" or "what chords does the clip on
        track 3 play", "selected"?: [clip], "clip"?: one clip, "pattern"?: Create's loop}: what is
        in it, as {"big", "small", "rows", "notes", "do", "clips"} (studio/reading.py). The mixer is
        played through first: "wait" is true then, and a ``job`` event says when to ask again.
        {"fix": one of "do"}: do it."""

        def go() -> dict[str, Any]:
            try:
                if body.get("fix"):
                    return mixread.fix(engine.studio, dict(body["fix"]))
                return reading.read(engine.studio, body)
            except (KeyError, TypeError, AttributeError) as e:
                raise ValueError(f"that can't be read: {e}") from e

        return wrap(go)

    @api.post("/create/talk")
    def create_talk(body: JsonBody) -> Any:
        """One turn of a talk with Create (studio/speaking.py)."""
        return wrap(lambda: speaking.talk(engine.studio, body))

    @api.get("/create/talk/sound")
    def create_talk_sound(id: str, take: int = 0) -> Any:
        """An example of a talk, as a WAV file. It is made beside the song, which stays as it is."""
        try:
            data = speaking.sound(id, take)
        except ValueError as e:
            return refuse(404, "not_found", str(e))
        return Response(data, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @api.post("/studio/next")
    def studio_next(body: OptBody = None) -> Any:
        """What to do next to finish the song on the main playlist (studio/nextstep.py)."""
        return wrap(lambda: nextstep.look(engine.studio, body or {}))

    @api.post("/create/tip")
    def create_tip(body: OptBody = None) -> Any:
        """{"screen"?: "main", "pattern"?, "kinds"?, "skip"?: [ids], "only"?: [ids], "asked"?}: what
        is most worth tuning in the loop, or on the main playlist: {"tip": null or {"id", "saw",
        "why", "label", "screen", "pattern", "fix"}}. "fix" is a body for /create/change, or has a
        "plan" for /create/main. "asked": with nothing to tune, "fact" has something to know."""
        b = body or {}

        def go() -> dict[str, Any]:
            found = knowledge.tip(engine.studio, b)
            fact = knowledge.fact_for(engine.studio, b) if b.get("asked") and not found else None
            return {"tip": found, "fact": fact}

        return wrap(go)

    @api.get("/create/ears")
    def create_ears() -> Any:
        """Can Windows' speech recognition listen here, and does it: {able, on, deaf, why}."""
        return wrap(engine.studio.ears.state)

    @api.post("/create/ears")
    def create_ears_set(body: JsonBody) -> Any:
        """{"on"?: bool, "hum"?: bool, "get"?: true, "screen"?: "main" or "loop"}: listen for commands, or stop; "get"
        fetches the live recogniser's model, which Settings offers. While a tune is hummed
        ("hum": true) what is heard is ignored. What is heard comes as "speech" events."""  # noqa: E501

        def go() -> dict[str, Any]:
            ears = engine.studio.ears
            if body.get("get"):  # the live recogniser's model, offered in Settings
                return ears.get()
            if "on" in body:
                (ears.start if body["on"] else ears.stop)()
            if "screen" in body:
                ears.screen(body["screen"] == "main")
            if "hum" in body:
                ears.hum(bool(body["hum"]))
            return ears.state()

        return wrap(go)

    @api.post("/head/face")
    def head_face(data: Upload, wide: int) -> Any:
        """The body is a small grey picture from the camera, one byte a dot, `wide` dots a row.
        Says where faces are, by Windows' own finder here: {able, faces: [[x, y, w, h]]}, as parts
        of the picture. For the Create and 3D tabs' head tracking. The picture isn't kept."""
        return wrap(lambda: face.find(data, wide))

    @api.post("/create/drums")
    def create_drums(body: JsonBody) -> Any:
        """{"pattern"?, "parts": ["kick", "hats", ...]}: drums into the loop, with the genre's
        beat. No pattern: a new one ("Create 1")."""
        return wrap(lambda: create.add_drums(engine.studio, body))

    @api.post("/create/hum")
    def create_hum(
        data: Upload,
        part: str,
        tempo: float,
        zero: float = 0.0,
        pattern: str = "",
        channel: int | None = None,
        hints: str = "",
    ) -> Any:
        """The body is a WAV of a tune hummed over the loop; `zero`: when one of the loop's
        rounds began, in seconds of it. It becomes the part's notes (a new channel with a fitting
        sound, or `channel`'s notes replaced), folded into the loop, which grows to fit."""
        return wrap(
            lambda: create.hum(
                engine.studio, data, pattern=pattern or None, part=part, channel=channel,
                hints=[h for h in hints.split(",") if h], tempo=tempo, zero=zero,
            )
        )  # fmt: skip

    @api.get("/create/guide")
    def create_guide() -> Any:
        """What can be said on the Create tab, by kind: [{"name", "say": [...]}]."""
        ask = [(knowledge.GUIDE_NAME, knowledge.GUIDE)]
        return wrap(lambda: [{"name": n, "say": s} for n, s in [*wishes.GUIDE, *ask]])

    @api.post("/create/sounds")
    def create_sounds(body: OptBody = None) -> Any:
        """{"part"?, "hints"?: ["dark"], "plugin"?}: the presets that fit, the best first, as
        [{"sound": "Trapdoor: Haunted Bell", "name", "plugin", "part", "off": cents}]."""
        b = body or {}

        def go() -> list[dict[str, Any]]:
            part = str(b.get("part") or "")
            genre = create.genre_of(engine.studio.project)
            some = voices.browse(part, [str(h) for h in cast("list[Any]", b.get("hints") or [])], create.HINTS, genre,  # noqa: E501
                                 str(b.get("plugin") or ""))  # fmt: skip
            return [{"sound": s, "plugin": s.split(": ")[0], "name": s.split(": ", 1)[1],
                     "part": part or voices.PART_OF.get(voices.group_of(s), "lead"),
                     "off": voices.off(s)} for s in some]  # fmt: skip

        return wrap(go)

    @api.post("/create/craft")
    def create_craft(body: JsonBody) -> Any:
        """{"channel", "part"?, "said"?: "dark and rough, like a chainsaw", "traits"?: {"dark": 1},
        "how"?: "new" | "more" (the sound that is there, further that way) | "again" (another for
        the same words)}: a new sound for a part, made and measured here in a second or two
        (studio/crafting.py). {"name", "base", "knobs", "traits"}."""
        return wrap(lambda: mysounds.make(engine.studio, body))

    @api.get("/create/mine")
    def create_mine() -> Any:
        """The sounds you kept, the newest first."""
        return wrap(mysounds.all_of_them)

    @api.post("/create/mine")
    def create_mine_change(body: JsonBody) -> Any:
        """{"keep": channel, "name"?, "part"?}: its sound onto your shelf. {"id", "channel", "part"?}:
        one of yours onto a channel. {"id", "name"} or {"id", "remove": true}."""  # noqa: E501

        def go() -> Any:
            if "keep" in body:
                return mysounds.keep(engine.studio, {**body, "channel": body["keep"]})
            if "channel" in body:
                return mysounds.use(engine.studio, body)
            return mysounds.change(body)

        return wrap(go)

    @api.get("/create/habits")
    def create_habits() -> Any:
        """What Create has learned from you: {"on", "phrases", "steps", "sounds", "much"}. It is
        kept on this computer only."""
        return wrap(habits.shown)

    @api.post("/create/habits")
    def create_habits_change(body: JsonBody) -> Any:
        """{"did": command}: it was done; {"next": what you usually do then}. {"meant": order,
        "said": words, "told"?}: these words mean that. {"wrong": order, "said": words}: they don't.
        {"on": bool}, {"forget": key}, {"forget_all": true}."""

        def go() -> Any:
            said = str(body.get("said") or "")[:400]
            if isinstance(body.get("did"), dict):
                return habits.did(cast("dict[str, Any]", body["did"]))
            if body.get("meant"):
                order = str(body["meant"])[:300]
                if not create.parse_all(order):
                    raise ValueError(f"“{order}” isn't something I can do yet")
                habits.learn(said, order, bool(body.get("told")))
                return {"ok": True}
            if body.get("wrong"):
                habits.wrong(said, str(body["wrong"])[:300])
                return {"ok": True}
            return habits.change(body)

        return wrap(go)

    @api.get("/create/words")
    def create_words() -> Any:
        """The words you taught it: {"lights out": "mute the drums"}."""
        return wrap(orders.taught)

    @api.post("/create/words")
    def create_words_set(body: JsonBody) -> Any:
        """{"say": "lights out", "do": "mute the drums and make it dark"}: from now on the first
        means the second; an empty "do" forgets them."""
        return wrap(lambda: orders.teach(str(body.get("say") or ""), str(body.get("do") or "")))

    @api.post("/create/write")
    def create_write(body: JsonBody) -> Any:
        """{"pattern"?, "part": "bass", "said"?: "a slow flute melody", "hints"?, "sound"?,
        "channel"?: write that part anew, "seed"?}: a tune that fits the loop, in its key and over
        its chords, on one of FruityLang's own sounds, mixed. Chords named in "said" ("Am F C G",
        "sad chords") become the loop's, and its other tunes move onto them (studio/writes.py)."""
        return wrap(lambda: making.write(engine.studio, body))

    @api.post("/create/whole")
    def create_whole(body: OptBody = None) -> Any:
        """{"pattern"?, "genre"?, "said"?, "seed"?}: drums, chords, a bass and melodies at once, in
        the loop if it's empty, else as a new section. No genre: any."""
        return wrap(lambda: making.whole(engine.studio, body or {}))

    @api.get("/make")
    def make_choices() -> Any:
        """What the Make tab asks: kinds of songs, their styles, and how one can feel."""
        return wrap(guided.choices)

    @api.post("/make/begin")
    def make_begin(body: OptBody = None) -> Any:
        """{"kind"?: "beat", "style"?: "trap", "said"?: "a dark trap beat with bells"}: an empty
        loop, the song's tempo, and the parts to make, in order (studio/guided.py)."""
        return wrap(lambda: guided.begin(engine.studio, body or {}))

    @api.post("/make/part")
    def make_part(body: JsonBody) -> Any:
        """{"pattern", "style", "part", "feel"?, "channel"?: instead of that one, "not"?: a beat,
        "seed"?}: one part, made up so that it fits the loop."""
        return wrap(lambda: guided.part(engine.studio, body))

    @api.post("/make/arrange")
    def make_arrange(body: JsonBody) -> Any:
        """{"pattern", "kind", "long": "loop" | "short" | "full", "instead"?: [clips]}: the loop as
        a whole song on the playlist."""
        return wrap(lambda: guided.arrange(engine.studio, body))

    @api.post("/create/key")
    def create_key(body: JsonBody) -> Any:
        """{"to": "D minor" | "minor" | "+2" | "relative" | "original"}."""
        return wrap(lambda: making.key(engine.studio, str(body.get("to", ""))))

    @api.post("/create/ready")
    def create_ready(body: JsonBody) -> Any:
        """A channel to play by hand, on its own mixer track. {"pattern"?} and one of "from" (a
        channel: its sound once more), "sound" (+ "name"?, "knobs"?), "part" (+ "hints"?)."""
        return wrap(lambda: making.ready(engine.studio, body))

    @api.post("/create/played")
    def create_played(body: JsonBody) -> Any:
        """{"pattern", "channel", "notes": [[step, length, note, velocity]], "add"?, "grid"?: 0-1}:
        notes played on the keyboard, into the loop, drawn to the 16ths by "grid"."""
        return wrap(lambda: making.played(engine.studio, body))

    @api.post("/create/voice")
    def create_voice(
        data: Upload,
        tempo: float,
        zero: float = 0.0,
        pattern: str = "",
        bars: int = 0,
        channel: int | None = None,
    ) -> Any:
        """The body is a WAV of your voice; `zero`: the second of it where a round of the loop
        began. It is cut, levelled, laid on the loop's bars and mixed as a vocal, on a part of its
        own (or as `channel`'s new take). `bars`: exactly so many; 0: the loop, or longer when it
        was sung for longer."""
        return wrap(
            lambda: singing.sing(engine.studio, data, pattern=pattern or None, tempo=tempo,
                                 zero=zero, bars=bars, channel=channel)
        )  # fmt: skip

    @api.get("/create/voices")
    def create_voices() -> Any:
        """Every recorded voice in the song: {channel, tempo, bars, shape: [0-1, ...]}."""
        return wrap(lambda: singing.panels(engine.studio.project))

    @api.post("/create/retime")
    def create_retime(body: JsonBody) -> Any:
        """{"tempo"}: recorded voices stretched to another tempo, at their own pitch."""

        def go() -> dict[str, Any]:
            with engine.studio.lock:
                song = engine.studio.project.model_copy(deep=True)
                moved = singing.retimed(song, max(40.0, min(300.0, float(body["tempo"]))))
                if moved:
                    engine.studio.put(song.model_dump())
            return {"moved": moved}

        return wrap(go)

    @api.post("/create/mix")
    def create_mix() -> Any:
        """Every part of Create's sections is heard and balanced, and the master finished, as "Finish
        the mix" does for a song. Progress comes as ``job`` events."""  # noqa: E501
        return wrap(lambda: engine.studio.mixing.start(staged=True))

    @api.post("/create/change")
    def create_change(body: JsonBody) -> Any:
        """{"pattern", "do", "channels"?: all if none, "value"?, "what"?, "kinds"?, "hints"?}: "do" is
        remove, louder, quieter, busier, simpler, sound, octave, mute, unmute, solo, pan, level, fx
        ("what": reverb, delay, distortion, pump, filter, bright...; "value": 1 more, -1 less, -9
        gone), dry, bars, swing, human, tight, quick, slow, reverse, harmony, layer, roll, fill or
        transpose (studio/create.py, studio/making.py)."""  # noqa: E501
        return wrap(lambda: create.change(engine.studio, body))

    @api.post("/create/jam")
    def create_jam(body: JsonBody) -> Any:
        """Create's own playlist. {"do": "new", "from"?: pattern, "kind"?: "drop", "empty"?} |
        {"do": "find" | "remove" | "times" | "name" | "move" | "part", and which: "section",
        "pattern", "number" or "kind"; "times", "name", "to", "channel"} (studio/jam.py)."""
        return wrap(lambda: jam.change(engine.studio, body))

    @api.post("/create/send")
    def create_send(body: OptBody = None) -> Any:
        """{"start"?: bar, "pattern"?: only that loop, "parts"?: only these, "which"? and "at"?: a
        section and a place, as they were said}: Create's sections onto the main playlist: the drums
        on one track, each tune on its own. With no place, after what is there. One loop stays in
        Create as well."""
        return wrap(lambda: jam.send(engine.studio, body or {}))

    @api.post("/create/main")
    def create_main(body: JsonBody) -> Any:
        """{"plan": what to do, "selected"?: [clip], "last"?: [clips], "grid"?: bars}: change the
        main playlist: move, copy, repeat, quantize, swap, split, mute, solo, remove, lengthen,
        close gaps, loop, change and add parts there. Create's playlist stays. {"said", "clips"}."""

        def run() -> Any:
            try:
                return mainlist.act(engine.studio, body)
            except (KeyError, TypeError, AttributeError) as e:
                raise ValueError(f"that isn't a plan: {e}") from e

        return wrap(run)

    @api.post("/create/done")
    def create_done(body: JsonBody) -> Any:
        """{"pattern", "start"?, "bars"?}: the loop goes on the playlist, on a new track."""
        return wrap(lambda: create.done(engine.studio, body))

    # ── everything running, from one window ───────────────────────────────

    @api.get("/fl/traffic")
    def fl_traffic(seconds: float = 60) -> Any:
        """What went to FL in the last minute: messages a second, how long FL took for each kind
        and how long the slowest waited for its turn (see docs/fl-rules.md)."""
        return wrap(
            lambda: {
                **engine.meter.report(max(1.0, min(60.0, seconds))),
                "skipped": engine.newest.replaced,
            }
        )

    @api.get("/update")
    def update_state() -> Any:
        """This version, the newest one on GitHub, and how an install is going."""
        return wrap(engine.studio.updates.state)

    @api.post("/update/check")
    def update_check() -> Any:
        return wrap(engine.studio.updates.check)

    @api.post("/update/install")
    def update_install() -> Any:
        """Download, verify and swap in the new version. Progress arrives as ``update`` events."""
        return wrap(engine.studio.updates.install)

    @api.get("/settings")
    def settings() -> Any:
        return wrap(engine.studio.system.settings)

    @api.patch("/settings")
    def set_settings(body: JsonBody) -> Any:
        """{"autostart": bool}, {"sound": "here" | "fl"} (who plays a song both have) or
        {"fl_exe": "path to FL64.exe or its folder"}."""
        return wrap(lambda: engine.studio.system.change(body))

    @api.post("/settings/files")
    def move_files(body: JsonBody) -> Any:
        """{"to": "E:\\FruityLang"}: keep all of FruityLang's files there from now on."""
        return wrap(lambda: engine.studio.system.move_files(str(body["to"])))

    @api.get("/claude")
    def claude_state() -> Any:
        """Is Claude Code here, and does it know FruityLang? `words` is a prompt that lets Claude
        connect them; `fresh` is true once, when FruityLang has just done it by itself."""
        return wrap(engine.studio.system.claude)

    @api.post("/claude")
    def claude_link(body: JsonBody) -> Any:
        """{"connect": true | false}"""
        return wrap(lambda: engine.studio.system.claude(connect=bool(body["connect"])))

    @api.post("/system/start")
    def system_start() -> Any:
        """Keep FL's side healthy while a Studio is open; returns the checks."""
        return wrap(engine.studio.system.start)

    @api.post("/system/{action}")
    def system_act(action: str) -> Any:
        """open_fl, get_loopmidi or get_claude."""
        return wrap(lambda: engine.studio.system.act(action))

    # ── sound library ─────────────────────────────────────────────────────

    @api.get("/library")
    def library(refresh: bool = False) -> Any:
        return wrap(lambda: engine.studio.library(refresh=refresh))

    @api.post("/assistant")
    def assistant(body: JsonBody) -> Any:
        """Natural language: {"prompt", "focus"?, "model"?: "fast"|"deep"}.

        Returns at once; progress and the answer arrive as ``assistant`` events.
        """
        return wrap(
            lambda: engine.studio.assistant.ask(
                str(body.get("prompt", "")),
                focus=str(body.get("focus", "")),
                model=str(body.get("model", "fast")),
                section=str(body.get("section", "playlist")),
            )
        )

    @api.post("/assistant/cancel")
    def assistant_cancel() -> Any:
        return wrap(engine.studio.assistant.cancel)

    @api.post("/assistant/revert")
    def assistant_revert() -> Any:
        """Take back everything the last request did, in the song and in FL."""
        return wrap(engine.studio.assistant.revert)

    @api.post("/assistant/forget")
    def assistant_forget() -> Any:
        return wrap(engine.studio.assistant.forget)

    @api.post("/library/load")
    def load(body: JsonBody) -> Any:
        """Add a library sound to FL's channel rack as a new channel."""
        return wrap(lambda: engine.studio.load(str(body["path"]), body.get("replace")))

    @api.get("/files")
    def files_list(path: str = "") -> Any:
        """A folder of this PC: its folders, sounds and MIDI files, and places to begin."""
        from fruitylang.studio import filing

        return wrap(lambda: filing.listing(path))

    @api.get("/files/audio")
    def files_audio(path: str) -> Any:
        """A file of the user's, to hear it before it's used. A MIDI file is played on the sounds it
        would get in the song."""
        from fruitylang.studio import filing

        try:
            sound = filing.file(path)
            if sound.suffix.lower() in filing.NOTES:
                data = filing.hear_midi(engine.studio, sound)
            else:
                data = assets.for_browser(sound)
        except (ValueError, OSError) as e:
            raise HTTPException(404, str(e)) from None
        fresh = {"Cache-Control": "no-store"}
        if data is None:
            return FileResponse(sound, headers=fresh)
        return Response(data, media_type="audio/wav", headers=fresh)

    @api.get("/files/shape")
    def files_shape(path: str) -> Any:
        """What a file looks like: a sound's "peaks" (0 to 1), or a MIDI file's "notes" ([start,
        length, pitch, part], in bars) with its "bars", "tempo" and "parts"; and its "seconds"."""
        from fruitylang.studio import filing

        return wrap(lambda: filing.shape(path))

    @api.post("/files/use")
    def files_use(body: JsonBody) -> Any:
        """{"path", "lane"?, "start"?: bar}: a sound or MIDI file of this PC onto the playlist."""
        from fruitylang.studio import filing

        return wrap(lambda: filing.use(engine.studio, body))

    @api.post("/studio/bounce")
    def studio_bounce(body: JsonBody) -> Any:
        """{"clips": [id, ...]}: turn clips of notes into audio, on the same mixer tracks."""
        from fruitylang.studio import bounce

        return wrap(lambda: bounce.bounce(engine.studio, body))

    @api.post("/studio/fit")
    def studio_fit(body: JsonBody) -> Any:
        """{"clips": [id, ...], "tempo"?: "song" | "own", "key"?: "song" | "own", "above"?: true}:
        clips of notes or audio in the playlist's tempo and key, in the ones they were made in, or
        as the clip on the track above them."""
        from fruitylang.studio import fitting

        return wrap(lambda: fitting.fit(engine.studio, body))

    @api.get("/library/audio")
    def library_audio(path: str) -> Any:
        """The audio of a library sample, to preview it (free sounds download on first use)."""
        try:
            file = engine.studio.sound_file(path)
            data = assets.for_browser(file)
            fresh = {"Cache-Control": "no-store"}  # a browser would keep it for months
            if data is None:
                return FileResponse(file, headers=fresh)
            return Response(data, media_type="audio/wav", headers=fresh)
        except (ValueError, FileNotFoundError) as e:
            raise HTTPException(404, str(e)) from None

    # ── projects, templates, export ───────────────────────────────────────

    @api.get("/templates")
    def templates() -> Any:
        from fruitylang.studio import genres, pools

        return wrap(lambda: {"genres": genres.listing(), "pools": pools.credits()})

    @api.get("/templates/{name}/hear")
    def template_hear(name: str) -> Any:
        """A few bars of a written song, as it sounds."""
        from fruitylang.studio import scores

        file = next((scores.heard(s) for s in scores.every() if s.name == name), None)
        if file is None or not file.is_file():
            raise HTTPException(404, f"there's no song '{name}' to hear")
        fresh = {"Cache-Control": "no-store"}
        if (data := assets.for_browser(file)) is not None:
            return Response(data, media_type="audio/wav", headers=fresh)
        return FileResponse(file, media_type="audio/ogg", headers=fresh)

    @api.post("/project/new")
    def project_new(body: OptBody = None) -> Any:
        """{"genre"?, "key"?: "A minor", "tempo"?, "chords"?: ["Am", "F"], "name"?, "seed"?,
        "score"?: one of the genre's written songs by name, see /templates}"""
        b = body or {}
        return wrap(
            lambda: engine.studio.new(
                b.get("genre"),
                **{
                    k: b[k] for k in ("seed", "key", "tempo", "chords", "name", "score") if b.get(k)
                },
            )
        )

    @api.get("/temps")
    def temps_list() -> Any:
        """The templates: ready ones by kind, with their tracks and sections, and your own."""
        from fruitylang.studio import temps

        return wrap(temps.listing)

    @api.post("/temps/start")
    def temps_start(body: JsonBody) -> Any:
        """{"id", "genre"?: whose sounds, "full"?: with music in it, "seed"?}: a song from it."""
        return wrap(
            lambda: engine.studio.from_template(
                str(body["id"]), str(body.get("genre") or ""), bool(body.get("full")),
                body.get("seed"),
            )
        )  # fmt: skip

    @api.post("/temps/mine")
    def temps_keep(body: JsonBody) -> Any:
        """{"name", "notes"?}: the open song as a template of your own, without its recordings."""
        from fruitylang.studio import temps

        return wrap(
            lambda: temps.keep(
                engine.studio.project, str(body.get("name") or ""), bool(body.get("notes"))
            )
        )

    @api.delete("/temps/mine/{tid}")
    def temps_drop(tid: str) -> Any:
        from fruitylang.studio import temps

        return wrap(lambda: temps.drop(tid))

    @api.get("/project")
    def project_state() -> Any:
        """Is this song open in FL, and is FL's copy current?"""
        return wrap(engine.studio.files.state)

    @api.get("/project/list")
    def project_list() -> Any:
        return wrap(engine.studio.songs)

    @api.post("/project/save")
    def project_save(body: OptBody = None) -> Any:
        """{"name"?, "replace"?: true}: save the song in ~/FruityLang/Songs. Another name makes a
        file of its own. ``exists``: another song is called that, and nothing was written."""
        b = body or {}
        return wrap(
            lambda: engine.studio.songbox.save(
                str(b.get("name") or ""), replace=b.get("replace") is True
            )
        )

    @api.post("/project/file")
    def project_file(body: JsonBody) -> Any:
        """{"path", "do": "rename"|"copy"|"delete"|"restore", "name"?}: one of the songs in
        ~/FruityLang/Songs. A deleted one is put in Songs/Deleted, and can come back."""
        return wrap(
            lambda: engine.studio.songbox.file(
                str(body["path"]), str(body["do"]), str(body.get("name") or "")
            )
        )

    @api.post("/project/load")
    def project_load(body: JsonBody) -> Any:
        """{"path"}: open a saved or kept song, or read an .flp, which is never changed."""
        return wrap(lambda: engine.studio.open_song(str(body["path"])))

    @api.post("/project/open")
    def project_open() -> Any:
        """Have the song in FL Studio, in front. What FL lacks is written as a project (a new
        file) and opened; when it has everything, nothing is opened again."""
        return wrap(engine.studio.files.bring)

    @api.post("/project/export")
    def project_export(body: JsonBody) -> Any:
        """{"formats": ["mp3", "wav", "flac", "ogg", "mid", "flp"], "stems"?: true,
        "pattern"?: "id of one pattern instead of the song", "quality"?: "cd" (44.1 kHz, 24 bit),
        "video" (48 kHz) or "studio" (96 kHz, 32-bit float WAV), "loud"?: "mix" (as you hear it),
        "stream" (-14 LUFS) or "loud" (-9 LUFS), peaks under -1 dBTP, "bars"?: [first, how many]
        for a part of the song, counted from 0}: made by
        FruityLang, in ~/FruityLang/Exports. {"by": "fl", "close": true} has FL Studio render the
        sound instead, which has to be closed for it. Progress comes as ``job`` events."""
        fmts = [str(f) for f in body.get("formats") or ["mp3"]]
        s = engine.studio
        if str(body.get("by") or "here") != "fl" and s.here.able:
            only = str(body.get("pattern") or "")
            quality, loud = str(body.get("quality") or "cd"), str(body.get("loud") or "mix")
            span = body.get("bars")
            some = (int(span[0]), int(span[1])) if span else None
            return wrap(
                lambda: s.exporter.start(
                    fmts, parts=bool(body.get("stems")), pattern=only, quality=quality, loud=loud,
                    bars=some,
                )
            )  # fmt: skip
        return wrap(lambda: s.files.export(fmts, close=bool(body.get("close"))))

    @api.post("/project/export/cancel")
    def project_export_cancel() -> Any:
        """Stop the export that runs, and leave nothing of it behind."""
        return wrap(engine.studio.exporter.cancel)

    @api.post("/project/show")
    def project_show(body: JsonBody) -> Any:
        return wrap(lambda: engine.studio.files.show(str(body["path"])))

    # ── rack, mixer, plugins ──────────────────────────────────────────────

    @api.get("/rack")
    def rack() -> Any:
        return wrap(engine.studio.rack)

    @api.get("/mixer")
    def mixer() -> Any:
        return wrap(engine.studio.strips)

    @api.get("/mixer/mic")
    def mixer_mic(list: bool = False) -> Any:
        """Hearing yourself (studio/through.py): {on, track, mic, name, gain, state, level, ms,
        why}. `list`: with `mics`, every microphone there is."""
        mic = engine.studio.through
        return wrap(lambda: mic.get(mic.mics() if list else None))

    @api.post("/mixer/mic")
    def mixer_mic_set(body: JsonBody) -> Any:
        """{"on"?, "track"? (0 is the master), "mic"? (its id or name), "gain"? (dB)}: your
        microphone through a mixer track's effects, to the speakers."""
        return wrap(lambda: engine.studio.through.set(body))

    @api.get("/plugins")
    def plugins(query: str = "", kind: str | None = None, limit: int = 40) -> Any:
        """Search every effect and instrument preset FL can load."""
        return wrap(lambda: engine.studio.plugins(query, kind, max(1, min(limit, 1000))))

    @api.get("/plugins/all")
    def plugins_all(refresh: bool = False) -> Any:
        """Every plugin once: {plugins: [{kind, name, group, vst, presets, path, art, mine}],
        unscanned: [...]}. ``art`` is [width, height, version] of its picture, or null."""
        return wrap(lambda: engine.studio.all_plugins(refresh))

    @api.get("/suite")
    def suite_all() -> Any:
        """Our own plugins: {plugins: [{id, name, kind, params, presets, look}], scenes}."""
        return wrap(engine.studio.suite)

    @api.post("/suite/try")
    def suite_try(body: JsonBody) -> Any:
        """{"plugin", "preset", "knobs"?}: load one to try it, without putting it in the song."""

        def go() -> dict[str, Any]:
            here = engine.studio.here
            if not here.able:
                raise ValueError("FruityLang's plugins need Windows")
            here.show(
                str(body["plugin"]), int(body.get("preset", 0)), dict(body.get("knobs") or {})
            )
            if "demo" in body:
                if body["demo"]:
                    engine.studio.turns.hush()
                here.demo(bool(body["demo"]), float(body.get("tempo") or 120))
            return {"at": "try"}

        return wrap(go)

    @api.post("/suite/tines")
    def suite_tines(data: Upload, rate: float, step: float = 0.0) -> Any:
        """The body is a kalimba recording (32-bit floats, one channel): its notes, in seconds, how
        its tuning is off in cents, and with `step` (a sixteenth of the song) the player's own."""

        def go() -> dict[str, Any]:
            import numpy as np

            got = tines.listen(np.frombuffer(data[: len(data) // 4 * 4], "<f4"), rate)
            return got | {"step": tines.beat([n[0] for n in got["notes"]], step)}

        return wrap(go)

    @api.delete("/suite/try")
    def suite_untry() -> Any:
        return wrap(lambda: engine.studio.here.unshow() or {})

    @api.get("/suite/scope")
    def suite_scope(at: str) -> Response:
        """32-bit floats: left and right level, the beat, eight facts about the sound, then the
        last 512 samples of the wave. Empty when nothing plays there."""
        return Response(engine.studio.here.scope(at), media_type="application/octet-stream")

    @api.get("/plugins/art")
    def plugins_art(name: str, path: str = "") -> Any:
        """A plugin's picture."""
        from fruitylang.studio import art, catalog

        ours = path if any(i.path == path for i in catalog.items()) else ""
        try:
            pic, mime = art.picture(name, ours)
        except FileNotFoundError as e:
            raise HTTPException(404, str(e)) from None
        return FileResponse(pic, media_type=mime)

    @api.post("/plugins/art")
    def plugins_set_art(data: Upload, name: str) -> Any:
        """The body is a PNG, JPG, WebP or GIF: this plugin's picture from now on."""
        from fruitylang.studio import art

        return wrap(lambda: art.choose(name, data))

    @api.delete("/plugins/art")
    def plugins_drop_art(name: str) -> Any:
        """Back to the picture its maker gave it."""
        from fruitylang.studio import art

        return wrap(lambda: art.forget(name))

    @api.post("/plugins/add")
    def plugins_add(data: Upload, name: str, kind: str = "instrument") -> Any:
        """The body is a .vst3, .dll, .fst or .zip called `name`: put where FL looks for plugins."""
        return wrap(lambda: engine.studio.add_plugin(name, data, kind))

    @api.get("/plugins/params")
    def plugin_params(
        index: int, slot: int = -1, find: str = "", start: int = 0,
        all: bool = False, light: bool = False,
    ) -> Any:  # fmt: skip
        """A plugin's controls: an effect (insert, slot) or, with slot -1, a channel's synth. For
        FL's own plugins in the song also without FL; `fl`: FL has it, `here`: what plays in its
        place in FruityLang. `all`: every knob at once; with `light` only where they stand."""
        knobs = engine.studio.natives.params
        return wrap(lambda: knobs(index, slot, start, find, all, light))

    @api.post("/plugins/param")
    def plugin_set(body: JsonBody) -> Any:
        """{"index", "slot"?, "param", "value": 0..1}: heard here, kept in the song, and turned in
        FL, at once or as soon as it has the song."""
        return wrap(
            lambda: engine.studio.natives.set(
                int(body["index"]), int(body.get("slot", -1)), int(body["param"]),
                float(body["value"]),
            )
        )  # fmt: skip

    # ── other makers' VST3s, played here (studio/foreign.py) ──────────────

    @api.get("/hosted")
    def hosted(at: str) -> Any:
        """A VST3 of another maker at "ch:3" or "fx:2:0", loaded here: {name, vendor,
        instrument, params: [{index, id, name, units, steps, def, value, text}], window, fl}."""
        return wrap(lambda: engine.studio.hosted(at))

    @api.post("/hosted/knob")
    def hosted_knob(body: JsonBody) -> Any:
        """{"at", "id", "value": 0..1}: heard at once, here and in FL. Its words come back."""
        return wrap(
            lambda: engine.studio.hosted_turn(
                str(body["at"]), int(body["id"]), float(body["value"])
            )
        )

    @api.post("/hosted/window")
    def hosted_window(body: JsonBody) -> Any:
        """{"at", "on"}: the plugin's own window, on the screen or not."""
        return wrap(
            lambda: engine.studio.hosted_window(str(body["at"]), bool(body.get("on", True)))
        )

    @api.post("/hosted/dock")
    def hosted_dock(body: JsonBody) -> Any:
        """{"at", "box": {x, y, w, h, show}}: the plugin's own window inside the page, at x, y of a
        page w by h large: {w, h} in the page's own pixels, or {} when it can't be there. Then
        {"do": "dock"} on the live line moves it; silence for a few seconds hides it."""

        def put() -> Any:
            at, box = str(body["at"]), body["box"]
            if not isinstance(box, dict):
                raise ValueError("'box' says where: {x, y, w, h, show}")
            return engine.studio.dock.open(at, engine.studio.hosted_unit(at), box)

        return wrap(put)

    @api.get("/hosted/picture")
    def hosted_picture(at: str) -> Response:
        """What the docked window looks like, for when something lies over it."""
        pic = engine.studio.dock.picture(at)
        if pic is None:
            return Response(status_code=204)
        head = pic.width.to_bytes(4, "little") + pic.height.to_bytes(4, "little")
        return Response(head + pic.pixels, media_type="application/octet-stream")

    @api.get("/hosted/seen")
    def hosted_seen(at: str) -> Any:
        """{rev, window, dead}: rev goes up when its own window moved something."""
        return wrap(lambda: engine.studio.hosted_seen(at))

    @api.post("/hosted/take")
    def hosted_take(body: JsonBody) -> Any:
        """{"at"}: its state as it is now, for the song to keep ({state})."""
        return wrap(lambda: engine.studio.hosted_take(str(body["at"])))

    @api.get("/hosted/probe")
    def hosted_probe(path: str) -> Any:
        """Try a .vst3 in a process of its own: {path, sounds: [{cid, name, kind, ok, why}]}."""
        return wrap(lambda: engine.studio.hosted_probe(path))

    return api


def mount(app: Any, engine: Engine, token: str, subscribe: Any, unsubscribe: Any) -> None:
    app.include_router(build(engine, token, subscribe, unsubscribe))
    listening: set[Any] = set()

    def left() -> None:
        """No page came back: nobody could see that the microphone is still open."""
        made = getattr(engine, "_studio", None)
        if not listening and made is not None:
            made.through.off()

    @app.websocket("/api/v1/live")
    async def live(
        socket: WebSocket, token_q: str | None = Query(default=None, alias="token")
    ) -> None:
        """Realtime: FL state pushes, link changes, player position."""
        if token_q is None or not secrets.compare_digest(token_q, token):
            await socket.close(code=4401)
            return
        await socket.accept()
        q = subscribe()
        listening.add(socket)
        try:
            await socket.send_json({"event": "hello", "api": "v1", "version": __version__})
            await pass_on(socket, q, _play_notes(socket, engine))
        except Exception:
            pass
        finally:
            listening.discard(socket)
            if not listening:  # a page that is only loaded again is back before this
                last = threading.Timer(BACK, left)
                last.daemon = True
                last.start()
            unsubscribe(q)
            with contextlib.suppress(Exception):
                await socket.close()

    @app.websocket("/api/v1/levels")
    async def sound_levels(
        socket: WebSocket, token_q: str | None = Query(default=None, alias="token")
    ) -> None:
        """How loud the computer's sound is, about 40 times a second while connected: 18 bytes,
        sixteen bands from low to high, the loudness, and 255 on a beat. No sound is sent."""
        if token_q is None or not secrets.compare_digest(token_q, token):
            await socket.close(code=4401)
            return
        from fruitylang.studio import levels

        await socket.accept()
        loop, stop = asyncio.get_running_loop(), threading.Event()
        q: asyncio.Queue[bytes] = asyncio.Queue(4)

        def put(frame: bytes) -> None:
            if not q.full():
                q.put_nowait(frame)

        def send(frame: bytes) -> None:
            loop.call_soon_threadsafe(put, frame)

        threading.Thread(target=levels.watch, args=(send, stop), daemon=True).start()

        async def pump() -> None:
            while True:
                await socket.send_bytes(await q.get())

        pumping = asyncio.create_task(pump())
        try:
            while True:  # nothing is expected from the page: this ends when it goes
                await socket.receive()
        except Exception:
            pass
        finally:
            stop.set()
            pumping.cancel()

    @app.websocket("/api/v1/analyzer")
    async def analyzer_live(
        socket: WebSocket, token_q: str | None = Query(default=None, alias="token"),
        source: str = "app", notes: int = 1,
    ) -> None:  # fmt: skip
        """What plays, for the analyzer: 16-bit stereo at 44.1 kHz, and as JSON the notes in it
        ({"from", "now", "notes": [[start s, end s, pitch, velocity, part, how sure], ...]}: they
        take the place of the ones since "from", or with "fine", the studio ear's, of those between
        "from" and "to"), its beat and key. `source`: "app" (all of FruityLang), "song" (its own
        engine), "video" (its window) or "pc". Send {"notes": false}
        for the sound alone, {"precise": [from, to]} to have the studio ear go over that part."""
        if token_q is None or not secrets.compare_digest(token_q, token):
            await socket.close(code=4401)
            return
        from fruitylang.studio import analyzer

        await socket.accept()
        loop, stop, want = asyncio.get_running_loop(), threading.Event(), [bool(notes)]
        asked: list[Any] = []
        q: asyncio.Queue[bytes | dict[str, Any]] = asyncio.Queue(300)

        def put(x: bytes | dict[str, Any]) -> None:
            if not q.full():
                q.put_nowait(x)

        def send(x: bytes | dict[str, Any]) -> None:
            with contextlib.suppress(RuntimeError):  # the loop is closing
                loop.call_soon_threadsafe(put, x)

        threading.Thread(
            target=analyzer.listen, args=(source, lambda: want[0], send, send, stop, asked),
            name="fruity-analyzer", daemon=True,
        ).start()  # fmt: skip

        async def pump() -> None:
            while True:
                x = await q.get()
                await (socket.send_bytes(x) if isinstance(x, bytes) else socket.send_json(x))

        pumping = asyncio.create_task(pump())
        try:
            while True:
                said: Any = await socket.receive_json()
                if isinstance(said, dict):
                    said = cast("dict[str, Any]", said)
                    if "notes" in said:
                        want[0] = bool(said["notes"])
                    part = cast("list[Any]", said.get("precise") or [])
                    if len(part) == 2:
                        asked.append((float(part[0]), float(part[1])))
        except Exception:
            pass
        finally:
            stop.set()
            pumping.cancel()

    @app.websocket("/api/v1/dj/live")
    async def deck_live(
        socket: WebSocket, token_q: str | None = Query(default=None, alias="token"),
        source: str = "pc", dim: int = 1,
    ) -> None:  # fmt: skip
        """The sound of a program (`source`: "app:<pid>", see GET /dj/sources) or of all of them
        ("pc") for a deck: 16-bit stereo at 44.1 kHz as it plays, and as JSON its beat and key
        once they are known, or why it is over. `dim`: the program itself isn't heard meanwhile."""
        if token_q is None or not secrets.compare_digest(token_q, token):
            await socket.close(code=4401)
            return
        from fruitylang.studio import djlive

        await socket.accept()
        loop, stop = asyncio.get_running_loop(), threading.Event()
        q: asyncio.Queue[bytes | dict[str, Any]] = asyncio.Queue(400)

        def put(x: bytes | dict[str, Any]) -> None:
            if not q.full():
                q.put_nowait(x)

        def send(x: bytes | dict[str, Any]) -> None:
            with contextlib.suppress(RuntimeError):  # the loop is closing
                loop.call_soon_threadsafe(put, x)

        threading.Thread(
            target=djlive.listen, args=(source, bool(dim), send, send, stop),
            name="fruity-dj-live", daemon=True,
        ).start()  # fmt: skip

        async def pump() -> None:
            while True:
                x = await q.get()
                await (socket.send_bytes(x) if isinstance(x, bytes) else socket.send_json(x))

        pumping = asyncio.create_task(pump())
        try:
            while True:  # nothing is expected from the page: this ends when it goes
                if (await socket.receive())["type"] == "websocket.disconnect":
                    break
        except Exception:
            pass
        finally:
            stop.set()
            pumping.cancel()

    pages = Pages(WEB)

    def _web(f: Path, kind: str | None) -> Any:
        from fruitylang import mac

        fresh = {"Cache-Control": "no-store"}
        if (text := mac.served(f)) is not None:
            return Response(text, media_type=kind, headers=fresh)
        return FileResponse(f, media_type=kind, headers=fresh)

    @app.get("/studio", include_in_schema=False)
    def studio_page() -> Any:
        return Response(pages.page(), media_type="text/html", headers={"Cache-Control": "no-store"})

    @app.get("/studio/{name}", include_in_schema=False)
    def studio_file(name: str) -> Any:
        if (piece := pages.piece(name)) is not None:
            kind = "text/javascript" if name.endswith(".js") else "text/css"
            return Response(piece, media_type=kind, headers=KEEP)
        f = (WEB / name).resolve()
        if f.parent != WEB.resolve() or not f.is_file():
            raise HTTPException(404)
        # a sound worklet only starts from what is called JavaScript, whatever Windows calls it
        kind = "text/javascript" if f.suffix == ".js" else None
        return _web(f, kind or ("text/css" if f.suffix == ".css" else None))
