"""The Create tab: what is said becomes one command, a hum folds into the loop, "done" places it."""

# pyright: basic

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.journal.store import Journal
from fruitylang.studio import catalog, create, drums, jam, model, suite, voices
from fruitylang.studio.create import parse
from fruitylang.studio.ears import Ears, Phrase, grammar_phrases

from .singer import sing

AUTH = {"X-Fruity-Token": "t"}
TUNE = [(0, 4, 45), (4, 4, 48), (8, 4, 52), (12, 4, 50), (16, 8, 45), (24, 8, 43)]  # 2 bars


# ── saying it ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("said", "do", "part"),
    [
        ("Let's make a sub bass that goes", "add", "sub"),
        ("add hats", "add", "hats"),
        ("Add some hi-hats", "add", "hats"),
        ("now a lead", "add", "lead"),
        ("give me some drums", "add", "drums"),
        ("an open hat", "add", "open"),
        ("a kick drum", "add", "kick"),
        ("a synth pad", "add", "pad"),
        ("add a synth", "add", "lead"),
        ("a dirty eight oh eight like this", "add", "808"),
        ("some rhodes chords", "add", "chords"),
        ("add more hats", "add", "hats"),
        ("louder", "louder", ""),
        ("more bass", "louder", "bass"),
        ("turn the bass up", "louder", "bass"),
        ("make the hi-hats quieter", "quieter", "hats"),
        ("remove the bass", "remove", "bass"),
        ("get rid of the drums", "remove", "drums"),
        ("done", "done", ""),
        ("That's it", "done", ""),
        ("send it to the playlist", "send", ""),
        ("give me a four on the floor beat", "add", "drums"),
        ("boom bap", "add", "drums"),
        ("trap lead", "add", "lead"),
        ("now the drop", "section", "drop"),
        ("drop the hats", "remove", "hats"),
        ("go back to the verse", "goto", "verse"),
        ("play it all", "playall", ""),
        ("new section", "section", ""),
        ("make the hats busier", "busier", "hats"),
        ("a darker bass", "sound", "bass"),
        ("take the lead down an octave", "octave", "lead"),
        ("ADD A SUB BASE THAT GOES", "add", "sub"),
        ("undo", "undo", ""),
        ("scratch that", "undo", ""),
        ("start over", "clear", ""),
        ("faster", "faster", ""),
        ("slow it down", "slower", ""),
        ("hum it again", "again", ""),
        ("redo the bass", "again", "bass"),
        ("stop", "stop", ""),
        ("play", "play", ""),
        ("blorp the wibble", "none", ""),
        ("", "none", ""),
    ],
)
def test_what_is_said_is_one_command(said: str, do: str, part: str) -> None:
    got = parse(said)
    assert (got.do, got.part) == (do, part)


def test_a_tune_waits_for_its_hum_and_a_drum_does_not() -> None:
    sub, hats = parse("a sub bass that goes").as_dict(), parse("add hats").as_dict()
    assert sub["hum"] and sub["lead_in"] and sub["label"] == "Sub bass"
    assert not hats["hum"] and "lead_in" not in hats
    assert parse("give me drums").as_dict()["parts"] == ["kick", "snare", "hats"]


def test_how_it_should_sound_is_kept() -> None:
    assert parse("a warm dirty 808").hints == ("warm", "dirty")
    assert parse("add an organ").hints == ("organ",)


@pytest.mark.parametrize(
    ("said", "bpm"),
    [("tempo 140", 140), ("140 bpm", 140), ("tempo one forty", 140), ("tempo ninety", 90),
     ("set the tempo to a hundred and twenty five", 125), ("tempo one oh five", 105),
     ("tempo two hundred", 200), ("tempo 900", 300)],
)  # fmt: skip
def test_a_tempo_is_heard_in_words_or_digits(said: str, bpm: float) -> None:
    got = parse(said)
    assert (got.do, got.value) == ("tempo", bpm)


