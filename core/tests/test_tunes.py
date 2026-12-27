"""Look up MIDI: finding a song's file, reading it, matching it to what plays, sending it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.daemon.engine import Engine
from fruitylang.studio import (
    edits,
    export,
    genres,
    match,
    midi,
    model,
    reference,
    scores,
    suite,
    tunes,
)

RATE = 22050


def _song(
    genre: str = "house", seed: int = 3, written: str | None = None
) -> tuple[model.Project, bytes]:
    p = edits.apply(model.Project(), genres.compose(genre, seed=seed, score=written))
    return p, export.midi(p, p.tempo or 120)


def _play(parts: list[dict[str, Any]], late: float, pace: float, up: int, t0: float) -> Any:
    """Ten seconds of the song as a recording of it might be, with a voice the file hasn't."""
    rng, n = np.random.default_rng(1), 10 * RATE
    x = np.zeros(n + 1)
    for p in parts:
        for _, _, pitch, vel, on, long in p["notes"]:
            at, long = on / pace + late - t0, min(long / pace, 2)
            if not 0 <= at < 9.9:
                continue
            t = np.arange(int(min(long, 9.95 - at) * RATE)) / RATE
            if p["part"] == "drums":
                y = rng.normal(size=len(t)) * np.exp(-t * 25) * 0.5
            else:
                f = 440 * 2 ** ((pitch + up - 69) / 12)
                y = sum(np.sin(2 * np.pi * f * h * t) / h for h in (1, 2, 3)) * np.exp(-t) * 0.3
            a = int(at * RATE)
            x[a : a + len(t)] += y * vel / 127
    voice = np.sin(np.cumsum(220 + 40 * np.sin(np.arange(n) / RATE * 3)) * 2 * np.pi / RATE)
    return x[:n] + 0.5 * voice + rng.normal(size=n) * 0.03


@pytest.mark.parametrize("genre", ["house", "trap"])  # the trap one says long parts twice
def test_a_file_is_matched_to_the_sound(genre: str) -> None:
    _, data = _song(genre, 3, scores.of(genre)[1].name)
    s = tunes.look(data)
    late, pace, up = 3.1, 1.013, -2
    when = [round(s["seconds"] * x) for x in (0.33, 0.75)]
    spots = [(t, match.features(_play(s["parts"], late, pace, up, t), RATE)) for t in when]
    got = match.align(
        match.from_midi(s["parts"], s["seconds"]), spots, match.paces_for(s["tempo"], None)
    )
    assert got["shift"] == up and got["sure"] > 0.6
    assert all(abs((v - late) * pace - m) < 0.03 for v, m in got["at"])
    other = tunes.look(_song("trance", 99)[1])
    wrong = match.align(
        match.from_midi(other["parts"], other["seconds"]), spots, match.paces_for(138, None)
    )
    assert wrong["sure"] < 0.4 < got["sure"]


def test_drums_are_drums_in_an_exported_midi() -> None:
    p, data = _song()
    parts = {x.name: x for x in midi.parse(data).parts}
    kick = next(r.name for r in p.rack if "kick" in r.name.lower())
    assert parts[kick].channel == midi.DRUM_CH and {n.pitch for n in parts[kick].notes} == {36}
    lanes = {x["name"]: x["part"] for x in tunes.look(data)["parts"]}
    assert lanes[kick] == "drums" and "bass" in lanes.values() and "melody" in lanes.values()


def test_tempo_changes_keep_their_time() -> None:
    song = midi.Song(480, 120, [], [], [(0, 120.0), (1920, 60.0)])
    corners = tunes.clock(song)
    assert tunes.seconds(corners, 16) == 2 and tunes.seconds(corners, 32) == 6
    assert tunes.steps(corners, 6) == pytest.approx(32)  # pyright: ignore
    assert tunes.main_tempo(corners, 30) == 60


