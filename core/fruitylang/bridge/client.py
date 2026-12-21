"""Daemon-side bridge client: talks to device_FruityLang.py over SysEx.

* Requests go through shared memory where both sides have it, with one short MIDI message to
  say so (see ``wire.Box``); SysEx is for scripts from before 0.8.0 and other systems.
* Requests are matched to responses by ``reqId``; each waits up to
  ``timeout`` (2 s by default). Only read-only ops are retried.
* The handshake (``hello``) reports the script version, API version and the
  ops the script knows. The client refuses ops the script doesn't know, and
  ops the capability table says this API version can't run.
* A heartbeat marks the link *stale* after 3 missed pings.
* Auto-recovery: if the script reloads (FL restart, "Reload script") it
  sends a ``ready`` event and the next request re-handshakes first. If a
  request times out, the transport is reopened once (ports may have come back).
"""

from __future__ import annotations

import contextlib
import itertools
import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from fruitylang import __version__
from fruitylang.bridge import wire
from fruitylang.ops.capabilities import BY_OP

DEFAULT_TIMEOUT = 2.0
HEARTBEAT_INTERVAL = 1.0
MISSED_BEATS_STALE = 3
READ_ONLY_OPS = frozenset({"hello", "transport.get_state"})
READ_RETRIES = 1


BYE_QUIET = 5.0  # FL is closing or reloading the script: a message now could hold it up
HELLO_WAIT = 0.7  # an old script doesn't know the box: ask again by SysEx after this


class Transport(Protocol):
    box: wire.Box | None  # None: everything goes by SysEx

    def open(self, on_frame: Callable[[bytes], None]) -> None: ...
    def send(self, frame: bytes) -> None: ...
    def signal(self, slot: int, low: int) -> None: ...
    def close(self) -> None: ...
    def reopen(self) -> None: ...


class LinkState(StrEnum):
    DOWN = "down"  # never connected, or closed
    LINKED = "linked"
    STALE = "stale"  # connected once, but heartbeats are being missed


