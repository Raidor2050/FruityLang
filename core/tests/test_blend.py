"""A genre added to the song that's there: it listens, adds what's missing and replaces nothing."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fruitylang.daemon.engine import Engine, fake_client_factory
from fruitylang.studio import blend, edits, genres, model
from fruitylang.studio.service import Studio


@pytest.fixture
def studio(tmp_path: Path) -> Iterator[Studio]:
    engine = Engine(fake_client_factory(), fake=True, journal_path=tmp_path / "j.db")
    s = Studio(engine, tmp_path / "current.json")
    yield s
    s.close()
    engine.close()


def chords(*names: str) -> list[tuple[float, float, int, int]]:
    out: list[tuple[float, float, int, int]] = []
    for bar, name in enumerate(names):
        c = genres.parse_chord(name)
        out += [(bar * 16, 15, c.root + 12 + t, 90) for t in c.tones]
    return out


def song(bars: int = 16, **more: Any) -> model.Project:
    """Somebody's own four chords in G minor, on the second track."""
    return model.Project(
        name="Mine", tempo=97, loop=True,
        rack=[model.Instrument(name="Keys", sound="FL Keys", insert=1)],
        patterns=[model.Pattern(id="own", name="My chords", bars=4,
                                roll={"0": chords("Gm", "Eb", "Bb", "F")})],
        clips=[model.Clip(id="c1", pattern="own", lane=1, start=0, bars=bars)], **more,
    )  # fmt: skip


def test_it_hears_the_key_and_the_chords(studio: Studio) -> None:
    studio.adopt(song())
    h = blend.listen(studio.project, studio.names(), genres.BY_ID["trap"])
    assert (genres.KEYS[h.root], h.scale, h.sure) == ("G", "minor", True)
    assert h.chords == ["Gm", "Eb", "Bb", "F"] and h.loop == 4 and h.bars == 16


