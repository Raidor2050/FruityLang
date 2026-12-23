"""MIDI controllers: the page's sums, links that are kept, and levels under a hand."""

# ruff: noqa: E501

from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.studio import model, suite
from fruitylang.studio.here import Here

H = {"X-Fruity-Token": "tok"}
MAP = Path(suite.__file__).with_name("web") / "midi-map.js"
RATE = 48000


@pytest.fixture
def client() -> Iterator[TestClient]:
    fl = FakeFL()
    eng = Engine(lambda: BridgeClient(FakeTransport(fl)), fake=True)
    with TestClient(create_app(eng, "tok")) as c:
        yield c
    eng.close()


def page(code: str) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    text = f"const m = require({json.dumps(str(MAP))}); console.log(JSON.stringify({code}));"
    out = subprocess.run([node, "-e", text], capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize(
    ("sent", "how"),
    [
        ([1, 1, 1], "twos"), ([127, 127, 126, 127, 127], "twos"), ([1, 1, 2, 127, 127], "twos"),
        ([65, 65, 65], "offset"), ([63, 63, 62, 63, 63], "offset"), ([1, 1, 1, 65, 65], "sign"),
        ([1, 2, 3, 4], "abs"), ([126, 125, 124, 122], "abs"), ([64, 65, 66, 68], "abs"),
        ([0, 127, 0, 127], ""), ([5], ""),
    ],
)  # fmt: skip
def test_endless_knobs_are_told_from_plain_ones(sent: list[int], how: str) -> None:
    assert page(f"m.mlGuess({sent})") == how


def test_a_knob_takes_over_without_a_leap() -> None:
    code = """(() => { const out = {};
      for (const how of ["scale", "pickup", "jump"]) { const r = {}; let v = .8, leap = 0, moved = 0;
        for (let i = 10; i <= 127; i++) { const g = m.mlTake(r, i / 127, v, how); if (g === null) continue; leap = Math.max(leap, Math.abs(g - v)); moved ||= i; v = g; }
        out[how] = [leap, moved, v]; } return out; })()"""
    got = page(code)
    assert got["scale"][0] < 0.03 and got["scale"][1] <= 12 and got["scale"][2] == 1
    assert got["pickup"][0] < 0.03 and got["pickup"][1] > 95 and got["pickup"][2] == 1
    assert got["jump"][0] > 0.6


def test_shapes_go_both_ways() -> None:
    code = """[{}, {lo: 1, hi: 0}, {lo: .2, hi: .7, curve: .6}, {curve: -.8}]
      .flatMap(l => [0, .25, .6, 1].map(x => Math.abs(m.mlBack(m.mlShape(x, l), l) - x)))"""
    assert max(page(code)) < 1e-9


@pytest.mark.parametrize(
    ("name", "known"),
    [
        ("2- MPK mini 3", "Akai MPK mini"), ("MIDI Mix", "Akai MIDImix"), ("X-TOUCH MINI", "Behringer X-Touch Mini"),
        ("nanoKONTROL2", "Korg nanoKONTROL2"), ("Launchkey Mini MK3", "Novation Launchkey"),
        ("Minilab3 MIDI", "Arturia MiniLab 3"), ("Minilab3 MCU", "Mackie Control"), ("LCXL3 1 MIDI Out", "Novation Launch Control XL"),
        ("Some other keys", None),
    ],
)  # fmt: skip
def test_controllers_are_known_by_name(name: str, known: str | None) -> None:
    assert page(f"(m.mlKnow(m.mlDevName({json.dumps(name)})) || {{name: null}}).name") == known


def test_no_control_is_listed_twice() -> None:
    code = "m.ML_KNOWN.map(k => [k.lay.length, new Set(k.lay.map(c => [c.kind, c.ch, c.n].join())).size])"
    assert all(a == b for a, b in page(code))


def test_movement_becomes_few_points_and_keeps_the_rest_of_a_clip() -> None:
    line = page("m.mlThin(Array.from({length: 90}, (_, i) => [i / 10, i < 45 ? i / 45 : 1]))")
    assert len(line) <= 4 and line[0] == [0, 0] and line[-1][1] == 1
    into = page("m.mlInto([[0, 0, 0], [16, 1, 0]], [[4, .9], [8, .1]])")
    assert [p[0] for p in into] == sorted(p[0] for p in into)
    assert into[0] == [0, 0, 0] and into[-1] == [16, 1, 0] and abs(into[1][1] - 0.25) < 0.01


def test_links_are_kept_for_every_song_and_for_one(client: TestClient) -> None:
    link = {"id": "l1", "dev": "MPK mini 3", "kind": "cc", "ch": 0, "n": 70, "to": "mix:1:volume"}
    r = client.put(
        "/api/v1/controllers",
        headers=H,
        json={"links": [link], "devices": {"MPK mini 3": {"auto": False, "take": "pickup"}}},
    )
    assert r.status_code == 200, r.text
    got = client.get("/api/v1/controllers", headers=H).json()["result"]
    assert got["links"][0]["to"] == "mix:1:volume" and got["devices"]["MPK mini 3"]["auto"] is False
    bad = client.put("/api/v1/controllers", headers=H, json={"links": [{**link, "n": 400}]})
    assert bad.status_code >= 400
    song = client.get("/api/v1/studio", headers=H).json()["result"]
    song["links"] = [{**link, "to": "knob:ch:0:cutoff", "lo": 0.9, "hi": 0.1}]
    assert client.put("/api/v1/studio", headers=H, json=song).status_code == 200
    kept = client.get("/api/v1/studio", headers=H).json()["result"]["links"]
    assert kept[0]["to"] == "knob:ch:0:cutoff" and kept[0]["lo"] == 0.9


# ── heard at once ───────────────────────────────────────────────────────────
engine = pytest.mark.skipif(suite.dll() is None, reason="the sound engine isn't built")


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[tuple[Here, model.Project]]:
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    path = tmp_path / "one.wav"
    soundfile.write(path, np.full(RATE * 8, 0.25, np.float32), RATE, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    song = model.Project(
        tempo=120,
        rack=[model.Instrument(name="A", sound=str(path), volume=0.78, insert=1)],
        patterns=[model.Pattern(id="p", name="P", bars=4, rows={"0": [127] + [0] * 63})],
        clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=4)],
    )
    here = Here()
    suite.dll().lang_rate(float(RATE))
    yield here, song
    here.stop()
    here.rest()
    suite.dll().lang_rate(0.0)


