# ruff: noqa: E501 -- songs
"""What to do next: every check finds its fault in a song that has it and not in one that hasn't,
and every change does away with what it is for and touches nothing else."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import dress, edits, fitting, genres, mainlist, model, nextstep, suite

Song = model.Project
KIT = {"Kick": [0, 4, 8, 12], "Snare": [4, 12], "Hat": [0, 2, 4, 6, 8, 10, 12, 14]}
RACK = ("Kick", "Snare", "Hat", "Bass", "Chords", "Lead", "Pad")
KICK, SNARE, HAT, BASS, CHORDS, LEAD, PAD = range(7)
needs_plugins = pytest.mark.skipif(not suite.plugins(), reason="FruityLang's plugins aren't built")


def song(plan: str, genre: str = "house", **over: Any) -> Song:
    """ "cp 8 | dbcl 16": what plays for how many bars. d drums, D drums with another ending, b bass,
    c chords, l lead, p pad. Mixed, with a limiter."""
    p = Song(name="Test", tempo=124, key="A minor", genre=genre, loop=False)
    p.rack = [model.Instrument(name=n, sound="", insert=i + 1, volume=0.7 - i * 0.02, pan=(0, 0, 0.2, 0, -0.2, 0, 0.25)[i])
              for i, n in enumerate(RACK)]  # fmt: skip
    drums = {
        str(i): [96 + (s % 8) if s % 16 in KIT[n] else 0 for s in range(64)]
        for i, n in enumerate(KIT)
    }
    fill = {k: list(v) for k, v in drums.items()}
    for s in (57, 58, 59, 61, 63):
        fill["1"][s] = 90
    roll = {
        "b": {"3": [(b * 16.0 + s, 2.0, r, 90 + s % 5) for b, r in enumerate((33, 29, 36, 31)) for s in (2, 6, 10, 14)]},
        "c": {"4": [(b * 16.0, 14.0, n, 80 + n % 7) for b, c in enumerate(((57, 60, 64), (57, 60, 65), (55, 60, 64), (55, 59, 62))) for n in c]},
        "l": {"5": [(b * 16.0 + s, 2.0, n, 88 + s) for b in range(4) for s, n in ((0, 76), (3, 79), (6, 81), (10, 76))]},
        "p": {"6": [(b * 16.0, 16.0, n, 70 + b) for b, n in enumerate((69, 65, 67, 71))]},
    }  # fmt: skip
    p.patterns = [
        model.Pattern(id="d", name="Beat", bars=4, rows=drums),
        model.Pattern(id="D", name="Fill", bars=4, rows=fill),
    ]
    p.patterns += [
        model.Pattern(
            id=k, name={"b": "Bassline", "c": "Chords", "l": "Lead", "p": "Pad"}[k], bars=4, roll=v
        )
        for k, v in roll.items()
    ]
    p.lanes, at = (
        [
            model.Lane(name=n)
            for n in ("Drums", "Bass", "Chords", "Lead", "Pad", "Free", "Free", "Free")
        ],
        0,
    )
    lanes = {"d": 0, "D": 0, "b": 1, "c": 2, "l": 3, "p": 4}
    for part in plan.split("|"):
        *name, what, long = part.split()
        bars = int(long)
        for k in what:
            if k == "D":  # the beat, and a fill in the last four bars
                p.clips.append(
                    model.Clip(id=f"d{at}", pattern="d", lane=0, start=at, bars=bars - 4)
                ) if bars > 4 else None
                p.clips.append(
                    model.Clip(id=f"D{at}", pattern="D", lane=0, start=at + bars - 4, bars=4)
                )
            else:
                p.clips.append(
                    model.Clip(id=f"{k}{at}", pattern=k, lane=lanes[k], start=at, bars=bars)
                )
        if name:
            p.sections.append(model.Section(name=" ".join(name), start=at, bars=bars))
        at += bars
    used = {c.pattern for c in p.clips}
    p.patterns = [x for x in p.patterns if x.id in used]
    if suite.plugins():
        p.mixer["0"] = model.Strip(effects={"0": dress.effect("Cold Press: Club")})
        for ch in (BASS, CHORDS, LEAD, PAD):
            assert dress.turn(p, ch, "pump" if ch == BASS else "delay", 1)
        p.automation = [model.Automation(id="a", name="Chords volume", target=model.Target(on="mixer", index=5, param="volume"),
                                         points=[(0, 0.4, 0), (28, 0.8, 0)], lane=7, start=0, bars=7)]  # fmt: skip
        p.automation = p.automation if p.length() > 8 else []
    for k, v in over.items():
        setattr(p, k, v)
    return model.Project.model_validate(p.model_dump())


GOOD = "Intro cp 8|Verse Dbc 8|Build cl 4|Drop Dbclp 8|Drop Dbclp 8|Break cl 8|Drop Dbclp 8|Drop Dbcl 8|Outro db 8"


def found(p: Song) -> dict[str, nextstep.Step]:
    return {s.id: s for s in nextstep.read(p)[1]}


def firm(p: Song) -> list[str]:
    return [s.id for s in nextstep.read(p)[1] if not s.soft]


def did(p: Song, name: str, then: tuple[str, ...] = ()) -> Song:
    """After that step's change: it has to be gone, and nothing worse has come of it."""
    before = found(p)
    step = before[name]
    assert step.fix is not None, f"{name} has no change"
    d = nextstep.Desk(p)
    step.fix(d)
    new = model.Project.model_validate(d.project.model_dump())
    after = nextstep.read(new)[1]
    assert step.told()["key"] not in {s.told()["key"] for s in after}, f"{name} is still there"
    worse = {s.id for s in after if not s.soft} - {*before, *then}
    assert not worse, f"{name} brought {worse}"
    assert p == model.Project.model_validate(p.model_dump())  # the one it was tried on is as it was
    return new


