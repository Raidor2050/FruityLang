"""Looping a range of bars: the song's span, the player's own loop, and what rebuilds FL's file."""

# pyright: basic

from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from fruitylang.studio import edits, files, model
from fruitylang.studio.player import Player


def _song(loop: bool = True) -> model.Project:
    return model.Project(
        loop=loop,
        patterns=[model.Pattern(id="a", bars=1, rows={"0": [100, 0, 0, 0] * 4})],
        clips=[model.Clip(id="c", pattern="a", lane=0, start=0, bars=8)],
    )


class Raw:
    """A scripted FL: records every call, answers the transport, can refuse some ops."""

    def __init__(self, refuse: str = "") -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.ticks, self.playing, self.refuse = 0, True, refuse

    def __call__(self, op: str, args: dict[str, Any] | None = None) -> Any:
        self.calls.append((op, args or {}))
        if op == self.refuse:
            raise RuntimeError("unknown op")
        if op == "transport.get_state":
            return {"ticks": self.ticks, "ppq": 96, "playing": self.playing}
        return None

    def of(self, op: str) -> list[dict[str, Any]]:
        return [a for o, a in self.calls if o == op]


def _until(test: Any, secs: float = 2.0) -> bool:
    end = time.time() + secs
    while not test() and time.time() < end:
        time.sleep(0.01)
    return bool(test())


def test_looped_is_the_span_or_the_whole_song() -> None:
    song = _song()
    assert song.looped() == (0, 8)
    song.span = (2, 3)
    assert song.looped() == (2, 5)
    song.span = (6, 0)
    assert song.looped() == (6, 7), "a span is at least one bar"


def test_the_loop_edit_sets_and_clears_the_span() -> None:
    song = _song()
    out = edits.apply(song, [{"do": "loop", "on": True, "start": 2, "bars": 3}])
    assert out.span == (2, 3) and out.loop and song.span is None
    assert edits.apply(out, [{"do": "loop", "on": False}]).span == (2, 3)  # no bars: untouched
    assert edits.apply(out, [{"do": "loop", "on": True, "bars": 0}]).span is None
    assert edits.apply(song, [{"do": "loop", "bars": 2, "start": -4}]).span == (0, 2)


def test_the_span_loops_only_while_the_song_loops() -> None:
    song = _song()
    song.span = (2, 3)
    player = Player(Raw(), lambda: song, lambda e: None)
    assert [player._next(b) for b in (2, 3, 4)] == [3, 4, 2]
    song.loop = False
    assert player._next(4) == 5, "no loop: the span is just a song"
    assert player._next(7) is None
    song.loop = True
    player.once = True
    assert player._next(4) == 5, "a take is recorded once, whatever loops"
    player.once = False
    player.mode = "pattern"
    assert player._spans() is False


def test_play_loop_goes_round_whatever_the_song_does() -> None:
    song = _song(loop=False)
    raw = Raw()
    player = Player(raw, lambda: song, lambda e: None)
    player.play("song", 5, loop=2)
    try:
        assert player.only == (5, 2) and player.bar == 5
        assert [player._next(b) for b in (5, 6)] == [6, 5]
        starts = {w["start"] for w in raw.of("steps.write")}
        assert starts == {0, 16}
    finally:
        player.stop()
    player.play("song", 1)
    try:
        assert player.only is None and player._next(7) is None
    finally:
        player.stop()


def test_playing_from_outside_the_span_starts_at_its_first_bar() -> None:
    song = _song()
    song.span = (2, 3)
    player = Player(Raw(), lambda: song, lambda e: None)
    player.play("song", 0)
    try:
        assert player.bar == 2
    finally:
        player.stop()


def test_the_live_player_wraps_at_the_end_of_the_range() -> None:
    song = _song()
    raw = Raw()
    seen: list[dict[str, Any]] = []
    player = Player(raw, lambda: song, seen.append)
    player.play("song", 2, loop=2)
    try:
        raw.ticks = 400  # into the second half: bar 3 sounds
        assert _until(lambda: player.bar == 3)
        raw.calls.clear()
        raw.ticks = 800  # the first half again: the loop is back at bar 2
        assert _until(lambda: player.bar == 2)
    finally:
        player.stop()


def test_in_fl_the_range_is_asked_of_fl() -> None:
    song = _song()
    song.span = (2, 3)
    raw = Raw()
    player = Player(raw, lambda: song, lambda e: None, native=lambda: True)
    player.play("song", 2)
    try:
        assert raw.of("arrangement.loop") == [{"start": 2 * 384, "end": 5 * 384}]
        assert raw.of("transport.set_position")[0] == {"ticks": 2 * 384, "mode": "song"}
        assert not player.own_loop and not raw.of("steps.write")
    finally:
        player.stop()


def test_whole_song_in_fl_asks_for_no_range() -> None:
    raw = Raw()
    player = Player(raw, _song, lambda e: None, native=lambda: True)
    player.play("song", 0)
    try:
        assert raw.of("arrangement.loop") == [{"start": 0, "end": 0}]
    finally:
        player.stop()


