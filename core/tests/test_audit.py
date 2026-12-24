"""Two hands on one song, channels and effects in another order, clips cut in two, swing, a part
of a song, and saved songs put in order."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile
from fastapi.testclient import TestClient

from fruitylang.daemon.server import create_app
from fruitylang.studio import edits, export, here, model, racks
from fruitylang.studio.merge import merge


@pytest.fixture
def studio(alone):
    return alone.studio


@pytest.fixture
def web(alone):
    app = TestClient(create_app(alone, "t"))
    app.headers["X-Fruity-Token"] = "t"
    return app


def said(answer):
    body = answer.json()
    return body.get("result", body)


def song(**more) -> model.Project:
    return model.Project.model_validate(
        {
            "tempo": 120,
            "patterns": [
                {"id": "p1", "name": "Beat", "color": "#ff8a3d", "bars": 1,
                 "rows": {"0": [100] + [0] * 15, "1": [0, 90] + [0] * 14},
                 "roll": {"2": [[0, 4, 60, 100]]}},
                {"id": "p2", "name": "Other", "color": "#ff8a3d", "bars": 2, "roll": {"1": []}},
            ],
            "clips": [{"id": "c1", "pattern": "p1", "lane": 0, "start": 0, "bars": 4}],
            "rack": [{"name": n, "sound": ""} for n in ("Kick", "Hat", "Lead")],
            "automation": [
                {"id": "a1", "name": "x", "lane": 1, "start": 0, "bars": 4,
                 "target": {"on": "channel", "index": 2, "param": "volume"},
                 "points": [[0, 0, 0], [16, 1, 0]]}
            ],
            **more,
        }
    )  # fmt: skip


# ── two hands at once ────────────────────────────────────────────────────


def test_merge_keeps_both_hands():
    base = song().model_dump(mode="json")
    mine, theirs = song().model_dump(mode="json"), song().model_dump(mode="json")
    mine["clips"][0]["start"] = 2
    mine["rack"][0]["mute"] = True
    theirs["tempo"] = 140
    theirs["rack"][1]["volume"] = 0.5
    theirs["clips"].append({**theirs["clips"][0], "id": "c2", "start": 8})
    theirs["patterns"][0]["roll"]["2"].append([8, 4, 64, 100])
    both = merge(base, theirs, mine)
    assert both["tempo"] == 140 and both["clips"][0]["start"] == 2
    assert [c["id"] for c in both["clips"]] == ["c1", "c2"]
    assert both["rack"][0]["mute"] and both["rack"][1]["volume"] == 0.5
    assert len(both["patterns"][0]["roll"]["2"]) == 2
    model.Project.model_validate(both)


def test_merge_lets_what_was_deleted_stay_deleted():
    base = {"clips": [{"id": "a", "n": 1}, {"id": "b", "n": 1}], "rows": {"0": [1], "1": [2]}}
    mine = {"clips": [{"id": "b", "n": 1}], "rows": {"0": [1], "1": [2]}}
    theirs = {"clips": [{"id": "a", "n": 1}, {"id": "b", "n": 2}], "rows": {"0": [1]}}
    assert merge(base, theirs, mine) == {"clips": [{"id": "b", "n": 2}], "rows": {"0": [1]}}


def test_a_page_that_saves_an_older_copy_takes_nothing_back(web, studio):
    studio.put(song().model_dump(mode="json"))
    look = said(web.get("/api/v1/studio/look"))
    studio.edit([{"do": "song", "tempo": 99}])  # somebody else, meanwhile
    mine = look["song"]
    mine["name"] = "Mine"
    r = said(web.put(f"/api/v1/studio?base={look['base']}", json=mine))
    assert r["merged"] and studio.project.tempo == 99 and studio.project.name == "Mine"
    # the page goes on from its own copy before it has taken in the other change
    mine["key"] = "A minor"
    r = said(web.put(f"/api/v1/studio?base={r['base']}", json=mine))
    assert studio.project.tempo == 99 and studio.project.key == "A minor"


def test_a_late_save_never_lands_in_another_song(web, studio):
    studio.put(song().model_dump(mode="json"))
    look = said(web.get("/api/v1/studio/look"))
    studio.new()
    r = said(web.put(f"/api/v1/studio?base={look['base']}", json=look["song"]))
    assert r["other"] and not studio.project.clips
    assert said(web.get("/api/v1/studio/look"))["opened"] != look["opened"]


# ── the rack ─────────────────────────────────────────────────────────────


def test_a_channel_that_moves_takes_everything_along():
    p = song(links=[{"id": "l", "dev": "x", "kind": "cc", "ch": 0, "n": 1, "to": "ch:2:volume"},
                    {"id": "m", "dev": "x", "kind": "cc", "ch": 0, "n": 2,
                     "to": "knob:ch:0:cutoff"}])  # fmt: skip
    q = edits.apply(p, [{"do": "move_channel", "index": 2, "to": 0}])
    assert [r.name for r in q.rack] == ["Lead", "Kick", "Hat"]
    pat = q.patterns[0]
    assert pat.roll["0"][0][2] == 60 and pat.rows["1"][0] == 100 and pat.rows["2"][1] == 90
    assert q.automation[0].target.index == 0
    assert [x.to for x in q.links] == ["ch:0:volume", "knob:ch:1:cutoff"]


def test_a_channel_removed_is_gone_everywhere():
    p = song(links=[{"id": "l", "dev": "x", "kind": "cc", "ch": 0, "n": 1, "to": "ch:2:volume"}])
    q = edits.apply(p, [{"do": "remove_channel", "index": 2}])
    assert len(q.rack) == 2 and not q.automation and not q.links and not q.patterns[0].roll
    q = edits.apply(p, [{"do": "remove_channel", "index": 0}])
    assert q.patterns[0].rows["0"][1] == 90 and q.automation[0].target.index == 1
    with pytest.raises(ValueError, match="no channel"):
        edits.apply(p, [{"do": "remove_channel", "index": 9}])


def test_a_channel_copied_plays_nothing_yet():
    q = edits.apply(
        song(), [{"do": "copy_channel", "index": 0}, {"do": "copy_channel", "index": 0}]
    )
    assert [r.name for r in q.rack] == ["Kick", "Kick 3", "Kick 2", "Hat", "Lead"]
    assert set(q.patterns[0].rows) == {"0", "3"} and set(q.patterns[0].roll) == {"4"}


def test_solo_puts_the_mutes_back():
    p = song()
    p.rack[1].mute = True
    racks.solo(p, 0, True)
    assert [r.mute for r in p.rack] == [False, True, True]
    racks.solo(p, 1, True, also=True)
    assert [r.mute for r in p.rack] == [False, False, True]
    racks.solo(p, 0, False, also=True)
    racks.solo(p, 1, False)
    assert [r.mute for r in p.rack] == [False, True, False] and not any(r.solo for r in p.rack)


# ── effects ──────────────────────────────────────────────────────────────


def chain(p: model.Project, insert: str) -> list[str]:
    s = p.mixer[insert].effects
    return [fx.name for k in sorted(s, key=int) if (fx := s[k])]


def with_effects() -> model.Project:
    fx = lambda n: {"name": n, "preset": n}  # noqa: E731
    return song(
        mixer={"1": {"effects": {"0": fx("A"), "1": fx("B"), "2": fx("C")}},
               "2": {"effects": {"0": fx("D")}}},
        automation=[{"id": "a", "name": "x", "lane": 1, "start": 0, "bars": 4,
                     "target": {"on": "effect", "index": 1, "slot": 2, "param": 3},
                     "points": [[0, 0, 0], [16, 1, 0]]}],
    )  # fmt: skip


def test_effects_change_places_with_their_automation():
    q = edits.apply(
        with_effects(),
        [{"do": "move_effect", "insert": 1, "slot": 2, "to_insert": 1, "to_slot": 0}],
    )
    assert chain(q, "1") == ["C", "A", "B"] and q.automation[0].target.slot == 0
    q = edits.apply(
        q, [{"do": "move_effect", "insert": 1, "slot": 0, "to_insert": 1, "to_slot": 2}]
    )
    assert chain(q, "1") == ["A", "C", "B"] and q.automation[0].target.slot == 1
    q = edits.apply(q, [{"do": "move_effect", "insert": 1, "slot": 1, "to_insert": 2}])
    assert chain(q, "1") == ["A", "B"] and chain(q, "2") == ["D", "C"]
    assert (q.automation[0].target.index, q.automation[0].target.slot) == (2, 1)
    q = edits.apply(
        q, [{"do": "copy_effect", "insert": 1, "slot": 0, "to_insert": 2, "to_slot": 0}]
    )
    assert chain(q, "1") == ["A", "B"] and chain(q, "2") == ["A", "D", "C"]


# ── swing, cuts and parts ────────────────────────────────────────────────


def test_swing_moves_every_second_16th():
    p = song(swing=1)
    straight = {(e[2], round(e[0], 4)) for e in here.events(song(), "p1")[0]}
    late = {(e[2], round(e[0], 4)) for e in here.events(p, "p1")[0]}
    assert (1, 0.25) in straight and (1, 0.375) in late and (0, 0.0) in late
    again = export.baked(p)
    assert again.swing == 0 and here.events(again, "p1")[0] == here.events(p, "p1")[0]


@pytest.fixture
def take(tmp_path: Path) -> str:
    here._seconds.cache_clear()
    path = tmp_path / "take.wav"
    soundfile.write(path, np.zeros((44100 * 8, 2), np.float32), 44100)
    return str(path)


def recorded(take: str, clips: list[dict]) -> model.Project:
    return model.Project.model_validate(
        {"tempo": 120, "patterns": [{"id": "p", "name": "Take", "color": "#ff8a3d", "bars": 4,
                                     "rows": {"0": [100] + [0] * 63}}],
         "rack": [{"name": "Take", "sound": take, "volume": 0.5}],
         "clips": [{"id": f"c{i}", "pattern": "p", "lane": 0, **c} for i, c in enumerate(clips)]}
    )  # fmt: skip


def test_a_recording_cut_in_two_goes_on_where_it_was(take):
    whole = recorded(take, [{"start": 0, "bars": 4}])
    assert not here.pieces(whole) and len(here.events(whole)[0]) == 1
    cut = recorded(take, [{"start": 0, "bars": 1.5}, {"start": 1.5, "bars": 2.5, "offset": 1.5}])
    some = here.pieces(cut)
    assert [(o.start, o.bars, o.offset, o.volume) for o in some] == [
        (0, 1.5, 0, 0.5), (1.5, 2.5, 1.5, 0.5)
    ]  # fmt: skip
    assert [e[2] for e in here.events(cut)[0]] == [1, 2]  # as audio lying there, not as a hit


def test_a_part_of_a_song_begins_at_its_first_bar():
    p = song()
    p.clips.append(model.Clip(id="c2", pattern="p2", lane=1, start=3, bars=2))
    q = export.part(p, 2, 2)
    assert [(c.start, c.bars, c.offset) for c in q.clips] == [(0, 2, 0), (1, 1, 0)]
    a = q.automation[0]
    assert a.start == 0 and a.bars == 2 and a.points[0][1] == pytest.approx(0.5)
    assert p.clips[0].bars == 4  # the song itself stays


# ── saved songs ──────────────────────────────────────────────────────────


def test_saved_songs_can_be_renamed_copied_deleted_and_brought_back(web, studio):
    studio.put(song(name="One").model_dump(mode="json"))
    web.post("/api/v1/project/save", json={})
    path = studio.songbox.path

    def act(do: str, at: str, **more):
        return web.post("/api/v1/project/file", json={"path": at, "do": do, **more})

    copy = said(act("copy", path))
    assert copy["name"] == "One copy"
    new = said(act("rename", path, name="Two"))
    assert studio.project.name == "Two" and not studio.songbox.changed()
    assert act("rename", copy["path"], name="Two").status_code >= 400
    gone = said(act("delete", new["path"]))
    assert "Deleted" in gone["path"] and not Path(new["path"]).exists()
    names = [s["name"] for s in said(web.get("/api/v1/project/list"))["songs"]]
    assert names == ["One copy"]
    assert said(act("restore", gone["path"]))["name"] == "Two"
    assert said(web.get("/api/v1/project/list"))["songs"][0]["when"] > 0
    outside = Path(copy["path"]).parent.parent / "x.flang"
    outside.write_text("{}")
    assert act("delete", str(outside)).status_code >= 400 and outside.exists()
