"""FruityLang and FL never play at once, and each knows where the other is (studio/turns.py)."""

# pyright: basic
from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import model

BAR = 96 * 4


class Here:
    """Our own player, without a speaker: it remembers whether FL was quiet when it began."""

    def __init__(self) -> None:
        self.on, self.beat, self.clash, self.rings = False, 0.0, False, False
        self.runs = True  # the speakers are free
        self.fl: Callable[[], bool] = lambda: False
        self.able = True

    def load(self, p: Any) -> None: ...
    def song(self, *a: Any) -> None: ...
    def unshow(self) -> None: ...
    def rest(self) -> None: ...

    def play(self, beat: float) -> None:
        self.on, self.beat, self.clash = True, beat, self.clash or self.fl()
        self.rings = True

    def stop(self) -> None:
        self.on = False

    def cut(self) -> None:
        self.on = self.rings = False

    def now(self) -> tuple[float, list[float], list[float]]:
        self.beat += 0.001 if self.runs else 0
        return self.beat, [], []


class Two:
    """The simulated FL with this song open, and our own player beside it."""

    def __init__(self, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
        engine.client()
        s = self.studio = engine.studio
        song = model.Project(
            name="Song", linked="Song 1.flp", loop=True,
            rack=[model.Instrument(name="Keys", sound="k.wav")],
            patterns=[model.Pattern(id="p", name="Keys", bars=1, rows={"0": [100] * 16})],
            clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=8)],
        )  # fmt: skip
        s.adopt(song)
        self.ours, self.old, self.can = True, False, True
        self.opened = 0
        self.here = Here()
        self.fl: Any = engine.make_client.fake.project
        self.fl.loop_mode = 1  # its playlist
        self.here.fl = lambda: self.fl.playing
        s.here = s.player.here = self.here
        s.player.here_now = lambda: self.can
        monkeypatch.setattr(s.files, "ours", lambda: self.ours)
        monkeypatch.setattr(s.files, "title", lambda: "Song" if self.ours else "Other")
        monkeypatch.setattr(s.files, "stale", lambda: self.old)
        s.player.native = self._native
        self.said: list[dict[str, Any]] = []
        engine.on_event(lambda n, e: self.said.append(e) if n == "studio" else None)
        s.mirror.start()

    def _native(self, sure: bool = False) -> bool:
        self.sure = sure
        if self.old:
            self.opened, self.old = self.opened + 1, False
        return True

    def press(self, on: bool = True) -> None:
        """Play or stop in FL itself."""
        self.fl.playing = on
        self.studio.mirror.heard("state", {"data": self.state()})

    def state(self) -> dict[str, Any]:
        return dict(self.studio.engine.raw("transport.get_state", {}))

    def events(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.said if e["event"] == kind]


@pytest.fixture
def two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Two]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    t = Two(e, monkeypatch)
    yield t
    e.close()


def until(what: Callable[[], bool], seconds: float = 4) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


def test_playing_here_stops_fl_first(two: Two) -> None:
    two.ours = False  # whatever FL plays: also another project
    two.press()
    assert two.studio.player.play("song") and two.studio.player.alone
    assert two.here.on and not two.here.clash and not two.fl.playing
    time.sleep(0.6)
    assert two.here.on and not two.fl.playing  # what FL said just before doesn't stop us


def test_play_in_fl_stops_us_and_we_follow_it(two: Two) -> None:
    p = two.studio.player
    p.play("song")
    time.sleep(0.4)
    two.fl.ticks = 2 * BAR
    two.press()
    assert until(lambda: not two.here.on and p.playing and not p.alone)
    assert p.bar == 2 and two.fl.playing
    assert not two.here.rings  # no echo of ours under FL's music
    assert two.events("yield") and until(lambda: two.events("player")[-1]["by"] == "fl")
    p.stop()  # our stop button stops FL
    assert not two.fl.playing


def test_play_in_fl_with_another_project_only_stops_us(two: Two) -> None:
    p, two.ours = two.studio.player, False
    p.play("song")
    time.sleep(0.4)
    two.press()
    assert until(lambda: not p.playing) and not two.here.on
    time.sleep(0.3)
    assert two.fl.playing and not p.playing


def test_play_in_fl_is_shown_and_its_pause_kept(two: Two) -> None:
    p = two.studio.player
    two.fl.loop_mode, two.fl.ticks = 1, 3 * BAR
    two.press()
    assert until(lambda: p.playing) and p.bar == 3 and p.guest
    two.fl.ticks = 3 * BAR + BAR // 2
    time.sleep(0.1)
    two.fl.playing = False
    assert until(lambda: not p.playing)
    assert two.events("player")[-1]["rest"] == 3.5


