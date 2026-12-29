"""Start `fruityd`: ``python -m fruitylang.daemon [--fake] [--port N]``.

The CLI starts this for you. It writes its address card (port, token, pid)
to ``~/FruityLang/run/daemon.json`` once it's listening, and removes it on exit.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

from fruitylang import __version__
from fruitylang.paths import run_file

USUAL_PORT = 47821


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def usual_port() -> int:
    """The same port each time, so the Studio window remembers its settings (they are kept per
    address). Any free one if something else has it."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", USUAL_PORT))
        except OSError:
            return free_port()
    return USUAL_PORT


def write_run_file(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    for left in range(40, -1, -1):
        try:
            os.replace(tmp, path)  # atomic: the CLI never reads half a file
            return
        except PermissionError:  # Windows: something is reading the old one right now
            if not left:
                raise
            time.sleep(0.05)


def start_log() -> None:
    """Say when each thing happened: the log outlives many runs and versions."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    def ours(record: logging.LogRecord) -> bool:
        """A window or script that closed without saying goodbye is not our fault."""
        return not (record.exc_info and isinstance(record.exc_info[1], ConnectionResetError))

    logging.getLogger("asyncio").addFilter(ours)
    logging.getLogger("fruityd").warning("FruityLang %s started", __version__)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="fruityd", description="FruityLang daemon")
    ap.add_argument("--fake", action="store_true", help="run against the FakeFL simulator")
    ap.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: any free)")
    ap.add_argument("--timeout", type=float, default=2.0, help="seconds to wait for FL")
    args = ap.parse_args(argv)

    import uvicorn

    from fruitylang import ending, keeping

    keeping.begin()
    from fruitylang.cli.remote import daemon_info
    from fruitylang.daemon.engine import Engine, fake_client_factory, real_client_factory
    from fruitylang.daemon.server import create_app
    from fruitylang.setup.install import refresh_quietly
    from fruitylang.studio import suite

    running = daemon_info(fake=args.fake)
    if running is not None:  # one daemon per mode: a second would fight over the ports
        print(f"fruityd already running (pid {running.get('pid')})")
        return
    start_log()
    port = args.port or (free_port() if args.fake else usual_port())
    token = secrets.token_urlsafe(24)
    factory = fake_client_factory(args.timeout) if args.fake else real_client_factory(args.timeout)
    engine = Engine(factory, fake=args.fake)
    engine.start_watcher()
    engine.studio.mirror.start()
    if not args.fake:
        engine.studio.system.meet_claude()
        threading.Thread(
            target=suite.install_quietly, args=(engine.live,), name="fruity-plugins", daemon=True
        ).start()
        if engine.live:  # FL's side of the link is only looked after when it's used
            threading.Thread(target=refresh_quietly, name="fruity-script", daemon=True).start()
    card = run_file(fake=args.fake)

    config = uvicorn.Config(
        None,  # type: ignore[arg-type]
        host="127.0.0.1",
        port=port,
        log_level="warning",
        log_config=None,
        lifespan="on",
    )
    server = uvicorn.Server(config)

    def forget() -> None:
        with contextlib.suppress(Exception):
            current = json.loads(card.read_text(encoding="utf-8"))
            if current.get("pid") == os.getpid():
                card.unlink()

    def stop() -> None:
        ending.last_word(forget)  # a plugin or a call that hangs doesn't keep it here
        # Let the "stopping" reply go out before uvicorn closes connections.
        threading.Timer(0.2, lambda: setattr(server, "should_exit", True)).start()

    def announce() -> None:
        write_run_file(
            card,
            {
                "port": port,
                "token": token,
                "pid": os.getpid(),
                "version": __version__,
                "fake": args.fake,
                "started": time.time(),
                "python": sys.executable,
            },
        )

    def stay() -> bool:  # it was started to be there: at login, or for the link with FL
        return engine.live or os.environ.get("FRUITY_STAY") == "1"

    doors = ending.Doors(engine.studio.hush, stop, stay)
    app = create_app(engine, token, on_shutdown=stop, on_startup=announce, doors=doors)
    config.app = doors.around(app)
    doors.start()
    try:
        server.run()
    finally:
        forget()
        engine.close()
        ending.end_all()


if __name__ == "__main__":
    main()
    from fruitylang.ending import leave

    leave()
