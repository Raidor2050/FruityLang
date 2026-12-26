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


ON = " on the main playlist"


def quiet(desk: Desk) -> set[str]:
    """The channels that can't be heard anywhere."""
    s, off = desk.project, model.silent_lanes(desk.project.lanes)
    loud = {
        ch
        for c in s.clips
        if not c.mute and c.lane not in off and (p := s.pattern(c.pattern))
        for ch in mainlist.heard_in(p)
    }
    every = {ch for c in s.clips if (p := s.pattern(c.pattern)) for ch in mainlist.heard_in(p)}
    return {s.rack[ch].name.split()[-1].lower() for ch in every - loud}


def test_everything_but_leaves_that_alone(song: Desk) -> None:
    before = song.project
    out = say(song, "mute everything but the bass" + ON)
    assert out["said"] == "Everything but the bass: muted"
    left = quiet(song)
    assert "bass" not in left and {"kick", "lead"} <= left

    song.project = before
    say(song, "delete everything except the drums" + ON)
    names = {song.project.rack[ch].name for c in song.project.clips
             for ch in mainlist.heard_in(song.project.pattern(c.pattern))}  # fmt: skip
    assert names and not any("bass" in n.lower() or "lead" in n.lower() for n in names)

    song.project = before
    with pytest.raises(ValueError, match="Guitar"):  # it isn't there: nothing goes quiet
        say(song, "mute everything but the guitar" + ON)
    assert song.project is before


def test_everything_but_one_track(song: Desk) -> None:
    lane = min(c.lane for c in song.project.clips)
    say(song, f"delete everything except track {lane + 1}" + ON)
    assert {c.lane for c in song.project.clips} == {lane}


def test_louder_all_but_one(song: Desk) -> None:
    was = {c.name: c.volume for c in song.project.rack}
    say(song, "turn everything down except the kick" + ON)
    now = {c.name: c.volume for c in song.project.rack}
    kick = next(n for n in was if "kick" in n.lower())
    bass = next(n for n in was if "bass" in n.lower())
    assert now[kick] == was[kick]
    assert (now[bass] or 0) < (was[bass] or 0.78)


def kicks(desk: Desk) -> int:
    s = desk.project
    pats = {c.pattern for c in s.clips}
    return sum(bool(v) for p in s.patterns if p.id in pats for k, r in p.rows.items()
               if "kick" in s.rack[int(k)].name.lower() for v in r)  # fmt: skip


def test_every_second_kick(song: Desk) -> None:
    n = kicks(song)
    say(song, "remove every second kick" + ON)
    assert kicks(song) == n / 2


def test_for_four_bars(song: Desk) -> None:
    before = song.project
    for text, more in (("drop the drums for four bars", {"at": 4}), ("drop the drums from bar 5 for four bars", {})):  # fmt: skip
        song.project = before
        say(song, text + ON, **more)
        gone = [c for c in song.project.clips if c.start < 8 and c.start + c.bars > 4
                and any("kick" in song.project.rack[ch].name.lower()
                        for ch in mainlist.heard_in(song.project.pattern(c.pattern)))]  # fmt: skip
        assert not gone
        assert kicks(song)  # they come back after it
    song.project = before
    with pytest.raises(ValueError, match="From where"):
        say(song, "drop the drums for four bars" + ON)


def test_a_bar_copied_takes_the_place_of_the_other(song: Desk) -> None:
    say(song, "remove the lead in bar 2" + ON)
    assert not any(a <= 1 < a + n for a, n in row(song, "Lead"))
    say(song, "copy the first bar to the second" + ON)
    assert any(abs(a - 1) < 1e-6 for a, _ in row(song, "Lead"))
    drums_ = [c for c in song.project.clips if abs(c.start - 1) < 1e-6]
    assert len({c.lane for c in drums_}) == len(drums_)  # nothing twice


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("too much bass", {"act": "change", "how": "quieter", "parts": ["bass"]}),
        ("not enough bass", {"act": "change", "how": "louder", "parts": ["bass"]}),
        ("make the kick louder than the snare", {"act": "change", "how": "louder", "parts": ["kick"]}),
        ("replace the snare with a rimshot", {"act": "change", "how": "sound", "parts": ["snare"], "what": "rim"}),
        ("add a guitar solo", {"act": "add", "parts": ["guitar"]}),
        ("solo the guitar", {"act": "solo", "parts": ["guitar"]}),
        ("play the chords as an arpeggio", {"act": "change", "how": "broken", "parts": ["chords"]}),
        ("play the drop", {"act": "play"}),
        ("no swing", {"act": "change", "how": "swing"}),
        ("move the bass up an octave", {"act": "change", "how": "octave", "parts": ["bass"]}),
        ("move the lead up two semitones", {"act": "change", "how": "transpose", "value": 2.0}),
        ("transpose the drop up two semitones", {"act": "change", "how": "transpose"}),
        ("open hat on the offbeat", {"act": "add", "parts": ["open"], "hits": "2,6,10,14"}),
        ("put a crash on the first beat", {"act": "add", "parts": ["impact"], "window": {"from": 0, "to": 4}}),
        ("make the bass follow the kick", {"act": "change", "how": "lock", "parts": ["bass"]}),
        ("no", {"act": "instead"}),
    ],
)  # fmt: skip
def test_what_was_misread_there(said: str, want: dict) -> None:
    ((cmd, _),) = parse_all(said, main=True)
    assert cmd.do == "main"
    assert {k: cmd.plan.get(k) for k in want} == want


@pytest.mark.parametrize(
    ("said", "do"),
    [("move everything up two semitones", "key"), ("back to how it was", "undo"), ("take that back", "undo")],
)  # fmt: skip
def test_what_is_for_the_whole_song(said: str, do: str) -> None:
    assert [c.do for c, _ in parse_all(said, main=True)] == [do]


def test_the_bass_follows_a_kick_on_another_track(song: Desk) -> None:
    say(song, "make the bass follow the kick" + ON)
    s = song.project
    clip = next(c for c in s.clips if c.lane < len(s.lanes) and s.lanes[c.lane].name == "Bass")
    pat = s.pattern(clip.pattern)
    ch = next(iter(mainlist.heard_in(pat)))
    under = mainlist._heard(s, clip.start, pat.bars, mainlist._kicks)
    want = {n[0] for r in under.roll.values() for n in r}
    assert {n[0] for n in making.notes_of(pat, ch)} == want
