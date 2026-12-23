# ruff: noqa: E501 -- what people say
"""The Create tab and the main playlist: what is meant for which, and what it does there."""

# pyright: basic

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from fruitylang.studio import create, drums, ears, genres, jam, mainlist, mainsay, making, model
from fruitylang.studio.create import parse_all


class Desk:
    """As much of the Studio as Create needs."""

    def __init__(self) -> None:
        self.lock, self.project = threading.RLock(), model.Project()

    def put(self, body, **_k):
        self.project = model.Project.model_validate(body)
        return {"rev": 1}


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Desk:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))
    monkeypatch.setattr(drums, "sound", lambda part, genre: tmp_path / f"{genre} {part}.wav")
    monkeypatch.setattr(create, "pick_sound", lambda part, *_a, **_k: f"{part}.fst")
    monkeypatch.setattr(genres, "fader", lambda *_a: 0.7)
    return Desk()


@pytest.fixture
def song(desk: Desk) -> Desk:
    """A loop of drums, bass and lead: 16 bars of A and 8 of a drop on the main playlist, and a
    loop of two sections in Create again."""
    made = create.add_drums(desk, {"parts": ["kick", "snare", "hats"]})
    for part in ("bass", "lead"):
        making.write(desk, {"pattern": made["pattern"], "part": part, "said": f"add a {part}"})
    jam.change(desk, {"do": "new", "from": made["pattern"], "kind": "drop"})
    jam.send(desk, {})
    first = jam.change(desk, {"do": "new", "kind": "intro"})["pattern"]
    create.add_drums(desk, {"parts": ["clap"], "pattern": first})
    jam.change(desk, {"do": "new", "from": first, "kind": "verse"})
    return desk


def say(desk: Desk, text: str, **more) -> dict:
    out: dict = {}
    for cmd, _ in parse_all(text):
        assert cmd.do == "main", (text, cmd)
        out = mainlist.act(desk, {"plan": cmd.plan, **more})
    return out


def row(desk: Desk, name: str) -> list[tuple[float, float]]:
    s = desk.project
    lanes = {i for i, x in enumerate(s.lanes) if x.name == name}
    return sorted((c.start, c.bars) for c in s.clips if c.lane in lanes)


def marks(desk: Desk) -> list[tuple[str, float, float]]:
    return [(s.name, s.start, s.bars) for s in desk.project.sections]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("on the main playlist, move the drums to bar 9", {"act": "move", "to": {"bar": 8}, "parts": ["drums"]}),
        ("move the bass four bars later on the main playlist", {"act": "move", "by": 4, "parts": ["bass"]}),
        ("move the lead to track 6 on the main playlist", {"act": "move", "track": 5, "parts": ["lead"]}),
        ("quantize the main playlist", {"act": "quantize", "grid": 0}),
        ("snap the drums on the main playlist to 2 bars", {"act": "quantize", "grid": 2, "parts": ["drums"]}),
        ("quantize the main playlist to beats", {"act": "quantize", "grid": 0.25}),
        ("quantize the notes of the bass on the main playlist", {"act": "change", "how": "tight", "parts": ["bass"]}),
        ("send this loop to the main playlist", {"act": "send", "only": True}),
        ("put the drums at bar 9 on the main playlist", {"act": "move", "to": {"bar": 8}, "parts": ["drums"]}),
        ("copy the drums to the main playlist", {"act": "send", "only": True, "parts": ["drums"]}),
        ("clear the main playlist", {"act": "remove", "all": True}),
        ("play the main playlist", {"act": "play", "to": None}),
        ("no, on the main playlist", {"act": "instead"}),
        ("extend the drums to the end on the main playlist", {"act": "length", "until": -1, "parts": ["drums"]}),
        ("move it to bar twenty five on the main playlist", {"act": "move", "to": {"bar": 24}, "this": True}),
    ],
)  # fmt: skip
def test_what_is_meant_there(text: str, want: dict) -> None:
    cmds = parse_all(text)
    assert len(cmds) == 1
    assert cmds[0][0].plan == want


