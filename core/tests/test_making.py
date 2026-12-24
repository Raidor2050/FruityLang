"""Create, beyond the hum: tunes it writes, whole beats, effects by name, your voice in the loop,
an instrument played by hand, and one loop sent to the playlist."""

# pyright: basic

from __future__ import annotations

import io
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

from fruitylang import update
from fruitylang.studio import create, drums, genres, jam, keys, making, model, singing
from fruitylang.studio.create import parse, parse_all


class Desk:
    """As much of the Studio as Create needs."""

    def __init__(self) -> None:
        import threading

        self.lock, self.project = threading.RLock(), model.Project()

    def put(self, body, **_k):
        self.project = model.Project.model_validate(body)
        return {"rev": 1}

    def key(self):
        return self.project.key

    def change_key(self, to):
        if to[0] in "+-":
            root, scale = keys.tidy(self.project.key)
            to = keys.spell(root + int(to), scale)
        return self.put(keys.change(self.project, to, self.project.key, {}).model_dump()) and {
            "key": self.project.key
        }

    def forget_library(self):
        pass


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Desk:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(drums, "sound", lambda part, genre: tmp_path / f"{genre} {part}.wav")
    monkeypatch.setattr(
        create, "pick_sound", lambda part, _h, instead="", **k: k.get("named") or f"{part}.fst"
    )
    monkeypatch.setattr(genres, "fader", lambda *_a: 0.7)
    return Desk()


@pytest.mark.parametrize(
    ("said", "do", "more"),
    [
        ("make me a whole trap beat", "whole", {"what": "trap"}),
        ("a house track", "whole", {"what": "house"}),
        ("let me record", "voice", {}),
        ("let me record and go silent for 4 bars", "voice", {"value": 4, "hints": ("silent",)}),
        ("let me play the current VST", "playin", {"what": "plugin"}),
        ("let me play the last instrument on this loop", "playin", {"what": "last"}),
        ("let me play a bass", "playin", {"part": "bass"}),
        ("distort the bass", "fx", {"part": "bass", "what": "distortion"}),
        ("remove the reverb", "fx", {"what": "reverb", "value": -9}),
        ("solo the bass", "solo", {"part": "bass"}),
        ("change the key to D minor", "key", {"what": "D minor"}),
        ("send this loop to the playlist", "send", {"hints": ("only",)}),
        ("send it", "send", {}),
        ("chords Am F C G", "add", {"part": "chords", "what": "Am F C G"}),
        ("a kalimba melody", "add", {"part": "mallet"}),
        ("bass at 60%", "level", {"part": "bass", "value": 60}),
        ("play it all", "playall", {}),
    ],
)
def test_what_more_can_be_said(said: str, do: str, more: dict) -> None:
    got = parse(said) if "silent" not in said else parse_all(said)[0][0]
    assert got.do == do
    for k, v in more.items():
        assert getattr(got, k) == v, k


def test_a_tune_is_hummed_only_when_it_is_led_into() -> None:
    assert parse("a sub bass that goes").as_dict()["hum"]
    assert parse("let me hum the lead").as_dict()["hum"]
    assert not parse("give me a bassline").as_dict()["hum"]


def test_everything_in_the_guide_is_understood() -> None:
    from fruitylang.studio.wishes import GUIDE

    for _, says in GUIDE:
        for t in says:
            assert parse_all(t.replace("…", "")), t


@pytest.mark.parametrize("genre", list(genres.BY_ID))
def test_a_whole_beat_belongs_together(desk: Desk, genre: str) -> None:
    out = making.whole(desk, {"genre": genre, "seed": 5})
    song = desk.project
    pat = song.pattern(out["pattern"])
    assert {"kick"} <= {a["part"] for a in out["added"]} and len(out["chords"]) >= 1
    tunes = making.tunes_in(song, pat)
    assert len(tunes) >= 3
    root, scale = genres.parse_key(song.key)
    inside = {(root + s) % 12 for s in genres.SCALES[scale]}
    notes = [n for c in tunes for n in making.notes_of(pat, c)]
    assert sum(n[2] % 12 in inside for n in notes) / len(notes) > 0.85
    assert all(0 <= n[0] < pat.steps() and n[0] + n[1] <= pat.steps() + 1e-6 for n in notes)
    # every part on a mixer track of its own, and a finished master
    inserts = [song.rack[c].insert for c in tunes]
    assert len(set(inserts)) == len(inserts)