def change(p: Song, f: Callable[[Song], Any]) -> Song:
    f(p)
    return model.Project.model_validate(p.model_dump())


def plays(p: Song, bar: int) -> set[int]:
    return nextstep.Song(p).music(bar)


# ── a good song, and none ─────────────────────────────────────────────────


@pytest.mark.parametrize("genre", ["house", "", "trance", "synthwave", "disco"])
def test_a_finished_song_is_left_alone(genre: str) -> None:
    assert firm(song(GOOD, genre)) == []


def test_an_empty_song() -> None:
    assert list(found(Song())) == ["empty"]
    p = song("dbcl 8", clips=[], automation=[])
    assert list(found(p)) == ["place"]
    assert len(did(p, "place", ("no-bass", "one-loop")).clips) == 1
    p.jam = [model.Jam(id="j", pattern="d")]
    assert found(p)["send"].how == "send"
    h, steps = nextstep.read(Song())
    assert set(nextstep.far(h, steps).values()) == {0.0}


def test_everything_muted() -> None:
    p = song(GOOD)
    for x in p.lanes:
        x.mute = True
    assert list(found(p)) == ["silent"]
    new = did(p, "silent")
    assert plays(new, 30) == {0, 1, 2, 3, 4, 5, 6}


def test_solo_left_on() -> None:
    p = song(GOOD)
    p.lanes[1].solo = True
    assert next(iter(found(p))) == "solo"
    assert "Bass" in found(p)["solo"].saw
    assert not any(x.solo for x in did(p, "solo").lanes)
    p = song(GOOD)
    p.rack[LEAD].solo = True
    for i, r in enumerate(p.rack):
        r.held, r.mute = i == PAD, i != LEAD
    assert [r.mute for r in did(p, "solo").rack] == [i == PAD for i in range(7)]
    p = song(GOOD)
    p.mixer["6"].solo = True
    assert not did(p, "solo").mixer["6"].solo


