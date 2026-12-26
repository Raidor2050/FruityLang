# ruff: noqa: E501 -- lists of what people say
"""The many ways of saying one thing on the Create tab, and what the new requests do to a loop."""

from __future__ import annotations

import threading
from typing import Any, cast

import pytest

from fruitylang.studio import create, genres, making, model, phrasing
from fruitylang.studio.create import parse_all
from fruitylang.studio.ears import Phrase

# do, part (and "what" or a value) <- the ways to say it
SAME: dict[tuple[Any, ...], str] = {
    ("add", "kick"): "can you add a kick|could you please add a kick|we need a kick|drop in a kick|kick please|hey can i get a kick",
    ("add", "bass"): "i'd like a bassline|it needs a bass|let's have a bass|i think we need a bass here|just a bass",
    ("add", "shaker"): "chuck in a shaker|throw in a shaker",
    ("add", "riser"): "add a riser before the drop|transition",
    ("remove", "drums"): "take the drums out|no drums|ditch the drums|lose the drums|get rid of the drums|clear the drums|i don't want the drums",
    ("remove", "hats"): "get the hats out of there|drop the hats|hats out",
    ("mute", "bass"): "cut the bass|turn off the bass|turn the bass off|mute the bass",
    ("unmute", "drums"): "bring the drums back|put the drums back in|turn the drums back on",
    ("unmute", ""): "bring everything back|bring it all in",
    ("solo", "bass"): "let me hear just the bass|isolate the bass|only the bass|bass by itself|let me hear the bass",
    ("solo", "drums"): "mute everything but the drums|just the drums|drums only",
    ("louder", "bass"): "i can't hear the bass|the bass is too quiet|crank the bass|bass up|bring up the bass|turn the bass up",
    ("quieter", "hats"): "tone down the hats|the hats are too loud|the hats are too much|bring the hats down|hats down a bit|lower the hats",
    ("vary", "bass"): "i don't like the bass|that bass sucks|try a different bass|i hate that bass|make the bass more interesting",
    ("vary", "drums"): "switch up the drums|change the drums|new beat|another beat",
    ("sound", "kick"): "change the kick|different kick|another kick sound|make the kick deeper",
    ("vary", ""): "mix it up|switch it up|it's boring|i don't like it|not that",
    ("undo", ""): "oops|undo that|that's wrong|revert|nah|no go back",
    ("nice", ""): "i like it|that's fire|perfect|keep it",
    ("next", ""): "what's missing|it sounds empty|add something|make it fuller|what else",
    ("simpler", ""): "it's too busy|too much going on|give it some space",
    ("busier", "drums"): "it needs more energy|make it more energetic|hype it up",
    ("mix", ""): "make it sound better|fix the mix|make it sound professional",
    ("clear", ""): "delete everything|start fresh|clear it all",
    ("play", ""): "let me hear it|run it back|from the top|play it back",
    ("stop", ""): "stop the music|cut it|silence|pause it",
    ("facts", ""): "what key is it in|how fast is it|what's in the loop",
    ("export", ""): "export it|bounce it|export as mp3|save it as a wav",
    ("section", "breakdown"): "add a breakdown|add a break",
    ("swing", ""): "make it groovy|give it more bounce|make it bounce",
    ("human", ""): "laid back|make it more human",
    ("long", "chords"): "hold the chords longer|make the chords longer",
    ("quick", "hats"): "faster hats|hats twice as fast|make the hats faster",
    ("lock", "bass"): "make the bassline follow the kick|lock the bass to the kick",
    ("tempo", "", 140): "make it 140|140 bpm|take it to one forty|set the tempo to 140|bump it up to 140",
    ("faster", "", 4): "a bit faster|speed it up a little|make it a bit faster",
    ("faster", "", 10): "ten bpm faster|speed it up by 10 bpm",
    ("tempo", "", "x2"): "double the tempo|twice the tempo",
    ("key", "", "+1"): "go up a key|up a key",
    ("key", "", "A minor"): "put it in a minor|change the key to a minor",
    ("octave", "bass"): "drop the bass an octave|bass an octave lower|pitch the bass down",
    ("add", "chords", "sad"): "make it sadder|make it sad|make it feel more sad",
    ("add", "chords", "tense"): "make it spooky|make it scarier",
    ("fx", "drums", "punch"): "make it hit harder|make the drums knock|make it slap",
    ("fx", "", "dark"): "less highs|cut the highs|darker",
    ("fx", "bass", "low"): "boost the lows on the bass|add some low end to the bass",
    ("fx", "bass", "pump"): "duck the bass under the kick|sidechain the bass to the kick|the kick and the bass are clashing",
    ("add", "clap", "4,12"): "clap on two and four|put the clap on beats two and four|a clap on the second and fourth beat",
    ("add", "kick", "0,4,8,12"): "kick on every beat|put a kick on every beat|kick on one two three and four",
    ("add", "hats", "2,6,10,14"): "offbeat hats|hats on the offbeat|put the hats on the off beats",
    ("add", "hats", "triplets"): "triplet hats|hats in triplets",
    ("become", "keys", "strings"): "replace the piano with strings|swap the piano for strings|turn the piano into strings",
    ("become", "lead", "flute"): "play the melody on a flute|make the lead sound like a flute|i want the lead to be a flute",
}  # fmt: skip


