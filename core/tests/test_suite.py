"""FruityLang's own plugins and playing without FL Studio."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from fruitylang.flp import build as B
from fruitylang.flp import events as E
from fruitylang.flp import facts as F
from fruitylang.studio import catalog, edits, here, model, suite

np = pytest.importorskip("numpy")
needs_dll = pytest.mark.skipif(suite.dll() is None, reason="the plugins aren't built here")


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(suite, "searched", lambda: False)  # never FL's real list of folders
    suite._index.cache_clear()  # pyright: ignore[reportPrivateUsage]
    return tmp_path


def song(*sounds: str) -> model.Project:
    p = model.Project(tempo=120, name="Suite test")
    p.patterns = [
        model.Pattern(id="p1", bars=1, roll={"0": [(0, 4, 60, 100), (8, 4, 64, 100)]}),
        model.Pattern(id="p2", bars=2, rows={"1": [100, 0, 0, 0] * 8}),
    ]
    p.clips = [
        model.Clip(id="c1", pattern="p1", lane=0, start=0, bars=2),
        model.Clip(id="c2", pattern="p2", lane=1, start=1, bars=1, offset=1),
    ]
    p.rack = [
        model.Instrument(name=Path(s).stem, sound=s, insert=i + 1) for i, s in enumerate(sounds)
    ]
    return p


def test_events_repeat_and_cut() -> None:
    p = song("a.wav", "b.wav")
    got, beats = here.events(p)
    assert beats == 8
    assert [e[0] for e in got if e[2] == 0] == [0, 2, 4, 6]
    assert [e[0] for e in got if e[2] == 1] == [4, 5, 6, 7]
    p.lanes[1].mute = True
    assert {e[2] for e in here.events(p)[0]} == {0}
    assert here.events(p, "p2")[1] == 8


def test_the_fader_is_like_fls() -> None:
    assert here.gain(0.8) == pytest.approx(1)
    assert 1.8 < here.gain(1.0) < 2.0
    assert here.gain(0) == 0


@needs_dll
def test_every_plugin_has_what_the_page_needs() -> None:
    all_ = suite.plugins()
    assert len(all_) >= 22
    assert len({p["name"] for p in all_}) == len(all_)
    for p in all_:
        assert len(p["look"].split()) == 3 and p["line"] and len(p["presets"]) >= 9
        ids = [k["id"] for k in p["params"]]
        assert ids[0] == "preset" and len(set(ids)) == len(ids)
        names = [(s["group"], s["name"]) for s in p["presets"]]
        assert len(set(names)) == len(names)
        for s in p["presets"]:
            assert set(s["v"]) <= set(ids) and all(0 <= v <= 1 for v in s["v"].values())
    genres = {p["genre"] for p in all_ if p["genre"]}
    assert {"Trap", "House", "Techno", "Amapiano"} <= genres


@needs_dll
def test_the_picker_has_the_outline_of_nearly_every_sound() -> None:
    """waves.json is drawn again after presets change (tools/draw_waves.py). Until then the page
    draws a missing one itself, but what is there has to be readable."""
    ok = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
    drawn = 0
    for p in suite.plugins():
        assert all(len(t) == 100 and set(t) <= ok for t in p["waves"].values()), p["id"]
        drawn += sum(s["name"] in p["waves"] for s in p["presets"])
    assert drawn > 0.6 * sum(len(p["presets"]) for p in suite.plugins())


PICKER = """
const at = (p) => (p.at = new Map(p.params.map((k, n) => [k.id, n])), p);
const list = JSON.parse(require("fs").readFileSync(0, "utf8")).map(at);
const out = { read: [], sift: [] }, some = [0, .2, .5, .9, 1];
for (const p of list) for (const k of p.params.slice(1)) {
  const many = k.list ? k.list.split(",").length - 1 : 0;
  for (const n of many ? Array.from({ length: many + 1 }, (_, i) => i / many) : some) {
    const t = lyText(k, n), v = lyRead(k, t, t);
    if (v === null || lyText(k, v) !== t) out.read.push(`${p.id} ${k.id} ${t}`);
  }
}
for (const p of list) {
  p.presets.forEach((s, n) => {
    const w = lyCalm(p, n);
    if (![...w.peak, ...w.full].every(x => x >= 0 && x <= 1)) out.sift.push(p.id + s.name);
  });
  for (const [a, b] of [["Bright", "Dark"], ["Soft", "Hard"], ["Short", "Long"]])
    if (p.presets.some((_, n) => lyFits(p, n, a) && lyFits(p, n, b))) out.sift.push(p.id + a);
}
const hz = { kind: "exp", unit: "Hz", lo: 20, hi: 20000 };
out.typed = [["2k", "500 Hz"], ["3", "1.20 kHz"], ["500", "1.20 kHz"]].map(
  ([a, b]) => lyText(hz, lyRead(hz, a, b)));