def test_everything_the_speech_grammar_can_hear_means_something() -> None:
    """The grammar the recogniser listens with is built from the parser's own words: each part,
    after each way in, is that part; every fixed phrase and tempo is a command."""
    g = grammar_phrases()
    for lead in g["lead"]:
        for spoken in g["parts"]:
            got = parse(f"{lead} {spoken} that goes")
            assert got.do == "add" and got.part, (lead, spoken)
    assert all(parse(w).do != "none" for w in g["words"])
    for n, words in enumerate(g["tempo"], start=60):
        assert parse(f"tempo {words}").value == n


def _asked(text: str) -> list[tuple[str, str]]:
    return [(c.do, c.part) for c, _ in create.parse_all(text)]


def test_one_sentence_can_ask_for_several_things() -> None:
    first, second = (c for c, _ in create.parse_all("four on the floor drums and a lead that goes"))
    assert first.groove == "house/Four on the floor"
    assert (second.do, second.part, second.lead_in) == ("add", "lead", True)
    kit = create.parse_all("a kick and a clap and some hi hats")
    assert [c.parts for c, _ in kit] == [("kick", "clap", "hats")]
    assert _asked("remove the hats and the clap") == [("remove", "hats"), ("remove", "clap")]
    assert _asked("make the bass louder and the hats quieter") == [
        ("louder", "bass"), ("quieter", "hats")]  # fmt: skip
    assert _asked("a drum and bass beat") == [("add", "drums")]
    assert create.parse_all("tempo one hundred and forty")[0][0].value == 140
    small_talk = "we were at the house of the man who plays guitar in the evening"
    assert _asked(small_talk) == []


def test_every_beat_with_a_name_is_there() -> None:
    from fruitylang.studio import spoken

    for genre, title in spoken.GROOVES.values():
        assert title in [name for name, _ in drums.PATTERNS[genre]], (genre, title)


def test_live_words_are_acted_on_while_the_sentence_goes_on() -> None:
    p = Phrase()

    def did(text: str, at: float, over: bool = False) -> list[tuple[str, str]]:
        return [(c.do, c.part) for c in p.hear(text, over, at)]

    assert did("give me some drums", 0) == []  # there may be more to it
    assert did("give me some drums and", 0.3) == [("add", "drums")]  # there is: they can start
    assert did("give me some drums and a bass", 0.6) == []
    assert did("give me some drums and a bass line that goes", 0.9) == [("add", "bass")]
    p.reset()
    assert did("remove the hats", 0) == [] and did("remove the hats", 0.6) == [("remove", "hats")]
    assert did("remove the hats and the clap", 0.9) == []
    assert did("remove the hats and the clap", 1.5) == [("remove", "clap")]
    p.reset()
    assert did("send it", 0) == [] and did("send it", 2) == []  # big: only when the phrase ends
    assert did("send it", 2.1, over=True) == [("send", "")]


# ── the hum, folded into the loop ────────────────────────────────────────


def test_a_tune_in_the_second_round_lands_in_the_loop() -> None:
    notes, bars = create.fold([[0, 4, 45, 100], [8, 4, 48, 100]], 3, 2)
    assert bars == 2 and [n[0] for n in notes] == [16, 24]  # bar 3 of a 2-bar loop is its bar 1


def test_a_longer_tune_makes_the_loop_longer_from_where_it_was() -> None:
    notes, bars = create.fold([[0, 16, 45, 90], [48, 16, 43, 90]], 1, 1)
    assert bars == 4 and [n[0] for n in notes] == [0, 48]
    _, most = create.fold([[0, 16, 45, 90], [300, 4, 43, 90]], 0, 2)
    assert most == create.MOST_BARS


def test_chords_are_built_up_from_the_hummed_roots() -> None:
    got = create.chords([[0, 8, 57, 100]], (9, "minor"))  # A in A minor: A C E
    assert sorted(int(n[2]) for n in got) == [57, 60, 64]


def test_a_longer_loop_repeats_what_it_had() -> None:
    pat = model.Pattern(id="p", bars=1, rows={"0": [100] + [0] * 15},
                        roll={"1": [(0.0, 2.0, 40, 100)]})  # fmt: skip
    create.tile(pat, 4)
    assert len(pat.rows["0"]) == 64 and pat.rows["0"][48] == 100
    assert [n[0] for n in pat.roll["1"]] == [0, 16, 32, 48]


