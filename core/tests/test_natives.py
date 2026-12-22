"""FL's own plugins in FruityLang: drawn, turned and heard here first, FL follows (natives.py)."""

# pyright: basic
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import files, model, natives, stock, suite
from fruitylang.studio.here import Here

needs_dll = pytest.mark.skipif(suite.dll_path() is None, reason="the plugins aren't built")
EQ = "C:/FL/Plugin database/Effects/Fruity/Fruity Parametric EQ 2.fst"
SYTRUS = "C:/FL/Plugin presets/Generators/Sytrus/Bass/Bouncy.fst"


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    e = Engine(fake_client_factory(), fake=True)
    e.client()
    p = model.Project(
        name="Song", linked="Song 1.flp",
        rack=[model.Instrument(name="Bass", sound=SYTRUS, fresh=False)],
        mixer={"1": model.Strip(fresh=False, effects={
            "0": model.Effect(name="Fruity Parametric EQ 2", preset=EQ, fresh=False)})},
    )  # fmt: skip
    e.studio.adopt(p)
    yield e
    e.close()


def test_the_knobs_are_known_without_fl(engine: Engine) -> None:
    got = engine.studio.natives.params(1, 0)
    assert got["plugin"] == "Fruity Parametric EQ 2" and got["params"][0]["name"] == "Band 1 level"
    assert got["params"][0]["words"][0] == "-18.0dB" and got["fl"] is False
    if suite.plugins():
        assert got["same"] is True


def test_every_known_plugin_has_knobs_and_values_in_range() -> None:
    known = stock._bundled()
    assert len(known) > 70
    for key, p in known.items():
        for preset in p["presets"]:
            assert all(0 <= v <= 1 for v in stock.values(key, preset, {}).values()), (key, preset)
        assert all(k.isdigit() for k in p.get("words", {}))
        assert all(2 <= len(w) <= 11 for w in p.get("words", {}).values())


@needs_dll
def test_every_stand_in_can_be_turned(engine: Engine) -> None:
    for key, p in stock._bundled().items():
        if p["kind"] != "fx":
            continue
        for at in (0.0, 0.5, 1.0):
            got = stock.stand("", p["name"], {str(n): at for n, _ in p["knobs"]})
            assert got is None or all(0 <= v <= 1 for v in got[1].values()), (key, got)


def test_a_knob_is_kept_and_owed_until_fl_has_it(engine: Engine) -> None:
    s = engine.studio
    s.natives.set(1, 0, 3, 0.9)
    fx = s.project.mixer["1"].effects["0"]
    assert fx and fx.knobs == {"3": 0.9} and fx.late == {"3": 0.9} and not fx.fresh
    assert s.natives.owed()