def render(n: int) -> Any:
    left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
    f = ctypes.POINTER(ctypes.c_float)
    suite.dll().lang_render(left.ctypes.data_as(f), right.ctypes.data_as(f), n)
    return left


def loud(x: Any) -> float:
    return float(np.abs(x[-512:]).mean())


@engine
def test_a_fader_is_heard_while_it_moves(rig: tuple[Here, model.Project]) -> None:
    here, song = rig
    here.load(song)
    here.song(song, None, None, False, 120)
    here.play(0)
    full = loud(render(9600))
    assert full > 0.05
    here.level("mix", 1, "volume", 0.0)
    assert loud(render(9600)) < full * 0.01
    here.level("mix", 1, "volume", 0.8)
    assert abs(loud(render(9600)) - full) < full * 0.05
    here.level("ch", 0, "pan", 1.0)
    assert loud(render(9600)) < full * 0.05
    here.level("mix", 99, "volume", 0.5)  # not there: nothing happens
    here.level("ch", 0, "colour", 0.5)


@engine
def test_a_hand_beats_the_automation_until_the_song_stops(rig: tuple[Here, model.Project]) -> None:
    here, song = rig
    song.automation = [
        model.Automation(
            id="a", target=model.Target(on="mixer", index=1, param="volume"),
            points=[(0, 0.8, 0), (16, 0.8, 0)],
        )
    ]  # fmt: skip
    here.load(song)
    here.song(song, None, None, False, 120)
    here.play(0)
    full = loud(render(9600))
    here.level("mix", 1, "volume", 0.0)
    assert loud(render(9600)) < full * 0.01
    here.load(song)  # another edit is saved while the hand is on it
    assert loud(render(9600)) < full * 0.05
    here.stop()
    render(9600)
    here.play(0)
    assert abs(loud(render(9600)) - full) < full * 0.05


@engine
def test_a_knob_of_an_instrument_can_be_automated() -> None:
    plugins = suite.plugins()
    i = next(
        n for n, p in enumerate(plugins) if p["kind"] == "instrument" and p["id"] != "beatmaker"
    )
    p = plugins[i]
    ids = [k["id"] for k in p["params"]]
    volume = ids.index("volume")
    safe = p["name"]
    s = p["presets"][0]
    song = model.Project(
        tempo=120,
        rack=[
            model.Instrument(
                name="S", sound=f"C:\\x\\{safe}\\{safe}\\{s['group']}\\{s['name']}.fst"
            )
        ],
        patterns=[model.Pattern(id="p", name="P", bars=4, roll={"0": [(0, 64, 60, 110)]})],
        clips=[model.Clip(id="c", pattern="p", lane=0, start=0, bars=4)],
    )
    here = Here()
    suite.dll().lang_rate(float(RATE))
    try:
        if suite.what(song.rack[0].sound) is None:
            pytest.skip("this plugin's sound goes by another path")

        def level(value: float) -> float:
            song.automation = [
                model.Automation(
                    id="a", target=model.Target(on="channel", index=0, param=volume),
                    points=[(0, value, 0), (16, value, 0)],
                )
            ]  # fmt: skip
            here.load(song)
            here.song(song, None, None, False, 120)
            here.play(0)
            out = float(np.abs(render(48000)[24000:]).mean())
            here.cut()
            return out

        assert level(0.0) < level(0.9) * 0.2
    finally:
        here.stop()
        here.rest()
        suite.dll().lang_rate(0.0)
