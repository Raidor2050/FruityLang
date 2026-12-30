"""Live pattern player: plays the studio arrangement through FL, bar by bar.

FL's API can't place playlist clips, so FL plays one 2-bar pattern ("FruityLang Live") on loop
in pattern mode, and we keep rewriting the half that isn't playing with the next song bar.
Each half is a whole bar, so a rewrite has a full bar (~2 s at 120 BPM) to land: no timing
games. Measured on FL 21.2: a 32-step pattern loops at 768 ticks (2 bars at PPQ 96).
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from fruitylang.studio import jam
from fruitylang.studio.model import REST, STEPS_PER_BAR, Cell, Project

log = logging.getLogger("fruitylang.studio")

Raw = Callable[[str, dict[str, Any] | None], Any]
STUCK = 1.5  # s our own player may stand still before the speakers count as taken
FIRST = 5.0  # the same for the very first play, when a busy computer is slow to open them
POLL = 0.04  # s between position reads. The page moves its playhead by itself in between


EMPTY = "The playlist is empty. Drag a pattern onto it, or switch to PAT to hear one"


class Player:
    def __init__(
        self,
        raw: Raw,
        project: Callable[[], Project],
        emit: Callable[[dict[str, Any]], None],
        native: Callable[..., bool] = lambda: False,
        number: Callable[[str], tuple[int, int] | None] = lambda _: None,
    ) -> None:
        self.raw = raw
        self._song = project
        self.staged = False  # it plays Create's own playlist (jam.py), not the song's
        self.emit = emit
        self.native = native  # FL has this exact song: let it play its own playlist
        # FL's own copy of a pattern, for one that steps can't play in full: its number and bars
        self.number = number
        self._round: Any = None  # that pattern as FL plays it: a change is heard with steps
        self._bars = 0  # and how many bars FL goes round
        # playing by ourselves, without FL (studio/here.py), and when to
        self.here: Any = None
        self.here_now: Callable[[], bool] = lambda: False
        self.alone = False
        self.hush: Callable[[], None] = lambda: None  # FL is quiet when it returns
        self.why: Callable[[], str] = lambda: ""  # why FL plays it, not us
        self.without: Callable[[], list[str]] = list  # effects only FL can make
        self._waits = max(FIRST, STUCK)
        self.no_sound: Callable[[], bool] = lambda: False  # speakers taken: can FL play it?
        self.taking = False  # a recording or loop session: FL is the clock when it can be
        self.guest = False  # play was pressed in FL: it starts, stops and loops by itself
        self.in_fl = False
        self.mode = "song"  # or "pattern"
        self.pattern_id: str | None = None
        self.playing = False
        self._armed: Callable[[], bool] | None = None  # ready to start: see `go`
        self.once = False  # recording: stop at the end, even when the song loops
        self.bar = 0  # song bar now sounding
        self._half = 0
        self._written: set[int] = set()  # channels with steps in the live pattern
        self._thread: threading.Thread | None = None
        self._halt = threading.Event()  # ends the thread that runs now; the next has its own
        self._turn = 0  # goes up with every play and stop: only the newest may start or end music
        self._swap = threading.RLock()  # held while one thread takes over from another
        self._lock = threading.RLock()
        self.only: tuple[int, int] | None = None  # a loop session's bars: (first, how many)
        self.own_loop = False  # FL's script can't loop a range: we do it
        self._asked = (0, 0)
        self.moved = 0.0  # when it last started or stopped: that flips FL's own mode too
        self.peaks: dict[int, float] = {}  # loudest level per mixer insert since play
        self._inserts: list[int] = [0]
        self._into = 0.0

    def project(self) -> Project:
        song = self._song()
        return jam.staged(song) if self.staged else song

    # ── what to play ──────────────────────────────────────────────────────

    def _length(self) -> int:
        if self.mode == "pattern":
            if self._round is not None:
                return self._bars
            pat = self.project().pattern(self.pattern_id or "")
            return pat.bars if pat else 1
        return self.project().length()

    def _content(self, bar: int) -> dict[int, list[Cell]]:
        proj = self.project()
        if self.mode == "pattern":
            pat = proj.pattern(self.pattern_id or "")
            return pat.bar(bar) if pat else {}
        return proj.song_bar(bar)

    def _spans(self) -> bool:
        """Looping a few bars of the song, not all of it."""
        p = self.project()
        if self.mode != "song" or self.once:
            return False
        return self.only is not None or (p.loop and p.span is not None)

    def _looped(self) -> tuple[int, int]:
        """First bar and the one after the last."""
        if self.only is not None:
            return self.only[0], self.only[0] + self.only[1]
        return self.project().looped()

    def _next(self, bar: int) -> int | None:
        n = bar + 1
        if self._spans():
            first, end = self._looped()
            return n if n < end else first
        if n < self._length():
            return n
        if self.once:
            return None
        return 0 if (self.mode == "pattern" or self.project().loop) else None

    def _write(self, half: int, bar: int | None) -> None:
        content = self._content(bar) if bar is not None else {}
        channels = set(content) | self._written
        rows: list[dict[str, Any]] = []
        for ch in sorted(channels):
            cells = content.get(ch, [REST] * STEPS_PER_BAR)
            rows.append(
                {
                    "index": ch,
                    "bits": [1 if v else 0 for v, _ in cells],
                    "vel": [v or None for v, _ in cells],
                    "pitch": [n if v else None for v, n in cells],
                }
            )
        if rows:
            self.raw("steps.write", {"start": half * STEPS_PER_BAR, "rows": rows})
        self._written = channels

    # ── control ───────────────────────────────────────────────────────────

    def play(
        self,
        mode: str = "song",
        start: int = 0,
        pattern: str | None = None,
        *,
        once: bool = False,
        hold: bool = False,
        loop: int = 0,
        into: float = 0.0,
        steps: bool = False,
        in_fl: bool = False,
        staged: bool = False,
    ) -> bool:
        """With `hold`, everything is made ready and `go` starts it: one message, so on time.
        `into`: how far into the first bar, 0 to 1. Only FL's own playlist can start there.
        `steps`: the live player, even when FL could play the pattern itself.
        `in_fl`: FL plays it, even when we could: play was pressed there.
        `staged`: Create's own playlist, its sections one after another.
        False: a stop or another play came while this one was getting ready."""
        turn = self.stop()
        self.guest, self.taking, self.staged = False, once or hold, staged and mode != "pattern"
        if mode != "pattern" and not (in_fl or hold or once or loop) and self._empty():
            self.hush()  # nothing here means nothing in FL either, whatever is on its playlist
            self.emit({"event": "yield", "text": EMPTY})
            return False
        if not in_fl and self.here is not None and self.here_now():
            self.hush()
            return self._alone(mode, start, pattern, once, hold, loop, into, turn)
        self.alone = False
        if self.here is not None:
            self.here.cut()  # FL plays now: no echo of ours under it
        # can take seconds: FL may open the song first
        copy = None
        if mode != "pattern":
            # FL has no copy of Create's playlist: steps play it there
            in_fl = not self.staged and (self.native(True) if in_fl else self.native())
        else:
            copy = None if steps or once or loop else self.number(pattern or "")
            in_fl = copy is not None
        with self._lock:
            if turn != self._turn:
                return False
            self.once = once
            self.only = (start, loop) if loop > 0 else None
            self.in_fl = in_fl
            self.mode = "pattern" if mode == "pattern" else "song"
            self.pattern_id = pattern
            self._round = self.project().pattern(pattern or "") if copy else None
            self._bars = copy[1] if copy else 0
            self.bar = max(0, min(start, self._length() - 1))
            if self._spans():
                first, end = self._looped()
                if not first <= start < end:
                    start, into = first, 0.0
                self.bar = start
            if copy:
                self._find_inserts()
                self.raw("patterns.select", {"index": copy[0]})
                ppq = int(self.raw("transport.get_state", {}).get("ppq", 96))
                ticks = self.bar * ppq * 4
                self.raw("transport.set_position", {"ticks": ticks, "mode": "pattern"})
                return self._begin(self._follow, hold, turn)
            if self.in_fl:
                self._ready_native(min(0.999, max(0.0, into)))
                return self._begin(self._follow, hold, turn)
            self.raw("live.prepare", {})
            self._written = self.project().channels()
            self._half = 0
            self._write(0, self.bar)
            self._write(1, self._next(self.bar))
            self._find_inserts()
            self.raw("transport.set_position", {"ticks": 0, "mode": "pattern"})
            return self._begin(self._run, hold, turn)

    def _empty(self) -> bool:
        p = self.project()
        return not p.clips and not p.outside

    def _begin(
        self, follow: Callable[[threading.Event], None], hold: bool, turn: int, *,
        tell: bool = True,
    ) -> bool:  # fmt: skip
        def start() -> bool:
            with self._swap:
                if turn != self._turn:
                    return False
                if self.alone:
                    self.here.play((self.bar + self._into) * 4)
                elif tell:
                    self.raw("transport.play", {})
                self.playing = True
                halt = self._halt = threading.Event()
                thread = threading.Thread(
                    target=follow, args=(halt,), name="fruity-player", daemon=True
                )
                thread.start()
                self._thread = thread
            self._announce()
            return True

        if not hold:
            return start()
        with self._swap:
            if turn != self._turn:
                return False
            self._armed = start
        return True

    def take_up(self, mode: str, pattern: str | None, at: float, *, recording: bool) -> bool:
        """FL already plays this song, started there: follow it. False when something of ours
        started meanwhile. FL's own loop and end are left as they are."""
        with self._lock, self._swap:
            if self.playing:
                return False
            turn = self.cancel()
            self.once, self.only, self.taking = False, None, False
            self.alone, self.in_fl, self.guest = False, True, True
            self.staged = False
            self.mode, self.pattern_id = mode, pattern
            pat = self.project().pattern(pattern or "") if mode == "pattern" else None
            self._round, self._bars = pat, pat.bars if pat else 0
            self.bar, self.own_loop = int(at), False
            self._asked = self._looped() if self._spans() and recording else (0, 0)
        self._find_inserts()
        return self._begin(self._follow, False, turn, tell=False)

    def _alone(
        self, mode: str, start: int, pattern: str | None, once: bool, hold: bool, loop: int,
        into: float, turn: int,
    ) -> bool:  # fmt: skip
        with self._lock:
            if turn != self._turn:
                return False
            self.once, self.only = once, (start, loop) if loop > 0 else None
            self.alone, self.in_fl, self._round = True, False, None
            self.mode = "pattern" if mode == "pattern" else "song"
            self.pattern_id = pattern
            self.bar = max(0, min(start, self._length() - 1))
            self._into = min(0.999, max(0.0, into))
            if self._spans():
                first, end = self._looped()
                if not first <= start < end:
                    self.bar, self._into = first, 0.0
            self._load()
            return self._begin(self._listen, hold, turn)

    def _load(self) -> None:
        """Give our own player the song as it is now."""
        p = self.project()
        first, end = self._looped() if self._spans() else (0, self._length())
        round_ = self.mode == "pattern" or self._spans() or p.loop
        self.here.curved = self.mode == "song"
        self.here.load(p)
        self.here.song(
            p, self.pattern_id if self.mode == "pattern" else None, (first * 4.0, end * 4.0),
            bool(round_ and not self.once), float(p.tempo or 130),
        )  # fmt: skip

    def _listen(self, halt: threading.Event) -> None:
        """Our own player plays; we report where it is and how loud."""
        began, first = time.monotonic(), None
        while not halt.wait(POLL):
            beat, tracks, buses = self.here.now()
            first = beat if first is None else first
            if began and beat != first:
                began, self._waits = 0.0, STUCK  # it runs
            elif began and time.monotonic() - began > self._waits:
                self._waits = STUCK
                self._no_speakers(halt)
                return
            if beat < 0:
                self._ended(halt, tell_fl=False)
                return
            if int(beat / 4) != self.bar:
                self.bar = int(beat / 4)
                self._announce()
            self.emit({"event": "tick", "bar": self.bar, "frac": round(beat / 4 % 1, 3)})
            for i, v in enumerate(buses):
                self.peaks[i] = max(v, self.peaks.get(i, 0.0))
            levels = {str(i): round(v, 3) for i, v in enumerate(buses)}
            hits = {str(i): round(v, 3) for i, v in enumerate(tracks) if v > 0.002}
            self.emit({"event": "meter", "levels": levels, "channels": hits})

    def _no_speakers(self, halt: threading.Event) -> None:
        """Another program holds the speakers for itself, FL with some ASIO drivers. FL plays the
        song then, when it has it."""
        spot = (self.mode, self.bar, self.pattern_id, self._turn)
        self._ended(halt, tell_fl=False)
        self.here.stop()
        if self.no_sound() and spot[3] == self._turn:
            self.play(*spot[:3], in_fl=True)

    def go(self) -> None:
        """Start what `play(hold=True)` made ready."""
        with self._lock:
            start, self._armed = self._armed, None
            if start is None or not start():
                raise ValueError("nothing is ready to play")

    def _find_inserts(self) -> None:
        self.peaks = {}
        with contextlib.suppress(Exception):
            rack: list[dict[str, Any]] = self.raw("channels.list", {}) or []
            used = {int(c.get("mixer", 0)) for c in rack}
            self._inserts = sorted({0} | {i for i in used if i > 0})[:32]

    def _ready_native(self, into: float = 0.0) -> None:
        self._find_inserts()
        ppq = int(self.raw("transport.get_state", {}).get("ppq", 96))
        self._range(ppq)
        ticks = round((self.bar + into) * ppq * 4)
        self.raw("transport.set_position", {"ticks": ticks, "mode": "song"})

    def _range(self, ppq: int) -> None:
        """FL loops the bars itself, without a gap. Its script is older than this when asked to
        do it fails: then we send it back at the end of the last bar."""
        first, end = self._looped() if self._spans() else (0, 0)
        self.own_loop = False
        self._asked = (first, end)
        try:
            self.raw("arrangement.loop", {"start": first * ppq * 4, "end": end * ppq * 4})
        except Exception as e:
            log.info("FL can't loop a range yet: %s", e)
            self.own_loop = self._spans()

    def _ended(self, halt: threading.Event, *, tell_fl: bool, rest: float | None = None) -> None:
        """The music is over by itself. Not ours to say once something else has taken over.
        `rest`: the bar where FL's playhead stands, when it was stopped or paused there."""
        with self._swap:
            if halt.is_set():
                return
            if tell_fl:
                self._silence()
            self.playing = False
            self.moved = time.monotonic()
        self._announce(rest)

    def _follow(self, halt: threading.Event) -> None:
        """FL plays its own playlist, or its own copy of a pattern; we report where it is."""
        polls, metering = 0, True
        while not halt.wait(POLL):
            try:
                polls += 1
                state = self._where(metering and polls % 2 == 0)
                bar_ticks = int(state.get("ppq", 96)) * 4
                at = int(state.get("ticks", 0)) / bar_ticks
                spans = self._spans()
                first, end = self._looped() if spans else (0, 0)
                if (first, end) != self._asked:  # changed while it plays
                    self._range(bar_ticks // 4)
                    if spans and not first <= at < end:
                        self.raw(
                            "transport.set_position", {"ticks": first * bar_ticks, "mode": "song"}
                        )
                        at = float(first)
                if self.own_loop and at >= end - 0.02:
                    self.raw("transport.set_position", {"ticks": first * bar_ticks, "mode": "song"})
                    at = float(first)
                over = not spans and at >= self._length()
                if self.mode == "pattern":  # FL goes round by itself
                    at, over = at % self._length(), False
                if self.once:  # a little early, or FL's own loop starts the song again
                    over = at >= self._length() - 0.03 or at < self.bar - 1
                if self.guest:  # it goes round, or on, as it does without us
                    over = False
                if over and not self.once and self.project().loop and state.get("playing"):
                    self.raw("transport.set_position", {"ticks": 0, "mode": "song"})
                    at = 0.0
                elif over or not state.get("playing"):
                    on = bool(state.get("playing"))
                    stands = None if on or self.mode != "song" else round(at, 3)
                    self._ended(halt, tell_fl=on, rest=stands)
                    return
                if int(at) != self.bar:
                    self.bar = int(at)
                    self._announce()
                self.emit({"event": "tick", "bar": int(at), "frac": round(at % 1, 3)})
                if metering and polls % 2 == 0:
                    metering = self._meter(state.get("peaks"))
            except Exception as e:
                log.warning("player: %s", e)
                time.sleep(0.2)

    def seek(self, bar: float) -> bool:
        """Carry on from another bar without a break. False when it has to be played anew: the
        live player's next bars are already in FL."""
        with self._lock:
            if not self.playing or not (self.in_fl or self.alone):
                return False
            if self.mode != "song":  # a pattern by itself: only our own player can jump in it
                if not self.alone or not self.pattern_id:
                    return False
                at = max(0.0, min(bar, self._length() - 0.001))
                self.bar = int(at)
                self.here.play(at * 4.0)
                self._announce()
                return True
            first, end = self._looped() if self._spans() else (0, self._length())
            bar = bar if first <= bar < end else first
            if self.alone:
                self.bar = int(bar)
                self.here.play(bar * 4.0)
                self._announce()
                return True
            ppq = int(self.raw("transport.get_state", {}).get("ppq", 96))
            self.raw("transport.set_position", {"ticks": round(bar * ppq * 4), "mode": "song"})
            self.bar = int(bar)
            self._announce()
            return True

    def jump(self, span: tuple[int, int], bar: int) -> None:
        """While FL plays its playlist: loop other bars, from `bar`, at once."""
        with self._lock:
            project = self.project()
            if self.alone:
                project.span, self.bar = span, bar
                self._load()
                self.here.play(bar * 4.0)
                self._announce()
                return
            ppq = int(self.raw("transport.get_state", {}).get("ppq", 96))
            project.span = span
            self._range(ppq)
            self.raw("transport.set_position", {"ticks": bar * ppq * 4, "mode": "song"})
            self.bar = bar
            self._announce()

    def cancel(self) -> int:
        """A play that is still getting ready won't start. Its number, for whoever comes next."""
        with self._swap:
            self._turn += 1
            self._armed = None
            return self._turn

    def spot(self) -> tuple[str, int, str | None, int] | None:
        """What plays and where, to go on from there after FL opened the song again."""
        if not self.playing or self.once or self.only:
            return None
        return self.mode, self.bar, self.pattern_id, self._turn

    def resume(self, spot: tuple[str, int, str | None, int]) -> None:
        mode, bar, pattern, turn = spot
        if turn == self._turn and not self.playing:  # nobody pressed stop or play since
            self.play(mode, bar, pattern)

    def stop(self, *, keep: bool = False) -> int:
        """`keep`: only what sounds now. A play that is getting ready still starts."""
        with self._swap:
            turn = self._turn if keep else self.cancel()
            self._armed, self.taking = None, False
            thread, self._thread = self._thread, None
            self._halt.set()
            was, self.playing = self.playing, False
            self.moved = time.monotonic()
            if was:
                with contextlib.suppress(Exception):
                    self._silence()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        if was:
            self._announce()
        return turn

    def _silence(self) -> None:
        if self.alone:
            self.here.stop()
            return
        self.raw("transport.stop", {})
        if self.mode == "song" and not self.in_fl:  # it needed FL's pattern mode: give it back
            self.raw("transport.set_loop_mode", {"mode": "song"})

    def refresh(self) -> None:
        """The project changed: rewrite what's sounding now and next."""
        if not self.playing:
            return
        if self.alone:
            with self._lock:
                self._load()
            return
        if self.in_fl:  # FL's own playlist catches up on the next play
            was = self._round
            if was is not None and self.project().pattern(was.id) != was:
                self.play("pattern", self.bar, was.id, steps=True)
            return
        with self._lock:
            self._write(self._half, self.bar)
            self._write(1 - self._half, self._next(self.bar))

    def _where(self, levels: bool) -> dict[str, Any]:
        """FL's place, with the levels in the same message when it's time for them."""
        return self.raw("transport.get_state", {"tracks": self._inserts} if levels else {})

    def _meter(self, levels: Any = None) -> bool:
        """FL's live levels, asked for when they didn't come along: FL's script is from before
        0.10.0. False when it's too old to have them at all."""
        try:
            if levels is None:
                levels = self.raw("mixer.peaks", {"tracks": self._inserts})
        except Exception as e:
            log.info("no meters: %s", e)
            return False
        if not isinstance(levels, list):
            return False
        now: dict[int, float] = dict(zip(self._inserts, map(float, levels), strict=False))  # pyright: ignore[reportUnknownArgumentType]
        for i, v in now.items():
            self.peaks[i] = max(v, self.peaks.get(i, 0.0))
        self.emit({"event": "meter", "levels": {str(i): round(v, 3) for i, v in now.items()}})
        return True

    def _announce(self, rest: float | None = None) -> None:
        self.emit(
            {
                **({} if rest is None else {"rest": rest}),
                "by": "here" if self.alone else "fl",
                "why": "" if self.alone or self.guest or not self.playing else self.why(),
                **({"without": self.without()} if self.alone and self.playing else {}),
                "event": "player",
                "playing": self.playing,
                "mode": self.mode,
                **({"staged": True} if self.staged else {}),
                "bar": self.bar,
                "pattern": self.pattern_id,
                "length": self._length(),
            }
        )

    def _run(self, halt: threading.Event) -> None:
        bar_ticks = None
        polls, metering = 0, True
        while not halt.wait(POLL):
            try:
                polls += 1
                state = self._where(metering and polls % 3 == 0)
                if bar_ticks is None:
                    bar_ticks = int(state.get("ppq", 96)) * 4
                if not state.get("playing"):
                    self._ended(halt, tell_fl=False)  # stopped in FL itself
                    return
                half = (int(state.get("ticks", 0)) // bar_ticks) % 2
                frac = (int(state.get("ticks", 0)) % bar_ticks) / bar_ticks
                if half != self._half:
                    with self._lock:
                        if halt.is_set():
                            return
                        nxt = self._next(self.bar)
                        if nxt is None:  # song over
                            self._ended(halt, tell_fl=True)
                            return
                        self._half = half
                        self.bar = nxt
                        self._write(1 - half, self._next(self.bar))
                    self._announce()
                self.emit({"event": "tick", "bar": self.bar, "frac": round(frac, 3)})
                if metering and polls % 3 == 0:
                    metering = self._meter(state.get("peaks"))
            except Exception as e:  # a hiccup on the link: keep going, FL keeps looping
                log.warning("player: %s", e)
                time.sleep(0.2)
