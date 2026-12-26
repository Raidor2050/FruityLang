"""FruityLang by itself: FL Studio is only somewhere a song can go."""

# pyright: basic

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.daemon.engine import Engine, EngineError
from fruitylang.flp import build as B
from fruitylang.flp import events as E
from fruitylang.studio import catalog, dress, export, files, midi, mirror, model, suite

pytestmark = pytest.mark.skipif(suite.dll() is None, reason="the sound engine isn't built")


def tone(folder: Path, seconds: float = 1.0) -> str:
    path = folder / "tone.wav"
    t = np.arange(round(44100 * seconds)) / 44100
    soundfile.write(path, 0.5 * np.sin(2 * np.pi * 440 * t), 44100)
    return str(path)


def song(folder: Path) -> model.Project:
    sound = tone(folder)
    return model.Project(
        name="Alone", tempo=120,
        rack=[model.Instrument(name="Hit", sound=sound, insert=1),
              model.Instrument(name="Lead", sound=sound, insert=2, volume=0.5)],
        patterns=[model.Pattern(id="p", name="P", bars=1, rows={"0": [100] + [0] * 15},
                                roll={"1": [(4, 4, 67, 90)]})],
        clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=2)],
    )  # fmt: skip


def test_a_running_fl_is_nothing_to_it(alone: Engine, tmp_path: Path) -> None:
    s = alone.studio
    s.put(song(tmp_path).model_dump())
    assert alone.apart and not alone.detect_fl() and not alone.link()
    assert s.turns.who()[0] == "here" and s.files.sync_state()["is"] == "apart"
    with pytest.raises(EngineError):
        alone.client()
    before = s.project.model_copy(deep=True)
    s.mirror.step()
    s.mirror.pull()
    assert s.project == before
    assert [c["id"] for c in s.system.status()["checks"]] == ["sound", "claude"]


def test_a_first_song_makes_a_sound(alone: Engine) -> None:
    p = alone.studio.project
    assert p.rack and Path(p.rack[0].sound).suffix == ".fst"
    assert abs(alone.studio.here.render(p, 130.0)).max() > 0.01


def test_channels_are_the_songs_own(alone: Engine, tmp_path: Path) -> None:
    s = alone.studio
    s.put(song(tmp_path).model_dump())
    assert s.channel(0, {"mute": True}) and s.project.rack[0].mute
    assert s.channels()[0]["muted"]
    s.channel(1, {"solo": True})
    assert [r.mute for r in s.project.rack] == [True, False]
    s.channel(1, {"solo": False})
    assert [r.mute for r in s.project.rack] == [True, False]  # as it was before the solo
    s.channel(1, {"volume": 0.25})
    assert s.project.rack[1].volume == 0.25 and not s.channel(9, {"mute": True})


def test_an_export_has_every_kind_of_file(alone: Engine, tmp_path: Path) -> None:
    p = song(tmp_path)
    got = alone.studio.exporter.make(p, ["wav", "mp3", "mid", "flp"], True, lambda *a, **k: None)
    made = {Path(x).name for x in got}
    assert {"Alone.wav", "Alone.mp3", "Alone.mid", "Alone.flp"} <= made
    assert {"Alone - Hit.wav", "Alone - Lead.wav"} <= made
    by = {Path(x).name: x for x in got}
    whole, _ = soundfile.read(by["Alone.wav"])
    parts = sum(soundfile.read(by[f"Alone - {n}.wav"])[0] for n in ("Hit", "Lead"))
    assert abs(whole).max() > 0.1 and np.allclose(whole, parts, atol=1e-3)
    read = midi.parse(Path(by["Alone.mid"]).read_bytes())
    assert read.tempo == 120 and [x.name for x in read.parts] == ["Hit", "Lead"]
    back = B.read(B.take_apart(E.load(Path(by["Alone.flp"]))))
    assert [c.name for c in back.channels][:2] == ["Hit", "Lead"]
    # the next export doesn't write over this one
    again = alone.studio.exporter.make(p, ["mid"], False, lambda *a, **k: None)
    assert Path(again[0]).name == "Alone 2.mid"


def test_an_fl_project_plays_here(alone: Engine, tmp_path: Path) -> None:
    p, s = song(tmp_path), alone.studio
    drums = next(iter(suite.plugins()))
    p.rack.append(model.Instrument(name="Lib", sound=str(suite.preset_file(drums, 3))))
    p.mixer["2"] = model.Strip(name="Lead", volume=0.6, pan=-0.5)
    path, _ = s.files.write(p, tmp_path / "from.flp")
    s.put(s.files.read(path).model_dump())
    rack = s.project.rack
    assert [r.name for r in rack] == ["Hit", "Lead", "Lib"]
    assert rack[0].sound.endswith("tone.wav") and suite.what(rack[2].sound)
    assert rack[1].volume == pytest.approx(0.5, abs=0.01)
    assert s.project.mixer["2"].pan == pytest.approx(-0.5, abs=0.01)
    assert abs(s.here.render(s.project, 120.0)).max() > 0.1


