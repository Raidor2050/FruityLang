"""Mix/DJ: listening to songs, the crate, layouts, tapes, and what the page may ask for."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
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
from fruitylang.studio import djbox, djlists, djlook, model, suite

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


def heard(api: TestClient, many: int) -> list[dict]:
    end = time.time() + 60
    while time.time() < end:
        rows = ask(api, "GET", "/crate")["tracks"]
        if len(rows) == many and all(r["state"] != "waiting" for r in rows):
            return rows
        time.sleep(0.1)
    raise AssertionError(rows)


def test_a_song_that_comes_back_is_known(api: TestClient, tmp_path: Path) -> None:
    here = save(tmp_path / "One.wav", beat(124, 8))
    ask(api, "POST", "/add", {"paths": [str(here)]})
    r = heard(api, 1)[0]
    kept = list((tmp_path / "home" / "DJ" / "Analysis").iterdir())
    assert {p.suffix for p in kept} >= {".json", ".wave"}
    before = {p: p.stat().st_mtime_ns for p in kept if p.suffix == ".wave"}
    ask(api, "DELETE", f"/track/{r['id']}")
    there = here.rename(tmp_path / "Another name.wav")
    ask(api, "POST", "/add", {"paths": [str(there)]})
    again = heard(api, 1)[0]
    assert again["tempo"] == r["tempo"] and again["key"] == r["key"]
    assert before == {p: p.stat().st_mtime_ns for p in before}  # not listened to again


def test_playlists(api: TestClient, tmp_path: Path) -> None:
    songs = [save(tmp_path / f"{n}.wav", beat(118 + 4 * i, 8)) for i, n in enumerate("abc")]
    ask(api, "POST", "/add", {"paths": [str(s) for s in songs]})
    ids = {r["title"]: r["id"] for r in heard(api, 3)}
    a, b, c = (ids[n] for n in "abc")
    mine = ask(api, "POST", "/lists", {"name": "Friday", "tracks": [a, b, "nope", a]})
    assert mine["tracks"] == [a, b]
    at = f"/lists/{mine['id']}"
    assert ask(api, "POST", "/lists", {"name": "friday"})["name"] == "friday 2"
    assert ask(api, "PATCH", at, {"add": [c, a]})["tracks"] == [a, b, c]
    assert ask(api, "PATCH", at, {"add": [c], "before": a})["tracks"] == [c, a, b]
    assert ask(api, "PATCH", at, {"add": [c], "before": ""})["tracks"] == [a, b, c]
    assert ask(api, "PATCH", at, {"remove": [b], "name": "Saturday"})["tracks"] == [a, c]

    text = Path(ask(api, "POST", at + "/file")["path"]).read_text(encoding="utf-8")
    assert "#PLAYLIST:Saturday" in text and str(songs[0]) in text and str(songs[1]) not in text
    assert [p.name for p in djlists.read_m3u(text)] == ["a.wav", "c.wav"]

    doc = json.loads((tmp_path / "home" / "DJ" / "playlists.json").read_text(encoding="utf-8"))
    assert [r["name"] for r in doc["lists"]] == ["Saturday", "friday 2"]
    ask(api, "DELETE", f"/track/{a}")
    assert ask(api, "GET", "/crate")["lists"][0]["tracks"] == [c]
    gone = ask(api, "DELETE", at)
    assert len(ask(api, "GET", "/crate")["tracks"]) == 2  # its songs stay
    assert ask(api, "POST", "/lists", gone)["id"] == mine["id"]
    assert ask(api, "GET", "/crate")["lists"][0]["name"] == "Saturday"


def test_the_sound_comes_in_pieces(tmp_path: Path) -> None:
    f = save(tmp_path / "x.wav", beat(120, 8))
    some = list(djlook.pieces(f))
    assert len(some) > 1
    assert b"".join(some) == djlook.sound(f).tobytes()
    (tmp_path / "bad.mp3").write_bytes(b"not music" * 100)
    with pytest.raises(ValueError, match="can't be read"):
        list(djlook.pieces(tmp_path / "bad.mp3"))


SYNC = """
const fs = require("fs"); let P, last; globalThis.sampleRate = 44100; globalThis.currentTime = 0;
globalThis.AudioWorkletProcessor = class {
  constructor() { this.port = { postMessage: (m) => { if (m.d) last = m; } }; } };
globalThis.registerProcessor = (n, c) => (globalThis.C = c);
eval(fs.readFileSync(FILE, "utf8")); P = new C(); const T = (m) => P.told(m), out = {};
const two = () => [new Float32Array(128), new Float32Array(128)];
const run = (sec) => { for (let i = 0; i < sec * 44100 / 128; i++) {
  P.process([], [two(), two()]); globalThis.currentTime += 128 / 44100; } };