def test_new_chords_take_the_other_tunes_with_them(desk: Desk) -> None:
    first = making.write(desk, {"part": "chords", "said": "chords am f c g", "seed": 1})
    bass = making.write(desk, {"pattern": first["pattern"], "part": "bass", "seed": 1})
    making.write(desk, {"pattern": first["pattern"], "part": "chords", "channel": first["channel"],
                        "said": "chords dm bb f c", "seed": 1})  # fmt: skip
    pat = desk.project.pattern(first["pattern"])
    starts = {
        int(a // 16): n % 12 for a, _, n, _ in reversed(making.notes_of(pat, bass["channel"]))
    }
    assert [starts[i] for i in range(4)] == [2, 10, 5, 0]  # D, Bb, F, C


def test_another_one_is_another_one(desk: Desk) -> None:
    a = making.write(desk, {"part": "lead"})
    pat = desk.project.pattern(a["pattern"])
    was = making.notes_of(pat, a["channel"])
    b = making.write(desk, {"pattern": a["pattern"], "part": "lead", "channel": a["channel"]})
    assert b["channel"] == a["channel"] and len(desk.project.rack) == 1
    assert making.notes_of(desk.project.pattern(a["pattern"]), a["channel"]) != was


@pytest.mark.parametrize("how", making.ACTS)
def test_each_act_changes_the_loop_and_keeps_it_whole(desk: Desk, how: str) -> None:
    out = making.whole(desk, {"genre": "house", "seed": 2})
    pat = desk.project.pattern(out["pattern"])
    tune = making.tunes_in(desk.project, pat)[-1]
    drum = next(a["channel"] for a in out["added"] if a["part"] == "hats")
    if how == "tune":  # there has to be something out of the key
        song = desk.project.model_copy(deep=True)
        made = song.pattern(out["pattern"])
        assert made is not None
        making.put_notes(made, tune, [(0, 4, n, 90) for n in range(60, 72)], False)
        desk.put(song.model_dump())
    if how in ("broken", "strum", "sevenths"):  # these are about chords
        tune = making.write(
            desk, {"pattern": pat.id, "part": "chords", "said": "chords a minor f c g"}
        )["channel"]
        pat = desk.project.pattern(pat.id)
        roll = [n for n in making.notes_of(pat, tune) if n[0] % 16 == 0]
        making.put_notes(pat, tune, [(a, 8.0, n, v) for a, _, n, v in roll], False)
    body = {
        "pattern": pat.id,
        "do": how,
        "channels": [drum if how == "roll" else tune],
        "value": 0.3,
    }
    body |= {"fx": {"what": "delay", "value": 2}, "bars": {"what": "longer", "channels": []},
             "level": {"value": 40}, "swing": {"channels": []}, "transpose": {"value": 2}, "fill": {"channels": []}}.get(how, {})  # fmt: skip  # noqa: E501
    if how in ("unmute", "tight"):
        create.change(desk, {**body, "do": "mute" if how == "unmute" else "human"})
    before = desk.project.model_dump_json()
    create.change(desk, body)
    assert desk.project.model_dump_json() != before
    for p in desk.project.patterns:
        for notes in p.roll.values():
            assert all(0 <= n[0] < p.steps() and 0 <= n[2] <= 127 for n in notes)


# ── by hand ──────────────────────────────────────────────────────────────


def test_an_instrument_is_played_in_on_its_own_channel_and_mixer_track(desk: Desk) -> None:
    lead = making.write(desk, {"part": "lead", "seed": 1})
    made = making.ready(desk, {"pattern": lead["pattern"], "from": lead["channel"]})
    song = desk.project
    assert (
        made["channel"] != lead["channel"] and made["insert"] != song.rack[lead["channel"]].insert
    )
    assert song.rack[made["channel"]].sound == song.rack[lead["channel"]].sound
    steps = song.pattern(lead["pattern"]).steps()
    at = {"pattern": lead["pattern"], "channel": made["channel"]}
    making.played(desk, {**at, "notes": [[3.8, 2, 60, 100], [steps - 0.05, 1, 64, 90]]})
    making.played(desk, {**at, "notes": [[8.3, 2, 67, 100]], "add": True})
    got = making.notes_of(desk.project.pattern(lead["pattern"]), made["channel"])
    assert [n[2] for n in got] == [64, 60, 67] and got[0][0] == 0.0
    assert abs(got[1][0] - 4) < 0.1  # nearer to the beat, not all the way


def test_a_plugin_is_played_with_its_knobs(desk: Desk) -> None:
    made = making.ready(desk, {"sound": "C:/x/Mine.vst3", "name": "Mine", "knobs": {"a": 0.4}})
    ins = desk.project.rack[made["channel"]]
    assert (ins.sound, ins.name, ins.knobs) == ("C:/x/Mine.vst3", "Mine", {"a": 0.4})


def test_a_kit_is_played_on_pads(desk: Desk) -> None:
    made = making.ready(desk, {"part": "drums"})
    kick = made["kit"][0]
    making.played(desk, {"pattern": made["pattern"], "channel": kick["channel"], "drum": True, "grid": 1,  # noqa: E501
                         "notes": [[0.3, 0.5, 60, 100], [7.8, 0.5, 60, 90]]})  # fmt: skip
    row = desk.project.pattern(made["pattern"]).rows[str(kick["channel"])]
    assert [i for i, v in enumerate(row) if v] == [0, 8]


# ── your voice ───────────────────────────────────────────────────────────


def _wav(*spans: tuple[float, float], secs: float = 6.0, rate: int = 48000) -> bytes:
    t = np.arange(round(secs * rate)) / rate
    x = np.random.default_rng(1).normal(0, 0.0004, len(t))
    for a, b in spans:
        x += np.where((t >= a) & (t < b), 0.2 * np.sin(2 * np.pi * 220 * t), 0)
    out = io.BytesIO()
    soundfile.write(out, x.astype(np.float32), rate, format="WAV", subtype="PCM_24")
    return out.getvalue()


def _onset(path: str) -> float:
    x, rate = soundfile.read(path)
    return float(np.argmax(np.abs(x) > 0.05)) / rate


def test_a_voice_lands_where_it_was_sung(desk: Desk) -> None:
    lead = making.write(desk, {"part": "lead", "seed": 1})  # 120 BPM: a bar is 2 s
    bars = desk.project.pattern(lead["pattern"]).bars
    # the loop began 0.5 s into the take, and the singing 1 s after that
    out = singing.sing(desk, _wav((1.5, 3.5)), pattern=lead["pattern"], tempo=120, zero=0.5)
    ins = desk.project.rack[out["channel"]]
    assert out["bars"] == bars and singing.is_voice(desk.project, out["channel"])
    assert abs(_onset(ins.sound) - 1.0) < 0.02
    assert soundfile.info(ins.sound).duration == pytest.approx(bars * 2.0, abs=0.001)
    strip = desk.project.mixer[str(ins.insert)]
    assert ins.insert not in {r.insert for r in desk.project.rack[:-1]} and strip.name == ins.name
    assert singing.panels(desk.project)[0]["channel"] == out["channel"]
    assert out["channel"] not in create.drum_channels(desk.project, desk.project.patterns[0])
    sent = jam.send(desk, {"pattern": lead["pattern"]})  # on the playlist it has its own track
    assert ins.name in [desk.project.lanes[i].name for i in sent["lanes"]]
    # again, on the same part
    more = singing.sing(desk, _wav((2.0, 3.0)), pattern=lead["pattern"], tempo=120, zero=0.0,
                        channel=out["channel"])  # fmt: skip
    assert more["channel"] == out["channel"]


def test_so_many_bars_in_silence_are_exactly_that(desk: Desk) -> None:
    lead = making.write(desk, {"part": "lead", "seed": 1})
    out = singing.sing(
        desk, _wav((0.4, 4.0)), pattern=lead["pattern"], tempo=120, zero=0.25, bars=2
    )
    ins = desk.project.rack[out["channel"]]
    assert out["size"] == 2 and soundfile.info(ins.sound).duration == pytest.approx(4.0, abs=0.001)
    row = desk.project.pattern(lead["pattern"]).rows[str(out["channel"])]
    assert [i for i, v in enumerate(row) if v] == list(range(0, len(row), 32))


def test_silence_is_not_a_take(desk: Desk) -> None:
    with pytest.raises(ValueError, match="No voice"):
        singing.sing(desk, _wav(), pattern=None, tempo=120, zero=0)
    assert not desk.project.rack


def test_a_voice_follows_the_tempo_and_keeps_its_pitch(desk: Desk) -> None:
    out = singing.sing(desk, _wav((0.1, 3.9), secs=5), pattern=None, tempo=120, zero=0.0, bars=2)
    song = desk.project
    assert singing.retimed(song, 100) == 1
    ins = song.rack[out["channel"]]
    x, rate = soundfile.read(ins.sound)
    assert len(x) / rate == pytest.approx(4.8, abs=0.01)
    mid = x[rate : 3 * rate]
    peak = np.argmax(np.abs(np.fft.rfft(mid * np.hanning(len(mid))))) * rate / len(mid)
    assert abs(peak - 220) < 4
    assert singing.retimed(song, 100) == 0
    singing.retimed(song, 120)
    assert "Other tempos" not in song.rack[out["channel"]].sound  # the recording itself again


# ── to the playlist, and the app's own file ──────────────────────────────


def test_one_loop_goes_to_the_playlist_and_stays(desk: Desk) -> None:
    out = making.whole(desk, {"genre": "trap", "seed": 3})
    second = jam.change(desk, {"do": "new", "from": out["pattern"], "kind": "drop"})
    sent = jam.send(desk, {"pattern": out["pattern"]})
    assert sent["clips"] and len(desk.project.jam) == 2
    assert desk.project.pattern(second["pattern"]) is not None
    assert (
        max(c.start + c.bars for c in desk.project.clips) == out["bars"] * desk.project.jam[0].times
    )
    jam.send(desk, {})
    assert not desk.project.jam


def test_the_app_finds_its_parts_when_its_file_was_replaced(tmp_path: Path) -> None:
    exe = tmp_path / "FruityLang.exe"
    exe.write_text("old")
    archive = SimpleNamespace(_filename=str(exe))
    archive.extract = lambda _name, _raw=False: Path(archive._filename).read_text()
    update.guard(archive)
    assert archive.extract("x") == "old"
    os.replace(exe, tmp_path / "FruityLang.old1.exe")
    exe.write_text("new")
    assert archive.extract("x") == "old"
    os.replace(tmp_path / "FruityLang.old1.exe", tmp_path / "gone.txt")
    archive._filename = str(exe)
    with pytest.raises(ImportError, match="Close it"):
        archive.extract("x")
