# ruff: noqa: E501 -- lists of what people ask
"""What Create knows: a question is never an order, answers fit, and tips are about what is there."""

from __future__ import annotations

import threading
from typing import Any

import pytest

from fruitylang.studio import create, genres, knowledge, mainlist, model
from fruitylang.studio.ears import Phrase

ANSWERS = {
    "how do i make my kick punchier": "kick-punch", "What is sidechain?": "sidechain",
    "why does my mix sound muddy": "mud", "what's a Neapolitan chord": "neapolitan",
    "who used the 808 first": "808-first", "what's the difference between a clap and a snare": "clap-snare",
    "how loud should my master be": "loud-master", "can you explain compression": "compression",
    "how fast is house music": "tempo-house", "tell me about bach": "bach", "how do i make a hit": "hit",
    "can i use a sample legally": "clear-sample", "when did hip hop start": "hiphop-history",
    "how can I make my drums sound less robotic": "humanize", "how loud should my hats be": "hats-level",
}  # fmt: skip


def test_the_facts_are_whole() -> None:
    some = knowledge.facts()
    assert len(some) >= 200 and len({f.name for f in some}) == len(some)
    assert {f.topic for f in some} == set(knowledge.TOPICS)
    for f in some:
        assert f.asks and 40 <= len(f.text) <= 340, f.name
        assert set(f.see) <= set(knowledge.TIPS), f.name
        assert set(f.parts) <= {*create.PARTS, "drums"}, f.name


def test_every_way_to_ask_finds_its_own_fact() -> None:
    bad = [(f.name, a, getattr(knowledge.best(a)[0], "name", None)) for f in knowledge.facts() for a in f.asks
           if knowledge.best(a)[0] is not f or knowledge.best(a)[1] < knowledge.SURE]  # fmt: skip
    assert bad == []


def test_every_button_is_an_order_create_understands() -> None:
    for f in knowledge.facts():
        for label, say in f.does:
            got = [c for c, _ in create.parse_all(say)]
            assert label and got, (f.name, say)
            assert all(c.do not in ("none", "ask") and c.what != "know" for c in got), (f.name, say)  # fmt: skip


@pytest.mark.parametrize(("said", "fact"), ANSWERS.items())
def test_questions_are_answered(said: str, fact: str) -> None:
    got = [(c.do, c.what) for c, _ in create.parse_all(said)]
    assert got == [("app", "know")]
    top = knowledge.best(knowledge.bare(" ".join(create.words(said))))[0]
    assert top is not None and top.name == fact
    assert create.parse(said).what == "know"  # the way Windows' own recogniser takes


@pytest.mark.parametrize("said", [
    "how do i mute the hats", "should i add a clap", "why is the bass so loud", "do i need a sub",
    "where should the bass sit", "which chords sound sad", "how do i undo", "how do i move the drums to bar 9",
    "does the bass clash with the kick", "what makes a good chorus",
])  # fmt: skip
def test_no_question_changes_the_song(said: str) -> None:
    for main in (False, True):
        assert [(c.do, c.what) for c, _ in create.parse_all(said, "", main)] == [("app", "know")]


@pytest.mark.parametrize(("said", "do"), [
    ("what about a bass", "add"), ("how about a darker bass", "sound"), ("why don't you add a clap", "add"),
    ("why not add a clap", "add"), ("what if we add a bass", "add"), ("can i have a bass", "add"), ("can i hear the bass", "solo"),
    ("can i use a bass", "add"), ("could you add a clap", "add"), ("make the kick punchier", "fx"),
    ("the kick and the bass are clashing", "fx"), ("what key is it in", "facts"), ("whats the tempo", "facts"),
    ("what's missing", "next"), ("what can i say", "help"), ("what sounds do you have", "sounds"),
    ("what did i teach you", "teach"), ("when i say lights out, mute the drums", "teach"),
])  # fmt: skip
def test_orders_stay_orders(said: str, do: str) -> None:
    assert [c.do for c, _ in create.parse_all(said)] == [do]


@pytest.mark.parametrize("said", ["what's the weather like", "who won the world cup", "how do i cook rice", "what time is it", "why"])  # fmt: skip
def test_small_talk_is_neither(said: str) -> None:
    assert create.parse_all(said) == []


@pytest.mark.parametrize(("said", "want"), [
    ("add a bass and what is sidechain", ["add", "know"]), ("add a bass, what is a reese?", ["add", "know"]),
    ("What is sidechain? Add a bass.", ["know", "add"]), ("what is sidechain and add a bass", ["know", "add"]),
    ("mute the hats and why do the bass and the kick clash", ["mute", "know"]),
])  # fmt: skip
def test_orders_and_questions_in_one_breath(said: str, want: list[str]) -> None:
    got = create.parse_all(said)
    assert [c.what if c.do == "app" else c.do for c, _ in got] == want
    assert [e for _, e in got] == sorted(e for _, e in got)