# ── building ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("plan", "genre", "missing"), [
    ("d 8", "house", "no-bass"), ("dc 8", "house", "no-bass"), ("dc 8", "", "no-bass"), ("bc 8", "house", "no-drums"),
    ("db 8", "house", "no-chords"), ("dbl 8", "synthwave", "no-chords"), ("dbc 8", "synthwave", "no-lead"),
    ("dbc 8", "trance", "no-lead"),
])  # fmt: skip
def test_parts_that_are_missing(plan: str, genre: str, missing: str) -> None:
    p = song(plan, genre)
    assert missing in firm(p)
    step, new = found(p)[missing], nextstep.Desk(p)
    assert step.fix
    step.fix(new)
    assert missing not in found(new.project)
    assert len(nextstep.Song(new.project).parts) > len(nextstep.Song(p).parts)
    assert [c for c in new.project.clips if c.id in {x.id for x in p.clips}] == p.clips


@pytest.mark.parametrize(("plan", "genre"), [
    ("dbc 8", "house"), ("db 8", "techno"), ("dbl 8", "techno"), ("cl 8", ""), ("cp 8", "cinematic"), ("cp 8", ""),
    ("dbl 8", "trap"), ("dbc 8", "lofi"), ("dbcl 8", "house"),
])  # fmt: skip
def test_parts_that_are_not_missed(plan: str, genre: str) -> None:
    assert [
        s
        for s in firm(song(plan, genre))
        if s.startswith("no-") and s in ("no-bass", "no-drums", "no-chords", "no-lead")
    ] == []


def test_a_low_piano_is_bass_enough() -> None:
    p = song("dc 8")
    p.patterns[1].roll["4"] += [(b * 16.0, 8.0, 33 + b, 90) for b in range(4)]
    assert "no-bass" not in found(p)


def test_a_part_in_another_key() -> None:
    p = song(GOOD)
    lead = next(x for x in p.patterns if x.id == "l")
    was = list(lead.roll["5"])
    lead.roll["5"] = [(a, n, k + 6, v) for a, n, k, v in was]
    assert "Lead" in found(p)["other-key"].saw
    new = did(p, "other-key")
    notes = [n[2] for n in next(x for x in new.patterns if x.id == "l").roll["5"]]
    assert {n % 12 for n in notes} <= fitting.scale("A minor")
    assert len({b - a[2] for a, b in zip(was, notes, strict=True)}) == 1  # the same tune
    lead.roll["5"] = [
        (a, n, k + (i % 7 == 0), v) for i, (a, n, k, v) in enumerate(was)
    ]  # passing notes are fine
    assert "other-key" not in found(p)
    assert "other-key" not in found(song(GOOD, key=""))


def test_a_song_that_names_the_wrong_key() -> None:
    p = song(GOOD, key="C# minor")
    assert found(p)["key-name"].about in ("A minor", "C major")
    new = did(p, "key-name")
    assert [x.roll for x in new.patterns] == [x.roll for x in p.patterns]
    assert "key-name" not in found(song(GOOD, key="C major"))


def test_played_by_hand() -> None:
    p = song(GOOD.replace("Drop", "Chorus"), "disco")
    hats = [x for x in p.patterns if "2" in x.rows]
    for x in hats:
        x.rows["2"] = [100 if v else 0 for v in x.rows["2"]]
    assert "Hat" in found(p)["same-loud"].saw
    new = did(p, "same-loud")
    assert [x.rows["0"] for x in new.patterns if "0" in x.rows] == [x.rows["0"] for x in hats]
    p.genre = "techno"
    assert "same-loud" not in found(p)


def test_swing() -> None:
    p = song("Dbc 8|Dbcl 16", "lofi")
    p.patterns[0].rows["2"] = [80 + s % 9 for s in range(64)]
    assert "straight" in found(p)
    assert did(p, "straight").swing == pytest.approx(genres.BY_ID["lofi"].swing, abs=0.01)
    p.genre = "house"
    assert "straight" not in found(p)


