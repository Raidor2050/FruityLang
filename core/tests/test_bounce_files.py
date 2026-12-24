"""Clips of notes into audio, and files of the PC onto the playlist."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
import soundfile

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import bounce, filing, starting, suite
from fruitylang.studio.service import Studio


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Studio]:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path / ".home"))
    e = Engine(fake_client_factory(), fake=True)
    yield e.studio
    e.close()


needs_sound = pytest.mark.skipif(not suite.plugins(), reason="needs FruityLang's plugins")


@needs_sound
def test_a_clip_of_notes_becomes_audio_that_sounds_the_same(studio: Studio) -> None:
    studio.new()
    starting.begin(studio, {"genre": "house", "tempo": 120, "chords": [[60, 64, 67], [57, 60, 64]],
                            "hits": {"kick": [[0, 110], [8, 90]], "hat": [[4, 80]]}})  # fmt: skip
    before = studio.project.model_copy(deep=True)
    drums, chords = before.clips
    out = bounce.bounce(studio, {"clips": [drums.id, chords.id]})
    song = studio.project
    assert out == {"clips": [drums.id, chords.id], "skipped": []}
    assert [c.id for c in song.clips] == [drums.id, chords.id]
    assert len(song.patterns) == len(before.patterns) + 2  # the notes are kept
    new = song.pattern(song.clips[1].pattern)
    assert new is not None and not new.roll
    ch = int(next(iter(new.rows)))
    assert song.rack[ch].insert == before.rack[2].insert  # the same mixer track
    both = [int(k) for k in song.pattern(song.clips[0].pattern).rows]  # pyright: ignore
    for clip, was, now in ((drums, [0, 1], both), (chords, [2], [ch])):
        turned = next(c for c in song.clips if c.id == clip.id)
        x, y = (
            np.asarray(studio.here.render(bounce._only(p, c, on), 120)[: 44100 * 14]).mean(1)
            for p, c, on in ((before, clip, was), (song, turned, now))
        )
        assert abs(20 * np.log10(bounce._level(y) / bounce._level(x))) < 0.5
        if clip is drums:  # the keys start their waves anywhere, so no two renders are the same
            assert np.corrcoef(x, y)[0, 1] > 0.999
    assert bounce.bounce(studio, {"clips": [chords.id]})["skipped"] == [chords.id]
    with pytest.raises(ValueError, match="no clip"):
        bounce.bounce(studio, {"clips": ["nope"]})


def test_files_of_the_pc(studio: Studio, tmp_path: Path) -> None:
    (tmp_path / "Drums").mkdir()
    (tmp_path / "secret.txt").write_text("no")
    wave = np.sin(np.arange(44100 * 3) / 20) * 0.5
    soundfile.write(tmp_path / "take 2.wav", wave, 44100)
    soundfile.write(tmp_path / "take 10.wav", wave, 44100)
    seen = filing.listing(str(tmp_path))
    assert [f["name"] for f in seen["folders"]] == ["Drums"]
    assert [f["name"] for f in seen["files"]] == ["take 2.wav", "take 10.wav"]
    for bad in ("", "take 2.wav", str(tmp_path / "secret.txt"), str(tmp_path / "gone.wav")):
        with pytest.raises(ValueError):
            filing.file(bad)
    look = filing.shape(str(tmp_path / "take 2.wav"))
    assert look["seconds"] == 3 and len(look["peaks"]) == filing.POINTS and max(look["peaks"]) == 1
    studio.new()
    tempo = studio.project.tempo or 120
    out = filing.use(studio, {"path": str(tmp_path / "take 2.wav"), "lane": 1, "start": 2})
    clip = studio.project.clips[0]
    assert clip.id == out["clips"][0] and (clip.lane, clip.start) == (1, 2)
    assert abs(clip.bars - 3 * tempo / 240) <= 1 / 16
    assert Path(studio.project.rack[-1].sound).is_file()
    assert Path(studio.project.rack[-1].sound).parent != tmp_path


@needs_sound
def test_a_midi_file_is_seen_and_heard_before_it_is_used(studio: Studio, tmp_path: Path) -> None:
    notes = b"".join(
        b"\x00\x90" + bytes([n, 100]) + b"\x83\x60\x80" + bytes([n, 0]) for n in (60, 64, 67, 72)
    )
    track = notes + b"\x00\xff\x2f\x00"
    p = tmp_path / "four.mid"
    p.write_bytes(b"MThd\0\0\0\x06\0\0\0\x01\x01\xe0MTrk" + len(track).to_bytes(4, "big") + track)
    look = filing.shape(str(p))
    assert (look["bars"], look["count"], look["seconds"]) == (1, 4, 2)
    assert [n[:3] for n in look["notes"]] == [[0, 0.25, 60], [0.25, 0.25, 64], [0.5, 0.25, 67],
                                              [0.75, 0.25, 72]]  # fmt: skip
    before = studio.project.model_dump_json()
    x, rate = soundfile.read(io.BytesIO(filing.hear_midi(studio, p)))
    assert len(x) >= 2 * rate and np.abs(x).max() > 0.5
    assert studio.project.model_dump_json() == before
    p.write_bytes(b"MThd nonsense")
    with pytest.raises(ValueError):
        filing.shape(str(p))