def test_tips_are_asked_for_and_switched() -> None:
    def one(said: str) -> tuple[str, str, float]:
        ((c, _),) = create.parse_all(said)
        return c.do, c.what, c.value

    for said in ("give me a tip", "what should i tune"):
        assert one(said)[:2] == ("app", "tip"), said
    for said in ("check my mix", "what's wrong with my mix", "is my mix good"):
        assert one(said)[0] == "read", said  # it listens to the mixer (test_mixread.py)
    for said in ("tips off", "turn off the tips", "no more tips", "stop the jokes"):
        assert one(said) == ("app", "tips", -1.0), said
    assert one("tips on") == ("app", "tips", 1.0)


def test_live_speech_waits_for_the_whole_question() -> None:
    p = Phrase()
    did: list[create.Command] = []
    words = ["why", "does", "my", "kick", "and", "bass", "clash"]
    for i in range(1, len(words) + 1):
        did += p.hear(" ".join(words[:i]), False, i * 0.7)
        did += p.hear(" ".join(words[:i]), False, i * 0.7 + 0.6)  # a pause after every word
    assert did == []
    assert [(c.do, c.what) for c in p.hear(" ".join(words), True, 9.0)] == [("app", "know")]


# ── the open song ────────────────────────────────────────────────────────


class Desk:
    """Enough of a Studio to look at a song."""

    def __init__(self, song: model.Project) -> None:
        self.lock, self.project = threading.RLock(), song

    def put(self, doc: dict[str, Any], **_how: Any) -> dict[str, Any]:
        self.project = model.Project.model_validate(doc)
        return {}


def _song(parts: dict[str, Any], clips: int = 0, **more: Any) -> Any:
    """name -> [[step, length, note, velocity]] (a tune) or [steps] (a drum), in a loop of 2 bars."""
    song = model.Project(name="t", tempo=124, clips=[], patterns=[], **more)
    pat = model.Pattern(id="p", name="Create 1", bars=2)
    for i, (name, notes) in enumerate(parts.items()):
        song.rack.append(model.Instrument(name=name, sound="x", insert=i + 1, volume=0.7))
        song.mixer[str(i + 1)] = model.Strip(name=name)
        if isinstance(notes[0], list):
            pat.roll[str(i)] = [(a, b, n, v) for a, b, n, v in notes]
        else:
            pat.rows[str(i)] = [100 + s % 7 if s in notes else 0 for s in range(32)]
    song.patterns.append(pat)
    if clips:
        song.lanes = [model.Lane(name="Track 1")]
        song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=clips))
    return Desk(model.Project.model_validate(song.model_dump()))


KICKS = [0, 4, 8, 12, 16, 20, 24, 28]
BASS = [[0, 16, 36, 90], [16, 16, 38, 100]]
LOW = [[s, 8, n, 80 + s] for s in (0, 8, 16, 24) for n in (40, 43, 47)]


def _ask(desk: Any, text: str, **more: Any) -> dict[str, Any]:
    return knowledge.answer(desk, {"text": text, "pattern": "p", **more})


def test_an_answer_offers_only_what_there_is_to_do() -> None:
    q = "how do i make my kick punchier"
    assert [d["say"] for d in _ask(_song({"Kick": KICKS}), q)["do"]] == ["make the kick hit harder"]
    assert _ask(_song({"Lead": [[0, 4, 72, 90]]}), q)["do"] == []
    how = _ask(_song({"Hats": [0, 2]}), "how do i mute the hats")
    assert how["sure"] and how["do"] == [{"label": "Do it", "say": "mute the hats"}]


def test_it_says_so_when_it_does_not_know() -> None:
    got = _ask(_song({"Kick": KICKS}), "how does a hurdy gurdy chord sound")
    assert not got["sure"] and got["text"] == knowledge.DUNNO and got["do"] == [] and got["ask"]
    assert all(_ask(_song({"Kick": KICKS}), q)["sure"] for q in knowledge.ASK_ME)


def test_a_button_never_means_something_else_on_the_main_playlist() -> None:
    """There "cut the lows on the chords" would take the chords away."""
    desk, q, say = (
        _song({"Chords": LOW}, clips=8),
        "why does my mix sound muddy",
        "cut the lows on the chords",
    )
    assert say in [d["say"] for d in _ask(desk, q)["do"]]
    assert say not in [d["say"] for d in _ask(desk, q, screen="main")["do"]]