# ── arranging ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("genre", ["house", "", "trap", "lofi", "techno"])
@pytest.mark.parametrize("bars", [4, 8, 32])
def test_one_loop_becomes_a_song(genre: str, bars: int) -> None:
    p = song(f"dbcl {bars}", genre)
    assert "one-loop" in firm(p)
    h, steps = nextstep.read(p)
    assert nextstep.far(h, steps)["arrange"] == 0
    d = nextstep.Desk(p)
    fix = found(p)["one-loop"].fix
    assert fix
    fix(d)
    assert "one-loop" not in found(d.project)
    assert len(d.project.sections) >= 4
    assert any(a.clips == p.clips for a in d.project.every())  # the loop is still there, next to it


def test_nothing_changes_for_too_long() -> None:
    p = song("cp 8|dbcl 40|cl 8|Dbclp 16|db 4")
    step = found(p)["same-long"]
    assert "bar 9 to bar 48" in step.saw
    new = did(p, "same-long", ("no-break",))
    assert plays(new, 23) == {BASS, CHORDS, LEAD}
    assert plays(new, 22) == plays(p, 22)
    assert new.length() == p.length()
    assert "same-long" not in found(song("cp 8|dbcl 16|cl 8|Dbclp 16|db 4"))
    soft = song("cp 48|c 8", "")  # beatless: a part rests, no drums are missed
    assert "Rest" in found(soft)["same-long"].label
    did(soft, "same-long")


def test_a_recording_over_a_loop_is_a_change() -> None:
    p = song("cp 8|dbcl 40|cl 8|Dbclp 16|db 4")
    p.outside = [model.Outside(name="Take", lane=6, start=8, bars=40, sound="C:/none.wav")]
    assert "same-long" not in found(p)


def test_everything_at_once_from_the_start_and_to_the_end() -> None:
    p = song("Dbclp 8|Dbcl 8|cl 8|Dbclp 8|Dbcl 8", automation=[])
    assert {"no-intro", "no-ending"} <= set(firm(p))
    new = did(p, "no-intro")
    assert plays(new, 0) == {CHORDS, LEAD, PAD}
    assert plays(new, 8) == plays(p, 8)
    new = did(p, "no-ending")
    assert plays(new, 39) == {CHORDS, LEAD}
    assert plays(new, 35) == plays(p, 35)
    assert not {"no-intro", "no-ending"} & set(found(song(GOOD, automation=[])))


def test_a_beat_that_never_rests() -> None:
    p = song("cp 8|Dbcl 8|Dbclp 8|Dbcl 8|Dbclp 8|Dbcl 8|Dbclp 8|db 8")
    assert "no-break" in firm(p)
    new = did(p, "no-break")
    at = int(found(p)["no-break"].show["bar"])
    assert not plays(new, at) & {KICK, SNARE, HAT, BASS}
    assert plays(new, at - 1) == plays(p, at - 1)
    assert "no-break" not in found(song(GOOD))
    assert "no-break" not in found(song("cp 32|cl 32|c 8", "cinematic"))


def test_a_verse_like_the_chorus() -> None:
    p = song(
        "Intro cp 8|Verse Dbcl 8|Chorus Dbcl 8|Break cp 8|Verse Dbcl 8|Chorus Dbcl 8|Outro cb 4",
        "synthwave",
    )
    assert "No Lead in the verse" in found(p)["verse-chorus"].label
    d = nextstep.Desk(p)
    fix = found(p)["verse-chorus"].fix
    assert fix
    fix(d)
    assert plays(d.project, 9) == plays(p, 9) - {LEAD}
    assert plays(d.project, 17) == plays(p, 17)
    assert "verse-chorus" not in found(
        song(
            "Intro cp 8|Verse Dbc 8|Chorus Dbcl 8|Break cp 8|Chorus Dbcl 8|Outro cb 4", "synthwave"
        )
    )