@pytest.mark.parametrize(
    ("want", "said"), [(want, t) for want, all_ in SAME.items() for t in all_.split("|")]
)
def test_the_many_ways_to_say_it(want: tuple[Any, ...], said: str) -> None:
    got = parse_all(said)
    assert len(got) == 1, [c.as_dict() for c, _ in got]
    c = got[0][0]
    assert (c.do, c.part) == want[:2]
    if len(want) > 2:
        assert want[2] in (c.what, c.value)


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("make it louder but take the hats out", [("louder", ""), ("remove", "hats")]),
        ("solo the kick and the bass", [("solo", "kick"), ("unmute", "bass")]),
        ("i want drums and bass", [("add", "drums"), ("add", "bass")]),
        ("replace the piano with strings and add a kick", [("become", "keys"), ("add", "kick")]),
        ("kick on one and three and clap on two and four", [("add", "kick"), ("add", "clap")]),
        ("turn the bass down and the lead up", [("quieter", "bass"), ("louder", "lead")]),
        ("that's cool but i don't like the snare", [("nice", ""), ("sound", "snare")]),
        ("add a kick and a clap", [("add", "kick")]),  # drums come in together
    ],
)
def test_several_at_once(said: str, want: list[tuple[str, str]]) -> None:
    assert [(c.do, c.part) for c, _ in parse_all(said)] == want


def test_everything_but() -> None:
    mute, gone = (parse_all(f"{how} everything but the drums and the bass")[0][0] for how in ("mute", "remove"))  # fmt: skip
    assert (mute.do, mute.parts) == ("solo", ("drums", "bass"))
    assert (gone.do, gone.parts, gone.hints) == ("remove", ("drums", "bass"), ("others",))


@pytest.mark.parametrize("said", ["i went to the store yesterday", "what's the weather like", "hello", "thank you", "okay"])  # fmt: skip
def test_small_talk_does_nothing(said: str) -> None:
    assert parse_all(said) == []


def test_half_a_sentence_waits_for_the_rest() -> None:
    p, did = Phrase(), []
    for i, t in enumerate(("take", "take the", "take the drums", "take the drums out")):
        did += p.hear(t, False, i * 0.2)
    assert did == []
    assert [(c.do, c.part) for c in p.hear("take the drums out", True, 1.5)] == [
        ("remove", "drums")
    ]


def test_politeness_changes_nothing() -> None:
    assert phrasing.plain("yo can you please add a kick for me") == "add a kick"
    assert phrasing.plain("let me record") == "let me record"
    assert phrasing.plain("just the drums") == "just the drums"


def test_on_the_main_playlist_too() -> None:
    c = parse_all("no bass on the main playlist")[0][0]
    assert (c.do, c.plan) == ("main", {"act": "remove", "parts": ["bass"]})
    c = parse_all("kick on every beat on the main playlist")[0][0]
    assert c.plan["hits"] == "0,4,8,12"


# ── what they do ─────────────────────────────────────────────────────────


