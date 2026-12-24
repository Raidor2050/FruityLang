"""Arrangements: genres differ, shuffles are safe, sections cut cleanly, FL gets them all."""

# pyright: basic

from __future__ import annotations

import copy
import dataclasses
import random

import pytest

from fruitylang.flp import build as B
from fruitylang.flp import facts as F
from fruitylang.studio import arrange, edits, files, genres, mirror, model, scores

needs_fl = pytest.mark.skipif(not genres.assets.fl_install_dir(), reason="needs FL's sounds")


def _loop() -> model.Project:
    """One pattern with everything in it, the way a first loop looks."""
    song = model.Project()
    for n in ("Kick", "Snare", "Hat", "Bass", "Lead"):
        song.rack.append(model.Instrument(name=n, sound="x"))
    song.patterns = [
        model.Pattern(
            id="p", name="Loop", bars=2,
            rows={"0": [100, 0, 0, 0] * 8, "1": ([0] * 4 + [100] + [0] * 3) * 4, "2": [80, 0] * 16},
            roll={"3": [(0, 4, 36, 100), (16, 4, 38, 100)],
                  "4": [(0, 2, 72, 90), (24, 2, 75, 90)]},
        )
    ]  # fmt: skip
    song.clips = [model.Clip(id="c", pattern="p", lane=0, start=0, bars=8)]
    return model.Project.model_validate(song.model_dump())


def _act(song: model.Project, **e: object) -> model.Project:
    return edits.apply(song, [{"do": "arrange", **e}])


def _heard(song: model.Project) -> list[object]:
    return [song.song_bar(b) for b in range(song.length())]


def test_every_form_is_well_written() -> None:
    assert set(arrange.FORMS) == set(genres.BY_ID)
    everything: list[str] = []
    for genre in ("", *arrange.FORMS):
        real = arrange.known(genre).values()
        for text in arrange.forms(genre).values():
            parts = arrange.parse(text)
            assert 24 <= sum(p.bars for p in parts) <= (360 if text in real else 100)
            assert all(set(p.layers) <= set("ktlBfubcm>~") for p in parts)
        everything += arrange.FORMS.get(genre, {}).values()
    assert len(everything) == len(set(everything))


@needs_fl
def test_each_genre_and_each_click_has_its_own_arrangement() -> None:
    shapes = set()
    for genre in genres.BY_ID:
        last, names = "", []
        for seed in range(6):
            song = edits.apply(model.Project(), genres.compose(genre, seed=seed, avoid=last))
            (arr,) = song.arrangements
            assert arr.name != last and song.genre == genre
            assert all(song.song_bar(b) for b in range(song.length())), (genre, arr.name)
            last = arr.name
            names.append(last)
        assert len(set(names)) >= 2  # its written songs take turns, each with its own layout
        for seed in range(4):  # and shuffling goes on from there
            song = edits.apply(song, [{"do": "arrange", "seed": seed}])
            shapes.add((genre, tuple((s.name, s.bars) for s in song.sections)))
    assert len(shapes) > 40


@pytest.mark.parametrize("seed", range(25))
def test_a_loop_becomes_a_song_and_the_loop_stays(seed: int) -> None:
    song = _loop()
    out = _act(song, seed=seed)
    assert out.arrangements[0].name == "Arrangement 1" and len(out.arrangements) == 2
    assert out.pattern("p") == song.pattern("p")
    assert all(_heard(out)), "no silent bars"
    assert len({str(b) for b in _heard(out)}) > 3
    lanes: dict[int, float] = {}
    for c in sorted(out.clips, key=lambda c: c.start):
        assert c.start >= lanes.get(c.lane, 0) - 1e-6, "clips on one track overlap"
        lanes[c.lane] = c.start + c.bars
    again = _act(out, seed=seed + 100)  # replaces the untouched shuffle
    assert len(again.arrangements) == 2 and again.arrangement == out.arrangement
    kept = _act(_act(again, how="keep"), seed=seed)
    assert len(kept.arrangements) == 3
    worked = edits.apply(again, [{"do": "clip", "id": again.clips[0].id, "mute": True}])
    assert len(_act(worked, seed=1).arrangements) == 3
    back = _act(kept, how="open", id="arr1")
    assert (back.clips, back.lanes) == (song.clips, song.lanes)


def test_lengths() -> None:
    for seed in range(30):
        for length, (low, high) in arrange.LENGTHS.items():
            n = _act(_loop(), seed=seed, length=length).length()
            assert low <= n <= high, (seed, length, n)