def test_look_up_reads_and_sends(
    alone: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    p, data = _song()
    rows = [
        {"id": 5, "name": "Some Band - Night Drive.mid", "plays": 9, "url": "/x"},
        {"id": 6, "name": "Other Thing.mid", "plays": 900, "url": "/y"},
    ]
    monkeypatch.setattr(reference, "_get", lambda *a, **k: {"result": {"results": rows}})  # pyright: ignore
    monkeypatch.setattr(tunes, "_scores", lambda q: [])  # pyright: ignore
    asked: list[int] = []
    monkeypatch.setattr(tunes, "_fetch", lambda n: asked.append(n) or data)  # pyright: ignore
    s = alone.studio
    monkeypatch.setattr(s, "find_song", lambda q: [])  # pyright: ignore
    got = tunes.search(s, "Night Drive", "Some Band")["results"]
    assert [r["id"] for r in got] == ["b5"] and not asked  # a list fetches nothing
    song = tunes.read({**got[0], "title": "Night Drive", "artist": "Some Band"})
    assert asked == [5] and song["count"] > 100 and "data" not in song
    assert abs(song["tempo"] - (p.tempo or 0)) < 0.1
    kept = tunes.search(s, "Night Drive", "Some Band")["results"]
    assert kept[0]["from"] == "Your library" and len(kept) == 1
    if not suite.plugins():
        pytest.skip("needs FruityLang's plugins")
    s.put(model.Project().model_dump())
    out = tunes.send(s, {"id": "b5", "title": "Night Drive", "video": "abcdefghijk",
                         "at": [[10, 8], [110, 110]]})  # fmt: skip
    assert out["tempo"] == pytest.approx(song["tempo"] * 1.02, abs=0.05)  # pyright: ignore
    now = s.project
    assert now.tempo == out["tempo"] and len(now.rack) >= 5 and not out["unplaced"]
    assert any("Kick" in r.sound for r in now.rack)
    assert [x.name for x in now.lanes[:4]] == ["Drums", "Bass", "Chords", "Melody"]
    assert {c.lane for c in now.clips} == {0, 1, 2, 3}
    assert now.patterns[0].source["at"].startswith("10.000:")
    with pytest.raises(ValueError):
        tunes.look(b"<html>")


def test_only_a_file_that_is_the_song_is_shown(
    alone: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Four files go by the song's name; one of them is it. With that one gone there is none."""
    _, right = _song()
    files = {1: _song("trance", 99)[1], 2: right, 3: b"<html>", 4: _song("trap", 12)[1]}
    rows = [
        {"id": n, "name": f"Some Band - Night Drive {n}.mid", "plays": 9 - n, "url": "/x"}
        for n in files
    ]
    monkeypatch.setattr(reference, "_get", lambda *a, **k: {"result": {"results": rows}})  # pyright: ignore
    monkeypatch.setattr(tunes, "_scores", lambda q: [])  # pyright: ignore
    monkeypatch.setattr(tunes, "_fetch", lambda n: files[n])  # pyright: ignore
    s = alone.studio
    monkeypatch.setattr(s, "find_song", lambda q: [])  # pyright: ignore
    parts = tunes.look(right)["parts"]
    spots = [
        {"heard": match.keep(match.features(_play(parts, 4.0, 1.0, 3, t), RATE)), "t": t}
        for t in (40.0, 110.0)
    ]
    who = {"title": "Night Drive", "artist": "Some Band", "video": "abcdefghijk"}
    out = tunes.check(s, {**who, "spots": spots})
    assert out["found"] and out["song"]["name"].endswith("2") and out["shift"] == 3
    kept = [p.name for p in tunes.songbook.folder().rglob("*.mid")]
    assert len(kept) == 1 and "2" in kept[0]  # what was wrong isn't kept
    again = tunes.search(s, "Night Drive", "Some Band", "abcdefghijk")["checked"]
    assert again["shift"] == 3 and again["line"] == [list(x) for x in out["at"]]
    assert tunes.search(s, "Night Drive", "Some Band", "another1234")["checked"] is None
    Path(again["path"]).unlink()
    del rows[1]
    assert tunes.search(s, "Night Drive", "Some Band", "abcdefghijk")["checked"] is None
    out = tunes.check(s, {**who, "spots": spots})
    assert out == {"found": False, "tried": 2}


def test_another_key_is_the_same_tune(alone: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every note but the drums moves by the same step, now and when the key is changed later."""
    if not suite.plugins():
        pytest.skip("needs FruityLang's plugins")
    _, data = _song()
    monkeypatch.setattr(tunes, "_fetch", lambda n: data)  # pyright: ignore
    s = alone.studio

    def notes(shift: int, parts: list[str] | None = None) -> dict[str, list[tuple[float, int]]]:
        s.put(model.Project().model_dump())
        tunes.read({"id": "b5", "name": "Night Drive"})
        tunes.send(s, {"id": "b5", "title": "Night Drive", "shift": shift, "parts": parts})
        return _heard(s.project)

    plain, up = notes(0), notes(5)
    assert set(plain) == set(up) == {"Drums", "Bass", "Chords", "Melody"}
    for lane, was in plain.items():
        by = 0 if lane == "Drums" else 5
        assert [(t, n + by) for t, n in was] == up[lane]
    first = s.project.key
    for _ in range(3):
        s.change_key("+1")
    for lane, was in _heard(s.project).items():
        by = 0 if lane == "Drums" else 3
        assert [(t, n - by) for t, n in was] == up[lane]
    s.change_key("original")
    assert _heard(s.project) == up and s.project.key == first
    assert set(notes(0, ["bass", "melody"])) == {"Bass", "Melody"}


def _heard(p: model.Project) -> dict[str, list[tuple[float, int]]]:
    pats = {x.id: x for x in p.patterns}
    out: dict[str, list[tuple[float, int]]] = {}
    for c in p.clips:
        for ch, row in pats[c.pattern].roll.items():
            out.setdefault(p.lanes[c.lane].name, []).extend(
                (round(c.start * 16 + n[0], 2) + int(ch) * 1000, int(n[2])) for n in row
            )
        if pats[c.pattern].rows and not pats[c.pattern].roll:
            out.setdefault(p.lanes[c.lane].name, [])
    return {k: sorted(v) for k, v in out.items()}


def test_free_scores_are_read_from_mutopias_page(monkeypatch: pytest.MonkeyPatch) -> None:
    at = "https://www.mutopiaproject.org/ftp/BeethovenLv/WoO59/fur_Elise_WoO59/fur_Elise_WoO59.mid"
    page = f"""<table class="outer-table"><tr><td><table class="table-bordered result-table"><tr>
    <td>F&uuml;r Elise</td><td>by L. V. Beethoven (1770-1827)</td><td>WoO 59</td></tr><tr>
    <td><a href="../legal.html#publicdomain">Public Domain</a></td>
    <td><a href="{at}">.mid file</a></td></tr></table>"""
    monkeypatch.setattr(reference, "text", lambda *a, **k: page)  # pyright: ignore
    row = tunes._scores("fur elise")[0]  # pyright: ignore[reportPrivateUsage]
    assert row["name"] == "L. V. Beethoven - Für Elise" and row["free"] == "Public Domain"
    assert row["url"] == at and tunes.near(row["name"], "Für Elise", "Beethoven") > 0.6
    with pytest.raises(ValueError, match="Mutopia"):
        tunes.read({"id": "m1", "url": "https://example.com/ftp/x.mid", "name": "x"})
