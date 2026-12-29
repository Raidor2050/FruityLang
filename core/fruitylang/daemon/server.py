"""`fruityd`: the FastAPI front of the engine (docs/architecture.md §1).

* ``POST /rpc`` ``{"method": ..., "params": {...}}`` for the CLI.
* ``WS /ws?token=...`` streams bridge events (state pushes) for the Deck (M5).

Binds to 127.0.0.1 only. Every request must carry the token from the run
file (``X-Fruity-Token`` header, or ``token`` query for the WebSocket).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import secrets
from collections.abc import AsyncGenerator, Callable
from typing import Any

from fastapi import FastAPI, Header, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

from fruitylang import ending
from fruitylang.daemon import api_v1
from fruitylang.daemon.engine import Engine, EngineError

log = logging.getLogger("fruityd")


class RpcRequest(BaseModel):
    method: str
    params: dict[str, Any] = Field(default_factory=dict[str, Any])


def _offer(q: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
    if not q.full():  # a slow socket drops events rather than the daemon stalling
        q.put_nowait(event)


def create_app(
    engine: Engine,
    token: str,
    *,
    on_shutdown: Callable[[], None] | None = None,
    on_startup: Callable[[], None] | None = None,
    doors: ending.Doors | None = None,
) -> FastAPI:
    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        if on_startup is not None:
            on_startup()
        yield

    app = FastAPI(
        title="fruityd", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )

    @app.exception_handler(RequestValidationError)
    async def _unfit(_r: Request, e: RequestValidationError) -> JSONResponse:
        return api_v1.refuse(400, "bad_request", api_v1.in_words(e))

    @app.exception_handler(HTTPException)
    async def _http(_r: Request, e: HTTPException) -> JSONResponse:
        said = "There's nothing at that address" if e.status_code == 404 else str(e.detail)
        return api_v1.refuse(e.status_code, "not_found" if e.status_code == 404 else "http", said)

    @app.exception_handler(Exception)
    async def _broke(_r: Request, e: Exception) -> JSONResponse:
        """Anything unforeseen is said in words, not as a page nobody can read."""
        said = str(e) if isinstance(e, ImportError) and "updated while" in str(e) else ""
        return api_v1.refuse(500, "broke", said or "That went wrong inside FruityLang. Close it and "  # noqa: E501
                             f"open it again if it stays ({type(e).__name__})")  # fmt: skip

    sockets: set[asyncio.Queue[dict[str, Any]]] = set()
    loop_ref: dict[str, asyncio.AbstractEventLoop] = {}

    def forward(name: str, event: dict[str, Any]) -> None:
        loop = loop_ref.get("loop")
        if loop is None:
            return
        for q in list(sockets):
            loop.call_soon_threadsafe(_offer, q, event)

    engine.on_event(forward)

    def authorised(given: str | None) -> bool:
        return given is not None and secrets.compare_digest(given, token)

    @app.get("/pulse")
    async def _pulse() -> dict[str, bool]:
        """For the window's keepalive. Async on purpose: it needs nothing but a live event loop."""
        return {"ok": True}

    @app.post("/rpc")
    def rpc(req: RpcRequest, x_fruity_token: str | None = Header(default=None)) -> Any:
        if not authorised(x_fruity_token):
            return JSONResponse({"ok": False, "error": {"code": "unauthorised"}}, status_code=401)
        if req.method == "shutdown":
            if on_shutdown is not None:
                on_shutdown()
            return {"ok": True, "result": {"stopping": True}}
        if req.method in ("window.opened", "window.closed"):  # who has it open (ending.py)
            stays, pid = True, int(req.params.get("pid", 0))
            if doors is not None and req.method == "window.opened":
                stays = doors.opened(pid)
            elif doors is not None:
                doors.closed(pid)
            return {"ok": True, "result": {"stays": stays}}
        try:
            return {"ok": True, "result": engine.dispatch(req.method, req.params)}
        except EngineError as e:
            return {"ok": False, "error": e.as_dict()}
        except (ValueError, FileNotFoundError) as e:  # what was asked for doesn't fit: say so
            message = re.sub(r"^edit 1: ", "", str(e))
            return {"ok": False, "error": {"code": "bad_args", "message": message}}
        except Exception as e:  # a bug: still answer in JSON, and keep it in the log
            log.exception("rpc %s failed", req.method)
            return {
                "ok": False,
                "error": {
                    "code": "internal",
                    "message": f"FruityLang hit a bug: {type(e).__name__}: {e}",
                    "hint": "Details are in ~/FruityLang/run/daemon.log.",
                },
            }

    @app.websocket("/ws")
    async def ws(
        socket: WebSocket, token_q: str | None = Query(default=None, alias="token")
    ) -> None:
        if not authorised(token_q):
            await socket.close(code=4401)
            return
        await socket.accept()
        loop_ref["loop"] = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        sockets.add(q)
        try:
            await api_v1.pass_on(socket, q)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            sockets.discard(q)
            with contextlib.suppress(Exception):
                await socket.close()

    def subscribe() -> asyncio.Queue[dict[str, Any]]:
        loop_ref["loop"] = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        sockets.add(q)
        return q

    api_v1.mount(app, engine, token, subscribe, sockets.discard)
    return app