def test_audio_on_the_playlist_plays_from_where_it_was_cut(alone: Engine, tmp_path: Path) -> None:
    path = tmp_path / "ramp.wav"  # a second of quiet, then a second of tone
    t = np.arange(44100) / 44100
    soundfile.write(path, np.concatenate([np.zeros(44100), 0.5 * np.sin(2765 * t)]), 44100)
    clip = model.Outside(
        name="Take", color="", lane=0, start=1, bars=1, sound=str(path), offset=0.5
    )
    p = model.Project(tempo=120, outside=[clip])
    out = abs(alone.studio.here.render(p, 120.0)[:, 0])
    first = int(np.argmax(out > 0.05)) / 44100
    assert first == pytest.approx(2.0, abs=0.02)  # its bar, with the quiet cut off


def test_an_emptied_playlist_in_fl_never_empties_the_song(
    alone: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What was reported: another window came to the front, and the playlist was gone."""
    s = alone.studio
    alone.live = True
    p = song(tmp_path)
    s.put(p.model_dump())
    empty = p.model_copy(deep=True)
    empty.clips = []
    monkeypatch.setattr(mirror, "merge", lambda *a: (empty, {}, ["Playlist"]))
    path, _ = s.files.write(p, tmp_path / "linked.flp")
    s.project.linked = str(path)
    facts = files.F.parse(path.read_bytes())
    ids = mirror.ids_of(p, facts)
    ids["tiles"] = mirror.tiles_of(p, facts, ids)
    facts["tempo"] = 99.0  # so there is something to read
    s.mirror._keep(path, facts, ids)  # pyright: ignore[reportPrivateUsage]
    s.mirror.take()
    assert len(s.project.clips) == 1


@pytest.fixture
def no_fl(monkeypatch: pytest.MonkeyPatch) -> Any:
    """A PC that never had FL Studio."""
    from fruitylang.setup import install, locate
    from fruitylang.studio import assets, catalog, drums

    monkeypatch.setattr(install, "find_fl_user_dir", lambda *_: None)
    monkeypatch.setattr(locate, "fl_exe", lambda: None)
    monkeypatch.setattr(assets, "fl_exe", lambda: None)
    monkeypatch.setattr(assets, "fl_install_dir", lambda: None)
    monkeypatch.setattr(catalog, "_items", None)
    drums._samples.cache_clear()
    suite.install(None)
    yield  # pyright: ignore
    drums._samples.cache_clear()


@pytest.mark.usefixtures("no_fl")
@pytest.mark.parametrize("genre", ["trap", "house", "amapiano"])
def test_a_genre_sounds_without_fl_on_the_pc(alone: Engine, genre: str) -> None:
    from fruitylang.studio import edits, genres

    s = alone.studio
    s.put(edits.apply(model.Project(), genres.compose(genre, seed=1)).model_dump())
    rack = s.project.rack
    assert len(rack) == 14 and all(Path(r.sound).is_file() for r in rack)
    assert not any("Fruity" in x.name for m in s.project.mixer.values()
                   for x in m.effects.values() if x)  # fmt: skip
    short = s.project.model_copy(deep=True)
    short.automation = []
    short.clips = [c.model_copy(update={"start": 0, "bars": 2})
                   for c in short.clips if c.pattern in ("beat", "bass", "chords")]  # fmt: skip
    sound = s.player.here.render(short, short.tempo, 44100)
    assert 0.1 < abs(sound).max() < 1.05


@pytest.mark.usefixtures("no_fl")
def test_the_rest_does_without_fl_too(alone: Engine, tmp_path: Path) -> None:
    from fruitylang.studio import blend, drums

    s = alone.studio
    s.put(song(tmp_path).model_dump())
    assert all(p["sound"] for x in drums.listing("house")["patterns"] for p in x["parts"])
    blend.blend(s, "lofi", seed=2)
    assert len(s.project.rack) > 2 and all(Path(r.sound).is_file() for r in s.project.rack)
    with pytest.raises(FileNotFoundError, match="FL has to be on this PC"):
        s.files.write(s.project, tmp_path / "x.flp")
    with pytest.raises(FileNotFoundError, match="isn't on this PC"):
        s.files.hand_over()


def test_playing_stays_here_while_fl_gets_a_song(alone: Engine) -> None:
    with alone.visit():
        assert alone.detect_fl() and alone.apart
        assert alone.studio.turns.who()[0] == "here"
    assert not alone.detect_fl()


def test_an_old_song_finds_its_sounds_in_its_project(alone: Engine, tmp_path: Path) -> None:
    """Songs read from FL before 0.15 only had their channels' names."""
    if files.assets.fl_install_dir() is None:
        pytest.skip("needs FL's empty project")
    s = alone.studio
    s.put(song(tmp_path).model_dump())
    path, _ = s.files.write(s.project, tmp_path / "old.flp")
    old = s.project.model_copy(deep=True)
    want = [r.sound for r in old.rack]
    old.base = str(path)
    for r in old.rack:
        r.sound = ""
    assert files.fill(old) and [r.sound.lower() for r in old.rack] == [w.lower() for w in want]
    assert not files.fill(old)


def test_the_preset_arrows_work_without_fl(alone: Engine, tmp_path: Path) -> None:
    s = alone.studio
    doc = song(tmp_path)
    tone(tmp_path)
    soundfile.write(tmp_path / "up.wav", np.zeros(100), 44100)
    trap = next(p for p in suite.plugins() if p["id"] == "trapdoor")
    suite.install(None)
    catalog.items(refresh=True)
    doc.rack[1].sound = str(suite.preset_file(trap, 0))
    s.put(doc.model_dump())
    assert s.natives.preset(1, -1, 1)["name"].endswith(trap["presets"][1]["name"])
    assert suite.what(s.project.rack[1].sound) == (suite.plugins().index(trap), 1)
    assert s.natives.preset(1, -1, -1)["name"].endswith(trap["presets"][0]["name"])
    assert s.natives.preset(0, -1, 1)["name"] == "up"  # a sample: the next in its folder
    assert s.natives.preset(0, -1, 1)["name"] == "tone"


def test_midi_lets_a_key_go_before_it_is_hit_again(alone: Engine, tmp_path: Path) -> None:
    p = song(tmp_path)
    p.patterns = [
        model.Pattern(id="a", name="A", bars=1, roll={"1": [(0, 8, 60, 90), (4, 8, 60, 80)]})
    ]
    p.clips = [model.Clip(id="c", pattern="a", lane=0, start=0, bars=1)]
    notes = midi.parse(export.midi(p, 120)).parts[0].notes
    assert [(n.tick, n.length) for n in notes] == [(0, 480), (480, 960)]
    p.rack[1].mute = True
    assert not midi.parse(export.midi(p, 120)).parts


def test_one_pattern_can_be_exported(alone: Engine, tmp_path: Path) -> None:
    s, asked = alone.studio, list[model.Project]()
    s.put(song(tmp_path).model_dump())
    s.exporter.make = lambda p, *a, **k: asked.append(p) or []  # pyright: ignore
    s.exporter.start(["mid"], pattern=s.project.patterns[0].id)
    end = time.monotonic() + 5
    while not asked and time.monotonic() < end:
        time.sleep(0.02)
    assert len(asked[0].clips) == 1 and asked[0].name.endswith(s.project.patterns[0].name)
    with pytest.raises(ValueError):
        s.exporter.start(["mid"], pattern="nothing")


def test_an_echo_dies_away_before_the_file_ends(alone: Engine, tmp_path: Path) -> None:
    p = song(tmp_path)
    here = alone.studio.here
    dry = here.render(p, 120.0)
    assert len(dry) / 44100 < 8  # two bars, and nothing after them
    p.mixer["1"] = model.Strip(effects={"0": dress.effect("Halo: Cathedral")})
    wet = here.render(p, 120.0)
    assert len(dry) < len(wet) <= 44100 * (4 + 15.5)
    assert abs(wet[-2000:]).max() < 0.001 and abs(wet[4 * 44100 : 5 * 44100]).max() > 0.001


def test_the_parts_add_up_to_the_song(alone: Engine, tmp_path: Path) -> None:
    p = song(tmp_path)
    p.mixer["0"] = model.Strip(effects={"0": dress.effect("Cold Press: Loud")})
    raw, here = export.before_master(p), alone.studio.here
    assert not raw.mixer["0"].effects and p.mixer["0"].effects
    mix = here.render(raw, 120.0, bare=True)
    parts = [here.render(export.alone(raw, ch), 120.0, bare=True) for ch, _ in export.stems(p)]
    n = min(len(x) for x in (mix, *parts))
    assert len(parts) == 2 and abs(sum(x[:n] for x in parts) - mix[:n]).max() < 1e-3
    assert abs(mix * export.level(mix)).max() <= export.TOGETHER + 1e-6
