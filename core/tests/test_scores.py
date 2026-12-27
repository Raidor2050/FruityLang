"""The genres' written songs: well written, played by FruityLang's own plugins, in any key."""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import pytest

from fruitylang.studio import arrange, blend, edits, genres, kits, model, scores, voices

ALL = scores.every()


def made(s: scores.Score, **how: object) -> model.Project:
    return edits.apply(model.Project(), genres.compose(s.genre, score=s.name, seed=1, **how))  # type: ignore[arg-type]


def test_each_genre_has_songs_that_are_nothing_alike() -> None:
    for g in genres.BY_ID:
        some = scores.of(g)
        assert len(some) >= 2, g
        for a, b in combinations(some, 2):
            assert a.name != b.name and a.form != b.form and a.beat != b.beat
            assert a.sounds["lead"] != b.sounds["lead"], (a.name, b.name)
            assert (a.kit, a.pieces) != (b.kit, b.pieces) and a.fx != b.fx, (a.name, b.name)
            tunes = [[(at, n - s.root) for at, _, n, _ in s.notes["lead"]] for s in (a, b)]
            assert tunes[0] != tunes[1]
    assert len({s.name for s in ALL}) == len(ALL) >= 42


@pytest.mark.parametrize("s", ALL, ids=lambda s: s.name)
def test_a_song_has_drums_and_effects_of_its_own(s: scores.Score) -> None:
    assert s.kit and s.fx
    kit = kits._named(s.kit)  # pyright: ignore[reportPrivateUsage]
    assert kit, s.kit
    p = made(s, key=s.key)
    for i, part in enumerate(genres.DRUMS):  # the rack plays that kit, and no two rows one sound
        its = Path(p.rack[i].sound)
        assert its.is_file() and its == kits.piece(s.genre, part, s.kit, s.pieces.get(part, ""))
    assert len({r.sound for r in p.rack[:5]}) == 5
    for part, name, mix in s.fx:
        insert = "0"
        if part != "master":
            at = [*genres.DRUMS, "bass", "chords", "lead", *genres.MORE_OF.values()].index(part)
            insert = str(p.rack[at].insert)
        have = [f for f in p.mixer[insert].effects.values() if f]
        plugin, _, preset = name.partition(": ")
        assert any(f.name == plugin and preset in f.preset and f.mix == mix for f in have), name
    master = [f.name for _, f in sorted(p.mixer["0"].effects.items()) if f]
    assert master[-1] == "Cold Press"  # the limiter has the last word


def test_kit_and_fx_lines_are_read_and_wrong_ones_are_named() -> None:
    top = "= house | A | b | 120 | A minor | 0\nform Intro 4 c\n"
    (s,) = scores.read(
        top + "kit [Sunset Grid: Gated Kit] snare=Clap open=Open perc=808\n"
        "fx snare=Paring: Snare, Crisp@0.5 lead=Halo: Heaven's Door@.2 lead=Drift: Vinyl@1\n"
    )
    assert s.kit == "Sunset Grid: Gated Kit"
    assert s.pieces == {"snare": "Clap", "open": "Open hat", "perc": "808"}
    assert s.fx == [("snare", "Paring: Snare, Crisp", 0.5), ("lead", "Halo: Heaven's Door", 0.2),
                    ("lead", "Drift: Vinyl", 1.0)]  # fmt: skip
    (plain,) = scores.read(top)
    assert not plain.kit and not plain.pieces and not plain.fx
    for wrong in ("kit Gated Kit", "kit [Gated Kit]", "kit [A: B] snare=Gong",
                  "kit [A: B] sax=Kick",
                  "fx snare=Halo: Vocal Hall", "fx snare=Halo@0.2", "fx sax=Halo: Vocal Hall@0.2",
                  "fx lead=Halo: Vocal Hall@2", "fx " + "lead=A: B@0.1 " * 4):  # fmt: skip
        with pytest.raises(ValueError, match=r"A, (kit|fx)"):
            scores.read(top + wrong + "\n")


def test_a_kit_that_is_gone_leaves_the_genres_own() -> None:
    assert kits.piece("trap", "kick", "Nobody: Nothing Kit") == kits.piece("trap", "kick")
    assert kits.piece("trap", "kick", "Trapdoor: Trapdoor Kit") == kits.piece("trap", "kick")
    a, b = (kits.piece("trap", "kick", k) for k in
            ("Rain Check: Dusty Kit", "The LangLibrary: Dusty Kit"))  # fmt: skip
    assert a != b and a.is_file() and b.is_file()  # the same name, not the same file


def test_a_table_without_a_genre_has_a_nearest_one() -> None:
    old = {g for g in genres.BY_ID if g not in scores.NEAREST}
    assert len(old) == 13 and set(scores.NEAREST) | old == set(genres.BY_ID)
    assert all(scores.near(g, old) in old for g in [*genres.BY_ID, "polka"])
    for table in (genres.MIX, genres.MIXED, genres.UP, genres.PUSH, kits.GENRES, arrange.FORMS):
        assert set(table) == set(genres.BY_ID)


def test_a_chord_sound_plays_the_chord_that_is_written() -> None:
    s = next(x for x in ALL if x.name == "Velvet Rope")  # its stab has a chord on every key
    p = made(s)
    assert p.rack[6].knobs == {"chord": 0.0} and not p.rack[7].knobs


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
    made = [edits.apply(model.Project(), genres.compose("lofi", seed=n)) for n in range(4)]
    tunes = {str(next(q for q in p.patterns if q.id == "lead").roll) for p in made}
    assert len(tunes) == 4  # another song at every press
    for s in scores.of("lofi"):
        p = edits.apply(model.Project(), genres.compose("lofi", seed=1, score=s.name))
        assert p.arrangements[0].name == s.name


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