def test_big_moments_without_warning() -> None:
    p = song("d 8|dbcl 8|dc 8|dbclp 16|db 8", automation=[])
    assert "no-warning" in firm(p)
    new = did(p, "no-warning")
    assert plays(new, 7) == plays(p, 7) or not plays(new, 23) & {KICK, SNARE, HAT}
    assert "no-warning" not in found(song("D 8|dbcl 8|Dc 8|dbclp 16|db 8", automation=[]))
    p.genre = "lofi"
    assert "no-warning" not in found(p)


def test_too_short() -> None:
    p = song("cp 4|Dbcl 8|cl 4", tempo=130)
    assert "short" in firm(p)
    new = did(p, "short")
    assert new.length() == 48 or new.length() == 64
    assert "short" not in found(song(GOOD))
    assert "short" not in found(song("cp 8|Dbc 8|Dbcl 8|cl 4", ""))


def test_too_long_is_only_said_softly() -> None:
    p = song("|".join([GOOD.replace("Drop", "Hook")] * 4), "trap", tempo=140)
    p.tempo = 60
    assert found(p)["long"].soft


def test_silence() -> None:
    p = song(GOOD)
    for c in p.clips:
        c.start += 40 if c.start >= 20 else 0
    p.sections = []
    assert "Bars 21 to 60 are silent" in found(p)["silence"].saw
    assert did(p, "silence").length() == song(GOOD).length()
    p = song("cp 8|dbcl 8|cl 1|dbclp 16|db 8")
    for c in list(p.clips):  # one bar of nothing is an effect
        if c.start == 16:
            p.clips.remove(c)
    assert "silence" not in found(p)


def test_a_tail_of_nothing() -> None:
    p = song(GOOD)
    p.automation = [
        model.Automation(
            id="z",
            target=model.Target(on="mixer", index=5, param="volume"),
            points=[(0, 0.8, 0), (300, 0.7, 0)],
            lane=7,
            start=0,
            bars=90,
        )
    ]
    assert "bar 68" in found(p)["tail"].saw
    assert did(p, "tail").length() == 68


@needs_plugins
def test_no_knob_ever_moves() -> None:
    p = song(GOOD, automation=[])
    assert "no-moves" in firm(p)
    new = did(p, "no-moves")
    a = new.automation[0]
    assert a.start + a.bars <= 24
    fx = new.mixer[str(a.target.index)].effects[str(a.target.slot)]
    assert fx is not None
    assert fx.name == "Pulp"
    assert new.clips == p.clips
    assert "no-moves" not in found(song(GOOD, "lofi", automation=[]))


def test_a_clip_on_top_of_itself() -> None:
    p = song(GOOD)
    c = next(c for c in p.clips if c.pattern == "b")
    p.clips.append(c.model_copy(update={"id": "again", "lane": 6}))
    assert "Bassline plays twice at once at bar 9, on tracks 2 and 7" in found(p)["twice"].saw
    assert did(p, "twice").clips == song(GOOD).clips


def test_a_clip_a_hair_off_the_beat() -> None:
    p = song(GOOD)
    c = next(c for c in p.clips if c.pattern == "l")
    c.start += 0.01
    assert "ms off the beat" in found(p)["off-beat"].saw
    assert did(p, "off-beat").clips == song(GOOD).clips
    c.start += 0.115  # half a beat: that is meant
    assert "off-beat" not in found(p)


