"""Talk to `fruityd` from the CLI, starting it if needed. Stdlib only (decision D8).

The daemon's address card (``~/FruityLang/run/daemon.json``) gives its port
and token. If the card is missing or stale, we start the daemon in the
background and wait for it to answer.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import sys
import time
from typing import TYPE_CHECKING, Any

from fruitylang import __version__
from fruitylang.paths import daemon_log_str, run_file_str

if TYPE_CHECKING:
    from collections.abc import Callable

START_TIMEOUT = 180.0  # it ends at once if the program does; unpacking on a slow PC takes long


class RpcError(Exception):
    def __init__(
        self, code: str, message: str, hint: str | None = None, data: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.data = data or {}


if TYPE_CHECKING:
    Rpc = Callable[[str, dict[str, Any]], dict[str, Any]]

_override: dict[str, Rpc] = {}


def set_rpc(rpc: Rpc | None, *, fake: bool = False) -> None:
    """Tests: route every RPC to an in-process engine instead of a daemon."""
    key = "fake" if fake else "real"
    if rpc is None:
        _override.pop(key, None)
    else:
        _override[key] = rpc


def read_card(fake: bool) -> dict[str, Any] | None:
    try:
        with open(run_file_str(fake=fake), encoding="utf-8") as f:
            card = json.load(f)
    except (OSError, ValueError):
        return None
    return card if isinstance(card, dict) else None  # pyright: ignore[reportUnknownVariableType]


LOCALHOST = b"127.0.0.1"  # bytes: a str host makes Python load the idna codec (~7 ms)


def _connect(port: int, timeout: float) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((LOCALHOST, port))  # pyright: ignore[reportArgumentType]
    except OSError:
        s.close()
        raise
    return s


def pulse(card: dict[str, Any], timeout: float) -> str:
    """ "alive"; "stuck": takes the call and says nothing; "gone": nobody is there."""
    try:
        s = _connect(int(card["port"]), timeout)
    except TimeoutError:
        return "stuck"
    except (OSError, KeyError, ValueError):
        return "gone"
    with s:
        try:
            s.sendall(b"GET /pulse HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            return "alive" if s.recv(64).startswith(b"HTTP/") else "gone"
        except TimeoutError:
            return "stuck"
        except OSError:
            return "gone"


def put(card: dict[str, Any], path: str, body: bytes) -> dict[str, Any]:
    return _post(int(card["port"]), str(card["token"]), body, 15.0, f"PUT {path}")


def _post(
    port: int, token: str, body: bytes, timeout: float, what: str = "POST /rpc"
) -> dict[str, Any]:
    with _connect(port, timeout) as s:
        s.sendall(
            what.encode() + b" HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
            b"X-Fruity-Token: " + token.encode() + b"\r\nConnection: close\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
        )
        chunks: list[bytes] = []
        while True:
            data = s.recv(65536)
            if not data:
                break
            chunks.append(data)
    raw = b"".join(chunks)
    head, _, payload = raw.partition(b"\r\n\r\n")
    if b"chunked" in head.lower():
        payload = _dechunk(payload)
    status = int(head.split(b" ", 2)[1]) if head.startswith(b"HTTP/") else 0
    if status == 401:
        raise RpcError("unauthorised", "The daemon refused our token.", "Run `fruity daemon stop`.")
    try:
        reply: Any = json.loads(payload or b"{}")
    except ValueError:
        raise RpcError(
            "daemon_error",
            f"The daemon sent an unreadable reply (HTTP {status}).",
            "See ~/FruityLang/run/daemon.log, or run `fruity daemon stop` and try again.",
        ) from None
    return reply if isinstance(reply, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def _dechunk(data: bytes) -> bytes:
    out = b""
    while data:
        size_line, _, data = data.partition(b"\r\n")
        size = int(size_line.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += data[:size]
        data = data[size + 2 :]
    return out


def _alive(card: dict[str, Any], timeout: float = 1.0) -> bool:
    try:
        reply = _post(int(card["port"]), str(card["token"]), b'{"method":"ping"}', timeout)
    except (OSError, ValueError, KeyError, RpcError):
        return False
    return bool(reply.get("ok"))


def start_daemon(*, fake: bool) -> dict[str, Any]:
    """Start `fruityd` in the background and wait until it answers."""
    import subprocess

    log = daemon_log_str(fake=fake)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    _rotate(log)
    env = dict(os.environ)
    if getattr(sys, "frozen", False):  # FruityLang.exe runs its own daemon mode
        cmd = [sys.executable, "--daemon", *(["--fake"] if fake else [])]
        # A one-file build unpacks to a temp folder that dies with this process. Without
        # this, the daemon would reuse (and then lose) our folder instead of unpacking its own.
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    else:
        cmd = [sys.executable, "-m", "fruitylang.daemon", *(["--fake"] if fake else [])]
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        # Not DETACHED_PROCESS: with it a venv's python.exe, which starts the real one as a
        # child, would give that child a command window of its own.
        flags = 0x00000200 | 0x08000000  # NEW_GROUP | NO_WINDOW
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    spawned = time.time() - 1.0  # card clocks are wall time; allow for coarse timers
    with open(log, "ab") as out:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, **kwargs
        )
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        card = read_card(fake)
        # Match by start time, not pid: on Windows a venv's python.exe is a launcher
        # that runs the real interpreter as a child process with its own pid.
        if card and float(card.get("started", 0)) >= spawned and _alive(card, 0.5):
            return card
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    card = read_card(fake)  # ours stepped aside for one that was started at the same moment
    if card and _alive(card, 2.0):
        return card
    raise RpcError(
        "daemon_start",
        "The FruityLang daemon didn't start.",
        f"See {log} for why.",
    )


LOG_LIMIT = 1_000_000


def _rotate(log: str) -> None:
    """Keep the daemon log under ~1 MB: the old one becomes daemon.log.1."""
    try:
        if os.path.getsize(log) > LOG_LIMIT:
            os.replace(log, log + ".1")
    except OSError:
        pass


def ensure_daemon(*, fake: bool, same_version: bool = False) -> dict[str, Any]:
    """The running daemon's card, starting one if needed.

    `same_version` (the Studio) replaces a daemon left over from before an update.
    """
    card = read_card(fake)
    if card and _alive(card):
        if not same_version or card.get("version") == __version__:
            return card
        stop_daemon(fake=fake)
    elif card and pulse(card, 1.0) != "gone":  # it's there but slow, or stuck for good
        if pulse(card, 8.0) == "alive" and _alive(card, 8.0):
            return ensure_daemon(fake=fake, same_version=same_version)
        end_stuck(card)
    return start_daemon(fake=fake)


def same_program(running: str, noted: str) -> bool:
    """An update renames the running program: FruityLang.exe becomes FruityLang.old.exe."""
    stem = noted.lower().split(".")[0]
    return bool(stem) and running.lower().startswith(stem)


def end_stuck(card: dict[str, Any]) -> bool:
    """End a daemon that no longer answers. Only a program of the kind that wrote the card."""
    if os.name != "nt":
        with contextlib.suppress(OSError, ValueError, KeyError):
            os.kill(int(card["pid"]), 9)
            return True
        return False
    import subprocess

    from fruitylang.flproc import image_path

    try:
        pid, kind = int(card["pid"]), os.path.basename(str(card["python"]))
    except (KeyError, ValueError):
        return False
    if not same_program(os.path.basename(image_path(pid)), kind):
        return False  # it's gone, and something else has its number now
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, check=False,
                   creationflags=0x08000000)  # fmt: skip
    return True


def call(
    method: str, params: dict[str, Any] | None = None, *, fake: bool = False, timeout: float = 30.0
) -> dict[str, Any]:
    """One RPC. Returns the result, or raises ``RpcError`` with the daemon's message and fix."""
    params = params or {}
    override = _override.get("fake" if fake else "real")
    if override is not None:
        return override(method, params)
    card = ensure_daemon(fake=fake)
    body = json.dumps({"method": method, "params": params}).encode()
    try:
        reply = _post(int(card["port"]), str(card["token"]), body, timeout)
    except OSError:
        card = start_daemon(fake=fake)  # it died between the check and the call
        reply = _post(int(card["port"]), str(card["token"]), body, timeout)
    if reply.get("ok"):
        result = reply.get("result")
        return result if isinstance(result, dict) else {}  # pyright: ignore[reportUnknownVariableType]
    err: dict[str, Any] = reply.get("error") or {}
    extra = {k: v for k, v in err.items() if k not in ("code", "message", "hint")}
    raise RpcError(
        str(err.get("code", "error")), str(err.get("message", "")), err.get("hint"), extra
    )


