"""The analyzer: notes out of sound, by the quick ear and the studio ear, and onto the Playlist."""

# pyright: basic
from __future__ import annotations

import hashlib
import threading
import time
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.studio import analyzer, detect, precise
from fruitylang.studio.service import Studio

from .conftest import make_engine
from .singer import sing

RATE = detect.RATE
TUNE = [(0, 4, 57), (4, 4, 60), (8, 2, 64), (10, 2, 62), (12, 4, 60), (16, 6, 57), (22, 2, 55),
        (24, 8, 57)]  # fmt: skip


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    eng.studio.new("house", seed=5, key="A minor")
    yield eng.studio
    eng.close()
    fl.stop()


def played(notes: list[tuple[float, float, int]], long: float, rate: int = RATE) -> Any:
    """Plucked notes, each with its overtones."""
    x = np.zeros(int(long * rate), np.float32)
    for a, b, pitch in notes:
        t = np.arange(int((b - a) * rate)) / rate
        f = 440 * 2 ** ((pitch - 69) / 12)
        tone = sum(np.sin(2 * np.pi * f * h * t) / h**1.3 for h in range(1, 9) if f * h < rate / 2)
        env = np.minimum(1, t / 0.004) * np.exp(-t * 1.8) * np.minimum(1, (b - a - t) / 0.02)
        i = int(a * rate)
        x[i : i + len(t)] += (tone * env * 0.15).astype(np.float32)
    return x


def test_the_quick_ear_hears_a_tune_while_it_plays() -> None:
    tune = [(0.5 + i * 0.4, 0.5 + i * 0.4 + 0.36, p) for i, p in enumerate((57, 60, 64, 69, 64))]
    x, ear, rows = played(tune, 3.2), detect.Ear(), []
    for i in range(0, len(x), 1024):
        if ear.feed(x[i : i + 1024]):
            since, new = ear.notes()
            rows = [r for r in rows if r[0] < since - 1e-3] + new
            assert (i + 1024) / RATE - ear.now < 0.35  # that is how far behind it is
    got = [(r[2], r[0]) for r in rows if r[4] != "drums"]
    for a, _, p in tune:
        assert any(q == p and abs(at - a) < 0.06 for q, at in got), (p, a, got)
    assert len(got) <= len(tune) + 2


class Knows:
    """A stand-in for the networks that hears one note, G4, from second 6 to 7 of the sound."""

    took = 0.1

    def __init__(self) -> None:
        self.over: Any = None
        self.many = 0

    def look(self, x: Any) -> Any:
        self.many += 1
        out = np.zeros((6, precise.FRAMES, precise.KEYS), np.float32)
        a = 300 - self.over.next * precise.FPS // precise.SR
        if 0 <= a < precise.FRAMES:
            out[0, a, 67 - 21] = 0.9
        out[1, max(0, a) : max(0, a + 50), 67 - 21] = 0.9
        return out


def test_the_studio_ear_joins_its_looks() -> None:
    net = Knows()
    net.over = over = precise.Over(net)  # type: ignore[arg-type]
    x = np.full(20 * precise.SR, 0.1, np.float32)
    while over.ready(len(x)):
        over.look(x[: precise.WIN], False)
    assert net.many == 2 and over.next == 13 * precise.SR
    [row] = over.rows(14)
    assert row[2] == 67 and abs(row[0] - 6) < 0.03 and abs(row[1] - 7) < 0.05
    over.look(np.zeros(precise.WIN), False)
    assert net.many == 2  # silence is no work


def test_another_rate_keeps_the_sound() -> None:
    t = np.arange(44100) / 44100
    low = precise.rate(np.sin(2 * np.pi * 440 * t), 44100, 16000)
    want = np.sin(2 * np.pi * 440 * np.arange(16000) / 16000)
    assert len(low) == 16000 and np.abs(low - want)[200:-200].max() < 1e-3
    assert precise.picture(np.zeros(precise.WIN)).shape == (1, 9, 800, 288)
    assert precise.drum_picture(np.zeros(8 * 44100)).shape == (1, 800, 160)


def test_the_download_is_only_taken_when_it_is_the_right_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "x.zip"
    with zipfile.ZipFile(file, "w") as z:
        for name in (*precise.FILES, "ABOUT.txt"):
            z.writestr(name, name)
    data = file.read_bytes()
    monkeypatch.setattr(precise, "folder", lambda: tmp_path / "hearing" / "notes-1")
    monkeypatch.setattr(precise, "SOURCE", file.as_uri())
    monkeypatch.setattr(precise, "SIZE", len(data))
    monkeypatch.setattr(precise, "SUM", "0" * 64)
    done: list[bool] = []
    for right in (False, True):
        if right:
            monkeypatch.setattr(precise, "SUM", hashlib.sha256(data).hexdigest())
        fetch, there = precise.Fetch(), threading.Event()
        fetch.start(lambda ok, e=there: (done.append(ok), e.set()), lambda part: None)  # type: ignore[misc]
        assert there.wait(5) and (tmp_path / "hearing/notes-1/notes.onnx").is_file() == right
    monkeypatch.setattr(precise.ort, "dll", lambda: file)
    assert precise.state()["here"] and not precise.get()["busy"]
    assert done == [False, True] and not list((tmp_path / "hearing").glob("*.part"))