@pytest.mark.parametrize(
    ("text", "do"),
    [
        ("quantize", "tight"),
        ("mute the drums", "mute"),
        ("add hats", "add"),
        ("make the bass louder", "louder"),
        ("mute the drums in this loop", "mute"),
        ("tempo 140 on the main playlist", "tempo"),
        ("undo", "undo"),
        ("swap the verse and the intro", "sections"),
        ("move the verse before the intro", "sections"),
    ],
)
def test_the_rest_stays_with_the_loop(text: str, do: str) -> None:
    cmds = parse_all(text)
    assert [c.do for c, _ in cmds] == [do]


def test_the_loop_and_the_main_playlist_in_one_sentence() -> None:
    got = parse_all(
        "on the main playlist mute the drums and move the lead to bar 5, then in this loop add hats"
    )
    assert [c.do for c, _ in got] == ["main", "main", "add"]
    ((one, _),) = parse_all("mute the drums and the bass on the main playlist")
    assert one.plan == {"act": "mute", "parts": ["drums", "bass"]}


def test_the_name_at_the_end_is_for_the_whole_sentence() -> None:
    got = parse_all("mute the drums and move the lead to bar 5 on the main playlist")
    assert [c.plan["act"] for c, _ in got] == ["mute", "move"]
    assert [c.do for c, _ in parse_all("add hats and send it to the main playlist")] == [
        "add",
        "send",
    ]
    assert [c.do for c, _ in parse_all("add hats and quantize the main playlist")] == [
        "add",
        "main",
    ]
    ((one, _),) = parse_all("swap the first drop and the start on the main playlist")
    assert [s["section"] for s in one.plan["sections"]] == ["drop", "intro"]


def test_a_place_without_the_name_is_asked_about() -> None:
    for text in ("move the drums to bar 5", "quantize the playlist"):
        assert parse_all(text)[0][0].plan["ask"] is True


def test_nothing_happens_before_the_name_is_heard() -> None:
    p = ears.Phrase()
    assert p.hear("mute the drums and the bass", False, 1.0) == []
    got = p.hear("mute the drums and the bass on the main playlist", True, 1.2)
    assert [c.do for c in got] == ["main"]
    p.reset()
    assert [c.do for c in p.hear("mute the drums and add a clap", False, 2.0)] == ["mute"]


def test_move_and_quantize(song: Desk) -> None:
    assert (
        say(song, "move the bass half a bar later on the main playlist")["said"]
        == "Bass: 2 beats later"
    )
    assert row(song, "Bass") == [(0.5, 24)]
    out = say(song, "quantize the main playlist")
    assert (out["said"], row(song, "Bass")) == ("Everything: 1 clip onto whole bars", [(1, 24)])
    assert not say(song, "quantize the main playlist")["changed"]
    say(song, "main playlist: move the bass 4 bars later and move the drums to bar 9")
    assert (row(song, "Bass"), row(song, "Drums")) == ([(5, 24)], [(8, 24)])
    assert [j.name for j in song.project.jam] == ["Intro", "Verse"]


def test_what_it_was_moved_on_is_kept(song: Desk) -> None:
    out = say(song, "copy the bass to bar 17 on the main playlist")
    assert "track 4" in out["small"]
    assert row(song, "Bass") == [(0, 24), (16, 24)]
    with pytest.raises(ValueError, match="512"):
        say(song, "move the bass 500 bars later on the main playlist")


def test_tracks_change_places(song: Desk) -> None:
    say(song, "move the lead up a track on the main playlist")
    assert [x.name for x in song.project.lanes[:3]] == ["Drums", "Lead", "Bass"]
    assert row(song, "Lead") == row(song, "Bass") == [(0, 24)]


def test_sections(song: Desk) -> None:
    say(song, "swap the drop and section a on the main playlist")
    assert marks(song) == [("Drop", 0, 8), ("A", 8, 16)]
    say(song, "repeat the drop on the main playlist")
    assert marks(song) == [("Drop", 0, 8), ("Drop", 8, 8), ("A", 16, 16)]
    say(song, "remove the second drop from the main playlist")
    say(song, "move the drop to the end of the main playlist")
    assert marks(song) == [("A", 0, 16), ("Drop", 16, 8)]
    with pytest.raises(ValueError, match="no chorus"):
        say(song, "play the main playlist from the chorus")


