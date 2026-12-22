"""Play while FL still has to open the song, or is just opening it."""

# pyright: basic
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import files as F
from fruitylang.studio import model


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    yield e
    e.fake = True
    e.close()


class FL:
    """Stands in for FL opening project files: which one it has, and when it was told to play."""

    def __init__(self, engine: Engine, monkeypatch: pytest.MonkeyPatch, takes: float = 0.3) -> None:
        engine.client()  # linked, as the watcher does it
        studio = engine.studio
        self.has, self.played, self.opened, self.takes = "", [], 0, takes
        chord: Any = {"0": [(0, 16, n, 100) for n in (60, 64, 67)]}
        song = model.Project(
            name="Song", linked="Song 1.flp", rack=[model.Instrument(name="Keys", sound="k.fst")],
            patterns=[model.Pattern(id="p", name="Keys", bars=1, roll=chord)],
            clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=8)],
        )  # fmt: skip
        studio.adopt(song)
        studio.project.linked = "Song 1.flp"
        self.studio, raw = studio, studio.player.raw

        def tell(op: str, args: dict[str, Any]) -> Any:
            if op == "transport.play":
                self.played.append(self.has)
            return {} if op in ("arrangement.loop", "project.info") else raw(op, args)

        def build() -> Path:
            studio.project.built = F.fingerprint(studio.project)
            return Path("Song 2.flp")

        def loaded(before: int, seconds: float) -> bool:
            time.sleep(self.takes)
            self.has, self.opened = studio.project.built, self.opened + 1
            return True

        monkeypatch.setattr(studio.player, "raw", tell)
        monkeypatch.setattr(engine, "raw", tell)
        monkeypatch.setattr(engine, "detect_fl", lambda: [])
        monkeypatch.setattr(F.assets, "fl_exe", lambda: tmp)
        monkeypatch.setattr(F.subprocess, "Popen", lambda *a, **k: None)
        monkeypatch.setattr(F, "SYNC_AFTER", 0.3)
        for name, how in (("ours", lambda: True), ("build", build), ("_wait_loaded", loaded)):
            monkeypatch.setattr(studio.files, name, how)
        monkeypatch.setattr(studio, "tell_lanes", lambda p: None)
        studio.player.here_now = lambda: False  # a song FL plays (turns.who)
        engine.fake = False


tmp = Path(__file__)


def _until(what: Callable[[], bool], seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


def test_one_press_opens_the_song_and_plays_it(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fl, player = FL(engine, monkeypatch), engine.studio.player
    assert engine.studio.files.stale()
    assert player.play("song") and player.playing and player.in_fl
    assert fl.opened == 1 and fl.played == [engine.studio.project.built]
    player.stop()


def test_a_stop_while_it_opens_still_counts(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fl, player, said = FL(engine, monkeypatch, 0.5), engine.studio.player, []
    t = threading.Thread(target=lambda: said.append(player.play("song")))
    t.start()
    time.sleep(0.2)
    player.stop()
    t.join(5)
    assert said == [False] and not player.playing and not fl.played


def test_play_waits_for_a_song_on_its_way_to_fl(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fl, studio = FL(engine, monkeypatch), engine.studio
    studio.project.built = fl.has = F.fingerprint(studio.project)
    studio.project.rack.append(model.Instrument(name="Kick", sound="kick.fst"))  # a new sound
    studio.files.sync()
    t = time.monotonic()
    assert studio.player.play("song") and time.monotonic() - t < 2
    assert fl.played == [F.fingerprint(studio.project)]  # with the new sound, not the old song
    time.sleep(0.7)
    assert fl.opened == 1 and studio.player.playing  # and it isn't opened again under the music
    studio.player.stop()


def test_the_music_goes_on_after_a_new_sound_was_opened(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fl, studio = FL(engine, monkeypatch), engine.studio
    player = studio.player
    assert player.play("song")
    player.bar = 3
    studio.project.rack.append(model.Instrument(name="Kick", sound="kick.fst"))
    studio.files.sync()
    assert _until(lambda: len(fl.played) == 2 and player.playing)
    assert fl.played[1] == F.fingerprint(studio.project)
    studio.project.rack.append(model.Instrument(name="Hat", sound="hat.fst"))
    studio.files.sync()
    assert _until(lambda: not player.playing)
    player.stop()  # stopped by hand while FL opens it: it stays stopped
    assert _until(lambda: fl.opened == 3)
    time.sleep(0.3)
    assert not player.playing and len(fl.played) == 2


def test_play_pressed_in_fl_is_fls_own_playlist_and_the_newest(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fl, studio = FL(engine, monkeypatch), engine.studio
    studio.project.patterns = [model.Pattern(id="p", name="Beat", bars=1, rows={"0": [100] * 16})]
    assert studio.files.stale() and not studio._needs_fl(studio.project)  # steps would do
    assert studio.player.play("song", in_fl=True) and studio.player.in_fl
    assert fl.opened == 1 and fl.played == [studio.project.built]
    studio.player.stop()
