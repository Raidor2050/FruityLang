"""The rolling subs, talking basses, the orchestra and the film sounds: what they promise is there,
and Create finds them when they are asked for."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from fruitylang.studio import catalog, create, model, suite, voices, writes
from fruitylang.studio.here import Here

NEW = {"nightfreight", "jawbreaker", "orchard", "thirdact"}
RATE = 44100


@pytest.fixture(scope="module")
def here() -> Here:
    if suite.dll() is None:
        pytest.skip("the sound engine isn't built")
    return Here()


def play(here: Here, name: str, key: int, beats: float = 8.0, tempo: float = 120.0) -> Any:
    song = model.Project(tempo=tempo)
    song.rack.append(model.Instrument(name="It", sound=str(catalog.sound(name)), insert=1))
    song.patterns.append(model.Pattern(id="p", bars=4, roll={"0": [(0, beats * 4, key, 100)]}))
    song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=4))
    return here.render(song, tempo, RATE)


def cents_off(x: Any, key: int) -> float:
    """How far it is from the note: the middle of all players round its strongest low overtone."""
    y = x.sum(axis=1) * np.hanning(len(x))
    size = 1 << 19
    power = np.abs(np.fft.rfft(y, size)) ** 2
    hz, out = 440 * 2 ** ((key - 69) / 12), []
    for k in (1, 2, 3):
        at = np.arange(int(k * hz * 0.965 * size / RATE), int(k * hz * 1.035 * size / RATE))
        cents = 1200 * np.log2(at * RATE / size / (k * hz))
        out.append((float(power[at].sum()), float((cents * power[at]).sum() / power[at].sum())))
    return max(out)[1]


def test_all_there() -> None:
    got = {p["id"]: p for p in suite.plugins()}
    if not got:
        pytest.skip("the sound engine isn't built")
    assert set(got) >= NEW
    assert sum(len(got[i]["presets"]) for i in NEW) >= 190
    known = voices.heard()
    for i in NEW:
        for s in got[i]["presets"]:
            assert s["group"] == "Drums" or f"{got[i]['name']}: {s['name']}" in known
            assert s["group"] in voices.PART_OF or s["group"] in ("Drums",), s["group"]


def test_one_held_key_rolls(here: Here) -> None:
    """A roll plays its own sixteenths from one long note, and leaves the kick its place."""
    x = np.abs(play(here, "Night Freight: Night Freight", 33)).max(axis=1)
    step = RATE // 8  # a sixteenth at 120
    loud = np.array([x[i * step : (i + 1) * step].max() for i in range(8, 40)])
    rises = np.sum(np.diff(x[step * 8 : step * 40 : 200] > 0.35 * loud.max()) != 0)
    assert rises >= 12 and x[int(4.8 * RATE) : 5 * RATE].max() < 0.2 * loud.max()


@pytest.mark.parametrize("name", ["Night Freight: Bedrock", "Sub Bass: Engine Room Floor"])
def test_the_sub_is_in_the_middle(here: Here, name: str) -> None:
    x = play(here, name, 33)[RATE : 4 * RATE]
    mid, side = (np.abs(np.fft.rfft(v)) ** 2 for v in (x[:, 0] + x[:, 1], x[:, 0] - x[:, 1]))
    low = int(90 * len(x) / RATE)
    assert side[:low].sum() < 0.01 * mid[:low].sum()  # it stays put on a club's subwoofers
    assert mid[:low].sum() > 0.3 * mid.sum()


@pytest.mark.parametrize(
    ("name", "key"),
    [("First Violins", 69), ("Cello Section", 48), ("French Horns", 53), ("Tuba", 41),
     ("Trombones", 50), ("Flute", 74), ("Oboe", 72), ("Clarinet", 65), ("Trumpet Section", 65)],
)  # fmt: skip
def test_the_orchestra_is_in_tune(here: Here, name: str, key: int) -> None:
    x = play(here, f"Orchard: {name}", key, 6)[int(0.8 * RATE) : int(2.8 * RATE)]
    assert abs(cents_off(x, key)) < 10


def test_a_climb_stops_dead(here: Here) -> None:
    """Four bars up, and then nothing, so the drop has room."""
    x = np.abs(play(here, "Third Act: Four Bar Climb", 60, 16)).max(axis=1)
    top = x[7 * RATE : 8 * RATE].max()
    assert top > 3 * x[RATE : 2 * RATE].max() and x[int(8.6 * RATE) : 9 * RATE].max() < 0.2 * top


SAID = [
    ("add a braam", "braam", "Third Act"),
    ("add an orchestra", "orchestra", "Orchard"),
    ("give me war drums", "wardrums", "Third Act"),
    ("add timpani", "wardrums", "Orchard"),
    ("add a growl bass", "bass", "Jawbreaker"),
    ("add a wobble bass", "bass", "Jawbreaker"),
    ("make a rolling sub bass", "sub", "Night Freight"),
    ("add pizzicato strings", "strings", "Orchard"),
    ("add a clarinet melody", "winds", "Orchard"),
    ("add a tuba", "brass", "Orchard"),
]


@pytest.mark.parametrize(("said", "part", "plugin"), SAID)
def test_create_finds_them(said: str, part: str, plugin: str) -> None:
    c = create.parse(said)
    assert (c.do, c.part) == ("add", part)
    if suite.plugins():
        assert voices.pick(part, list(c.hints), create.HINTS).startswith(plugin + ": ")


def test_by_name() -> None:
    if not suite.plugins():
        pytest.skip("the sound engine isn't built")
    for said, full in {
        "use the city folds": "Third Act: The City Folds",
        "load say it again from jawbreaker": "Jawbreaker: Say It Again",
        "use night freight for the bass": "Night Freight: Night Freight",
    }.items():
        assert (voices.find(said) or ("",))[0] == full
    for said in ("add a rolling sub bass", "add a sub bass"):  # any, not the plugin of that name
        assert voices.find(said) is None
    assert (voices.find("something rolling from sub bass") or ("",))[0].startswith("Sub Bass: ")


def test_what_is_written_for_them() -> None:
    import random

    from fruitylang.studio import genres

    genre = genres.BY_ID["techno"]
    prog, _, _ = writes.progression("dark", 9, "minor", True, genre, random.Random(1))
    plan = writes.Plan(genre, 9, "minor", prog, "", True)
    held = writes.tune("bass", plan, random.Random(2))
    assert [n[0] for n in held] == [16.0 * b for b in range(len(prog))] and all(
        n[1] > 15 for n in held
    )
    drums = writes.tune("wardrums", plan, random.Random(2))
    assert {n[2] % 12 for n in drums} == {9} and len(drums) > 12
    assert writes.tune("braam", plan, random.Random(2))[0][2] % 12 == 9