def test_a_part_of_a_clip_gets_its_own(song: Desk) -> None:
    say(song, "take the hats out of the drop on the main playlist")
    song_ = song.project
    first, second = (
        song_.pattern(c.pattern) for c in sorted(song_.clips, key=lambda c: c.start) if c.lane == 0
    )
    assert len(first.channels()) == 3
    assert len(second.channels()) == 2
    say(song, "mute the lead in the drop on the main playlist")
    assert [c.mute for c in sorted(song_.clips, key=lambda c: c.start) if c.lane == 2] == [
        False,
        False,
    ]
    assert sum(c.mute for c in song.project.clips) == 1


def test_a_muted_track_stays_quiet_when_it_moves(song: Desk) -> None:
    say(
        song,
        "mute the drums on the main playlist and move the drums to track 9 on the main playlist",
    )
    s = song.project
    assert all(s.lanes[c.lane].mute or c.mute for c in s.clips if s.lanes[c.lane].name == "Drums")
    say(song, "unmute the drums on the main playlist")
    assert not any(c.mute or s2.mute for c in song.project.clips for s2 in song.project.lanes)


def test_length_gaps_and_loop(song: Desk) -> None:
    assert (
        say(song, "make the bass 8 bars long on the main playlist")["said"] == "Bass: 8 bars long"
    )
    say(song, "extend the bass to bar 13 on the main playlist")
    assert row(song, "Bass") == [(0, 12)]
    say(song, "make the main playlist 32 bars long")
    assert song.project.length() == 32
    say(song, "move everything on the main playlist 4 bars later and close the gaps")
    assert min(c.start for c in song.project.clips) == 0
    say(song, "loop the drop on the main playlist")
    assert song.project.span == (16, 8)


def test_new_parts_are_for_the_main_playlist_alone(song: Desk) -> None:
    before = [song.project.pattern(j.pattern).model_dump() for j in song.project.jam]
    say(song, "add a pad to the drop on the main playlist")
    assert row(song, "Pad") == [(16, 8)]
    say(song, "add drums at bar 25 on the main playlist")
    assert (24, 4) in row(song, "Drums")
    say(song, "raise the lead an octave in the drop on the main playlist")
    assert [song.project.pattern(j.pattern).model_dump() for j in song.project.jam] == before


def test_a_pattern_both_use_is_copied_before_it_changes(song: Desk) -> None:
    lead = next(c for c in song.project.clips if c.lane == 2)
    song.project.jam[0].pattern = lead.pattern
    was = song.project.pattern(lead.pattern).model_dump()
    say(song, "reverse the lead on the main playlist")
    assert song.project.pattern(was["id"]).model_dump() == was
    assert next(c for c in song.project.clips if c.id == lead.id).pattern != was["id"]


def test_the_picked_clip(song: Desk) -> None:
    lead = next(c for c in song.project.clips if c.lane == 2)
    say(song, "move it to bar 9 on the main playlist", selected=[lead.id])
    assert row(song, "Lead") == [(8, 24)]
    with pytest.raises(ValueError, match="Click a clip"):
        say(song, "move it to bar 9 on the main playlist")


def test_send_to_a_place(song: Desk) -> None:
    pid = song.project.jam[0].pattern
    ((cmd, _),) = parse_all("send this loop to the main playlist before the drop")
    jam.send(song, {"pattern": pid, "at": cmd.plan["to"]})
    assert sorted(marks(song), key=lambda m: m[1]) == [
        ("A", 0, 16),
        ("Intro", 16, 8),
        ("Drop", 24, 8),
    ]
    assert row(song, "Bass") == [(0, 16), (24, 8)]
    assert len(song.project.jam) == 2


def test_the_create_playlist_has_its_own_order(song: Desk) -> None:
    clips = [c.model_dump() for c in song.project.clips]
    for text, want in (
        ("move the verse before the intro", [("Verse", 4), ("Intro", 4)]),
        ("swap the verse and the intro", [("Intro", 4), ("Verse", 4)]),
        ("play the intro two times", [("Intro", 2), ("Verse", 4)]),
        ("remove the verse section", [("Intro", 2)]),
    ):
        jam.change(song, {"do": "arrange", "plan": parse_all(text)[0][0].plan})
        assert [(j.name, j.times) for j in song.project.jam] == want
    assert [c.model_dump() for c in song.project.clips] == clips


def test_every_plan_is_known() -> None:
    assert set(mainsay.CHANGES) == {*mainlist.SOUND, *mainlist.NOTES}