const song = (bpm) => { const n = 40 * 44100, per = 60 / bpm * 44100;
  return { main: new Int16Array(n * 2), id: "s" + bpm, cue: 0, auto: 1, parts: {},
    beats: Float64Array.from({ length: Math.floor(n / per) }, (_, i) => i * per) }; };
const off = () => { const [a, b] = P.d; return b.apart(a, b.gear(a)) * 500; };
T({ k: "load", d: 0, ...song(120) }); T({ k: "load", d: 1, ...song(126) });
T({ k: "play", d: 0 }); run(1.23); T({ k: "play", d: 1 }); run(.7); out.before = off();
T({ k: "sync", d: 1, on: true }); run(.05); out.once = off(); run(3); out.later = off();
out.tempo = last.d[1].speed * 126;
T({ k: "set", d: 0, v: { pitch: 1.05 } }); run(2); out.follows = last.d[1].speed * 126;
out.still = off(); T({ k: "touch", d: 1, on: true }); run(.33); T({ k: "touch", d: 1, on: false });
run(1); out.moved = off(); out.beat = last.d[1].beatOn; out.kept = last.d[1].speed * 126;
T({ k: "sync", d: 1, on: true }); run(.05); out.again = off(); T({ k: "sync", d: 1, on: false });
T({ k: "set", d: 0, v: { pitch: 1 } }); run(1); out.after = last.d[1].speed * 126;
console.log(JSON.stringify(out));
"""


def test_sync_goes_on_the_beat_at_once_and_stays() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    text = SYNC.replace("FILE", json.dumps(str(Path(djbox.__file__).parent / "web/dj-worklet.js")))
    out = subprocess.run([node, "-e", text], capture_output=True, text=True, timeout=60, check=True)
    got = json.loads(out.stdout)
    assert abs(got["before"]) > 20
    assert max(abs(got[k]) for k in ("once", "later", "still", "again")) < 4  # ms
    assert got["tempo"] == pytest.approx(120, abs=0.02)
    assert got["follows"] == pytest.approx(126, abs=0.02)
    assert abs(got["moved"]) > 20 and not got["beat"]  # a hand moved it: only the tempo is kept
    assert got["kept"] == pytest.approx(126, abs=0.02)
    assert got["after"] == pytest.approx(126, abs=0.02)  # off, and the tempo stays


def test_what_lies_on_the_playlist_goes_onto_a_deck(api: TestClient, tmp_path: Path) -> None:
    at = tmp_path / "home" / "Samples" / "Recordings"
    at.mkdir(parents=True)
    wav = save(at / "Recording 1.wav", beat(120, 2))
    song = model.Project(
        name="Mine", tempo=120, key="A minor",
        rack=[model.Instrument(name="Recording 1", sound=str(wav), mute=True)],
        patterns=[
            model.Pattern(id="p1", name="Recording 1", bars=2, rows={"0": [100] + [0] * 31}),
            model.Pattern(id="p2", name="Empty", bars=1),
        ],
        clips=[
            model.Clip(id="a", pattern="p1", lane=0, start=4, bars=2),
            model.Clip(id="b", pattern="p1", lane=0, start=6, bars=2),
            model.Clip(id="c", pattern="p2", lane=1, start=0, bars=1),
        ],
        outside=[model.Outside(name="Loop", lane=2, start=1, bars=2, sound=str(wav))],
    )  # fmt: skip
    r = api.put("/api/v1/studio", headers=H, json=song.model_dump(mode="json"))
    assert r.status_code == 200, r.text
    rows = {t["title"]: t for t in ask(api, "GET", "/crate")["tracks"]}
    assert set(rows) == {"Recording 1", "Loop"}  # each once, and nothing that is silent
    one = rows["Recording 1"]
    assert one["state"] == "clip" and one["here"] and one["tempo"] == 120
    assert one["camelot"] == "8A" and one["artist"].startswith("Recording")
    assert rows["Loop"]["place"] < one["place"]  # as they come
    if not suite.dll():
        pytest.skip("no sound engine")

    ask(api, "POST", f"/first/{one['id']}")
    end = time.monotonic() + 90
    while (got := ask(api, "GET", f"/track/{one['id']}"))["state"] != "ready":
        assert got["state"] != "error" and time.monotonic() < end, got
        time.sleep(0.1)
    assert got["tempo"] == 120 and got["first"] == 0 and got["key"] == "A minor"
    assert got["seconds"] == pytest.approx(128, abs=0.1)  # round and round for 64 bars
    x = np.frombuffer(api.get(f"/api/v1/dj/sound/{one['id']}", headers=H).content, "<i2")
    x = x.reshape(-1, 2).astype(np.float32)
    lap = 4 * RATE
    assert np.abs(x[lap : 2 * lap]).max() > 3000
    assert np.abs(x[lap : 2 * lap] - x[2 * lap : 3 * lap]).max() < 40  # each lap is the same

    song.clips = []
    api.put("/api/v1/studio", headers=H, json=song.model_dump(mode="json"))
    left = {t["title"]: t for t in ask(api, "GET", "/crate")["tracks"]}
    assert not left["Recording 1"]["here"] and left["Loop"]["here"]


TURNS = """
let now = 0, playing = false; const performance = { now: () => now };
const DK = [0, 1].map(n => ({ n, on: false, row: {}, began: 0 })), DJ = { lead: 0 };
const TRY = {}, LS = {}, RC = { phase: "idle" }, HUM = {}, KR = {}, DR = {}, localStorage = {};
let PLAY_ASKED = 0;
const pause = () => { playing = false; }, stop = pause, squash = () => {};
const djSend = (m) => { if (m.k === "play" || m.k === "cue") DK[m.d].on = m.k === "play" && m.on; };
const $ = () => null, toast = () => {}, djSound = async () => {}, showPlay = () => {};
BLOCK
const deck = (n) => { now += 10; DK[n].on = true; DJ.rest = null; djGive(); DK[n].began = now; };
const song = () => { now += 10; PLAY_ASKED = now; };
const sounds = () => { now += 40; playing = true; djMeet(); };
const is = () => [DK[0].on, DK[1].on, playing].map(Number).join(""), out = [];
(async () => {
  song(); sounds(); deck(0); out.push(is()); deck(1); song(); sounds(); out.push(is());
  playing = false;
  for (let i = 0; i < 3; i++) { await djTopPlay(); if (i < 2) out.push(is()); }
  now += 9000; sounds(); out.push(is());                     // started by something else than Play
  playing = false; song(); deck(0); sounds(); out.push(is());  // the deck was asked for last
  RC.phase = "rec"; playing = true; deck(1); out.push(is()); RC.phase = "idle"; playing = false;
  localStorage.djBoth = "1"; song(); sounds(); deck(0); out.push(is());
  djTopStop(); out.push(is()); console.log(JSON.stringify(out));
})();
"""


def test_the_decks_and_the_playlist_take_turns() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    text = (Path(djbox.__file__).parent / "web/dj.js").read_text(encoding="utf-8")
    block = text.split("// ── the decks and the playlist")[1].split("function djEnded")[0]
    script = TURNS.replace("BLOCK", "//" + block)
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=60,
                         encoding="utf-8", check=True)  # fmt: skip
    # deck 1, deck 2, the playlist
    assert json.loads(out.stdout) == [
        "100", "001", "110", "000", "001", "100", "111", "111", "000",
    ]  # fmt: skip


def test_no_two_scripts_of_the_page_use_a_name_twice() -> None:
    """They share one page: a second function of the same name quietly replaces the first."""
    import re

    where: dict[str, str] = {}
    for f in sorted((Path(djbox.__file__).parent / "web").glob("*.js")):
        if "work" in f.stem:  # a worklet or a worker: on its own
            continue
        text = f.read_text(encoding="utf-8")
        for name in re.findall(
            r"^(?:async )?(?:function\*? |const |let |class )(\w+)", text, re.MULTILINE
        ):
            assert name not in where, f"{name} is in {where.get(name)} and {f.name}"
            where[name] = f.name


def test_parts_that_ring_out_differently_long_add_up() -> None:
    from fruitylang.studio import djbox

    long, short = np.ones((9, 2), np.float32), np.ones((6, 2), np.float32)
    got = djbox._together([("drums", long), ("drums", short), ("bass", short)])
    assert [len(x) for x in got.values()] == [9, 9]
    assert got["drums"][5, 0] == 2 and got["drums"][8, 0] == 1 and got["bass"][8, 0] == 0


SHIFTS = r"""
const fs = require("fs"), WEB = DIR, out = {}; let now = 1000; const sent = [], said = [];
const dj = fs.readFileSync(WEB + "/dj.js", "utf8"), pads = fs.readFileSync(WEB + "/dj-pads.js", "utf8");
const cut = (t, a, b) => { const i = t.indexOf(a); return t.slice(i, t.indexOf(b, i)); };
global.performance = { now: () => now };
const chosen = { toggle() {} }, $ = () => ({ classList: chosen }), toast = (t) => said.push(t);
const quietly = () => {}, djPads = () => {}, djInfo = () => {}, djCrate = () => {}, squash = () => {};
const djTurn = () => 1, djSync = (d, on) => { d.sync = on; }, dpTurnNow = () => {};
const djSend = (m) => sent.push(m), djSet = () => {}, djGet = () => .5, DV = {}, localStorage = {};
const DP = { map: new Map(), els: {}, turns: [{}, {}], relax: [], names: [] }, hold = {};
eval([
  cut(dj, "const djClamp", "/** 0: the same"), cut(dj, "function keyGap", "const tempoGap"),
  cut(dj, "const deckOf", "\n"), "var DK = [deckOf(0), deckOf(1)], DJ = { shift: false };",
  cut(dj, "const STEMS =", "/** Ctrl+Z on Mix/DJ"), cut(pads, "const hx", "\n"),
  cut(pads, "function deckSide", "Object.assign(DO"), cut(pads, "const CAN =", "const dpAll"),
  cut(pads, "Object.assign(DO", "/** Everything a control"),
  cut(pads, "function dpKnow", "const dpPlace"), cut(pads, "const nameOf", "function dpPart"),
  cut(pads, "function dpDo", "function dpTurner"), cut(pads, "function dpTold", "/** A tempo"),
  "const dpBlink = () => {}, dpNow = () => LAYOUTS[0];",
].join("\n").replace(/^const /gm, "var ") + `
const say = (s, n, v, ms = 60) => { now += ms; dpTold(s, n, v, now, 0); };
const tap = (d, n, ms) => { say(0x90 + d, n, 127, ms); say(0x90 + d, n, 0); };
for (const L of LAYOUTS) {
  DP.map.clear(); L.parts.forEach(dpKnow); const got = out[L.id] = {}; DK[0] = deckOf(0); DK[1] = deckOf(1);
  const walk = got.walk = [[], []];
  for (const d of [0, 1]) for (let i = 0; i < 6; i++) { tap(d, 0x3F, 900); tap(d, 0x3F, 100); walk[d].push(DK[d].pads); }
  tap(0, 0x3F, 900); tap(0, 0x3F, 700); got.slow = DK[0].pads;            // two slow presses
  tap(0, 0x3F, 900); tap(1, 0x3F, 60); got.both = DK[0].pads + DK[1].pads; // one on each deck
  tap(0, 0x3F, 900); tap(0, 0x54, 60); tap(0, 0x3F, 60); got.used = DK[0].pads; // Ear in between
  // an effect held while the pads go on still ends when it is let go
  DK[0].row = { camelot: "8A" }; DK[1].row = { camelot: "3B" }; DO.mode(DK[0], "fx"); sent.length = 0;
  say(0x97, 3, 127); tap(0, 0x3F, 900); tap(0, 0x3F, 60); say(0x97, 3, 0);
  got.held = [DK[0].pads, sent.filter(m => m.k === "fx").map(m => m.v.on)];
  const gap = () => keyGap(heardKey(DK[0]), heardKey(DK[1])); got.keys = [gap()];
  for (const d of [0, 1]) for (const n of [0x58, 0x60]) {
    say(0x90 + d, 0x3F, 127, 900); tap(d, n); say(0x90 + d, 0x3F, 0); got.keys.push(gap(), DK[d].semis !== 0);
    say(0x90 + d, 0x3F, 127, 900); tap(d, n); say(0x90 + d, 0x3F, 0); got.keys.push(DK[d].semis);
  }
  tap(1, 0x3F, 900); say(0x91, 0x3F, 127); tap(1, 0x60); say(0x91, 0x3F, 0); DK[0].row = { camelot: "10A" };
  say(0x91, 0x3F, 127, 900); tap(1, 0x60); say(0x91, 0x3F, 0); got.after = [gap(), DK[1].semis !== 0];
  got.beat = [DK[0].sync, DK[1].sync]; tap(0, 0x58, 900); got.beat.push(DK[0].sync); DK[0].row = DK[1].row = null;
}
console.log(JSON.stringify(out));`);
"""  # noqa: E501


def test_shift_twice_changes_the_pads_and_shift_with_sync_matches_the_keys() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    text = SHIFTS.replace("DIR", json.dumps(str(Path(djbox.__file__).parent / "web")), 1)
    run = subprocess.run([node, "-"], input=text, capture_output=True, text=True, timeout=60,
                         encoding="utf-8")  # fmt: skip
    assert run.returncode == 0, run.stderr[-1500:]
    for name, got in json.loads(run.stdout).items():
        assert got["walk"] == [["loop", "jump", "stems", "fx", "shots", "cue"]] * 2, name
        assert (got["slow"], got["both"], got["used"]) == ("cue", "cuecue", "cue"), name
        assert got["held"] == ["shots", [True, False]], name
        assert got["keys"][0] > 0 and got["keys"][1:] == [0, True, 0] * 4, name
        assert got["after"] == [0, True], name  # the other song changed: matched to that one
        assert got["beat"] == [False, False, True], name  # and Sync alone is Sync as before