out.none = lyRead(hz, "loud");
console.log(JSON.stringify(out));
"""


@needs_dll
def test_a_knobs_value_can_be_typed_and_sounds_can_be_sifted() -> None:
    """The page's own code (web/suite.js), run in node."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    js = (Path(suite.__file__).parent / "web" / "suite.js").read_text(encoding="utf-8")
    code = "const LY = {};\n" + "".join(
        js[js.index(a) : js.index(b)]
        for a, b in (("const lyBase", "// ── what it is made for"), ("const LY_ABC", "/** Its col"))
    )
    out = subprocess.run(
        [node, "-e", code + PICKER], input=json.dumps(suite.plugins()),
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )  # fmt: skip
    assert out.returncode == 0, out.stderr[-2000:]
    got = json.loads(out.stdout)
    assert got["read"] == [] and got["sift"] == []
    assert got["typed"] == ["2.00 kHz", "3.00 kHz", "500 Hz"] and got["none"] is None


@needs_dll
def test_a_preset_file_says_which_plugin_and_how_it_is_set() -> None:
    p = suite.plugins()[1]
    knob = p["params"][2]["id"]
    f = E.parse(suite.fst(1, 3, {knob: 0.25}))
    state = next(e.data for e in f.events if e.id == 213)
    assert suite.class_id(1) in state and suite.vst_file(p).name.encode() in state
    assert suite.read_state(state) == (1, 3, {knob: 0.25})
    assert suite.what(suite.preset_file(p, 3)) == (1, 3)
    assert suite.what("D:/elsewhere/" + "/".join(suite.preset_file(p, 3).parts[-3:])) == (1, 3)
    assert suite.what("D:/x/kick.wav") is None


@needs_dll
@pytest.mark.skipif(sys.platform != "win32", reason="VST3 plugins are for Windows")
def test_install_writes_numbered_copies_once(home: Path) -> None:
    fl = home / "fl"
    assert suite.install(fl) > 400
    assert suite.install(fl) == 0
    one = suite.vst_file(suite.plugins()[5]).read_bytes()
    assert b"LANGPICK:05" in one and one[:2] == b"MZ"
    cards = list((fl / "Presets" / "Plugin database" / "Installed").rglob("*/VST3/*.nfo"))
    assert len(cards) == len(suite.plugins())
    text = next(c for c in cards if c.stem == "Halo").read_text()
    assert "ps_file_type_0=1" in text and "ps_file_plugclass_0=7" in text
    assert "ps_file_category_0=Effect|Reverb" in text and "ps_file_size_0=" in text
    checked = (fl / "Presets" / "Plugin database" / "Installed" / "VerifiedIDs.nfo").read_text()
    assert checked.count("VST3:64:{69757246") == len(suite.plugins())
    assert "=Effects\\VST3\\Halo.NFO" in checked


@needs_dll
def test_fls_own_checked_list_keeps_its_other_plugins(home: Path) -> None:
    db = home / "fl" / "Presets" / "Plugin database" / "Installed"
    db.mkdir(parents=True)
    other = "VST3:64:{ABCDEF00-0000-0000-0000-000000000001}=Effects\\VST3\\Someone Else.NFO"
    (db / "VerifiedIDs.nfo").write_text(other + "\r\n" + f"VST3:64:{suite.guid(0)}=old.NFO\r\n")
    text = suite.checked(db)
    assert text.startswith(other + "\r\n")
    assert text.count(suite.guid(0)) == 1 and "old.NFO" not in text