def test_it_remembers_only_the_last_minutes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analyzer.Heard, "MOST", 3000)
    h = analyzer.Heard()
    for i in range(5):
        h.add(np.full((1000, 2), i / 10, np.float32))
    assert (h.first, h.many) == (2000, 5000)
    assert np.allclose(h.cut(1500, 2500), [0] * 500 + [0.2] * 500, atol=1e-4)


def test_what_was_heard_goes_on_the_playlist(studio: Studio) -> None:
    had = {c.id for c in studio.project.clips}
    beat = 0.5
    rows: list[list[Any]] = [
        [2.02, 2.5, 57, 90, "melody", 0.9],
        [2.02 + beat, 3.0, 60, 90, "melody", 0.9],
        [2.02 + beat, 3.0, 61, 90, "melody", 0.45],  # not in the key, and unsure
        [2.0, 4.0, 45, 90, "bass", 0.8],
        [2.0, 2.05, 36, 110, "drums", 0.9],
        [2.5, 2.55, 38, 110, "drums", 0.9],
    ]
    out = analyzer.keep(
        studio, {"notes": rows, "tempo": 120, "bar": 0.0, "key": "A minor", "name": "Test"}
    )
    assert out["notes"] == 5
    song = studio.project
    new = [c for c in song.clips if c.id not in had]
    lanes = {c.lane for c in song.clips if c.id in had}
    assert new and not lanes & {c.lane for c in new}
    pats = [p for p in song.patterns if p.id in {c.pattern for c in new}]
    notes = sorted((n[0], n[2]) for p in pats for some in p.roll.values() for n in some)
    assert (0, 45) in notes and (0, 57) in notes and (4, 60) in notes and (4, 61) not in notes
    with pytest.raises(ValueError, match="No notes"):
        analyzer.keep(studio, {"notes": [[1, 2]]})


@pytest.mark.parametrize("touched", [False, True])
def test_a_hum_is_put_right_unless_it_was_changed(
    studio: Studio, monkeypatch: pytest.MonkeyPatch, touched: bool
) -> None:
    tempo = studio.project.tempo or 124
    s, go = 15 / tempo, threading.Event()
    data = sing(TUNE, tempo)
    ear = [[0.5 + a * s, 0.5 + (a + n) * s - 0.03, p, 90, "", 0.9] for a, n, p in TUNE]
    ear[2:4] = [[0.5 + 8 * s, 0.5 + 12 * s - 0.03, 64, 90, "", 0.9]]  # one long note, not two

    def notes_of(*_: Any, **__: Any) -> list[Any]:
        go.wait(5)
        return ear

    monkeypatch.setattr(precise, "here", lambda: True)
    monkeypatch.setattr(precise, "notes_of", notes_of)
    said: list[Any] = []
    monkeypatch.setattr(studio, "emit", said.append)
    out = studio.recorder.hum(data, 0, 40, tempo, 0.5)
    pattern = str(out["pattern"])

    def roll() -> list[tuple[int, int]]:
        pat = studio.project.pattern(pattern)
        assert pat is not None
        return [(int(n[0]), int(n[2]) % 12) for some in pat.roll.values() for n in some]

    first = roll()
    assert len(first) == 8
    if touched:
        song = studio.project.model_copy(deep=True)
        pat = song.pattern(pattern)
        assert pat is not None
        key = next(iter(pat.roll))
        pat.roll[key] = pat.roll[key][:-1]
        studio.put(song.model_dump())
    go.set()
    for t in list(threading.enumerate()):
        if t.name == "fruity-hum":
            t.join(20)
    time.sleep(0.05)
    hums = [e for e in said if e.get("event") == "hum"]
    assert roll() == (first[:-1] if touched else first[:3] + first[4:])
    assert [e["fixed"] for e in hums] == ([] if touched else [1])


def test_the_live_pass_says_what_the_studio_ear_heard(monkeypatch: pytest.MonkeyPatch) -> None:
    net = Knows()
    net.hits = lambda x: []  # type: ignore[attr-defined]

    @contextmanager
    def ready() -> Iterator[Knows]:
        yield net

    monkeypatch.setattr(precise, "here", lambda: True)
    monkeypatch.setattr(precise, "studio", ready)
    real = precise.Over

    def over(studio: Any) -> Any:
        net.over = real(studio)
        return net.over

    monkeypatch.setattr(precise, "Over", over)
    heard, said, stop = analyzer.Heard(), [], threading.Event()
    asked: list[Any] = []
    t = threading.Thread(
        target=analyzer._fine, args=(heard, lambda: True, asked, said.append, stop)
    )
    t.start()
    for _ in range(400):
        heard.add(np.full((4410, 2), 0.1, np.float32))
        time.sleep(0.005)
        if len(said) >= 2:
            break
    stop.set()
    t.join(10)
    one, two = said[:2]
    assert one["fine"] == 1 and one["to"] == two["from"]
    [note] = one["notes"] + two["notes"]
    assert note[2] == 67 and abs(note[0] - one["from"] - 6) < 0.05
