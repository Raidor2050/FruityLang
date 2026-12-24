# ruff: noqa: E501
"""Many things asked for in one breath, screens, backgrounds, presets and words of your own."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import create, looks, making, orders, voices
from fruitylang.studio.ears import Phrase


def asked(text: str, main: bool = False) -> list[create.Command]:
    return [c for c, _ in create.parse_all(text, "", main)]


def does(text: str, main: bool = False) -> list[str]:
    return [c.do for c in asked(text, main)]


def test_it_is_what_was_just_talked_about() -> None:
    for text in ("add a bass and put reverb on it", "add a bass put reverb on it"):
        _, fx = asked(text)
        assert (fx.do, fx.part, fx.what) == ("fx", "bass", "reverb")
    got = asked("make the pad wide and warm and slow")
    assert [(c.do, c.part) for c in got] == [("fx", "pad"), ("fx", "pad"), ("slow", "pad")]


def test_requests_need_no_and() -> None:
    assert does("add a bass make it darker mute the hats") == ["add", "fx", "mute"]
    assert does("Add a bass, make it darker. Mute the hats") == ["add", "fx", "mute"]


def test_parts_share_an_order_and_some_are_left_out() -> None:
    (one,) = asked("make the bass and the lead darker")
    assert (one.do, one.parts) == ("fx", ("bass", "lead"))
    for text in ("everything quieter except the drums", "make everything except the drums quieter"):
        (one,) = asked(text)
        assert (one.do, one.but, one.all) == ("quieter", ("drums",), True)


def test_orders_for_later() -> None:
    first, then = asked("in two bars mute the hats and after four bars bring them back")
    assert (first.do, first.when) == ("mute", {"wait": 2.0})
    assert (then.do, then.part, then.when) == ("unmute", "hats", {"wait": 6.0})
    (one,) = asked("mute the drums for four bars")
    assert one.when == {"lasts": 4.0}


def test_a_key_and_a_tempo_in_passing() -> None:
    got = asked("give me sad chords in d minor at 140 bpm")
    assert [(c.do, c.what or c.value) for c in got] == [
        ("key", "D minor"), ("add", "sad"), ("tempo", 140.0)]  # fmt: skip
    (one,) = asked("turn the bass up by 6 db")
    assert (one.do, one.value) == ("louder", 3.0)


@pytest.mark.parametrize(
    ("said", "to"),
    [("now on the main playlist", "main"), ("go to the main playlist", "main"), ("now on the loop", "loop"),
     ("go back to the loop", "loop"), ("back to the tunnel", "loop")],
)  # fmt: skip
def test_screens(said: str, to: str) -> None:
    (one,) = asked(said)
    assert (one.do, one.what) == ("screen", to)


def test_on_the_song_it_is_about_the_song() -> None:
    got = asked(
        "now on the main playlist move the drums to bar 9 then go back to the loop and add a pad"
    )
    assert [c.do for c in got] == ["screen", "main", "screen", "add"]
    assert does("mute the bass", True) == ["main"]
    assert does("mute the bass") == ["mute"]
    assert does("send the loop here", True) == ["send"]
    assert does("tempo 120", True) == ["tempo"]


def test_spoken_words_follow_the_screen() -> None:
    p = Phrase()
    assert [c.do for c in p.hear("now on the main playlist", True, 1.0)] == ["screen"]
    p.reset()
    assert p.main and [c.do for c in p.hear("mute the bass", True, 2.0)] == ["main"]
    p.main = False
    p.reset()
    assert p.hear("make the bass and the", False, 3.0) == []  # what should happen to them follows
    (one,) = p.hear("make the bass and the lead darker", True, 3.4)
    assert one.parts == ("bass", "lead")


@pytest.mark.parametrize(
    ("said", "plan"),
    [
        ("make the background blue", {"colors": ["#3f8cff"]}),
        (
            "purple and orange stars in the background",
            {"scene": "stars", "colors": ["#a855f7", "#ff8a3d"]},
        ),
        ("hexagons", {"shape": "hexagon"}),
        ("neon city", {"scene": "city"}),
        ("ocean colours", {"colors": list(looks.PALETTES["ocean"])}),
        ("spin the tunnel slowly", {"spin": True, "speed": -1}),
        ("normal background", {"reset": True}),
    ],
)
def test_the_background(said: str, plan: dict[str, Any]) -> None:
    (one,) = asked(said)
    assert one.do == "look" and plan.items() <= one.plan.items()


def test_music_words_stay_with_the_music() -> None:
    for said in (
        "a warm pad",
        "give it some space",
        "make it darker",
        "a flute melody",
        "trap beat",
    ):
        assert "look" not in does(said), said


def test_every_scene_and_shape_said_is_drawn() -> None:
    web = Path(looks.__file__).parent / "web" / "backdrop.js"
    js = web.read_text(encoding="utf-8")
    for name in {*looks.SCENES.values(), *looks.SHAPES.values()}:
        assert f'["{name}", ' in js, name


def test_presets_by_name() -> None:
    (one,) = asked("use reese for the bass")
    assert (one.do, one.part, one.sound) == ("sound", "bass", "The LangLibrary: Reese")
    assert asked("load haunted bel from trapdoor")[0].sound == "Trapdoor: Haunted Bell"
    assert asked("switch the lead to neon tropical")[0].sound == "Calor: Neon Tropical"
    assert does("show me the pad sounds") == ["sounds"]
    assert voices.step("pad", voices.step("pad", "", False), True)


def test_sounds_are_chosen_by_how_they_sound() -> None:
    def mean(hint: str, what: str) -> float:
        some = voices.browse("pad", [hint], create.HINTS)[:5]
        return sum(voices.heard()[s][what] for s in some) / 5

    assert mean("bright", "bright") > mean("dark", "bright") + 0.5
    assert mean("wide", "wide") > mean("narrow", "wide")


def test_notes_go_into_the_key() -> None:
    got = making.in_key([(0, 1, 60, 90), (4, 1, 61, 90), (8, 1, 66, 90)], 0, "major")
    assert [n[2] % 12 in {0, 2, 4, 5, 7, 9, 11} for n in got] == [True] * 3
    assert got[0][2] == 60


def test_words_of_your_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orders, "fruity_home", lambda: tmp_path)
    (one,) = asked("when i say lights out mute the drums and muffle the chords")
    assert one.do == "teach"
    orders.teach(one.plan["say"], one.plan["do"])
    assert does("lights out") == ["mute", "fx"]
    assert does("lights out and add a bass") == ["mute", "fx", "add"]
    with pytest.raises(ValueError):
        orders.teach("hello there", "blah blah")
    orders.teach("lights out", "")
    assert does("lights out") == []