def test_sections_move_repeat_and_go_without_changing_the_rest() -> None:
    song = _act(_loop(), seed=3, form="Drop first")
    before, secs = _heard(song), arrange.sections(song)
    spans = [before[int(s.start) : int(s.start + s.bars)] for s in secs]

    def flat(x: list[list[object]]) -> list[object]:
        return [b for part in x for b in part]

    moved = _act(song, how="move", section=0, to=2)
    assert _heard(moved) == flat([spans[1], spans[2], spans[0], *spans[3:]])
    twice = _act(song, how="repeat", section=1)
    assert _heard(twice) == flat([*spans[:2], *spans[1:]])
    longer = _act(song, how="double", section=1)
    assert _heard(longer) == _heard(twice) and len(longer.sections) == len(secs)
    half = _act(song, how="halve", section=0)
    assert _heard(half) == flat([spans[0][4:], *spans[1:]])
    gone = _act(song, how="remove", section=1)
    assert _heard(gone) == flat([spans[0], *spans[2:]])
    other = _act(song, how="shuffle", section=1, seed=5)
    now = _heard(other)
    a, z = int(secs[1].start), int(secs[1].start + secs[1].bars)
    assert now[:a] == before[:a] and now[z:] == before[z:] and now[a:z] != before[a:z]
    named = _act(song, how="rename", section=0, name="Boom")
    assert named.sections[0].name == "Boom" and _heard(named) == before


def test_sections_are_found_in_a_hand_made_song() -> None:
    song = edits.apply(
        _loop(),
        [
            {"do": "pattern", "id": "h", "bars": 1, "rows": {"2": "x.x."}},
            {"do": "clip", "id": "c", "start": 4, "bars": 8},
            {"do": "clip", "pattern": "h", "lane": 1, "start": 0, "bars": 8},
        ],
    )
    assert [(s.name, s.start, s.bars) for s in arrange.sections(song)] == [
        ("Intro", 0, 4), ("Main", 4, 4), ("Outro", 8, 4),
    ]  # fmt: skip


def test_automation_is_cut_with_its_section() -> None:
    target = {"on": "mixer", "index": 1, "param": "volume"}
    song = edits.apply(
        _loop(),
        [{"do": "automation", "target": target, "bars": 8, "points": [[0, 0], [16, 1], [32, 1]]}],
    )
    song.sections = [
        model.Section(name="A", start=0, bars=4),
        model.Section(name="B", start=4, bars=4),
    ]
    (auto,) = _act(song, how="move", section=0, to=1).automation
    assert [arrange._value(auto.points, b) for b in (1, 15)] == [1, 1]
    assert arrange._value(auto.points, 24) == pytest.approx(0.5, abs=0.01)


def test_copies_open_rename_and_delete() -> None:
    song = _act(_loop(), how="copy")
    assert [a.name for a in song.arrangements] == ["Arrangement 1", "Arrangement"]
    song = _act(_act(song, how="rename", name="Live"), how="new")
    assert not song.clips and len(song.lanes) == 8
    song = _act(song, how="delete")
    assert song.arrangement == song.arrangements[1].id and song.arrangements[1].name == "Live"
    with pytest.raises(ValueError, match="at least one"):
        _act(_loop(), how="delete")


