"""What's changed here is changed in FL at once, without a file (hand.py). FL is the simulator, with
the real device script in it."""

# pyright: basic
from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.flp import build as B
from fruitylang.flp import facts as F
from fruitylang.studio import files, model
from fruitylang.studio.service import Studio

FX = "C:/FL/Plugin database/Effects/Fruity/Fruity Reeverb 2.fst"


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    e.client()
    s: Studio = e.studio
    song = model.Project(
        name="Song", tempo=120.0, linked="Song 1.flp",
        rack=[model.Instrument(name=n, sound="k.wav", fresh=False) for n in ("Kick", "Hat")],
        patterns=[model.Pattern(id="p", name="Beat", bars=1, rows={"0": [100, 0, 0, 0] * 4})],
        clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=4)],
        mixer={"1": model.Strip(fresh=False, effects={
            "0": model.Effect(name="Fruity Reeverb 2", preset=FX, fresh=False)})},
    )  # fmt: skip
    song = model.Project.model_validate(song.model_dump())
    song.built = files.fingerprint(song)
    s.adopt(song)
    e.make_client.fake.project.mixer[1].plugins[0] = [["Decay", 0.5]]  # type: ignore[attr-defined]
    monkeypatch.setattr(e, "fake", False)
    monkeypatch.setattr(s.files, "ours", lambda: True)
    monkeypatch.setattr(s.files, "sync", lambda: s.synced.append(1))  # type: ignore[attr-defined]
    s.synced = []  # type: ignore[attr-defined]
    monkeypatch.setattr(s.mirror, "number", lambda pid: 1 if pid == "p" else None)
    yield e
    e.close()


def change(e: Engine, how: Any) -> model.Project:
    s = e.studio
    p = s.project.model_copy(deep=True)
    how(p)
    s.put(p.model_dump())
    assert s.hand.settle()
    return s.project


def fl(e: Engine) -> Any:
    return e.make_client.fake.project  # type: ignore[attr-defined]


def test_steps_are_in_fl_at_once_and_no_file_is_needed(engine: Engine) -> None:
    fl(engine).pattern = 2  # the user looks at another one
    change(engine, lambda p: p.patterns[0].rows.update({"1": [0, 0, 90, 0] * 4}))
    fl(engine).pattern, seen = 1, fl(engine).pattern
    assert seen == 2
    got = engine.raw("channels.step_grid", {"index": 1, "length": 16})
    assert got["bits"] == [0, 0, 1, 0] * 4
    assert not engine.studio.files.stale() and not engine.studio.synced  # type: ignore[attr-defined]


def test_a_clip_needs_the_file_and_undoing_it_doesnt(engine: Engine) -> None:
    s = engine.studio
    change(
        engine, lambda p: p.clips.append(model.Clip(id="d", pattern="p", lane=1, start=0, bars=1))
    )
    assert s.files.stale()
    change(engine, lambda p: p.clips.pop())
    assert not s.files.stale()


def test_levels_names_and_tempo(engine: Engine) -> None:
    def how(p: model.Project) -> None:
        p.rack[0].volume, p.rack[0].name, p.tempo = 0.5, "Boom", 99.0
        p.mixer["1"].volume = 0.6
        p.patterns[0].name = "Drums"

    change(engine, how)
    f = fl(engine)
    assert (f.channels[0].name, f.channels[0].volume, f.tempo) == ("Boom", 0.5, 99.0)
    assert f.mixer[1].volume == 0.6 and not engine.studio.files.stale()