def test_things_left_lying_about() -> None:
    p = song(GOOD)
    p.clips.append(model.Clip(id="m", pattern="l", lane=6, start=8, bars=4, mute=True))
    p.patterns += [
        model.Pattern(id="e", name="Empty", bars=1),
        model.Pattern(id="idea", name="Idea", bars=1, roll={"5": [(0, 1, 60, 90)]}),
    ]
    p.clips.append(model.Clip(id="n", pattern="e", lane=6, start=20, bars=4))
    got = found(p)
    assert {"muted", "empty-clips", "unused"} <= set(got)
    assert all(got[k].soft for k in ("muted", "empty-clips", "unused"))
    assert "m" not in {c.id for c in did(p, "muted").clips}
    assert "n" not in {c.id for c in did(p, "empty-clips").clips}
    p = song(GOOD)
    p.rack[PAD].volume = 0
    assert "Pad" in found(p)["muted-track"].saw


# ── mixing ────────────────────────────────────────────────────────────────


@needs_plugins
def test_never_mixed() -> None:
    p = song(GOOD, mixer={})
    for r in p.rack:
        r.volume, r.pan = None, None
    got = found(p)
    assert got["no-mix"].how == "mix"
    assert not {"kick-bass", "dry-lead", "all-centre", "no-limiter"} & set(
        got
    )  # mixing it sees to those
    assert "no-mix" not in found(song(GOOD))


def test_everything_on_one_track() -> None:
    p = song(GOOD)
    for r in p.rack:
        r.insert = None
    assert "go straight to the master" in found(p)["one-track"].saw
    assert len({r.insert for r in did(p, "one-track").rack}) == 7
    p = song(GOOD)
    for i in (BASS, CHORDS, LEAD):
        p.rack[i].insert = 4
    new = did(p, "one-track")
    assert len({new.rack[i].insert for i in (BASS, CHORDS, LEAD)}) == 3
    assert new.mixer[str(new.rack[LEAD].insert)].effects == p.mixer["4"].effects
    for i in (KICK, SNARE, HAT):  # a kit on one track is a drum bus
        p.rack[i].insert = 1
    p.rack[CHORDS].insert, p.rack[LEAD].insert = 5, 6
    assert "one-track" not in found(p)


@needs_plugins
def test_the_kick_and_the_bass() -> None:
    p = song(GOOD)
    p.mixer["4"].effects = {}
    bass = next(x for x in p.patterns if x.id == "b")
    bass.roll["3"] = [(b * 16.0, 16.0, 33, 90) for b in range(4)]
    assert "kick" in found(p)["kick-bass"].saw
    new = did(p, "kick-bass")
    assert new.mixer["5"] == p.mixer["5"]
    p.genre = "trap"  # there they are one sound
    assert "kick-bass" not in found(p)


@needs_plugins
def test_a_bass_in_a_hall() -> None:
    p = song(GOOD)
    assert dress.turn(p, BASS, "reverb", 1)
    did(p, "bass-hall")
    assert "bass-hall" not in found(song(GOOD))


def test_a_bass_on_one_side() -> None:
    p = song(GOOD)
    p.rack[BASS].pan = -0.4
    assert "40% to the left" in found(p)["low-side"].saw
    assert did(p, "low-side").rack[BASS].pan == 0


@needs_plugins
def test_a_wide_bass() -> None:
    p = song(GOOD)
    assert dress.turn(p, BASS, "chorus", 1)
    did(p, "low-wide")


def test_chords_down_in_the_mud() -> None:
    p = song(GOOD)
    c = next(x for x in p.patterns if x.id == "c")
    c.roll["4"] = [(a, n, k - 19, v) for a, n, k, v in c.roll["4"]]
    p.key = ""
    assert "low-chords" in firm(p)
    new = did(p, "low-chords")
    assert next(x for x in new.patterns if x.id == "l") == next(
        x for x in p.patterns if x.id == "l"
    )


@needs_plugins
def test_all_in_the_middle_and_a_dry_lead() -> None:
    p = song(GOOD)
    for r in p.rack:
        r.pan = 0
    assert found(p)["all-centre"].soft
    did(p, "all-centre")
    p = song(GOOD)
    p.mixer["6"].effects = {}
    did(p, "dry-lead")