def test_a_card_says_what_fls_own_scan_says() -> None:
    lib = suite.card(0)
    for line in (
        "ps_file_plugclass_0=8",
        "ps_file_type_0=2",
        "ps_file_category_0=Instrument|Synth",
    ):
        assert line in lib
    assert suite.guid(0) == "{69757246-7974-614C-6E67-565354330001}"


@needs_dll
def test_the_catalog_has_them_and_a_pick_lands_in_the_rack() -> None:
    items = catalog.items(refresh=True)
    lib = [i for i in items if i.plugin == "The LangLibrary"]
    assert len(lib) > 100
    p = model.Project()
    hit = catalog.search("LangLibrary Heavenly Grand", "instrument", 1)[0]
    edits.apply(p, [])
    p = edits.apply(p, [{"do": "instrument", "sound": hit["path"], "knobs": {"m1": 0.9}}])
    assert p.rack[0].name == "Heavenly Grand" and p.rack[0].knobs == {"m1": 0.9}
    p = edits.apply(p, [{"do": "instrument", "index": 0, "sound": "Trapdoor"}])
    assert p.rack[0].knobs == {} and suite.what(p.rack[0].sound) == (1, 0)
    p = edits.apply(p, [{"do": "effect", "insert": 1, "effect": "Halo"}])
    fx = p.mixer["1"].effects["0"]
    assert fx is not None and fx.name == "Halo"


@needs_dll
def test_knobs_go_to_fl_without_opening_the_song_again() -> None:
    p = suite.plugins()[0]
    a, b = str(suite.preset_file(p, 0)), str(suite.preset_file(p, 7))
    ids = [k["id"] for k in p["params"]]
    calls = suite.moves(2, -1, (a, {"m1": 0.2}), (a, {"m1": 0.8}))
    assert calls == [
        ("plugin.set", {"index": 2, "slot": -1, "param": ids.index("m1"), "value": 0.8})
    ]
    calls = suite.moves(2, -1, (a, {}), (b, {"m2": 0.5}))
    assert calls is not None and [c[1]["param"] for c in calls] == [0, ids.index("m2")]
    assert suite.moves(2, -1, (a, {}), (str(suite.preset_file(suite.plugins()[1])), {})) is None
    assert suite.moves(2, -1, ("kick.wav", {}), ("kick.wav", {})) == []


