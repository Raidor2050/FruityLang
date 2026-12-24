"""The genres' written songs: well written, played by FruityLang's own plugins, in any key."""

from __future__ import annotations

import pytest

from fruitylang.studio import arrange, blend, edits, genres, model, scores, voices

ALL = scores.every()


def made(s: scores.Score, **how: object) -> model.Project:
    return edits.apply(model.Project(), genres.compose(s.genre, score=s.name, seed=1, **how))  # type: ignore[arg-type]


def test_each_genre_has_two_songs_that_are_nothing_alike() -> None:
    for g in genres.BY_ID:
        a, b = scores.of(g)
        assert a.name != b.name and a.form != b.form and a.beat != b.beat
        assert a.sounds["lead"] != b.sounds["lead"]
        tunes = [[(at, n - s.root) for at, _, n, _ in s.notes["lead"]] for s in (a, b)]
        assert tunes[0] != tunes[1]
    assert len({s.name for s in ALL}) == len(ALL) == 26


@pytest.mark.parametrize("s", ALL, ids=lambda s: s.name)
def test_a_song_is_whole(s: scores.Score) -> None:
    for sound in s.sounds.values():  # presets that are there, whose loudness is known
        assert voices.named(sound.replace(": ", "/") + ".fst") == sound
        assert genres.sits("lead", sound) != voices.USUAL or sound in voices._loud()  # pyright: ignore
    p = made(s, key=s.key)
    assert p.key == s.key_name and p.tempo == s.tempo
    assert p.arrangements[0].name == s.name
    assert p.sections[0].bars <= 8  # the good part comes soon
    assert all(p.song_bar(b) for b in range(p.length()))
    used = {c.pattern for c in p.clips}
    assert {"beat", "bass", "chords", "lead", "pad", "arp", "counter"} <= used
    calm = s.genre in genres.CALM
    assert ({"crash", "riser"} <= used) != calm
    assert len({r.insert for r in p.rack}) == len(p.rack) == (11 if calm else 14)
    assert p.lanes[-1].name == "Automation"
    assert all(c.lane < len(p.lanes) for c in p.clips)
    assert set(s.mix) - {"master"} <= {*genres.DRUMS, *scores.TUNES, "impact", "crash"}
    assert scores.heard(s).is_file()  # and it can be heard before it's picked


@pytest.mark.parametrize("s", ALL, ids=lambda s: s.name)
def test_the_low_end_and_the_hook_stay_where_they_sound_good(s: scores.Score) -> None:
    for key in genres.KEYS:
        by = scores.moved(s, f"{key} minor", genres.KEYS.index(key), True)
        assert -6 <= by <= 6
        bass = [n + by for _, _, n, _ in s.notes["bass"]]
        assert min(bass) >= 21 and max(bass) <= 60
        assert max(n + by for _, _, n, _ in s.notes["lead"]) <= 96


def test_a_minor_song_in_a_major_key_uses_its_notes() -> None:
    s = next(x for x in ALL if x.name == "Velvet Rope")
    p = made(s, key="G# major")  # F minor is the one with the same notes
    assert p.key == "G# major"
    lead = next(x for x in p.patterns if x.id == "lead")
    assert sorted(n[2] for n in lead.roll["7"]) == sorted(n[2] for n in s.notes["lead"])


def test_the_second_drop_is_bigger_than_the_first() -> None:
    s = next(x for x in ALL if x.name == "Velvet Rope")
    p = made(s)
    drops = [x for x in p.sections if x.name == "Drop"]
    layers = [{c.pattern.rstrip("2") for c in p.clips if c.start == d.start} for d in drops]
    assert layers[0] < layers[1] and "counter" in layers[1] - layers[0]


def test_the_genre_button_takes_turns_and_a_name_picks() -> None:
    names = []
    for seed in range(4):
        last = names[-1] if names else ""
        p = edits.apply(model.Project(), genres.compose("lofi", seed=seed, avoid=last))
        names.append(p.arrangements[0].name)
    assert names[0] != names[1] and names[:2] == names[2:]


def test_over_other_chords_the_weight_lands_in_them() -> None:
    prog = [(48, (0, 4, 7)), (57, (0, 3, 7)), (53, (0, 4, 7)), (55, (0, 4, 7))]  # C Am F G
    scale = {0, 2, 4, 5, 7, 9, 11}
    for s in ALL:
        for part in ("bass", "chords", "lead"):
            notes = scores.fitted(s, part, prog, scale)
            assert notes and {n % 12 for _, _, n, _ in notes} <= scale
            for at, _, n, _ in notes:
                if at % 4 < 0.02:
                    root, tones = prog[int(at // 16)]
                    assert n % 12 in {(root + t) % 12 for t in tones}, (s.name, part, at)


def test_shuffling_a_written_song_keeps_its_layers() -> None:
    p = made(ALL[0])
    for seed in range(5):
        p = edits.apply(p, [{"do": "arrange", "seed": seed}])
        full = arrange.EXTRA_NAMES
        assert [x.name for x in p.lanes][5:9] == full
        assert "pad" in {c.pattern for c in p.clips}
    assert blend.brought(p, p.patterns[0]) in ("", "trap")
