"""Mix/DJ: listening to songs, the crate, layouts, tapes, and what the page may ask for."""

from __future__ import annotations

import json
import struct
import time
import wave
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.daemon.engine import Engine
from fruitylang.daemon.server import create_app
from fruitylang.studio import djbox, djlook, model

RATE = 44100
H = {"X-Fruity-Token": "tok"}


def beat(tempo: float, bars: int, late: float = 0.0) -> np.ndarray:
    """Kick, snare and hats, with a quiet beginning and a full middle; chords in A minor."""
    step = 60 / tempo
    x = np.zeros(int((bars * 4 * step + late + 0.5) * RATE), np.float32)
    rng = np.random.default_rng(3)
    t = np.arange(int(0.2 * RATE)) / RATE
    kick = np.sin(2 * np.pi * (50 * t + 60 * (1 - np.exp(-t * 30)) / 30)) * np.exp(-t * 14)
    snare = rng.standard_normal(len(t)) * np.exp(-t * 22) * 0.5
    hat = np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t * 90) * 0.2

    def put(s: np.ndarray, at: float, loud: float) -> None:
        i = int((late + at * step) * RATE)
        x[i : i + len(s)] += (s * loud)[: len(x) - i]

    for b in range(bars * 4):
        full = 1.0 if bars // 4 <= b // 4 < bars * 3 // 4 else 0.25
        put(kick if b % 4 in (0, 2) else snare, b, full)
        put(hat, b + 0.5, full)
        if b % 4 == 0:
            n = np.arange(int(4 * step * RATE)) / RATE
            root = [57, 53, 48, 55][(b // 4) % 4]
            for note in (0, 3 if root == 57 else 4, 7):
                f = 440 * 2 ** ((root + note - 69) / 12)
                put(np.sin(2 * np.pi * f * n) * 0.1, b, 1.0)
    return np.stack([x, x], 1) / max(1.0, float(np.abs(x).max()))


def save(path: Path, x: np.ndarray) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32000).astype("<i2").tobytes())
    return path


def test_it_hears_the_tempo_the_beats_and_the_key() -> None:
    got = djlook.look((beat(126, 32, late=0.31) * 32000).astype(np.int16))
    assert got["tempo"] == pytest.approx(126, abs=0.05)
    first = got["first"] if got["even"] else got["beats"][0]
    off = (first - 0.31) % (60 / 126)
    assert min(off, 60 / 126 - off) < 0.012
    assert got["key"] in ("A minor", "C major")
    assert got["phrases"][0]["bar"] == 0
    assert all(p["kind"] in djbox.SAYS for p in got["phrases"])


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / "home"))
    monkeypatch.setattr("fruitylang.studio.service.fruity_home", lambda: tmp_path / "home")
    monkeypatch.setattr(djbox, "fruity_home", lambda: tmp_path / "home")
    fl = FakeFL()
    eng = Engine(lambda: BridgeClient(FakeTransport(fl)), fake=True)
    with TestClient(create_app(eng, "tok")) as client:
        yield client
    eng.close()


def ask(api: TestClient, how: str, path: str, body: object = None) -> dict:
    r = api.request(how, "/api/v1/dj" + path, headers=H, json=body)
    assert r.status_code == 200, r.text
    return r.json()["result"]


def test_a_song_goes_through_the_crate(api: TestClient, tmp_path: Path) -> None:
    song = save(tmp_path / "Night Bus - Glow.wav", beat(120, 16))
    (tmp_path / "notes.txt").write_text("no music")
    ask(api, "POST", "/add", {"paths": [str(tmp_path)]})
    end = time.time() + 60
    while time.time() < end:
        rows = ask(api, "GET", "/crate")["tracks"]
        if rows and rows[0]["state"] != "waiting":
            break
        time.sleep(0.2)
    assert len(rows) == 1
    r = rows[0]
    assert r["state"] == "ready", r
    assert r["tempo"] == pytest.approx(120, abs=0.05)
    assert r["cues"][0] is not None
    assert len(r["cues"]) == 8
    raw = api.get(f"/api/v1/dj/sound/{r['id']}", headers=H).content
    assert len(raw) == pytest.approx(r["seconds"] * RATE * 4, abs=RATE)
    assert len(api.get(f"/api/v1/dj/wave/{r['id']}", headers=H).content) > 1000

    cues = [{"at": 1.5, "name": "Mine"}] + [None] * 9
    new = ask(api, "PATCH", f"/track/{r['id']}", {"cues": cues, "tempo": 60.0, "down": 2})
    assert new["cues"][0]["name"] == "Mine"
    assert len(new["cues"]) == 8
    assert new["tempo"] == 60
    assert new["down"] == 2
    bad = api.patch(f"/api/v1/dj/track/{r['id']}", headers=H, json={"tempo": 9})
    assert bad.status_code == 400

    ask(api, "DELETE", f"/track/{r['id']}")
    assert ask(api, "GET", "/crate")["tracks"] == []
    assert song.exists()  # out of the crate, never off the disk