def test_a_refusal_leaves_it_to_the_file(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    real, ask = engine.many, engine.raw

    def raw(op: str, args: Any) -> Any:
        if op == "patterns.write":
            raise OSError("no")
        return ask(op, args)

    def many(calls: Any) -> Any:
        return real(calls)

    monkeypatch.setattr(engine, "many", many)
    monkeypatch.setattr(engine, "raw", raw)
    change(engine, lambda p: p.patterns[0].rows.update({"1": [90] * 16}))
    assert engine.studio.files.stale()


def test_an_effect_is_mixed_in_without_opening_the_song(engine: Engine) -> None:
    change(engine, lambda p: setattr(p.mixer["1"].effects["0"], "mix", 0.4))
    assert engine.raw("mixer.slot", {"index": 1, "slot": 0}) == {"mix": 5120, "on": 1}
    assert not engine.studio.files.stale() and not engine.studio.synced  # type: ignore[attr-defined]


def test_steps_arent_written_under_a_pattern_fl_plays(engine: Engine) -> None:
    f = fl(engine)
    f.pattern, f.playing, f.loop_mode = 2, True, 0
    change(engine, lambda p: p.patterns[0].rows.update({"1": [90] * 16}))
    assert f.pattern == 2 and engine.studio.files.stale()


def test_fl_forgets_what_it_didnt_save(engine: Engine) -> None:
    s = engine.studio
    change(engine, lambda p: setattr(p, "tempo", 99.0))
    assert not s.files.stale()
    s.hand.forget()  # closed without saving
    assert s.files.stale()


def test_fast_edits_never_wait_for_fl(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    s, real = engine.studio, engine.many

    def slow(calls: Any) -> Any:
        time.sleep(0.3)
        return real(calls)

    monkeypatch.setattr(engine, "many", slow)
    began = time.monotonic()
    for n in range(10):
        p = s.project.model_copy(deep=True)
        p.patterns[0].rows["1"] = [0] * n + [90] + [0] * (15 - n)
        s.put(p.model_dump())
    assert time.monotonic() - began < 0.5
    assert s.hand.settle(5)
    fl(engine).pattern = 1
    got = engine.raw("channels.step_grid", {"index": 1, "length": 16})
    assert got["bits"] == [0] * 9 + [1] + [0] * 6 and not s.files.stale()


def _facts(p: model.Project) -> tuple[Any, Any]:
    base = files.blank()
    data = B.build(files.to_song(p, base, 120.0), base, files.blank())
    return F.parse(data), B.take_apart(B.E.parse(data))


def test_our_own_steps_coming_back_arent_the_users(engine: Engine) -> None:
    s = engine.studio
    s.project.mixer.clear()
    plain = s.project.model_copy(deep=True)
    for r in plain.rack:
        r.sound, r.fresh = "", True
    ids = {"patterns": {"1": "p"}}
    notes = {"0": [[0.0, 1.0, 60, 100]]}
    old: Any = {
        "channels": [{"id": 5, "name": "Kick", "color": "", "insert": 0, "volume": 0.8, "pan": 0}],
        "inserts": {}, "patterns": {"1": {"name": "Beat", "color": "", "notes": {"5": notes["0"]}}},
    }  # fmt: skip
    change(engine, lambda p: p.patterns[0].rows.update({"0": [0, 0, 77, 0] + [0] * 12}))
    change(engine, lambda p: p.patterns[0].rows.update({"0": [55] + [0] * 15}))
    saved = {**old, "patterns": {"1": {**old["patterns"]["1"], "notes": {"5": [[2, 0, 60, 77]]}}}}
    assert s.hand.without_ours(old, saved, ids)["patterns"] == old["patterns"]
    theirs = {**old, "patterns": {"1": {**old["patterns"]["1"], "notes": {"5": [[3, 0, 60, 77]]}}}}
    assert s.hand.without_ours(old, theirs, ids)["patterns"] == theirs["patterns"]


def test_levels_fl_never_saved_go_into_the_next_file() -> None:
    p = model.Project(
        name="S", rack=[model.Instrument(name="A", sound=str(Path(__file__)), volume=0.7)]
    )
    p = model.Project.model_validate(p.model_dump())
    p.mixer = {"1": model.Strip(volume=0.8)}
    there, base = _facts(p)
    p.rack[0].fresh = p.mixer["1"].fresh = False
    p.rack[0].volume, p.mixer["1"].volume = 0.4, 0.3
    data = B.build(files.to_song(p, base, 120.0, None, there), base, files.blank())
    now = F.parse(data)
    assert now["channels"][0]["volume"] == 0.4 and now["inserts"]["1"]["volume"] == 0.3
    assert now["channels"][0]["name"] == "A" and now["channels"][0]["sample"]


def test_the_button_says_if_they_are_in_step(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, opened = engine.studio, []
    monkeypatch.setattr(engine, "detect_fl", lambda: [1])
    monkeypatch.setattr(s.files, "_to_front", lambda: None)
    monkeypatch.setattr(s.files, "open", lambda: opened.append(1) or {"opened": True})
    assert s.files.sync_state()["is"] == "synced"
    assert s.files.bring()["same"] and not opened  # nothing is opened twice
    change(
        engine, lambda p: p.clips.append(model.Clip(id="d", pattern="p", lane=1, start=0, bars=1))
    )
    now = s.files.sync_state()
    assert now["is"] == "behind" and "changes in the playlist" in now["text"]
    s.files.bring()
    assert opened
    monkeypatch.setattr(s.files, "ours", lambda: False)
    assert s.files.sync_state()["is"] == "other"
    monkeypatch.setattr(engine, "detect_fl", lambda: [])
    assert s.files.sync_state()["is"] == "closed"


@pytest.mark.parametrize("base", ["", "C:/mine.flp"])
def test_an_empty_playlist_never_starts_fl(engine: Engine, base: str) -> None:
    """Also for a song that began as an FL project, which FL plays: its playlist isn't ours."""
    s, f = engine.studio, fl(engine)
    change(engine, lambda p: p.clips.clear())
    s.project.base = base
    s.turns.fl, f.playing = True, True  # FL plays its own just then
    assert not s.player.play("song")
    assert not f.playing and not s.player.playing