def test_what_was_there_stays_and_the_genre_joins_it(studio: Studio) -> None:
    studio.adopt(song())
    before = studio.project.model_copy(deep=True)
    made = blend.blend(studio, "house", seed=1)
    p = studio.project
    assert made["added"] == ["drums", "bass", "lead"]  # the chords are the user's
    mine, was = p.pattern("own"), before.pattern("own")
    assert mine and was and mine.model_copy(update={"own": was.own}) == was
    assert next(c for c in p.clips if c.id == "c1") == before.clips[0]
    assert p.rack[0].sound == before.rack[0].sound and p.name == "Mine"
    assert p.genre == "house" and p.key == "G minor" and p.tempo == 124
    new = [c for c in p.clips if c.id != "c1"]
    assert all(c.lane > 1 for c in new) and max(c.start + c.bars for c in new) == 16
    # the bass follows the song's own chords
    bass = next(x for x in p.patterns if x.name == "House bass")
    played = sorted(next(iter(bass.roll.values())))
    first = [next(n[2] for n in played if n[0] // 16 == b) for b in range(4)]
    assert [n % 12 for n in first] == [7, 3, 10, 5]


def test_an_own_beat_is_kept_and_only_completed(studio: Studio) -> None:
    s = song()
    s.rack += [model.Instrument(name="My kick", insert=2), model.Instrument(name="Snare", insert=3)]
    beat = {"1": [100] + [0] * 15, "2": [0] * 8 + [100] + [0] * 7}
    s.patterns.append(model.Pattern(id="b", name="Mine", bars=1, rows=beat))
    s.clips.append(model.Clip(id="c2", pattern="b", lane=2, start=0, bars=16))
    studio.adopt(s)
    blend.blend(studio, "drill", seed=1)
    p = studio.project
    assert not next(c for c in p.clips if c.id == "c2").mute
    beat = next(x for x in p.patterns if x.name == "Drill beat")
    names = {p.rack[int(k)].name.lower() for k in (*beat.rows, *beat.roll)}
    assert names and not any("kick" in n or "snare" in n for n in names)


def voice(path: str) -> bool:
    return "voice" in path


def test_a_recording_keeps_its_tempo(studio: Studio, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(blend, "is_take", voice)
    s = song()
    s.rack.append(model.Instrument(name="Voice", sound="voice.wav", insert=2))
    s.patterns.append(model.Pattern(id="v", name="Voice", bars=8, rows={"1": [100] + [0] * 127}))
    s.clips.append(model.Clip(id="c2", pattern="v", lane=2, start=0, bars=8))
    studio.adopt(s)
    made = blend.blend(studio, "house", seed=1)
    assert studio.project.tempo == 97 and made["kept_tempo"]
    assert "lead" not in made["added"]  # the voice is the lead


def test_another_genre_only_silences_the_last_ones_rhythm(studio: Studio) -> None:
    studio.new("drill", seed=3)
    before = studio.project.model_copy(deep=True)
    made = blend.blend(studio, "house", seed=1)
    p = studio.project
    assert made["added"] == ["drums", "bass"] and made["muted"]
    assert {c.id for c in before.clips} <= {c.id for c in p.clips}  # all still there
    muted = {c.pattern for c in p.clips if c.mute}
    assert "chords" not in muted and "lead" not in muted and {"beat", "bass"} <= muted
    old = [(c.start, c.start + c.bars) for c in before.clips if c.pattern in ("bass", "bass2")]
    new = next(x.id for x in p.patterns if x.name == "House bass")
    now = [c for c in p.clips if c.pattern == new]
    assert sum(b - a for a, b in old) == pytest.approx(sum(c.bars for c in now))  # pyright: ignore


def test_a_changed_beat_counts_as_your_own(studio: Studio) -> None:
    studio.new("drill", seed=3)
    s = studio.project.model_copy(deep=True)
    for p in s.patterns:
        if p.id in ("beat", "bass"):
            for row in p.rows.values():
                row[1] = 77 if not row[1] else 0
            for k, notes in p.roll.items():
                p.roll[k] = [(a, b, n + 1, v) for a, b, n, v in notes]
    studio.adopt(s)
    blend.blend(studio, "house", seed=1)
    muted = {c.pattern for c in studio.project.clips if c.mute}
    assert not {"beat", "bass"} & muted


def test_a_second_click_adds_nothing_twice(studio: Studio) -> None:
    studio.adopt(song())
    blend.blend(studio, "house", seed=1)
    n = len(studio.project.clips)
    again = blend.blend(studio, "house", seed=2)
    assert again["added"] == [] and len(studio.project.clips) == n


@pytest.mark.parametrize("genre", list(genres.BY_ID))
@pytest.mark.parametrize("bars", [2, 7, 24])
def test_every_genre_fits_any_length(studio: Studio, genre: str, bars: int) -> None:
    studio.adopt(song(bars))
    made = blend.blend(studio, genre, seed=4)
    end = max(4, bars)
    new = [c for c in studio.project.clips if c.id in made["clips"]]
    assert new and max(c.start + c.bars for c in new) == end
    for c in new:
        same = [d for d in new if d.lane == c.lane and d.id != c.id]
        assert all(d.start >= c.start + c.bars or d.start + d.bars <= c.start for d in same)


def test_an_empty_playlist_says_so(studio: Studio) -> None:
    studio.new()
    with pytest.raises(ValueError, match="nothing on the playlist"):
        blend.blend(studio, "house")


@pytest.mark.parametrize("genre", [g.id for g in genres.GENRES])
def test_every_genre_brings_its_chords_to_a_bare_beat(studio: Studio, genre: str) -> None:
    """Stabs are written as whole chords: they have to become notes."""
    song = edits.apply(model.Project(), genres.compose("house", seed=3))
    song.clips = [c for c in song.clips if c.pattern in ("beat", "light")]
    studio.put(song.model_dump())
    blend.blend(studio, genre, seed=1)
    assert any("chords" in p.name for p in studio.project.patterns)
