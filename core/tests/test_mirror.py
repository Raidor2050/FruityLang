"""What's changed in FL Studio shows up in the Studio's song."""

# pyright: basic

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from fruitylang.flp import build as B
from fruitylang.flp import facts as F
from fruitylang.studio import edits, files, genres, mirror, model
from fruitylang.studio.service import Studio

pytestmark = pytest.mark.skipif(not genres.assets.fl_install_dir(), reason="needs FL's template")


def _song() -> model.Project:
    target = {"on": "mixer", "index": 1, "param": "volume"}
    e: list[dict[str, Any]] = [
        {"do": "instrument", "sound": "FL Keys", "name": "Kick"},
        {"do": "instrument", "sound": "FL Keys", "name": "Lead"},
        {"do": "pattern", "id": "a", "name": "Beat", "bars": 1, "rows": {"0": "x...x...x...x..."}},
        {"do": "pattern", "id": "b", "name": "Tune", "bars": 2,
         "roll": {"1": [[0, 4, [60, 64], 90]]}},
        {"do": "clip", "id": "c1", "pattern": "a", "lane": 0, "start": 0, "bars": 4},
        {"do": "clip", "id": "c2", "pattern": "b", "lane": 1, "start": 0, "bars": 2},
        {"do": "automation", "id": "x", "name": "Fade", "lane": 2, "target": target,
         "points": [[0, 0], [8, 1]]},
    ]  # fmt: skip
    return edits.apply(model.Project(), e)


def _written(song: model.Project) -> tuple[F.Facts, dict[str, Any]]:
    data = B.build(files.to_song(song, files.blank(), 120), files.blank(), files.blank())
    facts = F.parse(data)
    ids = mirror.ids_of(song, facts)
    ids["tiles"] = mirror.tiles_of(song, facts, ids)
    return facts, ids


def test_nothing_changed_changes_nothing() -> None:
    song = _song()
    facts, ids = _written(song)
    after, _ids, what = mirror.merge(song, facts, copy.deepcopy(facts), ids)
    assert not what and after == song
    assert facts["channels"][2]["points"] == [[0.0, 0.0, 0.0], [8.0, 1.0, 0.0]]


def test_notes_steps_and_names() -> None:
    song = _song()
    old, ids = _written(song)
    new = copy.deepcopy(old)
    kick, lead = (str(c["id"]) for c in old["channels"][:2])
    new["patterns"]["1"]["notes"][kick].append([6.0, 0.0, 60, 100])  # a step, ticked in FL
    new["patterns"]["2"]["notes"][lead].append([8.0, 6.0, 72, 80])
    new["patterns"]["2"]["name"] = "Melody"
    new["patterns"]["3"] = {"name": "", "color": "", "notes": {kick: [[0.0, 0.0, 60, 100]]}}
    new["tempo"] = 128.0
    after, ids, what = mirror.merge(song, old, new, ids)
    assert [i for i, v in enumerate(after.patterns[0].rows["0"]) if v] == [0, 4, 6, 8, 12]
    assert after.patterns[1].roll["1"][-1] == (8.0, 6.0, 72, 80)
    assert after.patterns[1].name == "Melody" and after.tempo == 128
    assert after.patterns[2].name == "Pattern 3" and after.patterns[2].rows["0"][0] == 100
    assert ids["patterns"]["3"] == after.patterns[2].id
    assert {"Tempo", "Beat", "Melody", "Pattern 3"} == set(what)