def test_an_old_script_means_the_player_loops_the_range_itself() -> None:
    song = _song()
    song.span = (2, 3)
    raw = Raw(refuse="arrangement.loop")
    player = Player(raw, lambda: song, lambda e: None, native=lambda: True)
    player.play("song", 2)
    try:
        assert player.own_loop
        raw.calls.clear()
        raw.ticks = 5 * 384  # the end of bar 4
        assert _until(lambda: bool(raw.of("transport.set_position")))
        assert raw.of("transport.set_position")[0] == {"ticks": 2 * 384, "mode": "song"}
    finally:
        player.stop()


def test_jump_loops_other_bars_at_once() -> None:
    song = _song()
    raw = Raw()
    seen: list[dict[str, Any]] = []
    player = Player(raw, lambda: song, seen.append, native=lambda: True)
    player.play("song", 0)
    try:
        player.jump((4, 2), 5)
        assert song.span == (4, 2) and player.bar == 5
        assert raw.of("arrangement.loop")[-1] == {"start": 4 * 384, "end": 6 * 384}
        assert {"ticks": 5 * 384, "mode": "song"} in raw.of("transport.set_position")
        assert seen[-1]["event"] == "player" and seen[-1]["bar"] == 5
    finally:
        player.stop()


def test_hold_waits_for_go() -> None:
    raw = Raw()
    player = Player(raw, _song, lambda e: None)
    player.play("song", 0, hold=True, loop=2)
    assert not player.playing and not raw.of("transport.play")
    player.go()
    try:
        assert player.playing and len(raw.of("transport.play")) == 1
    finally:
        player.stop()
    with pytest.raises(ValueError, match="nothing is ready"):
        player.go()


def test_only_the_song_changes_what_fl_is_built_from() -> None:
    base = _song()
    base.genre, base.take = "", ""
    before = files.fingerprint(base)
    for change in (
        lambda p: setattr(p, "span", (2, 3)),
        lambda p: setattr(p, "loop", False),
        lambda p: setattr(p, "genre", "house"),
        lambda p: setattr(p, "take", "abc"),
        lambda p: setattr(p.arrangements[0], "take", "abc"),
    ):
        p = base.model_copy(deep=True)
        change(p)
        assert files.fingerprint(p) == before
    for change in (
        lambda p: setattr(p.clips[0], "bars", 4),
        lambda p: setattr(p.clips[0], "start", 1),
        lambda p: p.clips.append(model.Clip(id="d", pattern="a", lane=1, start=0, bars=1)),
        lambda p: setattr(p, "tempo", 100.0),
    ):
        p = base.model_copy(deep=True)
        change(p)
        assert files.fingerprint(p) != before


# ── two at once ───────────────────────────────────────────────────────────


def _players() -> int:
    return sum(t.name == "fruity-player" for t in threading.enumerate())


@pytest.mark.parametrize("in_fl", [True, False])
def test_a_stop_while_the_song_is_still_opening_wins(in_fl: bool) -> None:
    """Opening a song in FL takes seconds. Pressing stop meanwhile must not end in music."""
    raw, opening, opened = Raw(), threading.Event(), threading.Event()

    def native() -> bool:
        opening.set()
        opened.wait(5)
        return in_fl

    player = Player(raw, _song, lambda _e: None, native)
    said: list[bool] = []
    asked = threading.Thread(target=lambda: said.append(player.play("song")))
    asked.start()
    assert opening.wait(5)
    player.stop()
    opened.set()
    asked.join(5)
    assert said == [False]
    assert not player.playing and not raw.of("transport.play")


def test_of_two_plays_at_once_only_the_newest_plays() -> None:
    raw, opening, opened, turns = Raw(), threading.Event(), threading.Event(), iter([1, 2])

    def native() -> bool:
        if next(turns) == 1:
            opening.set()
            opened.wait(5)
        return False

    player, before = Player(raw, _song, lambda _e: None, native), _players()
    said: list[bool] = []
    first = threading.Thread(target=lambda: said.append(player.play("song", 0)))
    first.start()
    assert opening.wait(5)
    assert player.play("song", 3) is True
    opened.set()
    first.join(5)
    assert said == [False] and player.playing and player.bar == 3
    assert len(raw.of("transport.play")) == 1
    assert _players() == before + 1
    player.stop()
    assert _players() == before and not player.playing


def test_what_was_made_ready_cant_start_after_a_stop() -> None:
    raw = Raw()
    player = Player(raw, _song, lambda _e: None)
    assert player.play("song", hold=True) is True
    player.stop()
    with pytest.raises(ValueError, match="nothing is ready"):
        player.go()
    assert not raw.of("transport.play")


def test_the_log_says_when(capsys: pytest.CaptureFixture[str]) -> None:
    import logging
    import re

    from fruitylang.daemon.__main__ import start_log

    root, quiet = logging.getLogger(), logging.getLogger("asyncio")
    kept, filters = root.handlers[:], quiet.filters[:]
    root.handlers.clear()
    try:
        start_log()
        try:
            raise ConnectionResetError(10054, "closed")
        except ConnectionResetError:
            quiet.error("a window went away", exc_info=True)
        quiet.error("something else")
    finally:
        root.handlers[:], quiet.filters[:] = kept, filters
    err = capsys.readouterr().err
    assert re.search(
        r"(?m)^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d WARNING fruityd: FruityLang \S+ started$", err
    )
    assert "went away" not in err and "something else" in err
