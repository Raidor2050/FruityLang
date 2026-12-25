"""Songs as real FL projects: genres, the .flp engine, keys, MIDI growth, listening."""

# pyright: basic

from __future__ import annotations

import io
from pathlib import Path

import pytest

from fruitylang.flp import build as flp
from fruitylang.flp import events
from fruitylang.studio import edits, files, genres, keys, model
from fruitylang.studio.listen import listen

fl_only = pytest.mark.skipif(not genres.assets.fl_install_dir(), reason="needs FL's sounds")


def _tune() -> model.Project:
    e = [
        {"do": "instrument", "sound": "FL Keys", "name": "Kick"},
        {"do": "instrument", "sound": "FL Keys", "name": "Lead"},
        {"do": "pattern", "id": "p", "rows": {"0": "x..."}, "roll": {"1": [[0, 4, [60, 64], 90]]}},
        {"do": "clip", "pattern": "p"},
    ]
    return edits.apply(model.Project(), e)


def test_key_changes_move_notes_but_not_drums() -> None:
    names = {0: "Kick", 1: "Lead"}
    song = _tune()
    up = keys.change(song, "D major", "C major", names)
    assert [n[2] for n in up.patterns[0].roll["1"]] == [62, 66]
    assert up.patterns[0].rows == song.patterns[0].rows
    assert (up.key, up.original_key) == ("D major", "C major")
    home = keys.change(up, "C major", up.key, names)
    for p in home.patterns:
        p.own = model.Own()  # it remembers which key it was made in
    assert home.patterns == song.patterns and home.original_key == "C major"
    minor = keys.change(song, "C minor", "C major", names)
    assert [n[2] for n in minor.patterns[0].roll["1"]] == [60, 63]  # the third goes minor


def test_relative_keys() -> None:
    assert keys.relative("C major") == "A minor" and keys.relative("F# minor") == "A major"


def test_repitching_keeps_the_length(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    np = pytest.importorskip("numpy")
    import soundfile

    monkeypatch.setattr(keys, "fruity_home", lambda: tmp_path)
    t = np.arange(44100) / 44100
    soundfile.write(tmp_path / "a.wav", 0.5 * np.sin(2 * np.pi * 220 * t), 44100)
    ins = model.Instrument(name="a", sound=str(tmp_path / "a.wav"))
    keys.repitch(ins, 12)
    y, rate = soundfile.read(ins.sound)
    assert len(y) == 44100 and rate == 44100
    assert abs(int(np.argmax(np.abs(np.fft.rfft(y)))) - 440) <= 3
    keys.repitch(ins, 0)
    assert ins.sound == str(tmp_path / "a.wav")


@fl_only
@pytest.mark.parametrize("genre", [g["id"] for g in genres.listing()])
def test_every_genre_builds_and_reads_back(genre: str) -> None:
    song = edits.apply(model.Project(), genres.compose(genre, seed=1, key="A minor", tempo=111))
    base = files.blank()
    raw = flp.build(files.to_song(song, base, 111), base, base)
    again = flp.take_apart(events.parse(raw))
    back = files.from_song(flp.read(again), again.file.ppq, Path("x.flp"))
    assert song.key == "A minor" and len(back.rack) >= len(song.rack)
    assert len(back.patterns) == len(song.patterns)


@fl_only
def test_given_chords_are_played() -> None:
    e = genres.compose("trance", chords=["Am", "F", "C", "G"], key="A minor")
    roll = next(x["roll"]["6"] for x in e if x.get("id") == "chords")
    assert {n % 12 for s, _, n, _ in roll if s < 16} == {9, 0, 4}


def test_listening_finds_tempo_and_chords() -> None:
    np = pytest.importorskip("numpy")
    import soundfile

    rate, bpm = 22050, 120
    x = np.zeros(rate * 16)
    for bar, chord in enumerate([(45, 57, 60, 64), (41, 57, 60, 65)] * 4):
        t = np.arange(rate * 2) / rate
        tone = sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * t) for n in chord)
        x[bar * rate * 2 : (bar + 1) * rate * 2] += 0.1 * tone
    for beat in range(32):
        at = int(beat * rate * 60 / bpm)
        x[at : at + 400] += (
            0.8 * np.random.default_rng(beat).normal(size=400) * np.linspace(1, 0, 400)
        )
    buf = io.BytesIO()
    soundfile.write(buf, x / abs(x).max(), rate, format="WAV")
    heard = listen(buf.getvalue())
    assert heard.tempo == 120 and heard.bars == 8
    assert heard.chords[0].startswith("A") and heard.chords[1].startswith("F")


