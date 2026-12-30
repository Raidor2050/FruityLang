"""Your voice without the music, for what Create listens to.

FruityLang knows what it plays, so it can take exactly that out of the microphone. The page can't
do it: the browser only knows its own sound, and the song comes from FruityLang's engine beside it.
What plays is read as it goes to the speakers (plugins/src/tap.cpp), how the room turns it into what
the microphone hears is learned while it plays, and that is taken away. What is left of it after
that is turned down where the voice isn't.

The filter is a partitioned Kalman filter in the frequency domain (Enzner and Vary, 2006): it
needs no telling when you talk and when only the music does. Nothing here is kept or written down.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import logging
import math
import sys
import time
from typing import Any

import numpy as np

log = logging.getLogger("fruitylang.quiet")

RATE = 16000
N = 256  # samples a block: 16 ms
PARTS = 16  # blocks of the room it knows: a quarter of a second
KEPT = RATE * 8  # how long what played is remembered
LOOK = RATE * 3  # how much is compared to find how late the microphone is
FAR = RATE * 7 // 10  # it is never later than this
HEAD = N + 64  # the echo is put this far into the filter, so that what comes a bit early is in it


class Resample:
    """From one rate to 16 kHz, as the samples come."""

    def __init__(self, rate: int, taps: int = 48) -> None:
        g = math.gcd(rate, RATE)
        self.up, self.down, self.half = RATE // g, rate // g, taps // 2
        cut = min(1.0, RATE / rate) * 0.92
        at = np.arange(taps) - self.half + 1 - np.arange(self.up)[:, None] / self.up
        w = 0.5 + 0.5 * np.cos(np.pi * np.clip(at / self.half, -1, 1))
        table = np.sinc(at * cut) * cut * w
        self.table = (table / table.sum(axis=1, keepdims=True)).astype(np.float32)
        self.old = np.zeros(taps, np.float32)
        self.k = 0  # the next sample that comes out
        self.first = -taps  # where `old` begins, in samples that came in

    def feed(self, x: Any) -> Any:
        x = np.concatenate([self.old, np.asarray(x, np.float32)])
        end = self.first + len(x) - self.half  # the last place that has its neighbours
        many = max(0, (end * self.up - 1) // self.down + 1 - self.k)
        k = self.k + np.arange(many)
        at, phase = np.divmod(k * self.down, self.up)
        rows = (at - self.first - self.half + 1)[:, None] + np.arange(self.table.shape[1])
        out = (x[rows] * self.table[phase]).sum(axis=1) if many else np.zeros(0, np.float32)
        self.k += many
        keep = 2 * self.half + self.down // self.up + 2
        self.first += max(0, len(x) - keep)
        self.old = x[-keep:]
        return out.astype(np.float32)


class Canceller:
    """`clean(mic, played)`: two runs of samples of the same moment, the same length."""

    def __init__(self) -> None:
        self.bins = N + 1
        self.late = -1  # samples the echo comes after what was played: not known yet
        self.maybe = -1  # another one that was found once
        self.loud = 0  # samples since something plays and it isn't known whether it is heard
        self.held: list[Any] = []  # not passed on meanwhile
        self.music = self.words = 0.0  # how loud each is
        self.open, self.door = 0, 1.0
        self.good = 0.0  # how much of the microphone goes away while something plays, 0 to 1
        self.mic = np.zeros(LOOK, np.float32)
        self.ref = np.zeros(LOOK + FAR + N, np.float32)
        self.many = self.looked = 0
        self.rest_m = np.zeros(0, np.float32)
        self.was = np.zeros(N, np.float32)
        self._forget()

    def _forget(self) -> None:
        self.x = np.zeros((PARTS, self.bins), np.complex64)
        self.w = np.zeros((PARTS, self.bins), np.complex64)
        fall = np.exp(-np.arange(PARTS) / 5.0)[:, None].astype(np.float32)
        self.p = np.ones((PARTS, self.bins), np.float32) * fall
        self.near = np.full(self.bins, 1e-3, np.float32)
        self.gain = np.ones(self.bins, np.float32)
        self.last = np.zeros(N, np.float32)
        self.tail = np.zeros(N, np.float32)
        self.old = np.zeros(N, np.float32)
        self.se = self.sr = np.zeros(self.bins, np.float32)

    # ── how late the microphone is ────────────────────────────────────────

    def _delay(self) -> int:
        """By what shift the music is found again in the microphone; -1: it isn't in there."""
        ref = self.ref[-(LOOK + FAR) :]
        if float(np.mean(ref[FAR:] ** 2)) < 1e-8 or float(np.mean(self.mic**2)) < 1e-9:
            return -1
        size = 1 << (len(ref) + LOOK - 1).bit_length()
        a, b = np.fft.rfft(self.mic, size), np.fft.rfft(ref, size)
        c = a * np.conj(b)
        hz = np.arange(len(c)) * RATE / size
        c = np.where((hz > 120) & (hz < 6000), c / (np.abs(c) ** 0.8 + 1e-9), 0)
        r = np.fft.irfft(c, size)
        # the microphone's sample i is what was played at i + FAR - late
        line = np.abs(np.concatenate([r[-FAR:], r[:1]]))  # shifts -FAR .. 0
        line = np.convolve(line, np.ones(9) / 9, "same")
        top = int(np.argmax(line))
        if line[top] < 7 * float(np.median(line)) + 1e-12:
            return -1
        # the straight way from the speaker comes first, and may not be the loudest
        first = max(0, top - 160)
        early = np.flatnonzero(line[first : top + 1] > 0.5 * line[top])
        return first + int(early[0]) if len(early) else top

    def _look(self) -> None:
        late = self._delay()
        if late < 0:
            return
        if self.late >= 0:
            # still inside what the filter covers: it follows by itself
            if -HEAD // 2 < late - self.late < N * PARTS // 3 or self.good > 0.6:
                self.maybe = -1
                return
            if abs(late - self.maybe) > 64:  # a beat is like itself a beat later: ask twice
                self.maybe = late
                return
        self.late, self.maybe = late, -1
        self._forget()

    # ── a block ───────────────────────────────────────────────────────────

    def _block(self, d: Any, r: Any) -> Any:
        x = np.fft.rfft(np.concatenate([self.old, r])).astype(np.complex64)
        self.old = r
        self.x = np.roll(self.x, 1, axis=0)
        self.x[0] = x
        power = (self.x.real**2 + self.x.imag**2).astype(np.float32)
        y = np.fft.irfft((self.w * self.x).sum(axis=0))[N:].astype(np.float32)
        e = d - y
        if float(e @ e) > 4 * float(d @ d) + 1e-6:  # it made things worse: the room has changed
            self.w *= 0
            self.p[:] = 1
            y, e = y * 0, d
        spec = np.fft.rfft(np.concatenate([np.zeros(N, np.float32), e]))
        loud = (spec.real**2 + spec.imag**2).astype(np.float32)
        echo = 0.5 * (power * self.p).sum(axis=0)  # what the filter isn't sure of
        self.near = 0.85 * self.near + 0.15 * np.maximum(loud - echo, 0.02 * loud)
        k = self.p / (echo + 2 * self.near + 1e-6) * np.conj(self.x)
        step = np.fft.irfft(k * spec, axis=1)
        step[:, N:] = 0  # the room is no longer than the block
        self.w += np.fft.rfft(step, axis=1).astype(np.complex64)
        self.p = np.clip(self.p * (1 - 0.5 * (k * self.x).real), 0, 10)
        size = (self.w.real**2 + self.w.imag**2).astype(np.float32)
        self.p = (0.9992 * self.p + 0.0008 * size + 1e-7).astype(np.float32)
        return e, y, echo

    def _voice(self, x: Any, y: Any) -> Any:
        """Shuts when there is only a rest of the music: words would be heard in that too."""
        self.music = max(0.9 * self.music, float(y @ y) / N)
        self.words = max(0.7 * self.words, float(x @ x) / N)
        if self.words > FAINT * self.music:
            self.open = OPEN
        else:
            self.open = max(0, self.open - 1)
        to = 1.0 if self.open else 0.03
        x = x * np.linspace(self.door, to, N, dtype=np.float32)
        self.door = to
        return x

    def _soften(self, e: Any, y: Any, unsure: Any) -> Any:
        """What is left of the music, turned down where it is most of what there is."""
        win = WIN
        a = np.fft.rfft(np.concatenate([self.last, e]) * win)
        b = np.fft.rfft(np.concatenate([self.was, y]) * win)
        self.last, self.was = e, y
        self.se = 0.6 * self.se + 0.4 * (a.real**2 + a.imag**2)
        self.sr = 0.6 * self.sr + 0.4 * (b.real**2 + b.imag**2)
        left = LEFT * self.sr + 0.5 * unsure
        want = np.clip(1 - left / (self.se + 1e-9), FLOOR, 1)
        self.gain = np.where(want > self.gain, 0.3 * self.gain + 0.7 * want,
                             0.6 * self.gain + 0.4 * want)  # fmt: skip
        out = np.fft.irfft(a * self.gain) * win
        ready = self.tail + out[:N]
        self.tail = out[N:]
        return ready

    def clean(self, mic: Any, played: Any) -> Any:
        """The microphone without what was played. Comes out in whole blocks, one block late, and
        not at all while it isn't known yet how the room sounds: that comes a moment later."""
        mic, played = np.asarray(mic, np.float32), np.asarray(played, np.float32)
        n = len(mic)
        if not n:
            return mic
        self.mic = np.concatenate([self.mic, mic])[-LOOK:]
        self.ref = np.concatenate([self.ref, played])[-KEPT:]
        self.many += n
        knew = self.late >= 0
        if self.many - self.looked >= (RATE // 4 if self.late < 0 else RATE * 2):
            self.looked = self.many
            self._look()
        mic = np.concatenate([self.rest_m, mic])
        whole = len(mic) // N * N
        shift = max(0, self.late - HEAD)
        end = len(self.ref) - shift - (len(mic) - whole)
        now, self.rest_m = mic[:whole], mic[whole:]
        if self.late >= 0 and not knew and self.held:
            # what was held back: twice to learn the room and see if it's true, once to pass on
            all_ = np.concatenate([*self.held, now])
            all_ = all_[-(min(len(all_), end) // N * N) :]
            was = self.ref[end - len(all_) : end]
            for _ in range(2):
                self.good = 0.0
                self._run(all_, was)
            self.tail *= 0
            if self.good > TRUE * (1 - 0.98 ** (len(all_) / N)):
                self.held = []
                return self._run(all_, was)
            self.late = -1
            self._forget()
        if self.late >= 0:
            return self._run(now, self.ref[end - whole : end])
        if self.loud < HOLD:
            if float(np.mean(played**2)) > 1e-7 and float(np.mean(mic**2)) > 1e-8:
                self.loud += n
            if self.loud:
                self.held.append(now)
                if self.loud < HOLD:
                    return np.zeros(0, np.float32)
        if self.held:  # it isn't in there: headphones, or a quiet corner
            now = np.concatenate(self.held)
            self.held = []
        return self._run(now, None)

    def _run(self, mic: Any, played: Any) -> Any:
        out = []
        for i in range(0, len(mic), N):
            d = mic[i : i + N]
            if played is None:
                e, y, unsure = d, np.zeros(N, np.float32), 0.0
            else:
                r = played[i : i + N]
                e, y, unsure = self._block(d, r)
                if float(r @ r) > N * 1e-7:
                    gone = 1 - min(1.0, float(e @ e) / (float(d @ d) + 1e-9))
                    self.good += (gone - self.good) * 0.02
            out.append(self._voice(self._soften(e, y, unsure), y))
        return np.concatenate(out).astype(np.float32) if out else np.zeros(0, np.float32)


WIN = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * (np.arange(2 * N) + 0.5) / (2 * N)))
HOLD = RATE * 2  # how long it may take to find the music in the microphone
FAINT = 0.05  # a voice is at least this much of the music's power
OPEN = 20  # blocks it stays open: a third of a second
TRUE = 0.6  # this much of the music has to go, or it was found in the wrong place
LEFT = 0.05  # how much of the music is taken to be left over
FLOOR = 0.06  # nothing is ever turned down further than this


class Line:
    """Samples laid on the clock they came at. They come in handfuls, a bit early or late: only
    when all of them come late for a while was there a gap."""

    SLACK = RATE // 8  # less than this only makes the echo seem later, which is measured anyway
    LOOKS = 10

    def __init__(self) -> None:
        self.x = np.zeros(KEPT, np.float32)
        self.end = 0  # the sample after the newest, counted from the start of the clock
        self.behind: list[int] = []

    def add(self, x: Any, at: int) -> None:
        """`at`: the moment the newest of them was read."""
        off = at - self.end - len(x)
        if abs(off) > RATE:  # the start, or it had stopped
            self._go(at - len(x))
            self.behind = []
        else:
            self.behind = [*self.behind[-self.LOOKS + 1 :], off]
            least = min(self.behind)
            if len(self.behind) == self.LOOKS and abs(least) > self.SLACK:
                self._go(self.end + least)
                self.behind = []
        self._go(self.end + len(x), x)

    def _go(self, to: int, x: Any = None) -> None:
        n = to - self.end
        if n > 0:
            new = np.zeros(min(n, KEPT), np.float32) if x is None else x
            self.x = np.concatenate([self.x, new[-KEPT:]])[-KEPT:]
        elif n < 0:
            self.x = np.concatenate([np.zeros(min(-n, KEPT), np.float32), self.x[:n]])[-KEPT:]
        self.end = to

    def cut(self, a: int, b: int) -> Any:
        out = np.zeros(b - a, np.float32)
        first = self.end - KEPT
        i, j = max(a, first), min(b, self.end)
        if j > i:
            out[i - a : j - a] = self.x[i - first : j - first]
        return out


class Played:
    """What FruityLang plays, and FL Studio when it is open, at 16 kHz."""

    def __init__(self) -> None:
        from fruitylang.studio import analyzer, djlive

        some = analyzer.pids("app")
        with contextlib.suppress(Exception):
            some += [int(r["pid"]) for r in djlive.programs() if _is_fl(r)]
        self.taps = [djlive._Tap({"path": "", "name": "", "pid": p, "volume": 1.0}, False)
                     for p in dict.fromkeys(some)]  # fmt: skip
        self.rates = [Resample(analyzer.RATE) for _ in self.taps]
        self.lines = [Line() for _ in self.taps]

    def works(self) -> bool:
        return any(t.state == 1 for t in self.taps)

    def read(self, now: int) -> None:
        for t, r, line in zip(self.taps, self.rates, self.lines, strict=True):
            for _ in range(24):
                had = len(t.left)
                t.pull()
                if len(t.left) == had:
                    break
            if len(t.left):
                line.add(r.feed(t.left.mean(axis=1)), now)
                t.left = t.left[:0]

    def cut(self, a: int, b: int) -> Any:
        return np.sum([line.cut(a, b) for line in self.lines], axis=0, dtype=np.float32)

    def close(self) -> None:
        for t in self.taps:
            t.close()


def _is_fl(row: dict[str, Any]) -> bool:
    return "fl64" in str(row.get("path", "")).lower() or "fl studio" in str(row["name"]).lower()


def able() -> bool:
    """Can what plays be heard here? (Windows 10 from 2004 on, with our own engine.)"""
    if sys.platform != "win32" or sys.getwindowsversion().build < 19041:
        return False
    from fruitylang.studio import suite

    return suite.dll() is not None


class Quiet:
    """The microphone, live: `hear(sound)` gives it back without what plays."""

    def __init__(self, played: Any = None, clock: Any = time.monotonic) -> None:
        self.played = played if played is not None else Played()
        self.clock, self.began = clock, clock()
        self.mic = Line()
        self.room = Canceller()
        self.up = 1.0

    def _at(self, when: float) -> int:
        return int((when - self.began) * RATE) + RATE

    def keep(self, when: float) -> None:
        """Nothing came from the microphone: what plays is still written down."""
        self.played.read(self._at(when))

    def hear(self, sound: Any, when: float | None = None) -> Any:
        """`when`: the moment the sound came."""
        self.played.read(self._at(self.clock()))
        self.mic.add(
            np.asarray(sound, np.float32), self._at(self.clock() if when is None else when)
        )
        end = self.mic.end
        return self.level(self.room.clean(sound, self.played.cut(end - len(sound), end)))

    def level(self, x: Any) -> Any:
        """A quiet voice is brought up, after the music is gone: before, the room would seem to
        change all the time."""
        if not len(x):
            return x
        rms = float(np.sqrt(np.mean(x * x)))
        if rms > 0.002 and self.room.door == 1.0:
            want = max(1.0, min(12.0, 0.09 / rms))
            self.up += (want - self.up) * (0.3 if want < self.up else 0.08)
        top = float(np.abs(x).max())
        return x * min(self.up, 0.95 / max(top, 0.01))

    def close(self) -> None:
        self.played.close()