def test_what_is_owed_is_turned_in_fl(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    s, sent = engine.studio, []
    s.natives.set(1, 0, 3, 0.9)
    s.natives.set(0, -1, 5, 0.25)
    monkeypatch.setattr(engine, "fake", False)
    monkeypatch.setattr(s.files, "ours", lambda: True)
    monkeypatch.setattr(engine, "many", lambda calls: sent.extend(calls) or [None] * len(calls))
    assert s.natives.pay() and not s.natives.owed()
    assert sorted((a["index"], a["slot"], a["param"], a["value"]) for _, a in sent) == [
        (0, -1, 5, 0.25), (1, 0, 3, 0.9)
    ]  # fmt: skip
    assert s.natives.pay() and len(sent) == 2  # once


def test_fl_not_taking_them_leaves_them_owed(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = engine.studio
    s.natives.set(1, 0, 3, 0.9)
    monkeypatch.setattr(engine, "fake", False)
    monkeypatch.setattr(s.files, "ours", lambda: True)

    def busy(calls: Any) -> Any:
        raise OSError("FL is loading")

    monkeypatch.setattr(engine, "many", busy)
    assert not s.natives.pay() and s.natives.owed()


def test_a_knob_alone_doesnt_make_fl_open_the_song_again(engine: Engine) -> None:
    s = engine.studio
    before = files.fingerprint(s.project)
    s.natives.set(1, 0, 3, 0.9)
    assert files.fingerprint(s.project) == before
    p = s.project.model_copy(deep=True)
    p.mixer["1"].effects["0"] = model.Effect(name="Fruity Reeverb 2", preset="r.fst")
    s.put(p.model_dump())
    assert files.fingerprint(s.project) != before


def test_turned_in_fl_it_comes_into_the_song(engine: Engine) -> None:
    s = engine.studio
    rows = stock.params("fruity parametric eq 2", "", {})
    assert rows
    rows["params"][2] = {**rows["params"][2], "value": 0.8, "text": "10.8dB"}
    w = ("fruity parametric eq 2", "")
    assert s.natives._adopt("fx:1:0", w, rows["params"])
    fx = s.project.mixer["1"].effects["0"]
    assert fx and fx.knobs == {"2": 0.8} and not fx.late
    # but not while one of ours is on its way there
    s.natives.turning("fx:1:0")
    rows["params"][2]["value"] = 0.1
    assert not s.natives._adopt("fx:1:0", w, rows["params"])


def test_a_plugin_that_isnt_there(engine: Engine) -> None:
    assert natives.item(engine.studio.project, "fx:9:3") is None
    assert natives.item(engine.studio.project, "ch:7") is None


@needs_dll
def test_what_plays_in_its_place() -> None:
    groups = [x["group"] for x in suite.plugins()[0]["presets"]]
    base = "C:/FL/Data/Patches/Plugin presets/Generators"

    def like(name: str, sound: str) -> tuple[str, int | None] | None:
        got = Here.like(name, sound)
        return got and (groups[got[1]], got[2])

    assert like("", f"{base}/Sytrus/Pad/Choir.fst") == ("Pads", None)
    assert like("", f"{base}/Drumpad/Snares/Tight.fst") == ("Drums", 2)
    assert like("Lead", f"{base}/Sytrus/Bass/Bouncy.fst") == ("Leads", None)  # its name first
    assert like("", f"{base}/Fruity Envelope Controller/Misc/ADSR.fst") is None


@needs_dll
def test_the_levels_are_fls() -> None:
    """Measured in FL Studio 21: a fader at half is 9.1 dB down, velocity 64 is 14.8 dB down."""
    import numpy as np
    import soundfile

    from fruitylang.studio.here import gain

    assert abs(20 * np.log10(gain(0.5)) + 9.1) < 0.15 and abs(gain(0.8) - 1) < 1e-9
    assert soundfile


@needs_dll
def test_an_effect_moved_by_automation_is_heard(tmp_path: Path) -> None:
    import numpy as np
    import soundfile

    rng = np.random.default_rng(1)
    soundfile.write(tmp_path / "n.wav", rng.uniform(-0.3, 0.3, (44100 * 8, 2)), 44100)
    p = model.Project(
        rack=[model.Instrument(name="N", sound=str(tmp_path / "n.wav"), insert=1)],
        patterns=[model.Pattern(id="p", name="P", bars=4, roll={"0": [(0, 64, 60, 100)]})],
        clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=4)],
        mixer={"1": model.Strip(effects={
            "0": model.Effect(name="Fruity Fast LP", preset="C:/Plugin database/Fruity Fast LP.fst")
        })},
        automation=[model.Automation(
            id="a", name="Sweep", lane=1, start=0, bars=4,
            target=model.Target(on="effect", index=1, slot=0, param=0),
            points=[(0, 0.0, 0), (16, 1.0, 0)],
        )],
    )  # fmt: skip
    h = Here()
    h.curved = True
    wave: Any = h.render(p, 120.0)
    loud = [float(np.abs(wave[int(44100 * t) : int(44100 * (t + 1))]).mean()) for t in (0, 3, 6)]
    assert loud[0] < loud[1] < loud[2] and loud[2] > 4 * loud[0]
    h.rest()