def test_the_sound_fits_what_was_said(monkeypatch: pytest.MonkeyPatch) -> None:
    lib = {"name": "The LangLibrary", "kind": "instrument",
           "presets": [{"group": "Subs", "name": n} for n in ("Deep Sub", "Warm Sub", "Tube Sub")]}  # fmt: skip  # noqa: E501
    monkeypatch.setattr(suite, "plugins", lambda: [lib])
    monkeypatch.setattr(voices, "_every", voices._every.__wrapped__)
    monkeypatch.setattr(catalog, "sound", lambda q: f"{q.replace(': ', '/Subs/')}.fst")
    assert create.pick_sound("sub", ["warm"]) == "The LangLibrary/Subs/Warm Sub.fst"
    now, seen = create.pick_sound("sub", []), set[str]()
    for _ in range(3):  # asked for another, again and again: all of them come by
        seen.add(now)
        now = create.pick_sound("sub", [], now)
    assert len(seen) == 3


# ── listening ─────────────────────────────────────────────────────────────


def test_the_simulator_never_listens() -> None:
    ears = Ears(lambda _e: None, fake=True)
    assert ears.state()["able"] is False
    with pytest.raises(ValueError, match="Type"):
        ears.start()


def test_a_lead_in_is_acted_on_before_the_phrase_ends_and_once() -> None:
    told: list[dict[str, Any]] = []
    ears = Ears(told.append, fake=True)
    ears.on = True
    ears.heard_now("let's make a sub", 0.6, final=False)
    ears.heard_now("let's make a sub bass that goes", 0.6, final=False)
    assert told[-1]["early"] and told[-1]["command"]["part"] == "sub"
    assert ears.heard_now("let's make a sub bass that goes", 0.9, final=True) is None
    ears.hum(True)
    assert ears.heard_now("done", 0.99, final=True) is None  # a hum isn't words
    ears.hum(False)
    sure, unsure = (ears.heard_now("done", v, final=True) for v in (0.9, 0.2))
    assert sure and sure["command"]["do"] == "done"
    assert unsure and unsure["command"] is None  # not sure enough


# ── the daemon ────────────────────────────────────────────────────────────


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Engine]]:
    monkeypatch.setattr(drums, "sound", lambda part, _genre: tmp_path / f"{part}.wav")
    monkeypatch.setattr(
        create,
        "pick_sound",
        lambda kind, _hints, instead="", *_a, **_k: f"sound of {kind}" + ("!" if instead else ""),
    )
    fl = FakeFL()
    engine = Engine(
        lambda: BridgeClient(FakeTransport(fl)), journal=Journal(tmp_path / "j.db"), fake=True
    )
    song = model.Project(name="Demo", tempo=124, key="A minor")
    song.rack.append(model.Instrument(name="Keys", sound="x"))
    engine.studio.put(song.model_dump())
    with TestClient(create_app(engine, "t")) as client:
        yield client, engine
    engine.close()
    fl.stop()


def _post(client: TestClient, url: str, body: Any = None, **kw: Any) -> Any:
    r = client.post(f"/api/v1{url}", json=body, headers=AUTH, **kw)
    assert r.status_code == 200, r.text
    return r.json()["result"]


def test_saying_and_listening_over_the_api(app: tuple[TestClient, Engine]) -> None:
    client, _ = app
    assert _post(client, "/create/say", {"text": "now a lead"})["part"] == "lead"
    assert client.get("/api/v1/create/ears", headers=AUTH).json()["result"]["able"] is False
    r = client.post("/api/v1/create/ears", json={"on": True}, headers=AUTH)
    assert r.status_code == 400 and "Type" in r.json()["error"]["message"]