def _tips(desk: Any, **more: Any) -> list[str]:
    seen: list[str] = []
    while (t := knowledge.tip(desk, {"pattern": "p", "skip": seen, **more})) is not None:
        assert t["id"] not in seen
        seen.append(t["id"])
    return seen


def _one(desk: Any, name: str, **more: Any) -> dict[str, Any]:
    t = knowledge.tip(desk, {"pattern": "p", "only": [name], **more})
    assert t is not None and t["id"] == name and t["saw"] and t["why"] and t["label"]
    return t


LEAD = [
    [s, 4, n, 70 + s]
    for s, n in zip(range(0, 32, 4), (64, 65, 67, 64, 62, 64, 65, 64), strict=True)
]
BED = [[s, 8, n, 80 + s] for s in (0, 8, 16, 24) for n in (60, 64, 67)]


@pytest.mark.parametrize(("name", "parts", "on"), [
    ("kick-bass", {"Kick": KICKS, "Bass": BASS}, [1]), ("low-chords", {"Chords": LOW}, [0]),
    ("flat", {"Hats": [[s, 1, 60, 100] for s in range(0, 32, 2)]}, [0]), ("masks", {"Chords": BED, "Lead": LEAD}, [1]),
    ("busy-lead", {"Lead": [[s, 1, 70 + s % 5, 80 + s % 9] for s in range(32)]}, [0]), ("dry-lead", {"Lead": LEAD}, [0]),
])  # fmt: skip
def test_a_tip_sees_it_and_its_button_mends_it(name: str, parts: Any, on: list[int]) -> None:
    desk = _song(parts)
    t = _one(desk, name)
    assert t["fix"]["channels"] == on
    create.change(desk, {**t["fix"], "pattern": "p"})
    assert name not in _tips(desk)


def test_hats_over_the_kick() -> None:
    desk = _song({"Kick": KICKS, "Hats": [2, 6, 10, 14]}, clips=8)
    assert "hats-loud" not in _tips(desk)
    desk.project.rack[1].volume, desk.project.rack[0].volume = 0.9, 0.6
    assert _one(desk, "hats-loud", screen="main")["fix"]["plan"]["parts"] == ["hats"]
    create.change(desk, {**_one(desk, "hats-loud")["fix"], "pattern": "p"})
    assert desk.project.rack[1].volume < 0.6 and "hats-loud" not in _tips(desk)


def test_nothing_to_say_about_a_clean_an_empty_or_a_muted_loop() -> None:
    assert (
        _tips(_song({"Kick": KICKS, "Bass": [[2, 2, 36, 90], [6, 2, 36, 100], [10, 2, 38, 80]]}))
        == []
    )
    assert knowledge.tip(_song({"Kick": KICKS}), {"pattern": "gone"}) is None
    desk = _song({"Kick": KICKS, "Bass": BASS})
    desk.project.rack[1].mute = True
    assert "kick-bass" not in _tips(desk)


def test_straight_only_where_the_style_swings() -> None:
    swings = next(g for g, x in genres.BY_ID.items() if x.swing >= 0.1)
    even = next(g for g, x in genres.BY_ID.items() if x.swing == 0)
    hats = {"Hats": [1, 3, 5, 7, 9, 11, 13]}
    assert "straight" in _tips(_song(hats, genre=swings)) and "straight" not in _tips(
        _song(hats, genre=even)
    )


def test_looking_changes_nothing() -> None:
    desk = _song({"Kick": KICKS, "Bass": BASS, "Lead": LEAD}, clips=32)
    was = desk.project.model_dump()
    assert _tips(desk) and _tips(desk, screen="main")
    assert desk.project.model_dump() == was


def test_sixteen_bars_of_the_same_on_the_main_playlist() -> None:
    desk = _song({"Kick": KICKS}, clips=32)
    assert "same-long" not in _tips(desk)  # the loop's screen is about the loop
    t = _one(desk, "same-long", screen="main")
    assert t["saw"] == "Nothing changes from bar 1 to bar 32" and t["screen"] == "main"
    mainlist.act(desk, t["fix"])
    assert any(c.mute and c.start == 15 and c.bars == 1 for c in desk.project.clips)
    assert "same-long" not in _tips(_song({"Kick": KICKS}, clips=12), screen="main")


def test_something_to_know_when_there_is_nothing_to_tune() -> None:
    desk = _song({"Kick": KICKS})
    one = knowledge.fact_for(desk, {"pattern": "p"})
    two = knowledge.fact_for(desk, {"pattern": "p", "skip": [one["id"]] if one else []})
    assert one and two and two["id"] != one["id"]
