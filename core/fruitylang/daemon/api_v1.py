"""FruityLang API v1: REST + a realtime WebSocket over the FL bridge.

Every route needs the daemon token (``X-Fruity-Token`` header, or ``?token=`` for the
WebSocket). See docs/api.md. The studio UI (``/studio``) is static and gets the token in the
URL fragment, which browsers never send to a server.
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, WebSocket
from fastapi.responses import FileResponse, JSONResponse

from fruitylang import __version__
from fruitylang.daemon.engine import Engine, EngineError

JsonBody = Annotated[dict[str, Any], Body()]
OptBody = Annotated[dict[str, Any] | None, Body()]

WEB = Path(__file__).resolve().parent.parent / "studio" / "web"
CHANNEL_FIELDS = {
    "name": ("channels.set_name", "name"),
    "color": ("channels.set_color", "color"),
    "volume": ("channels.set_volume", "volume"),
    "pan": ("channels.set_pan", "pan"),
    "mute": ("channels.mute", "value"),
    "solo": ("channels.solo", "value"),
    "insert": ("channels.route_to_mixer", "insert"),
}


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
            return JSONResponse(
                {"ok": False, "error": {"code": "bad_request", "message": str(e)}}, status_code=400
            )

    # ── link ──────────────────────────────────────────────────────────────

    @api.get("/status")
    def status() -> Any:
        return wrap(lambda: {**engine.status(), "api": "v1", "version": __version__})

    @api.get("/fl")
    def fl() -> Any:
        """FL's project as FL sees it: channels, patterns, mixer and playlist counts."""

        def read() -> dict[str, Any]:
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

    @api.post("/transport/play")
    def play(body: OptBody = None) -> Any:
        """{"mode": "song"|"pattern", "start": bar, "pattern": id}: the live player."""
        body = body or {}

        def go() -> dict[str, Any]:
            engine.studio.player.play(
                str(body.get("mode", "song")), int(body.get("start", 0)), body.get("pattern")
            )
            return {"playing": True}

        return wrap(go)

    @api.post("/transport/stop")
    def stop() -> Any:
        return wrap(lambda: engine.studio.player.stop() or {"playing": False})

    @api.post("/transport/tempo")
    def tempo(body: JsonBody) -> Any:
        return wrap(lambda: engine.op("transport.set_tempo", {"bpm": float(body["bpm"])}))

    # ── channels ──────────────────────────────────────────────────────────

    @api.patch("/channels/{index}")
    def channel(index: int, body: JsonBody) -> Any:
        """Change name/color/volume/pan/mute/solo/insert of an FL channel (undoable)."""

        def apply() -> list[Any]:
            out: list[Any] = []
            for key, value in body.items():
                if key not in CHANNEL_FIELDS:
                    raise ValueError(f"unknown channel field '{key}'")
                op_name, arg = CHANNEL_FIELDS[key]
                out.append(engine.op(op_name, {"index": index, arg: value}))
            return out

        return wrap(apply)

    @api.post("/channels/{index}/editor")
    def editor(index: int) -> Any:
        """Open the channel's plugin window in FL."""
        return wrap(lambda: engine.raw("channels.show_editor", {"index": index}))

    @api.post("/channels/{index}/preview")
    def preview(index: int, body: OptBody = None) -> Any:
        body = body or {}
        args = {"index": index, "note": int(body.get("note", 60)), "velocity": 100}
        return wrap(lambda: engine.raw("channels.trigger_note", args))

    # ── studio project ────────────────────────────────────────────────────

    @api.get("/studio")
    def studio_get() -> Any:
        return wrap(engine.studio.get)

    @api.put("/studio")
    def studio_put(body: JsonBody) -> Any:
        return wrap(lambda: engine.studio.put(body))

    # ── sound library ─────────────────────────────────────────────────────

    @api.get("/library")
    def library(refresh: bool = False) -> Any:
        return wrap(lambda: engine.studio.library(refresh=refresh))

    @api.post("/assistant")
    def assistant(body: JsonBody) -> Any:
        """Natural language: {"prompt": "..."} runs your Claude Code session on the project."""
        from fruitylang.studio.assistant import ask

        return wrap(lambda: ask(str(body.get("prompt", "")).strip() or "What's in my project?"))

    @api.post("/library/load")
    def load(body: JsonBody) -> Any:
        """Add a library sound to FL's channel rack as a new channel."""
        return wrap(lambda: engine.studio.load(str(body["path"])))

    return api


def mount(app: Any, engine: Engine, token: str, subscribe: Any, unsubscribe: Any) -> None:
    app.include_router(build(engine, token, subscribe, unsubscribe))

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
        try:
            await socket.send_json({"event": "hello", "api": "v1", "version": __version__})
            while True:
                await socket.send_json(await q.get())
        except Exception:
            pass
        finally:
            unsubscribe(q)
            with contextlib.suppress(Exception):
                await socket.close()

    @app.get("/studio", include_in_schema=False)
    def studio_page() -> Any:
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/studio/{name}", include_in_schema=False)
    def studio_file(name: str) -> Any:
        f = (WEB / name).resolve()
        if f.parent != WEB.resolve() or not f.is_file():
            raise HTTPException(404)
        return FileResponse(f, headers={"Cache-Control": "no-store"})