def test_only_the_crates_own_songs_can_be_read(api: TestClient) -> None:
    for path in ("/sound/nope", "/wave/..%2F..%2Fx", "/cover/nope", "/track/nope"):
        assert api.get("/api/v1/dj" + path, headers=H).status_code >= 400
    assert api.get("/api/v1/dj/crate").status_code == 401


def test_a_mix_on_tape(api: TestClient) -> None:
    ask(api, "POST", "/tape", {"do": "start", "rate": 48000})
    sound = struct.pack("<4h", 1, -1, 200, -200) * 2000
    for _ in range(3):
        r = api.post("/api/v1/dj/reel", headers=H, content=sound)
        assert r.status_code == 200, r.text
    got = ask(api, "POST", "/tape", {"do": "stop", "tracks": [[0.0, "Glow"], [71.5, "Rain"]]})
    with wave.open(got["path"]) as w:
        assert w.getframerate() == 48000
        assert w.getnframes() == 3 * len(sound) // 4
        assert w.readframes(2) == sound[:8]


def test_layouts_are_kept(api: TestClient, tmp_path: Path) -> None:
    mine = {"id": "own-1", "name": "Mine", "parts": [{"do": "play", "deck": 0, "m": 0x900B}]}
    ask(api, "PUT", "/layouts", {"chosen": "own-1", "own": [mine]})
    got = ask(api, "GET", "/crate")["layouts"]
    assert got["chosen"] == "own-1"
    assert got["own"][0]["parts"][0]["m"] == 0x900B
    kept = json.loads((tmp_path / "home" / "DJ" / "layouts.json").read_text(encoding="utf-8"))
    assert kept == got


def test_a_long_part_is_shared_out() -> None:
    p = model.Project()
    p.rack = [model.Instrument(name=f"Synth {i}", insert=1 if i < 3 else i) for i in range(12)]
    p.patterns = [model.Pattern(id="a", rows={str(i): [100] for i in range(11)})]
    p.clips = [model.Clip(id="c", pattern="a", lane=0, start=0)]
    jobs = djbox._shared({"drums": [], "rest": list(range(12))}, p)
    assert len(jobs) > 1
    assert {n for n, _ in jobs} == {"rest"}
    assert sorted(c for _, chans in jobs for c in chans) == list(range(11))  # 11 never plays
    together = next(chans for _, chans in jobs if 0 in chans)
    assert {0, 1, 2} <= set(together)  # one insert hears all of its channels


def test_a_song_that_was_split_plays_in_parts(
    api: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    x = beat(120, 8)
    ask(api, "POST", "/add", {"paths": [str(save(tmp_path / "Glow.wav", x))]})
    end = time.time() + 60
    while (r := ask(api, "GET", "/crate")["tracks"][0])["state"] == "waiting":
        assert time.time() < end
        time.sleep(0.2)
    late = np.concatenate([np.zeros((4410, 2), np.float32), x])  # the splitter puts 0.1 s in front
    files = {k: str(save(tmp_path / f"{k}.wav", late * 0.3)) for k in ("drums", "bass", "vocals")}

    class Done:
        now = {"phase": "", "id": ""}  # noqa: RUF012

        def start(self, body: dict) -> dict:
            assert Path(body["path"]).name == "Glow.wav"
            self.now = {"phase": "done", "id": "s:1"}
            return self.now

        def state(self) -> dict:
            return self.now

        def stop(self) -> None: ...

        def close(self) -> None: ...

    from fruitylang.studio import service, stems

    studio = next(o for o in __import__("gc").get_objects() if type(o) is service.Studio
                  and "Glow" in str(o.dj.rows))  # fmt: skip
    monkeypatch.setattr(studio, "splitter", Done())
    monkeypatch.setattr(stems, "read", lambda _: {"stems": files})
    ask(api, "POST", f"/split/{r['id']}", {})
    while not (row := ask(api, "GET", "/crate")["tracks"][0])["parts"]:
        assert time.time() < end
        time.sleep(0.1)
    assert row["parts"] == {"drums": "Drums", "bass": "Bass", "vocals": "Vocals"}
    whole = np.frombuffer(api.get(f"/api/v1/dj/sound/{r['id']}", headers=H).content, "<i2")
    drums = np.frombuffer(
        api.get(f"/api/v1/dj/sound/{r['id']}?part=drums", headers=H).content, "<i2"
    )
    assert len(drums) == pytest.approx(len(whole), abs=8)
    assert np.abs(drums[:80000] - whole[:80000] * 0.3).max() < 4  # nothing in front of it any more
