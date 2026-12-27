"""New songs for a genre: another one each time, in tune with itself, on sounds that suit it."""

import itertools
import random

import pytest

from fruitylang.studio import edits, fresh, genres, model, scores, voices


def one(genre: str, seed: int) -> scores.Score:
    return fresh.song(genre, random.Random(seed), again=True)


def test_every_shelf_has_sounds_that_are_there() -> None:
    assert set(fresh.shelves()) == set(genres.BY_ID)
    for genre, parts in fresh.shelves().items():
        assert set(parts) == {"bass", "chords", "lead", "pad", "arp", "counter"}, genre
        for part, some in parts.items():
            assert len(some) >= 4, (genre, part)
            for sound, db in some.items():
                assert voices.named(sound.replace(": ", "/") + ".fst") == sound
                assert -12 <= db <= 12


@pytest.mark.parametrize("genre", genres.BY_ID)
def test_a_new_song_is_in_tune_with_itself(genre: str) -> None:
    for seed in range(5):
        s = one(genre, seed)
        scale = {(s.root + x) % 12 for x in genres.SCALES["minor" if s.minor else "major"]}
        ends = s.voiced[-1][1]
        assert ends == s.bars["chords"] * 16
        for part, notes in s.notes.items():
            assert notes, part
            long = s.bars[part] * 16
            assert long % ends == 0 or ends % long == 0
            assert all(0 <= at < long and n[0] > 0 for at, *n in notes), part
            assert all(21 <= n <= 108 for _, _, n, _ in notes), part
        for part in ("lead", "lead2", "counter"):
            for at, _, n, _ in s.notes.get(part, []):
                chord = next(c for c in s.voiced if c[0] <= at % ends + 0.2 < c[1])
                tones = {x % 12 for x in chord[2]}
                assert n % 12 in scale | tones | {s.root % 12}
        assert all(24 <= n[2] <= 60 for n in s.notes["bass"])


@pytest.mark.parametrize("genre", genres.BY_ID)
def test_a_new_song_is_whole(genre: str) -> None:
    p = edits.apply(model.Project(), genres.compose(genre, seed=7))
    used = {c.pattern for c in p.clips}
    assert {"beat", "bass", "chords", "lead"} <= used and p.sections and p.length() >= 24
    assert p.name and genres.BY_ID[genre].name not in p.name
    q = edits.apply(model.Project(), genres.compose(genre, seed=7))
    assert [x.roll for x in p.patterns] == [x.roll for x in q.patterns]  # a seed is a promise


def test_each_press_is_another_song() -> None:
    for genre in ("lofi", "trap", "house"):
        made = [edits.apply(model.Project(), genres.compose(genre)) for _ in range(6)]
        tunes = {str(next(x for x in p.patterns if x.id == "lead").roll) for p in made}
        assert len(tunes) == 6
        for a, b in itertools.pairwise(made):
            same = {r.sound for r in a.rack[5:11]} & {r.sound for r in b.rack[5:11]}
            assert len(same) <= 1, same


def test_a_song_by_name_is_still_that_song() -> None:
    s = scores.of("house")[0]
    p = edits.apply(model.Project(), genres.compose("house", score=s.name, seed=1))
    assert p.arrangements[0].name == s.name


def test_a_bass_follows_the_new_chords() -> None:
    own: list[fresh.Chord] = [(0, 32, [57, 60, 64], 9)]
    new: list[fresh.Chord] = [(0, 16, [57, 60, 64], 9), (16, 32, [53, 57, 60], 5)]
    out = fresh.bass([(0, 32, 33, 100)], own, new, {9, 11, 0, 2, 4, 5, 7})
    assert out == [(0, 16, 33, 100), (16, 16, 29, 100)]