class BridgeError(Exception):
    """FL answered with an error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class BridgeTimeout(BridgeError):
    def __init__(self, what: str) -> None:
        super().__init__("timeout", f"FL isn't answering ({what}).")


class Unsupported(BridgeError):
    def __init__(self, op: str, reason: str) -> None:
        super().__init__("unsupported", f"{op}: {reason}")
        self.op = op


@dataclass(frozen=True)
class LinkInfo:
    script_version: str
    proto: int
    api: int
    fl_version: str
    ops: frozenset[str]


class BridgeClient:
    def __init__(self, transport: Transport, *, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.transport = transport
        self.timeout = timeout
        self.link: LinkInfo | None = None
        self.state: dict[str, Any] | None = None  # last pushed or fetched state
        self._reasm = wire.Reassembler()
        self._pending: dict[int, Future[Any]] = {}
        self._lock = threading.Lock()
        self._ids = itertools.cycle(range(1, wire.MAX_REQ_ID + 1))
        self._needs_handshake = True
        self._open = False
        self._listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._missed = 0
        self._slots: queue.SimpleQueue[int] = queue.SimpleQueue()
        for slot in range(wire.SLOTS):
            self._slots.put(slot)
        self._boxed = True  # until a script turns out not to know it
        self._knows_box = False  # it has answered that way: never by SysEx again
        self._quiet = 0.0  # say nothing to FL before this moment
        self._hb_stop = threading.Event()
        self._hb_thread: threading.Thread | None = None
        self.last_pong: float | None = None
        self._heard = 0.0  # when FL last answered anything

    # ── connection ───────────────────────────────────────────────────────

    def connect(self) -> LinkInfo:
        if not self._open:
            self.transport.open(self._on_frame)
            self._open = True
        return self.handshake()

    def handshake(self) -> LinkInfo:
        hello: dict[str, Any] = {
            "op": "hello",
            "args": {"proto": wire.PROTOCOL_VERSION, "client": __version__},
        }
        result: Any = None
        self._boxed = self.transport.box is not None
        if self._boxed:
            wait = self.timeout if self._knows_box else min(HELLO_WAIT, self.timeout)
            try:
                reply: Any = self._roundtrip(wire.T_REQUEST, hello, wait)
                result = reply.get("result") if isinstance(reply, dict) else None  # pyright: ignore
                self._knows_box = True
            except BridgeTimeout:
                if self._knows_box:
                    raise BridgeTimeout("hello") from None
                self._boxed = False  # an old script, or FL is busy: SysEx tells
        if result is None:
            result = self._request("hello", hello["args"])
        if not isinstance(result, dict):
            raise BridgeError("bad_response", "handshake returned no info")
        info: dict[str, Any] = result  # pyright: ignore[reportUnknownVariableType]
        if info.get("box") and self.transport.box is not None:
            self._boxed = self._knows_box = True  # it was only busy
        self.link = LinkInfo(
            script_version=str(info.get("script", "?")),
            proto=int(info.get("proto", 0)),
            api=int(info.get("api", 0)),
            fl_version=str(info.get("fl", "")),
            ops=frozenset(str(o) for o in info.get("ops", [])),
        )
        self._needs_handshake = False
        self._missed = 0
        return self.link

    def close(self) -> None:
        self.stop_heartbeat()
        if self._open:
            self.transport.close()
            self._open = False
        self.link = None
        self._fail_pending(BridgeError("closed", "bridge closed"))

    @property
    def ready(self) -> bool:
        """Linked, with nothing to set up before the next request."""
        return self._open and self.link is not None and not self._needs_handshake

    @property
    def link_state(self) -> LinkState:
        if not self._open or self.link is None:
            return LinkState.DOWN
        return LinkState.STALE if self._missed >= MISSED_BEATS_STALE else LinkState.LINKED

    def on_event(self, listener: Callable[[str, dict[str, Any]], None]) -> None:
        self._listeners.append(listener)

    # ── requests ─────────────────────────────────────────────────────────

    def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        """Run one op in FL and return its result."""
        if self._needs_handshake or self.link is None:
            self.connect()
        assert self.link is not None
        self._check_supported(op, self.link)
        try:
            return self._request(op, args or {})
        except BridgeTimeout:
            # Ports may have dropped, or FL restarted. Reopen now and re-handshake on
            # the next call. Writes are never re-sent: FL may have applied them.
            self._recover()
            raise

    def get_state(self) -> dict[str, Any]:
        state = self.call("transport.get_state")
        self.state = state
        return state

    def ping(self) -> float:
        """Round-trip time to the device script, in seconds."""
        started = time.perf_counter()
        self._roundtrip(wire.T_PING, None, self.timeout)
        self.last_pong = time.monotonic()
        return time.perf_counter() - started

    def _check_supported(self, op: str, link: LinkInfo) -> None:
        if op not in link.ops:
            raise Unsupported(
                op,
                f"the installed FruityLang script ({link.script_version}) doesn't know it. "
                "Run `fruity setup` to update it.",
            )
        cap = BY_OP.get(op)
        if cap is not None and not cap.available(link.api):
            raise Unsupported(op, f"needs FL scripting API {cap.min_api}, this FL has {link.api}.")

    def _recover(self) -> None:
        self._needs_handshake = True
        with contextlib.suppress(Exception):  # ports still missing: the next call retries
            self.transport.reopen()

    def _request(self, op: str, args: dict[str, Any]) -> Any:
        attempts = 1 + (READ_RETRIES if op in READ_ONLY_OPS else 0)
        for attempt in range(attempts):
            try:
                reply = self._roundtrip(wire.T_REQUEST, {"op": op, "args": args}, self.timeout)
            except BridgeTimeout:
                if attempt + 1 == attempts:
                    raise BridgeTimeout(op) from None
                continue
            if not isinstance(reply, dict):
                return None
            body: dict[str, Any] = reply  # pyright: ignore[reportUnknownVariableType]
            return body.get("result")
        raise AssertionError("unreachable")

    def _roundtrip(self, msg_type: int, payload: object, timeout: float) -> Any:
        future: Future[Any] = Future()
        with self._lock:
            req_id = next(self._ids)
            self._pending[req_id] = future
        box = self.transport.box if self._boxed else None
        slot: int | None = None
        try:
            if time.monotonic() < self._quiet:
                raise BridgeTimeout("FL is closing or restarting the script")
            if box is not None and msg_type == wire.T_PING:
                self.transport.signal(wire.PING_SLOT, req_id & 0x7F)
            else:
                if box is not None:
                    slot = self._free_slot(timeout)
                if box is None or slot is None:
                    for frame in wire.encode(msg_type, req_id, payload):
                        self.transport.send(frame)
                elif box.put(wire.TO_FL, slot, msg_type, req_id, payload):
                    self.transport.signal(slot, req_id & 0x7F)
                else:
                    raise BridgeError("too_large", "That's too much for FL in one go")
            return future.result(timeout=timeout)
        except FutureTimeout:
            if box is not None and slot is not None:
                box.withdraw(slot, req_id)  # FL must not do it later, when nobody expects it
            raise BridgeTimeout(f"no reply in {timeout:.1f} s") from None
        finally:
            with self._lock:
                self._pending.pop(req_id, None)
            if slot is not None:
                self._slots.put(slot)

    def _free_slot(self, timeout: float) -> int:
        try:
            return self._slots.get(timeout=timeout)
        except queue.Empty:
            raise BridgeTimeout("too many requests at once") from None

    def _on_signal(self, slot: int, low: int) -> None:
        """FL says an answer is in a slot, or answers a ping."""
        if slot == wire.PING_SLOT:
            with self._lock:
                waiting = [f for i, f in self._pending.items() if i & 0x7F == low]
            for future in waiting[-1:]:
                if not future.done():
                    future.set_result(None)
            return
        box = self.transport.box
        with contextlib.suppress(wire.WireError, ValueError):
            got = box.take(wire.TO_APP, slot, low) if box is not None else None
            if got is not None:
                self._settle(*got)

    # ── incoming ─────────────────────────────────────────────────────────

    def _on_frame(self, sysex: bytes) -> None:
        """Called from the transport's thread for every SysEx frame."""
        if not wire.is_ours(sysex):
            return
        if len(sysex) == 8 and sysex[4] == wire.TO_APP:
            self._on_signal(sysex[5], sysex[6])
            return
        try:
            message = self._reasm.feed(sysex)
        except wire.WireError:
            return
        if message is None:
            return
        _version, msg_type, req_id, payload = message
        if msg_type == wire.T_PING:
            msg_type = wire.T_PONG  # scripts before 0.2.1 answered a ping with T_PING
        if msg_type in (wire.T_REQUEST,):
            return  # our own request echoed back: nothing to do here
        if msg_type == wire.T_EVENT:
            self._handle_event(payload)
            return
        self._settle(msg_type, req_id, payload)

    def _settle(self, msg_type: int, req_id: int, payload: object) -> None:
        with self._lock:
            future = self._pending.get(req_id)
        self._heard = time.monotonic()
        if future is None or future.done():
            return  # late reply to a request that already timed out
        if msg_type == wire.T_ERROR:
            err: dict[str, Any] = payload if isinstance(payload, dict) else {}  # pyright: ignore[reportUnknownVariableType]
            future.set_exception(
                BridgeError(str(err.get("code", "fl_error")), str(err.get("message", "")))
            )
        else:
            future.set_result(payload)

    def _handle_event(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        event: dict[str, Any] = payload  # pyright: ignore[reportUnknownVariableType]
        name = str(event.get("event", ""))
        if name == "state" and isinstance(event.get("data"), dict):
            self.state = event["data"]
        elif name in ("ready", "bye"):
            self._needs_handshake = True  # script (re)loaded or unloading
            self._quiet = time.monotonic() + BYE_QUIET if name == "bye" else 0.0
        for listener in list(self._listeners):
            listener(name, event)

    def _fail_pending(self, exc: BaseException) -> None:
        with self._lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for f in pending:
            if not f.done():
                f.set_exception(exc)

    # ── heartbeat ────────────────────────────────────────────────────────

    def start_heartbeat(self, interval: float = HEARTBEAT_INTERVAL) -> None:
        if self._hb_thread is not None:
            return
        self._hb_stop.clear()
        self._hb_thread = threading.Thread(
            target=self._heartbeat, args=(interval,), name="fruity-heartbeat", daemon=True
        )
        self._hb_thread.start()

    def stop_heartbeat(self) -> None:
        self._hb_stop.set()
        if self._hb_thread is not None:
            self._hb_thread.join(timeout=2)
        self._hb_thread = None

    def _heartbeat(self, interval: float) -> None:
        while not self._hb_stop.wait(interval):
            if not self._missed and time.monotonic() - self._heard < interval:
                self.last_pong = self._heard
                continue
            try:
                self._roundtrip(wire.T_PING, None, min(interval, self.timeout))
                if self._missed >= MISSED_BEATS_STALE:
                    self._needs_handshake = True  # came back: re-handshake on next call
                self._missed = 0
                self.last_pong = time.monotonic()
            except BridgeTimeout:
                self._missed += 1


class FakeTransport:
    """Connects a BridgeClient to an in-process FakeFL."""

    def __init__(self, fake: Any, box: wire.Box | None = None) -> None:
        self.fake = fake
        self.box = box
        self.reopens = 0

    def open(self, on_frame: Callable[[bytes], None]) -> None:
        self.fake.connect_output(on_frame)
        self.fake.start()

    def send(self, frame: bytes) -> None:
        self.fake.receive(frame)

    def signal(self, slot: int, low: int) -> None:
        self.fake.receive(bytes([wire.TO_FL, slot, low]))

    def close(self) -> None:
        self.fake.connect_output(None)

    def reopen(self) -> None:
        self.reopens += 1
