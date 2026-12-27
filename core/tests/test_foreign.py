"""VST3s of other makers, played by FruityLang's own host and handed to FL in its own layout."""

from __future__ import annotations

import base64
import shutil
import struct
from pathlib import Path

import pytest

from fruitylang.flp import events as E
from fruitylang.studio import foreign, here, model, suite

np = pytest.importorskip("numpy")
needs_dll = pytest.mark.skipif(
    not hasattr(suite.dll(), "lang_finfo"), reason="VST3 plugins play on Windows only"
)
VST3 = Path(r"C:\Program Files\Common Files\VST3")
REAL = [p for p in (VST3 / "Visual Lab.vst3", VST3 / "Cymatics Memory.vst3") if p.exists()]


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(suite, "searched", lambda: False)
    return tmp_path


@pytest.fixture
def lang(tmp_path: Path) -> str:
    """The LangLibrary as any VST3 is found: a file in a folder, loaded by the generic host."""
    path = suite.dll_path()
    assert path is not None
    out = tmp_path / "vst" / "Lang Library.vst3"
    out.parent.mkdir()
    shutil.copyfile(path, out)
    return str(out)


def test_fls_wrapper_comes_apart_and_back_together() -> None:
    data = suite.wrapper("Thing", r"C:\x\Thing.vst3", b"0123456789abcdef", True, "Me", b"st")
    got = foreign.parts(data)
    assert dict(got)[52] == b"0123456789abcdef" and dict(got)[53] == b"st"
    assert foreign.join(data[:4], got) == data


def test_which_plugin_a_sound_is(tmp_path: Path) -> None:
    assert foreign.what(r"C:\x\Thing.vst3") == foreign.Ref(r"C:\x\Thing.vst3")
    cid = bytes(range(16))
    assert foreign.what(rf"C:\x\Thing.vst3|{cid.hex()}") == foreign.Ref(r"C:\x\Thing.vst3", cid)
    assert foreign.what("kick.wav") is None
    wrap = suite.wrapper("Thing", r"C:\x\Thing.vst3", cid, False, "Me", b"")
    fst = tmp_path / "Thing.fst"
    fst.write_bytes(E.dump(E.File(48, 0, 96, [E.text(201, "Fruity Wrapper"), E.Event(213, wrap)])))
    assert foreign.what(str(fst)) == foreign.Ref(r"C:\x\Thing.vst3", cid)


def render(unit: object, n: int = 24000, *, buzz: bool = False) -> object:
    left = np.zeros(n, np.float32)
    if buzz:
        left[:] = (np.arange(n) * 220 / 48000 % 1.0 - 0.5).astype(np.float32) * 0.3
    right = left.copy()
    f = foreign.ctypes.POINTER(foreign.ctypes.c_float)
    suite.dll().lang_run(unit, left.ctypes.data_as(f), right.ctypes.data_as(f), n, 120.0, 0.0, 1)
    return np.stack([left, right], axis=1)


@needs_dll
def test_any_vst3_is_tried_apart_then_played_and_its_state_comes_back(lang: str) -> None:
    got = foreign.probe(lang)
    assert got and got["classes"][0]["ok"], got
    c = got["classes"][0]
    assert c["instrument"] and c["peak"] > 0.01 and c["restores"]
    ref = foreign.Ref(lang)
    unit = foreign.open_unit(ref)
    assert unit
    try:
        assert foreign.about(unit)["name"] == "The LangLibrary"
        knobs = foreign.params(unit)
        assert len(knobs) > 5 and knobs[1]["id"] == 1
        suite.dll().lang_note(unit, 60, 0.9)
        assert float(np.abs(render(unit)).max()) > 0.01  # a note, through the generic host
        foreign.turn(unit, 1, 0.83)
        foreign.settle(unit)
        assert foreign.text(unit, 1, 0.83) == "83%"
        state = foreign.save(unit)
    finally:
        suite.dll().lang_free(unit)
    again = foreign.open_unit(ref, state)
    try:
        assert abs(foreign._dll().lang_fget(again, 1) - 0.83) < 1e-4  # pyright: ignore[reportPrivateUsage]
        assert foreign.save(again) == state
    finally:
        suite.dll().lang_free(again)


