"""Make: what the answers mean, the parts that follow, and the whole song at the end."""

# pyright: basic

from __future__ import annotations

from pathlib import Path

import pytest

from fruitylang.studio import create, drums, genres, guided, making, model
from tests.test_making import Desk


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Desk:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(drums, "sound", lambda part, genre: tmp_path / f"{genre} {part}.wav")
    monkeypatch.setattr(
        create, "pick_sound", lambda part, _h, instead="", **k: k.get("named") or f"{part}.fst"
    )
    monkeypatch.setattr(genres, "fader", lambda *_a: 0.7)
    return Desk()


def test_every_answer_leads_somewhere() -> None:
    c = guided.choices()
    for k in c["kinds"]:
        assert k["styles"] and all(s in making.WHOLE and s in c["styles"] for s in k["styles"])
    assert {s for k in c["kinds"] for s in k["styles"]} == set(making.WHOLE)
    assert all(guided.writes.mood_of(f["id"]) for f in c["feels"])


def test_answers_become_an_empty_loop_and_a_plan(desk: Desk) -> None:
    r = guided.begin(desk, {"kind": "beat", "style": "trap"})
    assert r["fresh"] and r["sings"] and r["tempo"] == genres.BY_ID["trap"].tempo
    assert [s["part"] for s in r["steps"]] == ["drums", "chords", "808", "bell", "pluck"]
    assert [s["role"] for s in r["steps"][:3]] == ["drums", "chords", "low"]
    assert desk.project.pattern(r["pattern"]).channels() == set()


@pytest.mark.parametrize(
    ("said", "kind", "style", "feel"),
    [
        ("a dark trap beat with bells", "beat", "trap", "dark"),
        ("happy house for the club", "dance", "house", "happy"),
        ("a calm lofi thing to study to", "calm", "lofi", ""),
        ("epic music for a trailer, cinematic", "film", "cinematic", "epic"),
        ("drum and bass", "dance", "dnb", ""),
    ],
)
def test_in_ones_own_words(desk: Desk, said: str, kind: str, style: str, feel: str) -> None:
    r = guided.begin(desk, {"said": said})
    assert (r["kind"], r["style"], r["feel"]) == (kind, style, feel)


def test_key_tempo_and_parts_are_heard_too(desk: Desk) -> None:
    r = guided.begin(desk, {"said": "a trap beat in d minor at 150 bpm with a flute"})
    assert r["key"] == "D minor" and r["tempo"] == 150
    assert "flute" in [s["part"] for s in r["steps"]]


def test_an_open_song_keeps_its_tempo(desk: Desk) -> None:
    making.whole(desk, {"genre": "house", "seed": 3})
    desk.project.tempo = 111
    r = guided.begin(desk, {"kind": "beat", "style": "trap"})
    assert not r["fresh"] and desk.project.tempo == 111 and len(desk.project.patterns) == 2


def _made(desk: Desk, kind: str = "beat", style: str = "trap") -> dict:
    r = guided.begin(desk, {"kind": kind, "style": style})
    for s in r["steps"]:
        out = guided.part(desk, {**r, "part": s["part"], "feel": "sad", "seed": 5})
        s.update(id=s["role"], channels=out["channels"])
    return r


def test_parts_fit_and_another_one_is_another_one(desk: Desk) -> None:
    r = _made(desk)
    pat = desk.project.pattern(r["pattern"])
    many = len(pat.channels())
    one = guided.part(desk, {**r, "part": "bell", "seed": 1})
    was = desk.project.pattern(r["pattern"]).model_dump()
    two = guided.part(desk, {**r, "part": "bell", "channel": one["channel"], "seed": 2})
    now = desk.project.pattern(r["pattern"])
    assert two["channels"] == one["channels"] and now.model_dump() != was
    assert len(now.channels()) == many + 1 and desk.project.key.endswith("minor")
    beat = guided.part(desk, {**r, "part": "drums"})
    assert guided.part(desk, {**r, "part": "drums", "not": beat["beat"]})["beat"] != beat["beat"]


@pytest.mark.parametrize(("kind", "style"), [("beat", "trap"), ("dance", "house"), ("film", "cinematic"), ("calm", "lofi")])  # fmt: skip  # noqa: E501
def test_the_loop_becomes_a_whole_song(desk: Desk, kind: str, style: str) -> None:
    r = _made(desk, kind, style)
    for long, low, high in (("short", 30, 95), ("full", 110, 240)):
        out = guided.arrange(desk, {**r, "long": long})
        song = desk.project
        assert low <= out["seconds"] <= high
        assert len(song.sections) == len(out["form"]) and song.pattern(r["pattern"]).channels()
        made = {c.id for c in song.clips}
        names = [s.name for s in sorted(song.sections, key=lambda s: s.start)]
        assert [n.split()[0].lower() for n in names] == out["form"]
        assert names == sorted(names, key=names.index) and names[0] == "Intro"
        out2 = guided.arrange(desk, {**r, "long": long, "instead": out["clips"]})
        song = desk.project
        assert not made & {c.id for c in song.clips} and len(song.sections) == len(out2["form"])
        assert out2["start"] == 0
        song.clips, song.sections = [], []


def test_the_tunes_come_and_go(desk: Desk) -> None:
    r = _made(desk, "dance", "house")
    guided.arrange(desk, {**r, "long": "full"})
    song = desk.project
    tune, more = (s["channels"][0] for s in r["steps"] if s["id"] == "tune")

    def heard(name: str) -> set[int]:
        at = next(s.start for s in song.sections if s.name == name)
        on = [c for c in song.clips if c.start <= at < c.start + c.bars]
        return {ch for c in on for ch in song.pattern(c.pattern).channels()}

    assert more in heard("Intro") and tune not in heard("Intro")
    assert tune in heard("Build up") and more not in heard("Build up")
    assert {tune, more} <= heard("Drop") and len(heard("Drop")) > len(heard("Breakdown"))


def test_only_the_loop(desk: Desk) -> None:
    r = _made(desk)
    out = guided.arrange(desk, {**r, "long": "loop"})
    heard = {ch for c in desk.project.clips for ch in desk.project.pattern(c.pattern).channels()}
    assert out["bars"] == 8 and heard == desk.project.pattern(r["pattern"]).channels()


def test_what_create_has_open_stays_there(desk: Desk) -> None:
    making.whole(desk, {"genre": "house", "seed": 3})
    mine = desk.project.jam[0].pattern
    r = _made(desk)
    out = guided.arrange(desk, {**r, "long": "short"})
    assert mine in [j.pattern for j in desk.project.jam]
    assert r["pattern"] in [j.pattern for j in desk.project.jam]
    assert mine not in out["patterns"]


def test_an_empty_loop_is_no_song(desk: Desk) -> None:
    r = guided.begin(desk, {"kind": "beat", "style": "trap"})
    with pytest.raises(ValueError, match="part first"):
        guided.arrange(desk, {**r, "long": "full"})


def test_a_recorded_voice_waits_for_the_verse(desk: Desk) -> None:
    r = _made(desk)
    song = desk.project
    song.rack.append(model.Instrument(name="Voice", sound="C:/x/Recordings/a.wav"))
    ch = len(song.rack) - 1
    song.pattern(r["pattern"]).roll[str(ch)] = [(0, 16, 60, 100)]
    out = guided.arrange(desk, {**r, "long": "short"})
    first = min(
        c.start for c in desk.project.clips if ch in desk.project.pattern(c.pattern).channels()
    )
    verse = next(s for s in desk.project.sections if s.name == "Verse")
    assert first == verse.start > 0 and out["form"][1] == "verse"