@needs_plugins
def test_no_limiter() -> None:
    p = song(GOOD)
    p.mixer["0"] = model.Strip()
    assert "no-limiter" in firm(p)
    new = did(p, "no-limiter")
    assert [fx.name for fx in new.mixer["0"].effects.values() if fx] == ["Cold Press"]


def test_the_master_turned_up() -> None:
    p = song(GOOD)
    p.mixer.setdefault("0", model.Strip()).volume = 0.95
    assert did(p, "master-up").mixer["0"].volume == 0.8


# ── recordings ────────────────────────────────────────────────────────────


def with_audio(plan: str, bars: int, **own: Any) -> Song:
    p = song(plan)
    p.rack.append(
        model.Instrument(name="Loop", sound="C:/none.wav", insert=8, volume=0.7, cut=True)
    )
    p.patterns.append(model.Pattern(id="w", name="Guitar take", bars=bars, rows={"7": [100] + [0] * (bars * 16 - 1)}, own=model.Own(**own)))  # fmt: skip
    p.clips.append(model.Clip(id="w1", pattern="w", lane=6, start=0, bars=bars))
    return model.Project.model_validate(p.model_dump())


def test_only_recordings_are_not_told_what_they_lack() -> None:
    p = with_audio("d 1", 60, asked=True)
    p.clips = [c for c in p.clips if c.id == "w1"]
    p.automation = []
    assert firm(p) == []


def test_a_recording_at_another_tempo_and_key() -> None:
    p = with_audio(GOOD, 16, tempo=110, key="D# minor", asked=True)
    got = found(p)
    assert "110 BPM" in got["fit-tempo"].saw
    assert got["fit-key"].with_ == {"clips": ["w1"], "key": "song"}
    fine = with_audio(GOOD, 16, tempo=62, key="C major", asked=True)
    assert not {"fit-tempo", "fit-key"} & set(found(fine))
    kept = with_audio(
        GOOD, 16, tempo=110, key="D# minor", asked=True, paced="own", keyed="own"
    )  # told to
    assert not {"fit-tempo", "fit-key"} & set(found(kept))


def test_a_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.studio import singing

    monkeypatch.setattr(singing, "is_voice", lambda _song, ch: ch == 7)
    p = with_audio(GOOD, 16, asked=True)
    p.rack[7].name = "Vocal"
    assert "Vocal" in found(p)["bare-voice"].saw
    if suite.plugins():
        assert did(p, "bare-voice").mixer["8"].effects
    p.clips = [c for c in p.clips if c.id == "w1"]
    assert "Only Vocal so far" in found(p)["voice-alone"].saw


# ── by the studio ─────────────────────────────────────────────────────────


def test_look_and_do(alone: Any) -> None:
    s = alone.studio
    s.put(song("Dbclp 8|Dbcl 8|cl 8|Dbclp 8|Dbcl 8", automation=[]).model_dump())
    got = nextstep.look(s, {})
    ids = [x["id"] for x in got["steps"]]
    assert ids[0] == "no-intro" or "no-intro" in ids
    assert set(got["stages"]) == set(nextstep.STAGES)
    assert 0 < got["far"] < 1
    json.dumps(got)
    rev = s.rev
    out = nextstep.look(s, {"fix": "no-intro"})
    assert s.rev == rev + 1
    assert out["changed"]["clips"]
    again = nextstep.look(s, {})
    assert "no-intro" not in [x["id"] for x in again["steps"]]
    assert again["far"] > got["far"]
    with pytest.raises(ValueError, match="done already"):
        nextstep.look(s, {"fix": "no-intro"})