@needs_dll
def test_a_song_with_one_plays_without_fl(lang: str) -> None:
    assert foreign.probe(lang)
    p = model.Project(tempo=120, name="Other makers")
    p.patterns = [model.Pattern(id="p1", bars=1, roll={"0": [(0, 8, 60, 110)]})]
    p.clips = [model.Clip(id="c1", pattern="p1", lane=0, start=0, bars=1)]
    p.rack = [model.Instrument(name="Lang", sound=lang, insert=1)]
    h = here.Here()
    assert h.plays(p.rack[0])
    try:
        audio = h.render(p, 120)
        assert float(np.abs(audio).max()) > 0.01
    finally:
        h.rest()
        for at in list(h._others):  # pyright: ignore[reportPrivateUsage]
            suite.dll().lang_free(h._others.pop(at)[2])  # pyright: ignore[reportPrivateUsage]


@needs_dll
def test_fl_gets_its_state_in_fls_own_layout(lang: str) -> None:
    assert foreign.probe(lang)
    fst = foreign.file_for(lang, {"1": 0.7})
    wrap = next(e.data for e in E.load(fst).events if e.id == 213)
    got = dict(foreign.parts(wrap))
    assert got[55].decode() == lang and len(got[52]) == 16
    chunk = got[53]
    assert chunk[:20] == struct.pack("<5I", 1, 1, 64, 0, 1) and len(chunk) > 80
    kind, size = struct.unpack_from("<IQ", chunk, 80)
    assert kind == 3 and chunk[92 : 92 + size].startswith(b"LANG1 langlibrary\n")
    n = len((foreign.info(foreign.Ref(lang)) or {})["params"])
    assert struct.unpack_from("<I", chunk, len(chunk) - 4 * (n + 1))[0] == n  # part 4: knob ids
    assert foreign.file_for(lang, {"1": 0.7}) == fst  # the same state, the same file


@needs_dll
def test_knobs_turned_here_are_turned_in_fl(lang: str) -> None:
    assert foreign.probe(lang)
    calls = foreign.moves(3, -1, (lang, {}, ""), (lang, {"2": 0.5}, ""))
    assert calls == [("plugin.set", {"index": 3, "slot": -1, "param": 2, "value": 0.5})]
    assert foreign.moves(3, -1, (lang, {}, "a"), (lang, {}, "b")) is None  # FL opens it again
    foreign.mirrored.add("b")
    assert foreign.moves(3, -1, (lang, {}, "a"), (lang, {}, "b")) == []
    assert foreign.fl_param(lang, "2") == 2


@needs_dll
@pytest.mark.skipif(not REAL, reason="no VST3 of another maker on this PC")
def test_a_real_one_from_another_maker() -> None:
    path = str(REAL[0])  # only read: loaded from where it is installed
    got = foreign.probe(path)
    assert got and any(c["ok"] for c in got["classes"]), got
    ref = foreign.Ref(path)
    unit = foreign.open_unit(ref)
    assert unit
    try:
        assert float(np.abs(render(unit, buzz=True)).max()) > 0.01  # a sound goes through it
        state = foreign.save(unit)
        assert len(base64.b64decode(state)) > 8
        assert foreign.load(unit, state) and foreign.save(unit) == state
    finally:
        suite.dll().lang_free(unit)


@needs_dll
def test_the_panel_turns_it_and_the_song_keeps_its_state(lang: str, tmp_path: Path) -> None:
    from fruitylang.bridge.fakefl import FakeFL, demo_project

    from .conftest import make_engine

    fl = FakeFL(project=demo_project())
    eng = make_engine(fl, fake=True, tmp=tmp_path)
    st = eng.studio
    try:
        assert st.hosted_probe(lang)["sounds"][0]["kind"] == "instrument"
        song = st.project.model_copy(deep=True)
        song.rack = [model.Instrument(name="Lang", sound=lang, insert=1)]
        st.put(song.model_dump())
        got = st.hosted("ch:0")
        assert got["name"] == "The LangLibrary" and got["params"] and not got["dead"]
        assert st.hosted_turn("ch:0", 1, 0.42)["text"] == "42%"
        state = st.hosted_take("ch:0")["state"]
        assert foreign.load(st.here.other("ch:0", st.project), state)
        with pytest.raises(ValueError, match="isn't a VST3"):
            st.hosted("ch:5")
    finally:
        st.here.rest()
        for at in list(st.here._others):  # pyright: ignore[reportPrivateUsage]
            suite.dll().lang_free(st.here._others.pop(at)[2])  # pyright: ignore[reportPrivateUsage]
        eng.close()
        fl.stop()
