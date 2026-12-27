"""Sound for the analyzer: what FruityLang plays, what its window plays (the video) or all of
the PC, as it is heard, with the notes in it.

It goes to the page as 16-bit stereo at 44.1 kHz, where every picture of it is drawn, together
with the notes that detect.py hears at once, the ones the studio ear (precise.py) makes of them
some seconds later, and the beat and key djlive.Beat finds. The last minutes stay in memory while
somebody looks, so that a part can be gone over again; none of it is written down or sent anywhere.
Programs are heard one by one (plugins/src/tap.cpp), so that nothing else on the PC gets in between;
the page asks for "pc" when it is open in an ordinary browser.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from fruitylang.studio import detect

log = logging.getLogger("fruitylang.analyzer")

RATE = 44100
EVERY = 0.012  # s between packets
SOURCES = {"app": "FruityLang", "song": "The song", "video": "The video", "pc": "Everything"}


def _window() -> int:
    """The process of the Studio's window, 0 when it isn't open."""
    from fruitylang.update import window_file

    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        pid = int(json.loads(window_file().read_text(encoding="utf-8"))["pid"])
        if pid in _parents():
            return pid
    return 0


def _parents() -> dict[int, int]:
    from fruitylang import flproc

    return flproc.parents()


def _under(pid: int, top: int, up: dict[int, int]) -> bool:
    for _ in range(20):
        if pid == top:
            return True
        pid = up.get(pid, 0)
        if not pid:
            break
    return False


def pids(source: str) -> list[int]:
    """The processes to listen to: each with everything it started."""
    me, window, up = os.getpid(), _window(), _parents()
    if source == "song":
        return [me]
    if source == "video":
        return [window] if window else []
    some = [p for p in (me, window) if p]
    return [p for p in some if not any(q != p and _under(p, q, up) for q in some)]


class _Programs:
    """Some of the PC's programs, added up."""

    def __init__(self, some: list[int]) -> None:
        from fruitylang.studio import djlive

        rows = [{"path": "", "name": "", "pid": p, "volume": 1.0} for p in some]
        self.taps = [djlive._Tap(r, False) for r in rows]
        self.began = time.monotonic()
        self.ran = 0

    def state(self) -> int:
        return min((t.state for t in self.taps), default=-1)

    def read(self) -> Any:
        for t in self.taps:
            t.pull()
        n = int((time.monotonic() - self.began) * RATE) - self.ran
        if n < 1:
            return np.zeros((0, 2), np.float32)
        self.ran += n
        x = np.zeros((n, 2), np.float32)
        for t in self.taps:
            if len(t.left) > n + RATE // 8:
                t.left = t.left[-(n + RATE // 50) :]
            k = min(n, len(t.left))
            x[:k] += t.left[:k]
            t.left = t.left[k:]
        return x

    def close(self) -> None:
        for t in self.taps:
            t.close()


class _Speakers:
    """Everything that goes to the PC's speakers."""

    def __init__(self) -> None:
        from fruitylang.studio import levels

        self.out = levels.Output(stereo=True)
        self.looked = self.began = time.monotonic()
        self.ran = 0

    def state(self) -> int:
        return 1

    def read(self) -> Any:
        got = [x for x in self.out.read() if len(x)]
        now = time.monotonic()
        if got:
            x = np.concatenate(got)
            if self.out.rate != RATE:
                at = np.arange(int(len(x) * RATE / self.out.rate)) * self.out.rate / RATE
                x = np.stack([np.interp(at, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1)
            self.ran = int((now - self.began) * RATE)
            return x.astype(np.float32)
        n = int((now - self.began) * RATE) - self.ran - RATE // 20
        if n > 0:  # Windows sends nothing while nothing plays: the pictures go on
            self.ran += n
            return np.zeros((n, 2), np.float32)
        return np.zeros((0, 2), np.float32)

    def close(self) -> None:
        self.out.close()


class _Tone:
    """For tests: a small tune, never heard."""

    def __init__(self) -> None:
        self.began, self.ran = time.monotonic(), 0

    def state(self) -> int:
        return 1

    def read(self) -> Any:
        n = int((time.monotonic() - self.began) * RATE) - self.ran
        t = (self.ran + np.arange(max(0, n))) / RATE
        self.ran += max(0, n)
        x = np.zeros(len(t))
        for i, p in enumerate((57, 60, 64, 69)):
            on = t % 2 - i * 0.5
            f = 440 * 2 ** ((p - 69) / 12)
            e = np.where((on > 0) & (on < 0.48), np.exp(-np.maximum(0, on) * 3), 0)
            for h in range(1, 6):
                x += 0.2 / h * e * np.sin(2 * np.pi * f * h * t)
        return np.stack([x, x * 0.8], 1).astype(np.float32)

    def close(self) -> None:
        pass


def _open(source: str) -> Any:
    if source == "tone":
        return _Tone()
    if source == "pc":
        return _Speakers()
    some = pids(source)
    if not some:  # an ordinary browser plays the page: only the speakers know what
        return _Speakers()
    return _Programs(some)


class Heard:
    """The last minutes, both sides as one."""

    MOST = 8 * 60 * RATE

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.parts: list[Any] = []
        self.first = self.many = 0  # samples: where the oldest part begins, where the newest ends

    def add(self, x: Any) -> None:
        one = (np.clip(x.mean(axis=1), -1, 1) * 32767).astype(np.int16)
        with self.lock:
            self.parts.append(one)
            self.many += len(one)
            while self.many - self.first > self.MOST:
                self.first += len(self.parts.pop(0))

    def cut(self, a: int, b: int) -> Any:
        """The samples a to b, with silence where there is nothing (any more)."""
        out = np.zeros(b - a, np.float32)
        with self.lock:
            at, some = self.first, []
            for p in self.parts:
                if at + len(p) > a and at < b:
                    some.append((at, p))
                at += len(p)
        for at, p in some:
            i, j = max(a, at), min(b, at + len(p))
            out[i - a : j - a] = p[i - at : j - at] / np.float32(32768)
        return out


FAST = 5.0  # s a look of the studio ear may take, to keep up with what plays


def _fine(
    heard: Heard, want: Callable[[], bool], asked: list[Any],
    tell: Callable[[dict[str, Any]], None], stop: threading.Event,
) -> None:  # fmt: skip
    """The studio ear, a few seconds behind where the computer is fast enough. Where it isn't, it
    goes on while nothing plays; and over a whole part when that is `asked`."""
    from fruitylang.studio import precise

    over: Any = None
    began, slow, done = 0, False, 0.0
    while not stop.wait(0.15):
        try:
            if asked:
                a, b = asked.pop(0)
                a, b = max(a, heard.first / RATE), min(b, heard.many / RATE)
                tell({"far": 0.0})
                rows = precise.notes_of(
                    heard.cut(int(a * RATE), int(b * RATE)), RATE, lambda p: tell({"far": p}), stop
                )
                tell({"from": round(a, 3), "to": round(b, 3), "fine": 2, "notes": _later(rows, a)})
                over = None
                continue
            if not want() or not precise.here():
                over = None
                continue
            if over is None or began + over.next * RATE // precise.SR < heard.first - RATE:
                over, began = precise.Over(None), max(0, heard.many - 4 * RATE)
                done = began / RATE
            if not over.ready(int((heard.many - began) / RATE * precise.SR)):
                continue
            quiet = float(np.abs(heard.cut(heard.many - 2 * RATE, heard.many)).max()) < 0.002
            if slow and not quiet:
                continue
            a = began + over.next * RATE // precise.SR
            edge = RATE // 10
            x = heard.cut(a - edge, a + 8 * RATE + edge)
            low = precise.rate(x, RATE, precise.SR)[precise.SR // 10 :][: precise.WIN]
            loud = float(np.abs(x).max()) > 0.002
            with precise.studio() as ear:
                over.studio = ear
                got = over.look(low)
                hits = ear.hits(x[edge:-edge]) if loud else []
                slow = ear.took > FAST
            start = a / RATE
            since, to = done, start + 7.5  # the rest is heard better by the next look
            near = [r for r in _later(got, began / RATE - start) if since <= r[0] + start < to]
            precise.loudness(low, near)  # in seconds of this look
            near = _later(near, start) + [r for r in _later(hits, start) if since <= r[0] < to]
            tell({"from": round(since, 3), "to": round(to, 3), "fine": 1, "notes": near})
            done = to
            if slow:
                tell({"slow": True})
        except Exception:
            log.exception("the studio ear")
            tell({"far": -1.0})
            return


def _later(rows: list[list[Any]], by: float) -> list[list[Any]]:
    return [[round(r[0] + by, 3), round(r[1] + by, 3), *r[2:]] for r in rows]


def listen(
    source: str, want: Callable[[], bool], send: Callable[[bytes], None],
    tell: Callable[[dict[str, Any]], None], stop: threading.Event, asked: list[Any],
) -> None:  # fmt: skip
    """Until `stop`: the sound of `source` goes to `send`, and with `want()` its notes to `tell`.
    `asked`: (from, to) in seconds, parts that the studio ear is to go over."""
    import sys

    from fruitylang.studio.djlive import Beat

    if sys.platform == "win32":
        import ctypes

        ctypes.windll.ole32.CoInitializeEx(None, 0)
    src: Any = None
    lock = threading.Lock()
    waiting: list[Any] = []
    fresh = threading.Event()
    beat = Beat(tell)
    heard = Heard()
    many = 0

    def ear() -> None:
        """Its own thread: hearing notes must never hold up the sound."""
        began, seen, hears = 0.0, 0, None
        looked = time.monotonic()
        while not stop.is_set():
            fresh.wait(0.2)
            fresh.clear()
            if not want():
                with lock:
                    waiting.clear()
                hears = None
                continue
            with lock:
                got, at = waiting[:], many
                waiting.clear()
            if not got:
                continue
            x = np.concatenate(got)
            if hears is None:
                hears, seen, began = detect.Ear(), 0, (at - len(x)) / RATE
            try:
                beat.feed((np.clip(x, -1, 1) * 32767).astype(np.int16))
                one = x.mean(axis=1)
                if hears.feed(_half(one, hears)):
                    seen += 1
                    if seen % 3 == 0:
                        since, rows = hears.notes()
                        rows = [[round(r[0] + began, 3), round(r[1] + began, 3), *r[2:]]
                                for r in rows]  # fmt: skip
                        tell({"from": round(since + began, 3), "now": round(hears.now + began, 3),
                              "notes": rows})  # fmt: skip
                if time.monotonic() - looked > (4.0 if beat.key else 1.5):
                    looked = time.monotonic()
                    beat.look()
            except Exception:
                log.exception("hearing notes")
                hears = None

    try:
        src = _open(source)
        threading.Thread(target=ear, name="fruity-ear", daemon=True).start()
        threading.Thread(
            target=_fine, args=(heard, want, asked, tell, stop), name="fruity-fine", daemon=True
        ).start()
        began = time.monotonic()
        while not stop.wait(EVERY):
            if src.state() < 0 or src.state() == 2:
                if isinstance(src, _Speakers):
                    break
                src.close()  # Windows before 2004, or the window was closed
                src = _Speakers()
                tell({"source": "pc"})
                continue
            if isinstance(src, _Speakers) and time.monotonic() - src.looked > 3:
                src.looked = time.monotonic()
                if src.out.moved():  # other speakers or headphones
                    src.close()
                    src = _Speakers()
            x = src.read()
            if not len(x):
                if time.monotonic() - began > 3600:
                    began = time.monotonic()
                continue
            many += len(x)
            heard.add(x)
            send((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
            if want():
                with lock:
                    waiting.append(x)
                    if len(waiting) > 600:
                        del waiting[:300]
                fresh.set()
    except Exception as e:
        log.warning("the analyzer can't listen: %s", e)
        tell({"over": "This computer's sound can't be listened to"})
    finally:
        stop.set()
        fresh.set()
        if src is not None:
            src.close()


def _half(one: Any, keep: Any) -> Any:
    """44.1 kHz to 22,050 Hz, piece by piece: what is left over waits in `keep`."""
    rest = getattr(keep, "rest", np.zeros(2, np.float32))
    x = np.concatenate([rest, one]).astype(np.float32)
    n = (len(x) - 2) // 2
    keep.rest = x[2 * n :]
    return 0.25 * x[0 : 2 * n : 2] + 0.5 * x[1 : 2 * n + 1 : 2] + 0.25 * x[2 : 2 * n + 2 : 2]


# ── keeping it ───────────────────────────────────────────────────────────


def _grid(rows: list[list[Any]], tempo: float, bar: float, snap: bool) -> list[tuple[Any, ...]]:
    """(start, length, pitch, velocity, part) in sixteenths, from the first bar with a note on."""
    step = 15 / tempo
    first = min(float(r[0]) for r in rows)
    zero = bar + np.floor((first - bar) / (16 * step) + 0.02) * 16 * step
    out = []
    for a, b, pitch, vel, part, *_ in rows:
        at, n = (float(a) - zero) / step, (float(b) - float(a)) / step
        if snap:
            at, n = float(round(at)), float(max(1, round(n)))
        out.append((max(0.0, at), max(0.25, n), int(pitch), int(vel), str(part)))
    out.sort(key=lambda n: (n[4], n[2], n[0]))
    kept: list[tuple[Any, ...]] = []
    for n in out:  # one key can't be pressed twice at once
        if kept and kept[-1][4] == n[4] and kept[-1][2] == n[2]:
            a, long, *rest = kept[-1]
            if n[0] - a < 0.2:
                continue
            if a + long > n[0]:
                kept[-1] = (a, n[0] - a, *rest)
        kept.append(n)
    return kept


def clean(rows: list[list[Any]], key: str = "", fine: bool = False) -> list[list[Any]]:
    """Without the ones that were hardly heard, or that are out of the key and unsure. `fine`:
    they come from the studio ear, which is seldom wrong."""
    from fruitylang.studio import genres, keys

    scale: set[int] = set()
    if key:
        with contextlib.suppress(ValueError):
            root, kind = keys.tidy(key)
            scale = {(root + s) % 12 for s in genres.SCALES[kind]}
    out = []
    for r in rows:
        if len(r) < 6:
            continue
        if r[4] != "drums":
            if float(r[1]) - float(r[0]) < 0.06 or r[5] < (0.25 if fine else 0.4):
                continue
            if scale and int(r[2]) % 12 not in scale and r[5] < (0.4 if fine else 0.62):
                continue
        out.append(r)
    return out


def file_of(rows: list[tuple[Any, ...]], tempo: float) -> tuple[bytes, list[str]]:
    """A MIDI file with a track for every part, and the parts."""
    from fruitylang.studio import export

    ppq = 480
    beat = round(60_000_000 / tempo).to_bytes(3, "big")
    tracks = [export._track(export._meta(0x51, beat))]
    names = []
    for i, part in enumerate(("drums", "bass", "chords", "melody")):
        some = [r for r in rows if r[4] == part]
        if not some:
            continue
        ch = 9 if part == "drums" else i
        marks = []
        for at, n, pitch, vel, _ in some:
            a = round(at * ppq / 4)
            marks.append((a, 1, bytes((0x90 | ch, pitch, max(1, min(127, vel))))))
            marks.append((a + max(1, round(n * ppq / 4)), 0, bytes((0x80 | ch, pitch, 0))))
        body, was = export._meta(3, part.title().encode()), 0
        for at, _, what in sorted(marks):
            body += export._count(at - was) + what
            was = at
        tracks.append(export._track(body))
        names.append(part.title())
    head = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big")
    head += len(tracks).to_bytes(2, "big") + ppq.to_bytes(2, "big")
    return head + b"".join(tracks), names


def keep(studio: Any, body: dict[str, Any]) -> dict[str, Any]:
    """What was heard, on free tracks of the open song."""
    from fruitylang.studio import keys, midi

    only = {str(k) for k in body.get("parts") or detect.PARTS}
    key = str(body.get("key") or "")
    asked: list[list[Any]] = list(body.get("notes") or [])[:20000]
    rows = [r for r in clean(asked, key, bool(body.get("fine"))) if str(r[4]) in only]
    if not rows:
        raise ValueError("No notes were heard there")
    name = str(body.get("name") or "Heard")[:60]
    up = max(-12, min(12, int(body.get("shift") or 0)))
    with studio.lock:
        now = studio.project
        tempo = float(body.get("tempo") or 0) or float(now.tempo or 120)
        tempo = round(max(20.0, min(400.0, tempo)), 2)
        notes = _grid(rows, tempo, float(body.get("bar") or 0), bool(body.get("snap", True)))
        data, tracks = file_of(notes, tempo)
        lane = max((c.lane for c in (*now.clips, *now.automation, *now.outside)), default=-1) + 1
        out, report = midi.add_to(
            now, data, studio.rack(), name=name, start=0, lane=lane, grow=True, up=up,
            own=bool(now.rack) or not studio.rack(), tracks=tracks,
        )  # fmt: skip
        if not now.clips:
            out.tempo = tempo
        if key and not out.key:
            root, scale = keys.tidy(key)
            out.key = keys.spell(root + up, scale)
        result = studio.put(out.model_dump())
    return {**result, **report, "tempo": tempo, "lane": lane, "notes": len(notes)}
