"""The plugin Pitch on a recorded voice, by what is said about it (studio/pitching.py)."""

# pyright: basic

from __future__ import annotations

import re

import pytest

from fruitylang.studio import create, model, pitching, singing, suite

from .test_making import Desk, _wav, desk  # noqa: F401  (a fixture)


@pytest.fixture
def sung(desk: Desk) -> Desk:  # noqa: F811
    """A song in A minor with one recorded voice."""
    desk.project.key = "A minor"
    singing.sing(desk, _wav((0.1, 3.9), secs=5), pattern=None, tempo=120, zero=0.0, bars=2)
    return desk


def _say(desk: Desk, text: str) -> dict:  # noqa: F811
    cmd = create.parse_all(text)[0][0]
    assert cmd.do == "pitch", text
    return create.change(desk, {"do": "pitch", "plan": cmd.plan})


def _chain(desk: Desk) -> list[model.Effect]:  # noqa: F811
    ins = desk.project.rack[pitching.takes(desk.project)[-1]]
    some = desk.project.mixer[str(ins.insert)].effects
    return [fx for _, fx in sorted(some.items()) if fx]


def _at(fx: model.Effect, knob: str) -> str | float:
    k = pitching._spec()[knob]
    if k["kind"] != "list":
        return round(pitching._shown(fx, knob), 2)
    some = k["list"].split(",")
    return some[round(fx.knobs.get(knob, 0) * (len(some) - 1))]


def test_it_goes_first_and_knows_the_key(sung: Desk) -> None:
    had = [fx.name for fx in _chain(sung)]
    out = _say(sung, "autotune my voice")
    now = _chain(sung)
    assert [fx.name for fx in now] == ["Pitch", *had]
    assert (_at(now[0], "key"), _at(now[0], "scale")) == ("A", "Minor")
    assert "A minor" in out["said"] and out["tracks"] and out["do"]


def test_a_second_wish_turns_the_same_one(sung: Desk) -> None:
    for text in (
        "tune my voice",
        "sing it an octave down",
        "add a fifth above my voice",
        "shift the formants down",
    ):
        _say(sung, text)
    (one,) = [fx for fx in _chain(sung) if fx.name == "Pitch"]
    assert (_at(one, "shift"), _at(one, "harm"), _at(one, "formant")) == (-12, "Fifth up", -3)
    _say(sung, "transpose my voice up 2 semitones")
    assert _at(one := _chain(sung)[0], "shift") == -10 and _at(one, "harm") == "Fifth up"
    _say(sung, "remove the harmony from my voice")
    assert _at(_chain(sung)[0], "harm") == "Off"
    _say(sung, "take pitch off my voice")
    assert "Pitch" not in [fx.name for fx in _chain(sung)]
    with pytest.raises(ValueError, match="no Pitch"):
        _say(sung, "take pitch off my voice")


def test_deeper_again_goes_on_until_the_end(sung: Desk) -> None:
    _say(sung, "make my voice deeper")
    was = _at(_chain(sung)[0], "formant")
    _say(sung, "make my voice deeper")
    assert _at(_chain(sung)[0], "formant") < was
    with pytest.raises(ValueError, match="as far as it goes"):
        for _ in range(12):
            _say(sung, "make my voice a lot deeper")


@pytest.mark.parametrize("ask", list(pitching.ASKS))
def test_no_preset_has_to_be_there(sung: Desk, ask: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every wish works with only its own knobs, when a preset isn't in this copy."""
    real = suite.by_name("Pitch")
    assert real
    monkeypatch.setattr(
        suite, "by_name", lambda n: {**real, "presets": []} if n == "Pitch" else None
    )
    out = create.change(sung, {"do": "pitch", "plan": {"ask": ask}})
    assert out["said"] and _chain(sung)[0].name == "Pitch"


@pytest.mark.parametrize("ask", list(pitching.ASKS))
def test_every_knob_it_turns_is_there(ask: str) -> None:
    spec = pitching._spec()
    a = pitching.ASKS[ask]
    for k, v in {**a.turn, **a.always}.items():
        assert k in spec and (not isinstance(v, str) or v in spec[k]["list"].split(","))


def test_harmonies_are_on_the_list() -> None:
    some = pitching._spec()["harm"]["list"].split(",")
    assert all(x in some for pair in pitching.HARMONIES.values() for x in pair)


def test_nobody_has_sung_yet(desk: Desk) -> None:  # noqa: F811
    out = _say(desk, "make my voice deeper")
    assert out["none"] and not out["instead"] and "Record" in out["said"]
    desk.project.rack.append(model.Instrument(name="Vocal", sound="Kaleido: Choir.fst"))
    assert _say(desk, "make my voice deeper")["instead"]  # the written part gets its old order
    assert not _say(desk, "tune my voice")["instead"]  # which there was none of


def test_a_written_part_in_this_loop_goes_first(sung: Desk) -> None:
    pat = model.Pattern(id="other", name="Loop 2")
    sung.project.patterns.append(pat)
    plan = create.parse_all("make the vocals higher")[0][0].plan
    out = create.change(sung, {"do": "pitch", "plan": plan, "pattern": "other", "written": True})
    assert out["none"] and out["instead"]


def test_ten_effects_are_all_there_is_room_for(sung: Desk) -> None:
    strip = sung.project.mixer[str(sung.project.rack[-1].insert)]
    one = next(fx for fx in strip.effects.values() if fx)
    for i in range(10):
        strip.effects[str(i)] = strip.effects.get(str(i)) or one.model_copy()
    with pytest.raises(ValueError, match="full"):
        _say(sung, "tune my voice")


def test_without_a_key_it_takes_the_nearest_notes(sung: Desk) -> None:
    sung.project.key = ""
    out = _say(sung, "tune my voice")
    assert "nearest" in out["said"] and "key is" in out["small"]
    assert _at(_chain(sung)[0], "scale") == "Chromatic"


def test_a_scale_picked_by_hand_stays(sung: Desk) -> None:
    _say(sung, "tune my voice")
    fx = _chain(sung)[0]
    pitching._put(fx, {"scale": "My notes", "n1": "On"})
    _say(sung, "hard tune my voice")
    assert _at(_chain(sung)[0], "scale") == "My notes"


def test_the_whole_mix_and_a_track_by_number(sung: Desk) -> None:
    _say(sung, "put pitch on the master")
    fx = next(x for x in sung.project.mixer["0"].effects.values() if x)
    assert fx.name == "Pitch" and _at(fx, "source") == "Anything"


def test_old_orders_on_a_take_use_it_too(sung: Desk) -> None:
    ch = pitching.takes(sung.project)[-1]
    pat = next(p for p in sung.project.patterns if ch in p.channels())
    create.change(sung, {"do": "octave", "pattern": pat.id, "channels": [ch], "value": -1})
    assert _at(_chain(sung)[0], "shift") == -12


def test_no_other_makers_names() -> None:
    said = " ".join([a.said + a.preset for a in pitching.ASKS.values()] + [pitching.NOBODY])
    assert not re.search(r"(?i)auto.?tune|melodyne|vocoder", said)