@needs_dll
def test_a_song_sounds_without_fl() -> None:
    suite.install(None)
    lib = suite.plugins()[0]
    drum = next(n for n, s in enumerate(lib["presets"]) if s["group"] == "Drums")
    p = song(str(suite.preset_file(lib, 0)), str(suite.preset_file(lib, drum)))
    halo = next(i for i, x in enumerate(suite.plugins()) if x["id"] == "halo")
    p.mixer = {
        "1": model.Strip(
            effects={
                "0": model.Effect(name="Halo", preset=str(suite.preset_file(suite.plugins()[halo])))
            }
        )
    }
    h = here.Here()
    out: Any = h.render(p, 120.0)
    loud = float(np.sqrt((out[: 44100 * 4] ** 2).mean()))
    assert 0.005 < loud < 0.5 and float(np.abs(out).max()) <= 1.0
    assert float(np.abs(out[-4410:]).max()) < 0.2
    p.rack[0].insert, p.mixer["1"].mute = 1, True
    quiet: Any = h.render(p, 120.0)
    assert float(np.abs(quiet[: 44100 // 2]).max()) < 1e-4  # only the muted channel plays there
    h.rest()


@needs_dll
def test_one_of_fls_synths_gets_a_stand_in() -> None:
    h = here.Here()
    lib = suite.plugins()[0]
    for name, group in (("Sub bass", "808"), ("Choir pad", "Pads"), ("Grand", "Pianos")):
        near = h.like(name, "x.fst")
        assert near and lib["presets"][near[1]]["group"] == group
    assert not h.plays(model.Instrument(name="Lead", sound="C:/FL/Sytrus.fst"))
    assert h.plays(model.Instrument(name="Kick", sound="C:/kick.wav"))


@needs_dll
def test_what_fl_saved_comes_back() -> None:
    state = suite.wrapped(2, suite.state_text(2, 4, {"m3": 0.4}))
    events = [E.word(B.CHANNEL, 0), E.byte(B.CHAN_TYPE, 2), E.Event(B.STATE, state)]
    got = F._channel(events)  # pyright: ignore[reportPrivateUsage]
    assert got["state"][:2] == [2, 4] and got["state"][2] == pytest.approx({"m3": 0.4})
    assert Path(suite.sound_of(got["state"])).name.endswith(".fst")


def _render(i: int, preset: int, keys: list[int], seconds: float = 0.6) -> Any:
    import ctypes

    d, rate = suite.dll(), 48000
    u = d.lang_new(i, float(rate))
    try:
        d.lang_preset(u, preset)
        for k in keys:
            d.lang_note(u, k, 0.9)
        n = int(rate * seconds)
        left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
        f = ctypes.POINTER(ctypes.c_float)
        c = ctypes  # the app never calls lang_run, so it has no shape: each argument says its own
        at, tempo = (left.ctypes.data_as(f), right.ctypes.data_as(f)), c.c_double(120)
        d.lang_run(c.c_void_p(u), *at, c.c_int(n), tempo, c.c_double(0), c.c_int(1))
        return np.stack([left, right])
    finally:
        d.lang_free(u)


@needs_dll
def test_beatmaker_plays_a_kick_and_a_bass() -> None:
    i, p = next((n, p) for n, p in enumerate(suite.plugins()) if p["id"] == "beatmaker")
    assert p["kind"] == "instrument" and p["tag"] == "Instrument|Drum" and len(p["presets"]) >= 30
    kick = _render(i, 0, [36])
    assert np.isfinite(kick).all() and 0.05 < np.abs(kick).max() <= 1
    bass = _render(i, 0, [57])[0, 4800:]  # C4 and up: the bass, two octaves down (A1, 55 Hz)
    assert np.abs(bass).max() > 0.02
    spectrum = np.abs(np.fft.rfft(bass * np.hanning(len(bass))))
    assert abs(np.fft.rfftfreq(len(bass), 1 / 48000)[spectrum.argmax()] - 55) < 4
    hat, kick_only = _render(i, 0, [42]), kick
    assert not np.allclose(hat, kick_only)  # every pad its own drum


@needs_dll
def test_beatmaker_is_installed_like_the_others(home: Path) -> None:
    i = next(n for n, p in enumerate(suite.plugins()) if p["id"] == "beatmaker")
    assert suite.class_id(i)[-1] == i + 1
    card = suite.card(i)
    assert "ps_name=Beatmaker" in card and "ps_file_category_0=Instrument|Drum" in card
    assert suite.what(str(suite.preset_file(suite.plugins()[i], 3))) == (i, 3)
    beat = here.groove(suite.plugins()[i], 0)
    assert {k for _, _, k, _ in beat} >= {36, 38, 42, 57}


@needs_dll
def test_a_sound_inside_the_langlibrary_reads_as_that_sound() -> None:
    i = next(n for n, p in enumerate(suite.plugins()) if p["id"] == "beatmaker")
    saved = b"LANG1 beatmaker\npreset=3\nkick_level=0.25\ninside=langlibrary\n"
    assert suite.read_state(saved) == (i, 3, {"kick_level": 0.25})


@needs_dll
def test_loudness_reads_what_the_standard_says() -> None:
    t = np.arange(48000 * 6) / 48000
    tone = np.sin(2 * np.pi * 997 * t) * 10 ** (-23 / 20)  # EBU Tech 3341, case 1
    loud, peak, _ = suite.measure(tone, tone, 48000)
    assert abs(loud + 23) < 0.1 and abs(peak + 23) < 0.2
    edge = np.sin(np.pi / 2 * np.arange(48000 * 2) + np.pi / 4) * 0.5  # peaks between samples
    assert abs(edge).max() < 0.36 and abs(suite.measure(edge, edge, 48000)[1] + 6) < 0.3


@needs_dll
@pytest.mark.parametrize("goal", [-14.0, -9.0])
def test_a_finished_song_is_as_loud_as_asked_and_never_clips(goal: float) -> None:
    rate, rng = 44100, np.random.default_rng(1)
    t = np.arange(rate * 8) / rate
    beat = np.sin(2 * np.pi * 55 * t) * np.exp(-(t % 0.5) * 9) * 0.6
    chord = sum(np.sin(2 * np.pi * f * t) for f in (220, 277, 330)) * 0.06
    hiss = rng.normal(size=(len(t), 2)) * 0.03 * np.exp(-(t % 0.25) * 30)[:, None]
    song = ((beat + chord)[:, None] + hiss).astype(np.float32)
    out, met = suite.finish(song, rate, goal, -1.0)
    assert out.shape == song.shape and abs(met[0] - goal) < 0.4
    loud, peak, _ = suite.measure(out[:, 0], out[:, 1], rate)
    assert abs(loud - met[0]) < 0.05 and peak <= -0.9 and abs(out.mean()) < 0.002
    # nothing came early or late
    a, b = song[:, 0] - song[:, 0].mean(), out[:, 0]
    at = np.fft.irfft(np.fft.rfft(b, 2 * len(b)) * np.conj(np.fft.rfft(a, 2 * len(a))))
    assert min(int(at.argmax()), 2 * len(a) - int(at.argmax())) <= 2


@needs_dll
def test_every_genre_is_mixed_and_finished_with_our_own(home: Path) -> None:
    from fruitylang.studio import edits, genres, model

    suite.install(None)
    for g in genres.BY_ID:
        p = edits.apply(model.Project(), genres.compose(g, seed=1))
        names = {k: [x.name for x in s.effects.values() if x] for k, s in p.mixer.items()}
        assert names["0"][-1].startswith("Cold Press"), g
        for i in range(1, 9):  # every part has an EQ of its own
            assert any(n.startswith("Paring") for n in names[str(i)]), (g, i, names)


def test_finish_the_mix_levels_cleans_and_masters(home: Path) -> None:
    from fruitylang.studio import mixing

    p = song("Kick", "Bass", "Pad")
    for r, name in zip(p.rack, ("Kick", "Sub bass", "Big pad"), strict=True):
        r.name, r.volume, r.insert = name, 0.78, None
    p.patterns[0].roll = {str(i): [(0, 4, 36 if i == 1 else 60, 100)] for i in range(3)}
    todo = mixing.plan(p, {0: -24.0, 1: -21.0, 2: -12.0})
    vol = {e["index"]: e["volume"] for e in todo if e["do"] == "instrument"}
    quiet = mixing.plan(p, {0: -29.0, 1: -21.0, 2: -24.0})  # past the end of its fader
    knobs = next(e["knobs"] for e in quiet if e.get("insert") == 1 and e["do"] == "effect")
    assert 24 / 36 < knobs["out"] < 0.84
    assert vol[0] > 0.78 and vol[2] < vol[1] < 0.79  # the pad was far too loud
    fx = [(e["insert"], e["effect"]) for e in todo if e["do"] == "effect"]
    assert (1, "Paring: Kick, Tight") in fx and (2, "Grip: Bass, Steady") in fx
    assert fx[-1] == (0, "Cold Press: Finished") and todo[-1]["knobs"]["push"] >= 4 / 18 - 0.01
    if suite.dll() is None:
        return
    suite.install(None)
    done = edits.apply(p, todo)
    again = mixing.plan(done, {0: -18.0, 1: -21.0, 2: -24.0})
    assert not [e for e in again if e["do"] in ("effect", "strip")]  # nothing twice


def test_a_part_is_heard_where_it_plays_strongest(home: Path) -> None:
    from fruitylang.studio import mixing

    p = song("Kick")
    soft = p.patterns[0].model_copy(deep=True, update={"id": "soft", "roll": {}})
    hard = soft.model_copy(deep=True, update={"id": "hard"})
    soft.rows, hard.rows = {"0": [30] * 16}, {"0": [100, 0, 0, 0] * 4}
    p.patterns = [soft, hard]
    one = mixing._alone(p, 0)
    assert one is not None and one.clips[0].pattern == "hard"
