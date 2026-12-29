# ruff: noqa: E501 -- what people say
"""Create's own small language model, what decides with it, and what it learns from you."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import create, habits, little, meaning

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def nobody_yet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A person Create has never met."""
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(habits, "_now", None)
    monkeypatch.setattr(habits, "_at", 0.0)
    habits._last.update(key="", row=[], at=0.0, order="")  # pyright: ignore[reportPrivateUsage]
    yield
    monkeypatch.setattr(habits, "_now", None)


def test_the_model_is_there_small_and_quick() -> None:
    m = little.model()
    assert m is not None
    assert Path(little.__file__).with_name("words_net.npz").stat().st_size < 4_000_000
    some = little.options("the bass is far too quiet")
    assert some and all(0 <= o.sure <= 1 for o in some)
    assert [o.sure for o in some] == sorted((o.sure for o in some), reverse=True)


@pytest.mark.parametrize(
    "text", ["", " ", "???", "a", "x" * 400, "ünïcödé 日本語", "bass " * 120, "1 2 3 4 5 6 7 8 9"]
)
def test_anything_can_be_said(text: str) -> None:
    for main in (False, True):
        assert isinstance(meaning.understand(text, main), list)


def test_the_words_the_rules_know_are_up_to_date() -> None:
    at = ROOT / "tools" / "teach_words.py"
    spec = importlib.util.spec_from_file_location("teach_words", at)
    assert spec and spec.loader
    tool = importlib.util.module_from_spec(spec)
    sys.modules["teach_words"] = tool
    spec.loader.exec_module(tool)
    was = Path(meaning.__file__).with_name("plain_words.txt").read_text("utf-8")
    assert tool.plain_words() == was, "run tools/teach_words.py words"


