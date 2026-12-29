"""The Mix/DJ tab's listeners: processes of their own that take one song after another.

A listener stays for a while when it is done, so the next song needn't wait for one to start.
What it finds is written down beside the crate under the song's own fingerprint: a song is
listened to once, and known again wherever its file goes. Nothing leaves this computer.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import secrets
import subprocess
import sys
import time
from multiprocessing import connection
from pathlib import Path
from typing import Any

from fruitylang import ending

log = logging.getLogger("fruitylang.dj")

SLOW = 240  # seconds: no song takes this long, so something is stuck
STAY = 90  # seconds a listener waits for more


def crew() -> int:
    """How many listen at once: every core but one, which is for the music and the screen."""
    return max(1, min(6, (os.cpu_count() or 2) - 1))


def fingerprint(path: Path) -> str:
    """The same for the same sound file, whatever it is called and wherever it is."""
    size, piece = path.stat().st_size, 1 << 16
    h = hashlib.blake2b(str(size).encode(), digest_size=12)
    with path.open("rb") as f:
        for at in (0, size // 2, max(0, size - piece * 2)):
            f.seek(at)
            h.update(f.read(piece))
    return h.hexdigest()


def put(path: Path, row: Any) -> None:
    """Written whole or not at all."""
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(3)}.tmp")
    tmp.write_text(json.dumps(row), encoding="utf-8")
    for _ in range(20):  # someone may be reading it this very moment
        try:
            tmp.replace(path)
            return
        except OSError:
            time.sleep(0.02)
    with contextlib.suppress(OSError):
        tmp.unlink()


# ── in the other process ──────────────────────────────────────────────────


def listen(item: dict[str, Any], keep: Path) -> dict[str, Any]:
    """{"path", "print", "tempo"?, "first"?} -> what djlook knows of it, or {"error"}."""
    from fruitylang.studio import djlook

    path, at = Path(item["path"]), keep / item["print"]
    try:
        names, cover = djlook.tags(path)
        row, wave = djlook.whole(djlook.sound(path), item.get("tempo"), item.get("first"))
        at.with_suffix(".wave").write_bytes(wave)
        if cover:
            at.with_suffix(".cover").write_bytes(cover)
        row = {**row, "v": djlook.VERSION, "tags": names, "cover": bool(cover)}
        put(at.with_suffix(".json"), row)
        return row
    except ValueError as e:
        return {"error": str(e), "v": djlook.VERSION}
    except Exception as e:
        log.exception("looking at %s", path.name)
        return {"error": f"{path.name} can't be read ({type(e).__name__})", "v": djlook.VERSION}


def stay(job: dict[str, Any]) -> int:
    """A listener's life: songs come through a pipe that only FruityLang has the key to."""
    keep = Path(job["keep"])
    key = bytes.fromhex(job["key"])
    with connection.Listener(job["pipe"], authkey=key) as door, door.accept() as line:
        import soundfile  # noqa: F401

        from fruitylang.studio import djlook, stems  # noqa: F401

        with contextlib.suppress(EOFError, OSError):
            while True:
                item = json.loads(line.recv_bytes())
                line.send_bytes(json.dumps(listen(item, keep)).encode())
    return 0


# ── from here ─────────────────────────────────────────────────────────────


class Ear:
    """One listener, as seen from FruityLang."""

    def __init__(self, room: Path, keep: Path) -> None:
        key, name = secrets.token_hex(24), f"fruity-{secrets.token_hex(8)}"
        pipe = rf"\\.\pipe\{name}" if sys.platform == "win32" else f"/tmp/{name}"  # these are short
        job = room / f"job-{time.time_ns()}-{key[:4]}.json"
        put(job, {"do": "stay", "pipe": pipe, "key": key, "keep": str(keep)})
        me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
        quiet = 0
        if sys.platform == "win32":
            quiet = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        # one core each: several that each want all of them only stand in each other's way
        env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
        self.proc = ending.run(
            [sys.executable, *me, "--dj", str(job)], creationflags=quiet, close_fds=True, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            end = time.monotonic() + 60
            while True:
                try:
                    self.line = connection.Client(pipe, authkey=bytes.fromhex(key))
                    return
                except (FileNotFoundError, ConnectionRefusedError):
                    if self.proc.poll() is not None or time.monotonic() > end:
                        ending.end(self.proc)
                        raise RuntimeError("The listener didn't start") from None
                    time.sleep(0.03)
        finally:
            with contextlib.suppress(OSError):
                job.unlink()

    def ask(self, item: dict[str, Any], over: Any) -> dict[str, Any]:
        self.line.send_bytes(json.dumps(item).encode())
        end = time.monotonic() + SLOW
        while not self.line.poll(0.25):
            if over():
                raise EOFError
            if time.monotonic() > end:
                raise TimeoutError
        return json.loads(self.line.recv_bytes())

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.line.close()  # it goes when nobody is there any more