def test_a_loop_is_made_hummed_into_changed_and_placed(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    made = _post(client, "/create/drums", {"parts": ["kick", "hats"]})
    pid = made["pattern"]
    pat = engine.studio.project.pattern(pid)
    assert pat is not None and pat.name == "Create 1" and pat.bars == 2
    kick = made["added"][0]["channel"]
    assert pat.rows[str(kick)][:16:4] == [118, 118, 118, 118]  # house: four on the floor

    params = {"part": "sub", "tempo": 124, "zero": 0.5, "pattern": pid, "hints": "warm"}
    sub = _post(client, "/create/hum", content=sing(TUNE, 124), params=params)
    song = engine.studio.project
    ch = sub["channel"]
    assert song.rack[ch].name == "Sub bass" and song.rack[ch].sound == "sound of sub"
    roll = song.pattern(pid).roll[str(ch)]  # type: ignore[union-attr]
    assert [int(n[0]) for n in roll] == [0, 4, 8, 12, 16, 24]
    assert all(30 <= n[2] <= 50 for n in roll)  # down where a sub sounds

    _post(client, "/create/change", {"pattern": pid, "do": "louder", "channels": [ch]})
    assert engine.studio.project.rack[ch].volume == pytest.approx(0.983, abs=0.01)
    _post(client, "/create/change", {"pattern": pid, "do": "remove", "channels": [kick]})
    assert str(kick) not in engine.studio.project.pattern(pid).rows  # type: ignore[union-attr]

    placed = _post(client, "/create/done", {"pattern": pid})
    song = engine.studio.project
    clip = next(c for c in song.clips if c.id == placed["clip"])
    assert (clip.pattern, clip.start, clip.bars) == (pid, 0, 8)
    assert song.lanes[clip.lane].name == "Create 1"
    assert not [c for c in song.clips if c.lane == clip.lane and c.id != clip.id]


def test_create_leaves_a_song_of_fls_own_channels_alone(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    engine.studio.put(model.starter().model_dump())
    r = client.post("/api/v1/create/drums", json={"parts": ["kick"]}, headers=AUTH)
    assert r.status_code == 400 and "new song" in r.json()["error"]["message"]


def _hummed(client: TestClient, pid: str) -> int:
    params = {"part": "sub", "tempo": 124, "zero": 0.5, "pattern": pid}
    return _post(client, "/create/hum", content=sing(TUNE, 124), params=params)["channel"]


def test_a_named_beat_brings_its_own_drums_and_tempo(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    first = _post(client, "/create/drums", {"parts": ["kick", "hats"]})
    got = _post(
        client, "/create/drums", {"pattern": first["pattern"], "groove": "trap/Rolling hats"}
    )
    pat = engine.studio.project.pattern(got["pattern"])
    assert pat is not None and got["pattern"] == first["pattern"]
    assert pat.channels() == {a["channel"] for a in got["added"]}  # instead of the old drums
    hat = next(a["channel"] for a in got["added"] if a["part"] == "hats")
    assert any(n[1] < 1 for n in pat.roll[str(hat)])  # its rolls are quicker than 16ths
    assert got["tempo"] > 125 and engine.studio.project.genre == "trap"


def test_nudges_change_what_is_there(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    made = _post(client, "/create/drums", {"parts": ["kick", "hats"]})
    pid, kick, hat = made["pattern"], *(a["channel"] for a in made["added"])
    sub = _hummed(client, pid)

    def loop() -> model.Pattern:
        pat = engine.studio.project.pattern(pid)
        assert pat is not None
        return pat

    def nudge(do: str, ch: int, **more: Any) -> None:
        kinds = {str(kick): "kick", str(hat): "hats", str(sub): "sub"}
        body = {"pattern": pid, "do": do, "channels": [ch], "kinds": kinds, **more}
        _post(client, "/create/change", body)

    def count(ch: int) -> int:
        return sum(1 for v in loop().rows[str(ch)] if v)

    was = count(hat)
    nudge("busier", hat)
    assert count(hat) > was
    nudge("simpler", kick)
    assert loop().rows[str(kick)][0] and count(kick) == 6  # the downbeat stays
    low = [n[2] for n in loop().roll[str(sub)]]
    nudge("octave", sub, value=1)
    assert [n[2] for n in loop().roll[str(sub)]] == [n + 12 for n in low]
    nudge("busier", sub)
    assert len(loop().roll[str(sub)]) > len(low)
    nudge("sound", sub, hints=["dark"])
    assert engine.studio.project.rack[sub].sound == "sound of sub!"
    bad = {"pattern": pid, "do": "octave", "channels": [kick]}
    assert client.post("/api/v1/create/change", json=bad, headers=AUTH).status_code == 400


def test_sections_make_a_song_and_all_of_it_is_sent(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    made = _post(client, "/create/drums", {"parts": ["kick", "hats"]})
    pid, kick, hat = made["pattern"], *(a["channel"] for a in made["added"])
    sub = _hummed(client, pid)

    def song() -> model.Project:
        return engine.studio.project

    def of(j: model.Jam) -> set[int]:
        pat = song().pattern(j.pattern)
        assert pat is not None
        return pat.channels()

    assert [(j.name, j.pattern, j.times) for j in song().jam] == [("A", pid, 4)]
    down = _post(client, "/create/jam", {"do": "new", "from": pid, "kind": "breakdown"})
    drop = _post(client, "/create/jam", {"do": "new", "from": down["pattern"], "kind": "drop"})
    assert [j.name for j in song().jam] == ["A", "Breakdown", "Drop"]
    assert [of(j) for j in song().jam] == [{kick, hat, sub}, {sub}, {kick, hat, sub}]
    assert _post(client, "/create/jam", {"do": "find", "kind": "drop"})["number"] == 3
    _post(client, "/create/jam", {"do": "part", "section": down["section"]["id"], "channel": hat})
    assert of(song().jam[1]) == {sub, hat}
    _post(client, "/create/jam", {"do": "times", "section": drop["section"]["id"], "times": 2})
    whole = jam.staged(song())
    assert [(c.start, c.bars) for c in whole.clips] == [(0, 8), (8, 8), (16, 4)]

    sent = _post(client, "/create/send", {})
    lanes = {song().lanes[c.lane].name for c in song().clips}
    assert lanes == {"Drums", "Sub bass"} and sent["bars"] == 20 and song().jam == []
    bass = [c for c in song().clips if song().lanes[c.lane].name == "Sub bass"]
    assert [(c.start, c.bars) for c in bass] == [(0, 20)]  # the same all through: one clip
    beat = [c for c in song().clips if song().lanes[c.lane].name == "Drums"]
    assert [(c.start, c.bars) for c in beat] == [(0, 8), (8, 8), (16, 4)]
    assert beat[0].pattern == beat[2].pattern != beat[1].pattern
    assert song().pattern(pid) is None  # its loop went with it
    assert [s.name for s in song().sections] == ["A", "Breakdown", "Drop"]


def test_play_it_all_plays_the_sections_not_the_song(app: tuple[TestClient, Engine]) -> None:
    client, engine = app
    made = _post(client, "/create/drums", {"parts": ["kick"]})
    _post(client, "/create/jam", {"do": "new", "from": made["pattern"]})
    assert _post(client, "/transport/play", {"mode": "song", "staged": True})["playing"]
    p = engine.studio.player
    try:
        assert p.staged and not p.in_fl and p.project().length() == 16
    finally:
        _post(client, "/transport/stop", {})
    assert _post(client, "/transport/play", {"mode": "song"})["playing"] is False  # empty
    assert not p.staged


def test_questions_and_tips_over_the_api(app: tuple[TestClient, Engine]) -> None:
    client, _ = app
    said = _post(client, "/create/say", {"text": "add a kick and what is sidechain"})
    assert said["do"] == "add" and said["then"][0]["what"] == "know"
    pid = _post(client, "/create/drums", {"parts": ["kick", "hats"]})["pattern"]
    got = _post(client, "/create/know", {"text": "how do i make my kick punchier", "pattern": pid})
    assert got["sure"] and got["do"][0]["say"] == "make the kick hit harder"
    r = _post(client, "/create/tip", {"pattern": pid, "asked": True})
    assert set(r) == {"tip", "fact"} and (r["tip"] or r["fact"])
    guide = client.get("/api/v1/create/guide", headers=AUTH).json()["result"]
    assert guide[-1]["name"] == "Ask about music"


def test_a_famous_progression_is_not_a_tempo() -> None:
    for said in ("one five six four", "play a one five six four"):
        (c, _), = create.parse_all(said)  # fmt: skip
        assert (c.do, c.part, c.what) == ("add", "chords", "one five six four"), said
    (c, _), = create.parse_all("one twenty")  # fmt: skip
    assert (c.do, c.value) == ("tempo", 120)