class Desk:
    """Enough of a Studio for the loop's own tools."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.project = model.Project(id="t", name="t", tempo=124, clips=[], patterns=[])

    def put(self, song: dict[str, Any]) -> None:
        self.project = model.Project.model_validate(song)


@pytest.fixture
def desk() -> Any:
    return Desk()


def _row(desk: Any, made: dict[str, Any]) -> list[int]:
    pat = desk.project.pattern(made["pattern"])
    return [int(i) for i, v in enumerate(pat.rows[str(made["added"][0]["channel"])]) if v]


def test_a_drum_hits_where_it_is_told_to(desk: Any) -> None:
    a = create.add_drums(desk, {"parts": ["clap"], "hits": "4,12"})
    assert _row(desk, a) == [4, 12, 20, 28]
    b = create.add_drums(desk, {"parts": ["clap"], "hits": "0,8", "pattern": a["pattern"]})
    assert _row(desk, b) == [0, 8, 16, 24] and len(desk.project.rack) == 1
    c = create.add_drums(desk, {"parts": ["clap"], "hits": "triplets", "pattern": a["pattern"]})
    pat, key = desk.project.pattern(a["pattern"]), str(c["added"][0]["channel"])
    assert len(pat.roll[key]) == 24 and key not in pat.rows
    with pytest.raises(ValueError, match="when it should hit"):
        create.add_drums(desk, {"parts": ["clap"], "hits": "99"})


def test_a_tune_moves_to_another_instrument(desk: Any) -> None:
    a = making.write(desk, {"part": "keys", "seed": 1})
    was = making.notes_of(cast("Any", desk.project.pattern(a["pattern"])), a["channel"])
    r = create.change(desk, {"pattern": a["pattern"], "do": "become", "channels": [a["channel"]], "what": "bass"})  # fmt: skip
    pat = desk.project.pattern(a["pattern"])
    now = making.notes_of(pat, r["channels"][0])
    assert pat.channels() == {r["channels"][0]} != {a["channel"]}
    assert [(n[0], n[1], n[2] % 12) for n in now] == [(n[0], n[1], n[2] % 12) for n in was]
    assert min(n[2] for n in now) < min(n[2] for n in was)
    with pytest.raises(ValueError, match="drum"):
        create.change(desk, {"pattern": a["pattern"], "do": "become", "channels": r["channels"], "what": "kick"})  # fmt: skip


def test_sevenths_are_of_the_key_and_the_bass_follows_the_kick(desk: Any) -> None:
    a = making.write(desk, {"part": "chords", "said": "chords a minor f c g", "seed": 1})
    pid, ch = a["pattern"], a["channel"]
    pat = desk.project.pattern(pid)
    making.put_notes(pat, ch, [(b * 16.0, 16.0, n, 90) for b, c in enumerate(((57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62))) for n in c], False)  # fmt: skip
    create.change(desk, {"pattern": pid, "do": "sevenths", "channels": [ch]})
    notes = making.notes_of(desk.project.pattern(pid), ch)
    root, scale, _, _ = making.harmony(
        desk.project, desk.project.pattern(pid), genres.BY_ID["house"]
    )
    assert len(notes) == 16
    assert {(n[2] - root) % 12 for n in notes} <= set(genres.SCALES[scale])
    bass = making.write(desk, {"pattern": pid, "part": "bass", "seed": 1})["channel"]
    with pytest.raises(ValueError, match="kick"):
        create.change(desk, {"pattern": pid, "do": "lock", "channels": [bass]})
    create.add_drums(desk, {"parts": ["kick"], "hits": "0,6,10", "pattern": pid})
    create.change(desk, {"pattern": pid, "do": "lock", "channels": [bass]})
    pat = desk.project.pattern(pid)
    assert {n[0] % 16 for n in making.notes_of(pat, bass)} == {0, 6, 10}


@pytest.mark.parametrize(
    ("said", "do", "part"),
    [
        ("too much bass", "quieter", "bass"),
        ("i want more bass", "louder", "bass"),
        ("make the kick louder than the snare", "louder", "kick"),
        ("make the snare quieter than the kick", "quieter", "snare"),
        ("remove every second kick", "thin", "kick"),
        ("mute every other hat", "thin", "hats"),
        ("too many hats", "simpler", "hats"),
        ("play the chords as an arpeggio", "broken", "chords"),
        ("put a crash on the first beat", "add", "impact"),
        ("back to how it was", "undo", ""),
        ("take that back", "undo", ""),
    ],
)
def test_what_was_misread(said: str, do: str, part: str) -> None:
    assert [(c.do, c.part) for c, _ in parse_all(said)] == [(do, part)]


def test_the_drums_dropped_for_a_while_come_back() -> None:
    ((c, _),) = parse_all("drop the drums for four bars")
    assert (c.do, c.part, c.when) == ("mute", "drums", {"lasts": 4.0})