def test_saved_and_exported(alone: Any, _home: Path) -> None:
    s = alone.studio
    s.put(song(GOOD, name="My song").model_dump())
    got = {x["id"]: x for x in nextstep.look(s, {})["steps"]}
    assert {"save", "export", "measure"} <= set(got)
    assert not got["export"]["soft"]
    s.songbox.save("My song")
    assert "save" not in {x["id"] for x in nextstep.look(s, {})["steps"]}
    out = _home / "Exports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "My song.mp3").write_bytes(b"x")
    (out / "My song too.mp3").write_bytes(b"x")
    s.exporter.met = {"loud": -13.0, "peak": -1.0}
    got = nextstep.look(s, {})
    assert [x["id"] for x in got["steps"]] == []
    assert got["far"] == 1
    s.put({**s.project.model_dump(), "tempo": 120})
    ids = {x["id"]: x for x in nextstep.look(s, {})["steps"]}
    assert "Changed since you last exported" in ids["export"]["saw"]
    assert "save-again" in ids
    (_home / "next.json").unlink()  # a file from before anybody looked
    os.utime(out / "My song.mp3", (time.time() - 99, time.time() - 99))
    ids = {x["id"]: x for x in nextstep.look(s, {})["steps"]}
    assert "may not be" in ids["export"]["saw"]
    os.utime(out / "My song.mp3", (time.time() + 9, time.time() + 9))
    s.exporter.met = {"loud": -24.0, "peak": -9.0}
    assert "too-quiet" in {x["id"] for x in nextstep.look(s, {})["steps"]}
    os.utime(out / "My song.mp3", (time.time() + 19, time.time() + 19))
    s.exporter.met = {"loud": -8.0, "peak": 2.0}
    assert "clipping" in {x["id"] for x in nextstep.look(s, {})["steps"]}


def test_every_change_leaves_the_song_whole() -> None:
    p = song("Dbclp 8|Dbcl 8|cl 8|Dbclp 8|Dbcl 8", automation=[])
    d = nextstep.Desk(p)
    nextstep.take_out({HAT}, 2.5, 3)(d)  # one channel out of a pattern with others in it
    new = d.project
    assert not any(
        HAT in mainlist.heard_in(q)
        for c in new.clips
        if c.start == 2.5 and c.lane == 0 and (q := new.pattern(c.pattern))
    )
    assert plays(new, 1) == plays(p, 1)
    assert sum(c.bars for c in new.clips) == sum(c.bars for c in p.clips)
    assert {q.id for q in new.patterns} >= {c.pattern for c in new.clips}


def test_a_genre_s_own_songs_are_nearly_done() -> None:
    for genre in ("house", "trap", "lofi", "cinematic"):  # all of them were looked at by hand
        p = edits.apply(Song(loop=True), genres.compose(genre, seed=1))
        assert len(firm(p)) <= 1, (genre, firm(p))


def test_it_is_quick() -> None:
    p = song("|".join([GOOD.replace("Drop", "Hook")] * 2), "house")
    for n in range(1, 9):  # 60 tracks
        for q in list(p.patterns)[:6]:
            p.patterns.append(q.model_copy(deep=True, update={"id": f"{q.id}{n}"}))
        for i in range(7):
            p.rack.append(
                p.rack[i].model_copy(
                    update={"insert": len(p.rack) + 1, "name": f"{p.rack[i].name} {n}"}
                )
            )
        for q in p.patterns[-6:]:
            for grid in (q.rows, q.roll):
                for k in list(grid):
                    grid[str(int(k) + 7 * n)] = grid.pop(k)
        p.clips += [
            c.model_copy(
                update={"id": f"{c.id}-{n}", "pattern": f"{c.pattern}{n}", "lane": c.lane + 7 * n}
            )
            for c in p.clips
            if "-" not in c.id
        ]
    p.lanes = [model.Lane(name=f"Track {i}") for i in range(63)]
    p = model.Project.model_validate(p.model_dump())
    nextstep.read(p)
    best = min(_time(p) for _ in range(5))
    assert best < 0.4, best  # under 0.15 on a computer that has nothing else to do


def _time(p: Song) -> float:
    t = time.perf_counter()
    nextstep.read(p)
    return time.perf_counter() - t
