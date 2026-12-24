"""Live sound for a deck: one program's, or that of every program on the PC (plugins/src/tap.cpp).

It goes to the page as 16-bit samples while it plays, and nothing of it is kept or sent anywhere.
Meanwhile the last twenty seconds are listened to for their beat and key, so that a song on the
other deck can follow. FruityLang's own sound is never among it: a deck that hears itself howls.

While only the deck is to be heard, the program itself is turned right down in Windows' mixer and
gets its volume back when the deck lets go. Which ones are down is written to a file, so even
after a crash the next start gives it back.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import ctypes
import json
import logging
import sys
import threading
import time
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home

log = logging.getLogger("fruitylang.djlive")

RATE = 44100
EVERY = 0.006  # s between looks for new sound
EAR = 22  # s that the beat is found in
AGAIN = 1.5, 4.0  # s between looks for it, before and after it is known
LOW = 0.0015  # a volume only this file leaves behind


def _dll() -> Any:
    from fruitylang.studio import suite

    d = suite.dll()
    if d is None:
        raise ValueError("Live sound from other programs works on Windows")
    return d


@cache
def title(path: str) -> str:
    """What a program calls itself: "Google Chrome", not chrome.exe."""
    stem = Path(path).stem
    if sys.platform != "win32":
        return stem
    with contextlib.suppress(OSError, ValueError, AttributeError):
        v = ctypes.WinDLL("version")
        size = v.GetFileVersionInfoSizeW(path, None)
        data = ctypes.create_string_buffer(size)
        if size and v.GetFileVersionInfoW(path, 0, size, data):
            at, n = ctypes.c_void_p(), ctypes.c_uint()
            if v.VerQueryValueW(
                data, "\\VarFileInfo\\Translation", ctypes.byref(at), ctypes.byref(n)
            ):
                lang, page = ctypes.cast(at, ctypes.POINTER(ctypes.c_ushort * 2)).contents
                key = f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription"
                if v.VerQueryValueW(data, key, ctypes.byref(at), ctypes.byref(n)) and n.value > 1:
                    said = ctypes.wstring_at(at.value or 0).strip()
                    if 0 < len(said) < 40:
                        return said
    return stem[:1].upper() + stem[1:]


def programs() -> list[dict[str, Any]]:
    """Programs with sound: those that play now first."""
    d = _dll()
    room = ctypes.create_string_buffer(1 << 16)
    n = d.lang_tap_list(room, len(room))
    out = []
    for line in room.raw[:n].decode("utf-8", "replace").splitlines():
        pid, loud, vol, on, path = line.split("|", 4)
        out.append({
            "id": f"app:{pid}", "pid": int(pid), "name": title(path), "path": path,
            "playing": on == "1" and float(loud) > 0, "open": on == "1", "volume": float(vol),
        })  # fmt: skip
    return sorted(out, key=lambda r: (not r["playing"], not r["open"], r["name"].lower()))


def sources() -> list[dict[str, Any]]:
    return [{k: r[k] for k in ("id", "name", "playing", "open")} for r in programs()]


class _Down:
    """Which programs are turned down, and what their volume was."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.count: dict[str, int] = {}

    def _file(self) -> Path:
        return fruity_home() / "DJ" / "turned-down.json"

    def _doc(self) -> dict[str, float]:
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads(self._file().read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                return {str(k): float(v) for k, v in doc.items()}
        return {}

    def _put(self, doc: dict[str, float]) -> None:
        f = self._file()
        with contextlib.suppress(OSError):
            if not doc:
                f.unlink(missing_ok=True)
                return
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(doc), encoding="utf-8")

    def add(self, path: str, volume: float) -> None:
        with self.lock:
            self.count[path] = self.count.get(path, 0) + 1
            if volume > LOW:
                self._put({**self._doc(), path: volume})

    def drop(self, path: str) -> None:
        with self.lock:
            self.count[path] = self.count.get(path, 1) - 1
            if self.count[path] <= 0:
                del self.count[path]
                doc = self._doc()
                doc.pop(path, None)
                self._put(doc)

    def back(self) -> None:
        """Volumes that a FruityLang which didn't end well left down."""
        with self.lock:
            doc = {p: v for p, v in self._doc().items() if p not in self.count}
            if not doc:
                return
            for r in programs():
                was = doc.get(r["path"])
                if was is None:
                    continue
                if r["volume"] <= LOW:
                    _dll().lang_tap_volume(r["pid"], ctypes.c_float(was))
                doc.pop(r["path"])
            self._put({**{p: v for p, v in self._doc().items() if p in self.count}, **doc})


down = _Down()
_own: list[str] = []  # programs that a deck plays by themselves: "pc" is the rest


class _Tap:
    def __init__(self, row: dict[str, Any], dim: bool) -> None:
        import numpy as np

        self.d, self.dim, self.path, self.name = _dll(), dim, row["path"], row["name"]
        if dim:
            down.add(self.path, row["volume"])
        self.ptr = self.d.lang_tap(row["pid"], int(dim))
        self.room = np.zeros((8192, 2), np.float32)
        self.left = np.zeros((0, 2), np.float32)

    @property
    def state(self) -> int:
        return int(self.d.lang_tap_state(self.ptr))

    def pull(self) -> None:
        import numpy as np

        n = self.d.lang_tap_read(self.ptr, self.room.ctypes.data, len(self.room))
        if n:
            self.left = np.concatenate([self.left, self.room[:n]])

    def close(self) -> None:
        self.d.lang_tap_close(self.ptr)
        if self.dim:
            down.drop(self.path)