def window_opened(*, fake: bool) -> bool:
    """Tell the engine whose window it plays for: it ends when that is gone. False: it's ending
    already."""
    try:
        return bool(call("window.opened", {"pid": os.getpid()}, fake=fake).get("stays", True))
    except (OSError, RpcError):
        return True


def window_closed(*, fake: bool) -> None:
    card = read_card(fake)
    if card:
        body = json.dumps({"method": "window.closed", "params": {"pid": os.getpid()}}).encode()
        with contextlib.suppress(OSError, ValueError, KeyError, RpcError):
            _post(int(card["port"]), str(card["token"]), body, 3.0)


def stop_daemon(*, fake: bool) -> bool:
    """Ask it to end. One that doesn't is ended: after an update, the old one must not stay."""
    card = read_card(fake)
    if not card or (not _alive(card) and pulse(card, 5.0) == "gone"):
        return False
    with contextlib.suppress(OSError, RpcError):
        _post(int(card["port"]), str(card["token"]), b'{"method":"shutdown"}', 10.0)
    deadline = time.monotonic() + 8
    while _listening(int(card["port"])):
        if time.monotonic() > deadline:
            return end_stuck(card)
        time.sleep(0.05)
    return True


def _listening(port: int) -> bool:
    try:
        with _connect(port, 0.3):
            return True
    except OSError:
        return False


def daemon_info(*, fake: bool) -> dict[str, Any] | None:
    card = read_card(fake)
    if card and _alive(card):
        return {k: v for k, v in card.items() if k != "token"}
    return None