# what the rules knew stays what it was
@pytest.mark.parametrize("text", [
    "add a bass", "make the lead louder", "undo", "stop", "faster", "add a guitar solo", "chords am f c g", "give me some drums and a bass",
    "analyze the mixer", "what is sidechain", "mute the drums", "make a lofi song", "94 bpm",
])  # fmt: skip
def test_plain_orders_stay_what_they_were(text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    real = little.options

    def seldom(said: str) -> Any:
        assert len(said.split()) > 4, "asked the model"
        return real(said)

    monkeypatch.setattr(little, "options", seldom)
    rules = [c for c, _ in create.parse_all(text) if c.do != "none"]
    assert [(c.do, c.part, c.what) for c in meaning.understand(text)] == [
        (c.do, c.part, c.what) for c in rules
    ]


def say(monkeypatch: pytest.MonkeyPatch, *some: tuple[str, float]) -> None:
    def options(_: str) -> tuple[little.Meant, ...]:
        return tuple(little.Meant(t, s) for t, s in some)

    monkeypatch.setattr(little, "options", options)


def test_sure_does_it_unsure_asks_and_talk_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "the bass is snoozing under a heavy blanket"
    say(monkeypatch, ("make the bass louder", 0.9), ("make the bass darker", 0.05))
    (one,) = meaning.understand(text)
    assert (one.do, one.part, one.took, one.said) == (
        "louder",
        "bass",
        "make the bass louder",
        text,
    )
    say(monkeypatch, ("make the bass louder", 0.3), ("make the bass brighter", 0.25))
    (one,) = meaning.understand(text)
    assert one.do == "maybe" and one.plan["could"][:2] == [
        "make the bass louder",
        "make the bass brighter",
    ]
    say(monkeypatch, ("", 0.95))
    assert meaning.understand("my grandma cooked soup yesterday evening") == []


def test_a_part_or_number_nobody_said_is_not_made_up(monkeypatch: pytest.MonkeyPatch) -> None:
    say(monkeypatch, ("make the lead louder", 0.6), ("make the bass louder", 0.35))
    (one,) = meaning.understand("the bass is snoozing under a heavy blanket")
    assert one.part == "bass" or one.plan["could"][0] == "make the bass louder"
    say(monkeypatch, ("128 bpm", 0.9))
    assert all(
        c.do != "tempo" for c in meaning.understand("everything snoozes under a heavy blanket")
    )


def test_what_you_meant_once_is_known_from_then_on() -> None:
    text = "the bass is asleep"
    habits.learn(text, "make the bass louder", told=True)
    assert [(c.do, c.part) for c in meaning.understand(text)] == [("louder", "bass")]
    assert [(c.do, c.part) for c in meaning.understand("The piano is asleep!")] == [
        ("louder", "keys")
    ]
    habits.learn(text, "make the bass darker")  # a guess counts less than what you said
    assert habits.known(text) == "make the bass louder"
    assert habits.shown()["phrases"][0]["do"] == "make the … louder"
    habits.change({"forget": habits.shown()["phrases"][0]["key"]})
    assert habits.known(text) == ""


def test_not_that_is_not_guessed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "the bass is snoozing under a heavy blanket"
    habits.learn(text, "make the bass louder")
    habits.wrong(text, "make the bass louder")
    assert habits.known(text) == ""
    say(monkeypatch, ("make the bass louder", 0.9), ("make the bass brighter", 0.08))
    for c in meaning.understand(text):
        assert c.took != "make the bass louder" and "make the bass louder" not in c.plan.get(
            "could", []
        )


def test_what_you_often_do_next() -> None:
    drums, bass = {"do": "add", "part": "drums"}, {"do": "add", "part": "bass"}
    for _ in range(3):
        habits.did(drums)
        habits.did(bass)
    assert habits.did(drums)["next"] == ["add bass"]
    assert habits.did({"do": "undo"})["next"] == []
    habits.change({"on": False})
    assert habits.did(drums) == {"next": []} and habits.known("the bass is asleep") == ""
    habits.change({"on": True, "forget_all": True})
    assert habits.shown()["steps"] == []


def test_a_broken_file_is_a_fresh_start(tmp_path: Path) -> None:
    for junk in ("", "[1, 2]", '{"phrases": 3, "on": "x"}', "{"):
        (tmp_path / "habits.json").write_text(junk, "utf-8")
        habits._now = None  # pyright: ignore[reportPrivateUsage]
        assert habits.book()["phrases"] == {} and habits.book()["on"] is True


# ── sounds from words ─────────────────────────────────────────────────────


@pytest.mark.parametrize(("text", "has"), [
    ("a dark rough bass like a chainsaw", {"dark", "rough"}), ("a wide warm pad", {"wide", "warm"}), ("not so bright", {"bright"}),
])  # fmt: skip
def test_words_for_sounds(text: str, has: set[str]) -> None:
    from fruitylang.studio import crafting

    got = crafting.traits(text)
    assert has <= set(got) or any(got.get(k, 0) for k in has), got
    assert all(k in crafting.HOW for k in got)
    if text.startswith("not"):
        assert got.get("bright", 0) < 0


def test_a_sound_is_made_in_tune_and_not_too_loud() -> None:
    from fruitylang.studio import crafting, suite

    if suite.dll() is None:
        pytest.skip("no sound engine here")
    for words, part in (("a dark rough bass", "bass"), ("a bright glassy bell", "bell")):
        made = crafting.craft(crafting.traits(words), part, seed=3, seconds=0.5)
        note = crafting.note_of(part)
        h = crafting.hear(crafting.play(made.plugin, made.preset, made.knobs, note), note)
        assert not h.get("silent") and h["peak"] < 1.0, (words, h)
        assert h["sure"] < 0.5 or abs(h["off"]) < 60, (words, h)
        assert made.name and made.base in crafting.known()


def test_every_sound_that_was_measured_is_still_there() -> None:
    from fruitylang.studio import crafting

    there = set(crafting._where())  # pyright: ignore[reportPrivateUsage]
    assert len(set(crafting.known()) & there) > 900