class Beat:
    """Finds the beat and the key of what comes in, and says so once it is sure of them."""

    def __init__(self, tell: Callable[[dict[str, Any]], None]) -> None:
        import numpy as np

        self.tell = tell
        self.x = np.zeros((EAR * RATE, 2), np.int16)
        self.many = 0
        self.lock = threading.Lock()
        self.tempo = 0.0
        self.found: list[float] = []
        self.key = ""

    def feed(self, x: Any) -> None:
        with self.lock:
            size, at, n = len(self.x), self.many % len(self.x), len(x)
            one = min(n, size - at)
            self.x[at : at + one] = x[:one]
            self.x[: n - one] = x[one:]
            self.many += n

    def look(self) -> None:
        import numpy as np

        from fruitylang.studio import djlook
        from fruitylang.studio.reference import camelot

        with self.lock:
            many, at = self.many, self.many % len(self.x)
            x = np.concatenate([self.x[at:], self.x[:at]]) if many >= len(self.x) else self.x[:at]
        if len(x) < 13 * RATE:  # less than that says little about a tempo
            return
        x = x[-(len(x) // 8 * 8) :]
        if float(np.abs(x[-4 * RATE :: 16]).mean()) < 6:  # nothing plays
            return
        start = (many - len(x)) / RATE
        one = djlook.half(x)
        g = djlook.grid(one)
        beats = g["beats"]
        if len(beats) < 8:
            return
        tempo = float(g["tempo"])
        for m in (2.0, 0.5):  # half and double time are the same beat: it stays with one
            if self.tempo and abs(tempo * m / self.tempo - 1) < 0.02:
                tempo *= m
        log.debug("live tempo %.2f at %.1f s", tempo, many / RATE)
        self.found = [*self.found[-4:], tempo]
        same = [t for t in self.found if abs(t / tempo - 1) < 0.003]
        if len(same) < 2:  # one look can be wrong: two that agree are not
            return
        self.tempo = tempo = sum(same) / len(same)
        bands, pitch, fps = djlook._bands(one)
        first = int(djlook._first_beat(g, bands, pitch, fps))
        bar = beats[first::4]
        name, how = djlook.key_of(one)
        if how > 0.12 or not self.key:
            self.key = name
        self.tell({
            "tempo": round(tempo, 3), "bar": round(start + float(bar[len(bar) // 2]), 4),
            "key": self.key, "camelot": camelot(self.key),
        })  # fmt: skip


def listen(
    source: str, dim: bool, send: Callable[[bytes], None], tell: Callable[[dict[str, Any]], None],
    stop: threading.Event,
) -> None:  # fmt: skip
    """Until `stop`: what `source` ("pc" or "app:<pid>") plays goes to `send`."""
    import numpy as np

    taps: dict[str, _Tap] = {}
    beat = Beat(tell)

    def ear() -> None:
        while not stop.wait(AGAIN[bool(beat.key)]):
            try:
                beat.look()
            except Exception:
                log.exception("the beat of live sound")

    def mine() -> dict[str, dict[str, Any]]:
        if source == "pc":
            return {r["id"]: r for r in programs() if r["id"] not in _own}
        return {r["id"]: r for r in programs() if r["id"] == source}

    try:
        if source != "pc":
            _own.append(source)
            for _ in range(30):  # another deck may be letting go of it: its volume comes back first
                if not any(r["path"] in down.count for r in mine().values()):
                    break
                time.sleep(0.07)
        for k, r in mine().items():
            taps[k] = _Tap(r, dim)
        if not taps and source != "pc":
            tell({"over": "It isn't open any more"})
            return
        threading.Thread(target=ear, name="fruity-dj-ear", daemon=True).start()
        look = clock = time.monotonic()
        ran = 0
        while not stop.wait(EVERY):
            now = time.monotonic()
            for t in taps.values():
                t.pull()
            if source == "pc":
                # programs come and go: each is heard from when it starts
                if now > look + 1:
                    look = now
                    here = mine()
                    for k in [k for k, t in taps.items() if t.state not in (0, 1) or k in _own]:
                        taps.pop(k).close()
                    for k in here.keys() - taps.keys():
                        taps[k] = _Tap(here[k], dim)
                n = int((now - clock) * RATE) - ran  # its own clock: there may be none that plays
                if now - clock > 3600:
                    clock, ran = now, 0
                if n < 1:
                    continue
                ran += n
                x = np.zeros((n, 2), np.float32)
                for t in taps.values():
                    if len(t.left) > n + RATE // 8:  # it is behind: to where the others are
                        t.left = t.left[-(n + RATE // 50) :]
                    k = min(n, len(t.left))
                    x[:k] += t.left[:k]
                    t.left = t.left[k:]
            else:
                one = next(iter(taps.values()))
                x, one.left = one.left, one.left[:0]
                if one.state < 0:
                    tell({"over": "This needs Windows 10 version 2004 or newer"
                          if one.state == -1 else f"{one.name} can't be listened to"})  # fmt: skip
                    return
                if one.state == 2:
                    tell({"over": f"{one.name} was closed"})
                    return
                if not len(x):
                    continue
            whole = (np.clip(x, -1, 1) * 32767).astype(np.int16)
            beat.feed(whole)
            send(whole.tobytes())
    except Exception as e:
        log.exception("live sound")
        tell({"over": str(e) if isinstance(e, ValueError) else "The live sound stopped"})
    finally:
        stop.set()
        with contextlib.suppress(ValueError):
            _own.remove(source)
        for t in taps.values():
            t.close()
