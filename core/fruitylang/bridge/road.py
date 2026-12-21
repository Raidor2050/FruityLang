"""Who is next to talk to FL, and how the traffic is doing. The rules are in `rules.py`."""

from __future__ import annotations

import contextlib
import threading
import time
from collections import deque
from collections.abc import Callable, Generator
from typing import Any

from fruitylang.bridge.rules import NEWEST_EVERY, PATIENCE, Lane

Call = tuple[str, dict[str, Any]]


class Turns:
    """An RLock with a queue in lanes: the lowest lane goes first, then whoever came first. Who
    has waited longer than PATIENCE goes before everyone, so a busy lane can't shut one out."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._owner: int | None = None
        self._depth = 0
        self._came = 0
        self._waiting: list[tuple[int, int, float]] = []  # lane, number, since
        self._as = threading.local()

    @contextlib.contextmanager
    def lane(self, lane: Lane) -> Generator[None]:
        """What this thread asks for in here is of that lane."""
        was = getattr(self._as, "lane", Lane.PAGE)
        self._as.lane = lane
        try:
            yield
        finally:
            self._as.lane = was

    def _first(self) -> tuple[int, int, float]:
        now = time.monotonic()
        late = [w for w in self._waiting if now - w[2] > PATIENCE]
        return min(late, key=lambda w: w[1]) if late else min(self._waiting)

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        me = threading.get_ident()
        with self._cond:
            if self._owner == me:
                self._depth += 1
                return True
            if self._owner is None and not self._waiting:
                self._owner, self._depth = me, 1
                return True
            if not blocking:
                return False
            self._came += 1
            mine = (int(getattr(self._as, "lane", Lane.PAGE)), self._came, time.monotonic())
            self._waiting.append(mine)
            end = None if timeout < 0 else time.monotonic() + timeout
            try:
                while self._owner is not None or self._first() is not mine:
                    left = PATIENCE if end is None else min(PATIENCE, end - time.monotonic())
                    if left <= 0:
                        return False
                    self._cond.wait(left)
                self._owner, self._depth = me, 1
                return True
            finally:
                self._waiting.remove(mine)
                if self._owner != me:
                    self._cond.notify_all()

    def release(self) -> None:
        with self._cond:
            if self._owner != threading.get_ident():
                raise RuntimeError("not your turn")
            self._depth -= 1
            if not self._depth:
                self._owner = None
                self._cond.notify_all()

    def __enter__(self) -> bool:
        return self.acquire()

    def __exit__(self, *_: object) -> None:
        self.release()


class Newest:
    """Values that move: a newer one takes the place of the one that waits, and all that wait go
    in one message."""

    def __init__(self, send: Callable[[list[Call]], Any]) -> None:
        self._send = send
        self._waits: dict[tuple[Any, ...], Call] = {}
        self._lock = threading.Lock()  # around the dict
        self._sending = threading.Lock()  # held while a message is on its way: keeps the order
        self._some = threading.Event()
        self._thread: threading.Thread | None = None
        self._stop = False
        self.replaced = 0

    def put(self, key: tuple[Any, ...], op: str, args: dict[str, Any]) -> None:
        with self._lock:
            self.replaced += key in self._waits
            self._waits[key] = (op, args)
            if self._thread is None and not self._stop:
                self._thread = threading.Thread(target=self._run, name="fl-newest", daemon=True)
                self._thread.start()
        self._some.set()

    def flush(self) -> None:
        """Send what waits now. Before a save or an undo, which must not miss it."""
        with self._sending:
            with self._lock:
                todo, self._waits = list(self._waits.values()), {}
            if todo:
                with contextlib.suppress(Exception):  # FL is busy or gone: the song has them
                    self._send(todo)

    def _run(self) -> None:
        while not self._stop:
            self._some.wait()
            self._some.clear()
            self.flush()
            time.sleep(NEWEST_EVERY)

    def close(self) -> None:
        self._stop = True
        self._some.set()


class Meter:
    """What went to FL: how often, how long FL took and how long it had to wait for its turn."""

    KEPT = 60.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seen: deque[tuple[float, str, float, float, bool]] = deque(maxlen=20000)

    def add(self, op: str, waited: float, took: float, ok: bool) -> None:
        with self._lock:
            self._seen.append((time.monotonic(), op, waited, took, ok))

    def report(self, seconds: float = KEPT) -> dict[str, Any]:
        since = time.monotonic() - seconds
        with self._lock:
            rows = [r for r in self._seen if r[0] >= since]
        ops: dict[str, dict[str, Any]] = {}
        for _, op, waited, took, ok in rows:
            o = ops.setdefault(
                op, {"count": 0, "ms": 0.0, "worst": 0.0, "waited": 0.0, "failed": 0}
            )
            o["count"] += 1
            o["ms"] += took * 1000
            o["worst"] = max(o["worst"], took * 1000)
            o["waited"] = max(o["waited"], waited * 1000)
            o["failed"] += not ok
        for o in ops.values():
            o["ms"] = round(o["ms"] / o["count"], 2)
            o["worst"], o["waited"] = round(o["worst"], 2), round(o["waited"], 2)
        span = max(1.0, min(seconds, time.monotonic() - rows[0][0])) if rows else seconds
        busy = sum(r[3] for r in rows)
        return {
            "seconds": round(span, 1), "messages": len(rows),
            "per_second": round(len(rows) / span, 2), "busy": round(min(1.0, busy / span), 4),
            "ops": dict(sorted(ops.items(), key=lambda kv: -kv[1]["count"])),
        }  # fmt: skip