@needs_fl
def test_fl_gets_every_arrangement_and_theirs_come_back() -> None:
    song = edits.apply(model.Project(), genres.compose("trance", seed=2))
    first = song.arrangements[0]
    song = _act(song, seed=4)
    base = files.blank()
    data = B.build(files.to_song(song, base, 138), base, files.blank())
    facts = F.parse(data)
    one, two = facts["arrangements"]
    assert [one["name"], two["name"]] == [a.name for a in song.arrangements]
    assert facts["arrangement"] == two["id"] and one["clips"] != two["clips"]
    assert [m[1] for m in two["marks"]] == [s.name for s in song.sections]

    ids = mirror.ids_of(song, facts)
    ids["tiles"] = mirror.tiles_of(song, facts, ids)
    same, _ids, what = mirror.merge(song, facts, copy.deepcopy(facts), ids)
    assert same == song and not what

    # in FL: open the first one, rename it, mute a clip there, and clone the second
    new = copy.deepcopy(facts)
    new["arrangement"] = one["id"]
    a = new["arrangements"][0]
    a["name"] = "Radio"
    clip = next(c for c in a["clips"] if c[0] == "p")
    clip[6] = True
    new["arrangements"].append({**copy.deepcopy(two), "id": 7, "name": "Clone"})
    after, ids, what = mirror.merge(song, facts, new, ids)
    assert after.arrangement == first.id and after.arrangements[0].name == "Radio"
    assert any(c.mute for c in after.clips) and {"Radio", "Clone"} <= set(what)
    third = after.arrangements[2]
    assert sum(c.bars for c in third.clips) == pytest.approx(sum(c.bars for c in song.clips))
    assert [s.name for s in third.sections] == [s.name for s in song.sections]

    # written again over FL's file, FL's clone keeps the automation it shares
    again = B.take_apart(B.E.parse(B.build(files.to_song(song, base, 138), base, files.blank())))
    known = {aid: int(n) for n, aid in ids["arrs"].items() if int(n) != 7}
    back = F.parse(B.build(files.to_song(song, again, 138, known), again, files.blank()))
    assert [x["clips"] for x in back["arrangements"]] == [x["clips"] for x in facts["arrangements"]]

    gone = copy.deepcopy(new)
    gone["arrangements"].pop(0)
    gone["arrangement"] = two["id"]
    last, _ids, _what = mirror.merge(after, new, gone, ids)
    assert [x.name for x in last.arrangements] == [song.arrangements[1].name, "Clone"]


def test_fl_writes_more_about_each_marker() -> None:
    """FL 21.2 adds four events to every marker when it saves: the rest is still read."""
    song = _act(edits.apply(model.Project(), genres.compose("trance", seed=2)), seed=4)
    base = files.blank()
    plain = B.E.parse(B.build(files.to_song(song, base, 138), base, files.blank()))
    want = F.facts(B.take_apart(plain))
    saved: list[B.Event] = []
    inside = False
    for e in plain.events:
        inside = inside or e.id == B.ARRANGEMENT
        saved.append(e)
        if inside and e.id == B.MARK_BOTTOM:
            saved += [B.E.byte(46, 0), B.E.byte(45, 0), B.E.dword(168, 0), B.E.word(101, 0)]
    f = dataclasses.replace(plain, events=saved)
    assert F.facts(B.take_apart(f)) == want and len(want["arrangements"]) == 2
    again = B.build(files.to_song(song, B.take_apart(f), 138), B.take_apart(f), files.blank())
    assert [len(a["marks"]) for a in F.parse(again)["arrangements"]] == [
        len(a["marks"]) for a in want["arrangements"]
    ]


def test_old_songs_still_load() -> None:
    doc = _loop().model_dump()
    for k in ("arrangements", "arrangement", "sections", "take", "genre"):
        doc.pop(k)
    song = model.Project.model_validate(doc)
    assert [a.id for a in song.arrangements] == ["arr1"] and song.clips


def test_a_shuffle_is_repeatable() -> None:
    a, b = (
        arrange.vary(arrange.parse(arrange.ANY["Slow burn"]), random.Random(4), "long")
        for _ in "ab"
    )
    assert a == b


def test_every_genre_says_how_released_tracks_are_arranged() -> None:
    for genre in arrange.FORMS:
        out = arrange.listing(genre)
        real = out["real"]
        if genre == "cinematic":  # nobody measured film music, and nothing measured is like it
            assert real is None and not arrange.known(genre)
            continue
        assert real and real["forms"] and real["facts"] and real["by"], genre
        ours = {*arrange.FORMS[genre], *arrange.ANY}
        assert not ours & set(arrange.known(genre)), genre  # none hides another
        if real.get("guide"):
            continue
        assert real["close"] or genre not in scores.NEAREST  # it says it is only the closest
        assert real["tracks"] >= 9 and sum(f["share"] for f in real["forms"]) <= 101
        for f in real["forms"]:
            assert f["like"] and f["bars"] == sum(p[1] for p in f["parts"]), f["name"]
    assert arrange.listing("")["real"] is None


def test_a_measured_form_keeps_its_proportions_when_shortened() -> None:
    parts = arrange.parse(arrange.known("techno")["Two drops"])
    less = arrange.shorter(parts, 72)
    assert [p.name for p in less] == [p.name for p in parts]
    assert sum(p.bars for p in less) <= 72 < sum(p.bars for p in parts)
    assert all(p.bars % 4 == 0 for p in less)
