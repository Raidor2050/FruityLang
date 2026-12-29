# ruff: noqa: E501 -- what people say
"""Questions about clips and the mixer: what is asked, what is heard, what the answer can do."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import soundfile

from fruitylang.studio import (
    create,
    edits,
    genres,
    harmony,
    mainlist,
    mixread,
    model,
    reading,
    scores,
)
from fruitylang.studio.here import gain

RATE = 44100


def said(text: str, main: bool = True) -> dict[str, Any] | None:
    got = create.parse_all(text, "", main)
    return got[0][0].plan if len(got) == 1 and got[0][0].do == "read" else None


@pytest.mark.parametrize(("text", "about", "facet"), [
    ("analyze the mixer", "mix", ""), ("what's wrong with my mix?", "mix", ""), ("which part is the loudest", "mix", "loudest"),
    ("is anything clashing", "mix", "clash"), ("why can't I hear the vocals", "mix", "clash"), ("is my mix muddy", "mix", "mud"),
    ("what effects are on the bass", "mix", "effects"), ("is it clipping", "mix", "master"), ("how loud is the song", "mix", "loud"),
    ("is the bass too loud", "mix", "loudest"), ("is the lead too quiet", "mix", "quietest"), ("are the hats too loud", "mix", "loudest"), ("analyze the clip on track 3", "clip", ""), ("analyze the audio clip", "clip", ""),
    ("what key is this clip in", "clip", "key"), ("what chords does the piano play", "clip", "chords"), ("analyze the main playlist", "clip", ""),
    ("read the midi on track 2", "clip", ""), ("what notes are in the lead clip", "clip", "notes"), ("is the drum clip in time", "clip", "timing"),
])  # fmt: skip
def test_questions_about_clips_and_the_mixer(text: str, about: str, facet: str) -> None:
    plan = said(text)
    assert plan is not None and (plan["about"], plan["ask"]) == (about, facet)


@pytest.mark.parametrize("text", [
    "make the mix louder", "mix it", "what is a limiter", "how loud should my master be", "why does my mix sound muddy",
    "what is a clip", "how do i record a clip", "what chords go with a sad song", "give me a tip", "mute the clip on track 3",
])  # fmt: skip
def test_everything_else_stays_what_it_was(text: str) -> None:
    assert said(text) is None and said(text, False) is None


def studio(song: model.Project) -> Any:
    s = SimpleNamespace(lock=threading.RLock(), project=song)

    def put(doc: dict[str, Any]) -> None:
        s.project = model.Project.model_validate(doc)

    s.put = put
    return s


def genre(name: str) -> model.Project:
    s = scores.of(name)[0]
    return edits.apply(model.Project(), genres.compose(s.genre, score=s.name, seed=1, key=s.key))


def test_written_chords_are_named_right() -> None:
    wrong: list[Any] = []
    every = 0
    for g in genres.BY_ID:
        for s in scores.of(g):
            for _, _, notes in s.voiced:
                w = [0.0] * 12
                for n in notes:
                    w[n % 12] += 1
                name = reading.chord_of(w, min(notes))
                root = next(
                    (r for r in sorted(reading.NAMES, key=len, reverse=True) if name.startswith(r)),
                    "",
                )
                got = {(reading.NAMES.index(root) + n) % 12 for n in reading.SHAPES[name[len(root):]]} if root else set[int]()  # fmt: skip
                want = {n % 12 for n in notes}
                every += 1
                if len(got & want) < 0.7 * len(got | want):
                    wrong.append((notes, name))
    assert every > 250 and wrong == []


def test_clips_of_notes() -> None:
    song = genre("lofi")
    s = studio(song)
    got = reading.read(s, {"plan": said("what chords do the chords play")})
    assert got["big"].startswith("It plays Fmaj7") and got["clips"]
    whole = reading.read(s, {"plan": said("analyze the main playlist")})
    assert len(whole["rows"]) > 6 and set(whole["clips"]) <= {c.id for c in song.clips}
    one = reading.read(s, {"plan": {"about": "clip", "ask": ""}, "clip": song.clips[0].id})
    assert one["big"] and one["clips"] == [song.clips[0].id]
    with pytest.raises(ValueError):
        reading.read(s, {"plan": said("analyze the clip on track 40")})
    with pytest.raises(ValueError):
        reading.read(studio(model.Project()), {"plan": said("analyze the main playlist")})


def tones(notes: list[int], seconds: float) -> Any:
    t = np.arange(int(seconds * RATE)) / RATE
    x = sum(
        0.6**k * np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * (k + 1) * t)
        for n in notes
        for k in range(5)
    )
    return np.asarray(x) * np.exp(-t / seconds) * 0.05


CHORDS = [[45, 57, 60, 64], [41, 57, 60, 65], [48, 55, 60, 64], [43, 55, 59, 62]]


def recording(at: Path, tempo: float = 120) -> model.Project:
    x = np.concatenate([tones(c, 240 / tempo) for c in CHORDS])
    soundfile.write(at, x.astype(np.float32), RATE)
    song = model.Project(tempo=tempo, key="A minor")
    song.rack = [
        model.Instrument(name="Loop", sound=str(at), cut=True),
        model.Instrument(name="Bass", sound="flang:1"),
    ]
    song.patterns = [model.Pattern(id="a", name="Loop", bars=4, rows={"0": [100] + [0] * 63})]
    song.clips = [model.Clip(id="c", pattern="a", lane=0, start=2, bars=4)]
    return song


def test_chords_in_a_recording(tmp_path: Path) -> None:
    song = recording(tmp_path / "loop.wav")
    x, rate = soundfile.read(tmp_path / "loop.wav", dtype="float32")
    assert [c[0] for c in harmony.chords(x, rate, 2.0)] == ["Am", "F", "C", "G"]
    got = reading.read(studio(song), {"plan": said("what chords does the audio clip play")})
    assert "Am, F, C, G" in got["big"] and got["clips"] == ["c"]
    # and a part that is added there knows them, from the bar they are in
    under = reading.under(song, 2, 4)
    assert {n % 12 for at, _, n, _ in under if at < 16} == {9, 0, 4}
    assert {n % 12 for at, _, n, _ in under if at >= 48} == {7, 11, 2}
    assert min(n for at, _, n, _ in under if at == 16) % 12 == 5  # the root is lowest, for a bass
    assert reading.under(song, 6, 4) == []


def test_silence_and_missing_files(tmp_path: Path) -> None:
    song = recording(tmp_path / "loop.wav")
    soundfile.write(tmp_path / "loop.wav", np.zeros(RATE), RATE)
    assert "silence" in reading.read(studio(song), {"plan": said("analyze the audio clip")})["big"]
    (tmp_path / "loop.wav").unlink()
    with pytest.raises(ValueError, match="gone"):
        reading.read(studio(song), {"plan": said("analyze the audio clip")})
    assert reading.under(song, 2, 4) == []


# ── the mixer ─────────────────────────────────────────────────────────────


def heard(song: model.Project, **over: Any) -> dict[str, Any]:
    even = {k: 1 / 6 for k, _, _ in mixread.PLACES}
    tracks = mixread.used(song)
    kinds = {k: mixread._role(song, c) for k, c in tracks.items()}  # pyright: ignore[reportPrivateUsage]
    usual = {k: mixread.USUAL[k][0] if k in mixread.USUAL else v for k, v in even.items()}
    return {
        "bar": 8, "bars": 8, "hides": [], "fills": {},
        "tracks": {str(k): {"chans": c, "lufs": mixread.SITS.get(kinds[k], (-24.0, 4.0))[0], "peak": -6.0, "bands": even, "wide": 0.05, "low_wide": 0.0} for k, c in tracks.items()},
        "master": {"lufs": -11.0, "peak": -1.0, "range": 5.0, "bands": usual, "wide": 0.05}, **over,
    }  # fmt: skip


def test_what_is_wrong_is_said_and_can_be_put_right() -> None:
    song = genre("house")
    s = studio(song)
    tracks = mixread.used(song)
    names = {mixread._named(song, k, c): k for k, c in tracks.items()}  # pyright: ignore[reportPrivateUsage]
    bass, pad = names["Bass"], names["Pad"]
    h = heard(song)
    h["tracks"][str(bass)]["lufs"] += 12
    h["hides"] = [{"who": bass, "by": pad, "much": 0.7, "from": 105, "to": 245}]
    mixread._known[mixread._mark(song)] = h  # pyright: ignore[reportPrivateUsage]
    loud = reading.read(s, {"plan": said("which part is the loudest")})
    assert loud["big"].startswith("Bass is about") and "louder" in loud["big"]
    before = gain(song.mixer[str(bass)].volume)
    fix = loud["do"][0]["fix"]
    mixread.fix(s, fix)
    assert gain(s.project.mixer[str(bass)].volume) == pytest.approx(
        before * 10 ** (fix["db"] / 20), rel=0.02
    )
    s.project = song
    clash = reading.read(s, {"plan": said("is anything clashing")})
    assert "Pad covers Bass" in clash["big"] and clash["do"]
    mixread.fix(s, clash["do"][0]["fix"])
    assert s.project != song
    assert len(reading.read(studio(song), {"plan": said("analyze the mixer")})["rows"]) == len(
        tracks
    )


def test_effects_are_read_without_listening() -> None:
    song = genre("house")
    got = reading.read(studio(song), {"plan": said("what effects are on the bass")})
    assert got["big"].startswith("Bass: ") and "nothing" not in got["big"]
    assert reading.read(studio(song), {"plan": said("what's on the master")})["big"].startswith(
        "Master: "
    )


def test_only_one_track_is_left_for_listening() -> None:
    song = genre("lofi")
    one = mixread.stretch(song, 8, 8)
    assert all(c.start >= 0 and c.start + c.bars <= 8 for c in one.clips)
    insert, chans = next((k, c) for k, c in mixread.used(one).items() if k)
    alone = mixread.only(one, insert, chans)
    assert {n for n, r in enumerate(alone.rack) if not r.mute} <= set(chans)
    assert set(alone.mixer) <= {"0", str(insert)} and len(alone.rack) == len(song.rack)


def test_parts_are_written_over_a_recording(tmp_path: Path) -> None:
    song = recording(tmp_path / "loop.wav")
    where = mainlist._heard(song, 2, 4)  # pyright: ignore[reportPrivateUsage]
    assert where is not None and {n % 12 for x in where.roll.values() for _, _, n, _ in x} >= {
        9,
        0,
        4,
        7,
    }