def test_clips_move_mute_and_go_and_our_own_edits_stay() -> None:
    song = _song()
    old, ids = _written(song)
    ours = edits.apply(song, [{"do": "clip", "id": "c1", "start": 8}])  # not in FL yet
    new = copy.deepcopy(old)
    for c in new["clips"]:
        if c[0] == "p" and c[1] == 2:
            c[2], c[3] = 5, 4.0  # dragged to track 6, bar 5
    new["clips"].append(["p", 1, 3, 2.0, 1.0, 0.0, True])  # drawn, then muted
    after, ids, _ = mirror.merge(ours, old, new, ids)
    clips = {c.id: c for c in after.clips}
    assert (clips["c2"].lane, clips["c2"].start, clips["c2"].bars) == (5, 4, 2)
    assert clips["c1"].start == 8
    (drawn,) = [c for c in after.clips if c.id not in ("c1", "c2")]
    assert (drawn.pattern, drawn.lane, drawn.mute) == ("a", 3, True)
    gone = copy.deepcopy(new)
    gone["clips"][:] = [c for c in gone["clips"] if not (c[0] == "p" and c[1] == 2)]
    last, _, _ = mirror.merge(after, new, gone, ids)
    assert "c2" not in {c.id for c in last.clips} and "c1" in {c.id for c in last.clips}


def _saved_by_fl(facts: F.Facts) -> F.Facts:
    """What FL 21 does to clips that follow their pattern: it measures the pattern itself."""
    new = copy.deepcopy(facts)
    for arr in new["arrangements"]:
        for c in arr["clips"]:
            if c[0] == "p":
                notes = new["patterns"][str(c[1])]["notes"].values()
                c[4] = float(F.reach((x[0] + x[1]) / 16 for row in notes for x in row))
        arr["clips"].sort()
    return F.view(new, new["arrangement"])


def test_fl_measuring_a_pattern_again_changes_no_clips() -> None:
    """A one-bar pattern whose last note rings over the bar line is two bars to FL, and four bars
    with three filled are three. Files from before 0.9.6 let FL decide: saving broke the song."""
    song = edits.apply(_song(), [
        {"do": "pattern", "id": "a", "bars": 1, "roll": {"0": [[15, 2, 60, 100]]}},
        {"do": "pattern", "id": "b", "bars": 4},
        {"do": "clip", "id": "c2", "pattern": "b", "lane": 1, "start": 0, "bars": 8},
    ])  # fmt: skip
    old, ids = _written(song)
    for row in old["patterns"]["1"]["notes"].values():
        assert row[0][1] == 1.0  # cut at the pattern's end since 0.9.7
        row[0][1] = 2.0
    saved = _saved_by_fl(old)
    assert [c[4] for c in saved["clips"] if c[0] == "p"] == [2.0] * 4 + [3.0] * 2
    assert mirror.merge(song, old, saved, ids)[0].clips != song.clips  # the bug, as it was
    settled = mirror.as_written(old, saved)
    assert settled["clips"] == old["clips"]
    after, _ids, what = mirror.merge(song, old, settled, ids)
    assert not what and after == song


def test_clips_changed_by_hand_in_fl_still_count() -> None:
    song = _song()
    old, ids = _written(song)
    new = copy.deepcopy(old)
    lead = str(old["channels"][1]["id"])
    new["patterns"]["2"]["notes"][lead].append([40.0, 4.0, 60, 100])  # a third bar, made in FL
    new = mirror.as_written(old, _saved_by_fl(new))
    after, _ids, _what = mirror.merge(song, old, new, ids)
    assert next(c for c in after.clips if c.id == "c2").bars == 3


def test_shortening_one_repeat_keeps_the_rest_together() -> None:
    song = _song()
    old, ids = _written(song)
    new = copy.deepcopy(old)
    new["clips"][:] = [c for c in new["clips"] if not (c[0] == "p" and c[1] == 1 and c[3] == 3.0)]
    after, _, _ = mirror.merge(song, old, new, ids)
    (beat,) = [c for c in after.clips if c.pattern == "a"]
    assert (beat.id, beat.start, beat.bars) == ("c1", 0, 3)