def test_fl_gets_the_newest_song_when_play_is_pressed_there(two: Two) -> None:
    p, two.old = two.studio.player, True
    two.fl.loop_mode, two.fl.ticks = 1, 4 * BAR
    two.press()
    assert until(lambda: p.playing and two.opened == 1)
    assert (
        two.sure and not p.alone and p.in_fl and p.bar == 4 and two.fl.playing and not two.here.on
    )
    p.stop()


def test_a_missed_event_is_made_up_for(two: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    p = two.studio.player
    p.play("song")
    time.sleep(0.4)
    monkeypatch.setattr(two.studio.mirror, "heard", lambda *a: None)
    two.fl.playing = True  # and FL says nothing
    assert until(lambda: not two.here.on, 6)
    p.stop()


def test_fl_that_kept_playing_is_stopped_not_us(two: Two) -> None:
    two.studio.player.play("song")
    time.sleep(0.4)
    two.fl.playing, two.studio.turns.quiet = True, False  # FL didn't answer when we began
    two.studio.turns.heard(two.state())
    assert until(lambda: not two.fl.playing) and two.here.on
    two.studio.player.stop()


def test_the_playheads_go_along_while_nothing_plays(two: Two) -> None:
    two.fl.loop_mode = 1
    two.studio.turns.heard(two.state())
    assert two.studio.turns.cue(5.25)
    assert until(lambda: two.fl.ticks == round(5.25 * BAR))
    time.sleep(0.7)
    assert not two.events("head")  # that was us
    two.fl.ticks = 2 * BAR
    two.studio.mirror.heard("state", {"data": two.state()})
    assert until(lambda: bool(two.events("head"))) and two.events("head")[-1]["at"] == 2
    two.ours = False
    assert not two.studio.turns.cue(1)  # another project's playhead is left alone


def test_fl_plays_it_when_it_keeps_the_speakers(two: Two) -> None:
    p, two.here.runs = two.studio.player, False
    p.play("song", 3)
    # the very first play waits longer before it gives up
    assert until(lambda: two.fl.playing and p.playing and not p.alone, 8)
    assert p.bar == 3 and two.studio.turns.deaf and not two.here.on
    p.stop()
    two.ours = False  # and when FL can't: it says so
    p.play("song", 3)
    assert until(lambda: not p.playing) and "Close it" in two.events("yield")[-1]["text"]


def test_what_is_for_fl_and_what_is_not(two: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.studio.here import Here as Real

    s, real = two.studio, Real.__new__(Real)
    monkeypatch.setattr(s.engine, "fake", False)
    monkeypatch.setattr(s.engine, "link", lambda: "x")
    monkeypatch.setattr(s.here, "sounds", real.sounds, raising=False)
    monkeypatch.setattr("fruitylang.setup.locate.load_config", dict)
    assert s.plays_here()  # samples only: all ours
    s.player.taking = True
    assert not s.plays_here()
    s.player.taking = False
    s.project.rack[0].sound = ""  # a channel made in FL: we don't know what it sounds like
    assert not s.plays_here() and "only FL has" in s.turns.who()[1]
    s.project.rack[0].sound = "Sytrus.fst"
    assert s.plays_here()  # with a sound that is like it
    s.project.rack[0].sound = "k.wav"
    s.project.mixer["1"] = model.Strip(
        effects={"0": model.Effect(name="Fruity Reeverb 2", preset="r.fst")}
    )
    assert s.plays_here()  # our reverb, set the way FL's is
    monkeypatch.setattr("fruitylang.setup.locate.load_config", lambda: {"sound": "fl"})
    assert not s.plays_here() and "Settings" in s.turns.who()[1]
    monkeypatch.setattr(s.engine, "fake", True)


def test_a_pattern_that_goes_round_jumps_without_a_break(two: Two) -> None:
    p, went = two.studio.player, []
    song = two.studio.project
    pattern = song.patterns[0]
    assert not p.seek(0.5)  # nothing plays yet
    p.play("pattern", 0, pattern.id, into=0.25)
    assert until(lambda: p.playing and p.alone)
    play = two.here.play
    two.here.play = lambda beat: (went.append(beat), play(beat))[1]  # type: ignore[method-assign]
    assert p.seek(0.5) and went == [2.0] and p.bar == 0
    assert p.seek(99) and p.bar == pattern.bars - 1  # never past its end
    p.stop()