def test_instant_key_commands(tmp_path: Path) -> None:
    from fruitylang.daemon.engine import Engine
    from fruitylang.studio import instant

    class Fake:
        def change_key(self, to: str) -> dict[str, str]:
            return {"key": to, "original": "C major"}

    for said, key in {"change the key to f# minor": "F# minor", "transpose up 2": "+2",
                      "move it to the relative minor": "relative"}.items():  # fmt: skip
        assert (instant.run(Fake(), said) or "").startswith(f"Now in {key}"), said  # type: ignore[arg-type]
    assert Engine


def test_swapping_a_sound_forgets_the_old_ones_pitch() -> None:
    song = edits.apply(model.Project(), genres.compose("house", seed=1))
    song.rack[0].source, song.rack[0].pitch = song.rack[0].sound, 3
    other = song.rack[1].sound
    after = edits.apply(song, [{"do": "instrument", "index": 0, "sound": other}])
    assert (after.rack[0].sound, after.rack[0].source, after.rack[0].pitch) == (other, "", 0)


def test_automation_can_start_between_bars() -> None:
    song = edits.apply(model.Project(), genres.compose("house", seed=1))
    a = song.automation[0]
    after = edits.apply(song, [{"do": "automation", "id": a.id, "start": 1.25}])
    assert after.automation[0].start == 1.25


@fl_only
def test_a_clip_cut_short_stays_short_in_fl() -> None:
    """FL reads -1.0, -1.0 as "the whole pattern", so a cut clip needs its real span."""
    B = flp  # short name

    def span(clip: flp.Placed) -> tuple[int, int]:
        raw = B._clip(clip, B.PATTERN_BASE + 1, 1, 32)  # pyright: ignore[reportPrivateUsage]
        return B.CLIP.unpack(raw)[-2:]

    whole = (-1082130432, -1082130432)
    assert span(B.Placed(0, 0, 0, 768)) == whole
    assert span(B.Placed(0, 0, 0, 192, cut=True)) == (0, 192)
    assert span(B.Placed(0, 0, 0, 192, 96)) == (96, 288)
    song = edits.apply(model.Project(), genres.compose("house", seed=1))
    pat = song.patterns[0]
    song.clips = [model.Clip(id="c1", pattern=pat.id, lane=0, start=1.25, bars=pat.bars + 0.5)]
    made = files.to_song(song, files.blank(), 120).arrs[0].clips
    assert [c.cut for c in made if not c.automation] == [True, True]


@fl_only
@pytest.mark.parametrize(
    ("bars", "notes", "clip", "follows"),
    [
        (1, [(0, 2), (14, 2)], 1, True),
        (1, [(0, 2), (15, 2)], 1, True),  # rang over the bar line: written up to it
        (4, [(0, 2)], 4, False),  # three empty bars: one bar, says FL
        (1, [(0, 2), (14, 2)], 4, False),  # repeats: each would grow over the next
    ],
)
def test_fl_cant_make_our_clips_longer_or_shorter(
    bars: int, notes: list[tuple[float, float]], clip: float, follows: bool
) -> None:
    song = edits.apply(model.Project(), genres.compose("house", seed=1))
    roll = {"0": [(at, long, 60, 100) for at, long in notes]}
    song.patterns.append(model.Pattern(id="t", name="t", bars=bars, roll=roll))
    song.clips = [model.Clip(id="c1", pattern="t", lane=0, start=0, bars=clip)]
    song.automation = []
    made = files.to_song(song, files.blank(), 120).arrs[0].clips
    assert {c.cut for c in made} == {not follows}
    assert sum(c.length for c in made) == clip * made[0].length / min(bars, clip)


def test_a_better_writer_rebuilds_old_songs(monkeypatch: pytest.MonkeyPatch) -> None:
    song = model.Project()
    before = files.fingerprint(song)
    assert files.fingerprint(song) == before
    monkeypatch.setattr(files, "WRITER", files.WRITER + 1)
    assert files.fingerprint(song) != before


BASE = flp.Base(events.File(0, 1, 96, []), [], {}, [], [], [], [], [])


def test_muted_clips_are_silent_here_and_muted_in_fl() -> None:
    target = {"on": "mixer", "index": 0, "param": "volume"}
    auto = {"do": "automation", "points": [[0, 0], [4, 1]], "target": target}
    song = edits.apply(_tune(), [{**auto, "id": "a", "mute": True}])
    clip = song.clips[0].id
    quiet = edits.apply(song, [{"do": "clip", "id": clip, "mute": True}])
    assert song.song_bar(0) and not quiet.song_bar(0) and quiet.length() == song.length()
    assert all(c.mute for c in files.to_song(quiet, BASE, 120).arrs[0].clips)
    assert edits.apply(quiet, [{"do": "clip", "id": clip, "mute": False}]).song_bar(0)