def test_channels_tracks_automation_and_mixer() -> None:
    song = _song()
    old, ids = _written(song)
    new = copy.deepcopy(old)
    kick, lead, fade = new["channels"]
    lead["name"], fade["points"] = "Pluck", [[0.0, 1.0, 0.0], [8.0, 0.0, 0.0]]
    added = {**kick, "id": 40, "name": "Clap", "sample": "C:\\clap.wav"}
    new["channels"] = [lead, kick, fade, added]  # moved up, and one new at the end
    new["clips"].append(["c", 40, 6, 1.0, 3.0, 0.0, False])
    new["tracks"][:] = [{"name": "Drums", "on": False}]
    new["inserts"]["1"]["volume"] = 0.5
    after, _, what = mirror.merge(song, old, new, ids)
    assert [r.name for r in after.rack] == ["Pluck", "Kick", "Fade", "Clap"]
    assert "1" in after.patterns[0].rows and "0" in after.patterns[1].roll
    assert after.automation[0].points[0][1] == 1.0
    assert after.lanes[0].name == "Drums" and after.lanes[0].mute
    assert after.mixer["1"].volume == 0.5 and "Clap" in what
    assert [(o.name, o.lane, o.bars) for o in after.outside] == [("Clap", 6, 3)]


def test_a_new_channel_does_not_take_over_an_automation() -> None:
    song = _song()
    old = B.build(files.to_song(song, files.blank(), 120), files.blank(), files.blank())
    for item in song.rack:
        item.fresh = False
    more = edits.apply(song, [{"do": "instrument", "sound": "FL Keys", "name": "Pad"}])
    base = B.take_apart(B.E.parse(old))
    facts = F.parse(B.build(files.to_song(more, base, 120), base, files.blank()))
    assert [(c["name"], c["kind"] == B.AUTOMATION) for c in facts["channels"]] == [
        ("Kick", False), ("Lead", False), ("Pad", False), ("Fade", True)
    ]  # fmt: skip
    fade = facts["channels"][-1]["id"]
    assert [c[1] for c in facts["clips"] if c[0] == "c"] == [fade]


def test_deleting_automation_takes_it_out_of_fl() -> None:
    song = _song()
    old = B.build(files.to_song(song, files.blank(), 120), files.blank(), files.blank())
    ids = mirror.ids_of(song, F.parse(old))
    base = B.take_apart(B.E.parse(old))
    out = files.to_song(song.model_copy(update={"automation": []}), base, 120)
    out.dropped = {int(n) for n in ids["autos"]}
    facts = F.parse(B.build(out, base, files.blank()))
    assert not [c for c in facts["clips"] if c[0] == "c"]


def test_muted_clips_and_tracks_are_written_muted() -> None:
    song = edits.apply(_song(), [{"do": "clip", "id": "c2", "mute": True}])
    song.lanes[0].mute = True
    facts, _ = _written(song)
    assert {c[6] for c in facts["clips"] if c[1] == 2 and c[0] == "p"} == {True}
    assert {c[6] for c in facts["clips"] if c[1] == 1 and c[0] == "p"} == {False}
    assert [t["on"] for t in facts["tracks"][:2]] == [False, True]


def test_live_changes_in_a_linked_fl_reach_the_song(tmp_path: Path) -> None:
    from fruitylang.daemon.engine import Engine, fake_client_factory

    engine = Engine(fake_client_factory(), fake=True, journal_path=tmp_path / "j.db")
    studio = Studio(engine, tmp_path / "current.json")
    said: list[dict[str, Any]] = []
    engine.on_event(lambda _n, e: said.append(e))
    try:
        engine.client()
        first = studio.engine.raw("channels.list", {})[0]["name"]
        studio.project.rack = [model.Instrument(name=first)]
        studio.mirror.step()
        engine.raw("channels.set_name", {"index": 0, "name": "Thump"})
        engine.raw("playlist.set_name", {"index": 2, "name": "Low end"})
        studio.mirror.step()
        assert studio.project.rack[0].name == "Thump" and studio.project.lanes[1].name == "Low end"
        assert [e["what"] for e in said if e.get("event") == "fl"] == [["Thump", "Low end"]]
    finally:
        studio.close()
        engine.close()
